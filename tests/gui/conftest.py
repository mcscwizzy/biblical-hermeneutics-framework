from __future__ import annotations

import os
import socket
import shutil
import tempfile
import threading
import time
from pathlib import Path

import pytest
import requests

from tests.support.artifacts import artifact_stem
from tests.support.study_db import initialized_database
from tests.support.ckl import prepared_ckl_index
from bhf_agent import translation_settings
from bhf_web import settings as web_settings
from tests.canonical_library.helpers import make_object, write_library
from tests.gui.network import gui_test_server_endpoint


DEFAULT_BASE_URL = "http://127.0.0.1:8080"
DEFAULT_WAIT_SECONDS = 20


@pytest.fixture(autouse=True)
def restore_reader_default_translation():
    """Keep tests that switch translations from leaking the server default."""
    original = translation_settings.get_default_reader_translation()
    try:
        yield
    finally:
        translation_settings.save_reader_settings({"default_translation": original})


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_for_health(base_url: str, timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            response = requests.get(f"{base_url}/api/health", timeout=2)
            response.raise_for_status()
            if response.json().get("status") == "ok":
                return
        except Exception as exc:  # pragma: no cover - network timing varies
            last_error = exc
            time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for {base_url}/api/health") from last_error


@pytest.fixture(scope="session")
def artifacts_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    configured = os.environ.get("BHF_GUI_ARTIFACTS_DIR", "").strip()
    if configured:
        path = Path(configured)
        path.mkdir(parents=True, exist_ok=True)
        return path
    path = tmp_path_factory.mktemp("gui-artifacts")
    return path


@pytest.fixture(scope="session")
def base_url() -> str:
    configured = os.environ.get("BHF_GUI_BASE_URL", "").strip()
    if configured:
        base = configured.rstrip("/")
        _wait_for_health(base)
        yield base
        return

    original_db_path = web_settings.STUDY_DB_PATH
    original_web_config = web_settings.WEB_CONFIG_PATH
    original_test_mode = web_settings.TEST_MODE
    original_reader_settings_path = translation_settings.SETTINGS_PATH
    original_ckl_root = os.environ.get("BHF_CKL_ROOT")
    original_ckl_database_path = os.environ.get("BHF_CKL_DATABASE_PATH")
    original_explorer_flag = os.environ.get("BHF_NARRATIVE_EXPLORER_ENABLED")

    temp_dir = tempfile.TemporaryDirectory()
    temp_root = Path(temp_dir.name)
    db_path = temp_root / "study.sqlite"
    config_path = temp_root / "web-config.json"
    try:
        port = _free_port()
    except PermissionError as exc:
        temp_dir.cleanup()
        pytest.skip(f"GUI tests require socket access: {exc}")
    bind_host, local_base_url = gui_test_server_endpoint(port)

    canonical_root = temp_root / "canonical_library"
    shutil.copytree(
        Path("framework/canonical_library").resolve(),
        canonical_root,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    os.environ["BHF_CKL_ROOT"] = str(canonical_root)
    os.environ["BHF_CKL_DATABASE_PATH"] = str(prepared_ckl_index())

    web_settings.STUDY_DB_PATH = db_path
    web_settings.WEB_CONFIG_PATH = config_path
    web_settings.TEST_MODE = True
    translation_settings.SETTINGS_PATH = temp_root / "reader-settings.json"
    initialized_database(db_path)

    import bhf_agent.ckl as ckl_module
    from bhf_web.routes import canonical as canonical_routes

    ckl_module._load_default_canonical_library.cache_clear()
    canonical_routes._canonical_library.cache_clear()

    import bhf_web.app as app_module

    # Root GUI cases exercise the feature-disabled overview. A different
    # session fixture may have enabled Narrative Explorer for its own server;
    # each app must snapshot its intended feature flag during construction.
    os.environ["BHF_NARRATIVE_EXPLORER_ENABLED"] = "0"
    try:
        app = app_module.create_app()
    finally:
        if original_explorer_flag is None:
            os.environ.pop("BHF_NARRATIVE_EXPLORER_ENABLED", None)
        else:
            os.environ["BHF_NARRATIVE_EXPLORER_ENABLED"] = original_explorer_flag
    from uvicorn import Config, Server

    config = Config(
        app,
        host=bind_host,
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    _wait_for_health(local_base_url)

    yield local_base_url

    server.should_exit = True
    # In-flight CKL requests can take longer than ten seconds to finish.  Do
    # not delete their database while the server is still using the fixture.
    thread.join(timeout=120)
    if thread.is_alive():
        raise RuntimeError("GUI test server did not stop before fixture cleanup")
    temp_dir.cleanup()
    if original_ckl_root is None:
        os.environ.pop("BHF_CKL_ROOT", None)
    else:
        os.environ["BHF_CKL_ROOT"] = original_ckl_root
    if original_ckl_database_path is None:
        os.environ.pop("BHF_CKL_DATABASE_PATH", None)
    else:
        os.environ["BHF_CKL_DATABASE_PATH"] = original_ckl_database_path
    if original_explorer_flag is None:
        os.environ.pop("BHF_NARRATIVE_EXPLORER_ENABLED", None)
    else:
        os.environ["BHF_NARRATIVE_EXPLORER_ENABLED"] = original_explorer_flag
    web_settings.STUDY_DB_PATH = original_db_path
    web_settings.WEB_CONFIG_PATH = original_web_config
    web_settings.TEST_MODE = original_test_mode
    translation_settings.SETTINGS_PATH = original_reader_settings_path


@pytest.fixture(scope="session")
def ne11d1_base_url(base_url: str) -> str:
    """Serve an enabled Narrative Explorer app on its own stable URL."""

    original_explorer_flag = os.environ.get("BHF_NARRATIVE_EXPLORER_ENABLED")
    original_ckl_database_path = os.environ.get("BHF_CKL_DATABASE_PATH")
    os.environ["BHF_NARRATIVE_EXPLORER_ENABLED"] = "1"
    os.environ["BHF_CKL_DATABASE_PATH"] = str(prepared_ckl_index())
    try:
        import bhf_web.app as app_module

        app = app_module.create_app()
    finally:
        if original_explorer_flag is None:
            os.environ.pop("BHF_NARRATIVE_EXPLORER_ENABLED", None)
        else:
            os.environ["BHF_NARRATIVE_EXPLORER_ENABLED"] = original_explorer_flag
        if original_ckl_database_path is None:
            os.environ.pop("BHF_CKL_DATABASE_PATH", None)
        else:
            os.environ["BHF_CKL_DATABASE_PATH"] = original_ckl_database_path

    port = _free_port()
    bind_host, enabled_base_url = gui_test_server_endpoint(port)
    print(f"GUI_TEST_SERVER_BIND={bind_host} URL={enabled_base_url}", flush=True)
    from uvicorn import Config, Server

    server = Server(Config(
        app,
        host=bind_host,
        port=port,
        log_level="warning",
        access_log=False,
    ))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    _wait_for_health(enabled_base_url)

    yield enabled_base_url

    server.should_exit = True
    thread.join(timeout=120)
    if thread.is_alive():
        raise RuntimeError("Enabled Narrative Explorer GUI server did not stop before fixture cleanup")


@pytest.fixture
def canonical_editor_base_url() -> str:
    """Run editor browser coverage against a private one-record CKL fixture."""

    original_db_path = web_settings.STUDY_DB_PATH
    original_web_config = web_settings.WEB_CONFIG_PATH
    original_test_mode = web_settings.TEST_MODE
    original_ckl_root = os.environ.get("BHF_CKL_ROOT")
    original_ckl_database_path = os.environ.get("BHF_CKL_DATABASE_PATH")
    original_environment = os.environ.get("BHF_ENVIRONMENT")
    original_maintainer_tools = os.environ.get("BHF_LOCAL_MAINTAINER_TOOLS")
    temp_dir = tempfile.TemporaryDirectory()
    temp_root = Path(temp_dir.name)
    db_path = temp_root / "study.sqlite"
    config_path = temp_root / "web-config.json"
    canonical_root = temp_root / "canonical_library"
    joel = make_object(
        "joel",
        "book",
        "Joel",
        ["Book of Joel"],
        content_status="draft",
        review_status="in_review",
        summary="Draft record used to verify canonical editor navigation and saving.",
    )
    write_library(canonical_root, [joel])

    try:
        port = _free_port()
    except PermissionError as exc:
        temp_dir.cleanup()
        pytest.skip(f"GUI tests require socket access: {exc}")

    web_settings.STUDY_DB_PATH = db_path
    web_settings.WEB_CONFIG_PATH = config_path
    web_settings.TEST_MODE = True
    os.environ["BHF_CKL_ROOT"] = str(canonical_root)
    os.environ.pop("BHF_CKL_DATABASE_PATH", None)
    os.environ["BHF_ENVIRONMENT"] = "local"
    os.environ["BHF_LOCAL_MAINTAINER_TOOLS"] = "1"
    initialized_database(db_path)

    import bhf_agent.ckl as ckl_module
    from bhf_web.routes import canonical as canonical_routes
    import bhf_web.app as app_module

    ckl_module._load_default_canonical_library.cache_clear()
    canonical_routes._canonical_library.cache_clear()
    app = app_module.create_app()
    from uvicorn import Config, Server

    bind_host, local_base_url = gui_test_server_endpoint(port)
    print(f"GUI_TEST_SERVER_BIND={bind_host} URL={local_base_url}", flush=True)
    config = Config(
        app,
        host=bind_host,
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        _wait_for_health(local_base_url)
        yield local_base_url
    finally:
        server.should_exit = True
        thread.join(timeout=120)
        if thread.is_alive():
            raise RuntimeError("Canonical editor test server did not stop before fixture cleanup")
        temp_dir.cleanup()
        if original_ckl_root is None:
            os.environ.pop("BHF_CKL_ROOT", None)
        else:
            os.environ["BHF_CKL_ROOT"] = original_ckl_root
        if original_ckl_database_path is None:
            os.environ.pop("BHF_CKL_DATABASE_PATH", None)
        else:
            os.environ["BHF_CKL_DATABASE_PATH"] = original_ckl_database_path
        if original_environment is None:
            os.environ.pop("BHF_ENVIRONMENT", None)
        else:
            os.environ["BHF_ENVIRONMENT"] = original_environment
        if original_maintainer_tools is None:
            os.environ.pop("BHF_LOCAL_MAINTAINER_TOOLS", None)
        else:
            os.environ["BHF_LOCAL_MAINTAINER_TOOLS"] = original_maintainer_tools
        web_settings.STUDY_DB_PATH = original_db_path
        web_settings.WEB_CONFIG_PATH = original_web_config
        web_settings.TEST_MODE = original_test_mode
        ckl_module._load_default_canonical_library.cache_clear()
        canonical_routes._canonical_library.cache_clear()


@pytest.fixture(scope="session")
def browser_remote_url() -> str | None:
    value = os.environ.get("BHF_WEBDRIVER_URL", "").strip()
    return value or None


def _seed_browser_offline_fixture(browser, base_url: str) -> None:
    browser.get(f"{base_url}/offline")
    result = browser.execute_async_script(
        """
        const done = arguments[0];
        (async () => {
          await new Promise((resolve, reject) => {
            const request = indexedDB.deleteDatabase("bhf-offline");
            request.onsuccess = request.onerror = request.onblocked = resolve;
          });
          await new Promise((resolve, reject) => {
            const script = document.createElement("script");
            script.src = "/static/offline/db.js?v=gui-fixture";
            script.onload = resolve;
            script.onerror = () => reject(new Error("offline database script failed to load"));
            document.head.appendChild(script);
          });
          if (!window.BHFOfflineDB) {
            throw new Error("BHFOfflineDB did not initialize");
          }
          const response = await fetch("/api/translations/kjv/offline-data", {
            headers: {Accept: "application/json", "X-BHF-Refresh": "true"},
          });
          if (!response.ok) {
            throw new Error(`KJV offline fixture returned HTTP ${response.status}`);
          }
          await window.BHFOfflineDB.cacheApiResponse(
            "/api/translations/kjv/offline-data",
            await response.json(),
          );
          return {translation: "kjv"};
        })().then(done).catch((error) => done({error: String(error)}));
        """,
    )
    if result.get("error"):
        raise RuntimeError(result["error"])


@pytest.fixture(scope="function")
def driver(request: pytest.FixtureRequest, artifacts_dir: Path, browser_remote_url: str | None):
    pytest.importorskip("selenium")
    from selenium import webdriver
    from selenium.common.exceptions import WebDriverException
    from selenium.webdriver.chrome.options import Options as ChromeOptions
    from selenium.webdriver.chrome.service import Service as ChromeService

    options = ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1440,1400")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-gpu")
    options.add_argument("--hide-scrollbars")
    configured_base_url = os.environ.get("BHF_GUI_BASE_URL", "").strip().rstrip("/")
    if configured_base_url.startswith("http://"):
        # Remote Docker GUI runs use an HTTP service host. Treat only that
        # configured origin as secure so service-worker offline checks can run.
        options.add_argument(f"--unsafely-treat-insecure-origin-as-secure={configured_base_url}")
    options.set_capability("goog:loggingPrefs", {"browser": "ALL"})

    browser = None
    if browser_remote_url:
        try:
            browser = webdriver.Remote(command_executor=browser_remote_url, options=options)
        except WebDriverException as exc:  # pragma: no cover - depends on external selenium grid
            pytest.fail(f"Configured remote Chrome WebDriver is unavailable: {exc}")
    else:
        try:
            browser = webdriver.Chrome(options=options)
        except WebDriverException:
            try:
                from webdriver_manager.chrome import ChromeDriverManager
            except Exception as exc:  # pragma: no cover - optional dependency
                pytest.skip(f"Chrome WebDriver is unavailable: {exc}")
            try:
                service = ChromeService(ChromeDriverManager().install())
                browser = webdriver.Chrome(service=service, options=options)
            except Exception as exc:  # pragma: no cover - webdriver-manager may need network
                pytest.skip(f"Chrome WebDriver is unavailable: {exc}")

    native_set_window_size = browser.set_window_size

    def set_effective_window_size(width: int, height: int, windowHandle: str = "current"):
        native_set_window_size(width, height, windowHandle)
        browser.execute_cdp_cmd(
            "Emulation.setDeviceMetricsOverride",
            {
                "width": int(width),
                "height": int(height),
                "deviceScaleFactor": 1,
                "mobile": False,
            },
        )

    # In headless Chrome, WebDriver's outer window size includes browser
    # chrome/toolbar space even though the screenshot contains only the page.
    # Keep the CSS viewport equal to the dimensions each GUI case requested.
    browser.set_window_size = set_effective_window_size

    try:
        browser.set_page_load_timeout(DEFAULT_WAIT_SECONDS)
        browser.set_script_timeout(DEFAULT_WAIT_SECONDS)
        base_url = request.getfixturevalue("base_url")
        _seed_browser_offline_fixture(browser, base_url)
    except BaseException:
        try:
            browser.quit()
        except WebDriverException:
            pass
        raise

    yield browser

    failed = bool(getattr(request.node, "rep_call", None) and request.node.rep_call.failed)
    if failed:
        stem = artifact_stem(request.node.nodeid)
        screenshot_path = artifacts_dir / f"{stem}.png"
        try:
            browser.save_screenshot(str(screenshot_path))
        except Exception:
            pass
        try:
            browser_logs = browser.get_log("browser")
        except Exception:
            browser_logs = []
        if browser_logs:
            log_path = artifacts_dir / f"{stem}.browser.log"
            log_path.write_text("\n".join(str(entry) for entry in browser_logs), encoding="utf-8")
    browser.quit()


@pytest.fixture(scope="function")
def wait(driver):
    from selenium.common.exceptions import StaleElementReferenceException
    from selenium.webdriver.support.ui import WebDriverWait

    return WebDriverWait(
        driver,
        DEFAULT_WAIT_SECONDS,
        ignored_exceptions=(StaleElementReferenceException,),
    )

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
    outcome = yield
    report = outcome.get_result()
    setattr(item, f"rep_{report.when}", report)
