"""Public catalogue and gated research endpoint for the Naked Bible collection."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse

from ..services.naked_bible import (
    COMMUNITY_REVIEW_COLLECTION,
    is_community_review,
    load_archive,
    public_observations,
)
from ..services.naked_bible_editorial_preview import (
    COLLECTIONS,
    collection_observations,
    observation_detail as preview_observation_detail,
    passage_observations as preview_passage_observations,
)


PREVIEW_HEADERS = {
    "Cache-Control": "no-store, private, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
    "X-Content-Type-Options": "nosniff",
}


def register_naked_bible_routes(app: FastAPI, *, editorial_preview_enabled: bool = False) -> None:
    if editorial_preview_enabled:
        @app.get("/api/research/naked-bible/editorial-preview/collections/{collection_id}", response_class=JSONResponse)
        async def naked_bible_preview_collection(collection_id: str) -> JSONResponse:
            if collection_id not in COLLECTIONS:
                return JSONResponse({"error": "not_found"}, status_code=404, headers=PREVIEW_HEADERS)
            records = collection_observations(collection_id)
            return JSONResponse({
                "collection_id": collection_id,
                "title": COLLECTIONS[collection_id],
                "draft_only": True,
                "observations": records,
            }, headers=PREVIEW_HEADERS)

        @app.get("/api/research/naked-bible/editorial-preview/passages", response_class=JSONResponse)
        async def naked_bible_preview_passage(
            book: str,
            chapter: int = Query(ge=1),
            verse_start: int | None = Query(default=None, ge=1),
            verse_end: int | None = Query(default=None, ge=1),
            selected_verses: str = "",
        ) -> JSONResponse:
            if verse_end is not None and (verse_start is None or verse_end < verse_start):
                return JSONResponse({"error": "invalid_passage"}, status_code=422, headers=PREVIEW_HEADERS)
            try:
                selected = tuple(sorted({int(value) for value in selected_verses.split(",") if value.strip()}))
            except ValueError:
                return JSONResponse({"error": "invalid_passage"}, status_code=422, headers=PREVIEW_HEADERS)
            if any(verse < 1 for verse in selected):
                return JSONResponse({"error": "invalid_passage"}, status_code=422, headers=PREVIEW_HEADERS)
            records = preview_passage_observations(book, chapter, verse_start, verse_end, selected)
            return JSONResponse({"draft_only": True, "observations": records}, headers=PREVIEW_HEADERS)

        @app.get("/api/research/naked-bible/editorial-preview/observations/{observation_id}", response_class=JSONResponse)
        async def naked_bible_preview_observation(observation_id: str) -> JSONResponse:
            observation = preview_observation_detail(observation_id)
            if observation is None:
                return JSONResponse({"error": "not_found"}, status_code=404, headers=PREVIEW_HEADERS)
            return JSONResponse(observation, headers=PREVIEW_HEADERS)

        @app.get("/research/naked-bible/editorial-preview", response_class=HTMLResponse)
        async def naked_bible_editorial_preview_page() -> HTMLResponse:
            path = Path(__file__).resolve().parents[1] / "templates" / "naked_bible_editorial_preview.html"
            if not path.is_file():
                return HTMLResponse("Editorial preview unavailable", status_code=404, headers=PREVIEW_HEADERS)
            return HTMLResponse(path.read_text(encoding="utf-8"), headers=PREVIEW_HEADERS)

    @app.get("/api/research/naked-bible", response_class=JSONResponse)
    async def naked_bible_catalogue(q: str = "", contributor: str = "", limit: int = Query(default=500, ge=1, le=500), offset: int = Query(default=0, ge=0)) -> JSONResponse:
        episodes = load_archive().get("episodes", [])
        term = q.casefold().strip()
        person = contributor.casefold().strip()
        rows = [item for item in episodes if (not term or term in item.get("title", "").casefold()
                                               or term in str(item.get("episode_number", "")))
                and (not person or any(person in name.casefold() for name in item.get("contributors", []) + item.get("speakers", [])))]
        public_records = public_observations()
        reviewed_ids = {item["episode_id"] for item in public_records
                        if item.get("review_status") == "reviewed" and item.get("publication_status") == "eligible"}
        beta_ids = {item["episode_id"] for item in public_records
                    if (not is_community_review(item)) and item.get("publication_status") in {"public_beta", "community_beta"}}
        review_ids = {item["episode_id"] for item in public_records if is_community_review(item)}
        counts_by_episode: dict[str, int] = {}
        for item in public_records:
            counts_by_episode[item["episode_id"]] = counts_by_episode.get(item["episode_id"], 0) + 1

        def catalogue_status(episode_id: str) -> str:
            if episode_id in reviewed_ids:
                return "reviewed_research_available"
            if episode_id in beta_ids:
                return "public_beta_research_available"
            if episode_id in review_ids:
                return "community_review_research_available"
            return "catalogue_only"

        records = [{key: item.get(key) for key in (
            "id", "episode_number", "title", "duration", "publication_date", "contributors", "speakers",
            "episode_url", "transcript_url", "metadata_verification_status")}
            | {
                "catalogue_status": catalogue_status(item["id"]),
                "research_available": catalogue_status(item["id"]) != "catalogue_only",
                "public_beta_research_available": item["id"] in beta_ids,
                "community_review_research_available": item["id"] in review_ids,
                "observation_count": counts_by_episode.get(item["id"], 0),
            }
            for item in rows[offset:offset + limit]]
        return JSONResponse({"total": len(rows), "offset": offset, "limit": limit, "episodes": records,
                             "collection_status": "catalogue", "research_status": "Passage research includes separately reviewed, publication-eligible observations and the community beta of AI-assisted research. Community beta records include the public beta collection and the community review collection and are not formally reviewed scholarship; transcript reuse permission is not verified."})

    @app.get("/api/research/naked-bible/observations/{observation_id}", response_class=JSONResponse)
    async def naked_bible_observation(observation_id: str) -> JSONResponse:
        observation = next((item for item in public_observations() if item.get("id") == observation_id), None)
        if observation is None:
            return JSONResponse({"error": "not_found"}, status_code=404)
        return JSONResponse({key: observation.get(key) for key in (
            "id", "speaker", "official_source_url", "source_locator", "original_explanation",
            "interpretive_qualifications", "evidence_classification", "research_domain", "scripture_relationships",
            "competing_interpretations", "comparative_literature", "verification_status",
            "review_status", "publication_status", "content_status", "beta_disclosure",
            "review_label", "community_review", "community_review_collection", "community_review_reasons",
            "review_collection", "collections", "placeholder", "transcript_overlap_corrected",
            "short_reader_summary", "preview_title", "relationship_classification")}
            | {"episode": {key: observation["episode"].get(key) for key in (
                "episode_number", "title", "publication_date", "contributors", "speakers",
                "episode_url", "transcript_url")}})

    @app.get("/api/research/naked-bible/collections/{collection_id}", response_class=JSONResponse)
    async def naked_bible_collection(collection_id: str) -> JSONResponse:
        titles = {
            COMMUNITY_REVIEW_COLLECTION: "Community Review",
            "public_beta": "Public Beta",
            "general_research": "General Research",
            "hermeneutical_principles": "Hermeneutical Principles",
        }
        if collection_id not in titles:
            return JSONResponse({"error": "not_found"}, status_code=404)
        records = public_observations()
        if collection_id == COMMUNITY_REVIEW_COLLECTION:
            selected = [item for item in records if is_community_review(item)]
        elif collection_id == "public_beta":
            selected = [item for item in records if item.get("publication_status") == "public_beta"]
        else:
            selected = [item for item in records if item.get("research_collection") == collection_id]
        return JSONResponse({
            "collection_id": collection_id,
            "title": titles[collection_id],
            "draft_only": False,
            "community_beta": True,
            "review_status": "draft",
            "total": len(selected),
            "observations": selected,
        })

    @app.get("/research/naked-bible", response_class=HTMLResponse)
    async def naked_bible_page() -> HTMLResponse:
        return HTMLResponse("""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Naked Bible Podcast | Research Collection</title><link rel="stylesheet" href="/static/styles/theme.css?v=20261219brand1"><link rel="stylesheet" href="/static/style.css?v=phase5d6"><script>(()=>{try{const saved=localStorage.getItem("bhf-theme");const preferred=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";document.documentElement.dataset.theme=saved==="dark"||saved==="light"?saved:preferred}catch(_){document.documentElement.dataset.theme="light"}})()</script><style>body{min-height:100vh;padding:clamp(18px,4vw,48px);background:var(--app-bg);color:var(--page-text)}main{max-width:900px;margin:0 auto;padding:clamp(20px,4vw,40px);border:1px solid var(--border);border-radius:20px;background:var(--surface);box-shadow:var(--shadow-soft)}h1{margin-top:1.2rem}a{color:var(--accent-text)}.notice{padding:14px;border-radius:12px;background:var(--accent-soft)}form{display:flex;flex-wrap:wrap;gap:16px}label{display:grid;gap:6px}input,select{min-height:42px;padding:8px 12px;border:1px solid var(--border);border-radius:8px;background:var(--surface);color:var(--page-text)}#episodes{display:grid;gap:12px;padding-left:24px}#episodes li{padding:14px;border:1px solid var(--border);border-radius:12px;background:var(--surface-alt)}</style></head><body><main><a href="/" id="return-scripture">← Return to Scripture</a><h1>Naked Bible Podcast</h1><p class="notice">Episode catalogue. A catalogue entry does not mean the episode has been researched. Passage research includes separately reviewed, publication-eligible observations and the community beta of AI-assisted research, including the public beta and community review collections. Community beta observations are not formally reviewed scholarship, and transcript reuse permission is not verified.</p><form id="filters"><label>Search episodes <input id="search" type="search" placeholder="Title or episode number"></label><label>Contributor <select id="contributor"><option value="">All contributors</option></select></label></form><p id="count" role="status"></p><ol id="episodes" aria-live="polite"></ol><footer class="app-feedback" data-app-feedback aria-label="Feedback and problem reporting"><p class="app-feedback-title">Found a problem in this catalogue or its research?</p><ul class="app-feedback-links"><li><a href="https://github.com/mcscwizzy/plaisio/issues/new?template=app-bug.yml" target="_blank" rel="noopener noreferrer">Report an application bug</a></li><li><a href="https://github.com/mcscwizzy/plaisio/issues/new?template=scripture-association.yml" target="_blank" rel="noopener noreferrer">Report an incorrect Scripture association</a></li><li><a href="https://github.com/mcscwizzy/plaisio/issues/new?template=source-attribution.yml" target="_blank" rel="noopener noreferrer">Report a source attribution concern</a></li><li><a href="https://github.com/mcscwizzy/plaisio/issues/new?template=research-inaccuracy.yml" target="_blank" rel="noopener noreferrer">Report a research inaccuracy</a></li></ul><p class="app-feedback-note">Feedback opens a public GitHub issue. Do not include private notes or personal study data.</p></footer></main><script>document.getElementById("return-scripture").addEventListener("click",event=>{if(history.length>1){event.preventDefault();history.back()}})</script><script src="/static/naked-bible-catalog.js?v=20261223nb1" defer></script></body></html>""")
