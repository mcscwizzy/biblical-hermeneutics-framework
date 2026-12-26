from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _triggers(workflow: dict) -> dict:
    return workflow.get("on") or workflow.get(True) or {}


def _workflow(name: str) -> dict:
    return _load(WORKFLOWS / name)


def test_preview_pull_requests_run_standard_checks_only_on_preview() -> None:
    validate = _triggers(_workflow("validate.yml"))
    gui = _triggers(_workflow("gui.yml"))
    trails = _triggers(_workflow("scripture-trails.yml"))
    full_regression = _triggers(_workflow("full-regression.yml"))

    for triggers in (validate, gui, trails):
        assert triggers["pull_request"]["branches"] == ["preview"]
        assert "push" not in triggers
        assert "workflow_call" in triggers

    assert full_regression["pull_request"]["branches"] == ["master"]
    assert "preview" not in full_regression["pull_request"]["branches"]


def test_preview_checks_cover_validation_security_packaging_gui_and_webkit() -> None:
    validate_workflow = _workflow("validate.yml")
    validate_steps = validate_workflow["jobs"]["validate"]["steps"]
    validate_run = "\n".join(step.get("run", "") for step in validate_steps)

    assert "python tools/validate.py framework/" in validate_run
    assert "tests/test_security_hardening.py" in validate_run
    assert "tests/frontend/security-hardening.test.js" in validate_run
    assert "python -m build" in validate_run
    assert "Verify release artifact contents" in {
        step.get("name") for step in validate_steps
    }
    assert "Smoke test installed wheel" in {
        step.get("name") for step in validate_steps
    }
    assert "tests/test_full_release_regression_workflow.py" in validate_run
    assert "tests/test_release_management_workflows.py" in validate_run
    assert "tests/test_gui_ci_gate.py" in validate_run

    gui_workflow = _workflow("gui.yml")
    assert {"gui", "webkit-research"} <= set(gui_workflow["jobs"])
    webkit_job = gui_workflow["jobs"]["webkit-research"]
    assert webkit_job["name"] == "WebKit Safari and PWA research tests"
    assert webkit_job["if"] == "${{ !inputs.skip_webkit }}"
    webkit_run = "\n".join(step.get("run", "") for step in webkit_job["steps"])
    assert "python -m playwright install --with-deps webkit" in webkit_run
    assert "python -m pytest -q tests/webkit" in webkit_run
    assert "webkit-research.xml" in webkit_run

    gui_run = "\n".join(
        step.get("run", "") for step in gui_workflow["jobs"]["gui"]["steps"]
    )
    assert "python -m playwright install --with-deps chromium" in gui_run
    assert "python -m pytest -q tests/playwright" in gui_run

    gui_inputs = _triggers(gui_workflow)["workflow_call"]["inputs"]
    assert gui_inputs["skip_webkit"]["default"] is False


def test_full_regression_covers_all_mandatory_jobs_and_reuses_standard_workflows() -> None:
    workflow = _workflow("full-regression.yml")
    jobs = workflow["jobs"]
    mandatory_steps = {
        "python-regression": "--ignore=tests/gui",
        "frontend-regression": "tests/frontend/*.test.js",
        "browser-integration": "tests/test_web_ui_selenium.py",
        "webkit-integration": "tests/webkit",
        "dependency-audits": "pip_audit",
        "research-integrity": "scripts/check_research_integrity.py",
        "production-docker-acceptance": "scripts/verify_production_docker.py",
    }
    for job_name, expected_command in mandatory_steps.items():
        job = jobs[job_name]
        assert job.get("if") is None
        run = "\n".join(step.get("run", "") for step in job["steps"])
        assert expected_command in run, job_name

    reusable = {
        job.get("uses"): job
        for job in jobs.values()
        if str(job.get("uses", "")).startswith("./.github/workflows/")
    }
    assert set(reusable) == {
        "./.github/workflows/validate.yml",
        "./.github/workflows/gui.yml",
        "./.github/workflows/scripture-trails.yml",
    }
    for job in reusable.values():
        assert job.get("if") is None
    assert reusable["./.github/workflows/gui.yml"]["with"] == {"skip_webkit": True}

    triggers = _triggers(workflow)
    assert triggers["pull_request"]["branches"] == ["master"]
    assert "labeled" not in triggers["pull_request"]["types"]
    assert "push" not in triggers


def test_no_duplicate_ci_execution_for_preview_or_master_pull_requests() -> None:
    validate = _triggers(_workflow("validate.yml"))
    gui = _triggers(_workflow("gui.yml"))
    trails = _triggers(_workflow("scripture-trails.yml"))
    full_regression = _triggers(_workflow("full-regression.yml"))

    for triggers in (validate, gui, trails):
        pull_request = triggers.get("pull_request")
        if pull_request is None:
            continue
        assert pull_request["branches"] == ["preview"]
    assert full_regression["pull_request"]["branches"] == ["master"]
    assert "labeled" not in full_regression["pull_request"]["types"]

    for workflow_name in (
        "validate.yml",
        "gui.yml",
        "scripture-trails.yml",
        "full-regression.yml",
    ):
        triggers = _triggers(_workflow(workflow_name))
        assert "push" not in triggers, workflow_name


def test_dependabot_targets_preview() -> None:
    dependabot = _load(ROOT / ".github" / "dependabot.yml")
    updates = dependabot["updates"]
    assert {entry["package-ecosystem"] for entry in updates} == {
        "pip",
        "npm",
        "github-actions",
    }
    for entry in updates:
        assert entry.get("target-branch") == "preview"


def test_vercel_keeps_automatic_preview_and_production_deployments() -> None:
    vercel = _load(ROOT / "vercel.json")
    deployment_enabled = vercel["git"]["deploymentEnabled"]
    assert deployment_enabled["master"] is True
    assert deployment_enabled["preview"] is True

    for workflow_path in sorted(WORKFLOWS.glob("*.yml")):
        text = workflow_path.read_text(encoding="utf-8")
        assert "vercel deploy --prod" not in text, workflow_path
        assert "VERCEL_TOKEN" not in text, workflow_path


def test_release_process_is_documented_with_exact_check_names() -> None:
    release_doc = (ROOT / "docs" / "release-management.md").read_text(encoding="utf-8")
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    contributing = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    docs_index = (ROOT / "docs" / "README.md").read_text(encoding="utf-8")

    for text in (release_doc, agents, contributing):
        assert "preview" in text
        assert "master" in text
        assert "Production release gate" in text
    assert "release-management.md" in docs_index
    assert "validate" in release_doc
    assert "gui" in release_doc
    assert "WebKit Safari and PWA research tests" in release_doc
    assert "Dependabot" in release_doc
    assert "Vercel" in release_doc
    assert "automatic production deployment" in release_doc
    assert "protected `master`" in release_doc
