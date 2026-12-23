"""Explicitly gated local projections of unpublished Naked Bible drafts."""

from __future__ import annotations

import json
import os
import threading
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
_SNAPSHOT_LOCK = threading.RLock()
_SNAPSHOT_CACHE: tuple[tuple[Any, ...], dict[str, Any]] | None = None
_TRAILS_ONLY_CACHE: tuple[tuple[Any, ...], list[dict[str, Any]]] | None = None


def _file_signature(path: Path) -> tuple[str, int | None, int | None]:
    try:
        stat = path.stat()
    except OSError:
        return (str(path), None, None)
    return (str(path), stat.st_mtime_ns, stat.st_size)


def load_trails_only() -> list[dict[str, Any]]:
    """Load only the consolidated trail records without touching draft observations."""
    global _TRAILS_ONLY_CACHE
    signature = _file_signature(TRAILS_PATH)
    with _SNAPSHOT_LOCK:
        if _TRAILS_ONLY_CACHE and _TRAILS_ONLY_CACHE[0] == signature:
            return _TRAILS_ONLY_CACHE[1]
    trails: list[dict[str, Any]] = []
    if TRAILS_PATH.is_file():
        trails = [json.loads(line) for line in TRAILS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    with _SNAPSHOT_LOCK:
        _TRAILS_ONLY_CACHE = (signature, trails)
    return trails


def load_preview_snapshot() -> dict[str, Any]:
    """Load the existing draft archive, trails, and verification queue once per file change."""
    global _SNAPSHOT_CACHE
    signature = (
        _file_signature(ARCHIVE_PATH),
        _file_signature(TRAILS_PATH),
        _file_signature(VERIFICATION_PATH),
    )
    with _SNAPSHOT_LOCK:
        if _SNAPSHOT_CACHE and _SNAPSHOT_CACHE[0] == signature:
            return _SNAPSHOT_CACHE[1]
    archive = json.loads(ARCHIVE_PATH.read_text(encoding="utf-8"))
    trails = load_trails_only()
    verification_tasks: dict[str, list[dict[str, Any]]] = {}
    if VERIFICATION_PATH.is_file():
        for line in VERIFICATION_PATH.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            task = json.loads(line)
            observation_id = task.get("observation_id")
            if observation_id:
                verification_tasks.setdefault(observation_id, []).append({
                    "queue_id": task.get("queue_id") or task.get("unresolved_id"),
                    "status": task.get("status", "open"),
                    "task": task.get("publication_or_action_needed") or task.get("reason"),
                })
    snapshot = {
        "archive": archive,
        "episodes": {episode.get("id"): episode for episode in archive.get("episodes", [])},
        "trails": trails,
        "verification_tasks": verification_tasks,
        "signature": signature,
    }
    with _SNAPSHOT_LOCK:
        _SNAPSHOT_CACHE = (signature, snapshot)
    return snapshot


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
    return load_preview_snapshot()["archive"]


def _load_trails() -> list[dict[str, Any]]:
    return load_preview_snapshot()["trails"]


def _load_verification_tasks() -> dict[str, list[dict[str, Any]]]:
    return load_preview_snapshot()["verification_tasks"]


def trail_caveats(trail: Mapping[str, Any]) -> list[str]:
    """Return recorded trail caveats with the existing nbp438 disclosure filter applied."""
    caveats = list(trail.get("caveats") or [])
    if any(step.get("observation_id") == "nbp438-draft-01" for step in trail.get("steps", [])):
        caveats = [caveat for caveat in caveats if "tertullian" not in str(caveat).lower()]
    return caveats


def _trail_details(observation_id: str, trails: list[dict[str, Any]]) -> list[dict[str, Any]]:
    details = []
    for trail in trails:
        for step in trail.get("steps", []):
            if step.get("observation_id") != observation_id:
                continue
            caveats = list(trail.get("caveats", []))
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
    snapshot = load_preview_snapshot()
    archive = snapshot["archive"]
    observation = next((item for item in archive.get("observations", []) if item.get("id") == observation_id), None)
    if not observation or observation.get("review_status") != "draft":
        return None
    return build_observation_record(snapshot, observation)


def build_observation_record(snapshot: Mapping[str, Any], observation: Mapping[str, Any]) -> dict[str, Any] | None:
    """Reuse the existing preview record projection for one original observation."""
    episode = snapshot["episodes"].get(observation.get("episode_id"))
    if not episode:
        return None
    return _record(dict(observation), episode, snapshot["trails"], snapshot["verification_tasks"])
