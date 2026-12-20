"""Public catalogue and gated research endpoint for the Naked Bible collection."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse

from ..services.naked_bible import load_archive, public_observations


def register_naked_bible_routes(app: FastAPI) -> None:
    @app.get("/api/research/naked-bible", response_class=JSONResponse)
    async def naked_bible_catalogue(q: str = "", contributor: str = "", limit: int = Query(default=500, ge=1, le=500), offset: int = Query(default=0, ge=0)) -> JSONResponse:
        episodes = load_archive().get("episodes", [])
        term = q.casefold().strip()
        person = contributor.casefold().strip()
        rows = [item for item in episodes if (not term or term in item.get("title", "").casefold()
                                               or term in str(item.get("episode_number", "")))
                and (not person or any(person in name.casefold() for name in item.get("contributors", []) + item.get("speakers", [])))]
        public_ids = {item["episode_id"] for item in public_observations()}
        records = [{key: item.get(key) for key in (
            "id", "episode_number", "title", "duration", "publication_date", "contributors", "speakers",
            "episode_url", "transcript_url", "metadata_verification_status")}
            | {"catalogue_status": "reviewed_research_available" if item["id"] in public_ids else "catalogue_only"}
            for item in rows[offset:offset + limit]]
        return JSONResponse({"total": len(rows), "offset": offset, "limit": limit, "episodes": records,
                             "collection_status": "catalogue", "research_status": "Only separately reviewed and publication eligible observations appear in passage research."})

    @app.get("/api/research/naked-bible/observations/{observation_id}", response_class=JSONResponse)
    async def naked_bible_observation(observation_id: str) -> JSONResponse:
        observation = next((item for item in public_observations() if item.get("id") == observation_id), None)
        if observation is None:
            return JSONResponse({"error": "not_found"}, status_code=404)
        return JSONResponse({key: observation.get(key) for key in (
            "id", "speaker", "official_source_url", "source_locator", "original_explanation",
            "interpretive_qualifications", "evidence_classification", "research_domain", "scripture_relationships")}
            | {"episode": {key: observation["episode"].get(key) for key in (
                "episode_number", "title", "publication_date", "contributors", "episode_url", "transcript_url")}})

    @app.get("/research/naked-bible", response_class=HTMLResponse)
    async def naked_bible_page() -> HTMLResponse:
        return HTMLResponse("""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Naked Bible Podcast | Research Collection</title><link rel="stylesheet" href="/static/styles/theme.css?v=20261219nb2"><link rel="stylesheet" href="/static/style.css?v=20261219nb2"><link rel="stylesheet" href="/static/naked-bible-catalog.css?v=20261219nb2"></head><body><main><a href="/">← PLAISIO</a><h1>Naked Bible Podcast</h1><p class="notice">Episode catalogue. A catalogue entry does not mean the episode has been researched. Passage research shows only separately reviewed, publication eligible observations.</p><form id="filters"><label>Search episodes <input id="search" type="search" placeholder="Title or episode number"></label><label>Contributor <select id="contributor"><option value="">All contributors</option></select></label></form><p id="count" role="status"></p><ol id="episodes" aria-live="polite"></ol></main><script src="/static/naked-bible-catalog.js?v=20261219nb2" defer></script></body></html>""")
