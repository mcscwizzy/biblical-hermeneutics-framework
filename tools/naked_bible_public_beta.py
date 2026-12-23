#!/usr/bin/env python3
"""Audit Naked Bible draft observations and build the public beta projection.

The archive remains the historical draft record. This tool never changes
archive review decisions, publication eligibility, rights metadata, or
scholarship. It derives a separate, deterministic public-beta artifact from
observations that pass every audit gate and writes an internal audit manifest
that keeps exclusions and verification workflows out of the public interface.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
from typing import Any, Iterable, Mapping

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ARCHIVE = ROOT / "framework/research/naked_bible/archive.json"
DEFAULT_QUEUE = ROOT / "docs/narrative-explorer/naked-bible-transcript-audit/consolidation/external-verification-queue.jsonl"
DEFAULT_DECISIONS = ROOT / "docs/narrative-explorer/naked-bible-transcript-audit/consolidation/phase5d-owner-decisions.jsonl"
DEFAULT_TRAILS = ROOT / "docs/narrative-explorer/naked-bible-transcript-audit/consolidation/consolidated-research-trails.jsonl"
DEFAULT_PUBLIC_BETA = ROOT / "bhf_web/data/naked_bible_public_beta.json"
DEFAULT_AUDIT = ROOT / "docs/narrative-explorer/naked-bible-transcript-audit/public-beta/public-beta-audit.json"
DEFAULT_TRANSCRIPT_DIR = ROOT / "plaisio-source-cache/text"

PUBLIC_BETA_SCHEMA_VERSION = "1.0"
AUDIT_VERSION = "1.0"
PUBLICATION_STATUS = "public_beta"
VERBATIM_WINDOW_WORDS = 12
BETA_DISCLOSURE = (
    "Public beta research: AI-assisted observation drafted from the episode and not "
    "formally reviewed scholarship. Transcript reuse permission is not verified. "
    "Interpretive qualifications, competing interpretations, and official source links "
    "are retained."
)
BETA_TRAIL_DISCLOSURE = (
    "Public beta research trail: only eligible AI-assisted public beta observations are "
    "shown. Recorded steps outside the public beta remain withheld pending review. A "
    "research trail is a research pathway, not a prescribed theological conclusion."
)

PUBLIC_EPISODE_FIELDS = (
    "id", "episode_number", "title", "duration", "publication_date", "contributors",
    "speakers", "episode_url", "transcript_url", "metadata_verification_status",
)
PUBLIC_OBSERVATION_FIELDS = (
    "id", "episode_id", "speaker", "official_source_url", "source_locator",
    "original_explanation", "interpretive_qualifications", "competing_interpretations",
    "comparative_literature", "evidence_classification", "research_domain",
    "scripture_relationships", "scripture_relationship_count", "review_status",
    "publication_status", "public_beta_eligible", "content_status", "beta_disclosure",
    "verification_status", "short_reader_summary", "preview_title",
    "research_collection", "episode",
)
ALLOWED_RELATIONSHIP_GROUNDING = {"explicit_verse_in_transcript", "chapter_mentioned_in_transcript"}
CONFIRMED_GROUNDING = "Source support confirmed by automated inspection"
REASON_LABELS = {
    "missing_episode": "Missing source episode record",
    "missing_attribution": "Missing speaker, source URL, locator, or explanation",
    "url_mismatch": "Official source URL does not match the episode record",
    "source_grounding_not_confirmed": "Automated source grounding is not confirmed",
    "speaker_attribution_unconfirmed": "Speaker attribution is not confirmed against the transcript",
    "unresolved_verification_task": "An observation-specific verification task remains open",
    "owner_editorial_hold": "An owner editorial hold or draft-inclusion decision remains unresolved",
    "unsupported_scripture_anchor": "The Scripture anchor is explicitly withheld or unresolved",
    "missing_scripture_relationship": "No supported Scripture relationship is recorded",
    "relationship_grounding_concern": "A recorded Scripture relationship has an unresolved grounding concern",
    "transcript_unavailable": "The source transcript needed for the independent-wording audit is unavailable",
    "verbatim_transcript_overlap": "Public text contains a substantial verbatim match with the transcript",
}


def _words(value: Any) -> list[str]:
    return re.findall(r"[a-z0-9]+", str(value or "").lower())


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_transcripts(transcript_dir: Path | None = None) -> tuple[Path | None, dict[str, list[str]]]:
    candidate = Path(transcript_dir) if transcript_dir else DEFAULT_TRANSCRIPT_DIR
    if not candidate.is_dir():
        home_candidate = Path.home() / "plaisio-source-cache" / "text"
        candidate = home_candidate if home_candidate.is_dir() else candidate
    return (candidate if candidate.is_dir() else None), {}


def _transcript_words(episode_id: str, directory: Path | None, cache: dict[str, list[str]]) -> list[str] | None:
    if not episode_id or directory is None:
        return None
    if episode_id in cache:
        return cache[episode_id]
    path = directory / f"{episode_id}.txt"
    if not path.is_file():
        return None
    cache[episode_id] = _words(path.read_text(encoding="utf-8", errors="ignore"))
    return cache[episode_id]


def _public_text_fields(observation: Mapping[str, Any]) -> list[str]:
    texts = [str(observation.get("original_explanation") or "")]
    texts.extend(str(value) for value in observation.get("interpretive_qualifications") or [])
    texts.extend(str(value) for value in observation.get("competing_interpretations") or [])
    for source in observation.get("comparative_literature") or []:
        if isinstance(source, Mapping):
            texts.append(f"{source.get('work', '')}: {source.get('relationship', '')}")
    return [text for text in texts if text.strip()]


def transcript_overlap_count(observation: Mapping[str, Any], transcript_words: list[str]) -> int:
    """Count public-text windows of VERBATIM_WINDOW_WORDS words found in the transcript."""
    if len(transcript_words) < VERBATIM_WINDOW_WORDS:
        return 0
    transcript_windows = {
        tuple(transcript_words[index:index + VERBATIM_WINDOW_WORDS])
        for index in range(len(transcript_words) - VERBATIM_WINDOW_WORDS + 1)
    }
    hits = 0
    for text in _public_text_fields(observation):
        words = _words(text)
        for index in range(max(0, len(words) - VERBATIM_WINDOW_WORDS + 1)):
            if tuple(words[index:index + VERBATIM_WINDOW_WORDS]) in transcript_windows:
                hits += 1
    return hits


def _open_verification_tasks(
    observation_id: str,
    archive_tasks: Mapping[str, list[Any]],
    queue_tasks: Mapping[str, list[Mapping[str, Any]]],
) -> list[str]:
    tasks = [str(task) for task in archive_tasks.get(observation_id, []) if str(task).strip()]
    for task in queue_tasks.get(observation_id, []):
        text = task.get("verification_needed") or task.get("publication_or_action_needed") or task.get("reason")
        if text and str(text).strip():
            tasks.append(str(text).strip())
    return tasks


def audit_archive(
    archive: Mapping[str, Any],
    *,
    queue: Iterable[Mapping[str, Any]] = (),
    owner_decisions: Iterable[Mapping[str, Any]] = (),
    transcript_dir: Path | None = None,
) -> dict[str, Any]:
    """Return per-observation audit results and summary counts."""
    observations = list(archive.get("observations") or [])
    episodes = {item.get("id"): item for item in archive.get("episodes") or [] if item.get("id")}
    observation_ids = {item.get("id") for item in observations if item.get("id")}
    queue_tasks: dict[str, list[Mapping[str, Any]]] = {}
    for task in queue:
        task_id = task.get("existing_observation_id") or task.get("observation_id") or task.get("source_record_id")
        if task_id in observation_ids:
            queue_tasks.setdefault(str(task_id), []).append(task)
    archive_tasks = {str(item.get("id")): list(item.get("verification_tasks") or [])
                     for item in observations if item.get("verification_tasks")}
    owner_holds: dict[str, list[str]] = {}
    for decision in owner_decisions:
        if str(decision.get("owner_disposition") or "") != "approved_for_draft_inclusion":
            continue
        decision_id = str(decision.get("decision_id") or "")
        for observation_id in decision.get("affected_observation_ids") or []:
            if observation_id in observation_ids:
                owner_holds.setdefault(str(observation_id), []).append(decision_id)

    directory, transcript_cache = load_transcripts(transcript_dir)
    rows: list[dict[str, Any]] = []
    for observation in observations:
        observation_id = str(observation.get("id") or "")
        episode = episodes.get(observation.get("episode_id"))
        grounding = observation.get("automated_grounding") or {}
        relationship_statuses = {
            str(check.get("status") or "")
            for check in grounding.get("relationship_checks") or []
            if isinstance(check, Mapping)
        }
        open_tasks = _open_verification_tasks(observation_id, archive_tasks, queue_tasks)
        holds = owner_holds.get(observation_id, [])
        transcript_words = _transcript_words(str(observation.get("episode_id") or ""), directory, transcript_cache)
        overlap_hits = transcript_overlap_count(observation, transcript_words) if transcript_words is not None else 0

        checks = {
            "attribution": bool(
                episode
                and observation.get("speaker")
                and observation.get("official_source_url")
                and observation.get("source_locator")
                and observation.get("original_explanation")
                and observation.get("official_source_url") == episode.get("episode_url")
            ),
            "independent_wording": transcript_words is not None and overlap_hits == 0,
            "source_grounding": grounding.get("status") == CONFIRMED_GROUNDING,
            "speaker_attribution": (grounding.get("speaker_check") or {}).get("status") == "consistent_with_transcript",
            "scripture_anchor": not (
                observation.get("anchor_status") == "withheld_no_supported_passage"
                or (observation.get("editorial_disposition") or {}).get("status")
                == "retained_draft_with_unresolved_scripture_anchor"
            ),
            "scripture_relationship": bool(observation.get("scripture_relationships")) or bool(
                observation.get("research_collection")
            ),
            "relationship_grounding": bool(relationship_statuses)
            and relationship_statuses <= ALLOWED_RELATIONSHIP_GROUNDING,
            "editorial_holds": not holds,
            "verification_tasks": not open_tasks,
            "transcript_available": transcript_words is not None,
        }
        reasons: list[str] = []
        if not episode:
            reasons.append("missing_episode")
        if not checks["attribution"]:
            reasons.append("missing_attribution" if not episode or not (
                observation.get("speaker")
                and observation.get("official_source_url")
                and observation.get("source_locator")
                and observation.get("original_explanation")
            ) else "url_mismatch")
        if not checks["source_grounding"]:
            reasons.append("source_grounding_not_confirmed")
        if not checks["speaker_attribution"]:
            reasons.append("speaker_attribution_unconfirmed")
        if not checks["verification_tasks"]:
            reasons.append("unresolved_verification_task")
        if not checks["editorial_holds"]:
            reasons.append("owner_editorial_hold")
        if not checks["scripture_anchor"]:
            reasons.append("unsupported_scripture_anchor")
        if not checks["scripture_relationship"]:
            reasons.append("missing_scripture_relationship")
        if not checks["relationship_grounding"]:
            reasons.append("relationship_grounding_concern")
        if not checks["transcript_available"]:
            reasons.append("transcript_unavailable")
        elif overlap_hits:
            reasons.append("verbatim_transcript_overlap")
        eligible = not reasons
        rows.append({
            "id": observation_id,
            "public_beta_eligible": eligible,
            "primary_reason": reasons[0] if reasons else None,
            "reasons": reasons,
            "checks": checks,
            "source_grounding_status": grounding.get("status"),
            "relationship_grounding_statuses": sorted(relationship_statuses),
            "open_verification_task_count": len(open_tasks),
            "owner_decision_holds": sorted(holds),
            "transcript_overlap_12_word_sequences": overlap_hits,
        })

    excluded = [row for row in rows if not row["public_beta_eligible"]]
    included = [row for row in rows if row["public_beta_eligible"]]
    reason_counts = Counter(reason for row in excluded for reason in row["reasons"])
    primary_counts = Counter(row["primary_reason"] for row in excluded if row["primary_reason"])
    return {
        "audit_version": AUDIT_VERSION,
        "audited_at": "2026-12-23",
        "rules": {
            "confirmation_status": CONFIRMED_GROUNDING,
            "allowed_relationship_grounding": sorted(ALLOWED_RELATIONSHIP_GROUNDING),
            "verbatim_window_words": VERBATIM_WINDOW_WORDS,
            "requires_observation_specific_verification_tasks_closed": True,
            "requires_owner_communication_volumes_closed": True,
        },
        "counts": {
            "archive_observations": len(rows),
            "public_beta_eligible_observations": len(included),
            "excluded_observations": len(excluded),
        },
        "excluded_by_primary_reason": dict(sorted(primary_counts.items())),
        "excluded_by_reason": dict(sorted(reason_counts.items())),
        "reason_labels": REASON_LABELS,
        "observations": rows,
    }


def _public_episode(episode: Mapping[str, Any]) -> dict[str, Any]:
    return {key: episode.get(key) for key in PUBLIC_EPISODE_FIELDS}


def _public_beta_observation(observation: Mapping[str, Any], episode: Mapping[str, Any]) -> dict[str, Any]:
    verification = {
        "label": "Public beta · AI-assisted · not formally reviewed scholarship",
        "publication_status": PUBLICATION_STATUS,
        "human_editorial_approval": "not_reviewed",
        "source_grounding": "Automated source-grounding check recorded; human editorial review remains open.",
        "rights_reuse": "Transcript reuse permission is not verified.",
        "open_tasks": [],
        "open_task_count": 0,
    }
    record = {
        key: observation.get(key)
        for key in PUBLIC_OBSERVATION_FIELDS
        if key not in {"review_status", "publication_status", "public_beta_eligible", "content_status",
                       "beta_disclosure", "verification_status", "episode"}
    }
    record.update({
        "review_status": "draft",
        "publication_status": PUBLICATION_STATUS,
        "public_beta_eligible": True,
        "content_status": PUBLICATION_STATUS,
        "beta_disclosure": BETA_DISCLOSURE,
        "verification_status": verification,
        "episode": _public_episode(episode),
    })
    if not record.get("competing_interpretations"):
        record["competing_interpretations"] = []
    if not record.get("comparative_literature"):
        record["comparative_literature"] = []
    if not record.get("interpretive_qualifications"):
        record["interpretive_qualifications"] = []
    if not record.get("short_reader_summary"):
        record.pop("short_reader_summary", None)
    if not record.get("preview_title"):
        record.pop("preview_title", None)
    if not record.get("research_collection"):
        record.pop("research_collection", None)
    return record


def _public_beta_trail(trail: Mapping[str, Any], eligible_ids: set[str]) -> dict[str, Any] | None:
    all_steps = [dict(step) for step in trail.get("steps") or [] if isinstance(step, Mapping)]
    eligible_steps = []
    for step in all_steps:
        if str(step.get("observation_id") or "") not in eligible_ids:
            continue
        eligible_steps.append({
            "order": step.get("order"),
            "observation_id": step.get("observation_id"),
            "episode_number": step.get("episode_number"),
            "source": step.get("source"),
            "linking_rationale": step.get("linking_rationale") or "",
            "relationship_type": step.get("relationship_type") or "",
        })
    if not eligible_steps:
        return None
    anchors = trail.get("anchors") if isinstance(trail.get("anchors"), Mapping) else {}
    filtered_anchors = {}
    for reference, observation_ids in anchors.items():
        kept = [str(item) for item in observation_ids or [] if str(item) in eligible_ids]
        if kept:
            filtered_anchors[str(reference)] = kept
    caveats = [str(item) for item in trail.get("caveats") or []]
    if any(step.get("observation_id") == "nbp438-draft-01" for step in all_steps):
        caveats = [caveat for caveat in caveats if "tertullian" not in caveat.lower()]
    return {
        "trail_id": str(trail.get("trail_id") or ""),
        "title": str(trail.get("title") or trail.get("trail_id") or ""),
        "description": str(trail.get("description") or ""),
        "connection_type": str(trail.get("connection_type") or ""),
        "facets": [str(item) for item in trail.get("facets") or []],
        "status": PUBLICATION_STATUS,
        "review_status": "draft",
        "publication_status": PUBLICATION_STATUS,
        "recorded_step_count": len(all_steps),
        "available_step_count": len(eligible_steps),
        "unavailable_step_count": len(all_steps) - len(eligible_steps),
        "beta_disclosure": BETA_TRAIL_DISCLOSURE,
        "anchors": dict(sorted(filtered_anchors.items())),
        "caveats": caveats,
        "deferred_steps": [],
        "steps": eligible_steps,
    }


def build_public_beta_projection(
    archive: Mapping[str, Any],
    *,
    trails: Iterable[Mapping[str, Any]] = (),
    queue: Iterable[Mapping[str, Any]] = (),
    owner_decisions: Iterable[Mapping[str, Any]] = (),
    transcript_dir: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build the public beta artifact and the private audit manifest."""
    audit = audit_archive(
        archive,
        queue=queue,
        owner_decisions=owner_decisions,
        transcript_dir=transcript_dir,
    )
    eligible_ids = {row["id"] for row in audit["observations"] if row["public_beta_eligible"]}
    episodes = {item.get("id"): item for item in archive.get("episodes") or [] if item.get("id")}
    observations = [
        _public_beta_observation(observation, episodes[observation.get("episode_id")])
        for observation in sorted(archive.get("observations") or [], key=lambda item: str(item.get("id") or ""))
        if observation.get("id") in eligible_ids and observation.get("episode_id") in episodes
    ]
    trail_list = [
        projected for trail in sorted(trails, key=lambda item: str(item.get("trail_id") or ""))
        if (projected := _public_beta_trail(trail, eligible_ids)) is not None
    ]
    relationship_count = sum(len(item.get("scripture_relationships") or []) for item in observations)
    public_artifact = {
        "schema_version": PUBLIC_BETA_SCHEMA_VERSION,
        "publication": {
            "status": PUBLICATION_STATUS,
            "label": "Naked Bible Podcast public research beta",
            "disclosure": BETA_DISCLOSURE,
            "audit_version": AUDIT_VERSION,
            "audited_at": audit["audited_at"],
            "archive_observations": audit["counts"]["archive_observations"],
            "public_beta_observations": len(observations),
            "public_beta_scripture_relationships": relationship_count,
            "public_beta_episodes": len({item.get("episode_id") for item in observations}),
            "public_beta_trails": len(trail_list),
            "excluded_observations": audit["counts"]["excluded_observations"],
            "human_review_status": "not_reviewed",
            "rights_reuse_status": "transcript_reuse_not_verified",
            "transcript_content_included": False,
        },
        "observations": observations,
        "trails": trail_list,
    }
    return public_artifact, audit


