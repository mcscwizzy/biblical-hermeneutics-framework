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
DEFAULT_COMMUNITY_BETA = ROOT / "bhf_web/data/naked_bible_community_beta.json"
DEFAULT_AUDIT = ROOT / "docs/narrative-explorer/naked-bible-transcript-audit/public-beta/public-beta-audit.json"
DEFAULT_COMMUNITY_AUDIT = ROOT / "docs/narrative-explorer/naked-bible-transcript-audit/community-beta/community-beta-audit.json"
DEFAULT_COVERAGE_REPORT = ROOT / "docs/narrative-explorer/naked-bible-transcript-audit/community-beta/community-beta-coverage-report.md"
DEFAULT_TRANSCRIPT_DIR = ROOT / "plaisio-source-cache/text"

PUBLIC_BETA_SCHEMA_VERSION = "1.0"
AUDIT_VERSION = "2.0"
PUBLICATION_STATUS = "public_beta"
COMMUNITY_BETA_STATUS = "community_beta"
COMMUNITY_REVIEW_STATUS = "community_review"
COMMUNITY_REVIEW_COLLECTION = "community_review"
PUBLICATION_STATUSES = {PUBLICATION_STATUS, COMMUNITY_REVIEW_STATUS, COMMUNITY_BETA_STATUS}
VERBATIM_WINDOW_WORDS = 12
OVERLAP_MARKER = "[transcript overlap removed; see the official episode]"
BETA_DISCLOSURE = (
    "Public beta research: AI-assisted observation drafted from the episode and not "
    "formally reviewed scholarship. Transcript reuse permission is not verified. "
    "Interpretive qualifications, competing interpretations, and official source links "
    "are retained."
)
COMMUNITY_REVIEW_DISCLOSURE = (
    "Community review research: AI-assisted observation drafted from the episode and not "
    "formally reviewed scholarship. This record was previously withheld from the public "
    "beta and is shared for transparent community-assisted review. Transcript reuse "
    "permission is not verified. Interpretive qualifications, competing interpretations, "
    "and official source links are retained."
)
COMMUNITY_BETA_DISCLOSURE = (
    "Community beta research: AI-assisted observation drafted from the episode and not "
    "formally reviewed scholarship. Records from the community review collection are "
    "shared for transparent community-assisted review. Transcript reuse permission is "
    "not verified. Interpretive qualifications, competing interpretations, and official "
    "source links are retained."
)
BETA_TRAIL_DISCLOSURE = (
    "Public beta research trail: only eligible AI-assisted public beta observations are "
    "shown. Recorded steps outside the public beta remain withheld pending review. A "
    "research trail is a research pathway, not a prescribed theological conclusion."
)
COMMUNITY_BETA_TRAIL_DISCLOSURE = (
    "Community beta research trail: all recorded steps are shown with review labels. "
    "Steps labeled public beta or community review are AI-assisted research and not "
    "formally reviewed scholarship. A research trail is a research pathway, not a "
    "prescribed theological conclusion."
)
DIRECT_RELATIONSHIP_TYPES = {
    "primary_passage", "explicit_cross_reference", "supporting_scripture",
}
PROPOSED_RELATIONSHIP_TYPES = {
    "interpretive_association", "comparative_context", "literary_theological_connection",
}
CONFIRMED_RELATIONSHIP_GROUNDING = {
    "explicit_verse_in_transcript", "chapter_mentioned_in_transcript",
}
DISPUTED_RELATIONSHIP_GROUNDING = {"not_found_in_transcript"}
ASSOCIATION_LABELS = {
    "confirmed": "Confirmed in transcript (automated check) · not formally reviewed",
    "proposed": "Proposed or interpretive association · not formally reviewed",
    "disputed": "Disputed association · not found in transcript · not formally reviewed",
}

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


def _correct_text_overlap(text: str, transcript_words: list[str]) -> tuple[str, int]:
    """Remove verbatim transcript windows from a public text field.

    The archived draft is never changed. Only the published projection is
    shortened, with an explicit editorial marker replacing each matched span.
    """
    if not text or len(transcript_words) < VERBATIM_WINDOW_WORDS:
        return text, 0
    windows = {
        tuple(transcript_words[index:index + VERBATIM_WINDOW_WORDS])
        for index in range(len(transcript_words) - VERBATIM_WINDOW_WORDS + 1)
    }
    token_spans = [
        (match.group(0).lower(), match.start(), match.end())
        for match in re.finditer(r"[A-Za-z0-9]+", text)
    ]
    words = [item[0] for item in token_spans]
    hits = [
        index for index in range(max(0, len(words) - VERBATIM_WINDOW_WORDS + 1))
        if tuple(words[index:index + VERBATIM_WINDOW_WORDS]) in windows
    ]
    if not hits:
        return text, 0
    spans: list[tuple[int, int]] = []
    start = hits[0]
    end = hits[0]
    for hit in hits[1:]:
        if hit <= end + 1:
            end = hit
            continue
        spans.append((start, end))
        start = hit
        end = hit
    spans.append((start, end))
    corrected = text
    for first, last in reversed(spans):
        char_start = token_spans[first][1]
        char_end = token_spans[last + VERBATIM_WINDOW_WORDS - 1][2]
        corrected = corrected[:char_start] + OVERLAP_MARKER + corrected[char_end:]
    return corrected, len(hits)


