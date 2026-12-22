"""Unified, deterministic read-only research library route."""

from __future__ import annotations

from fastapi import FastAPI, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from ..services.unified_research import UnifiedResearchError, UnifiedResearchService


PREVIEW_HEADERS = {
    "Cache-Control": "no-store, private, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
    "X-Content-Type-Options": "nosniff",
}


def register_unified_research_routes(app: FastAPI, *, service: UnifiedResearchService) -> None:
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
        if scope not in {"all", "passage", "general_research", "hermeneutical_principles"}:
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
        return JSONResponse(payload, headers=PREVIEW_HEADERS)
