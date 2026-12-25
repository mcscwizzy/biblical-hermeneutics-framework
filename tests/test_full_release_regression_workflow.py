from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "full-regression.yml"


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _triggers(workflow: dict) -> dict:
    return workflow.get("on") or workflow.get(True) or {}


def test_full_release_regression_triggers_and_reusable_calls() -> None:
    workflow = _load(WORKFLOW)
    triggers = _triggers(workflow)

    assert triggers["pull_request"]["branches"] == ["master"]
    assert "opened" in triggers["pull_request"]["types"]
    assert "synchronize" in triggers["pull_request"]["types"]
    assert "reopened" in triggers["pull_request"]["types"]
    assert "labeled" not in triggers["pull_request"]["types"]
    assert "push" not in triggers
    assert "workflow_dispatch" in triggers
    assert "workflow_call" in triggers
    assert workflow["permissions"] == {"contents": "read"}

    text = WORKFLOW.read_text(encoding="utf-8")
    assert "full-release-regression" not in text
    assert "github.event.pull_request.number == 110" not in text
    assert "startsWith(github.head_ref, 'release/')" not in text

    for path in (
        ROOT / ".github" / "workflows" / "validate.yml",
        ROOT / ".github" / "workflows" / "gui.yml",
        ROOT / ".github" / "workflows" / "scripture-trails.yml",
    ):
        existing = _load(path)
        assert "workflow_call" in _triggers(existing), path

    reusable = {
        job.get("uses"): job
        for job in workflow["jobs"].values()
        if str(job.get("uses", "")).startswith("./.github/workflows/")
    }
    assert reusable["./.github/workflows/validate.yml"].get("if") is None
    assert reusable["./.github/workflows/gui.yml"].get("if") is None
    assert reusable["./.github/workflows/gui.yml"]["with"] == {"skip_webkit": True}
    assert reusable["./.github/workflows/scripture-trails.yml"].get("if") is None


def test_full_release_regression_jobs_run_concurrently_for_master_prs() -> None:
    workflow = _load(WORKFLOW)
    jobs = workflow["jobs"]
    job_names = {
        "python-regression",
        "frontend-regression",
        "browser-integration",
        "webkit-integration",
        "dependency-audits",
        "research-integrity",
        "production-docker-acceptance",
    }
    assert job_names <= set(jobs)

    for name in sorted(job_names):
        job = jobs[name]
        assert job["runs-on"] == "ubuntu-latest"
        assert not job.get("needs"), f"{name} must run concurrently"
        assert job.get("if") is None, f"{name} must run for every master PR"

    for job in jobs.values():
        for step in job.get("steps") or []:
            uses = step.get("uses")
            if not uses:
                continue
            assert uses.startswith("actions/"), uses
            reference = uses.split("@", 1)[1]
            assert len(reference) == 40 and all(
                character in "0123456789abcdef" for character in reference
            ), uses


