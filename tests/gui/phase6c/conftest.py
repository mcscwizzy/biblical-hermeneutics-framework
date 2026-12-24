from __future__ import annotations

import os
import shutil
import socket
import tempfile
import threading
import time
from pathlib import Path

import pytest
import requests

from tests.support.study_db import initialized_database
from tests.support.ckl import prepared_ckl_index
from bhf_web import settings as web_settings
from tests.gui.network import gui_test_server_endpoint


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_health(base_url: str, timeout: float = 45) -> None:
    deadline = time.time() + timeout
    last_error = None
    while time.time() < deadline:
        try:
            response = requests.get(f"{base_url}/api/health", timeout=2)
            response.raise_for_status()
            if response.json().get("status") == "ok":
                return
        except Exception as exc:  # pragma: no cover - startup timing varies
            last_error = exc
            time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for {base_url}/api/health") from last_error


@pytest.fixture(scope="session")
def base_url():
    """Serve the public community beta app (without local editorial preview)."""
    original_db_path = web_settings.STUDY_DB_PATH
    original_web_config = web_settings.WEB_CONFIG_PATH
    original_test_mode = web_settings.TEST_MODE
    original_ckl_root = os.environ.get("BHF_CKL_ROOT")
    original_ckl_database_path = os.environ.get("BHF_CKL_DATABASE_PATH")
    original_explorer_flag = os.environ.get("BHF_NARRATIVE_EXPLORER_ENABLED")
    original_preview_flag = os.environ.get("BHF_LOCAL_EDITORIAL_PREVIEW")
    original_environment = os.environ.get("BHF_ENVIRONMENT")

    temporary = tempfile.TemporaryDirectory(prefix="phase6c-browser-")
    root = Path(temporary.name)
    study_db_path = root / "study.sqlite"
    web_config_path = root / "web-config.json"
    canonical_root = root / "canonical_library"
    shutil.copytree(
        Path("framework/canonical_library").resolve(),
        canonical_root,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    os.environ["BHF_CKL_ROOT"] = str(canonical_root)
    os.environ["BHF_CKL_DATABASE_PATH"] = str(prepared_ckl_index())
    os.environ["BHF_NARRATIVE_EXPLORER_ENABLED"] = "0"
    os.environ.pop("BHF_LOCAL_EDITORIAL_PREVIEW", None)
    os.environ["BHF_ENVIRONMENT"] = "local"
    web_settings.STUDY_DB_PATH = study_db_path
    web_settings.WEB_CONFIG_PATH = web_config_path
    web_settings.TEST_MODE = True
    initialized_database(study_db_path)

    import bhf_agent.ckl as ckl_module
    from bhf_web.routes import canonical as canonical_routes

    ckl_module._load_default_canonical_library.cache_clear()
    canonical_routes._canonical_library.cache_clear()

    import bhf_web.app as app_module
    from uvicorn import Config, Server

    port = _free_port()
    bind_host, base = gui_test_server_endpoint(port)
    print(f"GUI_TEST_SERVER_BIND={bind_host} URL={base}", flush=True)
    feature_env = (
        ("BHF_NARRATIVE_EXPLORER_ENABLED", original_explorer_flag),
        ("BHF_LOCAL_EDITORIAL_PREVIEW", original_preview_flag),
        ("BHF_ENVIRONMENT", original_environment),
    )
    try:
        app = app_module.create_app()
    finally:
        for name, original in feature_env:
            if original is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = original
    server = Server(Config(
        app,
        host=bind_host,
        port=port,
        log_level="warning",
        access_log=False,
    ))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    health_host = "127.0.0.1" if bind_host == "0.0.0.0" else bind_host
    _wait_for_health(f"http://{health_host}:{port}")

    yield base

    server.should_exit = True
    thread.join(timeout=20)
    temporary.cleanup()
    for name, original in (
        ("BHF_CKL_ROOT", original_ckl_root),
        ("BHF_CKL_DATABASE_PATH", original_ckl_database_path),
        *feature_env,
    ):
        if original is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = original
    web_settings.STUDY_DB_PATH = original_db_path
    web_settings.WEB_CONFIG_PATH = original_web_config
    web_settings.TEST_MODE = original_test_mode
    ckl_module._load_default_canonical_library.cache_clear()
    canonical_routes._canonical_library.cache_clear()
