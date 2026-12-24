"""Security guards, response headers, and request limits for the web app."""

from __future__ import annotations

import os
from typing import Any, Mapping
from urllib.parse import urlsplit

from fastapi.responses import JSONResponse


DEFAULT_MAX_REQUEST_BYTES = 5 * 1024 * 1024
WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
PRODUCTION_MARKERS = (
    "VERCEL",
    "AWS_LAMBDA_FUNCTION_NAME",
    "K_SERVICE",
    "WEBSITE_INSTANCE_ID",
    "DYNO",
    "FLY_APP_NAME",
)
LOCAL_ENVIRONMENT_NAMES = frozenset({"local", "development", "dev"})
PRODUCTION_ENVIRONMENT_NAMES = frozenset({"prod", "production"})
ENVIRONMENT_KEYS = (
    "BHF_ENVIRONMENT",
    "BHF_DEPLOYMENT_ENVIRONMENT",
    "APP_ENV",
    "ENVIRONMENT",
    "NODE_ENV",
)
PRIVATE_PATH_PREFIXES = (
    "/curation",
    "/canonical/editor",
    "/api/curation",
    "/api/debug",
    "/api/research/naked-bible/editorial-preview",
    "/api/research/trails",
    "/api/research/library",
    "/api/lexicon/diagnostics",
    "/api/commentary/diagnostics",
    "/api/map-studies",
    "/api/map-notes",
    "/research/naked-bible/editorial-preview",
)
# Third-party origins used by existing optional features (map tiles, study
# vault OneDrive and CloudKit). Static scripts remain same-origin except the
# optional CloudKit loader already referenced by study-vault.js.
BASE_CONNECT_SRC_ORIGINS = (
    "https://login.microsoftonline.com",
    "https://graph.microsoft.com",
    "https://api.apple-cloudkit.com",
    "https://cdn.apple-cloudkit.com",
)


def _is_truthy(value: Any) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def is_production_runtime(environ: Mapping[str, str] | None = None) -> bool:
    """Return whether known production/deployment markers are present."""

    env = os.environ if environ is None else environ
    if any(_is_truthy(env.get(key)) for key in PRODUCTION_MARKERS):
        return True
    return any(
        str(env.get(key, "")).strip().lower() in PRODUCTION_ENVIRONMENT_NAMES
        for key in ENVIRONMENT_KEYS
    )


def local_opt_in_enabled(
    opt_in_env: str,
    environ: Mapping[str, str] | None = None,
) -> bool:
    """Require an explicit opt-in on a local/development runtime."""

    env = os.environ if environ is None else environ
    if str(env.get(opt_in_env, "")).strip() != "1":
        return False
    if str(env.get("BHF_ENVIRONMENT", "")).strip().lower() not in LOCAL_ENVIRONMENT_NAMES:
        return False
    return not is_production_runtime(env)


def maintainer_tools_enabled(environ: Mapping[str, str] | None = None) -> bool:
    """Return whether local CKL editor and curation write tools are enabled."""

    return local_opt_in_enabled("BHF_LOCAL_MAINTAINER_TOOLS", environ)


def diagnostic_endpoint_enabled(environ: Mapping[str, str] | None = None) -> bool:
    """Return whether diagnostic HTTP endpoints may respond on this runtime."""

    env = os.environ if environ is None else environ
    if not is_production_runtime(env):
        return True
    return str(env.get("BHF_ALLOW_PRODUCTION_DIAGNOSTICS", "")).strip() == "1"


def max_request_bytes(environ: Mapping[str, str] | None = None) -> int:
    """Return the configured maximum request body size in bytes."""

    env = os.environ if environ is None else environ
    raw = str(env.get("BHF_MAX_REQUEST_BYTES", "")).strip()
    if not raw:
        return DEFAULT_MAX_REQUEST_BYTES
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_MAX_REQUEST_BYTES
    return value if value > 0 else DEFAULT_MAX_REQUEST_BYTES


def origin_of_url(value: str) -> str:
    """Return a scheme and host origin for an http(s) URL, otherwise empty."""

    parsed = urlsplit(str(value or "").strip())
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    return ""


def build_content_security_policy(extra_connect_origins: tuple[str, ...] | list[str] = ()) -> str:
    """Build the application Content Security Policy header."""

    connect_sources = ["'self'", *BASE_CONNECT_SRC_ORIGINS]
    for origin in extra_connect_origins:
        if origin and origin not in connect_sources:
            connect_sources.append(origin)
    return "; ".join(
        (
            "default-src 'self'",
            "base-uri 'self'",
            "object-src 'none'",
            "frame-ancestors 'none'",
            "form-action 'self'",
            "script-src 'self' https://cdn.apple-cloudkit.com",
            "style-src 'self' 'unsafe-inline'",
            "img-src 'self' data: blob: https:",
            "font-src 'self' data:",
            f"connect-src {' '.join(connect_sources)}",
            "frame-src 'self' https://*.apple-cloudkit.com https://appleid.apple.com",
            "manifest-src 'self'",
            "worker-src 'self'",
        )
    )


