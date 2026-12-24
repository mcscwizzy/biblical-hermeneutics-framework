"""Permanent security regression tests for PLAISIO's web boundary.

These tests use isolated local app instances, temporary study databases, and
synthetic credential strings only. They never contact a live deployment or
perform intrusive scanning.
"""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import yaml

from bhf_web.app import create_app
from bhf_web.security import (
    build_content_security_policy,
    diagnostic_endpoint_enabled,
    is_private_path,
    is_production_runtime,
    maintainer_tools_enabled,
    max_request_bytes,
    origin_of_url,
)
from bhf_web.services.map_kml import load_journey
from tests.support.study_db import initialized_database


SYNTHETIC_SECRET = "sk-synthetic-phase6d-not-a-real-secret-000000"
PRODUCTION_MARKERS = (
    "VERCEL",
    "BHF_ENVIRONMENT",
    "BHF_DEPLOYMENT_ENVIRONMENT",
    "APP_ENV",
    "ENVIRONMENT",
    "NODE_ENV",
)


@pytest.fixture(autouse=True)
def clean_security_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in list(os.environ):
        if key.startswith("BHF_") or key in PRODUCTION_MARKERS:
            monkeypatch.delenv(key, raising=False)


@pytest.fixture
def study_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    database = tmp_path / "study.sqlite"
    initialized_database(database)
    monkeypatch.setattr("bhf_web.app.STUDY_DB_PATH", str(database))
    monkeypatch.setattr("bhf_web.app.COMMENTARY_DB_PATH", str(tmp_path / "commentary.sqlite"))
    return database


async def _request(
    target_app: Any,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    json_data: Any = None,
    content: bytes | str | None = None,
) -> httpx.Response:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=target_app),
        base_url="http://testserver",
    ) as client:
        kwargs: dict[str, Any] = {"headers": headers or {}}
        if json_data is not None:
            kwargs["json"] = json_data
        elif content is not None:
            kwargs["content"] = content
        return await client.request(method, path, **kwargs)


def call(
    target_app: Any,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    json_data: Any = None,
    content: bytes | str | None = None,
) -> httpx.Response:
    return asyncio.run(
        _request(
            target_app,
            method,
            path,
            headers=headers,
            json_data=json_data,
            content=content,
        )
    )


async def _raw_request(
    target_app: Any,
    method: str,
    path: str,
    *,
    body_chunks: list[bytes] | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], str]:
    request_headers: list[tuple[bytes, bytes]] = [(b"host", b"testserver")]
    for name, value in (headers or {}).items():
        request_headers.append((name.lower().encode("latin-1"), value.encode("latin-1")))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": request_headers,
        "client": ("127.0.0.1", 123),
        "server": ("testserver", 80),
    }
    pending = list(body_chunks if body_chunks is not None else [b""])
    messages: list[dict[str, Any]] = []
    disconnect_event = asyncio.Event()

    async def receive() -> dict[str, Any]:
        if pending:
            chunk = pending.pop(0)
            return {"type": "http.request", "body": chunk, "more_body": bool(pending)}
        await disconnect_event.wait()
        return {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        messages.append(message)

    await asyncio.wait_for(target_app(scope, receive, send), timeout=5)
    status = next(message["status"] for message in messages if message["type"] == "http.response.start")
    response_headers = {
        name.decode("latin-1").lower(): value.decode("latin-1")
        for message in messages
        if message["type"] == "http.response.start"
        for name, value in message.get("headers", [])
    }
    body = b"".join(message.get("body", b"") for message in messages if message["type"] == "http.response.body")
    return status, response_headers, body.decode("utf-8", errors="replace")


def raw_call(
    target_app: Any,
    method: str,
    path: str,
    *,
    body_chunks: list[bytes] | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], str]:
    return asyncio.run(_raw_request(target_app, method, path, body_chunks=body_chunks, headers=headers))


