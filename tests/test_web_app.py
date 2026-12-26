import asyncio
from contextlib import contextmanager
import json
import os
import re
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote_plus, urlencode
from unittest.mock import patch

from bhf_agent.archaeology import media_can_bundle
from bhf_agent.config import AgentConfig, CanonicalLibraryConfig, ConfigError
from bhf_agent import translation_settings, translation_storage
from bhf_agent.bible import load_kjv_bible
from bhf_agent.models import (
    AgentResult,
    GenreContext,
    QuestionContext,
    ReferenceContext,
    ValidationResult,
)
from bhf_agent.study_db import get_source, initialize_database, list_sources
from bhf_agent.runtime_paths import resolve_runtime_data_paths
from bhf_web.runtime import load_cors_origins, load_runtime_config
from tests.support.study_db import initialized_database

try:
    from bhf_web.app import app, create_app

    HAS_WEB_DEPS = True
except ModuleNotFoundError:
    app = None
    HAS_WEB_DEPS = False


def read_stylesheet_bundle(path: Path) -> str:
    seen = set()

    def load(file_path: Path) -> str:
        resolved = file_path.resolve()
        if resolved in seen:
            return ""
        seen.add(resolved)
        text = file_path.read_text(encoding="utf-8")
        chunks = []
        for line in text.splitlines():
            match = re.match(r'@import url\(["\'](.+)["\']\);', line.strip())
            if match:
                import_path = match.group(1).split("?", 1)[0].split("#", 1)[0]
                chunks.append(load(file_path.parent / import_path))
            else:
                chunks.append(line)
        return "\n".join(chunks)

    return load(path)


@unittest.skip("web model configuration moved out of the runtime surface")
class WebFormTests(unittest.TestCase):
    def test_config_creation_from_form_validates(self):
        defaults = AgentConfig(
            base_url="http://localhost:11434/v1",
            model="llama3.1:8b",
            api_key="local-secret",
        )

        config = config_from_form(
            {
                "profile": "standard",
                "runtime_profile_mode": "full",
                "answer_mode": "teaching",
                "model": "local-model",
                "base_url": "http://localhost:1234/v1",
                "temperature": "0.4",
                "max_tokens": "1024",
                "context_window": "12288",
                "show_method_notes": "on",
                "memory_enabled": "on",
                "session_id": "lesson-1",
                "memory_path": ".bhf/sessions",
                "memory_max_turns": "4",
            },
            defaults,
        )

        self.assertEqual(config.profile, "standard")
        self.assertEqual(config.runtime_profile_mode, "full")
        self.assertEqual(config.answer_mode, "teaching")
        self.assertEqual(config.model, "local-model")
        self.assertEqual(config.base_url, "http://localhost:1234/v1")
        self.assertEqual(config.temperature, 0.4)
        self.assertEqual(config.max_tokens, 1024)
        self.assertEqual(config.context_window, 12288)
        self.assertTrue(config.show_method_notes)
        self.assertTrue(config.memory_enabled)
        self.assertEqual(config.session_id, "lesson-1")
        self.assertEqual(config.memory_max_turns, 4)
        self.assertEqual(config.api_key, "local-secret")

    def test_ask_prompt_values_do_not_enable_memory_by_default(self):
        form_values = form_values_for_ask_prompt(
            {
                "question": "What does John 1 emphasize?",
                "memory_max_turns": "8",
            }
        )

        self.assertNotIn("memory_enabled", form_values)
        self.assertNotIn("session_id", form_values)
        self.assertNotIn("question_scope", form_values)

    def test_ask_prompt_values_preserve_explicit_memory_settings(self):
        form_values = form_values_for_ask_prompt(
            {
                "memory_enabled": "on",
                "session_id": "teacher-session",
            }
        )

        self.assertEqual(form_values["memory_enabled"], "on")
        self.assertEqual(form_values["session_id"], "teacher-session")

    def test_ask_prompt_values_preserve_special_ask_mode_without_scope(self):
        form_values = form_values_for_ask_prompt(
            {
                "ask_mode": "cross_references",
            }
        )

        self.assertNotIn("memory_enabled", form_values)
        self.assertNotIn("question_scope", form_values)

    def test_invalid_form_config_returns_clear_error(self):
        defaults = AgentConfig(
            base_url="http://localhost:11434/v1",
            model="llama3.1:8b",
        )

        with self.assertRaisesRegex(ConfigError, "temperature must be between 0 and 2"):
            config_from_form(
                {
                    "profile": "standard",
                    "answer_mode": "study",
                    "model": "local-model",
                    "base_url": "http://localhost:1234/v1",
                    "temperature": "3",
                    "max_tokens": "1024",
                    "memory_max_turns": "4",
                },
                defaults,
            )

    def test_web_defaults_accept_runtime_profile_mode_env_override(self):
        with patch.dict(
            os.environ,
            {
                "BHF_RUNTIME_PROFILE_MODE": "full",
                "BHF_MODEL": "local-model",
                "BHF_BASE_URL": "http://localhost:1234/v1",
            },
            clear=False,
        ):
            loaded = load_web_defaults(path=Path("/tmp/missing-bhf-web-config.json"))

        self.assertEqual(loaded.config.runtime_profile_mode, "full")

    def test_web_defaults_read_environment_variables(self):
        env = {
            "BHF_BASE_URL": "http://host.docker.internal:11434/v1",
            "BHF_MODEL": "qwen2.5:7b",
            "BHF_PROFILE": "standard",
            "BHF_ANSWER_MODE": "concise",
            "BHF_TEMPERATURE": "0.2",
            "BHF_MAX_TOKENS": "1024",
            "BHF_CONTEXT_WINDOW": "12288",
            "BHF_TIMEOUT_SECONDS": "45",
            "BHF_SHOW_METHOD_NOTES": "false",
            "BHF_MEMORY_ENABLED": "true",
            "BHF_MEMORY_PATH": "/app/.bhf/sessions",
            "BHF_CKL_RETRIEVAL_ENABLED": "false",
            "BHF_CKL_RETRIEVAL_SHADOW_MODE": "true",
        }

        with patch.dict(os.environ, env, clear=False):
            loaded = load_web_defaults(path="/tmp/bhf-web-config-does-not-exist.json")

        config = loaded.config
        self.assertEqual(config.base_url, "http://host.docker.internal:11434/v1")
        self.assertEqual(config.model, "qwen2.5:7b")
        self.assertEqual(config.profile, "standard")
        self.assertEqual(config.answer_mode, "concise")
        self.assertEqual(config.temperature, 0.2)
        self.assertEqual(config.max_tokens, 1024)
        self.assertEqual(config.context_window, 12288)
        self.assertEqual(config.timeout_seconds, 45)
        self.assertFalse(config.show_method_notes)
        self.assertTrue(config.memory_enabled)
        self.assertEqual(config.memory_path, "/app/.bhf/sessions")
        self.assertFalse(config.canonical_library.enabled)
        self.assertTrue(config.canonical_library.shadow_mode)

    def test_web_defaults_load_when_browser_openrouter_key_is_not_set(self):
        env = {
            "LLM_PROVIDER": "openrouter",
            "BHF_BASE_URL": "https://openrouter.ai/api/v1",
            "BHF_MODEL": "google/gemma-4-26b-a4b-it:free",
            "BHF_API_KEY": "",
        }

        with patch.dict(os.environ, env, clear=False):
            loaded = load_web_defaults(path="/tmp/bhf-web-config-does-not-exist.json")

        self.assertEqual(loaded.config.adapter, "openai_compatible")
        self.assertEqual(loaded.config.base_url, "http://localhost:11434/v1")
        self.assertIsNone(loaded.warning)

    def test_web_defaults_hide_browser_openrouter_config_warning(self):
        config_path = Path("/tmp/bhf-browser-openrouter-web-config.json")
        config_path.write_text(
            json.dumps(
                {
                    "adapter": "openrouter",
                    "base_url": "https://openrouter.ai/api/v1",
                    "model": "google/gemma-4-26b-a4b-it:free",
                }
            ),
            encoding="utf-8",
        )
        try:
            loaded = load_web_defaults(path=config_path)
        finally:
            config_path.unlink(missing_ok=True)

        self.assertEqual(loaded.config.adapter, "openai_compatible")
        self.assertIsNone(loaded.warning)

    def test_web_defaults_read_ollama_environment_variables(self):
        env = {
            "LLM_PROVIDER": "ollama",
            "OLLAMA_BASE_URL": "http://ollama:11434",
            "OLLAMA_MODEL": "qwen2.5:0.5b",
            "BHF_PROFILE": "standard",
            "BHF_ANSWER_MODE": "study",
        }

        with patch.dict(os.environ, env, clear=False):
            loaded = load_web_defaults(path="/tmp/bhf-web-config-does-not-exist.json")

        config = loaded.config
        self.assertEqual(config.adapter, "ollama")
        self.assertEqual(config.base_url, "http://ollama:11434")
        self.assertEqual(config.model, "qwen2.5:0.5b")
        self.assertEqual(config.profile, "standard")
        self.assertEqual(config.answer_mode, "study")
        self.assertEqual(config.max_tokens, 2048)
        self.assertEqual(config.context_window, 12288)

    def test_web_defaults_use_360_second_timeout(self):
        loaded = load_web_defaults(path="/tmp/bhf-web-config-does-not-exist.json")

        self.assertEqual(loaded.config.timeout_seconds, 360)

    def test_form_values_override_environment_defaults(self):
        env = {
            "BHF_BASE_URL": "http://host.docker.internal:11434/v1",
            "BHF_MODEL": "qwen2.5:7b",
            "BHF_PROFILE": "standard",
            "BHF_ANSWER_MODE": "study",
        }

        with patch.dict(os.environ, env, clear=False):
            defaults = load_web_defaults(
                path="/tmp/bhf-web-config-does-not-exist.json"
            ).config
            config = config_from_form(
                {
                    "profile": "minimal-7b",
                    "answer_mode": "concise",
                    "model": "form-model",
                    "base_url": "http://localhost:1234/v1",
                    "temperature": "0.1",
                    "max_tokens": "512",
                    "memory_max_turns": "4",
                },
                defaults,
            )

        self.assertEqual(config.base_url, "http://localhost:1234/v1")
        self.assertEqual(config.model, "form-model")
        self.assertEqual(config.profile, "minimal-7b")
        self.assertEqual(config.answer_mode, "concise")
        self.assertEqual(config.timeout_seconds, 360)

    def test_form_can_override_ollama_adapter_for_openai_compatible_endpoint(self):
        defaults = AgentConfig(
            adapter="ollama",
            base_url="http://ollama:11434",
            model="llama3.2:3b",
        )

        config = config_from_form(
            {
                "adapter": "openai_compatible",
                "profile": "minimal-7b",
                "answer_mode": "study",
                "model": "google/gemma-4-e4b",
                "base_url": "http://host.docker.internal:8080/v1",
                "temperature": "0.3",
                "max_tokens": "1024",
                "memory_max_turns": "4",
            },
            defaults,
        )

        self.assertEqual(config.adapter, "openai_compatible")
        self.assertEqual(config.base_url, "http://host.docker.internal:8080/v1")
        self.assertEqual(config.model, "google/gemma-4-e4b")

    def test_transient_form_api_key_is_used_without_becoming_a_form_value(self):
        defaults = AgentConfig(
            base_url="https://openrouter.ai/api/v1",
            model="openai/gpt-4o-mini",
        )

        config = config_from_form(
            {
                "adapter": "openrouter",
                "profile": "minimal-7b",
                "answer_mode": "study",
                "model": "openai/gpt-4o-mini",
                "base_url": "https://openrouter.ai/api/v1",
                "temperature": "0.3",
                "max_tokens": "1024",
                "memory_max_turns": "4",
            },
            defaults,
            transient_api_key="or-secret",
        )

        self.assertEqual(config.api_key, "or-secret")
        self.assertNotIn("api_key", form_values_for_ask_prompt({"model": "test"}))


@unittest.skip("runtime provider and job configuration was removed")
class RuntimeConfigTests(unittest.TestCase):
    @unittest.skipUnless(HAS_WEB_DEPS, "FastAPI dependencies are not installed")
    def test_app_startup_does_not_require_browser_ai_runtime_config(self):
        with patch.dict(os.environ, {}, clear=True):
            test_app = create_app()

        self.assertNotIn("ai", test_app.state.runtime_config)

    def test_runtime_config_defaults_to_same_origin_with_no_api_url(self):
        with patch.dict(os.environ, {}, clear=True):
            runtime = load_runtime_config()

        self.assertEqual(runtime["backendMode"], "same-origin")
        self.assertEqual(runtime["apiBaseUrl"], "")
        self.assertEqual(runtime["backendConfigError"], "")
        self.assertTrue(runtime["asyncJobs"])
        self.assertEqual(runtime["presentationTransport"], "job")
        self.assertTrue(runtime["presentationJobs"])

    def test_same_origin_pwa_does_not_require_an_api_url(self):
        env = {"BHF_RUNTIME_MODE": "pwa", "BHF_BACKEND_MODE": "same-origin"}
        with patch.dict(os.environ, env, clear=True):
            runtime = load_runtime_config()

        self.assertEqual(runtime["mode"], "pwa")
        self.assertEqual(runtime["backendMode"], "same-origin")
        self.assertEqual(runtime["apiBaseUrl"], "")
        self.assertEqual(runtime["backendConfigError"], "")
        self.assertEqual(runtime["presentationTransport"], "job")

    def test_vercel_same_origin_uses_synchronous_ask(self):
        env = {"VERCEL": "1", "BHF_BACKEND_MODE": "same-origin"}
        with patch.dict(os.environ, env, clear=True):
            runtime = load_runtime_config()

        self.assertEqual(runtime["backendMode"], "same-origin")
        self.assertEqual(runtime["apiBaseUrl"], "")
        self.assertEqual(runtime["backendConfigError"], "")
        self.assertFalse(runtime["asyncJobs"])
        self.assertEqual(runtime["presentationTransport"], "synchronous")
        self.assertFalse(runtime["presentationJobs"])

    @unittest.skipUnless(HAS_WEB_DEPS, "FastAPI dependencies are not installed")
    def test_app_health_boots_without_initializing_invalid_job_storage(self):
        from bhf_web.jobs import LazyAskJobStore

        factory_calls = []

        def invalid_store():
            factory_calls.append(True)
            raise RuntimeError("simulated unwritable storage")

        lazy_store = LazyAskJobStore(invalid_store)
        with patch("bhf_web.app.job_store", lazy_store):
            test_app = create_app()

        self.assertEqual(factory_calls, [])
        health = asgi_request("GET", "/api/health", test_app=test_app)
        self.assertEqual(health["status"], 200)
        self.assertEqual(json.loads(health["body"])["status"], "ok")
        reader_shell = asgi_request("GET", "/", test_app=test_app)
        self.assertEqual(reader_shell["status"], 200)
        self.assertEqual(factory_calls, [])

        unavailable = asgi_request(
            "POST",
            "/ask/jobs",
            test_app=test_app,
            data={"question": "What does John 1 mean?"},
        )
        self.assertEqual(unavailable["status"], 503)
        self.assertEqual(
            json.loads(unavailable["body"])["error_category"],
            "job_persistence_unavailable",
        )
        self.assertEqual(len(factory_calls), 1)

    def test_vercel_config_keeps_function_ceiling_above_presentation_deadline(self):
        config = json.loads(Path("vercel.json").read_text(encoding="utf-8"))

        self.assertTrue(config["fluid"])
        self.assertEqual(config["framework"], "fastapi")
        self.assertGreater(
            config["functions"]["bhf_web/app.py"]["maxDuration"],
            30,
        )
        self.assertIn(
            'entrypoint = "bhf_web.app:app"',
            Path("pyproject.toml").read_text(encoding="utf-8"),
        )

    def test_vercel_remote_backend_is_allowed(self):
        env = {
            "VERCEL": "1",
            "BHF_BACKEND_MODE": "remote",
            "BHF_API_BASE_URL": "https://backend.example.com",
        }
        with patch.dict(os.environ, env, clear=True):
            runtime = load_runtime_config()

        self.assertEqual(runtime["backendMode"], "remote")
        self.assertEqual(runtime["backendConfigError"], "")
        self.assertTrue(runtime["asyncJobs"])
        self.assertEqual(runtime["presentationTransport"], "job")
        self.assertTrue(runtime["presentationJobs"])

    def test_remote_pwa_exposes_the_configured_backend(self):
        env = {
            "BHF_RUNTIME_MODE": "pwa",
            "BHF_BACKEND_MODE": "remote",
            "BHF_API_BASE_URL": "https://backend.example.com",
        }
        with patch.dict(os.environ, env, clear=True):
            runtime = load_runtime_config()

        self.assertEqual(runtime["mode"], "pwa")
        self.assertEqual(runtime["backendMode"], "remote")
        self.assertEqual(runtime["apiBaseUrl"], "https://backend.example.com")
        self.assertEqual(runtime["backendConfigError"], "")

    def test_remote_mode_without_api_url_has_deterministic_error(self):
        with patch.dict(os.environ, {"BHF_BACKEND_MODE": "remote"}, clear=True):
            runtime = load_runtime_config()

        self.assertEqual(runtime["backendMode"], "remote")
        self.assertEqual(runtime["apiBaseUrl"], "")
        self.assertEqual(
            runtime["backendConfigError"],
            "BHF_API_BASE_URL is required when BHF_BACKEND_MODE=remote.",
        )
        self.assertEqual(runtime["presentationTransport"], "unavailable")
        self.assertFalse(runtime["presentationJobs"])

    def test_runtime_config_defaults_and_overrides(self):
        env = {
            "BHF_RUNTIME_MODE": "capacitor",
            "BHF_API_BASE_URL": "https://example.com/bhf",
        }

        with patch.dict(os.environ, env, clear=True):
            runtime = load_runtime_config()

        self.assertEqual(runtime["mode"], "capacitor")
        self.assertEqual(runtime["backendMode"], "same-origin")
        self.assertEqual(runtime["apiBaseUrl"], "https://example.com/bhf")
        self.assertNotIn("assistantUrl", runtime)
        self.assertNotIn("ai", runtime)
        self.assertNotIn("providerLabels", runtime)

    def test_cors_origins_are_explicit_and_comma_separated(self):
        origins = load_cors_origins(
            {"BHF_CORS_ORIGINS": "https://one.example, https://two.example/"}
        )
        self.assertEqual(origins, ["https://one.example", "https://two.example"])

        with self.assertRaisesRegex(ValueError, "without paths or wildcards"):
            load_cors_origins({"BHF_CORS_ORIGINS": "*"})

    @unittest.skipUnless(HAS_WEB_DEPS, "FastAPI dependencies are not installed")
    def test_cors_preflight_allows_vercel_origin_and_byo_key_header(self):
        origin = "https://biblical-hermeneutics-framework.vercel.app"
        with patch.dict(os.environ, {"BHF_CORS_ORIGINS": origin}, clear=False):
            cors_app = create_app()

        response = asgi_request(
            "OPTIONS",
            "/ask/jobs",
            test_app=cors_app,
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": (
                    "Accept, Content-Type, X-BHF-OpenRouter-Key, X-BHF-Refresh"
                ),
            },
        )

        self.assertEqual(response["status"], 200)
        self.assertEqual(response["headers"]["access-control-allow-origin"], origin)
        self.assertIn(
            "x-bhf-openrouter-key",
            response["headers"]["access-control-allow-headers"].lower(),
        )

        denied = asgi_request(
            "OPTIONS",
            "/ask/jobs",
            test_app=cors_app,
            headers={
                "Origin": "https://untrusted.example",
                "Access-Control-Request-Method": "POST",
            },
        )
        self.assertEqual(denied["status"], 400)
        self.assertNotIn("access-control-allow-origin", denied["headers"])