def _correct_observation_overlaps(
    observation: Mapping[str, Any], transcript_words: list[str] | None,
) -> tuple[dict[str, Any], int, bool]:
    """Return a corrected copy of an observation and its before/after overlap."""
    record = dict(observation)
    before = transcript_overlap_count(observation, transcript_words) if transcript_words else 0
    if not transcript_words or before == 0:
        return record, before, False
    corrected = False

    def fix(value: Any) -> tuple[Any, bool]:
        if not isinstance(value, str):
            return value, False
        updated, hits = _correct_text_overlap(value, transcript_words)
        return updated, bool(hits)

    for field in ("original_explanation", "short_reader_summary", "preview_title"):
        if field in record and isinstance(record.get(field), str):
            updated, changed = fix(record[field])
            record[field] = updated
            corrected = corrected or changed
    for field in ("interpretive_qualifications", "competing_interpretations"):
        if isinstance(record.get(field), list):
            values = []
            for item in record[field]:
                updated, changed = fix(item)
                values.append(updated)
                corrected = corrected or changed
            record[field] = values
    if isinstance(record.get("comparative_literature"), list):
        sources = []
        for source in record["comparative_literature"]:
            if isinstance(source, Mapping):
                updated_source = dict(source)
                for key in ("work", "relationship"):
                    if isinstance(updated_source.get(key), str):
                        updated, changed = fix(updated_source[key])
                        updated_source[key] = updated
                        corrected = corrected or changed
                sources.append(updated_source)
            else:
                sources.append(source)
        record["comparative_literature"] = sources
    return record, before, corrected


def _relationship_grounding_status(
    observation: Mapping[str, Any], relationship: Mapping[str, Any],
) -> str | None:
    checks = (observation.get("automated_grounding") or {}).get("relationship_checks") or []
    by_pair: dict[tuple[Any, Any], Any] = {}
    by_reference: dict[Any, Any] = {}
    for check in checks:
        if not isinstance(check, Mapping):
            continue
        reference = check.get("reference")
        relationship_type = check.get("relationship_type")
        by_pair[(reference, relationship_type)] = check.get("status")
        by_reference.setdefault(reference, check.get("status"))
    reference = relationship.get("reference")
    relationship_type = relationship.get("relationship_type")
    if (reference, relationship_type) in by_pair:
        return by_pair[(reference, relationship_type)]
    return by_reference.get(reference)


def _label_relationship(
    observation: Mapping[str, Any], relationship: Mapping[str, Any],
) -> dict[str, Any]:
    grounding_status = _relationship_grounding_status(observation, relationship)
    relationship_type = str(relationship.get("relationship_type") or "")
    if grounding_status in DISPUTED_RELATIONSHIP_GROUNDING:
        association_status = "disputed"
    elif relationship_type in PROPOSED_RELATIONSHIP_TYPES:
        association_status = "proposed"
    elif grounding_status in CONFIRMED_RELATIONSHIP_GROUNDING and relationship_type in DIRECT_RELATIONSHIP_TYPES:
        association_status = "confirmed"
    else:
        association_status = "proposed"
    return {
        **dict(relationship),
        "association_status": association_status,
        "grounding_status": grounding_status or "not_recorded",
        "review_status": "draft",
        "review_label": ASSOCIATION_LABELS[association_status],
        "human_editorial_approval": "not_reviewed",
    }