def test_full_release_regression_jobs_upload_reports_and_keep_browsers_sequential() -> None:
    workflow = _load(WORKFLOW)
    jobs = workflow["jobs"]

    python_steps = jobs["python-regression"]["steps"]
    python_checkout = next(
        step for step in python_steps
        if str(step.get("uses", "")).startswith("actions/checkout@")
    )
    assert python_checkout["with"]["fetch-depth"] == 0
    assert any("mkdir -p artifacts/python .bhf" in step.get("run", "") for step in python_steps)
    python_run = "\n".join(step.get("run", "") for step in python_steps)
    assert "-n 2 --dist loadfile" in python_run
    assert "--ignore=tests/gui" in python_run
    assert "--ignore=tests/test_web_ui_selenium.py" in python_run
    assert "--ignore=tests/test_ne6_geography_selenium.py" in python_run
    assert "--cov=bhf_web" in python_run
    assert "--cov=bhf_agent" in python_run
    assert "--cov=framework" in python_run
    assert "--junitxml=artifacts/python/junit.xml" in python_run
    python_uploads = [
        step for step in jobs["python-regression"]["steps"]
        if str(step.get("uses", "")).startswith("actions/upload-artifact@")
    ]
    assert python_uploads and python_uploads[0]["with"]["path"] == "artifacts/python"

    frontend_steps = jobs["frontend-regression"]["steps"]
    frontend_node = next(
        step for step in frontend_steps
        if str(step.get("uses", "")).startswith("actions/setup-node@")
    )
    assert frontend_node["with"]["node-version"] == "24"
    frontend_run = "\n".join(step.get("run", "") for step in frontend_steps)
    assert "--experimental-test-coverage" in frontend_run
    assert "--test-reporter=junit" in frontend_run
    assert "--test-reporter=lcov" in frontend_run
    assert "tests/frontend/*.test.js" in frontend_run

    browser_steps = jobs["browser-integration"]["steps"]
    browser_ids = [step.get("id") for step in browser_steps if step.get("id")]
    assert browser_ids == ["firefox-web", "firefox-ne6", "chrome-web"]
    browser_run = "\n".join(step.get("run", "") for step in browser_steps)
    assert "tests/test_web_ui_selenium.py" in browser_run
    assert "tests/test_ne6_geography_selenium.py" in browser_run
    browser_names = [
        step.get("env", {}).get("BHF_BROWSER")
        for step in browser_steps
        if step.get("env", {}).get("BHF_BROWSER")
    ]
    assert browser_names == ["firefox", "chrome"]
    assert "-n auto" not in browser_run
    assert "--dist" not in browser_run
    assert "junitxml=artifacts/browser/" in browser_run

    audits_run = "\n".join(
        step.get("run", "") for step in jobs["dependency-audits"]["steps"]
    )
    assert "pip_audit" in audits_run
    assert "npm audit" in audits_run
    assert "scripts/summarize_audits.py" in audits_run

    research_run = "\n".join(
        step.get("run", "") for step in jobs["research-integrity"]["steps"]
    )
    assert "scripts/check_research_integrity.py" in research_run
    assert "scripts/summarize_junit.py" in research_run
    assert "scripts/validate_naked_bible_artifacts.py" in (ROOT / "scripts" / "check_research_integrity.py").read_text(encoding="utf-8")

    docker_run = "\n".join(
        step.get("run", "") for step in jobs["production-docker-acceptance"]["steps"]
    )
    assert "BHF_ENVIRONMENT=production" in docker_run
    assert "no-new-privileges" in docker_run
    assert "scripts/verify_production_docker.py" in docker_run
    assert "container-diagnostics.log" in docker_run
    assert "scripts/summarize_junit.py" in docker_run

    webkit_run = "\n".join(
        step.get("run", "") for step in jobs["webkit-integration"]["steps"]
    )
    assert "playwright install --with-deps webkit" in webkit_run
    assert "tests/webkit" in webkit_run
    assert "junitxml=artifacts/webkit/junit.xml" in webkit_run

    assert jobs["regression-summary"]["needs"] == [
        "python-regression",
        "frontend-regression",
        "browser-integration",
        "webkit-integration",
        "dependency-audits",
        "research-integrity",
        "production-docker-acceptance",
        "validate-workflow",
        "gui-workflow",
        "scripture-trails-workflow",
    ]


def test_production_release_gate_is_fail_closed() -> None:
    workflow = _load(WORKFLOW)
    gate = workflow["jobs"]["production-release-gate"]
    required_jobs = {
        "python-regression",
        "frontend-regression",
        "browser-integration",
        "webkit-integration",
        "dependency-audits",
        "research-integrity",
        "production-docker-acceptance",
        "validate-workflow",
        "gui-workflow",
        "scripture-trails-workflow",
    }

    assert gate["name"] == "Production release gate"
    assert gate["if"] == "always()"
    assert set(gate["needs"]) == required_jobs
    assert len(gate["needs"]) == len(required_jobs)
    for job in gate["steps"]:
        assert job.get("continue-on-error") is not True

    gate_run = "\n".join(step.get("run", "") for step in gate["steps"])
    assert '!= "success"' in gate_run
    assert "raise SystemExit(1)" in gate_run
    assert "RELEASE_JOB_RESULTS" in gate["steps"][0].get("env", {})
    for name in required_jobs:
        assert name in gate_run
