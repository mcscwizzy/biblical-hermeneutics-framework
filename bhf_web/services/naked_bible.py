"""Read-only projections of the reviewed Naked Bible research archive."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from bhf_agent.presentation.references import references_overlap


ARCHIVE_PATH = Path(__file__).resolve().parents[1] / "data/naked_bible_public.json"


@lru_cache(maxsize=1)
def load_archive() -> dict[str, Any]:
    return json.loads(ARCHIVE_PATH.read_text(encoding="utf-8"))


def public_observations(manifest: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Return only observations whose own and episode-level publication gates pass."""
    data = manifest if manifest is not None else load_archive()
    episodes = {item.get("id"): item for item in data.get("episodes", [])}
    records = []
    for observation in data.get("observations", []):
        episode = episodes.get(observation.get("episode_id"), {})
        if (observation.get("review_status") != "reviewed"
                or observation.get("publication_status") != "eligible"
                or episode.get("observation_review_status") != "reviewed"
                or episode.get("publication_eligibility") != "eligible"):
            continue
        records.append({**observation, "episode": episode})
    return records


def passage_observations(
    reference: str,
    selected_verses: tuple[int, ...] = (),
    manifest: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Project eligible observations with an overlapping Scripture relationship."""
    records = []
    for observation in public_observations(manifest):
        anchors = []
        for relationship in observation.get("scripture_relationships", []):
            anchor = relationship.get("reference")
            if not anchor or not references_overlap(reference, anchor):
                continue
            if selected_verses and not any(references_overlap(f"{reference.split(':')[0]}:{verse}", anchor)
                                           for verse in selected_verses):
                continue
            from .companion_context import _discovery_relationship_scope
            scope = _discovery_relationship_scope(anchor)
            anchors.append({"reference": anchor, "relationship": relationship.get("relationship_type"),
                            "scope": "chapter" if scope == "full_chapter" else "verse" if scope in {"verse_specific", "partial_chapter"} else "broader_range",
                            "relationship_scope": scope})
        if not anchors:
            continue
        episode = observation["episode"]
        qualifications = list(observation.get("interpretive_qualifications", []))
        summary = observation["original_explanation"]
        if qualifications:
            summary += "\n\nInterpretive qualifications: " + " ".join(qualifications)
        records.append({
            "id": observation["id"], "domain": "naked_bible", "record_kind": "research_observation",
            "title": episode["title"], "summary": summary,
            "interpretive_qualifications": qualifications,
            "evidence_category": observation.get("evidence_classification"),
            "interpretive_qualifications": observation.get("interpretive_qualifications", []),
            "research_domain": observation.get("research_domain"), "review_status": "reviewed",
            "content_status": "publication_eligible", "human_review_required": False,
            "applicable_passage_anchors": anchors,
            "sources": [{"title": f"Naked Bible Podcast episode {episode.get('episode_number') or ''}".strip(),
                         "author": observation["speaker"], "url": observation["official_source_url"],
                         "locator": observation["source_locator"]}],
            "navigation": {"kind": "naked_bible_observation", "target_id": observation["id"]},
        })
    return records