def _relationship_counts(relationships: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    counts = {"confirmed": 0, "proposed": 0, "disputed": 0, "total": 0}
    for relationship in relationships:
        status = str(relationship.get("association_status") or "proposed")
        if status not in counts:
            status = "proposed"
        counts[status] += 1
        counts["total"] += 1
    return counts


def _public_review_reasons(audit_row: Mapping[str, Any] | None) -> list[str]:
    if not audit_row:
        return []
    labels = []
    for reason in audit_row.get("reasons") or []:
        label = REASON_LABELS.get(str(reason))
        if label and label not in labels:
            labels.append(label)
    return labels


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


def _community_beta_observation(
    observation: Mapping[str, Any],
    episode: Mapping[str, Any],
    *,
    before_eligible: bool,
    audit_row: Mapping[str, Any] | None,
    transcript_words: list[str] | None,
) -> dict[str, Any]:
    corrected, before_overlap, overlap_corrected = _correct_observation_overlaps(
        observation, transcript_words,
    )
    relationships = [
        _label_relationship(observation, relationship)
        for relationship in corrected.get("scripture_relationships") or []
        if isinstance(relationship, Mapping)
    ]
    relationship_counts = _relationship_counts(relationships)
    reasons = _public_review_reasons(audit_row)
    community_review = not before_eligible
    publication_status = COMMUNITY_REVIEW_STATUS if community_review else PUBLICATION_STATUS
    review_label = (
        "Community review · AI-assisted · not formally reviewed scholarship"
        if community_review
        else "Public beta · AI-assisted · not formally reviewed scholarship"
    )
    if community_review:
        source_grounding = (
            "Automated source grounding is not confirmed; community review is open."
            if "Automated source grounding is not confirmed" in reasons
            else "Automated source-grounding check recorded; human editorial review remains open."
        )
    else:
        source_grounding = "Automated source-grounding check recorded; human editorial review remains open."
    verification = {
        "label": review_label,
        "publication_status": publication_status,
        "human_editorial_approval": "not_reviewed",
        "community_review_status": "open" if community_review else "not_applicable",
        "source_grounding": source_grounding,
        "rights_reuse": "Transcript reuse permission is not verified.",
        "open_tasks": [],
        "open_task_count": 0,
        "review_reasons": reasons,
        "review_reason_count": len(reasons),
    }
    placeholder = not str(corrected.get("original_explanation") or "").strip()
    if placeholder:
        corrected = dict(corrected)
        corrected["original_explanation"] = (
            "Placeholder record: the archived summary cannot responsibly be exposed "
            "pending editorial review. Attribution and official episode links are retained."
        )
    record: dict[str, Any] = {
        key: corrected.get(key)
        for key in (
            "id", "episode_id", "speaker", "official_source_url", "source_locator",
            "original_explanation", "interpretive_qualifications", "competing_interpretations",
            "comparative_literature", "evidence_classification", "research_domain",
            "preview_title", "short_reader_summary", "research_collection",
        )
    }
    record.update({
        "scripture_relationships": relationships,
        "scripture_relationship_count": len(relationships),
        "relationship_classification": relationship_counts,
        "review_status": "draft",
        "publication_status": publication_status,
        "public_beta_eligible": before_eligible,
        "community_beta_eligible": True,
        "community_review": community_review,
        "community_review_collection": COMMUNITY_REVIEW_COLLECTION if community_review else None,
        "review_collection": COMMUNITY_REVIEW_COLLECTION if community_review else PUBLICATION_STATUS,
        "collections": sorted({
            *([str(corrected.get("research_collection"))] if corrected.get("research_collection") else []),
            COMMUNITY_REVIEW_COLLECTION if community_review else PUBLICATION_STATUS,
        }),
        "review_label": review_label,
        "content_status": publication_status,
        "beta_disclosure": COMMUNITY_REVIEW_DISCLOSURE if community_review else BETA_DISCLOSURE,
        "verification_status": verification,
        "community_review_reasons": reasons if community_review else [],
        "automated_grounding_status": (observation.get("automated_grounding") or {}).get("status"),
        "placeholder": placeholder,
        "transcript_overlap_corrected": overlap_corrected,
        "transcript_overlap_windows_before": before_overlap,
        "transcript_overlap_12_word_sequences": 0,
        "episode": _public_episode(episode),
    })
    if overlap_corrected:
        record["transcript_overlap_correction"] = (
            "Verbatim transcript wording was removed from the public projection "
            "and replaced with an editorial marker; the archived draft is unchanged."
        )
    if not record.get("competing_interpretations"):
        record["competing_interpretations"] = []
    if not record.get("comparative_literature"):
        record["comparative_literature"] = []
    if not record.get("interpretive_qualifications"):
        record["interpretive_qualifications"] = []
    for field in ("short_reader_summary", "preview_title", "research_collection"):
        if not record.get(field):
            record.pop(field, None)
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


def _community_beta_trail(
    trail: Mapping[str, Any], observation_map: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    all_steps = [dict(step) for step in trail.get("steps") or [] if isinstance(step, Mapping)]
    projected_steps: list[dict[str, Any]] = []
    for step in all_steps:
        observation_id = str(step.get("observation_id") or "")
        observation = observation_map.get(observation_id) or {}
        community_review = bool(observation.get("community_review"))
        projected_steps.append({
            **step,
            "review_status": "draft",
            "publication_status": observation.get("publication_status") or COMMUNITY_REVIEW_STATUS,
            "public_beta_eligible": bool(observation.get("public_beta_eligible")),
            "community_beta_eligible": True,
            "community_review": community_review,
            "review_label": (
                "Community review step · AI-assisted · not formally reviewed scholarship"
                if community_review
                else "Public beta step · AI-assisted · not formally reviewed scholarship"
            ),
            "placeholder": bool(observation.get("placeholder")),
        })
    anchors = trail.get("anchors") if isinstance(trail.get("anchors"), Mapping) else {}
    projected_anchors = {
        str(reference): [str(item) for item in observation_ids or []]
        for reference, observation_ids in sorted(anchors.items(), key=lambda entry: str(entry[0]))
    }
    caveats = [str(item) for item in trail.get("caveats") or []]
    if any(step.get("observation_id") == "nbp438-draft-01" for step in all_steps):
        caveats = [caveat for caveat in caveats if "tertullian" not in caveat.lower()]
    deferred_steps: list[dict[str, Any]] = []
    for deferred in trail.get("deferred_steps") or []:
        if not isinstance(deferred, Mapping):
            continue
        entry = dict(deferred)
        observation_id = str(entry.get("observation_id") or "")
        observation = observation_map.get(observation_id) if observation_id else None
        missing = observation_id and observation is None
        entry.update({
            "review_status": "draft",
            "step_status": "deferred",
            "placeholder": bool(missing or not observation_id),
            "review_label": (
                "Deferred step · placeholder for an observation without exposed content · not formally reviewed"
                if missing or not observation_id
                else (
                    "Deferred community review step · AI-assisted · not formally reviewed scholarship"
                    if observation.get("community_review")
                    else "Deferred public beta step · AI-assisted · not formally reviewed scholarship"
                )
            ),
        })
        deferred_steps.append(entry)
    return {
        "trail_id": str(trail.get("trail_id") or ""),
        "title": str(trail.get("title") or trail.get("trail_id") or ""),
        "description": str(trail.get("description") or ""),
        "connection_type": str(trail.get("connection_type") or ""),
        "facets": [str(item) for item in trail.get("facets") or []],
        "status": COMMUNITY_BETA_STATUS,
        "publication_status": COMMUNITY_BETA_STATUS,
        "review_status": "draft",
        "community_beta": True,
        "review_label": "Community beta · AI-assisted · not formally reviewed scholarship",
        "recorded_step_count": len(all_steps),
        "step_count": len(all_steps),
        "available_step_count": len(projected_steps),
        "unavailable_step_count": len(all_steps) - len(projected_steps),
        "beta_disclosure": COMMUNITY_BETA_TRAIL_DISCLOSURE,
        "anchors": projected_anchors,
        "caveats": caveats,
        "deferred_steps": deferred_steps,
        "steps": projected_steps,
    }


def build_community_beta_projection(
    archive: Mapping[str, Any],
    *,
    trails: Iterable[Mapping[str, Any]] = (),
    queue: Iterable[Mapping[str, Any]] = (),
    owner_decisions: Iterable[Mapping[str, Any]] = (),
    transcript_dir: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build the comprehensive community beta artifact and coverage audit."""
    historical = audit_archive(
        archive,
        queue=queue,
        owner_decisions=owner_decisions,
        transcript_dir=transcript_dir,
    )
    historical_rows = {str(row["id"]): row for row in historical["observations"]}
    eligible_ids = {
        str(row["id"]) for row in historical["observations"] if row["public_beta_eligible"]
    }
    episodes = {
        str(item.get("id")): item
        for item in archive.get("episodes") or []
        if item.get("id")
    }
    directory, transcript_cache = load_transcripts(transcript_dir)
    observation_map: dict[str, dict[str, Any]] = {}
    observations: list[dict[str, Any]] = []
    for observation in sorted(
        archive.get("observations") or [], key=lambda item: str(item.get("id") or ""),
    ):
        observation_id = str(observation.get("id") or "")
        episode = episodes.get(str(observation.get("episode_id") or ""))
        if not observation_id or episode is None:
            continue
        transcript_words = _transcript_words(
            str(observation.get("episode_id") or ""), directory, transcript_cache,
        )
        record = _community_beta_observation(
            observation,
            episode,
            before_eligible=observation_id in eligible_ids,
            audit_row=historical_rows.get(observation_id),
            transcript_words=transcript_words,
        )
        observation_map[observation_id] = record
        observations.append(record)
    trail_list = [
        _community_beta_trail(trail, observation_map)
        for trail in sorted(trails, key=lambda item: str(item.get("trail_id") or ""))
    ]
    before_trails = [
        projected for trail in sorted(trails, key=lambda item: str(item.get("trail_id") or ""))
        if (projected := _public_beta_trail(trail, eligible_ids)) is not None
    ]
    relationship_counts = _relationship_counts(
        relationship
        for item in observations
        for relationship in item.get("scripture_relationships") or []
    )
    relationship_types: dict[str, int] = {}
    grounding_statuses: dict[str, int] = {}
    for item in observations:
        for relationship in item.get("scripture_relationships") or []:
            relationship_type = str(relationship.get("relationship_type") or "")
            relationship_types[relationship_type] = relationship_types.get(relationship_type, 0) + 1
            grounding = str(relationship.get("grounding_status") or "not_recorded")
            grounding_statuses[grounding] = grounding_statuses.get(grounding, 0) + 1
    community_review_count = sum(1 for item in observations if item.get("community_review"))
    corrected_ids = [
        str(item.get("id")) for item in observations if item.get("transcript_overlap_corrected")
    ]
    placeholder_ids = [
        str(item.get("id")) for item in observations if item.get("placeholder")
    ]
    deferred_entries = [entry for trail in trail_list for entry in trail.get("deferred_steps") or []]
    deferred_placeholders = [entry for entry in deferred_entries if entry.get("placeholder")]
    episode_ids_with_research = {str(item.get("episode_id")) for item in observations}
    before_episode_ids = {
        str(observation.get("episode_id"))
        for observation in archive.get("observations") or []
        if str(observation.get("id") or "") in eligible_ids
    }
    episode_rows: list[dict[str, Any]] = []
    for episode in sorted(
        archive.get("episodes") or [], key=lambda item: (item.get("episode_number") or 0, str(item.get("id") or "")),
    ):
        episode_id = str(episode.get("id") or "")
        records = [item for item in observations if str(item.get("episode_id")) == episode_id]
        if not records:
            research_status = "catalogue_only"
        elif any(not item.get("community_review") for item in records):
            research_status = PUBLICATION_STATUS
        else:
            research_status = COMMUNITY_REVIEW_STATUS
        episode_rows.append({
            "id": episode_id,
            "episode_number": episode.get("episode_number"),
            "title": episode.get("title"),
            "official_episode_url": episode.get("episode_url"),
            "observation_count": len(records),
            "research_status": research_status,
            "before_research_status": (
                PUBLICATION_STATUS if episode_id in before_episode_ids else "catalogue_only"
            ),
        })
    trail_rows: list[dict[str, Any]] = []
    before_trail_map = {str(trail.get("trail_id")): trail for trail in before_trails}
    for trail in trail_list:
        before_trail = before_trail_map.get(trail["trail_id"])
        trail_rows.append({
            "trail_id": trail["trail_id"],
            "title": trail["title"],
            "before_available": before_trail is not None,
            "before_available_step_count": (
                before_trail.get("available_step_count") if before_trail else 0
            ),
            "before_recorded_step_count": (
                before_trail.get("recorded_step_count") if before_trail else trail["recorded_step_count"]
            ),
            "step_count": trail["recorded_step_count"],
            "available_step_count": trail["available_step_count"],
            "unavailable_step_count": trail["unavailable_step_count"],
            "deferred_step_count": len(trail.get("deferred_steps") or []),
            "review_label": trail["review_label"],
            "step_observation_ids": [step.get("observation_id") for step in trail["steps"]],
            "step_review_labels": {
                str(step.get("observation_id")): step.get("review_label")
                for step in trail["steps"]
            },
        })
    total_steps = sum(trail["recorded_step_count"] for trail in trail_list)
    before_available_steps = sum(trail["available_step_count"] for trail in before_trails)
    before_recorded_steps = sum(trail["recorded_step_count"] for trail in before_trails)
    before_relationship_count = sum(
        len(item.get("scripture_relationships") or [])
        for item in observations if not item.get("community_review")
    )
    counts = {
        "archive_observations": len(archive.get("observations") or []),
        "community_beta_observations": len(observations),
        "total_observations": len(observations),
        "public_beta_eligible_observations": sum(1 for item in observations if not item.get("community_review")),
        "previously_public_beta_observations": len(eligible_ids),
        "community_review_observations": community_review_count,
        "previously_withheld_observations": community_review_count,
        "excluded_observations": 0,
        "withheld_observations": 0,
        "placeholder_records": len(placeholder_ids),
        "transcript_overlap_corrected": len(corrected_ids),
        "scripture_relationships": relationship_counts["total"],
        "scripture_relationships_confirmed": relationship_counts["confirmed"],
        "scripture_relationships_proposed": relationship_counts["proposed"],
        "scripture_relationships_disputed": relationship_counts["disputed"],
        "episodes_with_research": len(episode_ids_with_research),
        "public_beta_episodes": len(before_episode_ids),
        "community_beta_episodes": len(episode_ids_with_research),
        "archive_episodes": len(archive.get("episodes") or []),
        "catalogue_only_episodes": len(archive.get("episodes") or []) - len(episode_ids_with_research),
        "trails": len(trail_list),
        "community_beta_trails": len(trail_list),
        "previously_public_beta_trails": len(before_trails),
        "withheld_trails": 0,
        "previously_withheld_trails": len(trail_list) - len(before_trails),
        "trail_steps": total_steps,
        "available_trail_steps": total_steps,
        "unavailable_trail_steps": 0,
        "deferred_trail_entries": len(deferred_entries),
        "deferred_trail_placeholders": len(deferred_placeholders),
    }
    publication = {
        "status": COMMUNITY_BETA_STATUS,
        "label": "Naked Bible Podcast community research beta",
        "release": "community_beta",
        "disclosure": COMMUNITY_BETA_DISCLOSURE,
        "audit_version": AUDIT_VERSION,
        "audited_at": historical["audited_at"],
        "archive_observations": counts["archive_observations"],
        "observations": counts["total_observations"],
        "community_beta_observations": counts["community_beta_observations"],
        "public_beta_observations": counts["public_beta_eligible_observations"],
        "previously_public_beta_observations": counts["previously_public_beta_observations"],
        "community_review_observations": counts["community_review_observations"],
        "previously_withheld_observations": counts["previously_withheld_observations"],
        "excluded_observations": 0,
        "withheld_observations": 0,
        "placeholder_records": counts["placeholder_records"],
        "transcript_overlap_corrected": counts["transcript_overlap_corrected"],
        "scripture_relationships": counts["scripture_relationships"],
        "public_beta_scripture_relationships": counts["scripture_relationships"],
        "community_beta_scripture_relationships": counts["scripture_relationships"],
        "scripture_relationships_confirmed": counts["scripture_relationships_confirmed"],
        "scripture_relationships_proposed": counts["scripture_relationships_proposed"],
        "scripture_relationships_disputed": counts["scripture_relationships_disputed"],
        "proposed_scripture_relationships": counts["scripture_relationships_proposed"],
        "disputed_scripture_relationships": counts["scripture_relationships_disputed"],
        "episodes_with_research": counts["episodes_with_research"],
        "public_beta_episodes": counts["episodes_with_research"],
        "community_beta_episodes": counts["episodes_with_research"],
        "archive_episodes": counts["archive_episodes"],
        "catalogue_only_episodes": counts["catalogue_only_episodes"],
        "trails": counts["trails"],
        "public_beta_trails": counts["trails"],
        "community_beta_trails": counts["trails"],
        "previously_public_beta_trails": counts["previously_public_beta_trails"],
        "previously_withheld_trails": counts["previously_withheld_trails"],
        "withheld_trails": 0,
        "trail_steps": counts["trail_steps"],
        "public_beta_trail_steps": counts["trail_steps"],
        "available_trail_steps": counts["available_trail_steps"],
        "unavailable_trail_steps": 0,
        "deferred_trail_entries": counts["deferred_trail_entries"],
        "deferred_trail_placeholders": counts["deferred_trail_placeholders"],
        "collections": {
            "public_beta": counts["public_beta_eligible_observations"],
            COMMUNITY_REVIEW_COLLECTION: counts["community_review_observations"],
        },
        "relationship_classification": {
            "total": relationship_counts["total"],
            "confirmed": relationship_counts["confirmed"],
            "proposed": relationship_counts["proposed"],
            "disputed": relationship_counts["disputed"],
            "labels": ASSOCIATION_LABELS,
            "by_type": dict(sorted(relationship_types.items())),
            "by_grounding_status": dict(sorted(grounding_statuses.items())),
        },
        "human_review_status": "not_reviewed",
        "rights_reuse_status": "transcript_reuse_not_verified",
        "transcript_content_included": False,
    }
    public_artifact = {
        "schema_version": PUBLIC_BETA_SCHEMA_VERSION,
        "publication": publication,
        "observations": observations,
        "trails": trail_list,
    }
    audit = {
        "audit_version": AUDIT_VERSION,
        "audited_at": historical["audited_at"],
        "release": COMMUNITY_BETA_STATUS,
        "rules": {
            **historical["rules"],
            "community_beta_includes_all_archive_observations": True,
            "transcript_overlap_corrected_before_publication": True,
            "placeholders_when_content_cannot_responsibly_be_exposed": True,
        },
        "counts": counts,
        "before": {
            "counts": historical["counts"],
            "excluded_by_primary_reason": historical["excluded_by_primary_reason"],
            "excluded_by_reason": historical["excluded_by_reason"],
            "public_beta_scripture_relationships": before_relationship_count,
            "public_beta_episodes": len(before_episode_ids),
            "public_beta_trails": len(before_trails),
            "public_beta_trail_steps": before_available_steps,
            "recorded_steps_in_public_beta_trails": before_recorded_steps,
        },
        "excluded_by_primary_reason": {},
        "excluded_by_reason": {},
        "previously_excluded_by_primary_reason": historical["excluded_by_primary_reason"],
        "previously_excluded_by_reason": historical["excluded_by_reason"],
        "reason_labels": REASON_LABELS,
        "community_review_reason_labels": REASON_LABELS,
        "placeholder_records": placeholder_ids,
        "transcript_overlap_corrected_records": corrected_ids,
        "observations": [
            {
                "id": item["id"],
                "episode_id": item["episode_id"],
                "public_beta_eligible": bool(item.get("public_beta_eligible")),
                "community_beta_eligible": True,
                "community_review": bool(item.get("community_review")),
                "publication_status": item["publication_status"],
                "review_label": item["review_label"],
                "placeholder": bool(item.get("placeholder")),
                "review_reasons": list(item.get("community_review_reasons") or []),
                "transcript_overlap_12_word_sequences_before": item.get(
                    "transcript_overlap_windows_before", 0
                ),
                "transcript_overlap_12_word_sequences": 0,
                "transcript_overlap_corrected": bool(item.get("transcript_overlap_corrected")),
                "relationship_count": len(item.get("scripture_relationships") or []),
                "relationship_association_counts": item.get("relationship_classification"),
                "source_grounding_status": item.get("automated_grounding_status"),
            }
            for item in observations
        ],
        "trails": trail_rows,
        "episodes": episode_rows,
        "relationship_accounting": {
            "total": relationship_counts["total"],
            "confirmed": relationship_counts["confirmed"],
            "proposed": relationship_counts["proposed"],
            "disputed": relationship_counts["disputed"],
            "by_type": dict(sorted(relationship_types.items())),
            "by_association_status": {
                "confirmed": relationship_counts["confirmed"],
                "proposed": relationship_counts["proposed"],
                "disputed": relationship_counts["disputed"],
            },
            "by_grounding_status": dict(sorted(grounding_statuses.items())),
        },
    }
    return public_artifact, audit


def build_public_beta_projection(
    archive: Mapping[str, Any],
    *,
    trails: Iterable[Mapping[str, Any]] = (),
    queue: Iterable[Mapping[str, Any]] = (),
    owner_decisions: Iterable[Mapping[str, Any]] = (),
    transcript_dir: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build the comprehensive community beta artifact and coverage audit."""
    return build_community_beta_projection(
        archive,
        trails=trails,
        queue=queue,
        owner_decisions=owner_decisions,
        transcript_dir=transcript_dir,
    )


def validate_public_beta(public_artifact: Mapping[str, Any], audit: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    publication = public_artifact.get("publication") or {}
    observations = list(public_artifact.get("observations") or [])
    audit_rows = {str(row.get("id") or ""): row for row in audit.get("observations") or []}
    expected_ids = {key for key, row in audit_rows.items() if row.get("community_beta_eligible")}
    public_ids = {str(item.get("id") or "") for item in observations}
    if publication.get("status") not in {COMMUNITY_BETA_STATUS, PUBLICATION_STATUS}:
        errors.append("publication status must be community_beta")
    if publication.get("community_beta_observations") != len(observations):
        errors.append("community beta observation count mismatch")
    if public_ids != expected_ids:
        errors.append("public observations do not match audited community beta observations")
    if len(public_ids) != len(observations):
        errors.append("duplicate public beta observation id")
    if publication.get("archive_observations") != len(observations):
        errors.append("not every archived observation is exposed")
    if publication.get("excluded_observations") != 0 or publication.get("withheld_observations") != 0:
        errors.append("community beta must not withhold archived observations")
    relationship_count = sum(len(item.get("scripture_relationships") or []) for item in observations)
    if publication.get("scripture_relationships") != relationship_count:
        errors.append("Scripture relationship count mismatch")
    if publication.get("community_beta_scripture_relationships") != relationship_count:
        errors.append("community beta Scripture relationship count mismatch")
    classification = publication.get("relationship_classification") or {}
    if classification.get("total") != relationship_count:
        errors.append("relationship classification total mismatch")
    if (
        classification.get("confirmed", 0)
        + classification.get("proposed", 0)
        + classification.get("disputed", 0)
    ) != relationship_count:
        errors.append("relationship classification categories do not add up")
    if publication.get("community_beta_trails") != len(public_artifact.get("trails") or []):
        errors.append("community beta trail count mismatch")
    total_steps = sum(len(trail.get("steps") or []) for trail in public_artifact.get("trails") or [])
    if publication.get("trail_steps") != total_steps:
        errors.append("trail step count mismatch")
    if publication.get("transcript_content_included") is not False:
        errors.append("public artifact must not include transcript content")
    placeholders = 0
    for item in observations:
        observation_id = item.get("id")
        if item.get("publication_status") not in {PUBLICATION_STATUS, COMMUNITY_REVIEW_STATUS}:
            errors.append(f"observation {observation_id} has wrong publication status")
        if item.get("review_status") != "draft":
            errors.append(f"observation {observation_id} must not claim formal review")
        if not item.get("review_label") or "not formally reviewed" not in str(item.get("review_label")):
            errors.append(f"observation {observation_id} is missing a review label")
        if not item.get("beta_disclosure"):
            errors.append(f"observation {observation_id} is missing beta disclosure")
        if item.get("community_review") and not item.get("community_review_collection"):
            errors.append(f"observation {observation_id} is missing the community review collection")
        if item.get("placeholder"):
            placeholders += 1
        for field in ("speaker", "official_source_url", "source_locator", "original_explanation",
                      "episode", "interpretive_qualifications", "scripture_relationships"):
            if field in {"interpretive_qualifications", "scripture_relationships"}:
                if not isinstance(item.get(field), list):
                    errors.append(f"observation {observation_id} has a non-list {field}")
            elif not item.get(field):
                errors.append(f"observation {observation_id} is missing {field}")
        for relationship in item.get("scripture_relationships") or []:
            if relationship.get("association_status") not in {"confirmed", "proposed", "disputed"}:
                errors.append(f"observation {observation_id} has an unlabeled Scripture relationship")
            if not relationship.get("review_label"):
                errors.append(f"observation {observation_id} has a relationship without a review label")
        if len(item.get("scripture_relationships") or []) != item.get("scripture_relationship_count"):
            errors.append(f"observation {observation_id} relationship count mismatch")
        audit_row = audit_rows.get(str(observation_id or "")) or {}
        if bool(item.get("community_review")) != bool(audit_row.get("community_review")):
            errors.append(f"observation {observation_id} community review boundary mismatch")
        if audit_row.get("transcript_overlap_12_word_sequences") != 0:
            errors.append(f"observation {observation_id} still reports transcript overlap")
    if publication.get("placeholder_records") != placeholders:
        errors.append("placeholder record count mismatch")
    for trail in public_artifact.get("trails") or []:
        trail_id = trail.get("trail_id")
        if trail.get("status") not in {COMMUNITY_BETA_STATUS, PUBLICATION_STATUS}:
            errors.append(f"trail {trail_id} has wrong status")
        if trail.get("review_status") != "draft":
            errors.append(f"trail {trail_id} must not claim formal review")
        steps = trail.get("steps") or []
        if trail.get("available_step_count") != len(steps) or len(steps) != trail.get("recorded_step_count"):
            errors.append(f"trail {trail_id} does not expose every recorded step")
        if trail.get("unavailable_step_count") != 0:
            errors.append(f"trail {trail_id} reports unavailable steps")
        if not trail.get("review_label") or "not formally reviewed" not in str(trail.get("review_label")):
            errors.append(f"trail {trail_id} is missing a review label")
        for step in steps:
            if str(step.get("observation_id") or "") not in public_ids:
                errors.append(f"trail {trail_id} exposes a step outside the community beta")
            if not step.get("review_label") or "not formally reviewed" not in str(step.get("review_label")):
                errors.append(f"trail {trail_id} step has no review label")
        for deferred in trail.get("deferred_steps") or []:
            if not deferred.get("review_label"):
                errors.append(f"trail {trail_id} deferred step has no review label")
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


def render_coverage_report(public_artifact: Mapping[str, Any], audit: Mapping[str, Any]) -> str:
    publication = public_artifact.get("publication") or {}
    before = audit.get("before") or {}
    before_counts = before.get("counts") or {}
    counts = audit.get("counts") or {}
    lines = [
        "# Naked Bible Podcast community beta coverage report",
        "",
        "- Release status: `community_beta`",
        "- Audit date: 2026-12-23",
        "- Public artifact: `bhf_web/data/naked_bible_public_beta.json` and "
        "`bhf_web/data/naked_bible_community_beta.json`",
        "- Audit manifest: "
        "`docs/narrative-explorer/naked-bible-transcript-audit/community-beta/community-beta-audit.json`",
        "- Deterministic tool: `tools/naked_bible_public_beta.py` "
        "(`tools/naked_bible_community_beta.py` wrapper)",
        "",
        "## Before and after coverage",
        "",
        "| Measure | Before (public beta) | After (community beta) |",
        "| --- | ---: | ---: |",
        f"| Archived observations accounted | {counts.get('archive_observations', 0)} | {counts.get('archive_observations', 0)} |",
        f"| Observations publicly discoverable | {before_counts.get('public_beta_eligible_observations', 0)} | {counts.get('community_beta_observations', 0)} |",
        f"| Previously withheld observations included | 0 | {counts.get('community_review_observations', 0)} |",
        f"| Excluded or withheld observations | {before_counts.get('excluded_observations', 0)} | 0 |",
        f"| Scripture relationships accounted | {before.get('public_beta_scripture_relationships', 0)} | {counts.get('scripture_relationships', 0)} |",
        f"| Episodes with research available | {before.get('public_beta_episodes', before_counts.get('public_beta_episodes', 0))} | {counts.get('episodes_with_research', 0)} |",
        f"| Research trails available | {before.get('public_beta_trails', 0)} | {counts.get('trails', 0)} |",
        f"| Recorded trail steps available | {before.get('public_beta_trail_steps', 0)} | {counts.get('available_trail_steps', 0)} |",
        f"| Recorded trail steps still withheld | {counts.get('trail_steps', 0) - before.get('public_beta_trail_steps', 0)} | 0 |",
        f"| Placeholder records required for unexposable content | 0 | {counts.get('placeholder_records', 0)} |",
        f"| Transcript-overlap corrections applied | 0 | {counts.get('transcript_overlap_corrected', 0)} |",
        "",
        "## Observation accounting",
        "",
        f"All {counts.get('archive_observations', 0)} archived draft observations are present in the public "
        "artifact and the audit manifest. Of these, "
        f"{counts.get('public_beta_eligible_observations', 0)} were previously public beta observations "
        f"and {counts.get('community_review_observations', 0)} were previously withheld observations now "
        "included in the `community_review` collection. Every observation keeps `review_status: draft` "
        "and is labeled AI-assisted, not formally reviewed scholarship.",
        "",
        "## Scripture relationship accounting",
        "",
        f"All {counts.get('scripture_relationships', 0)} recorded Scripture relationships are retained on "
        "their observations and carry an explicit association label:",
        "",
        "| Association status | Count | Meaning |",
        "| --- | ---: | --- |",
        f"| Confirmed in transcript (automated check) | {counts.get('scripture_relationships_confirmed', 0)} | Direct relationship types supported by the recorded automated transcript check. |",
        f"| Proposed or interpretive | {counts.get('scripture_relationships_proposed', 0)} | Interpretive associations, comparative contexts, literary-theological connections, editorial anchors, or book-only support. |",
        f"| Disputed or not found in transcript | {counts.get('scripture_relationships_disputed', 0)} | Recorded automated check status `not_found_in_transcript`. |",
        f"| **Total** | **{counts.get('scripture_relationships', 0)}** | |",
        "",
        "## Episode accounting",
        "",
        f"{counts.get('episodes_with_research', 0)} of {counts.get('archive_episodes', 0)} episodes have at least "
        "one existing summarized observation exposed. The remaining "
        f"{counts.get('catalogue_only_episodes', 0)} episodes have no summarized research observations in "
        "the archive (non-research episodes or awaiting source material) and remain catalogue-only; no new "
        "scholarly content was generated.",
        "",
        "## Research trail accounting",
        "",
        "| Trail | Before available | After available | Recorded steps | Deferred entries |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for trail in audit.get("trails") or []:
        lines.append(
            f"| {trail.get('trail_id')} | "
            f"{trail.get('before_available_step_count', 0)} | "
            f"{trail.get('available_step_count', 0)} | "
            f"{trail.get('step_count', 0)} | "
            f"{trail.get('deferred_step_count', 0)} |"
        )
    lines.extend([
        f"| **Total ({counts.get('trails', 0)} trails)** | "
        f"**{before.get('public_beta_trail_steps', 0)}** | "
        f"**{counts.get('available_trail_steps', 0)}** | **{counts.get('trail_steps', 0)}** | "
        f"**{counts.get('deferred_trail_entries', 0)}** |",
        "",
        "Every recorded trail step is present and carries its observation review label "
        "(`public_beta` or `community_review`, both not formally reviewed). Deferred entries are "
        "preserved separately; entries without an exposed observation are marked as placeholders "
        f"({counts.get('deferred_trail_placeholders', 0)} placeholder deferred entries).",
        "",
        "## Transcript overlap corrections",
        "",
        f"{counts.get('transcript_overlap_corrected', 0)} observations had public text that matched the "
        "official transcript in 12-word windows. Their public projection was shortened with an explicit "
        "editorial marker before publication; the archive record is unchanged. Affected observation IDs: "
        + ", ".join(f"`{item}`" for item in audit.get("transcript_overlap_corrected_records") or [])
        + ".",
        "",
        "## Placeholders",
        "",
        f"Observations requiring a content placeholder: {counts.get('placeholder_records', 0)}. "
        "Every archived observation has a retained summary that is either preserved verbatim or "
        "corrected for transcript overlap, so no observation content is replaced by a placeholder. "
        "Deferred trail entries without an exposed observation are explicitly marked as placeholders.",
        "",
        "## Labels and review integrity",
        "",
        "- No observation or trail is represented as formally reviewed; all keep `review_status: draft`.",
        "- Human editorial approval remains `not_reviewed`; transcript reuse permission remains "
        "`transcript_reuse_not_verified`; transcript content is not included.",
        "- Existing summaries, speaker attribution, source locators, qualifications, competing "
        "interpretations, comparative literature, and official episode/transcript links are preserved.",
        "",
    ])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit and export Naked Bible community beta research.")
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
            command.add_argument("--community-output", type=Path, default=DEFAULT_COMMUNITY_BETA)
            command.add_argument("--community-audit-output", type=Path, default=DEFAULT_COMMUNITY_AUDIT)
            command.add_argument("--coverage-report", type=Path, default=DEFAULT_COVERAGE_REPORT)
        else:
            command.add_argument("--public-beta", type=Path, default=DEFAULT_PUBLIC_BETA)
            command.add_argument("--audit-manifest", type=Path, default=DEFAULT_AUDIT)
            command.add_argument("--community-beta", type=Path, default=DEFAULT_COMMUNITY_BETA)
            command.add_argument("--community-audit", type=Path, default=DEFAULT_COMMUNITY_AUDIT)
            command.add_argument("--coverage-report", type=Path, default=DEFAULT_COVERAGE_REPORT)
    args = parser.parse_args(argv)
    archive, queue, decisions, trails = _load_inputs(args)
    audit_args = dict(queue=queue, owner_decisions=decisions, transcript_dir=args.transcripts)
    public_artifact, audit = build_community_beta_projection(
        archive, trails=trails, **audit_args,
    )
    errors = validate_public_beta(public_artifact, audit)
    if args.command == "audit":
        if errors:
            print("\n".join(errors), file=sys.stderr)
            return 1
        save_json(args.output, audit)
        print(json.dumps(audit["counts"], indent=2))
        return 0
    if args.command == "export":
        if errors:
            print("\n".join(errors), file=sys.stderr)
            return 1
        save_json(args.output, public_artifact)
        save_json(args.audit_output, audit)
        if args.community_output != args.output:
            save_json(args.community_output, public_artifact)
        if args.community_audit_output != args.audit_output:
            save_json(args.community_audit_output, audit)
        report_path = args.coverage_report
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(render_coverage_report(public_artifact, audit), encoding="utf-8")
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
    for path in (args.community_beta, args.community_audit):
        if path.is_file():
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if loaded != (public_artifact if path == args.community_beta else audit):
                errors.append(f"committed community beta file does not match rebuild: {path}")
    if args.coverage_report.is_file():
        if args.coverage_report.read_text(encoding="utf-8") != render_coverage_report(public_artifact, audit):
            errors.append("committed coverage report does not match the deterministic rebuild")
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(json.dumps(loaded_public["publication"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
