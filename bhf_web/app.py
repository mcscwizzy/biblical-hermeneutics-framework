"""FastAPI app for the local BHF Agent web UI."""

from __future__ import annotations

import json
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from .cold_start_diagnostics import (
    ColdStartDiagnosticsMiddleware,
    diagnostic_stage,
    diagnostics_enabled,
    record_import_completion,
    record_startup_stage,
)

from fastapi import FastAPI, Request
from fastapi.routing import APIRoute
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from bhf_agent.bible import (
    BibleError,
    list_books,
    list_translation_books,
    load_translation_bible,
    search_bible_text,
    resolve_translation_chapter,
)
from bhf_agent.translation_catalog import (
    catalog_by_id,
    import_translation,
    translation_selector_sections,
)
from bhf_agent.translation_installer import (
    TranslationInstallError,
    download_translation,
    get_translation_installation,
    list_installed_translations,
    remove_translation,
)
from bhf_agent.translation_settings import (
    get_default_reader_translation,
    save_reader_settings,
    set_default_reader_translation,
)
from bhf_agent.lexicon import WordStudyService
from bhf_agent.study_db import (
    StudyDataError,
    get_source,
    list_sources,
)

from . import settings
from .routes.canonical import register_canonical_routes
from .routes.canonical import register_canonical_editor_routes
from .routes.curation import register_curation_routes
from .routes.debug import register_debug_routes
from .routes.maps import register_map_routes
from .routes.archaeology import register_archaeology_routes
from .routes.commentary import register_commentary_routes
from .routes.narrative_explorer import register_narrative_explorer_routes
from .routes.naked_bible import register_naked_bible_routes
from .routes.unified_research import register_unified_research_routes
from .routes.retired_commentary import router as retired_commentary_router
from .routes.study import register_study_routes
from .offline import build_offline_manifest, build_offline_pack
from .runtime import load_cors_origins, load_runtime_config
from .security import (
    OriginValidationMiddleware,
    RequestSizeLimitMiddleware,
    SecurityHeadersMiddleware,
    build_content_security_policy,
    diagnostic_endpoint_enabled,
    origin_of_url,
)
from .services.companion_context import CompanionContextService
from .services.ckl_provider import VerifiedCKLProvider
from .services.narrative_explorer import NarrativeExplorerService
from .services.research_trails import ResearchTrailService
from .services.unified_research import UnifiedResearchService


record_import_completion("fastapi_module_import")
PACKAGE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(PACKAGE_DIR / "templates"))
STUDY_DB_PATH = settings.STUDY_DB_PATH
COMMENTARY_DB_PATH = settings.COMMENTARY_DB_PATH
LOGGER = logging.getLogger(__name__)


class DiagnosticFastAPI(FastAPI):
    """FastAPI app that times lazy middleware-stack construction when enabled."""

    async def __call__(self, scope, receive, send):
        app_call = super().__call__
        if diagnostics_enabled():
            await ColdStartDiagnosticsMiddleware(app_call)(scope, receive, send)
        else:
            await app_call(scope, receive, send)

    def build_middleware_stack(self):
        started_at = time.perf_counter()
        stack = super().build_middleware_stack()
        record_startup_stage("middleware_stack_initialization", started_at)
        return stack


class DiagnosticAPIRoute(APIRoute):
    """Measure FastAPI dependency resolution and route dispatch as one span."""

    def get_route_handler(self):
        route_handler = super().get_route_handler()

        async def timed_route_handler(request: Request):
            with diagnostic_stage("fastapi_dependency_and_route_handler"):
                return await route_handler(request)

        return timed_route_handler


def static_asset(path: str) -> str:
    """Return same-origin static asset paths that are safe behind HTTPS proxies."""
    return f"/static/{path.lstrip('/')}"


templates.env.globals["static_asset"] = static_asset


class ForwardedProtoMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http":
            forwarded_proto = _first_forwarded_header_value(
                scope.get("headers", []),
                b"x-forwarded-proto",
            )
            if forwarded_proto in {"http", "https"}:
                scope = dict(scope)
                scope["scheme"] = forwarded_proto
        await self.app(scope, receive, send)


def _first_forwarded_header_value(headers, name: bytes) -> str:
    for header_name, header_value in headers:
        if header_name.lower() == name:
            return (
                header_value.decode("latin-1")
                .split(",", 1)[0]
                .strip()
                .lower()
            )
    return ""


