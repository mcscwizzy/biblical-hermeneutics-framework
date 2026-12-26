import ast
from pathlib import Path

import yaml

from tests.support.artifacts import artifact_stem


RETIRED_SELENIUM_CASES = {
    "tests/gui/ne11d1/test_phase5d4_unified_navigation.py": (
        "test_phase5d4_representative_navigation_screens"
    ),
    "tests/gui/test_study_companion.py": (
        "test_mobile_maps_explorer_opens_visible_map_workspace"
    ),
    "tests/gui/ne11d1/test_ne11d3_journeys.py": (
        "test_narrative_explorer_discovery_and_focused_category_history"
    ),
    "tests/gui/ne11d1/test_ui07_reader_first.py": (
        "test_enabled_narrative_hub_keeps_context_summaries_and_reader_state"
    ),
    "tests/gui/ne11d1/test_ed1c_additional_records.py": (
        "test_kephale_record_is_discoverable_through_canonical_research_navigation"
    ),
}
PLAYWRIGHT_REPLACEMENTS = {
    "tests/playwright/test_phase5d4_unified_navigation.py": (
        "test_phase5d4_representative_navigation_screens"
    ),
    "tests/playwright/test_study_companion.py": (
        "test_mobile_maps_explorer_opens_visible_map_workspace"
    ),
    "tests/playwright/test_ne11d3_journeys.py": (
        "test_narrative_explorer_discovery_and_focused_category_history"
    ),
    "tests/playwright/test_ui07_reader_first.py": (
        "test_enabled_narrative_hub_keeps_context_summaries_and_reader_state"
    ),
    "tests/playwright/test_ed1c_additional_records.py": (
        "test_kephale_record_is_discoverable_through_canonical_research_navigation"
    ),
}


def _top_level_functions(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def test_gui_gate_orders_smoke_and_mobile_acceptance_before_regression():
    compose = yaml.safe_load(Path("docker-compose.selenium.yml").read_text(encoding="utf-8"))
    gui = compose["services"]["gui-tests"]
    command = gui["command"]

    ordered_steps = [
        "gui_connectivity_smoke.py",
        "test_connectivity_smoke.py",
        "test_ed5_mobile_acceptance.py",
        "timeout --signal=INT --kill-after=30s 60m pytest",
    ]
    positions = [command.index(step) for step in ordered_steps]
    assert positions == sorted(positions), command
    assert gui["environment"]["BHF_GUI_BROWSER_HOST"] == "gui-tests"
    assert "--junitxml=/artifacts/ed5-mobile-acceptance.xml" in command
    assert "--junitxml=/artifacts/gui-regression.xml" in command


def test_gui_workflow_probes_selenium_after_healthy_start_and_is_time_bounded():
    workflow = yaml.safe_load(Path(".github/workflows/gui.yml").read_text(encoding="utf-8"))
    job = workflow["jobs"]["gui"]
    steps = job["steps"]
    start = next(index for index, step in enumerate(steps) if step.get("name") == "Start app and Selenium services")
    probe = next(index for index, step in enumerate(steps) if step.get("name") == "Probe application from Selenium container")
    run = next(index for index, step in enumerate(steps) if step.get("name") == "Run ordered GUI gates")

    assert job["timeout-minutes"] == 110
    assert start < probe < run
    assert "--wait" in steps[start]["run"]
    assert 'host, port = "bhf-web", 8080' in steps[probe]["run"]
    assert '("/api/health", "/offline")' in steps[probe]["run"]


def test_gui_workflow_runs_playwright_chromium_migration_gate():
    workflow = yaml.safe_load(Path(".github/workflows/gui.yml").read_text(encoding="utf-8"))
    steps = workflow["jobs"]["gui"]["steps"]
    start = next(
        index for index, step in enumerate(steps)
        if step.get("name") == "Start app and Selenium services"
    )
    ordered_gates = next(
        index for index, step in enumerate(steps)
        if step.get("name") == "Run ordered GUI gates"
    )
    install_dependencies = next(
        index for index, step in enumerate(steps)
        if step.get("name") == "Install Playwright Chromium test dependencies"
    )
    install_browser = next(
        index for index, step in enumerate(steps)
        if step.get("name") == "Install Playwright Chromium"
    )
    playwright_run = next(
        index for index, step in enumerate(steps)
        if step.get("name") == "Run Playwright Chromium migration tests"
    )
    upload = next(
        index for index, step in enumerate(steps)
        if step.get("name") == "Upload browser evidence and failure diagnostics"
    )

    assert (
        install_dependencies
        < install_browser
        < playwright_run
        < start
        < ordered_gates
        < upload
    )
    install = "\n".join(steps[index].get("run", "") for index in (install_dependencies, install_browser))
    assert "playwright>=1.50,<2" in install
    assert "python -m playwright install --with-deps chromium" in install
    run = steps[playwright_run]["run"]
    assert "python -m pytest -q tests/playwright" in run
    assert "--junitxml=tests/gui/artifacts/playwright/junit.xml" in run
    assert "-k " not in run and "--ignore" not in run
    assert steps[playwright_run]["env"]["BHF_GUI_ARTIFACTS_DIR"] == "tests/gui/artifacts/playwright"
    for index in (install_dependencies, install_browser, playwright_run):
        assert steps[index].get("if") is None
        assert steps[index].get("continue-on-error") is not True
    assert steps[upload]["with"]["path"] == "tests/gui/artifacts"
    assert workflow["jobs"]["webkit-research"]["name"] == "WebKit Safari and PWA research tests"


def test_migrated_playwright_cases_replace_retired_selenium_cases():
    for selenium_path, retired_function in RETIRED_SELENIUM_CASES.items():
        path = Path(selenium_path)
        if path.exists():
            assert retired_function not in _top_level_functions(path), selenium_path
    for playwright_path, replacement_function in PLAYWRIGHT_REPLACEMENTS.items():
        path = Path(playwright_path)
        assert path.is_file(), playwright_path
        assert replacement_function in _top_level_functions(path), playwright_path


def test_playwright_migration_register_maps_retired_and_replacement_cases():
    register = Path("docs/testing/playwright-migration-register.md").read_text(encoding="utf-8")
    for selenium_path, retired_function in RETIRED_SELENIUM_CASES.items():
        assert f"{selenium_path}::{retired_function}" in register
    for playwright_path, replacement_function in PLAYWRIGHT_REPLACEMENTS.items():
        assert f"{playwright_path}::{replacement_function}" in register


def test_browser_artifact_stems_avoid_unsafe_filename_characters():
    stem = artifact_stem(
        "tests/gui/ne11d1/test_ne11d4_feature_gate.py::"
        "test_negative_passage_projection_request_counts["
        "Psalms-119-176-Psalms 119:176-176-7]"
    )
    assert stem == (
        "tests_gui_ne11d1_test_ne11d4_feature_gate.py__"
        "test_negative_passage_projection_request_counts["
        "Psalms-119-176-Psalms 119_176-176-7]"
    )
    for character in '<>:"/\\|?*\r\n':
        assert character not in stem
    assert artifact_stem("tests/gui/test_example.py::test_ok") == "tests_gui_test_example.py__test_ok"
    for conftest in ("tests/gui/conftest.py", "tests/playwright/conftest.py"):
        source = Path(conftest).read_text(encoding="utf-8")
        assert "artifact_stem(request.node.nodeid)" in source
        assert 'request.node.nodeid.replace("/"' not in source
