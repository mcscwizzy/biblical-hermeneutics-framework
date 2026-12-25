"""Browser-independent helpers for the Playwright Chromium test suite.

The module starts isolated local application servers with private study
databases, private CKL roots, and explicit feature flags.  It does not import
Selenium or any browser driver so the same server fixture can be reused by
Playwright WebKit and Chromium suites.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import socket
import tempfile
import threading
import time
from pathlib import Path
from typing import Iterator

import requests

from bhf_agent import translation_settings
from bhf_web import settings as web_settings
from tests.support.ckl import prepared_ckl_index
from tests.support.study_db import initialized_database


DEFAULT_RESEARCH_TIMEOUT_MS = 90000


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_for_health(base_url: str, timeout: float = 45) -> None:
    deadline = time.time() + timeout
    last_error: Exception | None = None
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


@contextlib.contextmanager
def isolated_app_server(
    *,
    prefix: str,
    test_mode: bool,
    explorer_enabled: bool,
    editorial_preview_enabled: bool = False,
    environment: str | None = None,
    editorial_preview_paths: tuple[Path, Path, Path] | None = None,
) -> Iterator[str]:
    """Serve an app with isolated data and restore every changed setting."""

    original_db_path = web_settings.STUDY_DB_PATH
    original_web_config = web_settings.WEB_CONFIG_PATH
    original_test_mode = web_settings.TEST_MODE
    original_reader_settings_path = translation_settings.SETTINGS_PATH
    env_names = (
        "BHF_CKL_ROOT",
        "BHF_CKL_DATABASE_PATH",
        "BHF_NARRATIVE_EXPLORER_ENABLED",
        "BHF_LOCAL_EDITORIAL_PREVIEW",
        "BHF_ENVIRONMENT",
    )
    original_env = {name: os.environ.get(name) for name in env_names}

    temporary = tempfile.TemporaryDirectory(prefix=prefix)
    root = Path(temporary.name)
    study_db_path = root / "study.sqlite"
    web_config_path = root / "web-config.json"
    canonical_root = root / "canonical_library"
    server = None
    thread = None
    preview_module = None
    preview_saved: tuple[object, ...] | None = None

    try:
        shutil.copytree(
            Path("framework/canonical_library").resolve(),
            canonical_root,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        os.environ["BHF_CKL_ROOT"] = str(canonical_root)
        os.environ["BHF_CKL_DATABASE_PATH"] = str(prepared_ckl_index())
        os.environ["BHF_NARRATIVE_EXPLORER_ENABLED"] = "1" if explorer_enabled else "0"
        if editorial_preview_enabled:
            os.environ["BHF_LOCAL_EDITORIAL_PREVIEW"] = "1"
            os.environ["BHF_ENVIRONMENT"] = "local"
        else:
            os.environ.pop("BHF_LOCAL_EDITORIAL_PREVIEW", None)
            if environment is None:
                os.environ.pop("BHF_ENVIRONMENT", None)
        if environment is not None:
            os.environ["BHF_ENVIRONMENT"] = environment

        web_settings.STUDY_DB_PATH = study_db_path
        web_settings.WEB_CONFIG_PATH = web_config_path
        web_settings.TEST_MODE = test_mode
        translation_settings.SETTINGS_PATH = root / "reader-settings.json"
        initialized_database(study_db_path)

        if editorial_preview_paths is not None:
            from bhf_web.services import naked_bible_editorial_preview as preview_module

            archive_path, trails_path, verification_path = editorial_preview_paths
            preview_saved = (
                preview_module.ARCHIVE_PATH,
                preview_module.TRAILS_PATH,
                preview_module.VERIFICATION_PATH,
                preview_module._SNAPSHOT_CACHE,
                preview_module._TRAILS_ONLY_CACHE,
            )
            preview_module.ARCHIVE_PATH = Path(archive_path)
            preview_module.TRAILS_PATH = Path(trails_path)
            preview_module.VERIFICATION_PATH = Path(verification_path)
            preview_module._SNAPSHOT_CACHE = None
            preview_module._TRAILS_ONLY_CACHE = None

        import bhf_agent.ckl as ckl_module
        from bhf_web.routes import canonical as canonical_routes

        ckl_module._load_default_canonical_library.cache_clear()
        canonical_routes._canonical_library.cache_clear()

        import bhf_web.app as app_module
        from uvicorn import Config, Server

        port = free_port()
        base = f"http://127.0.0.1:{port}"
        server = Server(
            Config(
                app_module.create_app(),
                host="127.0.0.1",
                port=port,
                log_level="warning",
                access_log=False,
            )
        )
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        wait_for_health(base)

        yield base
    finally:
        if server is not None:
            server.should_exit = True
        if thread is not None:
            thread.join(timeout=120)
        temporary.cleanup()
        if preview_module is not None and preview_saved is not None:
            (
                preview_module.ARCHIVE_PATH,
                preview_module.TRAILS_PATH,
                preview_module.VERIFICATION_PATH,
                preview_module._SNAPSHOT_CACHE,
                preview_module._TRAILS_ONLY_CACHE,
            ) = preview_saved
        for name, value in original_env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        web_settings.STUDY_DB_PATH = original_db_path
        web_settings.WEB_CONFIG_PATH = original_web_config
        web_settings.TEST_MODE = original_test_mode
        translation_settings.SETTINGS_PATH = original_reader_settings_path
        try:
            import bhf_agent.ckl as ckl_module
            from bhf_web.routes import canonical as canonical_routes

            ckl_module._load_default_canonical_library.cache_clear()
            canonical_routes._canonical_library.cache_clear()
        except Exception:  # pragma: no cover - teardown after import failure
            pass
        if thread is not None and thread.is_alive():
            raise RuntimeError(f"Playwright test server {prefix} did not stop before cleanup")


def write_editorial_preview_fixture(root: Path) -> tuple[Path, Path, Path]:
    """Write a private one-draft editorial preview fixture for local tests."""

    root.mkdir(parents=True, exist_ok=True)
    archive_path = root / "editorial-preview-archive.json"
    trails_path = root / "editorial-preview-trails.jsonl"
    verification_path = root / "editorial-preview-verification.jsonl"
    archive = {
        "schema_version": 1,
        "collection_id": "playwright-local-editorial-preview-fixture",
        "archive_url": "https://example.test/archive",
        "episodes": [
            {
                "id": "playwright-test-episode-82",
                "episode_number": 982,
                "title": "Playwright Test Episode: Psalms 82 Draft",
                "publication_date": "2026-12-25",
                "contributors": ["Test Contributor"],
                "speakers": ["Test Speaker"],
                "episode_url": "https://example.test/episodes/playwright-test-82",
                "transcript_url": "https://example.test/transcripts/playwright-test-82.pdf",
                "metadata_verification_status": "test_fixture",
            }
        ],
        "observations": [
            {
                "id": "playwright-psalm-82-draft-observation",
                "episode_id": "playwright-test-episode-82",
                "review_status": "draft",
                "publication_status": "withheld",
                "content_status": "draft",
                "research_domain": "Psalms and Divine Council",
                "research_collection": None,
                "speaker": "Test Speaker",
                "source_locator": "Playwright test transcript, section 1",
                "official_source_url": "https://example.test/episodes/playwright-test-82",
                "original_explanation": (
                    "This isolated local editorial fixture links a draft observation "
                    "to Psalms 82:1 for browser coverage."
                ),
                "short_reader_summary": (
                    "Isolated draft observation anchored to Psalms 82:1."
                ),
                "interpretive_qualifications": [
                    "Test-only draft fixture; not publication eligible."
                ],
                "competing_interpretations": [],
                "comparative_literature": [],
                "evidence_classification": "test_fixture",
                "scripture_relationships": [
                    {
                        "reference": "Psalms 82:1-8",
                        "relationship_type": "related_context",
                        "association_status": "test_fixture",
                    }
                ],
                "phase5d_owner_decisions": [],
                "editorial_review_state": {
                    "publication_eligibility_review": "not_changed"
                },
                "editorial_disposition": {
                    "status": "retained_draft_test_fixture"
                },
                "verification_tasks": [],
            }
        ],
    }
    archive_path.write_text(json.dumps(archive, indent=2), encoding="utf-8")
    trails_path.write_text("", encoding="utf-8")
    verification_path.write_text("", encoding="utf-8")
    return archive_path, trails_path, verification_path


def set_viewport(page, width: int, height: int, mobile: bool = False) -> dict[str, int]:
    """Resize the Playwright page and wait for the app's resize handlers.

    ``mobile`` is accepted for parity with the Selenium viewport helper.  The
    PLAISIO reader applies its mobile layout from the CSS viewport width, so a
    desktop Chromium context at the same width uses the same breakpoints and
    layout as the Chromium mobile emulation path.
    """

    del mobile
    page.set_viewport_size({"width": width, "height": height})
    page.wait_for_function("width => window.innerWidth === width", arg=width)
    page.evaluate(
        """
        () => new Promise((resolve) => {
          requestAnimationFrame(() => requestAnimationFrame(() => resolve(true)));
        })
        """
    )
    metrics = page.evaluate(
        """
        () => ({
          innerWidth: window.innerWidth,
          innerHeight: window.innerHeight,
          clientWidth: document.documentElement.clientWidth,
        })
        """
    )
    assert metrics["innerWidth"] == width, metrics
    assert metrics["clientWidth"] == width, metrics
    assert metrics["innerHeight"] == height, metrics
    return metrics


def open_home(page, base_url: str) -> None:
    """Open the reader and wait for the same readiness signals as Selenium."""

    page.goto(f"{base_url}/", wait_until="load")
    page.locator('[data-testid="reader-passage"]').wait_for(state="attached")
    page.locator("#chapter-reader [data-verse]").first.wait_for(state="attached")
    page.wait_for_selector('html[data-reader-ready="true"]', state="attached")


def set_theme(page, name: str) -> None:
    page.evaluate(
        """
        (theme) => {
          localStorage.setItem("bhf-theme", theme);
          document.documentElement.dataset.theme = theme;
        }
        """,
        name,
    )


def wait_for_panel_animations_idle(page, selector: str = "[data-study-companion]") -> None:
    page.wait_for_function(
        """
        (selector) => {
          const panel = document.querySelector(selector);
          if (!panel) return false;
          return (panel.getAnimations?.() || [])
            .every((animation) => animation.playState !== "running");
        }
        """,
        arg=selector,
    )


def capture_screenshot(page, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(path))
    assert path.is_file() and path.stat().st_size > 0, path
    return path


def select_passage(page, book: str, chapter: str | int) -> None:
    page.select_option('[data-testid="book-select"]', book)
    page.wait_for_function(
        "book => window.BHFStudySelection?.getState?.().book === book",
        arg=book,
    )
    page.select_option('[data-testid="chapter-input"]', str(chapter))
    page.wait_for_function(
        """
        (expected) => {
          const state = window.BHFStudySelection?.getState?.();
          return state?.book === expected.book
            && String(state.chapter) === String(expected.chapter);
        }
        """,
        arg={"book": book, "chapter": str(chapter)},
    )