def test_production_detection_and_opt_in_guards() -> None:
    assert is_production_runtime({}) is False
    assert is_production_runtime({"VERCEL": "1"}) is True
    assert is_production_runtime({"BHF_ENVIRONMENT": "production"}) is True
    assert is_production_runtime({"NODE_ENV": "production"}) is True

    assert maintainer_tools_enabled({}) is False
    assert maintainer_tools_enabled({"BHF_LOCAL_MAINTAINER_TOOLS": "1"}) is False
    assert maintainer_tools_enabled({"BHF_LOCAL_MAINTAINER_TOOLS": "1", "BHF_ENVIRONMENT": "local"}) is True
    assert maintainer_tools_enabled(
        {"BHF_LOCAL_MAINTAINER_TOOLS": "1", "BHF_ENVIRONMENT": "local", "VERCEL": "1"}
    ) is False

    assert diagnostic_endpoint_enabled({}) is True
    assert diagnostic_endpoint_enabled({"VERCEL": "1"}) is False
    assert diagnostic_endpoint_enabled(
        {"VERCEL": "1", "BHF_ALLOW_PRODUCTION_DIAGNOSTICS": "1"}
    ) is True

    assert origin_of_url("https://backend.example.com/api/v1") == "https://backend.example.com"
    assert origin_of_url("javascript:alert(1)") == ""
    assert origin_of_url("not a url") == ""

    assert max_request_bytes({}) == 5 * 1024 * 1024
    assert max_request_bytes({"BHF_MAX_REQUEST_BYTES": "128"}) == 128
    assert max_request_bytes({"BHF_MAX_REQUEST_BYTES": "invalid"}) == 5 * 1024 * 1024

    assert is_private_path("/api/curation/export") is True
    assert is_private_path("/api/map-studies/abc") is True
    assert is_private_path("/api/maps/catalog") is False


def test_content_security_policy_is_restrictive_and_includes_remote_backend() -> None:
    policy = build_content_security_policy(["https://backend.example.com"])
    directives = {part.split(" ", 1)[0]: part for part in policy.split("; ")}
    assert directives["default-src"] == "default-src 'self'"
    assert directives["object-src"] == "object-src 'none'"
    assert directives["frame-ancestors"] == "frame-ancestors 'none'"
    assert directives["form-action"] == "form-action 'self'"
    assert directives["script-src"] == "script-src 'self' https://cdn.apple-cloudkit.com"
    assert "unsafe-inline" not in directives["script-src"]
    assert "unsafe-eval" not in policy
    assert "https://backend.example.com" in directives["connect-src"]
    assert "https://login.microsoftonline.com" in directives["connect-src"]


def test_security_headers_cover_html_static_https_and_private_responses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target_app = create_app()
    index = call(target_app, "GET", "/")
    assert index.status_code == 200
    csp = index.headers["content-security-policy"]
    assert "default-src 'self'" in csp
    assert "object-src 'none'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "script-src 'self' https://cdn.apple-cloudkit.com" in csp
    script_directive = next(part for part in csp.split("; ") if part.startswith("script-src"))
    assert "unsafe-inline" not in script_directive
    assert index.headers["x-content-type-options"] == "nosniff"
    assert index.headers["x-frame-options"] == "DENY"
    assert index.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in index.headers["permissions-policy"]
    assert "strict-transport-security" not in index.headers

    secured = call(target_app, "GET", "/", headers={"X-Forwarded-Proto": "https"})
    assert "max-age=31536000" in secured.headers["strict-transport-security"]

    static = call(target_app, "GET", "/static/style.css")
    assert static.status_code == 200
    assert static.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'self'" in static.headers["content-security-policy"]

    monkeypatch.setenv("VERCEL", "1")
    production_app = create_app()
    private = call(production_app, "GET", "/api/lexicon/diagnostics")
    assert private.status_code == 404
    assert "no-store" in private.headers["cache-control"]
    assert "private" in private.headers["cache-control"]

    monkeypatch.setenv("BHF_BACKEND_MODE", "remote")
    monkeypatch.setenv("BHF_API_BASE_URL", "https://backend.example.com/api")
    remote_app = create_app()
    remote_index = call(remote_app, "GET", "/")
    assert "https://backend.example.com" in remote_index.headers["content-security-policy"]
    assert "https://backend.example.com/api" not in remote_index.headers["content-security-policy"]


