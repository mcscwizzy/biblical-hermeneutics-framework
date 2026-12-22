"""Explicitly gated local projections of unpublished Naked Bible drafts."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Mapping

from bhf_agent.presentation.references import references_overlap


ROOT = Path(__file__).resolve().parents[2]
ARCHIVE_PATH = ROOT / "framework/research/naked_bible/archive.json"
TRAILS_PATH = ROOT / "docs/narrative-explorer/naked-bible-transcript-audit/consolidation/consolidated-research-trails.jsonl"
VERIFICATION_PATH = ROOT / "docs/narrative-explorer/naked-bible-transcript-audit/consolidation/external-verification-queue.jsonl"
COLLECTIONS = {
    "general_research": "General Research",
    "hermeneutical_principles": "Hermeneutical Principles",
}


def editorial_preview_enabled(environ: Mapping[str, str] | None = None) -> bool:
    """Require explicit opt-in and reject known production/deployment runtimes."""
    env = os.environ if environ is None else environ
    if str(env.get("BHF_LOCAL_EDITORIAL_PREVIEW", "")).strip() != "1":
        return False
    if str(env.get("BHF_ENVIRONMENT", "")).strip().lower() not in {"local", "development", "dev"}:
        return False
    if str(env.get("VERCEL", "")).strip().lower() in {"1", "true", "yes"}:
        return False
    deployment_markers = (
        "AWS_LAMBDA_FUNCTION_NAME", "K_SERVICE", "WEBSITE_INSTANCE_ID", "DYNO", "FLY_APP_NAME",
    )
    if any(str(env.get(key, "")).strip() for key in deployment_markers):
        return False
    for key in ("BHF_ENVIRONMENT", "BHF_DEPLOYMENT_ENVIRONMENT", "APP_ENV", "ENVIRONMENT", "NODE_ENV"):
        if str(env.get(key, "")).strip().lower() in {"prod", "production"}:
            return False
    return True


def _load_archive() -> dict[str, Any]:
    return json.loads(ARCHIVE_PATH.read_text(encoding="utf-8"))


def _load_trails() -> list[dict[str, Any]]:
    if not TRAILS_PATH.is_file():
        return []
    return [json.loads(line) for line in TRAILS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]


def _load_verification_tasks() -> dict[str, list[dict[str, Any]]]:
    if not VERIFICATION_PATH.is_file():
        return {}
    tasks: dict[str, list[dict[str, Any]]] = {}
    for line in VERIFICATION_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        task = json.loads(line)
        observation_id = task.get("observation_id")
        if observation_id:
            tasks.setdefault(observation_id, []).append({
                "queue_id": task.get("queue_id") or task.get("unresolved_id"),
                "status": task.get("status", "open"),
                "task": task.get("publication_or_action_needed") or task.get("reason"),
            })
    return tasks


def _trail_details(observation_id: str, trails: list[dict[str, Any]]) -> list[dict[str, Any]]:
    details = []
    for trail in trails:
        for step in trail.get("steps", []):
            if step.get("observation_id") != observation_id:
                continue
            caveats = trail.get("caveats", [])
            if observation_id == "nbp438-draft-01":
                caveats = [caveat for caveat in caveats if "tertullian" not in caveat.lower()]
            details.append({
                "trail_id": trail.get("trail_id"),
                "title": trail.get("title"),
                "status": trail.get("status"),
                "step_order": step.get("order"),
                "linking_rationale": step.get("linking_rationale"),
                "caveats": caveats,
            })
    return details


def _record(
    observation: dict[str, Any],
    episode: dict[str, Any],
    trails: list[dict[str, Any]],
    verification_tasks: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    collection = observation.get("research_collection")
    if not collection and observation.get("anchor_status") == "withheld_no_supported_passage":
        collection = "general_research"
    queued_tasks = verification_tasks.get(observation.get("id", ""), [])
    local_tasks = [{"queue_id": None, "status": "open", "task": task}
                   for task in observation.get("verification_tasks", [])]
    all_tasks = [*queued_tasks, *local_tasks]
    return {
        **observation,
        "editorial_preview": True,
        "preview_title": observation.get("preview_title") or episode.get("title") or observation.get("research_domain"),
        "preview_collection": collection,
        "preview_collection_title": COLLECTIONS.get(collection, "Passage-linked research"),
        "preview_summary": observation.get("short_reader_summary") or observation["original_explanation"].split(". ", 1)[0].rstrip(".") + ".",
        "episode": {
            "episode_number": episode.get("episode_number"),
            "title": episode.get("title"),
            "episode_url": episode.get("episode_url"),
            "transcript_url": episode.get("transcript_url"),
        },
        "verification_status": {
            "label": "Draft · publication eligibility pending",
            "queue_status": "open" if all_tasks else "no_observation_specific_task_recorded",
            "open_task_count": len(all_tasks),
            "open_tasks": all_tasks,
            "automated_grounding": observation.get("automated_grounding", {}).get("status"),
        },
        "draft_research_trails": _trail_details(observation.get("id", ""), trails),
    }


def collection_observations(collection_id: str) -> list[dict[str, Any]]:
    if collection_id not in COLLECTIONS:
        return []
    archive = _load_archive()
    episodes = {episode.get("id"): episode for episode in archive.get("episodes", [])}
    trails = _load_trails()
    verification_tasks = _load_verification_tasks()
    records = []
    for observation in archive.get("observations", []):
        if observation.get("review_status") != "draft":
            continue
        collection = observation.get("research_collection")
        if not collection and observation.get("anchor_status") == "withheld_no_supported_passage":
            collection = "general_research"
        if collection != collection_id:
            continue
        episode = episodes.get(observation.get("episode_id"))
        if episode:
            records.append(_record(observation, episode, trails, verification_tasks))
    return records


def preview_observations() -> list[dict[str, Any]]:
    """Return all draft observations for an explicitly enabled local preview."""
    archive = _load_archive()
    episodes = {episode.get("id"): episode for episode in archive.get("episodes", [])}
    trails = _load_trails()
    verification_tasks = _load_verification_tasks()
    records = []
    for observation in archive.get("observations", []):
        if observation.get("review_status") != "draft":
            continue
        episode = episodes.get(observation.get("episode_id"))
        if episode:
            records.append(_record(observation, episode, trails, verification_tasks))
    return records


def passage_observations(
    book: str,
    chapter: int,
    start_verse: int | None = None,
    end_verse: int | None = None,
    selected_verses: tuple[int, ...] = (),
) -> list[dict[str, Any]]:
    archive = _load_archive()
    episodes = {episode.get("id"): episode for episode in archive.get("episodes", [])}
    trails = _load_trails()
    verification_tasks = _load_verification_tasks()
    reference = f"{book} {chapter}" if start_verse is None else f"{book} {chapter}:{start_verse}" + (f"-{end_verse}" if end_verse and end_verse != start_verse else "")
    records = []
    for observation in archive.get("observations", []):
        if observation.get("review_status") != "draft":
            continue
        anchors = [relationship for relationship in observation.get("scripture_relationships", [])
                   if references_overlap(reference, str(relationship.get("reference", "")))
                   and (not selected_verses or any(
                       references_overlap(f"{book} {chapter}:{verse}", str(relationship.get("reference", "")))
                       for verse in selected_verses
                   ))]
        if not anchors:
            continue
        episode = episodes.get(observation.get("episode_id"))
        if not episode:
            continue
        record = _record(observation, episode, trails, verification_tasks)
        record["applicable_passage_anchors"] = [
            {"reference": relationship.get("reference"), "relationship": relationship.get("relationship_type")}
            for relationship in anchors
        ]
        records.append(record)
    return records


def observation_detail(observation_id: str) -> dict[str, Any] | None:
    archive = _load_archive()
    episodes = {episode.get("id"): episode for episode in archive.get("episodes", [])}
    trails = _load_trails()
    verification_tasks = _load_verification_tasks()
    observation = next((item for item in archive.get("observations", []) if item.get("id") == observation_id), None)
    if not observation or observation.get("review_status") != "draft":
        return None
    episode = episodes.get(observation.get("episode_id"))
    return _record(observation, episode, trails, verification_tasks) if episode else None
