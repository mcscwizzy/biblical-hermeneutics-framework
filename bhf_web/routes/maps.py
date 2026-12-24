"""Map-related route registration for the FastAPI app."""

from __future__ import annotations

import re
import time
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, Response

from bhf_agent.bible import BibleError
from bhf_agent.study_db import (
    StudyDataError,
    create_map_note,
    create_saved_map_study,
    delete_saved_map_study,
    get_saved_map_study,
    list_saved_map_studies,
)
from bhf_agent.archaeology_service import ArchaeologyService

from ..cold_start_diagnostics import diagnostic_stage, record_diagnostic_duration
from ..security import is_production_runtime
from ..map_service import (
    get_map_catalog,
    get_archaeology_markers,
    get_biblical_place_markers,
    get_historical_layers,
    get_map_routes,
    get_map_routes_for_passage,
    get_manuscript_markers,
    get_political_context_layers,
    get_related_passages_for_place,
    search_map_catalog,
    resolve_archaeology_for_passage,
    resolve_manuscripts_for_passage,
    resolve_places_for_passage,
    resolve_political_context_for_passage,
)
from ..services.map_kml import journey_kml, load_journey, place_kml, route_kml
from ..services.web_helpers import (
    map_note_payload_from_request,
    map_study_payload_from_request,
    record_action,
    request_payload,
)


SAFE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def _safe_filename(value: str, default: str = "export.kml") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value or "")).strip("._")
    return cleaned[:128] or default


def _safe_identifier(value: str) -> bool:
    return bool(SAFE_ID_PATTERN.fullmatch(str(value or "")))