def is_private_path(path: str) -> bool:
    """Return whether a response path must not be stored by shared caches."""

    normalized = str(path or "").split("?", 1)[0]
    for prefix in PRIVATE_PATH_PREFIXES:
        if normalized == prefix or normalized.startswith(prefix + "/"):
            return True
    return False


def _is_https_scope(scope: Mapping[str, Any]) -> bool:
    if str(scope.get("scheme") or "").lower() == "https":
        return True
    for name, value in scope.get("headers") or []:
        if name.lower() == b"x-forwarded-proto":
            first = value.decode("latin-1").split(",", 1)[0].strip().lower()
            return first == "https"
    return False


def _header_value(scope: Mapping[str, Any], name: bytes) -> str:
    for header_name, header_value in scope.get("headers") or []:
        if header_name.lower() == name:
            return header_value.decode("latin-1").strip()
    return ""


class SecurityHeadersMiddleware:
    """Add defensive HTTP headers to every application response."""

    def __init__(self, app: Any, *, csp: str) -> None:
        self.app = app
        self.csp = csp

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: dict[str, Any]) -> None:
            if message.get("type") == "http.response.start":
                headers = list(message.get("headers") or [])
                existing = {name.lower() for name, _ in headers}

                def add_missing(name: str, value: str) -> None:
                    encoded_name = name.lower().encode("latin-1")
                    if encoded_name not in existing:
                        headers.append((encoded_name, value.encode("latin-1")))
                        existing.add(encoded_name)

                add_missing("Content-Security-Policy", self.csp)
                add_missing("X-Content-Type-Options", "nosniff")
                add_missing("X-Frame-Options", "DENY")
                add_missing("Referrer-Policy", "strict-origin-when-cross-origin")
                add_missing(
                    "Permissions-Policy",
                    "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()",
                )
                if is_private_path(str(scope.get("path") or "")):
                    add_missing("Cache-Control", "no-store, private, max-age=0")
                    add_missing("Pragma", "no-cache")
                if _is_https_scope(scope):
                    add_missing(
                        "Strict-Transport-Security",
                        "max-age=31536000; includeSubDomains",
                    )
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)


def _request_origin(scope: Mapping[str, Any]) -> str:
    host = _header_value(scope, b"host")
    if not host:
        server = scope.get("server") or ("", 0)
        host = f"{server[0]}:{server[1]}" if server[1] else str(server[0])
    scheme = "https" if _is_https_scope(scope) else str(scope.get("scheme") or "http").lower()
    return f"{scheme}://{host}".lower()


class OriginValidationMiddleware:
    """Block cross-origin state-changing requests that are not explicitly allowed."""

    def __init__(self, app: Any, *, allowed_origins: tuple[str, ...] | list[str] = ()) -> None:
        self.app = app
        self.allowed_origins = {
            str(origin).strip().rstrip("/").lower()
            for origin in allowed_origins
            if str(origin).strip()
        }

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        method = str(scope.get("method") or "GET").upper()
        if scope.get("type") == "http" and method in WRITE_METHODS:
            origin = _header_value(scope, b"origin").rstrip("/").lower()
            if origin:
                same_origin = origin == _request_origin(scope)
                if not same_origin and origin not in self.allowed_origins:
                    response = JSONResponse({"error": "cross_origin_request_blocked"}, status_code=403)
                    await response(scope, receive, send)
                    return
        await self.app(scope, receive, send)


class RequestSizeLimitMiddleware:
    """Reject oversized write request bodies before route handlers parse them."""

    def __init__(self, app: Any, *, max_bytes: int | None = None) -> None:
        self.app = app
        self.max_bytes = max_bytes

    def _limit(self) -> int:
        return self.max_bytes if self.max_bytes is not None else max_request_bytes()

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        method = str(scope.get("method") or "GET").upper()
        if scope.get("type") != "http" or method not in WRITE_METHODS:
            await self.app(scope, receive, send)
            return

        limit = self._limit()
        content_length = _header_value(scope, b"content-length")
        if content_length:
            try:
                declared_length = int(content_length)
            except ValueError:
                declared_length = None
            if declared_length is not None and declared_length > limit:
                response = JSONResponse({"error": "request_too_large"}, status_code=413)
                await response(scope, receive, send)
                return

        chunks: list[bytes] = []
        total = 0
        while True:
            message = await receive()
            if message.get("type") == "http.disconnect":
                await self.app(scope, receive, send)
                return
            body = message.get("body", b"") or b""
            total += len(body)
            if total > limit:
                response = JSONResponse({"error": "request_too_large"}, status_code=413)
                await response(scope, receive, send)
                return
            chunks.append(body)
            if not message.get("more_body", False):
                break

        full_body = b"".join(chunks)
        delivered = False

        async def replay_receive() -> dict[str, Any]:
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": full_body, "more_body": False}
            return await receive()

        await self.app(scope, replay_receive, send)
