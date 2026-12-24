"""Read-only retrieval contract for the existing consolidated research trails."""

from __future__ import annotations

import threading
from collections.abc import Callable, Mapping
from typing import Any

from bhf_agent.presentation.references import standard_reference_spans
from framework.canonical_library.scripture import scripture_reference_overlaps

from . import naked_bible as naked_bible_service
from .naked_bible import public_observations
from .naked_bible_editorial_preview import (
    build_observation_record,
    load_preview_snapshot,
    load_trails_only,
    trail_caveats,
)


SCHEMA_VERSION = "1.0"
SOURCE_ID = "naked_bible_podcast"
SOURCE_LABEL = "Naked Bible Podcast"
_UNRESOLVED_REASON = "source_observation_unavailable"
_NOT_AVAILABLE_REASON = "source_observation_not_available_in_projection"


class ResearchTrailError(ValueError):
    """A malformed trail query or continuation request."""


class ResearchTrailService:
    """Project existing trail records without copying or changing scholarship."""

    def __init__(
        self,
        *,
        editorial_preview_enabled: bool = False,
        snapshot_provider: Callable[[], Mapping[str, Any]] | None = None,
        public_observation_provider: Callable[[], list[dict[str, Any]]] | None = None,
    ) -> None:
        self.editorial_preview_enabled = editorial_preview_enabled
        self._snapshot_provider = snapshot_provider or load_preview_snapshot
        self._public_observation_provider = public_observation_provider or public_observations
        self._lock = threading.RLock()
        self._summary_cache: tuple[Any, list[dict[str, Any]], dict[str, dict[str, Any]]] | None = None
        self._public_ids_lock = threading.RLock()
        self._public_ids_cache: tuple[Any, set[str]] | None = None
        self._public_snapshot_lock = threading.RLock()
        self._public_snapshot_cache: tuple[Any, dict[str, Any]] | None = None

    def availability(self, *, preview: bool = False) -> dict[str, Any]:
        if preview and not self.editorial_preview_enabled:
            return {"available": False, "count": 0, "preview_only": False}
        snapshot = self._snapshot(preview=preview)
        if preview:
            trails = list(snapshot.get("trails") or [])
            return {"available": bool(trails), "count": len(trails), "preview_only": True}
        public = self._public_trails(snapshot)
        return {"available": bool(public), "count": len(public), "preview_only": False}

    def list_trails(
        self,
        *,
        query: str = "",
        book: str = "",
        chapter: int | None = None,
        verse_start: int | None = None,
        verse_end: int | None = None,
        selected_verses: str | tuple[int, ...] | list[int] = (),
        reference: str = "",
        connection_type: str = "",
        preview: bool = False,
        limit: int = 50,
    ) -> dict[str, Any]:
        self._validate_preview(preview)
        selected = _parse_selected_verses(selected_verses)
        if bool(str(book or "").strip()) != bool(chapter):
            raise ResearchTrailError("passage filters require a book and chapter together")
        if (selected or verse_start or verse_end) and (not book or not chapter):
            raise ResearchTrailError("passage filters require a book and chapter")
        if verse_end is not None and verse_start is not None and verse_end < verse_start:
            raise ResearchTrailError("verse_end must not precede verse_start")
        if selected and verse_start and any(verse < int(verse_start) for verse in selected):
            raise ResearchTrailError("selected verses must fall inside the selected range")
        if selected and verse_end and any(verse > int(verse_end) for verse in selected):
            raise ResearchTrailError("selected verses must fall inside the selected range")
        try:
            bounded_limit = max(1, min(int(limit), 100))
        except (TypeError, ValueError) as exc:
            raise ResearchTrailError("limit must be a positive integer") from exc
        snapshot = self._snapshot(preview=preview)
        summaries, _ = self._summaries(snapshot, preview=preview)
        query_text = str(query or "").strip().casefold()
        reference_text = str(reference or "").strip()
        base_spans = _query_spans(book, chapter, verse_start, verse_end, reference_text)
        selected_spans = _selected_spans(book, chapter, selected)
        connection = str(connection_type or "").strip().casefold()
        matches: list[dict[str, Any]] = []
        for summary in summaries:
            if not _summary_matches(
                summary,
                query_text=query_text,
                connection_type=connection,
                base_spans=base_spans,
                selected_spans=selected_spans,
            ):
                continue
            matches.append(_copy_list_summary(summary))
        matches.sort(key=lambda item: item["trail_id"])
        page = matches[:bounded_limit]
        return {
            "schema_version": SCHEMA_VERSION,
            "query": {
                "text": str(query or "").strip(),
                "book": str(book or "").strip(),
                "chapter": int(chapter) if chapter else None,
                "verse_start": int(verse_start) if verse_start else None,
                "verse_end": int(verse_end) if verse_end else None,
                "selected_verses": list(selected),
                "reference": reference_text,
                "connection_type": str(connection_type or "").strip(),
                "draft_only": bool(preview),
            },
            "completeness": "complete",
            "available": bool(page),
            "total": len(matches),
            "returned_count": len(page),
            "has_more": len(matches) > len(page),
            "trails": page,
        }

    def trail_detail(self, trail_id: str, *, preview: bool = False) -> dict[str, Any] | None:
        self._validate_preview(preview)
        normalized = str(trail_id or "").strip()
        if not normalized:
            return None
        snapshot = self._snapshot(preview=preview)
        trail = self._resolve_trail(snapshot, normalized, preview=preview)
        if trail is None:
            return None
        summaries, by_id = self._summaries(snapshot, preview=preview)
        summary = by_id.get(normalized)
        if summary is None:
            return None
        anchors = trail.get("anchors") if isinstance(trail.get("anchors"), Mapping) else {}
        return {
            "schema_version": SCHEMA_VERSION,
            "source_id": SOURCE_ID,
            "source_label": SOURCE_LABEL,
            "trail_id": normalized,
            "title": summary["title"],
            "description": summary["description"],
            "status": summary["status"],
            "review_status": summary["review_status"],
            "connection_type": summary["connection_type"],
            "facets": list(summary["facets"]),
            "scripture_references": list(summary["scripture_references"]),
            "step_count": summary["step_count"],
            "available_step_count": summary["available_step_count"],
            "unavailable_step_count": summary["unavailable_step_count"],
            "draft_only": summary["draft_only"],
            "preview": bool(preview),
            **({"publication_status": summary["publication_status"]} if summary.get("publication_status") else {}),
            **({"public_beta": True} if summary.get("public_beta") else {}),
            **({"community_beta": True} if summary.get("community_beta") else {}),
            **({"review_label": summary["review_label"]} if summary.get("review_label") else {}),
            **({"beta_disclosure": summary["beta_disclosure"]} if summary.get("beta_disclosure") else {}),
            "caveats": trail_caveats(trail),
            "deferred_steps": [dict(item) for item in trail.get("deferred_steps") or [] if isinstance(item, Mapping)],
            "anchors": [
                {"reference": reference, "observation_ids": list(ids or [])}
                for reference, ids in sorted(anchors.items(), key=lambda entry: str(entry[0]))
            ],
            "steps": [dict(step) for step in summary["steps"]],
            "coverage": {
                "status": "complete" if summary["unavailable_step_count"] == 0 else "partial",
                "unavailable_step_count": summary["unavailable_step_count"],
            },
        }

    def trail_step(self, trail_id: str, order: int, *, preview: bool = False) -> dict[str, Any] | None:
        self._validate_preview(preview)
        normalized = str(trail_id or "").strip()
        try:
            requested_order = int(order)
        except (TypeError, ValueError) as exc:
            raise ResearchTrailError("step order must be a positive integer") from exc
        if not normalized or requested_order < 1:
            return None
        snapshot = self._snapshot(preview=preview)
        trail = self._resolve_trail(snapshot, normalized, preview=preview)
        if trail is None:
            return None
        steps = _ordered_steps(trail)
        match = next(((index, step) for index, step in enumerate(steps) if _step_order(step, index) == requested_order), None)
        if match is None:
            return None
        index, step = match
        summary_step = self._summaries(snapshot, preview=preview)[1].get(normalized, {}).get("steps", [])[index]
        resolved, unavailable_reason = self._resolve_observation(
            snapshot, str(step.get("observation_id") or ""), preview=preview,
        )
        trail_status = str(trail.get("status") or "draft")
        recorded_step_count = trail.get("recorded_step_count")
        try:
            total_steps = int(recorded_step_count) if recorded_step_count else len(steps)
        except (TypeError, ValueError):
            total_steps = len(steps)
        return {
            "schema_version": SCHEMA_VERSION,
            "source_id": SOURCE_ID,
            "source_label": SOURCE_LABEL,
            "trail_id": normalized,
            "trail_title": trail.get("title") or normalized,
            "trail_status": trail_status,
            "review_status": str(trail.get("review_status") or trail_status or "draft"),
            "publication_status": str(trail.get("publication_status") or ""),
            "draft_only": bool(preview and trail_status.casefold() == "draft"),
            "preview": bool(preview),
            **({"public_beta": True} if trail_status.casefold() in {"public_beta", "community_beta"} else {}),
            **({"community_beta": True} if trail_status.casefold() == "community_beta" else {}),
            **({"review_label": trail.get("review_label")} if trail.get("review_label") else {}),
            **({"beta_disclosure": trail.get("beta_disclosure")} if trail.get("beta_disclosure") else {}),
            "step_count": total_steps,
            "step": {
                "order": requested_order,
                "observation_id": str(step.get("observation_id") or ""),
                "source_id": SOURCE_ID,
                "record_identity": (
                    f"{SOURCE_ID}|{step.get('observation_id')}"
                    if step.get("observation_id") else ""
                ),
                "episode_number": step.get("episode_number"),
                "source": step.get("source"),
                "linking_rationale": step.get("linking_rationale") or "",
                "relationship_type": step.get("relationship_type") or "",
                "step_status": "available" if resolved is not None else "unavailable",
                **({"unavailable_reason": unavailable_reason} if resolved is None else {}),
                "publication_status": step.get("publication_status") or (resolved or {}).get("publication_status"),
                "community_review": bool(step.get("community_review") or (resolved or {}).get("community_review")),
                "review_label": step.get("review_label") or (resolved or {}).get("review_label") or (summary_step or {}).get("review_label"),
                "placeholder": bool(step.get("placeholder") or (resolved or {}).get("placeholder")),
                "observation": resolved,
            },
            "step_detail": summary_step,
        }

    def _snapshot(self, *, preview: bool = False) -> Mapping[str, Any]:
        if self._snapshot_provider is not load_preview_snapshot:
            snapshot = self._snapshot_provider()
            if not isinstance(snapshot, Mapping):
                raise ResearchTrailError("research trail snapshot is unavailable")
            return snapshot
        if preview:
            return load_preview_snapshot()
        trails = naked_bible_service.public_trails()
        signature = ("public", naked_bible_service.public_beta_signature(), tuple(sorted(self._public_ids())))
        with self._public_snapshot_lock:
            if self._public_snapshot_cache and self._public_snapshot_cache[0] == signature:
                return self._public_snapshot_cache[1]
        public_records = self._public_observation_records()
        catalogue = naked_bible_service.load_archive()
        snapshot = {
            "archive": {"observations": list(public_records.values())},
            "episodes": {item.get("id"): item for item in catalogue.get("episodes", []) if item.get("id")},
            "trails": trails,
            "verification_tasks": {},
            "signature": signature,
        }
        with self._public_snapshot_lock:
            self._public_snapshot_cache = (signature, snapshot)
        return snapshot

    def _validate_preview(self, preview: bool) -> None:
        if preview and not self.editorial_preview_enabled:
            raise ResearchTrailError("local editorial preview is unavailable")

    def _public_observation_records(self) -> dict[str, dict[str, Any]]:
        records = self._public_observation_provider() or []
        return {str(record.get("id")): dict(record) for record in records if record.get("id")}

    def _public_ids(self) -> set[str]:
        if self._public_observation_provider is naked_bible_service.public_observations:
            signature: Any = naked_bible_service.public_beta_signature()
            with self._public_ids_lock:
                cached = self._public_ids_cache
            if cached is not None and cached[0] == signature:
                return set(cached[1])
            ids = set(self._public_observation_records())
            with self._public_ids_lock:
                self._public_ids_cache = (signature, set(ids))
            return ids
        return set(self._public_observation_records())

    def _public_trails(self, snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
        public_ids = self._public_ids()
        return [
            trail for trail in snapshot.get("trails") or []
            if _trail_is_public(trail, public_ids)
        ]

    def _resolve_trail(self, snapshot: Mapping[str, Any], trail_id: str, *, preview: bool) -> dict[str, Any] | None:
        trails = list(snapshot.get("trails") or []) if preview else self._public_trails(snapshot)
        return next((trail for trail in trails if str(trail.get("trail_id") or "") == trail_id), None)

    def _resolve_observation(
        self, snapshot: Mapping[str, Any], observation_id: str, *, preview: bool,
    ) -> tuple[dict[str, Any] | None, str]:
        if not observation_id:
            return None, _UNRESOLVED_REASON
        if not preview:
            public = self._public_observation_records().get(observation_id)
            if public is None:
                return None, _NOT_AVAILABLE_REASON
            return _public_source_record(public), ""
        archive = snapshot.get("archive") or {}
        observations = {
            str(observation.get("id")): observation
            for observation in archive.get("observations") or []
            if observation.get("id")
        }
        observation = observations.get(observation_id)
        if observation is None:
            return None, _UNRESOLVED_REASON
        if observation.get("review_status") != "draft":
            return None, _NOT_AVAILABLE_REASON
        record = build_observation_record(snapshot, observation)
        if record is None:
            return None, _UNRESOLVED_REASON
        return record, ""

    def _summaries(
        self, snapshot: Mapping[str, Any], *, preview: bool,
    ) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
        cache_key = (
            snapshot.get("signature"),
            id(snapshot) if snapshot.get("signature") is None else None,
            bool(preview),
            tuple(sorted(self._public_ids())) if not preview else None,
        )
        with self._lock:
            if self._summary_cache and self._summary_cache[0] == cache_key:
                return self._summary_cache[1], self._summary_cache[2]
        trails = list(snapshot.get("trails") or []) if preview else self._public_trails(snapshot)
        archive = snapshot.get("archive") or {}
        archive_observations = {
            str(observation.get("id")): observation
            for observation in archive.get("observations") or []
            if observation.get("id")
        }
        public_ids = self._public_ids() if not preview else set()
        summaries: list[dict[str, Any]] = []
        for trail in trails:
            trail_id = str(trail.get("trail_id") or "").strip()
            if not trail_id:
                continue
            steps = []
            available_count = 0
            for index, step in enumerate(_ordered_steps(trail)):
                observation_id = str(step.get("observation_id") or "")
                observation = archive_observations.get(observation_id)
                if preview:
                    is_available = observation is not None and observation.get("review_status") == "draft"
                else:
                    is_available = observation_id in public_ids
                if is_available:
                    available_count += 1
                step_observation = observation or {}
                community_review = bool(
                    step_observation.get("community_review")
                    or step_observation.get("publication_status") == "community_review"
                    or step.get("community_review")
                )
                steps.append({
                    "order": _step_order(step, index),
                    "observation_id": observation_id,
                    "source_id": SOURCE_ID,
                    "record_identity": f"{SOURCE_ID}|{observation_id}" if observation_id else "",
                    "episode_number": step.get("episode_number"),
                    "source": step.get("source"),
                    "linking_rationale": step.get("linking_rationale") or "",
                    "relationship_type": step.get("relationship_type") or "",
                    "step_status": "available" if is_available else "unavailable",
                    **({"unavailable_reason": _UNRESOLVED_REASON if observation is None else _NOT_AVAILABLE_REASON} if not is_available else {}),
                    "observation_title": _observation_title(observation, snapshot, observation_id),
                    "publication_status": step.get("publication_status") or step_observation.get("publication_status"),
                    "community_review": community_review,
                    "review_label": step.get("review_label") or step_observation.get("review_label") or (
                        "Community review step · AI-assisted · not formally reviewed scholarship"
                        if community_review
                        else "Public beta step · AI-assisted · not formally reviewed scholarship"
                    ),
                    "placeholder": bool(step.get("placeholder") or step_observation.get("placeholder")),
                })
            anchors = trail.get("anchors") if isinstance(trail.get("anchors"), Mapping) else {}
            references = sorted({str(reference).strip() for reference in anchors if str(reference).strip()})
            status = str(trail.get("status") or "draft")
            recorded_step_count = trail.get("recorded_step_count")
            try:
                total_steps = int(recorded_step_count) if recorded_step_count else len(steps)
            except (TypeError, ValueError):
                total_steps = len(steps)
            summary = {
                "schema_version": SCHEMA_VERSION,
                "source_id": SOURCE_ID,
                "source_label": SOURCE_LABEL,
                "trail_id": trail_id,
                "title": str(trail.get("title") or trail_id),
                "description": str(trail.get("description") or ""),
                "status": status,
                "review_status": str(trail.get("review_status") or status or "draft"),
                "connection_type": str(trail.get("connection_type") or ""),
                "facets": [str(value) for value in trail.get("facets") or []],
                "scripture_references": references,
                "step_count": total_steps,
                "available_step_count": available_count,
                "unavailable_step_count": max(0, total_steps - available_count),
                "draft_only": bool(preview and status.casefold() == "draft"),
                "preview": bool(preview),
                "steps": steps,
            }
            if trail.get("publication_status"):
                summary["publication_status"] = str(trail.get("publication_status"))
            if status.casefold() in {"public_beta", "community_beta"}:
                summary["public_beta"] = True
                summary["community_beta"] = True
            if trail.get("review_label"):
                summary["review_label"] = str(trail.get("review_label"))
            if trail.get("beta_disclosure"):
                summary["beta_disclosure"] = str(trail.get("beta_disclosure"))
            summaries.append(summary)
        summaries.sort(key=lambda item: item["trail_id"])
        by_id = {item["trail_id"]: item for item in summaries}
        with self._lock:
            self._summary_cache = (cache_key, summaries, by_id)
        return summaries, by_id


def _copy_summary(summary: Mapping[str, Any]) -> dict[str, Any]:
    return {
        **summary,
        "facets": list(summary.get("facets") or []),
        "scripture_references": list(summary.get("scripture_references") or []),
        "steps": [dict(step) for step in summary.get("steps") or []],
    }


def _copy_list_summary(summary: Mapping[str, Any]) -> dict[str, Any]:
    """Keep browse responses to lightweight summaries, without per-step records."""
    return {
        key: value
        for key, value in _copy_summary(summary).items()
        if key != "steps"
    }


def _public_source_record(record: Mapping[str, Any]) -> dict[str, Any]:
    """Project one reviewed public observation using the existing public fields."""
    return {
        key: value for key, value in record.items()
        if key not in {"draft_research_trails", "preview_title", "preview_collection",
                       "preview_collection_title", "preview_summary", "private_review_notes"}
    } | {"editorial_preview": False}


def _trail_is_public(trail: Mapping[str, Any], public_observation_ids: set[str]) -> bool:
    status = str(trail.get("status") or "").strip().casefold()
    if status not in {"published", "public_beta", "community_beta"}:
        return False
    if status in {"public_beta", "community_beta"} and (
        str(trail.get("publication_status") or "").strip().casefold() not in {"public_beta", "community_beta"}
        or str(trail.get("review_status") or "").strip().casefold() != "draft"
    ):
        return False
    steps = _ordered_steps(trail)
    if not steps:
        return False
    return all(str(step.get("observation_id") or "") in public_observation_ids for step in steps)


def _ordered_steps(trail: Mapping[str, Any]) -> list[dict[str, Any]]:
    indexed = [(index, step) for index, step in enumerate(trail.get("steps") or []) if isinstance(step, Mapping)]
    indexed.sort(key=lambda entry: (_coerce_order(entry[1].get("order"), entry[0] + 1), entry[0]))
    return [dict(step) for _index, step in indexed]


def _coerce_order(value: Any, fallback: int) -> int:
    try:
        order = int(value)
    except (TypeError, ValueError):
        return fallback
    return order if order > 0 else fallback


def _step_order(step: Mapping[str, Any], index: int) -> int:
    return _coerce_order(step.get("order"), index + 1)


def _observation_title(
    observation: Mapping[str, Any] | None, snapshot: Mapping[str, Any], observation_id: str,
) -> str:
    if observation is None:
        return observation_id or "Unavailable source observation"
    if observation.get("preview_title"):
        return str(observation.get("preview_title"))
    episode = snapshot.get("episodes", {}).get(observation.get("episode_id"))
    if not episode and isinstance(observation.get("episode"), Mapping):
        episode = observation.get("episode")
    if episode and episode.get("title"):
        return str(episode.get("title"))
    if observation.get("research_domain"):
        return str(observation.get("research_domain"))
    return observation_id or "Research observation"


def _parse_selected_verses(value: Any) -> tuple[int, ...]:
    if isinstance(value, str):
        values = value.split(",") if value.strip() else []
    elif isinstance(value, (list, tuple)):
        values = value
    else:
        values = []
    try:
        result = tuple(sorted({int(item) for item in values if str(item).strip()}))
    except (TypeError, ValueError) as exc:
        raise ResearchTrailError("selected verses must be positive integers") from exc
    if any(item < 1 for item in result) or len(result) > 200:
        raise ResearchTrailError("selected verses must be positive integers")
    return result


def _query_spans(
    book: str, chapter: int | None, verse_start: int | None, verse_end: int | None, reference: str,
) -> tuple[Any, ...]:
    texts: list[str] = []
    if reference:
        texts.append(reference)
    if book and chapter:
        base = f"{str(book).strip()} {int(chapter)}"
        if verse_start:
            end = verse_end or verse_start
            texts.append(f"{base}:{int(verse_start)}" if end == verse_start else f"{base}:{int(verse_start)}-{int(end)}")
        else:
            texts.append(base)
    spans: list[Any] = []
    for text in texts:
        try:
            spans.extend(standard_reference_spans(text))
        except (TypeError, ValueError):
            continue
    return tuple(spans)


def _selected_spans(book: str, chapter: int | None, selected: tuple[int, ...]) -> tuple[Any, ...]:
    if not selected or not book or not chapter:
        return ()
    base = f"{str(book).strip()} {int(chapter)}"
    spans: list[Any] = []
    for verse in selected:
        try:
            spans.extend(standard_reference_spans(f"{base}:{verse}"))
        except (TypeError, ValueError):
            continue
    return tuple(spans)


def _summary_matches(
    summary: Mapping[str, Any],
    *,
    query_text: str,
    connection_type: str,
    base_spans: tuple[Any, ...],
    selected_spans: tuple[Any, ...],
) -> bool:
    if connection_type and str(summary.get("connection_type") or "").casefold() != connection_type:
        return False
    if query_text:
        searchable = " ".join([
            str(summary.get("title") or ""),
            str(summary.get("description") or ""),
            str(summary.get("connection_type") or ""),
            " ".join(str(value) for value in summary.get("facets") or []),
            " ".join(
                f"{step.get('relationship_type') or ''} {step.get('linking_rationale') or ''}"
                for step in summary.get("steps") or []
            ),
        ]).casefold()
        if query_text not in searchable:
            return False
    if base_spans or selected_spans:
        anchor_spans = []
        for reference in summary.get("scripture_references") or []:
            try:
                anchor_spans.extend(standard_reference_spans(str(reference)))
            except (TypeError, ValueError):
                continue
        if not anchor_spans:
            return False
        if selected_spans:
            if not any(
                scripture_reference_overlaps(query_span, anchor_span)
                for query_span in selected_spans
                for anchor_span in anchor_spans
            ):
                return False
        if base_spans:
            if not any(
                scripture_reference_overlaps(query_span, anchor_span)
                for query_span in base_spans
                for anchor_span in anchor_spans
            ):
                return False
    return True


__all__ = [
    "ResearchTrailError",
    "ResearchTrailService",
    "SCHEMA_VERSION",
    "SOURCE_ID",
    "SOURCE_LABEL",
]
