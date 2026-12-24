"""Unified, deterministic read-only research library route."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from ..services.research_trails import ResearchTrailError
from ..services.unified_research import UnifiedResearchError, UnifiedResearchService


PREVIEW_HEADERS = {
    "Cache-Control": "no-store, private, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
    "X-Content-Type-Options": "nosniff",
}


def register_unified_research_routes(
    app: FastAPI,
    *,
    service: UnifiedResearchService,
    trail_service: Any | None = None,
) -> None:
    @app.get("/api/research/library", response_class=JSONResponse)
    async def unified_research_library(
        scope: str = "all",
        book: str = "",
        chapter: int | None = Query(default=None, ge=1),
        verse_start: int | None = Query(default=None, ge=1),
        verse_end: int | None = Query(default=None, ge=1),
        selected_verses: str = "",
        reference: str = "",
        q: str = "",
        subject: str = "",
        source: str = "",
        evidence_classification: str = "",
        collection: str = "",
        preview: bool = False,
        cursor: str = "",
        limit: int = Query(default=20, ge=1, le=50),
    ) -> JSONResponse:
        if preview and not service.editorial_preview_enabled:
            return JSONResponse({"error": "not_found"}, status_code=404)
        if scope not in {"all", "passage", "general_research", "hermeneutical_principles", "community_review"}:
            return JSONResponse({"error": "unsupported research scope"}, status_code=422)
        try:
            payload = await run_in_threadpool(
                service.search,
                scope=scope,
                book=book,
                chapter=chapter,
                verse_start=verse_start,
                verse_end=verse_end,
                selected_verses=selected_verses,
                reference=reference,
                query=q,
                subject=subject,
                source=source,
                evidence_classification=evidence_classification,
                collection=collection,
                preview=preview,
                cursor=cursor,
                limit=limit,
            )
        except UnifiedResearchError as exc:
            return JSONResponse({"error": str(exc)}, status_code=422)
        except Exception as exc:  # noqa: BLE001 - source detail must not escape the adapter boundary
            return JSONResponse({"error": "research_library_unavailable"}, status_code=503)
        if trail_service is not None:
            try:
                payload = {**payload, "research_trails": trail_service.availability(preview=preview)}
            except Exception:  # noqa: BLE001 - a trail availability failure must not hide the library
                payload = {**payload, "research_trails": {"available": False, "count": 0, "preview_only": False}}
        return JSONResponse(payload, headers=PREVIEW_HEADERS)

    if trail_service is None:
        return

    def trail_preview_allowed(preview: bool) -> bool:
        return not preview or bool(getattr(trail_service, "editorial_preview_enabled", False))

    @app.get("/api/research/trails", response_class=JSONResponse)
    async def research_trails(
        q: str = "",
        book: str = "",
        chapter: int | None = Query(default=None, ge=1),
        verse_start: int | None = Query(default=None, ge=1),
        verse_end: int | None = Query(default=None, ge=1),
        selected_verses: str = "",
        reference: str = "",
        connection_type: str = "",
        preview: bool = False,
        limit: int = Query(default=50, ge=1, le=100),
    ) -> JSONResponse:
        if not trail_preview_allowed(preview):
            return JSONResponse({"error": "not_found"}, status_code=404, headers=PREVIEW_HEADERS)
        try:
            payload = await run_in_threadpool(
                trail_service.list_trails,
                query=q,
                book=book,
                chapter=chapter,
                verse_start=verse_start,
                verse_end=verse_end,
                selected_verses=selected_verses,
                reference=reference,
                connection_type=connection_type,
                preview=preview,
                limit=limit,
            )
        except ResearchTrailError as exc:
            return JSONResponse({"error": str(exc)}, status_code=422, headers=PREVIEW_HEADERS)
        except Exception:  # noqa: BLE001 - source detail must not escape the adapter boundary
            return JSONResponse({"error": "research_trails_unavailable"}, status_code=503, headers=PREVIEW_HEADERS)
        return JSONResponse(payload, headers=PREVIEW_HEADERS)

    @app.get("/api/research/trails/{trail_id}", response_class=JSONResponse)
    async def research_trail_detail(trail_id: str, preview: bool = False) -> JSONResponse:
        if not trail_preview_allowed(preview):
            return JSONResponse({"error": "not_found"}, status_code=404, headers=PREVIEW_HEADERS)
        try:
            payload = await run_in_threadpool(trail_service.trail_detail, trail_id, preview=preview)
        except ResearchTrailError as exc:
            return JSONResponse({"error": str(exc)}, status_code=422, headers=PREVIEW_HEADERS)
        except Exception:  # noqa: BLE001
            return JSONResponse({"error": "research_trails_unavailable"}, status_code=503, headers=PREVIEW_HEADERS)
        if payload is None:
            return JSONResponse({"error": "not_found"}, status_code=404, headers=PREVIEW_HEADERS)
        return JSONResponse(payload, headers=PREVIEW_HEADERS)

    @app.get("/api/research/trails/{trail_id}/steps/{order}", response_class=JSONResponse)
    async def research_trail_step(trail_id: str, order: int, preview: bool = False) -> JSONResponse:
        if not trail_preview_allowed(preview):
            return JSONResponse({"error": "not_found"}, status_code=404, headers=PREVIEW_HEADERS)
        if order < 1:
            return JSONResponse({"error": "invalid step order"}, status_code=422, headers=PREVIEW_HEADERS)
        try:
            payload = await run_in_threadpool(trail_service.trail_step, trail_id, order, preview=preview)
        except ResearchTrailError as exc:
            return JSONResponse({"error": str(exc)}, status_code=422, headers=PREVIEW_HEADERS)
        except Exception:  # noqa: BLE001
            return JSONResponse({"error": "research_trails_unavailable"}, status_code=503, headers=PREVIEW_HEADERS)
        if payload is None:
            return JSONResponse({"error": "not_found"}, status_code=404, headers=PREVIEW_HEADERS)
        return JSONResponse(payload, headers=PREVIEW_HEADERS)
