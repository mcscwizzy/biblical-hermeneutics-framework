from __future__ import annotations

import os
from pathlib import Path

import pytest

from tests.support.artifacts import artifact_stem
from tests.playwright.support import (
    isolated_app_server,
    write_editorial_preview_fixture,
)


@pytest.fixture(scope="session")
def artifacts_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    configured = os.environ.get("BHF_GUI_ARTIFACTS_DIR", "").strip()
    if configured:
        path = Path(configured)
        path.mkdir(parents=True, exist_ok=True)
        return path
    return tmp_path_factory.mktemp("playwright-artifacts")


@pytest.fixture(scope="module")
def public_app_base_url():
    with isolated_app_server(
        prefix="playwright-public-",
        test_mode=True,
        explorer_enabled=False,
        editorial_preview_enabled=False,
    ) as base_url:
        yield base_url


@pytest.fixture(scope="module")
def explorer_app_base_url():
    with isolated_app_server(
        prefix="playwright-explorer-",
        test_mode=True,
        explorer_enabled=True,
        editorial_preview_enabled=False,
    ) as base_url:
        yield base_url


@pytest.fixture(scope="module")
def explorer_preview_app_base_url(tmp_path_factory: pytest.TempPathFactory):
    fixture_root = tmp_path_factory.mktemp("playwright-editorial-preview")
    preview_paths = write_editorial_preview_fixture(fixture_root)
    with isolated_app_server(
        prefix="playwright-explorer-preview-",
        test_mode=True,
        explorer_enabled=True,
        editorial_preview_enabled=True,
        editorial_preview_paths=preview_paths,
    ) as base_url:
        yield base_url


@pytest.fixture(scope="module")
def playwright_instance():
    sync_api = pytest.importorskip(
        "playwright.sync_api",
        reason="Playwright Chromium tests require the optional playwright dependency.",
    )
    playwright = sync_api.sync_playwright().start()
    try:
        yield playwright
    finally:
        playwright.stop()


@pytest.fixture(scope="module")
def chromium_browser(playwright_instance):
    browser = playwright_instance.chromium.launch(
        headless=True,
        args=["--hide-scrollbars"],
    )
    try:
        yield browser
    finally:
        browser.close()


@pytest.fixture
def page(request, chromium_browser, artifacts_dir: Path):
    context = chromium_browser.new_context(
        viewport={"width": 1440, "height": 1000},
        device_scale_factor=1,
    )
    context.tracing.start(screenshots=True, snapshots=True, sources=False)
    page = context.new_page()
    page.set_default_timeout(30000)
    diagnostics = {
        "console": [],
        "page_errors": [],
        "failed_requests": [],
        "http_errors": [],
    }
    page.on(
        "console",
        lambda message: diagnostics["console"].append(
            f"{message.type}: {message.text} ({message.location.get('url', '')})"
        ),
    )
    page.on(
        "pageerror",
        lambda error: diagnostics["page_errors"].append(error.stack or str(error)),
    )
    page.on(
        "requestfailed",
        lambda failed: diagnostics["failed_requests"].append(
            f"{failed.method} {failed.url} ({failed.failure or 'failed'})"
        ),
    )
    page.on(
        "response",
        lambda response: diagnostics["http_errors"].append(
            f"{response.status} {response.request.method} {response.url}"
        )
        if response.status >= 400
        else None,
    )

    try:
        yield page
    finally:
        failed = bool(
            getattr(request.node, "rep_call", None)
            and request.node.rep_call.failed
        )
        stem = artifact_stem(request.node.nodeid)
        trace_path = artifacts_dir / f"{stem}-trace.zip"
        screenshot_path = artifacts_dir / f"{stem}.png"
        diagnostics_path = artifacts_dir / f"{stem}-diagnostics.log"
        try:
            if failed:
                try:
                    page.screenshot(path=str(screenshot_path), full_page=True)
                except Exception:  # pragma: no cover - browser may already be gone
                    pass
                diagnostics_path.write_text(
                    "\n".join(
                        [
                            "console:",
                            *diagnostics["console"],
                            "",
                            "page errors:",
                            *diagnostics["page_errors"],
                            "",
                            "failed requests:",
                            *diagnostics["failed_requests"],
                            "",
                            "HTTP error responses:",
                            *diagnostics["http_errors"],
                        ]
                    ),
                    encoding="utf-8",
                )
                try:
                    context.tracing.stop(path=str(trace_path))
                except Exception:  # pragma: no cover - trace stop can fail on crash
                    pass
            else:
                try:
                    context.tracing.stop()
                except Exception:  # pragma: no cover - trace stop can fail on crash
                    pass
        finally:
            context.close()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
    outcome = yield
    report = outcome.get_result()
    setattr(item, f"rep_{report.when}", report)