def create_app() -> FastAPI:
    construction_started = time.perf_counter()
    runtime_config = load_runtime_config()
    if runtime_config["backendConfigError"]:
        LOGGER.error(
            "BHF backend routing configuration error: %s",
            runtime_config["backendConfigError"],
        )
    diagnostics_on = diagnostics_enabled()
    app_class = DiagnosticFastAPI if diagnostics_on else FastAPI
    ckl_provider = VerifiedCKLProvider()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        ckl_provider.start()
        try:
            yield
        finally:
            ckl_provider.close()

    docs_enabled = str(os.environ.get("BHF_ENABLE_API_DOCS", "")).strip() == "1"
    web_app = app_class(
        title="BHF Bible Reader",
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    if diagnostics_on:
        web_app.router.route_class = DiagnosticAPIRoute
    registration_started = time.perf_counter()
    web_app.state.runtime_config = runtime_config
    web_app.state.ckl_provider = ckl_provider
    cors_origins = load_cors_origins()
    if cors_origins:
        web_app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
            allow_headers=[
                "Accept",
                "Content-Type",
                "X-BHF-Offline-Pack",
                "X-BHF-Refresh",
            ],
            expose_headers=["Retry-After", "X-BHF-Offline"],
            allow_credentials=False,
        )
    web_app.add_middleware(RequestSizeLimitMiddleware)
    connect_origins: list[str] = []
    if runtime_config["backendMode"] == "remote":
        api_origin = origin_of_url(runtime_config["apiBaseUrl"])
        if api_origin:
            connect_origins.append(api_origin)
    web_app.add_middleware(
        OriginValidationMiddleware,
        allowed_origins=cors_origins,
    )
    web_app.add_middleware(
        SecurityHeadersMiddleware,
        csp=build_content_security_policy(connect_origins),
    )
    web_app.add_middleware(ForwardedProtoMiddleware)
    web_app.mount(
        "/static",
        StaticFiles(directory=str(PACKAGE_DIR / "static")),
        name="static",
    )

    def shared_context(extra: dict[str, object] | None = None) -> dict[str, object]:
        context: dict[str, object] = {
            "runtime_config": runtime_config,
        }
        if extra:
            context.update(extra)
        return context

    @web_app.get("/manifest.webmanifest", include_in_schema=False)
    async def manifest() -> Response:
        manifest_data = {
            "name": runtime_config["appName"],
            "short_name": runtime_config["shortName"],
            # The original manifest's implicit ID resolves to its start URL.
            "id": "/",
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            "description": "Read Scripture, explore its context, and reflect with your own notes and study journal.",
            "background_color": runtime_config["backgroundColor"],
            "theme_color": runtime_config["themeColor"],
            "icons": [
                {
                    "src": f"/static/icons/{name}.png?v=20261219brand1",
                    "sizes": f"{size}x{size}",
                    "type": "image/png",
                    "purpose": purpose,
                }
                for name, size, purpose in (
                    ("icon-192", 192, "any"),
                    ("icon-512", 512, "any"),
                    ("maskable", 512, "maskable"),
                )
            ],
        }
        return Response(
            content=json.dumps(manifest_data, separators=(",", ":")),
            media_type="application/manifest+json",
        )

    @web_app.get("/sw.js", include_in_schema=False)
    async def service_worker() -> Response:
        return Response(
            content=(PACKAGE_DIR / "static" / "sw.js").read_text(encoding="utf-8"),
            media_type="application/javascript",
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )

    @web_app.get("/api/health", response_class=JSONResponse)
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "bhf-web"}

    @web_app.get("/api/offline/manifest", response_class=JSONResponse)
    async def offline_manifest() -> JSONResponse:
        return JSONResponse(build_offline_manifest())

    @web_app.get("/api/offline/packs/{pack_id}", response_class=JSONResponse)
    async def offline_pack(pack_id: str) -> JSONResponse:
        try:
            payload = await run_in_threadpool(
                build_offline_pack,
                pack_id,
                study_db_path=STUDY_DB_PATH,
                canonical_library_provider=ckl_provider.get_library,
            )
            return JSONResponse(payload)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)

    @web_app.get("/api/lexicon/diagnostics", response_class=JSONResponse)
    async def lexicon_diagnostics() -> JSONResponse:
        if not diagnostic_endpoint_enabled():
            return JSONResponse({"error": "not_found"}, status_code=404)
        return JSONResponse(WordStudyService().diagnostics())

    @web_app.get("/favicon.ico", include_in_schema=False)
    async def favicon() -> Response:
        return Response(content=b"", media_type="image/x-icon")

    @web_app.get("/offline", response_class=HTMLResponse)
    async def offline(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request,
            "offline.html",
            shared_context(),
        )

    @web_app.get("/sources", response_class=HTMLResponse)
    async def sources_index(request: Request) -> HTMLResponse:
        sources = list_sources(path=STUDY_DB_PATH)
        return templates.TemplateResponse(
            request,
            "sources.html",
            {
                "sources": sources,
            },
        )

    @web_app.get("/sources/{source_id}", response_class=HTMLResponse)
    async def source_detail(request: Request, source_id: str) -> HTMLResponse:
        try:
            source = get_source(source_id, path=STUDY_DB_PATH)
        except StudyDataError as exc:
            return templates.TemplateResponse(
                request,
                "sources.html",
                {
                    "sources": list_sources(path=STUDY_DB_PATH),
                    "error": str(exc),
                },
                status_code=404,
            )
        return templates.TemplateResponse(
            request,
            "source.html",
            {
                "source": source,
            },
        )

    @web_app.get("/api/sources", response_class=JSONResponse)
    async def api_sources() -> JSONResponse:
        return JSONResponse({"sources": list_sources(path=STUDY_DB_PATH)})

    @web_app.get("/api/sources/{source_id}", response_class=JSONResponse)
    async def api_source(source_id: str) -> JSONResponse:
        try:
            return JSONResponse(get_source(source_id, path=STUDY_DB_PATH))
        except StudyDataError as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)

    @web_app.get("/", response_class=HTMLResponse)
    async def index(request: Request) -> HTMLResponse:
        response = templates.TemplateResponse(
            request,
            "index.html",
            shared_context(
                {
                    "books": list_books(),
                    "default_translation": get_default_reader_translation(),
                    "test_mode": settings.TEST_MODE,
                }
            ),
        )
        if runtime_config["backendMode"] == "remote" or any(
            request.query_params.get(name)
            for name in ("code", "state", "error", "error_description")
        ):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
            response.headers["Pragma"] = "no-cache"
            if any(
                request.query_params.get(name)
                for name in ("code", "state", "error", "error_description")
            ):
                response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @web_app.get("/api/bible/books", response_class=JSONResponse)
    async def bible_books(translation: str | None = None) -> JSONResponse:
        try:
            return JSONResponse({"books": list_translation_books(translation or get_default_reader_translation())})
        except BibleError as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)

    def _installed_translation_ids() -> list[str]:
        return [
            str(entry.get("translation_id") or "").lower()
            for entry in list_installed_translations()
            if bool(entry.get("installed"))
        ]

    def _translation_state_payload() -> dict[str, object]:
        default_translation = get_default_reader_translation()
        translations: list[dict[str, object]] = []
        for installation in list_installed_translations():
            if not installation.get("installed"):
                continue
            translation_id = str(installation.get("translation_id") or "").lower()
            if not translation_id:
                continue
            registry = installation.get("registry") or {}
            translation = dict(installation.get("translation") or {})
            name = str(registry.get("name") or translation.get("name") or translation_id.upper())
            abbreviation = str(translation.get("id") or translation_id.upper()).upper()
            bundled = bool(installation.get("bundled", False))
            translations.append(
                {
                    "id": translation_id,
                    "name": name,
                    "abbreviation": abbreviation,
                    "language": translation.get("language") or "en",
                    "language_code": translation.get("language") or "en",
                    "bundled": bundled,
                    "install_mode": "bundled" if bundled else "installed",
                    "license_status": (installation.get("metadata") or {}).get("license_status"),
                    "source": registry.get("source") or translation.get("source") or "",
                    "installed": True,
                    "default": translation_id == default_translation,
                    "can_select": True,
                    "can_download": False,
                    "can_remove": not bundled,
                    "can_set_default": True,
                    "status_label": "Built in" if bundled else "Installed locally",
                    "third_party": bool(installation.get("third_party", False)),
                    "third_party_notice": "",
                    "created_date": registry.get("created_date"),
                }
            )
        return {
            "translations": translations,
            "default_translation": default_translation,
            "catalog": translations,
            "sections": {
                "installed": translations,
            },
        }

    def _invalidate_companion_translation_cache() -> None:
        companion_context = getattr(web_app.state, "companion_context_service", None)
        invalidate = getattr(companion_context, "invalidate_translation_cache", None)
        if callable(invalidate):
            invalidate()

    @web_app.get("/api/translations", response_class=JSONResponse)
    async def translations_index() -> JSONResponse:
        return JSONResponse(_translation_state_payload())

    @web_app.get("/api/translations/installed", response_class=JSONResponse)
    async def translations_installed() -> JSONResponse:
        return JSONResponse(_translation_state_payload())

    @web_app.get("/api/translations/catalog", response_class=JSONResponse)
    async def translations_catalog() -> JSONResponse:
        default_translation = get_default_reader_translation()
        payload = translation_selector_sections(
            installed_translation_ids=_installed_translation_ids(),
            default_translation_id=default_translation,
        )
        payload["translations"] = payload["sections"]["installed"]
        payload["default_translation"] = default_translation
        return JSONResponse(payload)

    @web_app.get("/api/translations/{translation_id}", response_class=JSONResponse)
    async def translation_detail(translation_id: str) -> JSONResponse:
        installation = get_translation_installation(translation_id)
        if not installation.get("installed") or not installation.get("bundled"):
            return JSONResponse({"error": "translation is not installed"}, status_code=404)
        return JSONResponse({"translation": installation.get("translation"), "installation": installation})

    @web_app.get("/api/translations/{translation_id}/offline-data", response_class=JSONResponse)
    async def translation_offline_data(translation_id: str) -> JSONResponse:
        installation = get_translation_installation(translation_id)
        if (
            not installation.get("installed")
            or not installation.get("bundled")
            or not installation.get("offline_supported")
        ):
            return JSONResponse({"error": "translation is not installed for offline use"}, status_code=404)
        try:
            return JSONResponse(
                {
                    "translation_id": translation_id.lower(),
                    "dataset": load_translation_bible(translation_id),
                    "installation": installation,
                }
            )
        except BibleError as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)

    @web_app.post("/api/translations/{translation_id}/download", response_class=JSONResponse)
    async def translation_download(translation_id: str) -> JSONResponse:
        try:
            payload = dict(download_translation(translation_id))
            payload.setdefault("download_enabled", True)
            _invalidate_companion_translation_cache()
            return JSONResponse(payload)
        except TranslationInstallError as exc:
            entry = catalog_by_id().get(translation_id.lower())
            status_code = 403 if entry and entry.get("install_mode") == "licensed_provider" else 400
            payload = {"error": str(exc), "translation_id": translation_id.lower(), "download_enabled": False}
            if status_code == 403:
                payload.update(
                    {
                        "license_explanation": "This translation is copyrighted and is not currently available for direct download through BHF.",
                        "actions": ["Learn more", "Import legally obtained XML", "Configure licensed provider"],
                    }
                )
            return JSONResponse(payload, status_code=status_code)

    @web_app.post("/api/translations/{translation_id}/install", response_class=JSONResponse)
    async def translation_install(translation_id: str) -> JSONResponse:
        try:
            payload = dict(download_translation(translation_id))
            payload.setdefault("download_enabled", True)
            _invalidate_companion_translation_cache()
            return JSONResponse(payload)
        except TranslationInstallError as exc:
            entry = catalog_by_id().get(translation_id.lower())
            status_code = 403 if entry and entry.get("install_mode") == "licensed_provider" else 400
            payload = {"error": str(exc), "translation_id": translation_id.lower(), "download_enabled": False}
            if status_code == 403:
                payload.update(
                    {
                        "license_explanation": "This translation is copyrighted and is not currently available for direct download through BHF.",
                        "actions": ["Learn more", "Import legally obtained XML", "Configure licensed provider"],
                    }
                )
            return JSONResponse(payload, status_code=status_code)

    @web_app.post("/api/translations/import/notice", response_class=JSONResponse)
    async def translation_import_notice(request: Request) -> JSONResponse:
        try:
            payload = await request.json()
        except ValueError:
            return JSONResponse({"error": "request body must be valid JSON"}, status_code=400)
        if not isinstance(payload, dict):
            return JSONResponse({"error": "request body must be a JSON object"}, status_code=400)
        try:
            result = import_translation(
                str(payload.get("translation_id") or ""),
                confirmed=bool(payload.get("confirmed", False)),
                source_filename=str(payload.get("source_filename") or ""),
            )
            _invalidate_companion_translation_cache()
            return JSONResponse(result)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    @web_app.get("/api/settings/reader", response_class=JSONResponse)
    async def reader_settings() -> JSONResponse:
        return JSONResponse({"default_translation": get_default_reader_translation()})

    @web_app.put("/api/settings/reader", response_class=JSONResponse)
    async def update_reader_settings(request: Request) -> JSONResponse:
        try:
            payload = await request.json()
        except ValueError:
            return JSONResponse({"error": "request body must be valid JSON"}, status_code=400)
        if not isinstance(payload, dict):
            return JSONResponse({"error": "request body must be a JSON object"}, status_code=400)
        try:
            normalized = set_default_reader_translation(str(payload.get("default_translation") or ""))
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        return JSONResponse({"default_translation": normalized})

    @web_app.delete("/api/translations/{translation_id}", response_class=JSONResponse)
    async def translation_delete(translation_id: str) -> JSONResponse:
        if translation_id.lower() not in {"asv", "kjv"}:
            return JSONResponse(
                {"error": "Imported translations are stored on the device and cannot be removed from the server."},
                status_code=400,
            )
        current_default = get_default_reader_translation()
        try:
            removed = remove_translation(translation_id)
        except TranslationInstallError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        if removed and current_default == translation_id.lower():
            save_reader_settings({"default_translation": "kjv"})
        if removed:
            _invalidate_companion_translation_cache()
        return JSONResponse({"translation_id": translation_id.lower(), "removed": removed})

    @web_app.get("/api/bible/{book}/{chapter}", response_class=JSONResponse)
    async def bible_chapter(book: str, chapter: int, translation: str | None = None) -> JSONResponse:
        try:
            return JSONResponse(resolve_translation_chapter(translation or get_default_reader_translation(), book, chapter))
        except BibleError as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)

    @web_app.get("/api/bible/search", response_class=JSONResponse)
    async def bible_search(q: str, limit: int = 25, translation: str | None = None) -> JSONResponse:
        try:
            return JSONResponse(search_bible_text(q, limit=limit, translation=translation or get_default_reader_translation()))
        except (BibleError, ValueError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    register_curation_routes(web_app, study_db_path=str(STUDY_DB_PATH), templates=templates)
    register_naked_bible_routes(
        web_app,
        editorial_preview_enabled=runtime_config["editorialPreviewEnabled"],
    )
    register_canonical_routes(
        web_app,
        study_db_path=str(STUDY_DB_PATH),
        canonical_library_provider=ckl_provider.get_library,
    )
    register_canonical_editor_routes(
        web_app,
        templates=templates,
        canonical_library_provider=ckl_provider.get_library,
    )
    with diagnostic_stage("route_registration_maps"):
        register_map_routes(web_app, study_db_path=str(STUDY_DB_PATH))
    narrative_explorer_service = NarrativeExplorerService(
        study_db_path=str(STUDY_DB_PATH),
        canonical_library_provider=ckl_provider.get_library,
    )
    web_app.state.narrative_explorer_service = narrative_explorer_service
    with diagnostic_stage("route_registration_narrative_explorer"):
        register_narrative_explorer_routes(
            web_app,
            study_db_path=str(STUDY_DB_PATH),
            service=narrative_explorer_service,
        )
    research_trail_service = ResearchTrailService(
        editorial_preview_enabled=runtime_config["editorialPreviewEnabled"],
    )
    web_app.state.research_trail_service = research_trail_service
    runtime_config["publicResearchTrailsAvailable"] = research_trail_service.availability(preview=False)["available"]
    register_unified_research_routes(
        web_app,
        service=UnifiedResearchService(
            narrative_service=narrative_explorer_service,
            study_db_path=str(STUDY_DB_PATH),
            editorial_preview_enabled=runtime_config["editorialPreviewEnabled"],
        ),
        trail_service=research_trail_service,
    )
    register_archaeology_routes(web_app, templates=templates)
    register_commentary_routes(web_app, database_path=str(COMMENTARY_DB_PATH))
    companion_context_service = CompanionContextService(
        study_db_path=STUDY_DB_PATH,
        commentary_db_path=COMMENTARY_DB_PATH,
        canonical_library_provider=ckl_provider.get_library,
    )
    web_app.include_router(retired_commentary_router)
    register_study_routes(
        web_app,
        study_db_path=str(STUDY_DB_PATH),
        templates=templates,
        commentary_db_path=str(COMMENTARY_DB_PATH),
        companion_context_service=companion_context_service,
    )
    register_debug_routes(web_app)

    record_startup_stage("route_registration", registration_started)
    record_startup_stage("application_construction", construction_started)
    return web_app


app = create_app()