class WebAssetTests(unittest.TestCase):
    def test_docker_compose_does_not_hide_generated_ckl_database(self):
        compose = Path("docker-compose.yml").read_text(encoding="utf-8")

        self.assertIn("./.bhf:/app/.bhf-data", compose)
        self.assertIn("BHF_STUDY_DB_PATH: /app/.bhf-data/study.sqlite", compose)
        self.assertIn("BHF_MEMORY_PATH: /app/.bhf-data/sessions", compose)
        self.assertNotIn("./.bhf:/app/.bhf\n", compose)

    def test_container_startup_applies_study_database_migrations(self):
        dockerfile = Path("Dockerfile").read_text(encoding="utf-8")
        entrypoint = Path("scripts/docker-entrypoint.sh").read_text(encoding="utf-8")
        dockerignore = Path(".dockerignore").read_text(encoding="utf-8")

        self.assertIn("COPY . .", dockerfile)
        self.assertIn("ENV BHF_DATA_DIR=/app/.bhf-data", dockerfile)
        self.assertNotIn("ENV BHF_STUDY_DB_PATH=", dockerfile)
        self.assertIn("initialize_database", entrypoint)
        self.assertIn('os.environ["BHF_STUDY_DB_PATH"]', entrypoint)
        self.assertNotIn("data_sources/", dockerignore)

    def test_status_script_collapses_active_panel_after_success(self):
        status_script = Path("bhf_web/static/htmx-status.js").read_text(encoding="utf-8")
        controller_script = Path("bhf_web/static/htmx-lite.js").read_text(encoding="utf-8")

        self.assertIn("function markStatusComplete", status_script)
        self.assertIn('querySelector(".status-active").hidden = true', status_script)
        self.assertIn("stopWaiting();", status_script)
        self.assertNotIn("setRunning(form, submitButton, false);", controller_script)

    def test_status_script_uses_rotating_waiting_text(self):
        script = Path("bhf_web/static/htmx-status.js").read_text(encoding="utf-8")

        self.assertIn("WAITING_MESSAGES", script)
        self.assertIn("Consulting the scrolls...", script)
        self.assertIn("Calling the Schwartz of Solomon...", script)
        self.assertIn("Waiting on the answer...", script)
        self.assertIn("WAITING_MESSAGE_BASE_DELAY_MS", script)
        self.assertIn("Math.random()", script)
        self.assertIn("lastWaitingMessage", script)
        self.assertNotIn("waitingMessageIndex", script)
        self.assertNotIn("The agent is running. Status updates will appear above.", script)
        self.assertNotIn("progress-track", script)
        self.assertNotIn("toFixed(3)", script)

    def test_runtime_browser_has_no_model_job_polling(self):
        controller = Path("bhf_web/static/htmx-lite.js").read_text(encoding="utf-8")
        self.assertNotIn("POLL_INTERVAL_MS", controller)
        self.assertNotIn("BHF_JOB_FLOW", controller)
        self.assertNotIn("/ask", controller)

    def test_runtime_browser_has_no_provider_headers_or_result_polling(self):
        controller = Path("bhf_web/static/htmx-lite.js").read_text(encoding="utf-8")
        http = Path("bhf_web/static/api/http.js").read_text(encoding="utf-8")
        self.assertNotIn("BHFModelSettings", controller)
        self.assertNotIn("X-BHF-OpenRouter-Key", controller)
        self.assertNotIn("/api/study/presentation", controller)
        self.assertNotIn("/ask", controller)
        self.assertIn("error.errorCategory = data.error_category", http)
        self.assertIn("error.serverMessage = data.message", http)

    def test_reader_script_has_study_actions_without_a_context_menu(self):
        script = Path("bhf_web/static/htmx-lite.js").read_text(encoding="utf-8")

        self.assertIn("createStudyAction", script)
        self.assertIn("dispatchStudyAction", script)
        self.assertIn("remove_highlight", script)
        self.assertIn("isContextHighlighted", script)
        self.assertIn("applyVerseStateIndicatorsToReader", script)
        self.assertIn("reader_translation", script)
        self.assertIn("currentChapter?.translation?.id || selectedTranslationId().toUpperCase()", script)
        self.assertIn("ancient_context", script)
        self.assertIn("literary_context", script)
        self.assertIn("cross_references", script)
        self.assertIn("related_ot_themes", script)
        self.assertIn("openMapPanel", script)
        self.assertNotIn("BHF_STUDY_ACTIONS", script)
        self.assertIn("word_study", script)
        self.assertIn("open_map_panel", script)
        self.assertNotIn("reader-context-menu", script)
        self.assertNotIn("contextmenu", script)
        self.assertNotIn("copyContextToClipboard", script)
        self.assertNotIn("studyAction.type === \"maps\"", script)

    def test_reader_initialization_does_not_require_removed_ask_form(self):
        script = Path("bhf_web/static/htmx-lite.js").read_text(encoding="utf-8")

        self.assertNotIn('const askForm = document.querySelector(".ask-form")', script)
        self.assertIn("if (!bookSelect || !chapterSelect || !reader) {", script)

    def test_map_focus_acknowledgment_module_is_in_the_offline_static_shell(self):
        service_worker = Path("bhf_web/static/sw.js").read_text(encoding="utf-8")
        self.assertIn('"/static/maps/MapFocusAcknowledgment.js"', service_worker)

    def test_map_workspace_opens_from_map_panel_events(self):
        reader_script = Path("bhf_web/static/htmx-lite.js").read_text(encoding="utf-8")
        companion_script = Path("bhf_web/static/study-companion.js").read_text(encoding="utf-8")

        self.assertIn('document.addEventListener("bhf:map-panel-opened", () => {', reader_script)
        self.assertIn('activateAppSection("explore");', reader_script)
        self.assertIn('activateWorkspaceTab("maps");', reader_script)
        self.assertIn('typeof window.BHFMaps?.openMapPanel === "function"', companion_script)
        self.assertIn('await window.BHFMaps.openMapPanel(', companion_script)
        self.assertIn("ensureResourceVisible(\n        resourceId,", companion_script)
        self.assertIn("{focus: false}", companion_script)
        self.assertIn("focus: options.focus,", companion_script)
        self.assertIn('currentMode === "explore"', companion_script)
        self.assertIn('await actions?.perform?.("open_map_panel", passageOrBrowseContext);', companion_script)
        map_panel = Path("bhf_web/static/maps/MapPanel.js").read_text(encoding="utf-8")
        self.assertIn("const focusRequest = requestedMapFocus(context);", map_panel)
        self.assertIn("const focusAcknowledgment = acknowledgeMapFocus({", map_panel)
        self.assertIn("return mapController.focusSelection(result.kind, result.item) === true;", map_panel)

    def test_companion_archaeology_cards_open_curated_evidence_details(self):
        router_script = Path("bhf_web/static/resource-router.js").read_text(encoding="utf-8")

        self.assertIn("dataset.archaeologyId", router_script)
        self.assertIn(
            "void openArchaeologyDetail(archaeologyCard.dataset.archaeologyId, archaeologyCard)",
            router_script,
        )
        self.assertIn("openArchaeologyDetail,", router_script)
        self.assertIn("/api/archaeology/items/${encodeURIComponent(normalized)}", router_script)
        self.assertIn("function renderArchaeologyDetail(detail, discoveryRelationship = null)", router_script)
        self.assertIn("What you’re looking at", router_script)
        self.assertIn("Archaeological caution", router_script)

    def test_reader_tabs_render_side_by_side_panes_with_independent_scroll(self):
        script = Path("bhf_web/static/htmx-lite.js").read_text(encoding="utf-8")
        style = read_stylesheet_bundle(Path("bhf_web/static/style.css"))

        self.assertIn("function activeReaderPane()", script)
        self.assertIn("reader.classList.toggle(\"has-multiple-reader-panes\"", script)
        self.assertIn("data-reader-pane", script)
        self.assertIn(".reader-pane-grid", style)
        self.assertIn(".chapter-reader.has-multiple-reader-panes .reader-pane", style)
        self.assertIn("overflow-y: auto;", style)
        self.assertIn("@media (min-width: 721px)", style)
        self.assertIn("grid-template-columns: repeat(2, minmax(0, 1fr));", style)
        self.assertNotIn("syncReaderPaneScroll", script)
        self.assertNotIn("wireReaderPaneScrollSync", script)

        self.assertIn("workspaceTabsForSection", script)
        self.assertIn("syncWorkspaceTabsForSection", script)
        self.assertIn("BHF_TRANSLATION_STORAGE_KEY", script)
        self.assertIn("persistReaderDefaultTranslation", script)
        self.assertIn("/api/settings/reader", script)
        self.assertIn("await persistReaderDefaultTranslation(requestedTranslation)", script)
        self.assertIn("data-reader-translation", script)
        self.assertIn("data-translation-select", script)
        self.assertIn("data-translation-download", script)
        self.assertIn("data-translation-import", script)
        self.assertIn("parseDeviceTranslationXml", script)
        self.assertIn("Device-only XML import", script)
        self.assertIn("cacheApiResponse", script)
        self.assertNotIn('body: formData', script)
        self.assertIn("openTranslationImportDialog", script)
        self.assertIn("data-translation-import-file", script)
        self.assertIn("GitHub source", script)
        self.assertIn("Import Bible", script)
        self.assertIn("data-translation-import-name", script)
        self.assertIn("data-reader-translation-import", script)
        self.assertIn("translation: translationId", script)
        self.assertIn("translation-selector-open", script)
        self.assertIn('new Set(["asv", "kjv"])', script)
        self.assertIn("downloadTranslationFromGithub", script)
        self.assertIn("setActiveWorkspaceTab", script)
        self.assertIn("applyWorkspaceExpansion(false);", script)
        self.assertNotIn("bhf-workspace-expanded", script)
        self.assertNotIn("readWorkspaceExpansionPreference", script)
        self.assertNotIn("data-workspace-drawer-toggle", script)
        self.assertNotIn("data-workspace-collapse-toggle", script)
        self.assertIn("revealAnswerPanel(answerPanel);", script)
        self.assertIn("const TABLET_BREAKPOINT", script)
        self.assertIn("function isCompactViewport()", script)
        self.assertIn("function renderWordStudyResult", script)
        self.assertIn("function renderWordStudyScholar", script)
        self.assertIn("BHF_AUTO_ORGANIZED_CONTEXT_ACTIONS", script)
        self.assertNotIn('presentation: "ai"', script)
        self.assertIn("shouldAutoOrganizeContext", script)
        self.assertNotIn("Explain in Context", script)
        self.assertIn("Scholar View", script)
        self.assertIn("word_study_prompt_context", script)
        self.assertIn("data-word-study-position", script)
        self.assertIn("function wireWordStudyChoiceControls", script)
        self.assertIn("function renderWordStudyTranslation", script)
        self.assertIn("function wordStudyLanguageAttributes", script)
        self.assertIn("original text’s reading order", script)
        self.assertIn("word_position: studyAction.wordPosition", script)
        self.assertIn("surface_form: studyAction.surfaceForm", script)
        self.assertNotIn("handleContextSubmenuHover", script)
        self.assertNotIn("openContextSubmenu", script)
        self.assertNotIn('menu.style.left = "8px";', script)

    def test_reader_script_persists_and_restores_last_local_location(self):
        script = Path("bhf_web/static/htmx-lite.js").read_text(encoding="utf-8")

        self.assertIn('READER_LOCATION_STORAGE_KEY = "bhf-reader-location"', script)
        self.assertIn('READER_LOCATION_METADATA_ID = "reader-location"', script)
        self.assertIn("loadSavedReaderLocation", script)
        self.assertIn("restoreSavedReaderLocation", script)
        self.assertIn("rememberVisibleReaderVerse", script)
        self.assertIn('put("metadata", {', script)
        self.assertIn('localStorage.setItem(READER_LOCATION_STORAGE_KEY', script)

        study_script = Path("bhf_web/static/htmx-study-panels.js").read_text(encoding="utf-8")
        self.assertIn("/api/highlights", study_script)
        self.assertIn("removeHighlightsForContext", study_script)
        self.assertIn("saveLatestStudy", study_script)
        self.assertIn("data-device-study", Path("bhf_web/templates/partials/answer.html").read_text(encoding="utf-8"))
        self.assertIn("loadSavedStudies", study_script)
        self.assertIn("formatReference", study_script)
        self.assertIn("prettyStudyType", study_script)
        self.assertIn("savePersonalStudyNotes", study_script)
        self.assertIn("contextPresentationMarkdown", script)
        self.assertIn("data-deterministic-save", script)

        search_script = Path("bhf_web/static/htmx-search.js").read_text(encoding="utf-8")
        self.assertIn("submitBibleSearch", search_script)
        self.assertNotIn("runBibleSearchFallback", search_script)
        self.assertNotIn("syncBibleSearchConfig", search_script)
        self.assertIn("renderBibleSearchResults", search_script)
        self.assertIn("handleBibleSearchResultAction", search_script)

    def test_commentary_selection_marks_notes_without_scrolling_the_reader(self):
        script = Path("bhf_web/static/commentary.js").read_text(encoding="utf-8")

        self.assertIn('element.classList.toggle("is-focused", relevant)', script)
        self.assertNotIn("scrollIntoView", script)

    def test_reader_mode_uses_browser_native_verse_speech_with_cleanup(self):
        script = Path("bhf_web/static/htmx-lite.js").read_text(encoding="utf-8")
        index_html = Path("bhf_web/templates/index.html").read_text(encoding="utf-8")
        style = read_stylesheet_bundle(Path("bhf_web/static/style.css"))

        self.assertIn("data-reader-speech-controls", index_html)
        self.assertIn("data-reader-speech-listen", index_html)
        self.assertIn("data-reader-speech-pause", index_html)
        self.assertIn("data-reader-speech-stop", index_html)
        self.assertIn("data-reader-speech-rate", index_html)
        self.assertIn("data-reader-speech-voice", index_html)
        self.assertIn("data-reader-speech-auto-next", index_html)
        self.assertIn('READER_SPEECH_RATE_STORAGE_KEY = "bhf-reader-speech-rate"', script)
        self.assertIn('READER_SPEECH_VOICE_STORAGE_KEY = "bhf-reader-speech-voice"', script)
        self.assertIn('READER_SPEECH_AUTO_NEXT_STORAGE_KEY = "bhf-reader-speech-auto-next"', script)
        self.assertIn("window.speechSynthesis", script)
        self.assertIn("window.SpeechSynthesisUtterance", script)
        self.assertIn("function supportsReaderSpeech()", script)
        reader_speech_start = script.split("function startReaderSpeech()", 1)[1].split(
            "function startReaderSpeechAtIndex", 1
        )[0]
        self.assertIn("startReaderSpeechAtIndex(0);", reader_speech_start)
        self.assertNotIn("getVisibleReaderVerse", reader_speech_start)
        self.assertIn("utterance.text = verse.text", script)
        self.assertNotIn("chapterReader.innerText", script)
        self.assertIn("function stopReaderSpeech(", script)
        self.assertIn("readerSpeechSession += 1", script)
        self.assertIn("scheduleReaderSpeechStartCheck", script)
        self.assertIn("Speech did not begin.", script)
        self.assertIn("window.speechSynthesis.resume();", script)
        self.assertIn("function refreshReaderSpeechVoices()", script)
        self.assertIn("utterance.voice = selectedVoice", script)
        self.assertIn("function initializeReaderMediaSession()", script)
        self.assertIn('setReaderMediaSessionAction("play"', script)
        self.assertIn('setReaderMediaSessionAction("pause"', script)
        self.assertIn('setReaderMediaSessionAction("stop"', script)
        self.assertIn("new window.MediaMetadata", script)
        self.assertIn("readerSpeechContinuationToken", script)
        self.assertIn("goToNextChapter({readerSpeechContinuationToken: continuationToken})", script)
        self.assertIn(
            "stopReaderSpeech({preserveReaderSpeechContinuation: shouldResumeReaderSpeech});",
            script,
        )
        self.assertRegex(
            script,
            r"function applyReaderMode[\s\S]*?if \(!nextEnabled\) \{\n    stopReaderSpeech\(\);",
        )
        self.assertIn(".reader-speech-controls", style)
        self.assertIn("body.reader-mode .passage-action-strip,", style)
        self.assertIn("bottom: max(32px, calc(20px + env(safe-area-inset-bottom)));", style)
        self.assertIn(".verse.is-speaking", style)

        map_script = Path("bhf_web/static/maps/MapPanel.js").read_text(encoding="utf-8")
        self.assertIn("renderSelectedMarker", map_script)
        self.assertIn("buildCautionNote", map_script)
        self.assertIn("renderSelectedRoute", map_script)
        self.assertIn("buildRouteCautionNote", map_script)
        self.assertIn("loadRoutesForPassage", map_script)
        self.assertIn("applyRequestedMapFocus", map_script)
        self.assertIn("focusPlaceId", map_script)
        self.assertIn("focusRouteId", map_script)
        self.assertNotIn("data-companion-land-section", index_html)
        self.assertNotIn("Did You Know?", index_html)
        self.assertNotIn('data-companion-resource="places_locations"', index_html)
        companion_router = Path("bhf_web/static/resource-router.js").read_text(encoding="utf-8")
        companion_support = Path("bhf_web/static/study-companion.js").read_text(encoding="utf-8")
        self.assertIn('"places_locations"', companion_support)
        self.assertIn('"places_locations"', companion_router)
        self.assertNotIn("data-companion-significance-section", index_html)
        discoveries_script = Path("bhf_web/static/companion-discoveries.js").read_text(encoding="utf-8")
        self.assertIn('"walk_the_land"', discoveries_script)
        self.assertNotIn('"why_it_matters"', discoveries_script)
        geography_script = Path("bhf_web/static/companion-places-locations.js").read_text(encoding="utf-8")
        self.assertIn('"direct Scripture anchor"', geography_script)
        self.assertIn('"locations", "maps", "canonical"', geography_script)
        companion_script = Path("bhf_web/static/study-companion.js").read_text(encoding="utf-8")
        self.assertIn("mapFocus", companion_script)
        self.assertIn("renderSelectedHistoricalLayer", map_script)
        self.assertIn("buildHistoricalLayerCautionNote", map_script)
        self.assertIn("loadHistoricalLayers", map_script)
        self.assertIn("saveCurrentMapStudy", map_script)
        self.assertIn("renderSavedMapStudies", map_script)
        self.assertIn("openSavedMapStudy", map_script)
        self.assertIn("buildCurrentMapStudyPayload", Path("bhf_web/static/maps/MapPanelStateHelpers.js").read_text(encoding="utf-8"))
        self.assertIn("getCurrentMapSelection", Path("bhf_web/static/maps/MapPanelStateHelpers.js").read_text(encoding="utf-8"))
        self.assertIn("normalizeHistoricalPeriod", Path("bhf_web/static/maps/MapPanelStateHelpers.js").read_text(encoding="utf-8"))

        map_content_script = Path("bhf_web/static/maps/MapPanelContent.js").read_text(encoding="utf-8")
        self.assertIn("renderRelatedVerses", map_content_script)
        self.assertIn("renderRelatedPassages", map_content_script)
        self.assertIn("renderRelatedPassagesList", map_content_script)
        self.assertIn("addCurrentMapNote", map_script)
        self.assertIn("reset_map_view", map_script)
        self.assertIn("renderSourceAttribution", map_content_script)
        self.assertIn("map-attribution", map_content_script)
        map_text_script = Path("bhf_web/static/maps/MapPanelText.js").read_text(encoding="utf-8")
        self.assertIn("/sources/", map_text_script)
        self.assertNotIn("compare_archaeology", map_script)
        self.assertNotIn("setArchaeologyVisibility", map_script)
        self.assertNotIn("setManuscriptVisibility", map_script)
        self.assertNotIn("loadArchaeologyForPassage", map_script)
        self.assertNotIn("loadManuscriptsForPassage", map_script)
        bible_map_script = Path("bhf_web/static/maps/BibleMap.js").read_text(encoding="utf-8")
        self.assertIn("map-entity-marker", bible_map_script)
        self.assertIn("DEFAULT_TILE_URL", bible_map_script)
        self.assertIn("World_Street_Map", bible_map_script)
        self.assertIn("options.tileUrl || DEFAULT_TILE_URL", bible_map_script)
        self.assertNotIn("tile.openstreetmap.org/{z}/{x}/{y}.png", bible_map_script)
        self.assertIn("entityMarkerIcon", bible_map_script)
        self.assertIn("placeLayers.set(marker.id, leafletMarker)", bible_map_script)
        self.assertIn("placeLayer.openPopup()", bible_map_script)
        self.assertIn("route?.openPopup?.()", bible_map_script)
        self.assertIn("layer?.layer?.openPopup?.()", bible_map_script)
        self.assertIn("setSelectedSearchResult", map_script)
        self.assertIn("setRouteVisibility(true)", map_script)
        self.assertIn("setHistoricalLayerVisibility(result.item.id, true)", map_script)
        self.assertIn("setPoliticalContextLayerVisibility(result.item.id, true)", map_script)
        journey_data_script = Path("bhf_web/static/maps/JourneyMapData.js").read_text(encoding="utf-8")
        journey_index = Path("frontend/src/data/journeys/index.js").read_text(encoding="utf-8")
        journey_validation = Path("frontend/src/data/journeys/validateJourney.js").read_text(encoding="utf-8")
        journey_abraham = Path("frontend/src/data/journeys/abraham.json").read_text(encoding="utf-8")
        journey_exodus = Path("frontend/src/data/journeys/exodus.json").read_text(encoding="utf-8")
        journey_paul_rome = Path("frontend/src/data/journeys/paul-rome-voyage.json").read_text(encoding="utf-8")
        archaeology_index = Path("frontend/src/data/archaeology/index.js").read_text(encoding="utf-8")
        archaeology_validation = Path("frontend/src/data/archaeology/validateArchaeology.js").read_text(encoding="utf-8")
        archaeology_sites = Path("frontend/src/data/archaeology/archaeologySites.json").read_text(encoding="utf-8")
        archaeology_artifacts = Path("frontend/src/data/archaeology/artifacts.json").read_text(encoding="utf-8")
        archaeology_reports = Path("frontend/src/data/archaeology/excavationReports.json").read_text(encoding="utf-8")
        archaeology_museums = Path("frontend/src/data/archaeology/museums.json").read_text(encoding="utf-8")
        map_layer_index = Path("frontend/src/data/mapLayers/index.js").read_text(encoding="utf-8")
        map_layer_validation = Path("frontend/src/data/mapLayers/validateMapLayer.js").read_text(encoding="utf-8")
        map_layer_cities = Path("frontend/src/data/mapLayers/ancientCities.json").read_text(encoding="utf-8")
        map_layer_regions = Path("frontend/src/data/mapLayers/biblicalRegions.json").read_text(encoding="utf-8")
        map_layer_rivers = Path("frontend/src/data/mapLayers/rivers.json").read_text(encoding="utf-8")
        map_layer_mountains = Path("frontend/src/data/mapLayers/mountains.json").read_text(encoding="utf-8")
        map_layer_routes = Path("frontend/src/data/mapLayers/tradeRoutes.json").read_text(encoding="utf-8")
        map_layer_kingdoms = Path("frontend/src/data/mapLayers/kingdoms.json").read_text(encoding="utf-8")
        map_layer_kingdoms_static = Path("bhf_web/static/data/mapLayers/kingdoms.json").read_text(encoding="utf-8")
        self.assertFalse(Path("bhf_web/static/maps/Map3DPanel.js").exists())
        self.assertIn("loadJourneyCatalog", journey_data_script)
        self.assertIn("JOURNEY_DATA_BASE_PATHS", journey_data_script)
        self.assertIn("MAP_LAYER_FILES", journey_data_script)
        self.assertIn("loadMapLayerCatalog", journey_data_script)
        self.assertIn("journeyMatchesFilters", journey_data_script)
        self.assertIn("/static/data/journeys", journey_data_script)
        self.assertIn("/static/data/mapLayers", journey_data_script)
        self.assertNotIn("Cesium", journey_data_script)
        self.assertNotIn("/frontend/src/data/journeys", journey_data_script)
        self.assertNotIn("/frontend/src/data/mapLayers", journey_data_script)
        self.assertIn("loadSupplementalMapData", map_script)
        self.assertIn("selectedJourneyId", map_script)
        self.assertIn("renderJourneySidebar", map_script)
        self.assertIn("selectJourneyStop", map_script)
        self.assertIn("refreshBrowseMapResults", map_script)
        self.assertIn("placeResult: { markers: [] }", map_script)
        self.assertNotIn("setReferenceLayerVisibility", map_script)
        self.assertIn("setJourney(journey)", bible_map_script)
        self.assertIn("journeyStopIcon", bible_map_script)
        self.assertIn("referencePointIcon", bible_map_script)
        self.assertIn("renderJourneyStopPopup", bible_map_script)
        self.assertIn("renderReferenceFeaturePopup", bible_map_script)
        self.assertNotIn("loadCesiumAssets", map_script)
        self.assertNotIn("applyCesiumIonToken", map_script)
        self.assertNotIn("createWorldTerrain", map_script)
        self.assertNotIn("Terrain.fromWorldTerrain", map_script)
        self.assertNotIn("PLAYBACK_SPEEDS", map_script)
        self.assertNotIn("currentStopIndex", map_script)
        self.assertNotIn("isPlaying", map_script)
        self.assertNotIn("playPlayback", map_script)
        self.assertNotIn("restartPlayback", map_script)
        self.assertNotIn("schedulePlaybackAdvance", map_script)
        self.assertIn("selectedJourneySegmentId", map_script)
        self.assertNotIn("data-map-journey-search", map_script)
        self.assertNotIn("data-map-journey-filter-testament", map_script)
        self.assertNotIn("data-map-reference-layer-controls", map_script)
        self.assertIn("openPassageReference", map_script)
        self.assertIn("applyTimelineOptions", map_script)
        self.assertIn("timelinePeriodOptions", map_script)
        self.assertIn("period_options", map_script)
        self.assertIn("ARCHAEOLOGY_FILES", archaeology_index)
        self.assertIn("loadArchaeologyCatalog", archaeology_index)
        self.assertIn("loadArchaeologySites", archaeology_index)
        self.assertIn("loadArchaeologyArtifacts", archaeology_index)
        self.assertIn("validateArchaeologySite", archaeology_validation)
        self.assertIn("validateArchaeologyArtifact", archaeology_validation)
        self.assertIn("Established", archaeology_validation)
        self.assertIn("\"id\": \"jerusalem\"", archaeology_sites)
        self.assertIn("\"id\": \"capernaum\"", archaeology_sites)
        self.assertIn("\"id\": \"tel-dan-stele\"", archaeology_artifacts)
        self.assertIn("\"id\": \"james-ossuary\"", archaeology_artifacts)
        self.assertIn("\"siteId\": \"qumran\"", archaeology_artifacts)
        self.assertIn("\"siteId\": \"jerusalem\"", archaeology_reports)
        self.assertIn("\"id\": \"israel-museum\"", archaeology_museums)
        self.assertIn("\"id\": \"private-collection\"", archaeology_museums)
        self.assertIn("validateJourney", journey_index)
        self.assertIn("loadJourneys", journey_index)
        self.assertIn("defaultJourneyId", journey_index)
        self.assertIn("JOURNEY_FILES", journey_index)
        self.assertIn("collectFacetList", journey_index)
        self.assertIn("categories", journey_index)
        self.assertIn("eras", journey_index)
        self.assertIn("testaments", journey_index)
        self.assertIn("tags", journey_index)
        self.assertIn("MAP_LAYER_FILES", map_layer_index)
        self.assertIn("loadMapLayerCatalog", map_layer_index)
        self.assertIn("mapLayersById", map_layer_index)
        self.assertIn("validateMapLayer", map_layer_index)
        self.assertIn("type must be points, lines, or polygons", map_layer_validation)
        self.assertIn("\"id\": \"ancient-cities\"", map_layer_cities)
        self.assertIn("\"id\": \"biblical-regions\"", map_layer_regions)
        self.assertIn("\"id\": \"rivers\"", map_layer_rivers)
        self.assertIn("\"id\": \"mountains\"", map_layer_mountains)
        self.assertIn("\"id\": \"trade-routes\"", map_layer_routes)
        self.assertIn("\"id\": \"kingdoms\"", map_layer_kingdoms)
        self.assertIn("\"id\": \"egypt\"", map_layer_kingdoms)
        self.assertIn("\"id\": \"canaanite-city-states\"", map_layer_kingdoms)
        self.assertIn("\"id\": \"philistia\"", map_layer_kingdoms)
        self.assertIn("\"id\": \"aram-damascus\"", map_layer_kingdoms)
        self.assertIn("\"id\": \"greece\"", map_layer_kingdoms)
        self.assertIn("\"id\": \"rome\"", map_layer_kingdoms)
        self.assertIn("\"summary\": \"A recurring imperial and refuge backdrop across the biblical story.\"", map_layer_kingdoms)
        self.assertIn("\"id\": \"egypt\"", map_layer_kingdoms_static)
        self.assertIn("\"id\": \"rome\"", map_layer_kingdoms_static)
        self.assertNotIn("renderSelectedReferenceFeature", map_script)
        self.assertIn("layer.summary || layer.description", map_content_script)
        self.assertIn("layerItem.summary || layerItem.description", Path("bhf_web/static/maps/MapPopups.js").read_text(encoding="utf-8"))
        self.assertIn("stops must be a non-empty array", journey_validation)
        self.assertIn("testament should be a string if provided", journey_validation)
        self.assertIn("duplicate stop id", journey_validation)
        self.assertIn("duplicate segment id", journey_validation)
        self.assertIn("has non-numeric order", journey_validation)
        self.assertIn("\"id\": \"abraham\"", journey_abraham)
        self.assertIn("\"ur-to-haran\"", journey_abraham)
        self.assertIn("\"category\": \"Patriarchs\"", journey_abraham)
        self.assertIn("\"testament\": \"Old Testament\"", journey_abraham)
        self.assertIn("\"exodus\"", journey_exodus)
        self.assertIn("\"paul-rome-voyage\"", journey_paul_rome)
        self.assertIn("\"order\": 1", journey_abraham)
        self.assertIn("\"modernLocation\"", journey_abraham)
        index_html = Path("bhf_web/templates/index.html").read_text(encoding="utf-8")
        self.assertNotIn("window.BHFCesiumIonToken =", index_html)
        self.assertNotIn("Map3DPanel.js", index_html)
        self.assertNotIn("workspace-tab-journey", index_html)
        self.assertNotIn("workspace-pane-journey", index_html)
        self.assertIn("data-companion-route", Path("bhf_web/static/study-companion.js").read_text(encoding="utf-8"))
        self.assertIn('"maps"', Path("bhf_web/static/resource-router.js").read_text(encoding="utf-8"))
        self.assertIn("data-map-search-query", index_html)
        self.assertIn("data-map-search-kind", index_html)
        self.assertIn("data-map-search-submit", index_html)
        self.assertNotIn("data-map-reference-layer-controls", index_html)
        self.assertNotIn("Reference layers", index_html)
        self.assertNotIn("data-journey-", index_html)
        self.assertNotIn("journey-modal", index_html)
        self.assertNotIn("journey-panel-modal-host", index_html)
        self.assertNotIn("data-workspace-drawer-close", index_html)
        self.assertNotIn("workspace-panel-actions", index_html)
        self.assertNotIn("workspace-mobile-minimize", index_html)
        self.assertNotIn("data-workspace-collapse-toggle", index_html)
        self.assertIn("data-workspace-tab-bar", index_html)
        self.assertIn('aria-label="Workspace tabs"', index_html)
        self.assertIn("data-reader-translation", index_html)
        self.assertIn("data-reader-translation-import", index_html)
        self.assertIn("translation-import-button", index_html)
        self.assertIn("Loading translations...", index_html)
        self.assertIn("static_asset('/style.css') }}?v=20260906a", index_html)
        self.assertIn("static_asset('/htmx-lite.js') }}?v=20260906a", index_html)

    def test_map_surface_has_only_deterministic_map_actions(self):
        map_script = Path("bhf_web/static/maps/MapPanel.js").read_text(encoding="utf-8")
        htmx_script = Path("bhf_web/static/htmx-lite.js").read_text(encoding="utf-8")
        map_text_script = Path("bhf_web/static/maps/MapPanelText.js").read_text(encoding="utf-8")
        map_content_script = Path("bhf_web/static/maps/MapPanelContent.js").read_text(encoding="utf-8")
        workspace_style = Path("bhf_web/static/styles/workspace.css").read_text(encoding="utf-8")
        companion_style = Path("bhf_web/static/styles/companion.css").read_text(encoding="utf-8")
        utilities_style = Path("bhf_web/static/styles/utilities.css").read_text(encoding="utf-8")

        self.assertIn("loadMapCatalog", map_script)
        self.assertIn("loadRoutesForPassage", map_script)
        self.assertIn("openPassageReference", map_script)
        self.assertNotIn("requestMapAIFallback", map_script)
        self.assertNotIn("Asking BHF", map_script)
        self.assertNotIn("map-ai-answer-panel", htmx_script)
        self.assertNotIn("map-ai-status-panel", htmx_script)
        self.assertNotIn("requestMapAIFallback", htmx_script)
        self.assertNotIn("Ask about this passage", map_text_script)
        self.assertIn("data-map-open-passage", map_text_script)
        self.assertNotIn("data-passage-shortcut", map_text_script)
        self.assertNotIn("text-only geography fallback below", map_content_script)
        self.assertIn("Click a marker or route", map_content_script)
        self.assertNotIn("map-ai-", workspace_style)
        self.assertNotIn("map-ai-", companion_style)
        self.assertNotIn("map-ai-", utilities_style)

    def test_map_styles_cover_entity_icons_and_mobile_panel_layout(self):
        style = read_stylesheet_bundle(Path("bhf_web/static/style.css"))

        self.assertIn(".map-entity-marker", style)
        self.assertIn(".map-entity-marker--place", style)
        self.assertNotIn(".map-entity-marker--archaeology", style)
        self.assertNotIn(".map-entity-marker--manuscript", style)
        self.assertIn(".map-shortcut", style)
        self.assertIn(".map-details-card .compact", style)
        self.assertIn(".map-details-column.is-mobile-open", style)
        self.assertIn("position: static;", style)
        self.assertIn("@media (max-width: 680px)", style)
        self.assertIn(".map-panel-body {\n    gap: 10px;", style)
        self.assertIn(".map-details-panel,\n  .saved-map-study {\n    padding: 12px;", style)
        self.assertIn(".map-journey-panel", style)
        self.assertIn(".map-reference-panel", style)
        self.assertIn(".map-journey-stop", style)
        self.assertIn(".map-reference-point", style)
        self.assertIn(".map-journey-list-item.is-selected", style)
        self.assertNotIn(".journey-stage", style)
        self.assertNotIn(".cesium-widget", style)
        self.assertIn(".workspace-tab-bar", style)
        self.assertIn(".workspace-tab[aria-selected=\"true\"]", style)
        self.assertIn(".canonical-browser-panel", style)
        self.assertIn(".canonical-browser-layout", style)
        self.assertIn(".canonical-result-card", style)
        self.assertIn(".canonical-object-badge", style)
        self.assertIn(".canonical-context-details", style)
        self.assertIn(".answer-canonical-context", style)
        self.assertIn(".scripture-link", style)
        self.assertIn(".scripture-link.canonical-detail-item {\n  border-color: var(--border-strong);\n  background: var(--surface);\n  color: var(--page-text);", style)
        self.assertIn('html[data-theme="dark"] .scripture-link.canonical-detail-item {\n  border-color: var(--border-strong);', style)
        self.assertIn(".canonical-note-links", style)
        self.assertIn(".word-study-facts", style)
        self.assertIn(".word-study-scholar", style)
        self.assertIn(".word-study-key-values", style)
        self.assertIn(".word-study-choice", style)
        self.assertIn(".word-study-translation", style)
        self.assertIn(".word-study-order-note", style)
        self.assertIn(".word-study-source-word", style)
        self.assertIn('html[data-theme="dark"] .word-study-fact span', style)
        self.assertIn(".translation-selector-overlay {\n  position: fixed;", style)
        self.assertIn("z-index: 1000;", style)
        self.assertIn("align-items: center;", style)
        self.assertIn("body.translation-selector-open", style)
        self.assertIn(".translation-import-field", style)
        self.assertIn(".translation-import-actions", style)
        self.assertIn(".search-badge--muted", style)
        self.assertIn("box-shadow: 0 12px 24px rgb(26 42 56 / 6%);", style)
        self.assertIn("position: sticky;", style)
        self.assertIn("position: fixed;", style)
        self.assertNotIn(".workspace-panel-actions", style)
        self.assertNotIn(".workspace-mobile-minimize", style)
        self.assertNotIn(".workspace-tab-bar::after", style)
        self.assertNotIn("max-height: 50vh;", style)
        self.assertIn("body.workspace-expanded .workspace-pane[data-workspace-pane=\"ask\"] {\n    overflow-y: auto;", style)
        self.assertIn("body.workspace-expanded .answer-panel {\n    max-height: none;\n    height: auto;\n    overflow: visible;", style)
        self.assertIn('html[data-theme="dark"] .verse-number {\n  color: #f1f8ff;', style)
        self.assertNotIn(".context-menu", style)
        self.assertIn(".map-passage-chip", style)
        self.assertIn(".map-journey-passage-row", style)
        self.assertNotIn(".journey-modal", style)
        self.assertNotIn(".journey-playback-card", style)
        self.assertNotIn(".journey-progress-track", style)
        self.assertNotIn(".journey-progress-value", style)