def validate_public_beta(public_artifact: Mapping[str, Any], audit: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    publication = public_artifact.get("publication") or {}
    observations = list(public_artifact.get("observations") or [])
    eligible_ids = {row["id"] for row in audit.get("observations") or [] if row.get("public_beta_eligible")}
    public_ids = {str(item.get("id") or "") for item in observations}
    if publication.get("status") != PUBLICATION_STATUS:
        errors.append("publication status must be public_beta")
    if public_ids != eligible_ids:
        errors.append("public observations do not match audited eligible observations")
    if len(public_ids) != len(observations):
        errors.append("duplicate public beta observation id")
    if publication.get("public_beta_observations") != len(observations):
        errors.append("public observation count mismatch")
    relationship_count = sum(len(item.get("scripture_relationships") or []) for item in observations)
    if publication.get("public_beta_scripture_relationships") != relationship_count:
        errors.append("Scripture relationship count mismatch")
    if publication.get("public_beta_trails") != len(public_artifact.get("trails") or []):
        errors.append("public trail count mismatch")
    if publication.get("transcript_content_included") is not False:
        errors.append("public artifact must not include transcript content")
    for item in observations:
        if item.get("publication_status") != PUBLICATION_STATUS:
            errors.append(f"observation {item.get('id')} has wrong publication status")
        if item.get("review_status") != "draft":
            errors.append(f"observation {item.get('id')} must not claim formal review")
        if not item.get("beta_disclosure"):
            errors.append(f"observation {item.get('id')} is missing beta disclosure")
        for field in ("speaker", "official_source_url", "source_locator", "original_explanation",
                      "episode", "interpretive_qualifications", "scripture_relationships"):
            if not item.get(field):
                errors.append(f"observation {item.get('id')} is missing {field}")
    excluded_ids = {row["id"] for row in audit.get("observations") or [] if not row.get("public_beta_eligible")}
    serialized = json.dumps(public_artifact, ensure_ascii=False)
    for observation_id in excluded_ids:
        if f'"{observation_id}"' in serialized:
            errors.append(f"excluded observation leaked into public artifact: {observation_id}")
    for trail in public_artifact.get("trails") or []:
        if trail.get("status") != PUBLICATION_STATUS:
            errors.append(f"trail {trail.get('trail_id')} has wrong status")
        if trail.get("review_status") != "draft":
            errors.append(f"trail {trail.get('trail_id')} must not claim formal review")
        for step in trail.get("steps") or []:
            if str(step.get("observation_id") or "") not in public_ids:
                errors.append(f"trail {trail.get('trail_id')} exposes a step outside the public beta")
    return errors


def save_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _load_inputs(args: argparse.Namespace) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    archive = json.loads(args.archive.read_text(encoding="utf-8"))
    queue = _load_jsonl(args.queue)
    decisions = _load_jsonl(args.decisions)
    trails = _load_jsonl(args.trails)
    return archive, queue, decisions, trails


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit and export Naked Bible public beta research.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("audit", "export", "verify"):
        command = sub.add_parser(name)
        command.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
        command.add_argument("--queue", type=Path, default=DEFAULT_QUEUE)
        command.add_argument("--decisions", type=Path, default=DEFAULT_DECISIONS)
        command.add_argument("--trails", type=Path, default=DEFAULT_TRAILS)
        command.add_argument("--transcripts", type=Path, default=None)
        if name == "audit":
            command.add_argument("--output", type=Path, default=DEFAULT_AUDIT)
        elif name == "export":
            command.add_argument("--output", type=Path, default=DEFAULT_PUBLIC_BETA)
            command.add_argument("--audit-output", type=Path, default=DEFAULT_AUDIT)
        else:
            command.add_argument("--public-beta", type=Path, default=DEFAULT_PUBLIC_BETA)
            command.add_argument("--audit-manifest", type=Path, default=DEFAULT_AUDIT)
    args = parser.parse_args(argv)
    archive, queue, decisions, trails = _load_inputs(args)
    audit_args = dict(queue=queue, owner_decisions=decisions, transcript_dir=args.transcripts)
    if args.command == "audit":
        audit = audit_archive(archive, **audit_args)
        save_json(args.output, audit)
        print(json.dumps(audit["counts"], indent=2))
        print(json.dumps(audit["excluded_by_primary_reason"], indent=2))
        return 0
    public_artifact, audit = build_public_beta_projection(archive, trails=trails, **audit_args)
    errors = validate_public_beta(public_artifact, audit)
    if args.command == "export":
        if errors:
            print("\n".join(errors), file=sys.stderr)
            return 1
        save_json(args.output, public_artifact)
        save_json(args.audit_output, audit)
        print(json.dumps(public_artifact["publication"], indent=2))
        return 0
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    loaded_public = json.loads(args.public_beta.read_text(encoding="utf-8"))
    loaded_audit = json.loads(args.audit_manifest.read_text(encoding="utf-8"))
    errors = validate_public_beta(loaded_public, loaded_audit)
    if loaded_public != public_artifact:
        errors.append("committed public beta artifact does not match the deterministic rebuild")
    if loaded_audit != audit:
        errors.append("committed audit manifest does not match the deterministic rebuild")
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(json.dumps(loaded_public["publication"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
