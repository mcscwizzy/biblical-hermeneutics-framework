"""Read-only projections of the Naked Bible research archive and public beta."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from bhf_agent.presentation.references import references_overlap


ARCHIVE_PATH = Path(__file__).resolve().parents[1] / "data/naked_bible_public.json"
PUBLIC_BETA_PATH = Path(__file__).resolve().parents[1] / "data/naked_bible_public_beta.json"
PUBLIC_BETA_STATUS = "public_beta"
DEFAULT_BETA_DISCLOSURE = (
    "Public beta research: AI-assisted observation drafted from the episode and not "
    "formally reviewed scholarship. Transcript reuse permission is not verified. "
    "Interpretive qualifications, competing interpretations, and official source links "
    "are retained."
)


@lru_cache(maxsize=1)
def load_archive() -> dict[str, Any]:
    return json.loads(ARCHIVE_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_public_beta() -> dict[str, Any]:
    if not PUBLIC_BETA_PATH.is_file():
        return {
            "schema_version": "1.0",
            "publication": {"status": PUBLIC_BETA_STATUS},
            "observations": [],
            "trails": [],
        }
    return json.loads(PUBLIC_BETA_PATH.read_text(encoding="utf-8"))


def public_beta_signature() -> tuple[Any, ...]:
    parts = []
    for path in (ARCHIVE_PATH, PUBLIC_BETA_PATH):
        try:
            stat = path.stat()
            parts.append((str(path), stat.st_mtime_ns, stat.st_size))
        except OSError:
            parts.append((str(path), None, None))
    return tuple(parts)


def public_beta_metadata() -> dict[str, Any]:
    return dict(load_public_beta().get("publication") or {})


def public_trails() -> list[dict[str, Any]]:
    return list(load_public_beta().get("trails") or [])


def is_public_beta(observation: dict[str, Any] | None) -> bool:
    """A separate publication channel; never claims formal review or eligibility."""
    if not isinstance(observation, dict):
        return False
    return (
        observation.get("publication_status") == PUBLIC_BETA_STATUS
        and observation.get("public_beta_eligible") is True
        and observation.get("review_status") == "draft"
    )


def _formal_public_observation(observation: dict[str, Any], episode: dict[str, Any]) -> bool:
    return (
        observation.get("review_status") == "reviewed"
        and observation.get("publication_status") == "eligible"
        and episode.get("observation_review_status") == "reviewed"
        and episode.get("publication_eligibility") == "eligible"
    )


def public_observations(manifest: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Return formally reviewed public observations and the audited public beta."""
    if manifest is not None:
        episodes = {item.get("id"): item for item in manifest.get("episodes", [])}
        records = []
        for observation in manifest.get("observations", []):
            episode = episodes.get(observation.get("episode_id"), {})
            if _formal_public_observation(observation, episode):
                records.append({**observation, "episode": episode})
            elif is_public_beta(observation):
                records.append({**observation, "episode": observation.get("episode") or episode})
        return records

    catalogue = load_archive()
    episodes = {item.get("id"): item for item in catalogue.get("episodes", [])}
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for observation in catalogue.get("observations", []):
        episode = episodes.get(observation.get("episode_id"), {})
        if _formal_public_observation(observation, episode):
            records.append({**observation, "episode": episode})
            seen.add(str(observation.get("id") or ""))
    for observation in load_public_beta().get("observations", []):
        if not is_public_beta(observation):
            continue
        observation_id = str(observation.get("id") or "")
        if not observation_id or observation_id in seen:
            continue
        episode = observation.get("episode") or episodes.get(observation.get("episode_id"), {})
        records.append({**observation, "episode": episode})
        seen.add(observation_id)
    return records


def _passage_record(observation: dict[str, Any], anchors: list[dict[str, Any]]) -> dict[str, Any]:
    episode = observation["episode"]
    beta = is_public_beta(observation)
    qualifications = list(observation.get("interpretive_qualifications", []))
    summary = observation["original_explanation"]
    if qualifications:
        summary += "\n\nInterpretive qualifications: " + " ".join(qualifications)
    sources = [{
        "title": f"Naked Bible Podcast episode {episode.get('episode_number') or ''}".strip(),
        "author": observation["speaker"],
        "url": observation["official_source_url"],
        "locator": observation["source_locator"],
    }]
    record = {
        "id": observation["id"],
        "domain": "naked_bible",
        "record_kind": "research_observation",
        "title": observation.get("preview_title") or episode.get("title") or observation.get("research_domain") or "Naked Bible Podcast observation",
        "summary": summary,
        "speaker": observation["speaker"],
        "official_source_url": observation["official_source_url"],
        "source_locator": observation["source_locator"],
        "episode": {
            key: episode.get(key) for key in (
                "episode_number", "title", "publication_date", "contributors", "speakers",
                "episode_url", "transcript_url",
            )
        },
        "interpretive_qualifications": qualifications,
        "evidence_category": observation.get("evidence_classification"),
        "research_domain": observation.get("research_domain"),
        "review_status": "draft" if beta else "reviewed",
        "content_status": PUBLIC_BETA_STATUS if beta else "publication_eligible",
        "publication_status": observation.get("publication_status"),
        "human_review_required": True if beta else False,
        "applicable_passage_anchors": anchors,
        "sources": sources,
        "navigation": {"kind": "naked_bible_observation", "target_id": observation["id"]},
    }
    if beta:
        record["beta_disclosure"] = observation.get("beta_disclosure") or DEFAULT_BETA_DISCLOSURE
        record["verification_status"] = observation.get("verification_status") or {
            "label": "Public beta · AI-assisted · not formally reviewed scholarship",
            "publication_status": PUBLIC_BETA_STATUS,
            "human_editorial_approval": "not_reviewed",
            "rights_reuse": "Transcript reuse permission is not verified.",
            "open_tasks": [],
            "open_task_count": 0,
        }
    return record


def passage_observations(
    reference: str,
    selected_verses: tuple[int, ...] = (),
    manifest: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Project public observations with an overlapping authored Scripture relationship."""
    records = []
    for observation in public_observations(manifest):
        anchors = []
        for relationship in observation.get("scripture_relationships", []):
            anchor = relationship.get("reference")
            if not anchor or not references_overlap(reference, anchor):
                continue
            if selected_verses and not any(
                references_overlap(f"{reference.split(':')[0]}:{verse}", anchor)
                for verse in selected_verses
            ):
                continue
            from .companion_context import _discovery_relationship_scope
            scope = _discovery_relationship_scope(anchor)
            anchors.append({
                "reference": anchor,
                "relationship": relationship.get("relationship_type"),
                "scope": (
                    "chapter" if scope == "full_chapter"
                    else "verse" if scope in {"verse_specific", "partial_chapter"}
                    else "broader_range"
                ),
                "relationship_scope": scope,
            })
        if not anchors:
            continue
        records.append(_passage_record(observation, anchors))
    return records