class SourceRegistryTests(unittest.TestCase):
    def test_sources_are_seeded_and_resolve_attribution(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "study.sqlite"
            initialized_database(db_path)
            sources = list_sources(path=db_path)

            self.assertGreaterEqual(len(sources), 1)
            source = get_source(sources[0]["id"], path=db_path)
            self.assertIn("reference_count", source)
            self.assertIn("references", source)
            self.assertGreaterEqual(source["reference_count"], 0)


@unittest.skipUnless(HAS_WEB_DEPS, "FastAPI test dependencies are not installed")
class WebAppTests(unittest.TestCase):
    def setUp(self):
        assert app is not None
        obsolete_runtime_ai_tests = (
            self._testMethodName.startswith("test_post_ask")
            or self._testMethodName.startswith("test_completed_ai")
            or self._testMethodName.startswith("test_ask_job")
            or self._testMethodName.startswith("test_missing_ask")
            or self._testMethodName.startswith("test_ask_result")
            or "reader_job" in self._testMethodName
            or self._testMethodName.startswith("test_bible_search_fallback")
            or self._testMethodName == "test_bible_search_route_flags_topic_fallback_for_no_hit"
            or self._testMethodName == "test_llm_health_route_reports_provider_status"
            or self._testMethodName == "test_runtime_storage_diagnostics_are_available_only_in_debug_mode"
        )
        if obsolete_runtime_ai_tests:
            self.skipTest("obsolete web runtime inference test")

    @contextmanager
    def installed_kjv(self):
        with tempfile.TemporaryDirectory() as tmpdir, patch.object(translation_storage, "TRANSLATIONS_PATH", Path(tmpdir)):
            translation_storage.write_json_atomic(Path(tmpdir) / "kjv.json", load_kjv_bible())
            translation_storage.write_json_atomic(
                Path(tmpdir) / "kjv.metadata.json",
                {
                    "translation_id": "kjv",
                    "name": "King James Version",
                    "source_type": "beblia_xml",
                    "source_url": "https://raw.githubusercontent.com/Beblia/Holy-Bible-XML-Format/master/EnglishKJBible.xml",
                    "source_repository": "https://github.com/Beblia/Holy-Bible-XML-Format",
                    "installed_at": "2026-07-17T00:00:00Z",
                    "source_sha256": "test",
                    "normalized_sha256": "test",
                    "book_count": 66,
                    "chapter_count": 1189,
                    "verse_count": 31103,
                    "license_status": "public_domain_us",
                    "third_party": True,
                    "private_local_install": False,
                },
            )
            yield

    def test_get_index_returns_200(self):
        response = asgi_request("GET", "/")

        self.assertEqual(response["status"], 200)
        self.assertIn("<title>PLAISIO · Scripture in context</title>", response["body"])
        self.assertIn("Biblical Hermeneutics Framework", response["body"])
        self.assertNotIn("BHF ASV Reader", response["body"])
        self.assertIn("BHFRuntimeConfig", response["body"])
        self.assertIn("manifest.webmanifest", response["body"])
        self.assertIn("apple-touch-icon", response["body"])
        self.assertIn('name="mobile-web-app-capable" content="yes"', response["body"])
        self.assertIn('name="apple-mobile-web-app-capable" content="yes"', response["body"])
        self.assertIn('name="apple-mobile-web-app-title" content="PLAISIO"', response["body"])
        self.assertIn("pwa.js", response["body"])
        self.assertIn("data-reader-translation", response["body"])
        self.assertIn('data-default-translation="kjv"', response["body"])
        self.assertIn("translation-import-button", response["body"])
        self.assertIn("Loading translations...", response["body"])
        self.assertIn("Scripture", response["body"])
        for removed_reader_control in (
            "data-commentary-availability-filter",
            "data-commentary-category-filter",
            "data-commentary-entity-filter",
            "data-commentary-period-filter",
            "reader-search-context-filter",
            "All BHF Context",
            "All evidence types",
            "commentary_entity",
            "commentary_period",
            "commentary-search-results",
            "commentary-search-summary",
            "commentary-search-status",
            "commentary-search-results-body",
        ):
            self.assertNotIn(removed_reader_control, response["body"])
        self.assertNotIn("desktop-reader-controls-trigger", response["body"])
        self.assertIn("reader-controls-trigger", response["body"])
        self.assertIn("workspace-expand-toggle", response["body"])
        self.assertIn(">Settings<", response["body"])
        self.assertIn("data-workspace-tab-bar", response["body"])
        self.assertIn("workspace-tab-context", response["body"])
        self.assertIn("workspace-pane-context", response["body"])
        self.assertIn("book-select", response["body"])
        self.assertIn("data-theme-toggle", response["body"])
        self.assertNotIn("reader-context-menu", response["body"])
        self.assertNotIn("data-context-action", response["body"])
        self.assertNotIn('data-passage-action="more"', response["body"])
        self.assertIn('data-workspace-tab="maps"', response["body"])
        self.assertIn("map-panel", response["body"])
        self.assertNotIn("workspace-tab-journey", response["body"])
        self.assertNotIn("workspace-pane-journey", response["body"])
        self.assertNotIn("Map3DPanel.js", response["body"])
        self.assertIn("data-map-search-query", response["body"])
        self.assertIn("data-map-search-kind", response["body"])
        self.assertIn("data-map-search-submit", response["body"])
        self.assertNotIn("data-map-reference-layer-controls", response["body"])
        self.assertNotIn("Reference layers", response["body"])
        self.assertIn("map-stage", response["body"])
        self.assertIn("map-details", response["body"])
        self.assertNotIn("data-archaeology-toggle", response["body"])
        self.assertNotIn("data-manuscript-toggle", response["body"])
        self.assertNotIn("compare_archaeology", response["body"])
        self.assertIn("data-historical-period", response["body"])
        self.assertIn("Broad / uncertain period", response["body"])
        self.assertIn("/static/vendor/leaflet/leaflet.css", response["body"])
        self.assertIn("/static/vendor/leaflet/leaflet.js", response["body"])
        self.assertNotIn("https://unpkg.com/leaflet", response["body"])
        self.assertIn("highlights-list", response["body"])
        self.assertIn("saved-studies-list", response["body"])
        self.assertIn("app-dock", response["body"])
        self.assertIn("app-dock-bible", response["body"])
        self.assertIn("app-dock-notes", response["body"])
        self.assertIn("app-dock-explore", response["body"])
        self.assertNotIn("app-dock-studies", response["body"])
        self.assertNotIn("app-dock-archaeology", response["body"])
        self.assertNotIn("explore-archaeology", response["body"])
        self.assertLess(
            response["body"].index("app-dock-bible"),
            response["body"].index("app-dock-notes"),
        )
        self.assertLess(
            response["body"].index("app-dock-notes"),
            response["body"].index("app-dock-explore"),
        )
        self.assertIn('data-testid="app-dock-notes" aria-pressed="false" aria-label="My Study"', response["body"])
        self.assertIn("data-study-companion", response["body"])
        self.assertIn("data-passage-action-strip", response["body"])
        self.assertIn("data-companion-recommended", response["body"])
        self.assertIn("reader-selection.js", response["body"])
        self.assertIn("companion-context-controller.js", response["body"])
        self.assertIn("saved-passage-state.js", response["body"])
        self.assertIn("companion-history.js", response["body"])
        self.assertIn("companion-viewport.js", response["body"])
        self.assertIn("study-companion.js", response["body"])
        self.assertIn("viewport-fit=cover", response["body"])
        self.assertIn('class="app-dock-icon"', response["body"])
        self.assertIn("reader-controls-trigger", response["body"])
        self.assertIn("reader-controls-sheet", response["body"])
        self.assertIn("data-canonical-browser-form", response["body"])
        self.assertIn("data-canonical-detail-title", response["body"])
        self.assertIn("Search the canonical library to see results.", response["body"])
        self.assertIn("Search for a person, place, theme, Scripture, or object ID.", response["body"])
        self.assertNotIn("Showing 12 canonical objects from the browse catalog.", response["body"])
        self.assertNotIn("data-testid=\"canonical-browser-home\"", response["body"])
        self.assertIn("data-testid=\"note-canonical-object-ids\"", response["body"])
        self.assertIn("data-app-section=\"explore\"", response["body"])
        self.assertNotIn("data-ask-bhf", response["body"])
        self.assertNotIn("Ask BHF", response["body"])
        self.assertNotIn("assistant-handoff.js", response["body"])
        self.assertNotIn("data-testid=\"chapter-prev\"", response["body"])
        self.assertNotIn("data-testid=\"chapter-next\"", response["body"])
        self.assertNotIn("progress-track", response["body"])
        self.assertNotIn("data-total-elapsed", response["body"])
        self.assertNotIn("status-percent", response["body"])

    def test_reader_script_searches_scripture_without_bhf_search_coupling(self):
        search_script = Path("bhf_web/static/htmx-search.js").read_text(encoding="utf-8")
        reader_script = Path("bhf_web/static/htmx-lite.js").read_text(encoding="utf-8")

        self.assertIn("/api/bible/search?", search_script)
        self.assertIn("submitBibleSearch", search_script)
        self.assertNotIn("runBibleSearchFallback", search_script)
        self.assertNotIn("/api/bhf-commentary/search", search_script)
        self.assertNotIn("loadCommentarySearch", search_script)
        self.assertNotIn("commentary-search", search_script)
        self.assertNotIn("commentary-search-results", reader_script)
        self.assertNotIn("handleCommentarySearchResultAction", reader_script)

    def test_index_static_assets_are_same_origin_behind_https_proxy(self):
        response = asgi_request(
            "GET",
            "/",
            headers={
                "host": "bhf.thewalkerclan.synology.me",
                "x-forwarded-proto": "https",
            },
        )

        self.assertEqual(response["status"], 200)
        self.assertIn('href="/static/style.css?v=20261225reader2"', response["body"])
        self.assertIn('src="/static/htmx-lite.js?v=20261225reader2"', response["body"])
        self.assertIn('src="/static/reader-appearance.js?v=20261225reader2"', response["body"])
        self.assertIn('src="/static/htmx-study-panels.js?v=20261219personalstudy1"', response["body"])
        self.assertIn('src="/static/reader-gesture.js?v=20261225reader1"', response["body"])
        self.assertIn('src="/static/reader-navigation.js?v=20261219passagenav1"', response["body"])
        self.assertIn('data-recent-passages', response["body"])
        self.assertIn('<optgroup label="Old Testament">', response["body"])
        self.assertIn('<optgroup label="New Testament">', response["body"])
        self.assertIn("@import url(\"./styles/reader.css?v=20261225reader2\");", Path("bhf_web/static/style.css").read_text(encoding="utf-8"))
        self.assertIn("@import url(\"./styles/workspace.css?v=20261219brand1\");", Path("bhf_web/static/style.css").read_text(encoding="utf-8"))
        self.assertIn('src="/static/companion-context.js?v=20261218discoveryfix1"', response["body"])
        self.assertIn('src="/static/companion-context-controller.js?v=20261219research2"', response["body"])
        self.assertIn('src="/static/companion-discoveries.js?v=20261224phase6f1"', response["body"])
        self.assertIn('src="/static/resource-router.js?v=20261225researchcat1"', response["body"])
        self.assertIn('src="/static/companion-history.js?v=20261224safari1"', response["body"])
        self.assertIn('src="/static/study-companion.js?v=20261224phase6f1"', response["body"])
        self.assertIn('src="/static/unified-research-library.js?v=20261224phase6f1"', response["body"])
        self.assertIn('src="/static/research-trail-reader.js?v=20261224safari1"', response["body"])
        self.assertIn('href="/static/vendor/leaflet/leaflet.css"', response["body"])
        self.assertNotIn("http://bhf.thewalkerclan.synology.me/static/", response["body"])

    def test_manifest_and_offline_assets_load(self):
        manifest = asgi_request("GET", "/manifest.webmanifest")
        offline = asgi_request("GET", "/offline")
        service_worker = asgi_request("GET", "/sw.js")
        offline_manifest = asgi_request("GET", "/api/offline/manifest")

        self.assertEqual(manifest["status"], 200)
        manifest_data = json.loads(manifest["body"])
        self.assertEqual(manifest_data["name"], "PLAISIO")
        self.assertEqual(manifest_data["short_name"], "PLAISIO")
        self.assertEqual(manifest_data["display"], "standalone")
        self.assertEqual(manifest_data["start_url"], "/")
        self.assertEqual(manifest_data["scope"], "/")
        self.assertEqual(manifest_data["theme_color"], "#F5F1E7")
        self.assertEqual(manifest_data["background_color"], "#F5F1E7")
        self.assertEqual(manifest_data["id"], manifest_data["start_url"])
        self.assertEqual(
            {(icon["sizes"], icon["purpose"]) for icon in manifest_data["icons"]},
            {("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")},
        )
        for icon in manifest_data["icons"]:
            asset_path = icon["src"].split("?", 1)[0]
            image = Path("bhf_web", asset_path.lstrip("/")).read_bytes()
            self.assertEqual(image[:8], b"\x89PNG\r\n\x1a\n")
            width = int.from_bytes(image[16:20], "big")
            height = int.from_bytes(image[20:24], "big")
            self.assertEqual(icon["sizes"], f"{width}x{height}")
            self.assertIn(icon["src"], service_worker["body"])

        self.assertEqual(offline["status"], 200)
        self.assertIn("Offline · PLAISIO", offline["body"])
        self.assertIn("offline-card", offline["body"])

        self.assertEqual(service_worker["status"], 200)
        self.assertRegex(service_worker["body"], r'const CACHE_VERSION = "v\d+"')
        self.assertIn("/static/api/backend-routing.js", service_worker["body"])
        self.assertNotIn("/static/api/job-flow.js", service_worker["body"])
        self.assertIn("isLiveBackendJobRequest", service_worker["body"])
        self.assertNotIn('url.pathname.startsWith("/ask/")', service_worker["body"])
        self.assertNotIn(
            'url.pathname.startsWith("/api/bible/search/fallback/")',
            service_worker["body"],
        )
        self.assertIn('/static/styles/companion.css', service_worker["body"])
        self.assertIn('/static/styles/discoveries.css', service_worker["body"])
        self.assertIn('/static/styles/reader.css', service_worker["body"])
        self.assertIn('/static/styles/reader.css?v=20261225reader2', service_worker["body"])
        self.assertIn('/static/reader-appearance.js', service_worker["body"])
        self.assertIn('/static/reader-appearance.js?v=20261225reader2', service_worker["body"])
        self.assertIn('/static/reader-gesture.js', service_worker["body"])
        self.assertIn('/static/reader-gesture.js?v=20261225reader1', service_worker["body"])
        self.assertIn('/static/reader-navigation.js', service_worker["body"])
        self.assertIn('/static/reader-navigation.js?v=20261219passagenav1', service_worker["body"])
        self.assertIn('/static/reader-selection.js', service_worker["body"])
        self.assertIn('/static/style.css?v=20261225reader2', service_worker["body"])
        self.assertIn('/static/styles/companion.css?v=20261224phase6f1', service_worker["body"])
        self.assertIn('/static/research-trail-reader.js?v=20261224safari1', service_worker["body"])
        self.assertIn('/static/htmx-study-panels.js?v=20261219personalstudy1', service_worker["body"])
        self.assertIn('/static/htmx-lite.js?v=20261225reader2', service_worker["body"])
        self.assertIn('/static/companion-context.js', service_worker["body"])
        self.assertIn('/static/companion-context-controller.js', service_worker["body"])
        self.assertIn('/static/saved-passage-state.js', service_worker["body"])
        self.assertIn('/static/companion-history.js', service_worker["body"])
        self.assertIn('/static/companion-viewport.js', service_worker["body"])
        self.assertIn('/static/companion-sheet.js', service_worker["body"])
        self.assertIn('/static/resource-router.js', service_worker["body"])
        self.assertIn('/static/companion-discoveries.js', service_worker["body"])
        self.assertIn('/static/companion-places-locations.js', service_worker["body"])
        self.assertIn('/static/study-companion.js', service_worker["body"])
        self.assertIn("cacheFirstApi", service_worker["body"])
        self.assertIn("isRefreshRequest", service_worker["body"])
        self.assertIn("networkFirstNavigation", service_worker["body"])
        self.assertIn("networkFirstAsset", service_worker["body"])
        self.assertIn("networkFirstApi", service_worker["body"])
        self.assertIn("cacheAssets", service_worker["body"])
        self.assertIn("/api/offline/manifest", service_worker["body"])
        self.assertIn("/static/offline/db.js", service_worker["body"])
        self.assertNotIn("/static/model-settings.js", service_worker["body"])
        self.assertIn("/static/vendor/leaflet/leaflet.css", service_worker["body"])
        self.assertIn("/static/vendor/leaflet/images/marker-icon.png", service_worker["body"])
        self.assertIn("isAiOnlyApiRequest", service_worker["body"])

        self.assertEqual(offline_manifest["status"], 200)
        offline_data = json.loads(offline_manifest["body"])
        self.assertEqual(offline_data["schema_version"], 1)
        self.assertEqual(offline_data["app"], "bhf-bible-reader")
        self.assertNotIn("assistant_handoff", offline_data["offline_boundary"]["requires_online_or_local_runtime"])
        self.assertIn("installed_translations", offline_data["offline_boundary"]["available"])
        self.assertEqual(
            [pack["id"] for pack in offline_data["packs"]],
            ["core", "study", "maps", "sources", "archaeology"],
        )
        self.assertTrue(offline_data["packs"][0]["required"])
        self.assertIn("mutationQueue", offline_data["client_stores"])
        self.assertIn("translations", offline_data["client_stores"])
        self.assertIn("/api/translations/{translation_id}/offline-data", offline_data["packs"][0]["routes"])
        self.assertIn("/static/vendor/leaflet/leaflet.js", offline_data["packs"][0]["assets"])

    def test_service_worker_precache_matches_current_shell_assets(self):
        index_html = Path("bhf_web/templates/index.html").read_text(encoding="utf-8")
        offline_html = Path("bhf_web/templates/offline.html").read_text(encoding="utf-8")
        style_css = Path("bhf_web/static/style.css").read_text(encoding="utf-8")
        service_worker = Path("bhf_web/static/sw.js").read_text(encoding="utf-8")

        versioned = set()
        for source in (index_html, offline_html):
            active = re.sub(r"\{#.*?#\}", "", re.sub(r"<!--.*?-->", "", source, flags=re.S), flags=re.S)
            versioned.update(re.findall(r"static_asset\('(/[^']+)'\) \}\}\?v=([^\"']+)", active))
        versioned.update(re.findall(r'@import url\("\.(/styles/[^"?]+)\?v=([^"\']+)"\);', style_css))
        versioned.update({
            ("/icons/icon-192.png", "20261219brand1"),
            ("/icons/icon-512.png", "20261219brand1"),
            ("/icons/maskable.png", "20261219brand1"),
        })
        for path, version in sorted(versioned):
            self.assertIn(f'"/static{path}?v={version}"', service_worker)

        self.assertIn('const CACHE_VERSION = "v80"', service_worker)
        for obsolete in (
            "phase5d5",
            "/static/style.css?v=20261221nav1",
            "/static/style.css?v=20261219brand1",
            "/static/htmx-lite.js?v=20261219brand1",
            "/static/study-companion.js?v=20261221nav1",
            "/static/styles/companion.css?v=20261221nav1",
        ):
            self.assertNotIn(obsolete, service_worker)

    def test_installed_translation_offline_data_loads(self):
        response = asgi_request("GET", "/api/translations/asv/offline-data")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertEqual(data["translation_id"], "asv")
        self.assertTrue(data["installation"]["offline_supported"])
        self.assertIn("books", data["dataset"])
        self.assertGreaterEqual(len(data["dataset"]["books"]), 66)

    def test_local_leaflet_vendor_assets_load(self):
        css = asgi_request("GET", "/static/vendor/leaflet/leaflet.css")
        script = asgi_request("GET", "/static/vendor/leaflet/leaflet.js")

        self.assertEqual(css["status"], 200)
        self.assertIn(".leaflet-container", css["body"])
        self.assertEqual(script["status"], 200)
        self.assertIn('t.version="1.9.4"', script["body"])
        self.assertTrue(Path("bhf_web/static/vendor/leaflet/images/marker-icon.png").exists())
        self.assertTrue(Path("bhf_web/static/vendor/leaflet/LICENSE").exists())

    def test_offline_browser_assets_are_wired(self):
        index = asgi_request("GET", "/")
        http_script = asgi_request("GET", "/static/api/http.js")
        offline_db = asgi_request("GET", "/static/offline/db.js")
        study_vault = asgi_request("GET", "/static/study-vault.js")
        pwa_script = asgi_request("GET", "/static/pwa.js")

        self.assertEqual(index["status"], 200)
        self.assertIn("/static/offline/db.js", index["body"])
        self.assertIn("/static/study-vault.js", index["body"])
        self.assertLess(index["body"].index("/static/offline/db.js"), index["body"].index("/static/api/http.js"))
        self.assertIn("data-offline-pack=\"study\"", index["body"])
        self.assertIn("data-offline-pack=\"maps\"", index["body"])
        self.assertIn("data-offline-pack=\"sources\"", index["body"])
        self.assertIn("data-offline-sync-retry", index["body"])
        self.assertIn("data-offline-sync-list", index["body"])
        self.assertIn("data-pwa-install", index["body"])
        self.assertIn("data-pwa-update", index["body"])
        self.assertIn("data-offline-storage-refresh", index["body"])
        self.assertIn("data-offline-snapshot-export", index["body"])
        self.assertIn("data-offline-snapshot-import", index["body"])
        self.assertIn("data-offline-snapshot-file", index["body"])
        self.assertIn("data-offline-readiness-refresh", index["body"])
        self.assertIn("data-offline-readiness-list", index["body"])
        self.assertIn("data-offline-refresh-all", index["body"])
        self.assertIn("data-offline-clear-caches", index["body"])
        self.assertIn("data-study-vault-export", index["body"])
        self.assertIn("data-study-vault-import", index["body"])
        self.assertIn("data-study-vault-share", index["body"])
        self.assertIn("data-vault-onedrive-connect", index["body"])

        self.assertEqual(http_script["status"], 200)
        self.assertIn("offlineFallback", http_script["body"])
        self.assertIn("offlineTextFallback", http_script["body"])
        self.assertIn("isLiveTranslationStateRequest", http_script["body"])
        self.assertIn("X-BHF-Refresh", http_script["body"])
        self.assertIn("notifyOfflineSyncChanged", http_script["body"])
        self.assertIn("upsertOfflineNote", http_script["body"])
        self.assertIn("upsertOfflineHighlight", http_script["body"])
        self.assertIn("isDeviceOnlyPersonalPath", http_script["body"])
        self.assertIn("upsertOfflineSavedStudy", offline_db["body"])
        self.assertIn("purgeDeviceOnlyMutations", offline_db["body"])
        self.assertIn("deleteOfflineSavedStudy", http_script["body"])
        self.assertIn("localJsonResponse", http_script["body"])
        self.assertIn("isAiOnlyPath", http_script["body"])

        self.assertEqual(offline_db["status"], 200)
        self.assertIn("indexedDB.open", offline_db["body"])
        self.assertIn("mutationQueue", offline_db["body"])
        self.assertIn("cacheApiResponse", offline_db["body"])
        self.assertIn("applyOnlineMutationResponse", offline_db["body"])
        self.assertIn("canonicalObjects", offline_db["body"])
        self.assertIn("generatedCanonicalSearchResponse", offline_db["body"])
        self.assertIn("sources", offline_db["body"])
        self.assertIn("upsertOfflineMapStudy", offline_db["body"])
        self.assertIn("readTextResponse", offline_db["body"])
        self.assertIn("renderSavedStudyHtml", offline_db["body"])
        self.assertIn("renderFormattedText", offline_db["body"])
        self.assertIn("personal_notes", offline_db["body"])
        self.assertIn("mutationQueueSummary", offline_db["body"])
        self.assertIn("markMutationAttempt", offline_db["body"])
        self.assertIn("SNAPSHOT_STORES", offline_db["body"])
        self.assertIn("exportSnapshot", offline_db["body"])
        self.assertIn("importSnapshot", offline_db["body"])
        self.assertIn("readinessReport", offline_db["body"])
        self.assertIn("missing_required_packs", offline_db["body"])
        self.assertIn("REBUILDABLE_STORES", offline_db["body"])
        self.assertIn("clearRebuildableCaches", offline_db["body"])
        self.assertIn("mergeSnapshot", offline_db["body"])
        self.assertIn("tombstones", offline_db["body"])

        self.assertEqual(study_vault["status"], 200)
        self.assertIn("encryptSnapshot", study_vault["body"])
        self.assertIn("decryptVault", study_vault["body"])
        self.assertIn("Files.ReadWrite.AppFolder", study_vault["body"])
        self.assertIn("navigator.share", study_vault["body"])
        self.assertIn("privateCloudDatabase", study_vault["body"])
        self.assertIn("CloudKit.js", study_vault["body"])

        self.assertEqual(pwa_script["status"], 200)
        self.assertIn("replayQueuedMutations", pwa_script["body"])
        self.assertIn("warmOfflineManifest", pwa_script["body"])
        self.assertIn("warmInstalledTranslations", pwa_script["body"])
        self.assertIn("reconcileCachedTranslations", pwa_script["body"])
        self.assertIn("installOfflinePack", pwa_script["body"])
        self.assertIn("warmDefaultOfflinePacks", pwa_script["body"])
        self.assertIn('CACHE_VERSION = "v49"', pwa_script["body"])
        self.assertIn("ensureServiceWorkerReady", pwa_script["body"])
        self.assertIn("Installed, restart app", pwa_script["body"])
        self.assertIn("Needs HTTPS", pwa_script["body"])
        self.assertNotIn("bhf-api-v9", pwa_script["body"])
        self.assertIn("refreshOfflinePackControls", pwa_script["body"])
        self.assertIn("data-offline-pack", pwa_script["body"])
        self.assertIn("wireOfflineSyncControls", pwa_script["body"])
        self.assertIn("refreshOfflineSyncControls", pwa_script["body"])
        self.assertIn("renderOfflineSyncDetails", pwa_script["body"])
        self.assertIn("data-offline-sync-discard", pwa_script["body"])
        self.assertIn("beforeinstallprompt", pwa_script["body"])
        self.assertIn("manualInstallInstructions", pwa_script["body"])
        self.assertIn("Tap Share, then Add to Home Screen", pwa_script["body"])
        self.assertIn("isAppleMobileBrowser", pwa_script["body"])
        self.assertIn("promptForInstall", pwa_script["body"])
        self.assertIn("checkForAppUpdate", pwa_script["body"])
        self.assertIn("clearRebuildableOfflineData(button)", pwa_script["body"])
        self.assertIn("Update available", pwa_script["body"])
        self.assertIn("setPwaUpdateAvailable", pwa_script["body"])
        self.assertIn("device-imported translations", pwa_script["body"])
        self.assertIn("waitForServiceWorkerActivation", pwa_script["body"])
        self.assertIn("requestAppReloadAfterUpdate", pwa_script["body"])
        self.assertIn("refreshOfflineStorageControls", pwa_script["body"])
        self.assertIn("navigator.storage.estimate", pwa_script["body"])
        self.assertIn("wireOfflineSnapshotControls", pwa_script["body"])
        self.assertIn("exportOfflineSnapshot", pwa_script["body"])
        self.assertIn("importOfflineSnapshot", pwa_script["body"])
        self.assertIn("downloadJson", pwa_script["body"])
        self.assertIn("refreshOfflineReadinessControls", pwa_script["body"])
        self.assertIn("readinessSummary", pwa_script["body"])
        self.assertIn("data-offline-readiness-list", pwa_script["body"])
        self.assertIn("refreshAllOfflineData", pwa_script["body"])
        self.assertIn("refreshableOfflinePackIds", pwa_script["body"])
        self.assertIn("clearRebuildableOfflineData", pwa_script["body"])
        self.assertIn("clearApiCaches", pwa_script["body"])
        self.assertIn("responseErrorMessage", pwa_script["body"])

    def test_study_offline_pack_includes_canonical_objects(self):
        response = asgi_request("GET", "/api/offline/packs/study")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertEqual(data["pack_id"], "study")
        self.assertGreaterEqual(len(data["objects"]), 100)
        first = data["objects"][0]
        self.assertIn("id", first)
        self.assertIn("title", first)
        self.assertIn("summary", first)
        self.assertIn("scripture_references", first)
        self.assertIn("responses", data)

    def test_maps_offline_pack_includes_base_map_responses(self):
        with self._temp_curation_db() as db_path:
            initialized_database(db_path)
            with patch("bhf_web.app.STUDY_DB_PATH", db_path):
                test_app = create_app()
                response = asgi_request("GET", "/api/offline/packs/maps", test_app=test_app)

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertEqual(data["pack_id"], "maps")
        urls = [entry["url"] for entry in data["responses"]]
        self.assertIn("/api/maps/catalog", urls)
        self.assertIn("/api/maps/biblical-places", urls)
        self.assertIn("/api/maps/historical-layers", urls)

    def test_sources_offline_pack_includes_source_responses(self):
        with self._temp_curation_db() as db_path:
            initialized_database(db_path)
            with patch("bhf_web.app.STUDY_DB_PATH", db_path):
                test_app = create_app()
                response = asgi_request("GET", "/api/offline/packs/sources", test_app=test_app)

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertEqual(data["pack_id"], "sources")
        self.assertTrue(data["deferred"])
        urls = [entry["url"] for entry in data["responses"]]
        self.assertIn("/api/sources", urls)
        self.assertGreaterEqual(len(data["sources"]), 1)

    def test_archaeology_offline_pack_contains_text_and_only_allowed_media(self):
        with self._temp_curation_db() as db_path:
            initialized_database(db_path)
            with patch("bhf_web.app.STUDY_DB_PATH", db_path):
                test_app = create_app()
                response = asgi_request("GET", "/api/offline/packs/archaeology", test_app=test_app)

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertEqual(data["pack_id"], "archaeology")
        self.assertGreaterEqual(len(data["items"]), 8)
        self.assertGreater(len(data["media"]), 0)
        self.assertTrue(all(media_can_bundle(item) for item in data["media"]))
        self.assertIn("/api/maps/archaeology", [entry["url"] for entry in data["responses"]])

    @patch.dict(
        os.environ,
        {"BHF_LOCAL_MAINTAINER_TOOLS": "1", "BHF_ENVIRONMENT": "local"},
        clear=False,
    )
    def test_get_curation_page_returns_200(self):
        with self._temp_curation_db() as db_path:
            initialized_database(db_path)
            with patch("bhf_web.app.STUDY_DB_PATH", db_path):
                test_app = create_app()
                response = asgi_request("GET", "/curation", test_app=test_app)

        self.assertEqual(response["status"], 200)
        self.assertIn("BHF Curation", response["body"])
        self.assertIn("Places", response["body"])
        self.assertIn("Confidence Labels", response["body"])

    @patch.dict(
        os.environ,
        {"BHF_LOCAL_MAINTAINER_TOOLS": "1", "BHF_ENVIRONMENT": "local"},
        clear=False,
    )
    def test_curation_record_crud_and_bundle_import(self):
        with self._temp_curation_db() as db_path:
            initialized_database(db_path)
            with patch("bhf_web.app.STUDY_DB_PATH", db_path):
                test_app = create_app()
                create = asgi_request(
                    "POST",
                    "/api/curation/confidence_labels",
                    data={
                        "record_json": json.dumps(
                            {
                                "label": "reviewed",
                                "rank": 6,
                                "description": "Manually reviewed entry",
                                "notes": "local test",
                            }
                        )
                    },
                    test_app=test_app,
                )
                self.assertEqual(create["status"], 201)
                created = json.loads(create["body"])
                self.assertEqual(created["label"], "reviewed")
                created_id = created["id"]

                listed = json.loads(
                    asgi_request("GET", "/api/curation/confidence_labels", test_app=test_app)["body"]
                )["records"]
                self.assertTrue(any(record["id"] == created_id for record in listed))

                export = json.loads(asgi_request("GET", "/api/curation/export", test_app=test_app)["body"])
                self.assertIn("collections", export)
                self.assertIn("confidence_labels", export["collections"])

                delete = asgi_request(
                    "POST",
                    f"/api/curation/confidence_labels/{created_id}/delete",
                    test_app=test_app,
                )
                self.assertEqual(delete["status"], 200)

                after_delete = json.loads(
                    asgi_request("GET", "/api/curation/confidence_labels", test_app=test_app)["body"]
                )["records"]
                self.assertFalse(any(record["id"] == created_id for record in after_delete))

                bundle = {
                    "collections": {
                        "confidence_labels": [
                            {
                                "id": "curated-review",
                                "label": "curated-review",
                                "rank": 7,
                                "description": "Imported review label",
                                "notes": "",
                            }
                        ]
                    }
                }
                imported = asgi_request(
                    "POST",
                    "/api/curation/import",
                    data={"record_json": json.dumps(bundle)},
                    test_app=test_app,
                )
                self.assertEqual(imported["status"], 200)
                imported_payload = json.loads(imported["body"])
                self.assertEqual(imported_payload["imported"]["confidence_labels"], 1)

                imported_records = json.loads(
                    asgi_request("GET", "/api/curation/confidence_labels", test_app=test_app)["body"]
                )["records"]
                self.assertEqual(len(imported_records), 1)
                self.assertEqual(imported_records[0]["id"], "curated-review")

    @contextmanager
    def _temp_curation_db(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir) / "study.sqlite"

    @contextmanager
    def _temp_canonical_root(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "canonical_library"
            source_root = Path("framework/canonical_library").resolve()

            def ignore_generated_package_data(directory, names):
                ignored = {
                    name
                    for name in names
                    if name == "__pycache__" or name.endswith(".pyc")
                }
                if Path(directory).resolve() == source_root:
                    ignored.add("data")
                return ignored

            shutil.copytree(
                source_root,
                root,
                ignore=ignore_generated_package_data,
            )
            placeholder_path = root / "objects" / "archaeology" / "arad-ostraca.json"
            placeholder_data = json.loads(placeholder_path.read_text(encoding="utf-8"))
            placeholder_data["content_status"] = "placeholder"
            placeholder_data["summary"] = ""
            placeholder_path.write_text(
                json.dumps(placeholder_data, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            yield root

    def test_sample_maps_route_returns_markers(self):
        response = asgi_request("GET", "/api/maps/sample-markers")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertGreaterEqual(len(data["markers"]), 5)
        jerusalem = next(marker for marker in data["markers"] if marker["id"] == "jerusalem")
        self.assertEqual(jerusalem["name"], "Jerusalem")
        self.assertIn("latitude", jerusalem)
        self.assertIn("longitude", jerusalem)
        self.assertIn("aliases", jerusalem)
        self.assertIn("confidence", jerusalem)
        self.assertIn("periods", jerusalem)
        self.assertIn("related_references", jerusalem)
        self.assertIn("related_passages", jerusalem)
        self.assertIn("groups", jerusalem["related_passages"])
        self.assertGreaterEqual(jerusalem["reference_count"], 1)

    def test_archaeology_route_returns_markers(self):
        response = asgi_request("GET", "/api/maps/archaeology")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertGreaterEqual(len(data["markers"]), 8)
        pilate = next(marker for marker in data["markers"] if marker["id"] == "pilate-stone")
        self.assertEqual(pilate["item_type"], "dedication inscription")
        self.assertIn("periods", pilate)
        self.assertIn("scripture_links", pilate)
        self.assertTrue(pilate["source_id"])
        self.assertIn("source", pilate)
        self.assertEqual(pilate["marker_kind"], "archaeology")

    def test_archaeology_evidence_api_returns_packet_and_details(self):
        response = asgi_request(
            "GET",
            "/api/archaeology/for-passage?book=John&chapter=9&verse_start=7&verse_end=11",
        )

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertIn("archaeological_items", data)
        self.assertEqual(data["archaeological_items"][0]["id"], "pool-of-siloam")

        detail = asgi_request("GET", "/api/archaeology/items/pool-of-siloam")
        self.assertEqual(detail["status"], 200)
        self.assertEqual(json.loads(detail["body"])["id"], "pool-of-siloam")

        missing = asgi_request("GET", "/api/archaeology/items/not-an-item")
        self.assertEqual(missing["status"], 404)

    def test_manuscripts_route_returns_markers(self):
        response = asgi_request("GET", "/api/maps/manuscripts")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertGreaterEqual(len(data["markers"]), 4)
        sinaiticus = next(marker for marker in data["markers"] if marker["id"] == "codex-sinaiticus")
        self.assertEqual(sinaiticus["manuscript_type"], "codex")
        self.assertIn("scripture_links", sinaiticus)
        self.assertEqual(sinaiticus["marker_kind"], "manuscript")

    def test_routes_route_returns_seeded_route(self):
        response = asgi_request("GET", "/api/maps/routes")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertGreaterEqual(len(data["routes"]), 1)
        route = next(route for route in data["routes"] if route["id"] == "pauls-first-missionary-journey")
        self.assertEqual(route["route_type"], "missionary_journey")
        self.assertIn("periods", route)
        self.assertEqual(route["geojson"]["geometry"]["type"], "LineString")
        self.assertIn("scripture_links", route)

    def test_map_catalog_route_returns_browse_friendly_sections(self):
        response = asgi_request("GET", "/api/maps/catalog?period=NT+%2F+Roman+period")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertIn("places", data)
        self.assertIn("routes", data)
        self.assertNotIn("archaeology", data)
        self.assertNotIn("manuscripts", data)
        self.assertIn("historical_layers", data)
        self.assertIn("political_context", data)
        self.assertIn("saved_map_studies", data)
        self.assertIn("timeline", data)
        self.assertIn("period_options", data["timeline"])
        self.assertTrue(any(option["value"] == "Broad / uncertain period" for option in data["timeline"]["period_options"]))
        self.assertTrue(any(item["id"] == "capernaum" for item in data["places"]))

    def test_map_catalog_route_can_return_timeline_without_catalog_records(self):
        response = asgi_request("GET", "/api/maps/catalog?include_records=false")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertEqual(set(data), {"timeline"})
        self.assertEqual(data["timeline"]["period_options"][0]["value"], "all")
        self.assertIn("canonical_periods", data["timeline"])

    def test_map_search_route_filters_by_kind_and_query(self):
        response = asgi_request("GET", "/api/maps/search?q=Jerusalem")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertEqual(data["query"], "Jerusalem")
        self.assertGreater(data["total_results"], 0)
        self.assertTrue(any(item["id"] == "jerusalem" for item in data["results"]))
        self.assertTrue(all("search_score" in item for item in data["results"]))

        nazareth_response = asgi_request("GET", "/api/maps/search?q=Nazareth&kind=place")
        self.assertEqual(nazareth_response["status"], 200)
        nazareth_data = json.loads(nazareth_response["body"])
        self.assertTrue(any(item["id"] == "openbible-af5884f" for item in nazareth_data["results"]))
        nazareth_hit = next(item for item in nazareth_data["results"] if item["id"] == "openbible-af5884f")
        self.assertTrue(nazareth_hit["has_coordinates"])
        self.assertEqual(nazareth_hit["item"]["source_name"], "OpenBible.info Bible Geocoding Data")

        archaeology_response = asgi_request("GET", "/api/maps/search?q=Pilate&kind=archaeology")
        self.assertEqual(archaeology_response["status"], 200)
        archaeology_data = json.loads(archaeology_response["body"])
        self.assertEqual(archaeology_data["kind"], "archaeology")
        self.assertEqual(archaeology_data["results"], [])

    def test_map_search_does_not_return_period_only_babylon_noise(self):
        response = asgi_request("GET", "/api/maps/search?q=Babylon&limit=50")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        result_ids = {item["id"] for item in data["results"]}
        result_keys = {(item["kind"], item["id"]) for item in data["results"]}
        result_titles = [item["title"] for item in data["results"]]

        self.assertIn(("place", "babylon"), result_keys)
        self.assertIn(("political_context", "babylon"), result_keys)
        self.assertIn("Babylon", result_titles)
        self.assertIn("Babylonia", result_titles)
        self.assertNotIn("jerusalem", result_ids)
        self.assertNotIn("bethlehem", result_ids)
        self.assertNotIn("openbible-a8b7a6b", result_ids)
        self.assertNotIn("openbible-a95b373", result_ids)
        self.assertNotIn("openbible-a6c3859", result_ids)
        self.assertNotIn(("political_context", "egypt"), result_keys)
        self.assertNotIn(("political_context", "judah"), result_keys)
        self.assertTrue(all("periods" not in item["matched_fields"] for item in data["results"]))

    def test_canonical_browser_routes_return_search_and_object_details(self):
        response = asgi_request("GET", "/api/canonical/search?q=Shechem&limit=5")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertEqual(data["query"], "Shechem")
        self.assertGreater(len(data["results"]), 0)
        shechem = next(item for item in data["results"] if item["id"] == "shechem")
        self.assertEqual(shechem["browse_url"], "/curation?collection=place")
        self.assertIn("scripture_references", shechem)
        self.assertIn("related_object_links", shechem)
        self.assertIn("reason", shechem)

        detail_response = asgi_request("GET", "/api/canonical/objects/shechem")
        self.assertEqual(detail_response["status"], 200)
        detail = json.loads(detail_response["body"])
        self.assertEqual(detail["id"], "shechem")
        self.assertEqual(detail["browse_url"], "/curation?collection=place")
        self.assertIn("source_count", detail)
        self.assertIn("scripture_reference_count", detail)
        self.assertIn("related_object_links", detail)

    def test_canonical_exact_object_lookup_is_distinct_from_relevance_search(self):
        object_id = "genesis-abraham-call-covenant-context"

        detail_response = asgi_request("GET", f"/api/canonical/objects/{object_id}")
        self.assertEqual(detail_response["status"], 200)
        detail = json.loads(detail_response["body"])
        self.assertEqual(detail["id"], object_id)
        self.assertEqual(detail["title"], "Genesis Abraham Call and Covenant Context")
        self.assertEqual(detail["reason"], "Direct object lookup.")
        self.assertEqual(detail["source_count"], 17)
        self.assertEqual(len(detail["sources"]), 17)
        self.assertEqual(detail["evidence_count"], 46)
        self.assertEqual(len(detail["evidence_items"]), 46)

        search_response = asgi_request("GET", f"/api/canonical/search?q={object_id}&limit=25")
        self.assertEqual(search_response["status"], 200)
        search = json.loads(search_response["body"])
        self.assertEqual(search["query"], object_id)
        result_ids = [item["id"] for item in search["results"]]
        self.assertIn(object_id, result_ids)
        self.assertIn("abraham", result_ids)

    def test_canonical_detail_route_resolves_authored_trail_targets_without_relabeling(self):
        expected_links = {
            "tabernacle": ("temple", "later-sanctuary-development"),
            "babylonian-exile": ("return-from-exile", "partial-restoration-event"),
            "return-from-exile": ("babylonian-exile", "preceding-displacement"),
            "divine-presence": ("presence-theme", "related-concept"),
        }

        for source_id, (target_id, relationship) in expected_links.items():
            with self.subTest(source=source_id, target=target_id):
                response = asgi_request("GET", f"/api/canonical/objects/{source_id}")
                self.assertEqual(response["status"], 200)
                detail = json.loads(response["body"])
                self.assertEqual(detail["id"], source_id)
                link = next(item for item in detail["related_object_links"] if item["id"] == target_id)
                self.assertEqual(link["relationship"], relationship)
                self.assertTrue(link["title"])
                self.assertTrue(link["type"])

        missing = asgi_request("GET", "/api/canonical/objects/not-a-real-ckl-object")
        self.assertEqual(missing["status"], 404)

    def test_temp_canonical_root_excludes_generated_package_index(self):
        with self._temp_canonical_root() as canonical_root:
            self.assertFalse((canonical_root / "data" / "ckl.sqlite").exists())

    @patch.dict(
        os.environ,
        {"BHF_LOCAL_MAINTAINER_TOOLS": "1", "BHF_ENVIRONMENT": "local"},
        clear=False,
    )
    def test_canonical_editor_routes_allow_editing_placeholder_objects(self):
        with self._temp_canonical_root() as canonical_root, patch.dict(
            os.environ,
            {"BHF_CKL_ROOT": str(canonical_root)},
            clear=False,
        ):
            import bhf_agent.ckl as ckl_module
            from bhf_web.routes import canonical as canonical_routes

            ckl_module._load_default_canonical_library.cache_clear()
            canonical_routes._canonical_library.cache_clear()
            test_app = create_app()
            # Reuse the route's cached instance instead of loading the full JSON
            # inventory a second time in this test.
            canonical_library = canonical_routes._canonical_library()

            detail_response = asgi_request("GET", "/api/canonical/objects/arad-ostraca", test_app=test_app)
            self.assertEqual(detail_response["status"], 200)
            detail = json.loads(detail_response["body"])
            self.assertEqual(detail["content_status"], "placeholder")

            editor_response = asgi_request(
                "GET",
                "/canonical/editor?object_id=arad-ostraca",
                test_app=test_app,
            )
            self.assertEqual(editor_response["status"], 200)
            self.assertIn("CKL Draft Editor", editor_response["body"])
            self.assertIn("Draft inventory", editor_response["body"])
            self.assertIn("canonical-editor-form", editor_response["body"])
            self.assertIn("No summary recorded.", editor_response["body"])

            object_payload = canonical_library.objects_by_id["arad-ostraca"].to_dict()
            object_payload["summary"] = "Arad Ostraca is a draft archaeological record for the southern Judah frontier."
            save_response = asgi_request(
                "POST",
                "/canonical/editor/arad-ostraca",
                data={"record_json": json.dumps(object_payload, indent=2, ensure_ascii=False)},
                test_app=test_app,
            )
            self.assertEqual(save_response["status"], 303)

            refreshed_response = asgi_request(
                "GET",
                "/api/canonical/objects/arad-ostraca",
                test_app=test_app,
            )
            self.assertEqual(
                json.loads(refreshed_response["body"])["summary"],
                object_payload["summary"],
            )

            saved_editor_response = asgi_request(
                "GET",
                "/canonical/editor?object_id=arad-ostraca&saved=1",
                test_app=test_app,
            )
            self.assertEqual(saved_editor_response["status"], 200)
            self.assertIn("Saved Arad Ostraca.", saved_editor_response["body"])
            self.assertIn(object_payload["summary"], saved_editor_response["body"])

            missing_editor_response = asgi_request(
                "GET",
                "/canonical/editor?object_id=missing-object",
                test_app=test_app,
            )
            self.assertEqual(missing_editor_response["status"], 404)
            self.assertIn("was not found", missing_editor_response["body"])

    def test_period_filter_applies_to_all_map_endpoints(self):
        places_response = asgi_request("GET", "/api/maps/biblical-places?period=NT+%2F+Roman+period")
        self.assertEqual(places_response["status"], 200)
        places_data = json.loads(places_response["body"])
        self.assertIn("capernaum", {marker["id"] for marker in places_data["markers"]})

        archaeology_response = asgi_request("GET", "/api/maps/archaeology?period=NT+%2F+Roman+period")
        self.assertEqual(archaeology_response["status"], 200)
        archaeology_data = json.loads(archaeology_response["body"])
        self.assertIn("pilate-stone", {marker["id"] for marker in archaeology_data["markers"]})

        routes_response = asgi_request("GET", "/api/maps/routes?period=NT+%2F+Roman+period")
        self.assertEqual(routes_response["status"], 200)
        routes_data = json.loads(routes_response["body"])
        self.assertEqual(
            {route["id"] for route in routes_data["routes"]},
            {"pauls-first-missionary-journey"},
        )

        manuscripts_response = asgi_request("GET", "/api/maps/manuscripts?period=NT+%2F+Roman+period")
        self.assertEqual(manuscripts_response["status"], 200)
        manuscripts_data = json.loads(manuscripts_response["body"])
        self.assertIn("codex-sinaiticus", {marker["id"] for marker in manuscripts_data["markers"]})

        layers_response = asgi_request("GET", "/api/maps/historical-layers?period=Broad+%2F+uncertain+period")
        self.assertEqual(layers_response["status"], 200)
        layers_data = json.loads(layers_response["body"])
        self.assertEqual(layers_data["layers"], [])

    def test_places_for_passage_route_filters_and_handles_empty_state(self):
        alias_response = asgi_request(
            "GET",
            "/api/maps/places-for-passage?book=Acts&chapter=10&verse_start=1&verse_end=48&passage_text="
            + quote_plus("Cornelius came from Caesarea and went to Beth-lehem."),
        )
        self.assertEqual(alias_response["status"], 200)
        alias_data = json.loads(alias_response["body"])
        self.assertFalse(alias_data["empty_state"])
        self.assertIn("caesarea-maritima", alias_data["matched_place_ids"])
        self.assertIn("related_references", alias_data["markers"][0])
        self.assertTrue(alias_data["markers"][0]["related_references"])

        imported_response = asgi_request(
            "GET",
            "/api/maps/places-for-passage?passage_text=" + quote_plus("Jesus came from Nazareth of Galilee."),
        )
        self.assertEqual(imported_response["status"], 200)
        imported_data = json.loads(imported_response["body"])
        self.assertIn("openbible-af5884f", imported_data["matched_place_ids"])

        empty_response = asgi_request(
            "GET",
            "/api/maps/places-for-passage?passage_text=" + quote_plus("No curated locations here."),
        )
        self.assertEqual(empty_response["status"], 200)
        empty_data = json.loads(empty_response["body"])
        self.assertTrue(empty_data["empty_state"])
        self.assertEqual(empty_data["markers"], [])

    def test_places_for_passage_route_exposes_explicit_related_passage_mode(self):
        with self._temp_curation_db() as db_path:
            initialized_database(db_path)
            with patch("bhf_web.app.STUDY_DB_PATH", db_path):
                test_app = create_app()
            with patch(
                "bhf_web.routes.maps.resolve_places_for_passage",
                return_value={"markers": [], "matched_place_ids": [], "match_count": 0, "empty_state": True},
            ) as resolver:
                default_response = asgi_request(
                    "GET", "/api/maps/places-for-passage?book=John&chapter=2", test_app=test_app
                )
                compact_response = asgi_request(
                    "GET",
                    "/api/maps/places-for-passage?book=John&chapter=2&include_related_passages=false",
                    test_app=test_app,
                )

        self.assertEqual(default_response["status"], 200)
        self.assertEqual(compact_response["status"], 200)
        self.assertEqual(resolver.call_args_list[0].kwargs["include_related_passages"], True)
        self.assertEqual(resolver.call_args_list[1].kwargs["include_related_passages"], False)

    def test_related_passages_for_place_route_groups_location_links(self):
        response = asgi_request("GET", "/api/maps/related-passages-for-place?place_id=jerusalem")
        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertEqual(data["place_id"], "jerusalem")
        self.assertGreaterEqual(data["count"], 4)

        direct = next(group for group in data["groups"] if group["group_type"] == "directly_mentioned")
        self.assertEqual(direct["count"], 2)
        self.assertEqual([group["count"] for group in direct["testament_groups"]], [1, 1])
        self.assertTrue(any(group["group_type"] == "same_route" for group in data["groups"]))
        self.assertTrue(any(group["group_type"] == "same_empire_period" for group in data["groups"]))

    def test_routes_for_passage_route_filters_and_handles_empty_state(self):
        route_response = asgi_request(
            "GET",
            "/api/maps/routes-for-passage?book=Acts&chapter=13&verse_start=1&verse_end=52&passage_text="
            + quote_plus("The church in Antioch sent them out."),
        )
        self.assertEqual(route_response["status"], 200)
        route_data = json.loads(route_response["body"])
        self.assertFalse(route_data["empty_state"])
        self.assertIn("pauls-first-missionary-journey", route_data["matched_route_ids"])
        self.assertGreaterEqual(route_data["routes"][0]["reference_count"], 2)

        empty_route_response = asgi_request(
            "GET",
            "/api/maps/routes-for-passage?passage_text=" + quote_plus("No curated route here."),
        )
        self.assertEqual(empty_route_response["status"], 200)
        empty_route_data = json.loads(empty_route_response["body"])
        self.assertTrue(empty_route_data["empty_state"])
        self.assertEqual(empty_route_data["routes"], [])

    def test_archaeology_for_passage_route_filters_and_handles_empty_state(self):
        archaeology_response = asgi_request(
            "GET",
            "/api/maps/archaeology-for-passage?book=John&chapter=9&verse_start=7&verse_end=11&passage_text="
            + quote_plus("He sent him to the pool of Siloam."),
        )
        self.assertEqual(archaeology_response["status"], 200)
        archaeology_data = json.loads(archaeology_response["body"])
        self.assertFalse(archaeology_data["empty_state"])
        self.assertIn("pool-of-siloam", archaeology_data["matched_archaeology_ids"])

        empty_archaeology_response = asgi_request(
            "GET",
            "/api/maps/archaeology-for-passage?passage_text=" + quote_plus("No archaeology matches here."),
        )
        self.assertEqual(empty_archaeology_response["status"], 200)
        empty_archaeology_data = json.loads(empty_archaeology_response["body"])
        self.assertTrue(empty_archaeology_data["empty_state"])
        self.assertEqual(empty_archaeology_data["markers"], [])

    def test_archaeology_service_route_reports_recorded_passage_relationships(self):
        john_response = asgi_request(
            "GET",
            "/api/archaeology/for-passage?book=John&chapter=9&verse_start=7&verse_end=11",
        )
        self.assertEqual(john_response["status"], 200)
        john_data = json.loads(john_response["body"])
        self.assertEqual(
            [item["id"] for item in john_data["archaeological_items"]],
            ["pool-of-siloam"],
        )
        self.assertEqual(
            john_data["archaeological_items"][0]["matched_scripture_links"][0]["id"],
            "asl-siloam-pool-1",
        )
        self.assertEqual(
            john_data["archaeological_items"][0]["matched_scripture_links"][0]["relationship_type"],
            "direct_context",
        )
        self.assertEqual(john_data["archaeological_items"][0]["relationship_label"], "Direct passage context")
        self.assertEqual(john_data["archaeological_items"][0]["evidence_scope"], "passage_linked")
        self.assertTrue(john_data["related_context_items"])
        linked_ids = {item["id"] for item in john_data["archaeological_items"]}
        for item in john_data["related_context_items"]:
            self.assertEqual(item["evidence_scope"], "related_context")
            self.assertEqual(item["matched_scripture_links"], [])
            self.assertNotIn(item["id"], linked_ids)
            self.assertTrue(item["context_basis"])
        self.assertEqual(john_data["context_match_count"], len(john_data["related_context_items"]))

        kings_response = asgi_request(
            "GET",
            "/api/archaeology/for-passage?book=2%20Kings&chapter=20&verse_start=20&verse_end=20",
        )
        self.assertEqual(kings_response["status"], 200)
        kings_data = json.loads(kings_response["body"])
        self.assertEqual(
            {item["id"] for item in kings_data["archaeological_items"]},
            {"siloam-inscription", "hezekiahs-tunnel-item"},
        )
        self.assertEqual(
            {item["matched_scripture_links"][0]["id"] for item in kings_data["archaeological_items"]},
            {"asl-siloam-1", "asl-tunnel-1"},
        )

        john_opening = asgi_request(
            "GET",
            "/api/archaeology/for-passage?book=John&chapter=1&verse_start=1&verse_end=5",
        )
        self.assertEqual(john_opening["status"], 200)
        opening_data = json.loads(john_opening["body"])
        self.assertEqual(opening_data["archaeological_items"], [])

        jeremiah = asgi_request(
            "GET",
            "/api/archaeology/for-passage?book=Jeremiah&chapter=32",
        )
        self.assertEqual(jeremiah["status"], 200)
        jeremiah_data = json.loads(jeremiah["body"])
        self.assertEqual(jeremiah_data["archaeological_items"], [])
        self.assertTrue(jeremiah_data["empty_state"])
        self.assertEqual(jeremiah_data["empty_reason"], "no_linked_records")
        self.assertEqual(jeremiah_data["related_context_items"], [])
        self.assertEqual(jeremiah_data["context_empty_reason"], "no_linked_record_anchor")

        catalog = asgi_request("GET", "/api/archaeology?limit=1&include_media=false")
        self.assertEqual(catalog["status"], 200)
        catalog_data = json.loads(catalog["body"])
        self.assertEqual(catalog_data["count"], 1)
        self.assertGreaterEqual(catalog_data["total_count"], 75)

        detail = asgi_request("GET", "/api/archaeology/items/pool-of-siloam")
        detail_data = json.loads(detail["body"])
        self.assertEqual(detail_data["source"]["label"], detail_data["source_name"])
        self.assertEqual(detail_data["source"]["url"], detail_data["source_url"])

    def test_manuscripts_for_passage_route_filters_and_handles_empty_state(self):
        manuscript_response = asgi_request(
            "GET",
            "/api/maps/manuscripts-for-passage?book=John&chapter=1&verse_start=1&verse_end=18&passage_text="
            + quote_plus("In the beginning was the Word."),
        )
        self.assertEqual(manuscript_response["status"], 200)
        manuscript_data = json.loads(manuscript_response["body"])
        self.assertFalse(manuscript_data["empty_state"])
        self.assertIn("codex-sinaiticus", manuscript_data["matched_manuscript_ids"])

        empty_manuscript_response = asgi_request(
            "GET",
            "/api/maps/manuscripts-for-passage?passage_text=" + quote_plus("No manuscript matches here."),
        )
        self.assertEqual(empty_manuscript_response["status"], 200)
        empty_manuscript_data = json.loads(empty_manuscript_response["body"])
        self.assertTrue(empty_manuscript_data["empty_state"])
        self.assertEqual(empty_manuscript_data["markers"], [])

    def test_historical_layers_route_returns_curated_layers(self):
        response = asgi_request("GET", "/api/maps/historical-layers")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertGreaterEqual(len(data["layers"]), 4)
        layer = next(layer for layer in data["layers"] if layer["id"] == "assyrian-empire")
        self.assertEqual(layer["layer_type"], "empire")
        self.assertEqual(layer["geojson"]["geometry"]["type"], "Polygon")

        filtered_response = asgi_request("GET", "/api/maps/historical-layers?period=Divided+Kingdom")
        self.assertEqual(filtered_response["status"], 200)
        filtered_data = json.loads(filtered_response["body"])
        self.assertEqual(
            {layer["period"] for layer in filtered_data["layers"]},
            {"Divided Kingdom"},
        )

    def test_political_context_route_returns_curated_layers(self):
        response = asgi_request("GET", "/api/maps/political-context")
        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertGreaterEqual(len(data["layers"]), 8)
        rome = next(layer for layer in data["layers"] if layer["id"] == "rome")
        self.assertEqual(rome["entity_type"], "empire")
        self.assertEqual(rome["geojson"]["geometry"]["type"], "Polygon")
        self.assertIn("scripture_links", rome)

        filtered_response = asgi_request("GET", "/api/maps/political-context?period=NT+%2F+Roman+period")
        self.assertEqual(filtered_response["status"], 200)
        filtered_data = json.loads(filtered_response["body"])
        self.assertEqual(
            {layer["id"] for layer in filtered_data["layers"]},
            {"rome", "egypt", "canaanite-city-states"},
        )

    def test_political_context_for_passage_route_filters_and_handles_empty_state(self):
        response = asgi_request(
            "GET",
            "/api/maps/political-context-for-passage?book=John&chapter=19&verse_start=1&verse_end=16&passage_text="
            + quote_plus("Then they led Jesus to Pilate."),
        )
        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertFalse(data["empty_state"])
        self.assertIn("rome", data["matched_political_context_ids"])

        empty_response = asgi_request(
            "GET",
            "/api/maps/political-context-for-passage?passage_text=" + quote_plus("No political context matches here."),
        )
        self.assertEqual(empty_response["status"], 200)
        empty_data = json.loads(empty_response["body"])
        self.assertTrue(empty_data["empty_state"])
        self.assertEqual(empty_data["layers"], [])

    def test_map_studies_route_creates_lists_and_deletes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "study.sqlite"
            initialized_database(db_path)
            with patch("bhf_web.app.STUDY_DB_PATH", db_path):
                test_app = create_app()
                create_response = asgi_request(
                    "POST",
                    "/api/map-studies",
                    json_data={
                        "id": "map-study-client-123",
                        "book": "Romans",
                        "chapter": 12,
                        "start_verse": 1,
                        "end_verse": 2,
                        "passage_reference": "Romans 12:1-2",
                        "selected_place_id": "jerusalem",
                        "selected_layers": ["roman-judea-galilee"],
                        "map_view_state": {"center": [31.78, 35.23], "zoom": 8},
                        "generated_summary": "Jerusalem study overlay.",
                        "user_notes": "Focus on the temple setting.",
                    },
                    test_app=test_app,
                )
                self.assertEqual(create_response["status"], 201)
                study = json.loads(create_response["body"])
                self.assertEqual(study["id"], "map-study-client-123")
                self.assertEqual(study["selected_place_id"], "jerusalem")

                list_response = asgi_request("GET", "/api/map-studies?book=Romans&chapter=12", test_app=test_app)
                self.assertEqual(list_response["status"], 200)
                studies = json.loads(list_response["body"])["saved_map_studies"]
                self.assertEqual(len(studies), 1)
                self.assertEqual(studies[0]["map_notes"], [])

                open_response = asgi_request("GET", f"/api/map-studies/{study['id']}", test_app=test_app)
                self.assertEqual(open_response["status"], 200)
                self.assertIn("Jerusalem study overlay.", open_response["body"])

                note_response = asgi_request(
                    "POST",
                    "/api/map-notes",
                    json_data={
                        "id": "map-note-client-123",
                        "book": "Romans",
                        "chapter": 12,
                        "start_verse": 1,
                        "end_verse": 2,
                        "passage_reference": "Romans 12:1-2",
                        "place_id": "jerusalem",
                        "note_body": "Tie this to the temple backdrop.",
                    },
                    test_app=test_app,
                )
                self.assertEqual(note_response["status"], 201)
                note = json.loads(note_response["body"])
                self.assertEqual(note["id"], "map-note-client-123")
                self.assertEqual(note["place_id"], "jerusalem")

                updated_list = asgi_request("GET", "/api/map-studies?book=Romans&chapter=12", test_app=test_app)
                updated_studies = json.loads(updated_list["body"])["saved_map_studies"]
                self.assertEqual(len(updated_studies[0]["map_notes"]), 1)

                delete_response = asgi_request("DELETE", f"/api/map-studies/{study['id']}", test_app=test_app)
                self.assertEqual(delete_response["status"], 200)

    def test_health_route_returns_ok(self):
        response = asgi_request("GET", "/api/health")

        self.assertEqual(response["status"], 200)
        self.assertIn('"status":"ok"', response["body"])
        self.assertIn('"service":"bhf-web"', response["body"])

    def test_lexicon_diagnostics_route_reports_runtime_database(self):
        class FakeWordStudyService:
            def diagnostics(self):
                return {
                    "path": ".bhf/lexicon.sqlite",
                    "lexical_database_found": True,
                    "lexical_entry_count": 2,
                    "verse_word_count": 3,
                    "warnings": [],
                }

        with patch("bhf_web.app.WordStudyService", FakeWordStudyService):
            response = asgi_request("GET", "/api/lexicon/diagnostics")

        self.assertEqual(response["status"], 200)
        body = json.loads(response["body"])
        self.assertEqual(body["path"], ".bhf/lexicon.sqlite")
        self.assertTrue(body["lexical_database_found"])
        self.assertEqual(body["verse_word_count"], 3)

    def test_llm_health_route_reports_provider_status(self):
        class FakeAdapter:
            def health_check(self, model=None):
                return {
                    "ok": True,
                    "provider": "ollama",
                    "model": model,
                    "base_url": "http://ollama:11434",
                }

        class FakeAgent:
            def __init__(self, config):
                self.adapter = FakeAdapter()

        with patch(
            "bhf_web.app.load_web_defaults",
            return_value=SimpleNamespace(
                config=AgentConfig(
                    adapter="ollama",
                    base_url="http://ollama:11434",
                    model="qwen2.5:0.5b",
                    profile="standard",
                ),
                warning=None,
            ),
        ), patch("bhf_web.app.BHFAgent", FakeAgent):
            response = asgi_request("GET", "/api/llm/health")

        self.assertEqual(response["status"], 200)
        body = json.loads(response["body"])
        self.assertTrue(body["ok"])
        self.assertEqual(body["provider"], "ollama")
        self.assertEqual(body["model"], "qwen2.5:0.5b")

    def test_bible_books_route_returns_asv_books(self):
        response = asgi_request("GET", "/api/bible/books")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertEqual(data["books"][0]["name"], "Genesis")
        self.assertEqual(data["books"][-1]["name"], "Revelation")

    def test_bible_books_route_accepts_translation_query(self):
        with self.installed_kjv():
            response = asgi_request("GET", "/api/bible/books?translation=kjv")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertEqual(data["books"][0]["name"], "Genesis")
        self.assertEqual(data["books"][-1]["name"], "Revelation")

    def test_reader_settings_route_persists_installed_translation_default(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            translations_path = root / "translations"
            settings_path = root / "reader-settings.json"
            with patch.object(translation_storage, "TRANSLATIONS_PATH", translations_path), patch.object(
                translation_settings,
                "SETTINGS_PATH",
                settings_path,
            ):
                translation_storage.write_json_atomic(translations_path / "kjv.json", load_kjv_bible())
                translation_storage.write_json_atomic(
                    translations_path / "kjv.metadata.json",
                    {
                        "translation_id": "kjv",
                        "name": "King James Version",
                        "source_type": "beblia_xml",
                        "installed_at": "2026-07-17T00:00:00Z",
                        "license_status": "public_domain_us",
                    },
                )

                response = asgi_request("PUT", "/api/settings/reader", json_data={"default_translation": "kjv"})
                settings_response = asgi_request("GET", "/api/settings/reader")
                translations_response = asgi_request("GET", "/api/translations")
                index_response = asgi_request("GET", "/")

        self.assertEqual(response["status"], 200)
        self.assertEqual(json.loads(response["body"])["default_translation"], "kjv")
        self.assertEqual(json.loads(settings_response["body"])["default_translation"], "kjv")
        translations = json.loads(translations_response["body"])
        self.assertEqual(translations["default_translation"], "kjv")
        self.assertTrue(next(entry for entry in translations["translations"] if entry["id"] == "kjv")["default"])
        self.assertIn('data-default-translation="kjv"', index_response["body"])
        self.assertIn(
            'id="translation-select" data-reader-translation data-default-translation="kjv"',
            index_response["body"],
        )

    def test_fresh_vercel_reader_settings_returns_safe_default(self):
        with tempfile.TemporaryDirectory() as temporary:
            paths = resolve_runtime_data_paths(
                {"VERCEL": "1", "BHF_DATA_DIR": temporary}
            )
            with patch.object(
                translation_settings,
                "SETTINGS_PATH",
                paths.reader_settings_path,
            ):
                response = asgi_request("GET", "/api/settings/reader")

            self.assertEqual(response["status"], 200)
            self.assertEqual(json.loads(response["body"])["default_translation"], "kjv")
            self.assertFalse(paths.reader_settings_path.exists())

    def test_fresh_vercel_translation_endpoint_discovers_built_ins(self):
        with tempfile.TemporaryDirectory() as temporary:
            paths = resolve_runtime_data_paths(
                {"VERCEL": "1", "BHF_DATA_DIR": temporary}
            )
            with patch.object(
                translation_storage,
                "TRANSLATIONS_PATH",
                paths.translations_path,
            ), patch.object(
                translation_settings,
                "SETTINGS_PATH",
                paths.reader_settings_path,
            ):
                response = asgi_request("GET", "/api/translations/installed")

            self.assertEqual(response["status"], 200)
            payload = json.loads(response["body"])
            self.assertEqual(payload["default_translation"], "kjv")
            self.assertEqual(
                [item["id"] for item in payload["translations"]],
                ["kjv", "asv"],
            )
            self.assertTrue(
                (paths.translations_path / "translations.sqlite").is_file()
            )

    def test_translation_catalog_route_returns_curated_sections(self):
        with tempfile.TemporaryDirectory() as tmpdir, patch.object(
            translation_storage,
            "TRANSLATIONS_PATH",
            Path(tmpdir),
        ):
            response = asgi_request("GET", "/api/translations/catalog")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertEqual(
            [entry["id"] for entry in data["catalog"]],
            ["asv", "kjv", "niv", "esv", "csb", "nasb", "lsb", "nlt"],
        )
        self.assertEqual(
            [entry["id"] for entry in data["sections"]["installed"]],
            ["asv", "kjv"],
        )
        self.assertEqual(
            [entry["id"] for entry in data["sections"]["available_to_download"]],
            [],
        )
        self.assertEqual(data["sections"]["additional_english_translations"][0]["id"], "niv")
        self.assertIn(
            "This translation is copyrighted",
            data["sections"]["additional_english_translations"][0]["license_explanation"],
        )

    def test_translations_route_includes_bundled_kjv_by_default(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            with patch.object(translation_storage, "TRANSLATIONS_PATH", root / "translations"), patch.object(
                translation_settings,
                "SETTINGS_PATH",
                root / "reader-settings.json",
            ):
                response = asgi_request("GET", "/api/translations")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertEqual(data["default_translation"], "kjv")
        self.assertEqual(
            [entry["id"] for entry in data["translations"]],
            ["kjv", "asv"],
        )
        kjv = next(entry for entry in data["translations"] if entry["id"] == "kjv")
        self.assertTrue(kjv["installed"])
        self.assertFalse(kjv["can_remove"])

    def test_kjv_download_route_returns_github_metadata(self):
        with patch(
            "bhf_web.app.download_translation",
            return_value={
                "translation_id": "kjv",
                "installed": True,
                "availability": "installed",
                "offline_supported": True,
                "book_count": 66,
                "chapter_count": 1189,
                "verse_count": 31103,
                "source": "github",
                "approved_source_url": "https://raw.githubusercontent.com/Beblia/Holy-Bible-XML-Format/master/EnglishKJBible.xml",
                "repository_url": "https://github.com/Beblia/Holy-Bible-XML-Format",
                "supported_by_bhf": False,
            },
        ):
            response = asgi_request("POST", "/api/translations/kjv/download")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertEqual(data["translation_id"], "kjv")
        self.assertTrue(data["download_enabled"])
        self.assertEqual(data["source"], "github")
        self.assertIn("Beblia/Holy-Bible-XML-Format", data["repository_url"])
        self.assertTrue(data["approved_source_url"].endswith("/EnglishKJBible.xml"))
        self.assertFalse(data["supported_by_bhf"])

    def test_protected_download_route_is_license_required(self):
        response = asgi_request("POST", "/api/translations/niv/download")

        self.assertEqual(response["status"], 403)
        data = json.loads(response["body"])
        self.assertEqual(data["translation_id"], "niv")
        self.assertFalse(data["download_enabled"])
        self.assertIn("copyrighted", data["license_explanation"])

    def test_protected_translation_import_notice_requires_confirmation(self):
        response = asgi_request(
            "POST",
            "/api/translations/import/notice",
            json_data={"translation_id": "niv", "source_filename": "niv.xml"},
        )

        self.assertEqual(response["status"], 400)
        self.assertIn("obtained the file lawfully", response["body"])

    def test_bible_chapter_route_returns_verses(self):
        response = asgi_request("GET", "/api/bible/Romans/12")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertEqual(data["book"], "Romans")
        self.assertEqual(data["chapter"], 12)
        self.assertIn("living sacrifice", data["verses"][0]["text"])

    def test_bible_chapter_route_accepts_translation_query(self):
        with self.installed_kjv():
            response = asgi_request("GET", "/api/bible/John/3?translation=kjv")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertEqual(data["translation"]["id"], "KJV")
        self.assertEqual(data["book"], "John")
        self.assertIn("For God so loved the world", data["verses"][15]["text"])

    def test_bible_search_route_returns_local_results(self):
        response = asgi_request("GET", "/api/bible/search?q=living+sacrifice")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertGreater(data["total_results"], 0)
        self.assertEqual(data["results"][0]["reference"], "Romans 12:1")
        self.assertFalse(data["direct_reference"])

    def test_bible_search_route_flags_topic_fallback_for_no_hit(self):
        response = asgi_request("GET", "/api/bible/search?q=perichoresis+hypostasis+theosis")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertEqual(data["results"], [])
        self.assertTrue(data["ai_fallback_eligible"])

    def test_bible_search_route_resolves_direct_reference(self):
        response = asgi_request("GET", "/api/bible/search?q=John+1%3A1-2")

        self.assertEqual(response["status"], 200)
        data = json.loads(response["body"])
        self.assertTrue(data["direct_reference"])
        self.assertEqual(data["results"][0]["reference"], "John 1:1-2")

    def test_bible_search_fallback_job_returns_structured_candidates(self):
        data = _valid_form()
        data["query"] = "Egypt in Exodus"

        response = asgi_request("POST", "/api/bible/search/fallback/jobs", data=data)

        self.assertEqual(response["status"], 202)
        job = json.loads(response["body"])
        status = wait_for_search_job(job["job_id"])
        self.assertTrue(status["done"])

        result = asgi_request("GET", f"/api/bible/search/fallback/result/{job['job_id']}")
        self.assertEqual(result["status"], 200)
        payload = json.loads(result["body"])
        self.assertEqual(payload["source"], "ckl_fallback")
        references = [item["reference"] for item in payload["results"]]
        self.assertGreaterEqual(len(references), 2)
        self.assertLessEqual(len(references), 5)
        self.assertEqual(len(references), len(set(references)))
        self.assertTrue(all(reference.startswith("Exodus ") for reference in references))
        self.assertTrue(any(reference.startswith("Exodus 3:") for reference in references))
        self.assertIn("Exodus 1:1-22", references)
        self.assertTrue(
            all(
                {"book", "chapter", "reference", "reason", "confidence", "match_type"}.issubset(item)
                for item in payload["results"]
            )
        )

    def test_bible_search_fallback_can_run_in_one_serverless_request(self):
        data = _valid_form()
        data["query"] = "Egypt in Exodus"

        response = asgi_request("POST", "/api/bible/search/fallback", data=data)

        self.assertEqual(response["status"], 200)
        payload = json.loads(response["body"])
        self.assertEqual(payload["source"], "ckl_fallback")
        self.assertTrue(payload["results"])
        self.assertTrue(
            all(item["reference"].startswith("Exodus ") for item in payload["results"])
        )

    def test_post_ask_handles_mocked_agent_result(self):
        with patch("bhf_web.app.BHFAgent", SuccessfulJobAgent):
            response = asgi_request("POST", "/ask", data=_valid_form())

        self.assertEqual(response["status"], 200)
        self.assertIn("Answer", response["body"])
        self.assertIn("Short Answer", response["body"])
        self.assertNotIn("<h2>Answer</h2>", response["body"])
        self.assertNotIn("Profile used", response["body"])
        self.assertNotIn("Local knowledge used", response["body"])
        self.assertNotIn("Canonical Context", response["body"])
        self.assertNotIn("Metadata", response["body"])
        self.assertNotIn("local-secret", response["body"])

    def test_completed_ai_summary_can_be_saved_with_personal_notes(self):
        data = _valid_form()
        data.update(
            {
                "reader_book": "Romans",
                "reader_chapter": "12",
                "reader_start_verse": "1",
                "reader_end_verse": "2",
                "reader_selected_text": "I beseech you therefore, brethren.",
            }
        )
        with patch("bhf_web.app.BHFAgent", SuccessfulJobAgent):
            response = asgi_request("POST", "/ask", data=data)

        self.assertEqual(response["status"], 200)
        self.assertIn("data-device-study", response["body"])
        self.assertIn("data-personal-notes", response["body"])
        self.assertIn("Save Study", response["body"])

    def test_post_ask_invalid_config_returns_friendly_error(self):
        data = _valid_form()
        data["max_tokens"] = "0"

        response = asgi_request("POST", "/ask", data=data)

        self.assertEqual(response["status"], 400)
        self.assertIn("Could not ask BHF", response["body"])
        self.assertIn("max_tokens must be greater than 0", response["body"])

    def test_ask_job_reports_status_and_returns_result(self):
        with patch("bhf_web.app.BHFAgent", SuccessfulJobAgent):
            response = asgi_request("POST", "/ask/jobs", data=_valid_form())

        self.assertEqual(response["status"], 202)
        job = json.loads(response["body"])
        status = wait_for_job(job["job_id"])

        self.assertTrue(status["done"])
        self.assertIsNone(status["error"])
        self.assertEqual(status["stage"], "complete")
        self.assertIn("Waiting for model response", _history_messages(status))
        self.assertEqual(status["percent_complete"], 100.0)
        self.assertEqual(status["status"], "complete")
        self.assertIn("elapsed_total_seconds", status)
        self.assertTrue(
            all("step_index" in entry for entry in status["history"])
        )
        self.assertTrue(
            all("elapsed_current_stage_seconds" in entry for entry in status["history"])
        )

        result = asgi_request("GET", f"/ask/result/{job['job_id']}")
        self.assertEqual(result["status"], 200)
        self.assertIn("Short Answer", result["body"])
        self.assertNotIn("Metadata", result["body"])
        self.assertNotIn("Canonical Context", result["body"])
        self.assertNotIn("Developer Retrieval Inspector", result["body"])

    def test_missing_ask_job_status_and_result_are_actionable(self):
        for path in (
            "/ask/status/nonexistent",
            "/ask/result/nonexistent",
        ):
            response = asgi_request("GET", path)
            payload = json.loads(response["body"])

            self.assertEqual(response["status"], 404)
            self.assertEqual(payload["error"], "job not found")
            self.assertEqual(payload["error_category"], "job_state_missing")
            self.assertIn("Please submit the question again", payload["message"])

    def test_ask_result_shows_debug_metadata_when_enabled(self):
        debug_defaults = SimpleNamespace(
            config=AgentConfig(
                base_url="http://localhost:11434/v1",
                model="llama3.1:8b",
                profile="minimal-7b",
                debug=True,
            )
        )

        with patch("bhf_web.app.BHFAgent", SuccessfulJobAgent), patch(
            "bhf_web.routes.ask.load_web_defaults",
            return_value=debug_defaults,
        ), patch(
            "bhf_web.jobs.load_web_defaults",
            return_value=debug_defaults,
        ), patch(
            "bhf_web.jobs.settings.TEST_MODE",
            False,
        ):
            response = asgi_request("POST", "/ask/jobs", data=_valid_form())

            self.assertEqual(response["status"], 202)
            job = json.loads(response["body"])
            wait_for_job(job["job_id"])

        with patch(
            "bhf_web.routes.ask.load_web_defaults",
            return_value=debug_defaults,
        ):
            result = asgi_request("GET", f"/ask/result/{job['job_id']}")

        self.assertEqual(result["status"], 200)
        self.assertIn("Metadata", result["body"])
        self.assertIn("Canonical Context", result["body"])
        self.assertIn("canonical-object-badge-title", result["body"])
        self.assertIn("shechem", result["body"])
        self.assertIn("Profile used", result["body"])
        self.assertIn("Local knowledge used", result["body"])
        self.assertIn("Developer Retrieval Inspector", result["body"])
        self.assertIn("Prompt Preview", result["body"])
        self.assertIn("Selected Results", result["body"])

    def test_ask_result_hides_ckl_section_when_context_was_not_injected(self):
        debug_defaults = SimpleNamespace(
            config=AgentConfig(
                base_url="http://localhost:11434/v1",
                model="llama3.1:8b",
                profile="minimal-7b",
                debug=True,
            )
        )

        with patch("bhf_web.app.BHFAgent", FallbackOnlyAgent), patch(
            "bhf_web.routes.ask.load_web_defaults",
            return_value=debug_defaults,
        ), patch(
            "bhf_web.jobs.load_web_defaults",
            return_value=debug_defaults,
        ), patch(
            "bhf_web.jobs.settings.TEST_MODE",
            False,
        ):
            response = asgi_request("POST", "/ask/jobs", data=_valid_form())

            self.assertEqual(response["status"], 202)
            job = json.loads(response["body"])
            wait_for_job(job["job_id"])

        with patch(
            "bhf_web.routes.ask.load_web_defaults",
            return_value=debug_defaults,
        ):
            result = asgi_request("GET", f"/ask/result/{job['job_id']}")

        self.assertEqual(result["status"], 200)
        self.assertIn("Answer", result["body"])
        self.assertIn("Developer Retrieval Inspector", result["body"])
        self.assertNotIn("Canonical Context", result["body"])
        self.assertNotIn("canonical-object-badge-title", result["body"])
        self.assertNotIn("No results returned", result["body"])
        self.assertNotIn("No CKL results", result["body"])
        self.assertIn("CKL context injected", result["body"])
        self.assertIn("CKL fallback reason", result["body"])

    def test_ask_result_shows_shadow_prompt_preview_when_ckl_runs_in_shadow_mode(self):
        debug_defaults = SimpleNamespace(
            config=AgentConfig(
                base_url="http://localhost:11434/v1",
                model="llama3.1:8b",
                profile="minimal-7b",
                debug=True,
                canonical_library=CanonicalLibraryConfig(
                    enabled=False,
                    shadow_mode=True,
                ),
            )
        )

        with patch("bhf_web.app.BHFAgent", SuccessfulJobAgent), patch(
            "bhf_web.routes.ask.load_web_defaults",
            return_value=debug_defaults,
        ), patch(
            "bhf_web.jobs.load_web_defaults",
            return_value=debug_defaults,
        ), patch(
            "bhf_web.jobs.settings.TEST_MODE",
            False,
        ):
            response = asgi_request("POST", "/ask/jobs", data=_valid_form())

            self.assertEqual(response["status"], 202)
            job = json.loads(response["body"])
            wait_for_job(job["job_id"])

        with patch(
            "bhf_web.routes.ask.load_web_defaults",
            return_value=debug_defaults,
        ):
            result = asgi_request("GET", f"/ask/result/{job['job_id']}")

        self.assertEqual(result["status"], 200)
        self.assertIn("Rollout mode", result["body"])
        self.assertIn("Shadow Prompt Preview", result["body"])
        self.assertIn("CKL was retrieved in shadow mode", result["body"])
        self.assertIn("Selected Results", result["body"])
        self.assertIn("## Entry: Shechem", result["body"])

    def test_debug_ckl_search_endpoint_is_hidden_without_debug_mode(self):
        response = asgi_request("POST", "/api/debug/ckl-search", json_data={"query": "Shechem"})

        self.assertEqual(response["status"], 404)

    def test_runtime_storage_diagnostics_are_available_only_in_debug_mode(self):
        hidden = asgi_request("GET", "/api/debug/runtime-storage")
        self.assertEqual(hidden["status"], 404)

        debug_defaults = SimpleNamespace(
            config=AgentConfig(
                base_url="http://localhost:11434/v1",
                model="llama3.1:8b",
                debug=True,
            )
        )
        with tempfile.TemporaryDirectory() as temporary:
            cache_path = str(Path(temporary) / "presentation-cache.sqlite")
            with (
                patch(
                    "bhf_web.routes.debug.load_web_defaults",
                    return_value=debug_defaults,
                ),
                patch.dict(
                    os.environ,
                    {"BHF_PRESENTATION_CACHE_PATH": cache_path},
                    clear=False,
                ),
            ):
                response = asgi_request("GET", "/api/debug/runtime-storage")

        payload = json.loads(response["body"])
        self.assertEqual(response["status"], 200)
        self.assertEqual(payload["job_store"], "sqlite")
        self.assertTrue(payload["job_database_path"].endswith("jobs.sqlite"))
        self.assertEqual(payload["presentation_cache"]["path"], cache_path)
        self.assertEqual(payload["presentation_cache"]["entry_count"], 0)
        activity = payload["presentation_generation"]["activity"]
        self.assertIn("requests_total", activity)
        self.assertIn("provider", activity)
        self.assertIn("latency_ms", activity)

    def test_debug_ckl_search_endpoint_returns_retrieval_trace_when_enabled(self):
        with patch.dict(os.environ, {"BHF_DEBUG": "1"}, clear=False):
            response = asgi_request(
                "POST",
                "/api/debug/ckl-search",
                json_data={"query": "Why is Shechem important in Joshua 24?"},
            )

        self.assertEqual(response["status"], 200)
        payload = json.loads(response["body"])
        self.assertEqual(payload["question"], "Why is Shechem important in Joshua 24?")
        self.assertIn("analysis", payload)
        self.assertIn("search", payload)
        self.assertIn("prompt", payload)
        self.assertIn("retrieval", payload)
        self.assertIsInstance(payload["retrieval"]["duration_ms"], int)
        self.assertGreaterEqual(payload["retrieval"]["duration_ms"], 0)
        self.assertEqual(payload["search"]["results"][0]["id"], "shechem")
        self.assertTrue(payload["prompt"]["preview"])
        self.assertIn("shechem", payload["retrieval"]["selected_entry_ids"])

    def test_reader_shell_has_no_ask_bhf_handoff(self):
        response = asgi_request("GET", "/")
        companion_script = Path("bhf_web/static/study-companion.js").read_text(encoding="utf-8")
        app_routes = {getattr(route, "path", None) for route in app.routes}

        self.assertEqual(response["status"], 200)
        self.assertNotIn('data-ask-bhf', response["body"])
        self.assertNotIn('BHFAssistantHandoff', companion_script)
        self.assertNotIn("/ask/jobs", app_routes)

    def test_ancient_context_reader_job_builds_phase_one_prompt(self):
        CapturingAgent.questions = []
        data = _valid_form()
        data.update(
            {
                "question": "",
                "reader_book": "Genesis",
                "reader_chapter": "1",
                "reader_start_verse": "1",
                "reader_end_verse": "2",
                "reader_selected_text": "In the beginning God created the heavens and the earth.",
                "ask_mode": "ancient_context",
            }
        )

        with patch("bhf_web.app.BHFAgent", CapturingAgent):
            response = asgi_request("POST", "/ask/jobs", data=data)

        self.assertEqual(response["status"], 202)
        status = wait_for_job(json.loads(response["body"])["job_id"])
        self.assertTrue(status["done"])
        self.assertEqual(status["reader_reference"], "Genesis 1:1-2")
        question = CapturingAgent.questions[0]
        self.assertIn("explain the focused Cultural Context of ASV Genesis 1:1-2", question)
        self.assertIn("Question type: cultural_context", question)
        self.assertIn("Ancient Near Eastern Background", question)
        self.assertIn("Do not provide a historical timeline", question)
        self.assertIn("State uncertainty rather than guessing", question)

    def test_literary_context_reader_job_builds_phase_one_prompt(self):
        CapturingAgent.questions = []
        data = _valid_form()
        data.update(
            {
                "question": "",
                "reader_book": "Romans",
                "reader_chapter": "12",
                "reader_start_verse": "1",
                "reader_end_verse": "2",
                "reader_selected_text": "present your bodies a living sacrifice",
                "ask_mode": "literary_context",
            }
        )

        with patch("bhf_web.app.BHFAgent", CapturingAgent):
            response = asgi_request("POST", "/ask/jobs", data=data)

        self.assertEqual(response["status"], 202)
        status = wait_for_job(json.loads(response["body"])["job_id"])
        self.assertTrue(status["done"])
        self.assertEqual(status["reader_reference"], "Romans 12:1-2")
        question = CapturingAgent.questions[0]
        self.assertIn("explain the literary context of ASV Romans 12:1-2", question)
        self.assertIn("immediate paragraph, chapter, book, genre", question)
        self.assertIn("what comes before and after", question)
        self.assertIn("Avoid isolating the verse", question)
        self.assertIn("genre awareness", question)

    def test_cross_references_reader_job_builds_phase_two_prompt(self):
        CapturingAgent.questions = []
        data = _valid_form()
        data.update(
            {
                "question": "",
                "reader_book": "John",
                "reader_chapter": "1",
                "reader_start_verse": "1",
                "reader_end_verse": "2",
                "reader_selected_text": "In the beginning was the Word",
                "ask_mode": "cross_references",
            }
        )

        with patch("bhf_web.app.BHFAgent", CapturingAgent):
            response = asgi_request("POST", "/ask/jobs", data=data)

        self.assertEqual(response["status"], 202)
        status = wait_for_job(json.loads(response["body"])["job_id"])
        self.assertTrue(status["done"])
        self.assertEqual(status["reader_reference"], "John 1:1-2")
        question = CapturingAgent.questions[0]
        self.assertIn("give cross references for ASV John 1:1-2", question)
        self.assertIn("direct quotations", question)
        self.assertIn("strong references from possible references", question)
        self.assertIn("Do not dump a huge list", question)

    def test_related_ot_themes_reader_job_builds_phase_two_prompt(self):
        CapturingAgent.questions = []
        data = _valid_form()
        data.update(
            {
                "question": "",
                "reader_book": "Romans",
                "reader_chapter": "12",
                "reader_start_verse": "1",
                "reader_end_verse": "2",
                "reader_selected_text": "present your bodies a living sacrifice",
                "ask_mode": "related_ot_themes",
            }
        )

        with patch("bhf_web.app.BHFAgent", CapturingAgent):
            response = asgi_request("POST", "/ask/jobs", data=data)

        self.assertEqual(response["status"], 202)
        status = wait_for_job(json.loads(response["body"])["job_id"])
        self.assertTrue(status["done"])
        self.assertEqual(status["reader_reference"], "Romans 12:1-2")
        question = CapturingAgent.questions[0]
        self.assertIn("identify related Old Testament themes", question)
        self.assertIn("covenant", question)
        self.assertIn("strong versus possible thematic links", question)
        self.assertIn("Avoid speculative connections", question)

    def test_fulfillment_nt_reader_job_builds_phase_three_prompt(self):
        CapturingAgent.questions = []
        data = _valid_form()
        data.update(
            {
                "question": "",
                "reader_book": "Isaiah",
                "reader_chapter": "53",
                "reader_start_verse": "4",
                "reader_end_verse": "6",
                "reader_selected_text": "he was wounded for our transgressions",
                "ask_mode": "fulfillment_nt",
            }
        )

        with patch("bhf_web.app.BHFAgent", CapturingAgent):
            response = asgi_request("POST", "/ask/jobs", data=data)

        self.assertEqual(response["status"], 202)
        status = wait_for_job(json.loads(response["body"])["job_id"])
        self.assertTrue(status["done"])
        self.assertEqual(status["reader_reference"], "Isaiah 53:4-6")
        question = CapturingAgent.questions[0]
        self.assertIn("evaluate fulfillment in the NT for ASV Isaiah 53:4-6", question)
        self.assertIn("quoted, echoed, developed, fulfilled", question)
        self.assertIn("direct NT citation", question)
        self.assertIn("Avoid forcing Christological or prophetic readings", question)

    def test_compare_translations_reader_job_builds_phase_four_prompt(self):
        CapturingAgent.questions = []
        data = _valid_form()
        data.update(
            {
                "question": "",
                "reader_book": "John",
                "reader_chapter": "1",
                "reader_start_verse": "1",
                "reader_end_verse": "2",
                "reader_selected_text": "In the beginning was the Word",
                "ask_mode": "compare_translations",
            }
        )

        with self.installed_kjv(), patch("bhf_web.app.BHFAgent", CapturingAgent):
            response = asgi_request("POST", "/ask/jobs", data=data)
            self.assertEqual(response["status"], 202)
            status = wait_for_job(json.loads(response["body"])["job_id"])

        self.assertTrue(status["done"])
        self.assertEqual(status["reader_reference"], "John 1:1-2")
        question = CapturingAgent.questions[0]
        self.assertIn("look up and compare John 1:1-2", question)
        for translation_id in ("LSB", "ESV", "ASV", "KJV", "NIV", "CSB"):
            self.assertIn(translation_id, question)
        self.assertIn("live, transient lookup", question)
        self.assertIn("Do not store, persist, or cache", question)
        self.assertNotIn("Comparison data by verse", question)
        self.assertIn("Do not overstate the significance of minor wording differences", question)

    def test_timeline_reader_job_builds_phase_five_prompt(self):
        CapturingAgent.questions = []
        data = _valid_form()
        data.update(
            {
                "question": "",
                "reader_book": "Exodus",
                "reader_chapter": "12",
                "reader_start_verse": "1",
                "reader_end_verse": "2",
                "reader_selected_text": "Speak ye unto all the congregation of Israel",
                "ask_mode": "timeline",
            }
        )

        with patch("bhf_web.app.BHFAgent", CapturingAgent):
            response = asgi_request("POST", "/ask/jobs", data=data)

        self.assertEqual(response["status"], 202)
        status = wait_for_job(json.loads(response["body"])["job_id"])
        self.assertTrue(status["done"])
        self.assertEqual(status["reader_reference"], "Exodus 12:1-2")
        question = CapturingAgent.questions[0]
        self.assertIn("place ASV Exodus 12:1-2 on the biblical timeline", question)
        self.assertIn("Broad period", question)
        self.assertIn("Prefer broad historical placement over fake precision", question)
        self.assertIn("If exact dating is uncertain, say so plainly", question)

    def test_maps_reader_job_builds_phase_six_prompt(self):
        CapturingAgent.questions = []
        data = _valid_form()
        data.update(
            {
                "question": "",
                "reader_book": "Acts",
                "reader_chapter": "16",
                "reader_start_verse": "6",
                "reader_end_verse": "10",
                "reader_selected_text": "they were forbidden of the Holy Spirit to speak the word in Asia",
                "ask_mode": "maps",
            }
        )

        with patch("bhf_web.app.BHFAgent", CapturingAgent):
            response = asgi_request("POST", "/ask/jobs", data=data)

        self.assertEqual(response["status"], 202)
        status = wait_for_job(json.loads(response["body"])["job_id"])
        self.assertTrue(status["done"])
        self.assertEqual(status["reader_reference"], "Acts 16:6-10")
        question = CapturingAgent.questions[0]
        self.assertIn("give geography notes for ASV Acts 16:6-10", question)
        self.assertIn("Broad region", question)
        self.assertIn("Do not invent locations if uncertain", question)
        self.assertIn("Keep this as a geography helper until real map data is added", question)

    def test_note_routes_create_update_delete_and_filter(self):
        for method, path in (
            ("GET", "/api/notes/Romans/12"),
            ("POST", "/api/notes"),
            ("PUT", "/api/notes/note-client-123"),
            ("DELETE", "/api/notes/note-client-123"),
        ):
            response = asgi_request(method, path, json_data={"body": "private"})
            self.assertEqual(response["status"], 410)
            self.assertTrue(json.loads(response["body"])["device_only"])

    def test_highlight_routes_create_delete_and_filter(self):
        for method, path in (
            ("GET", "/api/highlights/Romans/12"),
            ("POST", "/api/highlights"),
            ("DELETE", "/api/highlights/highlight-client-123"),
        ):
            response = asgi_request(method, path, json_data={"selected_text": "private"})
            self.assertEqual(response["status"], 410)
            self.assertTrue(json.loads(response["body"])["device_only"])

    def test_saved_study_routes_create_list_open_and_delete(self):
        for method, path in (
            ("GET", "/api/saved-studies?book=Romans&chapter=12"),
            ("GET", "/api/saved-studies/study-client-123"),
            ("POST", "/api/saved-studies"),
            ("DELETE", "/api/saved-studies/study-client-123"),
        ):
            response = asgi_request(method, path, json_data={"answer": "private"})
            self.assertEqual(response["status"], 410)
            self.assertTrue(json.loads(response["body"])["device_only"])

    def test_word_study_reader_job_builds_guarded_prompt(self):
        CapturingAgent.questions = []
        data = _valid_form()
        data.update(
            {
                "question": "",
                "reader_book": "John",
                "reader_chapter": "1",
                "reader_start_verse": "1",
                "reader_end_verse": "1",
                "reader_selected_text": "Word",
                "ask_mode": "word_study",
            }
        )

        with patch("bhf_web.app.BHFAgent", CapturingAgent):
            response = asgi_request("POST", "/ask/jobs", data=data)

        self.assertEqual(response["status"], 202)
        job = json.loads(response["body"])
        status = wait_for_job(job["job_id"])
        self.assertTrue(status["done"])
        self.assertEqual(status["reader_reference"], "John 1:1")
        question = CapturingAgent.questions[0]
        self.assertIn("selected word or phrase is from the ASV English text", question)
        self.assertIn("Do not claim exact Hebrew/Greek alignment", question)
        self.assertIn("Do not invent Strong's numbers", question)
        self.assertIn("actual lexicon/interlinear", question)
        self.assertIn("possible Greek terms", question)

    def test_general_question_reader_job_ignores_passage_context(self):
        CapturingAgent.questions = []
        data = _valid_form()
        data.update(
            {
                "question": "Who was Paul?",
                "reader_book": "Romans",
                "reader_chapter": "12",
                "reader_start_verse": "1",
                "reader_end_verse": "2",
                "reader_selected_text": "present your bodies a living sacrifice",
                "question_scope": "general_question",
            }
        )

        with patch("bhf_web.app.BHFAgent", CapturingAgent):
            response = asgi_request("POST", "/ask/jobs", data=data)

        self.assertEqual(response["status"], 202)
        job = json.loads(response["body"])
        status = wait_for_job(job["job_id"])
        self.assertTrue(status["done"])
        self.assertIsNone(status["reader_reference"])
        question = CapturingAgent.questions[0]
        self.assertEqual(question, "Who was Paul?")

        result = asgi_request("GET", f"/ask/result/{job['job_id']}")
        self.assertEqual(result["status"], 200)
        self.assertNotIn("Save Study", result["body"])
        self.assertNotIn("ASV Romans 12:1-2", result["body"])

    def test_topic_reader_job_without_general_scope_inherits_passage_context(self):
        CapturingAgent.questions = []
        data = _valid_form()
        data.update(
            {
                "question": "Who was Samson?",
                "reader_book": "John",
                "reader_chapter": "1",
                "reader_start_verse": "1",
                "reader_end_verse": "1",
                "reader_selected_text": "In the beginning was the Word",
            }
        )

        with patch("bhf_web.app.BHFAgent", CapturingAgent):
            response = asgi_request("POST", "/ask/jobs", data=data)

        self.assertEqual(response["status"], 202)
        job = json.loads(response["body"])
        status = wait_for_job(job["job_id"])
        self.assertTrue(status["done"])
        self.assertEqual(status["reader_reference"], "John 1:1")
        question = CapturingAgent.questions[0]
        self.assertIn("Using BHF, explain ASV John 1:1.", question)
        self.assertIn("User question: Who was Samson?", question)
        self.assertIn("Selected text (ASV John 1:1):\nIn the beginning was the Word", question)

    def test_passage_reader_job_without_study_action_inherits_selection(self):
        CapturingAgent.questions = []
        data = _valid_form()
        data.update(
            {
                "question": "What does this mean?",
                "reader_book": "John",
                "reader_chapter": "1",
                "reader_start_verse": "1",
                "reader_end_verse": "1",
                "reader_selected_text": "In the beginning was the Word",
            }
        )

        with patch("bhf_web.app.BHFAgent", CapturingAgent):
            response = asgi_request("POST", "/ask/jobs", data=data)

        self.assertEqual(response["status"], 202)
        job = json.loads(response["body"])
        status = wait_for_job(job["job_id"])
        self.assertTrue(status["done"])
        self.assertEqual(status["reader_reference"], "John 1:1")
        question = CapturingAgent.questions[0]
        self.assertIn("Using BHF, explain ASV John 1:1.", question)
        self.assertIn("User question: What does this mean?", question)
        self.assertIn("Selected text (ASV John 1:1):\nIn the beginning was the Word", question)

    def test_reader_toolbar_omits_duplicate_chapter_buttons(self):
        response = asgi_request("GET", "/")

        self.assertEqual(response["status"], 200)
        self.assertNotIn("data-testid=\"chapter-prev\"", response["body"])
        self.assertNotIn("data-testid=\"chapter-next\"", response["body"])

    def test_reader_shell_has_no_external_ask_bhf_handoff(self):
        response = asgi_request("GET", "/")

        self.assertEqual(response["status"], 200)
        body = response["body"]
        self.assertNotIn('data-ask-bhf', body)
        self.assertNotIn('assistant-handoff.js', body)
        self.assertNotIn('data-ai-setup', body)
        self.assertNotIn('data-ai-settings', body)
        self.assertNotIn('name="adapter"', body)
        self.assertNotIn('name="model"', body)
        self.assertNotIn('data-testid="ask-submit"', body)
        self.assertNotIn('model-settings.js', body)
        self.assertNotIn('BHF Geography Fallback', body)
        self.assertNotIn('data-testid="agent-status"', body)
        self.assertNotIn('data-testid="answer-output"', body)
        self.assertNotIn('AI explains', body)

    def test_ask_job_marks_previous_running_step_complete(self):
        job = AskJob(job_id="job-1")
        job.emit(status_event("queued", "Queued", 1, status="running"))
        job.emit(
            status_event(
                "loading_profile",
                "Loading BHF profile",
                6,
                status="running",
            )
        )

        self.assertEqual(job.history[0].status, "complete")
        self.assertEqual(job.history[1].status, "running")

    def test_ask_job_surfaces_agent_errors_with_failed_stage(self):
        with patch("bhf_web.app.BHFAgent", ErrorAgent):
            response = asgi_request("POST", "/ask/jobs", data=_valid_form())

        self.assertEqual(response["status"], 202)
        job = json.loads(response["body"])
        status = wait_for_job(job["job_id"])

        self.assertTrue(status["done"])
        self.assertIn("timed out", status["error"])
        self.assertEqual(status["error_category"], "provider_timeout")
        self.assertEqual(status["failed_stage"], "waiting_for_model_response")
        self.assertEqual(status["status"], "error")

        result = asgi_request("GET", f"/ask/result/{job['job_id']}")
        self.assertEqual(result["status"], 504)
        self.assertIn("timed out", result["body"])
        self.assertIn("failed during waiting for model response", result["body"])

    def test_ask_job_surfaces_provider_rate_limit_with_http_429(self):
        with patch("bhf_web.app.BHFAgent", RateLimitAgent):
            response = asgi_request("POST", "/ask/jobs", data=_valid_form())

        self.assertEqual(response["status"], 202)
        job = json.loads(response["body"])
        status = wait_for_job(job["job_id"])

        self.assertTrue(status["done"])
        self.assertEqual(status["error_category"], "provider_rate_limit")
        self.assertEqual(status["status_code"], 429)
        self.assertEqual(status["failed_stage"], "waiting_for_model_response")
        self.assertIn("Free-model daily request limit reached.", status["error"])
        self.assertIn("OpenRouter account/free-tier quota", status["error"])

        result = asgi_request("GET", f"/ask/result/{job['job_id']}")
        self.assertEqual(result["status"], 429)
        self.assertIn("Free-model daily request limit reached.", result["body"])
        self.assertIn("failed during waiting for model response", result["body"])

    def test_ask_job_maps_invalid_model_output_to_unprocessable_entity(self):
        with patch("bhf_web.app.BHFAgent", InvalidOutputAgent):
            response = asgi_request("POST", "/ask/jobs", data=_valid_form())

        self.assertEqual(response["status"], 202)
        job = json.loads(response["body"])
        wait_for_job(job["job_id"])

        result = asgi_request("GET", f"/ask/result/{job['job_id']}")
        self.assertEqual(result["status"], 422)
        self.assertIn("Invalid model output", result["body"])


class FakeAgent:
    def __init__(self, config):
        self.config = config

    def ask(self, question, status_callback=None, canonical_fact_packet=None):
        if status_callback is not None:
            status_callback(status_event("loading_profile", "Loading BHF profile", 6))
            status_callback(
                status_event(
                    "contacting_model_backend",
                    "Contacting model backend",
                    10,
                    status="running",
                )
            )
            status_callback(
                status_event(
                    "waiting_for_model_response",
                    "Waiting for model response",
                    11,
                    status="running",
                )
            )
            status_callback(status_event("validating_response", "Validating response", 14))
            status_callback(status_event("formatting_answer", "Finalizing answer", 15))
            status_callback(status_event("complete", "Complete", 16, status="complete"))
        return fake_result(self.config, errors=["example adapter error"])


class ErrorAgent(FakeAgent):
    def ask(self, question, status_callback=None, canonical_fact_packet=None):
        if status_callback is not None:
            status_callback(
                status_event(
                    "contacting_model_backend",
                    "Contacting model backend",
                    10,
                    status="running",
                )
            )
            status_callback(
                status_event(
                    "waiting_for_model_response",
                    "Waiting for model response",
                    11,
                    status="running",
                )
            )
            status_callback(
                {
                    "stage": "error",
                    "message": "Model backend error",
                    "step_index": 11,
                    "total_steps": 16,
                    "percent_complete": 68.8,
                    "timestamp": "2026-01-01T00:00:00Z",
                    "elapsed_total_seconds": 1.0,
                    "elapsed_current_stage_seconds": 0.5,
                    "status": "error",
                    "details": {
                        "failed_stage": "waiting_for_model_response",
                        "errors": ["OpenAI-compatible endpoint timed out: timed out"],
                    },
                }
            )
        return fake_result(
            self.config,
            errors=["OpenAI-compatible endpoint timed out: timed out"],
            pipeline_overrides={
                "error_category": "provider_timeout",
                "failed_stage": "waiting_for_model_response",
            },
        )


class InvalidOutputAgent(FakeAgent):
    def ask(self, question, status_callback=None, canonical_fact_packet=None):
        return fake_result(
            self.config,
            errors=["Invalid model output: Model response JSON contained no extractable answer text."],
            answer_text="",
            pipeline_overrides={"error_category": "invalid_model_output"},
        )


class RateLimitAgent(FakeAgent):
    def ask(self, question, status_callback=None, canonical_fact_packet=None):
        provider_error = (
            "OpenRouter request failed: HTTP 429: "
            "Free-model daily request limit reached. "
            "(rate-limit source: OpenRouter account/free-tier quota; "
            "model: google/gemma-4-26b-a4b-it:free)"
        )
        return fake_result(
            self.config,
            errors=[provider_error],
            answer_text="",
            pipeline_overrides={
                "error_category": "provider_rate_limit",
                "failed_stage": "waiting_for_model_response",
            },
        )


class SuccessfulJobAgent(FakeAgent):
    def ask(self, question, status_callback=None, canonical_fact_packet=None):
        if status_callback is not None:
            status_callback(status_event("loading_profile", "Loading BHF profile", 6))
            status_callback(
                status_event(
                    "contacting_model_backend",
                    "Contacting model backend",
                    10,
                    status="running",
                )
            )
            status_callback(
                status_event(
                    "waiting_for_model_response",
                    "Waiting for model response",
                    11,
                    status="running",
                )
            )
            status_callback(status_event("complete", "Complete", 16, status="complete"))
        return fake_result(self.config, errors=[])


class FallbackOnlyAgent(SuccessfulJobAgent):
    def ask(self, question, status_callback=None, canonical_fact_packet=None):
        if status_callback is not None:
            status_callback(status_event("loading_profile", "Loading BHF profile", 6))
            status_callback(
                status_event(
                    "contacting_model_backend",
                    "Contacting model backend",
                    10,
                    status="running",
                )
            )
            status_callback(
                status_event(
                    "waiting_for_model_response",
                    "Waiting for model response",
                    11,
                    status="running",
                )
            )
            status_callback(status_event("complete", "Complete", 16, status="complete"))
        return fake_result(
            self.config,
            errors=[],
            canonical_context=None,
            canonical_object_ids=[],
            pipeline_overrides={
                "canonical_library_context": None,
                "canonical_library_object_ids": [],
                "canonical_library_retrieval_method": None,
                "canonical_library_topic_count": 0,
                "canonical_library_prompt_tokens": 0,
                "canonical_library_prompt_mode": "fallback_to_model",
                "canonical_library_strong_match": False,
                "ckl_attempted": True,
                "ckl_result_count": 0,
                "ckl_context_injected": False,
                "fallback_to_model": True,
                "fallback_reason": "no_relevant_ckl_results",
            },
        )


class CapturingAgent(SuccessfulJobAgent):
    questions = []

    def ask(self, question, status_callback=None, canonical_fact_packet=None):
        self.__class__.questions.append(question)
        return super().ask(question, status_callback=status_callback)


def status_event(stage, message, step_index, status="complete"):
    return {
        "stage": stage,
        "message": message,
        "step_index": step_index,
        "total_steps": 16,
        "percent_complete": round((step_index / 16) * 100, 1),
        "timestamp": "2026-01-01T00:00:00Z",
        "elapsed_total_seconds": float(step_index),
        "elapsed_current_stage_seconds": 0.25,
        "status": status,
    }


def canonical_context_stub():
    return {
        "query": "Shechem covenant context",
        "retrieved_topics": [
            {
                "id": "shechem",
                "title": "Shechem",
                "type": "place",
                "review_status": "approved",
                "content_status": "complete",
                "confidence": "strong",
                "match_type": "alias",
                "reason": "Matched alias Shechem.",
                "matched_fields": ["aliases"],
                "matched_terms": ["shechem"],
                "scripture_references": [
                    {
                        "reference": "Joshua 24:1",
                        "relationship": "covenant renewal",
                        "notes": "",
                    }
                ],
            },
            {
                "id": "abraham",
                "title": "Abraham",
                "type": "person",
                "review_status": "approved",
                "content_status": "complete",
                "confidence": "strong",
                "match_type": "relationship",
                "reason": "Included through covenant background.",
                "matched_fields": ["related_objects"],
                "matched_terms": ["abraham"],
                "scripture_references": [
                    {
                        "reference": "Genesis 12:1-7",
                        "relationship": "promise",
                        "notes": "",
                    }
                ],
            },
        ],
        "metadata": {
            "retrieval_method": "keyword",
            "query": "Shechem covenant context",
        },
    }


def fake_result(
    config,
    errors,
    *,
    answer_text: str = "## Short Answer\nAnswer with **method**.",
    canonical_context=None,
    canonical_object_ids=None,
    pipeline_overrides: dict[str, object] | None = None,
):
    canonical_library = getattr(config, "canonical_library", None)
    enabled = bool(getattr(canonical_library, "enabled", True))
    shadow_mode = bool(getattr(canonical_library, "shadow_mode", False) and not enabled)
    injected = enabled and not shadow_mode
    loaded = enabled or shadow_mode

    if canonical_context is None and loaded:
        canonical_context = canonical_context_stub()
    if canonical_object_ids is None:
        canonical_object_ids = ["shechem", "abraham"] if injected else []

    pipeline = {
        "canonical_library_enabled": enabled,
        "canonical_library_shadow_mode": shadow_mode,
        "canonical_library_rollout_mode": (
            "shadow" if shadow_mode else "enabled" if enabled else "disabled"
        ),
        "canonical_library_loaded": loaded,
        "canonical_library_object_ids": list(canonical_object_ids or []),
        "canonical_library_retrieval_method": "keyword" if loaded else None,
        "canonical_library_topic_count": 2 if injected else 0,
        "canonical_library_prompt_tokens": 1200 if injected else 0,
        "canonical_library_prompt_mode": "summary" if injected else "disabled",
        "canonical_library_strong_match": injected,
        "canonical_library_strict_mode": False,
        "canonical_library_fallback_to_model": not injected,
        "ckl_attempted": loaded,
        "ckl_result_count": 2 if injected else 0,
        "ckl_context_injected": injected,
        "fallback_to_model": not injected,
        "fallback_reason": None if injected else ("shadow_mode" if shadow_mode else "ckl_disabled"),
    }
    if shadow_mode:
        pipeline["canonical_library_shadow_prompt_mode"] = "summary"
    if pipeline_overrides:
        pipeline.update(pipeline_overrides)
        if "canonical_library_object_ids" in pipeline_overrides:
            canonical_object_ids = list(pipeline_overrides["canonical_library_object_ids"] or [])
        if "canonical_library_context" in pipeline_overrides:
            canonical_context = pipeline_overrides["canonical_library_context"]

    if not pipeline.get("canonical_library_loaded"):
        canonical_context = None

    return AgentResult(
        answer_text=answer_text,
        reference_context=ReferenceContext(
            book="Romans",
            chapter=12,
            verse=1,
            testament="NT",
            is_reference_based=True,
            confidence=0.9,
        ),
        genre_context=GenreContext(primary_genre="epistle"),
        question_context=QuestionContext(question_type="context", confidence=0.8),
        profile_used=config.profile,
        validation_result=ValidationResult(
            passed=True,
            score=90,
            warnings=["example warning"],
        ),
        model_metadata={
            "answer_mode": config.answer_mode,
            "local_knowledge_keys": ["ruach"],
            "canonical_library_object_ids": list(canonical_object_ids or []),
            "canonical_library_retrieval_method": pipeline["canonical_library_retrieval_method"],
            "canonical_library_context": canonical_context,
            "canonical_library_rollout_mode": pipeline["canonical_library_rollout_mode"],
            "canonical_library_shadow_mode": shadow_mode,
            "canonical_library_loaded": loaded,
            "pipeline": pipeline,
        },
        errors=errors,
    )


def _valid_form():
    return {
        "question": "What does Romans 12:1 mean?",
        "profile": "minimal-7b",
        "answer_mode": "study",
        "model": "local-model",
        "base_url": "http://localhost:1234/v1",
        "temperature": "0.3",
        "max_tokens": "1024",
        "timeout_seconds": "600",
        "show_method_notes": "on",
        "memory_max_turns": "8",
    }


def wait_for_job(job_id):
    for _attempt in range(20):
        response = asgi_request("GET", f"/ask/status/{job_id}")
        status = json.loads(response["body"])
        if status.get("done"):
            return status
        time.sleep(0.01)
    raise AssertionError(f"job did not complete: {job_id}")


def wait_for_search_job(job_id):
    # A cold CKL load can take more than five seconds on CI and small local
    # runners even though the fallback completes normally.
    for _attempt in range(600):
        response = asgi_request("GET", f"/api/bible/search/fallback/status/{job_id}")
        status = json.loads(response["body"])
        if status.get("done"):
            return status
        time.sleep(0.05)
    raise AssertionError(f"search job did not complete: {job_id}")


def _history_messages(status):
    return [entry["message"] for entry in status["history"]]


def asgi_request(method, path, data=None, json_data=None, test_app=None, headers=None):
    target_app = test_app or app
    assert target_app is not None
    return asyncio.run(_asgi_request(target_app, method, path, data, json_data, headers=headers))


async def _asgi_request(target_app, method, path, data=None, json_data=None, headers=None):
    if "?" in path:
        path, query_string = path.split("?", 1)
    else:
        query_string = ""
    if json_data is not None:
        body = json.dumps(json_data).encode("utf-8")
        content_type = b"application/json"
    else:
        body = urlencode(data or {}).encode("utf-8")
        content_type = b"application/x-www-form-urlencoded"
    request_headers = [(b"host", b"testserver")]
    for header_name, header_value in (headers or {}).items():
        encoded_name = str(header_name).lower().encode("latin-1")
        encoded_value = str(header_value).encode("latin-1")
        request_headers = [
            existing
            for existing in request_headers
            if existing[0] != encoded_name
        ]
        request_headers.append((encoded_name, encoded_value))
    if body:
        request_headers.extend(
            [
                (b"content-type", content_type),
                (b"content-length", str(len(body)).encode("ascii")),
            ]
        )
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": query_string.encode("ascii"),
        "headers": request_headers,
        "client": ("127.0.0.1", 123),
        "server": ("testserver", 80),
    }
    messages = []
    request_sent = False

    disconnect_event = asyncio.Event()

    async def receive():
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        await disconnect_event.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)

    loop = asyncio.get_running_loop()
    wakeup = None

    def schedule_wakeup():
        nonlocal wakeup
        wakeup = loop.call_later(0.05, schedule_wakeup)

    # This direct ASGI runner has no socket activity to wake the selector while
    # a route awaits AnyIO's worker thread. Keep the test loop ticking so a
    # completed worker result is serviced just as it is by the live-server
    # browser tests.
    schedule_wakeup()
    try:
        await target_app(scope, receive, send)
    finally:
        if wakeup is not None:
            wakeup.cancel()
    status = next(
        message["status"]
        for message in messages
        if message["type"] == "http.response.start"
    )
    chunks = [
        message.get("body", b"")
        for message in messages
        if message["type"] == "http.response.body"
    ]
    return {
        "status": status,
        "body": b"".join(chunks).decode("utf-8"),
        "headers": {
            name.decode("latin-1").lower(): value.decode("latin-1")
            for message in messages
            if message["type"] == "http.response.start"
            for name, value in message.get("headers", [])
        },
    }


if __name__ == "__main__":
    unittest.main()