def register_map_routes(app: FastAPI, *, study_db_path: str, job_store: object | None = None) -> None:
    journey_data_path = Path(__file__).resolve().parents[1] / "static" / "data" / "journeys"
    with diagnostic_stage("archaeology_service_initialization"):
        archaeology = ArchaeologyService(study_db_path)

    def kml_response(content: str, filename: str) -> Response:
        return Response(
            content=content,
            media_type="application/vnd.google-earth.kml+xml",
            headers={"Content-Disposition": f'attachment; filename="{_safe_filename(filename)}"'},
        )

    @app.get("/api/maps/catalog", response_class=JSONResponse)
    async def maps_catalog(
        period: str | None = None,
        include_records: bool = True,
    ) -> JSONResponse:
        if include_records:
            payload = await run_in_threadpool(
                get_map_catalog,
                period=period,
                path=study_db_path,
                include_records=True,
            )
        else:
            payload = get_map_catalog(period=period, include_records=False)
        with diagnostic_stage("response_construction"):
            return JSONResponse(payload)

    @app.get("/api/maps/biblical-places", response_class=JSONResponse)
    async def maps_biblical_places(period: str | None = None) -> JSONResponse:
        return JSONResponse({"markers": get_biblical_place_markers(period=period, path=study_db_path)})

    @app.get("/api/maps/archaeology", response_class=JSONResponse)
    async def maps_archaeology(period: str | None = None) -> JSONResponse:
        return JSONResponse({"markers": get_archaeology_markers(period=period, path=study_db_path)})

    @app.get("/api/maps/manuscripts", response_class=JSONResponse)
    async def maps_manuscripts(period: str | None = None) -> JSONResponse:
        return JSONResponse({"markers": get_manuscript_markers(period=period, path=study_db_path)})

    @app.get("/api/maps/routes", response_class=JSONResponse)
    async def maps_routes(period: str | None = None) -> JSONResponse:
        return JSONResponse({"routes": get_map_routes(period=period, path=study_db_path)})

    @app.get("/api/maps/historical-layers", response_class=JSONResponse)
    async def maps_historical_layers(period: str | None = None) -> JSONResponse:
        return JSONResponse({"layers": get_historical_layers(period=period, path=study_db_path)})

    @app.get("/api/maps/political-context", response_class=JSONResponse)
    async def maps_political_context(period: str | None = None) -> JSONResponse:
        return JSONResponse({"layers": get_political_context_layers(period=period, path=study_db_path)})

    @app.get("/api/maps/search", response_class=JSONResponse)
    async def maps_search(
        q: str,
        kind: str | None = None,
        period: str | None = None,
        limit: int = Query(default=25, ge=1, le=200),
    ) -> JSONResponse:
        try:
            worker_submitted_at = time.perf_counter()

            def search_in_worker() -> dict:
                record_diagnostic_duration(
                    "maps_threadpool_queue_wait",
                    (time.perf_counter() - worker_submitted_at) * 1000,
                )
                with diagnostic_stage("maps_search_execution"):
                    return search_map_catalog(
                        q,
                        kind=kind,
                        period=period,
                        limit=limit,
                        path=study_db_path,
                    )

            result = await run_in_threadpool(
                search_in_worker,
            )
        except StudyDataError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        with diagnostic_stage("response_construction"):
            return JSONResponse(result)

    @app.get("/api/maps/routes-for-passage", response_class=JSONResponse)
    async def maps_routes_for_passage(
        book: str | None = None,
        chapter: int | None = None,
        verse_start: int | None = None,
        verse_end: int | None = None,
        passage_text: str | None = None,
        period: str | None = None,
    ) -> JSONResponse:
        try:
            result = get_map_routes_for_passage(
                book=book,
                chapter=chapter,
                verse_start=verse_start,
                verse_end=verse_end,
                passage_text=passage_text,
                period=period,
                path=study_db_path,
            )
        except BibleError as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)
        with diagnostic_stage("response_construction"):
            return JSONResponse(result)

    @app.get("/api/maps/places-for-passage", response_class=JSONResponse)
    async def maps_places_for_passage(
        book: str | None = None,
        chapter: int | None = None,
        verse_start: int | None = None,
        verse_end: int | None = None,
        passage_text: str | None = None,
        period: str | None = None,
        include_related_passages: bool = True,
    ) -> JSONResponse:
        try:
            result = resolve_places_for_passage(
                book=book,
                chapter=chapter,
                verse_start=verse_start,
                verse_end=verse_end,
                passage_text=passage_text,
                period=period,
                path=study_db_path,
                include_related_passages=include_related_passages,
            )
        except BibleError as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)
        with diagnostic_stage("response_construction"):
            return JSONResponse(result)

    @app.get("/api/maps/places/{place_id}.kml")
    async def maps_place_kml(place_id: str) -> Response:
        if not _safe_identifier(place_id):
            return Response(content="Place not found", status_code=404, media_type="text/plain")
        marker = next(
            (item for item in get_biblical_place_markers(path=study_db_path) if item.get("id") == place_id),
            None,
        )
        if not marker:
            return Response(content="Place not found", status_code=404, media_type="text/plain")
        if not marker.get("has_coordinates"):
            return Response(content="Place has no usable coordinates", status_code=422, media_type="text/plain")
        return kml_response(place_kml(marker), f"{place_id}.kml")

    @app.get("/api/maps/routes/{route_id}.kml")
    async def maps_route_kml(route_id: str) -> Response:
        if not _safe_identifier(route_id):
            return Response(content="Route not found", status_code=404, media_type="text/plain")
        route = next((item for item in get_map_routes(path=study_db_path) if item.get("id") == route_id), None)
        if not route:
            return Response(content="Route not found", status_code=404, media_type="text/plain")
        return kml_response(route_kml(route), f"{route_id}.kml")

    @app.get("/api/maps/journeys/{journey_id}.kml")
    async def maps_journey_kml(journey_id: str) -> Response:
        journey = load_journey(journey_data_path, journey_id) if _safe_identifier(journey_id) else None
        if not journey:
            return Response(content="Journey not found", status_code=404, media_type="text/plain")
        return kml_response(journey_kml(journey), f"{journey_id}.kml")

    @app.get("/api/maps/related-passages-for-place", response_class=JSONResponse)
    async def maps_related_passages_for_place(
        place_id: str,
        period: str | None = None,
    ) -> JSONResponse:
        try:
            result = get_related_passages_for_place(
                place_id=place_id,
                period=period,
                path=study_db_path,
            )
        except StudyDataError as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)
        with diagnostic_stage("response_construction"):
            return JSONResponse(result)

    @app.get("/api/maps/archaeology-for-passage", response_class=JSONResponse)
    async def maps_archaeology_for_passage(
        book: str | None = None,
        chapter: int | None = None,
        verse_start: int | None = None,
        verse_end: int | None = None,
        passage_text: str | None = None,
        period: str | None = None,
    ) -> JSONResponse:
        try:
            result = resolve_archaeology_for_passage(
                book=book,
                chapter=chapter,
                verse_start=verse_start,
                verse_end=verse_end,
                passage_text=passage_text,
                period=period,
                path=study_db_path,
            )
        except BibleError as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)
        return JSONResponse(result)

    @app.get("/api/archaeology/for-passage", response_class=JSONResponse)
    async def archaeology_for_passage(
        book: str,
        chapter: int,
        verse_start: int | None = None,
        verse_end: int | None = None,
        passage_text: str | None = None,
        limit: int = Query(default=8, ge=1, le=50),
    ) -> JSONResponse:
        try:
            result = archaeology.for_passage(
                book=book,
                chapter=chapter,
                verse_start=verse_start,
                verse_end=verse_end,
                passage_text=passage_text,
                limit=limit,
            )
        except (BibleError, ValueError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        return JSONResponse(result)

    @app.get("/api/archaeology/items/{item_id}", response_class=JSONResponse)
    async def archaeology_item(item_id: str) -> JSONResponse:
        try:
            return JSONResponse(archaeology.get_item(item_id))
        except StudyDataError as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)

    @app.get("/api/archaeology/sites/{site_id}", response_class=JSONResponse)
    async def archaeology_site(site_id: str) -> JSONResponse:
        try:
            return JSONResponse(archaeology.get_site(site_id))
        except StudyDataError as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)

    @app.get("/api/archaeology", response_class=JSONResponse)
    async def archaeology_browse(
        q: str | None = None,
        period: str | None = None,
        item_type: str | None = None,
        site: str | None = None,
        biblical_book: str | None = None,
        confidence: str | None = None,
        relationship: str | None = None,
        limit: int = Query(default=100, ge=1, le=500),
        include_media: bool = True,
    ) -> JSONResponse:
        results = archaeology.browse(
            query=q, period=period, item_type=item_type, site=site,
            biblical_book=biblical_book, confidence=confidence,
            relationship=relationship, limit=limit, include_media=include_media,
        )
        return JSONResponse({
            "domain": "archaeology",
            "query": q or "",
            "results": results,
            "count": len(results),
            "total_count": archaeology.catalog_count(),
        })

    @app.get("/api/archaeology/search", response_class=JSONResponse)
    async def archaeology_search(
        q: str = "",
        period: str | None = None,
        item_type: str | None = None,
        site: str | None = None,
        biblical_book: str | None = None,
        confidence: str | None = None,
        relationship: str | None = None,
        limit: int = Query(default=100, ge=1, le=500),
    ) -> JSONResponse:
        results = archaeology.search(
            q, period=period, item_type=item_type, site=site,
            biblical_book=biblical_book, confidence=confidence,
            relationship=relationship, limit=limit,
        )
        return JSONResponse({"domain": "archaeology", "query": q, "results": results, "count": len(results)})

    @app.get("/api/maps/manuscripts-for-passage", response_class=JSONResponse)
    async def maps_manuscripts_for_passage(
        book: str | None = None,
        chapter: int | None = None,
        verse_start: int | None = None,
        verse_end: int | None = None,
        passage_text: str | None = None,
        period: str | None = None,
    ) -> JSONResponse:
        try:
            result = resolve_manuscripts_for_passage(
                book=book,
                chapter=chapter,
                verse_start=verse_start,
                verse_end=verse_end,
                passage_text=passage_text,
                period=period,
                path=study_db_path,
            )
        except BibleError as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)
        return JSONResponse(result)

    @app.get("/api/maps/political-context-for-passage", response_class=JSONResponse)
    async def maps_political_context_for_passage(
        book: str | None = None,
        chapter: int | None = None,
        verse_start: int | None = None,
        verse_end: int | None = None,
        passage_text: str | None = None,
        period: str | None = None,
    ) -> JSONResponse:
        try:
            result = resolve_political_context_for_passage(
                book=book,
                chapter=chapter,
                verse_start=verse_start,
                verse_end=verse_end,
                passage_text=passage_text,
                period=period,
                path=study_db_path,
            )
        except BibleError as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)
        return JSONResponse(result)

    @app.get("/api/maps/sample-markers", response_class=JSONResponse)
    async def maps_sample_markers() -> JSONResponse:
        markers = get_biblical_place_markers(path=study_db_path)
        for marker in markers:
            if marker.get("id") == "jerusalem":
                marker["related_passages"] = get_related_passages_for_place("jerusalem", path=study_db_path)
                break
        return JSONResponse({"markers": markers})

    def map_records_device_only(label: str) -> JSONResponse:
        return JSONResponse(
            {
                "error": f"{label} are stored only on this device.",
                "device_only": True,
            },
            status_code=410,
        )

    @app.get("/api/map-studies", response_class=JSONResponse)
    async def map_studies(book: str | None = None, chapter: int | None = None) -> JSONResponse:
        if is_production_runtime():
            return map_records_device_only("Saved map studies")
        try:
            return JSONResponse({"saved_map_studies": list_saved_map_studies(book, chapter, path=study_db_path)})
        except StudyDataError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    @app.get("/api/map-studies/{study_id}", response_class=JSONResponse)
    async def map_study(study_id: str) -> JSONResponse:
        if is_production_runtime():
            return map_records_device_only("Saved map studies")
        try:
            return JSONResponse(get_saved_map_study(study_id, path=study_db_path))
        except StudyDataError as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)

    @app.post("/api/map-studies", response_class=JSONResponse)
    async def post_map_study(request: Request) -> JSONResponse:
        if is_production_runtime():
            return map_records_device_only("Saved map studies")
        try:
            payload = await request_payload(request)
            saved = create_saved_map_study(map_study_payload_from_request(payload), path=study_db_path)
            record_action("map_study_saved", saved, path=study_db_path)
            return JSONResponse(saved, status_code=201)
        except StudyDataError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    @app.delete("/api/map-studies/{study_id}", response_class=JSONResponse)
    async def remove_map_study(study_id: str) -> JSONResponse:
        if is_production_runtime():
            return map_records_device_only("Saved map studies")
        try:
            delete_saved_map_study(study_id, path=study_db_path)
            return JSONResponse({"deleted": True})
        except StudyDataError as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)

    @app.post("/api/map-notes", response_class=JSONResponse)
    async def post_map_note(request: Request) -> JSONResponse:
        if is_production_runtime():
            return map_records_device_only("Map notes")
        try:
            payload = await request_payload(request)
            note = map_note_payload_from_request(payload)
            saved = create_map_note(note, path=study_db_path)
            record_action("map_note_added", saved, path=study_db_path)
            return JSONResponse(saved, status_code=201)
        except StudyDataError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