def test_maintainer_routes_are_hidden_by_default_and_in_production(
    study_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    local_default = create_app()
    for method, path in (
        ("GET", "/curation"),
        ("GET", "/canonical/editor"),
        ("GET", "/api/curation/export"),
        ("POST", "/api/curation/confidence_labels"),
    ):
        response = call(local_default, method, path, json_data={} if method == "POST" else None)
        assert response.status_code == 404, (method, path)

    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("BHF_LOCAL_MAINTAINER_TOOLS", "1")
    monkeypatch.setenv("BHF_ENVIRONMENT", "local")
    production_app = create_app()
    assert call(production_app, "GET", "/curation").status_code == 404
    assert call(production_app, "GET", "/canonical/editor").status_code == 404
    assert call(
        production_app,
        "POST",
        "/canonical/editor/joel",
        content="record_json=%7B%7D",
        headers={"content-type": "application/x-www-form-urlencoded"},
    ).status_code == 404
    assert call(production_app, "POST", "/api/curation/confidence_labels", json_data={}).status_code == 404

    monkeypatch.delenv("VERCEL")
    local_opt_in = create_app()
    page = call(local_opt_in, "GET", "/curation")
    assert page.status_code == 200
    assert "BHF Curation" in page.text
    export = call(local_opt_in, "GET", "/api/curation/export")
    assert export.status_code == 200


def test_diagnostic_endpoints_require_local_runtime_or_explicit_production_authorization(
    study_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("BHF_DEBUG", "1")
    production_app = create_app()
    for method, path in (
        ("GET", "/api/lexicon/diagnostics"),
        ("GET", "/api/commentary/diagnostics"),
        ("GET", "/api/debug/runtime-storage"),
        ("POST", "/api/debug/ckl-search"),
    ):
        response = call(production_app, method, path, json_data={"query": "Shechem"} if method == "POST" else None)
        assert response.status_code == 404, (method, path)

    monkeypatch.setattr(
        "bhf_web.app.WordStudyService",
        lambda: SimpleNamespace(diagnostics=lambda: {"lexical_database_found": False}),
    )
    monkeypatch.setattr(
        "bhf_web.routes.commentary.CommentaryService",
        lambda **_kwargs: SimpleNamespace(
            diagnostics=lambda: {
                "available": False,
                "reason": "commentary_database_error",
                "detail": f"sqlite failure containing {SYNTHETIC_SECRET}",
            },
            repository=SimpleNamespace(available=False),
        ),
    )
    monkeypatch.setattr(
        "bhf_web.routes.debug.build_search_inspector_payload",
        lambda *_args, **_kwargs: {"question": "Shechem"},
    )
    monkeypatch.setenv("BHF_ALLOW_PRODUCTION_DIAGNOSTICS", "1")
    authorized_app = create_app()
    lexicon = call(authorized_app, "GET", "/api/lexicon/diagnostics")
    assert lexicon.status_code == 200
    commentary = call(authorized_app, "GET", "/api/commentary/diagnostics")
    assert commentary.status_code == 200
    assert "detail" not in commentary.json()
    assert SYNTHETIC_SECRET not in commentary.text
    debug_storage = call(authorized_app, "GET", "/api/debug/runtime-storage")
    assert debug_storage.status_code == 200
    debug_search = call(authorized_app, "POST", "/api/debug/ckl-search", json_data={"query": "Shechem"})
    assert debug_search.status_code == 200


def test_editorial_preview_is_unavailable_in_production_even_with_local_opt_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("BHF_ENVIRONMENT", "local")
    monkeypatch.setenv("BHF_LOCAL_EDITORIAL_PREVIEW", "1")
    target_app = create_app()
    assert target_app.state.runtime_config["editorialPreviewEnabled"] is False
    paths = {getattr(route, "path", "") for route in target_app.routes}
    assert not any("editorial-preview" in path for path in paths)
    page = call(target_app, "GET", "/research/naked-bible/editorial-preview")
    assert page.status_code == 404
    passages = call(
        target_app,
        "GET",
        "/api/research/naked-bible/editorial-preview/passages?book=Jude&chapter=1",
    )
    assert passages.status_code == 404


def test_map_records_are_device_only_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VERCEL", "1")
    target_app = create_app()
    for method, path in (
        ("GET", "/api/map-studies"),
        ("GET", "/api/map-studies/private-study-id"),
        ("POST", "/api/map-studies"),
        ("DELETE", "/api/map-studies/private-study-id"),
        ("POST", "/api/map-notes"),
    ):
        response = call(
            target_app,
            method,
            path,
            json_data={"user_notes": SYNTHETIC_SECRET, "note_body": SYNTHETIC_SECRET} if method == "POST" else None,
        )
        assert response.status_code == 410, (method, path)
        payload = response.json()
        assert payload.get("device_only") is True
        assert SYNTHETIC_SECRET not in response.text
        assert "no-store" in response.headers["cache-control"]


def test_sensitive_files_and_repository_metadata_are_not_served(study_db: Path) -> None:
    target_app = create_app()
    for path in (
        "/.env",
        "/.env.example",
        "/.git/config",
        "/local.config.json",
        "/unused-study.sqlite",
        "/frontend/index.html",
        "/bhf_web/app.py",
        "/framework/canonical_library/objects/books/genesis.json",
    ):
        response = call(target_app, "GET", path)
        assert response.status_code in {404, 405}, path
        assert "sk-" not in response.text

    for path in (
        "/static/../.env",
        "/static/../local.config.json",
        "/static/..%2f.env",
        "/static/%2e%2e/.env",
        "/static/.git/config",
    ):
        status, _headers, body = raw_call(target_app, "GET", path)
        assert status in {400, 403, 404}, path
        assert SYNTHETIC_SECRET not in body
        assert "DATABASE_URL" not in body

    allowed = call(target_app, "GET", "/static/style.css")
    assert allowed.status_code == 200


def test_repository_ignore_rules_exclude_local_state_and_keep_required_packaging() -> None:
    gitignore = Path(".gitignore").read_text(encoding="utf-8").splitlines()
    dockerignore = Path(".dockerignore").read_text(encoding="utf-8").splitlines()
    vercelignore = Path(".vercelignore").read_text(encoding="utf-8").splitlines()

    for lines in (gitignore, dockerignore):
        assert ".env" in lines
        assert ".env.*" in lines
        assert "*.sqlite" in lines
        assert "local.config.json" in lines
    assert "*.sqlite-*" in dockerignore
    assert "*.bak" in dockerignore
    assert "*.backup" in dockerignore

    assert ".bhf-data/**" in vercelignore
    assert ".env*" in vercelignore
    assert "local.config.json" in vercelignore
    assert ".git/**" in vercelignore
    assert "/*.sqlite" in vercelignore
    assert "*.sqlite" not in vercelignore
    assert "**/*.sqlite" not in vercelignore

    assert not any(
        line == "*.sqlite" or line == "**/*.sqlite"
        for line in vercelignore
        if line and not line.startswith("#")
    )
    assert all(not line.startswith("framework/") for line in vercelignore if line and not line.startswith("#"))

    if Path(".git").exists():
        tracked = subprocess.run(
            ["git", "ls-files"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.splitlines()

        def forbidden(path: str) -> bool:
            name = Path(path).name
            return (
                name == ".env"
                or (name.startswith(".env.") and name != ".env.example")
                or name == "local.config.json"
                or name.endswith((".sqlite", ".db", ".bak", ".backup", ".pem", ".key"))
                or ".sqlite-" in name
                or name.startswith("id_rsa")
            )

        assert [path for path in tracked if forbidden(path)] == []


def test_oversized_requests_are_rejected_without_echoing_input(
    study_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BHF_MAX_REQUEST_BYTES", "64")
    target_app = create_app()

    declared = call(
        target_app,
        "POST",
        "/api/study/actions",
        headers={"Content-Type": "application/json"},
        content=json.dumps({"action": "context", "query": SYNTHETIC_SECRET}).encode("utf-8"),
    )
    assert declared.status_code == 413
    assert declared.json() == {"error": "request_too_large"}
    assert SYNTHETIC_SECRET not in declared.text

    chunked = raw_call(
        target_app,
        "POST",
        "/api/study/actions",
        headers={"content-type": "application/json"},
        body_chunks=[b'{"action":"context",', f' "query":"{SYNTHETIC_SECRET}'.encode("utf-8")],
    )
    assert chunked[0] == 413
    assert SYNTHETIC_SECRET not in chunked[2]
    assert json.loads(chunked[2]) == {"error": "request_too_large"}

    allowed = call(target_app, "POST", "/api/study/actions", json_data={"action": "unsupported-action"})
    assert allowed.status_code == 400
    assert allowed.status_code != 413


def test_unsafe_input_validation_and_error_sanitization(
    study_db: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    target_app = create_app()

    invalid_json = call(
        target_app,
        "POST",
        "/api/study/actions",
        headers={"Content-Type": "application/json"},
        content="{not-json " + SYNTHETIC_SECRET,
    )
    assert invalid_json.status_code == 400
    assert SYNTHETIC_SECRET not in invalid_json.text
    assert "JSONDecodeError" not in invalid_json.text
    assert invalid_json.json()["error"] == "JSON body must be valid JSON"

    non_object = call(target_app, "POST", "/api/translations/import/notice", json_data=["not", "an", "object"])
    assert non_object.status_code == 400
    assert non_object.json()["error"] == "request body must be a JSON object"

    settings_non_object = call(target_app, "PUT", "/api/settings/reader", json_data=["not", "an", "object"])
    assert settings_non_object.status_code == 400

    assert load_journey(tmp_path, "../outside") is None
    assert load_journey(tmp_path, "nested/journey") is None
    status, _headers, _body = raw_call(target_app, "GET", "/api/maps/journeys/..%2Fpackage.kml")
    assert status == 404
    bad_place = call(target_app, "GET", "/api/maps/places/bad%20id.kml")
    assert bad_place.status_code == 404

    assert call(target_app, "GET", "/api/archaeology?limit=0").status_code == 422
    assert call(target_app, "GET", "/api/archaeology?limit=9999").status_code == 422
    assert call(target_app, "GET", "/api/maps/search?q=Jerusalem&limit=9999").status_code == 422

    def failing_execute(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError(f"unexpected internal failure: {SYNTHETIC_SECRET}")

    monkeypatch.setattr("bhf_agent.study_actions.StudyActionRouter.execute", failing_execute)
    failed = call(target_app, "POST", "/api/study/actions", json_data={"action": "context"})
    assert failed.status_code == 500
    assert failed.json() == {"error": "Could not load the study action."}
    assert SYNTHETIC_SECRET not in failed.text
    assert "detail" not in failed.json()

    def failing_lookup(*_args: Any, **_kwargs: Any) -> Any:
        raise sqlite3.DatabaseError(f"database failure {SYNTHETIC_SECRET}")

    monkeypatch.setattr(
        "bhf_web.routes.commentary.CommentaryService",
        lambda **_kwargs: SimpleNamespace(
            diagnostics=lambda: {"available": False},
            repository=SimpleNamespace(available=True),
            lookup_chapter=failing_lookup,
            source=lambda: None,
        ),
    )
    chapter_app = create_app()
    chapter_error = call(chapter_app, "GET", "/api/commentary/Ruth/3")
    assert chapter_error.status_code == 500
    assert chapter_error.json() == {
        "available": False,
        "reason": "commentary_database_error",
        "entries": [],
    }
    assert SYNTHETIC_SECRET not in chapter_error.text
    assert "detail" not in chapter_error.json()


def test_cross_origin_writes_are_blocked_but_same_origin_and_allowed_origins_work(
    study_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target_app = create_app()
    blocked = call(
        target_app,
        "POST",
        "/api/study/actions",
        headers={"Origin": "https://attacker.example"},
        json_data={"action": "unsupported-action"},
    )
    assert blocked.status_code == 403
    assert blocked.json() == {"error": "cross_origin_request_blocked"}
    assert "default-src 'self'" in blocked.headers["content-security-policy"]

    same_origin = call(
        target_app,
        "POST",
        "/api/study/actions",
        headers={"Origin": "http://testserver"},
        json_data={"action": "unsupported-action"},
    )
    assert same_origin.status_code == 400

    monkeypatch.setenv("BHF_CORS_ORIGINS", "https://reader.example")
    cors_app = create_app()
    allowed = call(
        cors_app,
        "POST",
        "/api/study/actions",
        headers={"Origin": "https://reader.example"},
        json_data={"action": "unsupported-action"},
    )
    assert allowed.status_code == 400
    assert allowed.headers["access-control-allow-origin"] == "https://reader.example"

    preflight = call(
        cors_app,
        "OPTIONS",
        "/api/study/actions",
        headers={
            "Origin": "https://attacker.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert preflight.status_code == 400


def test_ci_workflows_use_read_permissions_and_immutable_action_pins() -> None:
    dependabot = yaml.safe_load(Path(".github/dependabot.yml").read_text(encoding="utf-8"))
    ecosystems = {entry["package-ecosystem"] for entry in dependabot["updates"]}
    assert {"pip", "npm", "github-actions"} <= ecosystems

    for workflow_path in sorted(Path(".github/workflows").glob("*.yml")):
        workflow = yaml.safe_load(workflow_path.read_text(encoding="utf-8"))
        permissions = workflow.get("permissions") or {}
        assert permissions.get("contents") == "read", workflow_path
        for job in (workflow.get("jobs") or {}).values():
            for step in job.get("steps") or []:
                uses = step.get("uses")
                if not uses:
                    continue
                assert uses.startswith("actions/"), (workflow_path, uses)
                reference = uses.split("@", 1)[1]
                assert len(reference) == 40 and all(
                    character in "0123456789abcdef" for character in reference
                ), (workflow_path, uses)

    validate = Path(".github/workflows/validate.yml").read_text(encoding="utf-8")
    assert "tests/test_security_hardening.py" in validate
    assert "tests/frontend/security-hardening.test.js" in validate


def test_service_worker_and_templates_assets_are_hardened() -> None:
    service_worker = Path("bhf_web/static/sw.js").read_text(encoding="utf-8")
    index = Path("bhf_web/templates/index.html").read_text(encoding="utf-8")
    htmx = Path("bhf_web/static/htmx-lite.js").read_text(encoding="utf-8")
    catalog = Path("bhf_web/static/naked-bible-catalog.js").read_text(encoding="utf-8")

    for private in (
        "/api/curation",
        "/curation",
        "/canonical/editor",
        "/api/debug/",
        "/api/lexicon/diagnostics",
        "/api/commentary/diagnostics",
        "/api/map-studies",
        "/api/map-notes",
        "/api/research/naked-bible/editorial-preview/",
    ):
        assert private in service_worker
    assert "responseAllowsCache" in service_worker
    assert 'cacheControl.includes("no-store")' in service_worker
    assert 'cacheControl.includes("private")' in service_worker
    assert "/static/theme-init.js" in service_worker
    assert "/static/runtime-config.js" in service_worker

    assert "theme-init.js" in index
    assert "runtime-config.js" in index
    assert 'id="BHFRuntimeConfig" type="application/json"' in index
    assert "window.BHFRuntimeConfig = {{ runtime_config|tojson }}" not in index
    assert "onerror=" not in htmx
    assert "data-archaeology-media-image" in htmx
    assert 'addEventListener("error", markFailed' in htmx
    assert "safeExternalUrl" in catalog
