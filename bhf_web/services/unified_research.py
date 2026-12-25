"""Read-only aggregation over the existing PLAISIO research adapters."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import threading
from copy import deepcopy
from collections import Counter
from collections.abc import Mapping
from typing import Any

from bhf_agent.archaeology_service import ArchaeologyService
from bhf_agent.presentation.references import standard_reference_spans
from framework.canonical_library.scripture import scripture_reference_overlaps

from ..map_service import get_biblical_place_markers, get_map_routes
from .naked_bible import passage_observations as public_passage_observations
from .naked_bible import public_observations
from .naked_bible_editorial_preview import (
    COLLECTIONS,
    collection_observations,
    passage_observations as preview_passage_observations,
    preview_observations,
)
from .narrative_explorer import NarrativeExplorerService


PUBLIC_COLLECTIONS = {"community_review": "Community Review"}
ALL_COLLECTION_SCOPES = set(COLLECTIONS) | set(PUBLIC_COLLECTIONS)


SUBJECTS: tuple[tuple[str, str], ...] = (
    ("biblical_narrative", "Biblical Narrative"),
    ("archaeology_ancient_history", "Archaeology & Ancient History"),
    ("biblical_geography", "Biblical Geography"),
    ("divine_council_cosmic_geography", "Divine Council & Cosmic Geography"),
    ("themes_biblical_connections", "Themes & Biblical Connections"),
    ("people_events_relationships", "People, Events & Relationships"),
    ("language_text", "Language & Text"),
)
SUBJECT_LABELS = dict(SUBJECTS)
SOURCE_LABELS = {
    "canonical_knowledge_library": "Canonical Knowledge Library",
    "archaeology": "Archaeology collection",
    "biblical_geography": "Biblical Geography",
    "naked_bible_podcast": "Naked Bible Podcast",
}
_SECTION_TO_SUBJECT = {subject_id: subject_id for subject_id, _label in SUBJECTS}
_LANGUAGE_TYPES = {"language_observation", "textual_observation", "textual_witness", "translation_observation"}
_PASSAGE_SOURCES = {
    "ckl": "canonical_knowledge_library",
    "archaeology": "archaeology",
    "maps": "biblical_geography",
}


class UnifiedResearchError(ValueError):
    """A malformed or incompatible library query."""


class UnifiedResearchService:
    """Compose source-owned records without copying them into a new store."""

    def __init__(
        self,
        *,
        narrative_service: NarrativeExplorerService,
        study_db_path: str,
        editorial_preview_enabled: bool = False,
    ) -> None:
        self.narrative_service = narrative_service
        self.study_db_path = study_db_path
        self.editorial_preview_enabled = editorial_preview_enabled
        self._catalogue_lock = threading.RLock()
        self._canonical_catalogue_cache: tuple[Any, list[dict[str, Any]]] | None = None
        self._canonical_record_ids: set[int] = set()
        self._canonical_search_cache: dict[int, str] = {}
        self._canonical_reference_cache: dict[int, tuple[Any, ...]] = {}

    def search(
        self,
        *,
        scope: str = "all",
        book: str = "",
        chapter: int | None = None,
        verse_start: int | None = None,
        verse_end: int | None = None,
        selected_verses: str | tuple[int, ...] | list[int] = (),
        reference: str = "",
        query: str = "",
        subject: str = "",
        source: str = "",
        evidence_classification: str = "",
        collection: str = "",
        preview: bool = False,
        cursor: str = "",
        limit: int = 20,
    ) -> dict[str, Any]:
        scope = str(scope or "all").strip().casefold()
        if scope not in {"all", "passage", "general_research", "hermeneutical_principles", "community_review"}:
            raise UnifiedResearchError("unsupported research scope")
        if preview and not self.editorial_preview_enabled:
            raise UnifiedResearchError("local editorial preview is unavailable")
        if scope == "passage" and (not book or not chapter):
            raise UnifiedResearchError("passage scope requires a book and chapter")
        try:
            bounded_limit = max(1, min(int(limit), 50))
        except (TypeError, ValueError) as exc:
            raise UnifiedResearchError("limit must be a positive integer") from exc

        selected = _parse_selected_verses(selected_verses)
        if selected and verse_start and any(verse < int(verse_start) for verse in selected):
            raise UnifiedResearchError("selected verses must fall inside the selected range")
        if selected and verse_end and any(verse > int(verse_end) for verse in selected):
            raise UnifiedResearchError("selected verses must fall inside the selected range")
        search_text = str(query or "").strip()
        reference_text = str(reference or "").strip()
        normalized = {
            "scope": scope,
            "book": _canonical_book(book),
            "chapter": int(chapter) if chapter else None,
            "verse_start": int(verse_start) if verse_start else None,
            "verse_end": int(verse_end) if verse_end else None,
            "selected_verses": selected,
            "reference": reference_text,
            "query": search_text,
            "subject": str(subject or "").strip(),
            "source": str(source or "").strip(),
            "evidence_classification": str(evidence_classification or "").strip(),
            "collection": str(collection or "").strip(),
            "preview": bool(preview),
        }
        offset = _decode_cursor(cursor, normalized)
        source_results: dict[str, dict[str, Any]] = {}
        records: list[dict[str, Any]] = []
        selected_spans = _selected_verse_spans(normalized) if selected else ()

        if scope in COLLECTIONS and scope not in PUBLIC_COLLECTIONS and not preview:
            source_results["naked_bible_podcast"] = _source_result(
                "naked_bible_podcast", [], complete=False, unavailable=True,
                reason="local_editorial_preview_required",
            )
        elif scope == "passage":
            try:
                projection = self.narrative_service.build(
                    normalized["book"],
                    normalized["chapter"],
                    verse_start=normalized["verse_start"],
                    verse_end=normalized["verse_end"],
                )
            except Exception as exc:  # noqa: BLE001 - Naked Bible remains queryable if NE is unavailable
                projection = {}
                for source_id in ("canonical_knowledge_library", "archaeology", "biblical_geography"):
                    source_results[source_id] = _source_result(
                        source_id, [], complete=False, failed=True, reason=type(exc).__name__
                    )
            archaeology_needs_continuation = True
            for coverage in projection.get("coverage", []):
                source_id = _PASSAGE_SOURCES.get(str(coverage.get("domain") or ""))
                if not source_id:
                    continue
                if source_id == "archaeology":
                    coverage_status = coverage.get("query_status")
                    domain_records = [
                        _from_narrative_item(item, source_id)
                        for item in projection.get("items", [])
                        if str(item.get("domain") or "") == coverage.get("domain")
                    ]
                    domain_records = [
                        item for item in domain_records
                        if _matches_selected_verses(item, normalized, selected_spans=selected_spans)
                    ]
                    if coverage_status == "complete":
                        archaeology_needs_continuation = False
                        source_results[source_id] = _source_result(
                            source_id,
                            domain_records,
                            complete=True,
                            reported_total=coverage.get("query_returned_count"),
                        )
                        records.extend(domain_records)
                    else:
                        archaeology_needs_continuation = True
                    continue
                domain_records = [
                    _from_narrative_item(item, source_id)
                    for item in projection.get("items", [])
                    if str(item.get("domain") or "") == coverage.get("domain")
                ]
                domain_records = [
                    item for item in domain_records
                    if _matches_selected_verses(item, normalized, selected_spans=selected_spans)
                ]
                source_results[source_id] = _source_result(
                    source_id,
                    domain_records,
                    complete=coverage.get("query_status") == "complete",
                    unavailable=coverage.get("query_status") == "not_run",
                    failed=coverage.get("query_status") == "failed",
                    reason=coverage.get("reason_code"),
                    reported_total=coverage.get("query_returned_count"),
                )
                records.extend(domain_records)
            if archaeology_needs_continuation:
                archaeology_rows: list[dict[str, Any]] = []
                try:
                    archaeology_service = ArchaeologyService(self.study_db_path)
                    source_offset = 0
                    total_match_count = 0
                    source_has_more = False
                    while True:
                        passage_page = archaeology_service.for_passage(
                            book=normalized["book"],
                            chapter=normalized["chapter"],
                            verse_start=normalized["verse_start"],
                            verse_end=normalized["verse_end"],
                            limit=100,
                            offset=source_offset,
                        )
                        raw_page = list(passage_page.get("archaeological_items") or [])
                        archaeology_rows.extend(_from_archaeology(item) for item in raw_page)
                        total_match_count = int(passage_page.get("total_match_count") or 0)
                        source_has_more = bool(passage_page.get("has_more"))
                        if not source_has_more or not raw_page:
                            break
                        source_offset += len(raw_page)
                    archaeology_rows = [
                        item for item in archaeology_rows
                        if _matches_selected_verses(item, normalized, selected_spans=selected_spans)
                    ]
                    source_results["archaeology"] = _source_result(
                        "archaeology", archaeology_rows, complete=not source_has_more,
                        reported_total=total_match_count,
                    )
                    records.extend(archaeology_rows)
                except Exception as exc:  # noqa: BLE001 - retain other passage adapters when archaeology fails
                    source_results["archaeology"] = _source_result(
                        "archaeology", archaeology_rows, complete=False, failed=True, reason=type(exc).__name__
                    )
                    records.extend(archaeology_rows)
            try:
                bible_records = public_passage_observations(
                    _passage_reference(normalized),
                    tuple(selected),
                )
                bible_rows = [_from_naked_bible(item, editorial=False) for item in bible_records]
                source_results["naked_bible_podcast"] = _source_result("naked_bible_podcast", bible_rows, complete=True)
                records.extend(bible_rows)
            except Exception as exc:  # noqa: BLE001 - preserve other passage sources
                source_results["naked_bible_podcast"] = _source_result(
                    "naked_bible_podcast", [], complete=False, failed=True, reason=type(exc).__name__
                )
        else:
            try:
                library = self.narrative_service.canonical_library_provider()
                ckl_records = self._canonical_records(library)
                source_results["canonical_knowledge_library"] = _source_result(
                    "canonical_knowledge_library", ckl_records, complete=True
                )
                records.extend(ckl_records)
            except Exception as exc:  # noqa: BLE001 - retain results from the other adapters
                source_results["canonical_knowledge_library"] = _source_result(
                    "canonical_knowledge_library", [], complete=False, failed=True, reason=type(exc).__name__
                )

            try:
                archaeology_rows: list[dict[str, Any]] = []
                archaeology_service = ArchaeologyService(self.study_db_path)
                archaeology_total = archaeology_service.catalog_count()
                for source_offset in range(0, archaeology_total, 100):
                    archaeology_rows.extend(
                        _from_archaeology(item)
                        for item in archaeology_service.search(limit=100, offset=source_offset, include_media=False)
                    )
                source_results["archaeology"] = _source_result(
                    "archaeology", archaeology_rows, complete=len(archaeology_rows) == archaeology_total,
                    reported_total=archaeology_total,
                )
                records.extend(archaeology_rows)
            except Exception as exc:  # noqa: BLE001 - source availability is reported below
                source_results["archaeology"] = _source_result(
                    "archaeology", archaeology_rows, complete=False, failed=True, reason=type(exc).__name__
                )
                records.extend(archaeology_rows)

            try:
                map_rows = [
                    *[_from_map(item, "place") for item in get_biblical_place_markers(path=self.study_db_path)],
                    *[_from_map(item, "route") for item in get_map_routes(path=self.study_db_path)],
                ]
                source_results["biblical_geography"] = _source_result(
                    "biblical_geography", map_rows, complete=True
                )
                records.extend(map_rows)
            except Exception as exc:  # noqa: BLE001 - one database adapter must not hide other sources
                source_results["biblical_geography"] = _source_result(
                    "biblical_geography", [], complete=False, failed=True, reason=type(exc).__name__
                )

            try:
                bible_rows = [_from_naked_bible(item, editorial=False) for item in public_observations()]
                source_results["naked_bible_podcast"] = _source_result(
                    "naked_bible_podcast", bible_rows, complete=True
                )
                records.extend(bible_rows)
            except Exception as exc:  # noqa: BLE001 - catalogue errors remain source-local
                source_results["naked_bible_podcast"] = _source_result(
                    "naked_bible_podcast", [], complete=False, failed=True, reason=type(exc).__name__
                )

        if scope in COLLECTIONS and scope not in PUBLIC_COLLECTIONS and not preview:
            records = []
            source_results = {
                "naked_bible_podcast": _source_result(
                    "naked_bible_podcast", [], complete=False, unavailable=True,
                    reason="local_editorial_preview_required",
                )
            }

        if preview:
            try:
                if scope == "passage":
                    drafts = preview_passage_observations(
                        normalized["book"], normalized["chapter"],
                        normalized["verse_start"], normalized["verse_end"], tuple(selected),
                    )
                elif scope in COLLECTIONS:
                    drafts = collection_observations(scope)
                elif collection in COLLECTIONS:
                    drafts = collection_observations(collection)
                else:
                    drafts = preview_observations()
                draft_rows = [_from_naked_bible(item, editorial=True) for item in drafts]
                existing_bible_rows = [record for record in records if record.get("source_id") == "naked_bible_podcast"]
                combined_bible_rows = [*existing_bible_rows, *draft_rows]
                source_results["naked_bible_podcast"] = _source_result(
                    "naked_bible_podcast", combined_bible_rows, complete=True, draft_only=True
                )
                records.extend(draft_rows)
            except Exception as exc:  # noqa: BLE001 - draft errors never make public records
                source_results["naked_bible_podcast"] = _source_result(
                    "naked_bible_podcast", [], complete=False, failed=True, reason=type(exc).__name__, draft_only=True
                )

        records = _deduplicate(records)
        if scope == "community_review" or collection == "community_review":
            records = [record for record in records if record.get("community_review") is True]
        elif scope in COLLECTIONS:
            records = [
                record for record in records
                if record.get("collection") == scope
                or (scope == "general_research" and record.get("collection") == "general_research")
            ]
        elif collection in COLLECTIONS:
            records = [record for record in records if record.get("collection") == collection]

        query_spans = _filter_reference_spans(search_text) if search_text else ()
        reference_spans = _filter_reference_spans(reference_text) if reference_text else ()
        base_matches = []
        for record in records:
            record_spans = (
                self._record_reference_spans(record)
                if (reference_spans or query_spans)
                else ()
            )
            if not _matches_reference_filter(
                record, reference_text, reference_spans=reference_spans, record_spans=record_spans,
            ):
                continue
            if not _matches_text(
                record, search_text, query_spans=query_spans,
                record_spans=record_spans, searchable_lookup=self._searchable_text,
            ):
                continue
            base_matches.append(record)
        facets = _facets(base_matches)
        matches = [
            record for record in base_matches
            if (not subject or subject in record["subject_ids"])
            and (not source or source == record["source_id"])
            and (not evidence_classification
                 or _normalize_filter(record.get("evidence_classification")) == _normalize_filter(evidence_classification))
        ]
        matches.sort(key=lambda item: item["record_identity"])
        matched_by_source = Counter(record["source_id"] for record in matches)
        for source_id, source_record in source_results.items():
            source_record["known_matching_records"] = matched_by_source[source_id]
            if source_record["completeness"] == "complete":
                source_record["total_matching_records"] = matched_by_source[source_id]
            else:
                source_record["total_matching_records"] = None
        fingerprint = _query_fingerprint(normalized)
        page = matches[offset:offset + bounded_limit]
        known_more = offset + len(page) < len(matches)
        complete = all(value["completeness"] == "complete" for value in source_results.values())
        unavailable = any(value["status"] in {"unavailable", "failed"} for value in source_results.values())
        completeness = "complete" if complete else "unknown" if unavailable and not any(
            value["status"] in {"success", "empty", "partial"} for value in source_results.values()
        ) else "partial"
        total_known = len(matches) if completeness == "complete" else None
        return {
            "schema_version": "1.0",
            "query": {
                "scope": scope,
                "reference": reference_text,
                "book": normalized["book"],
                "chapter": normalized["chapter"],
                "verse_start": normalized["verse_start"],
                "verse_end": normalized["verse_end"],
                "selected_verses": list(selected),
                "text": search_text,
                "subject": subject or "",
                "source": source or "",
                "evidence_classification": evidence_classification or "",
                "collection": collection or "",
                "draft_only": bool(preview),
            },
            "completeness": completeness,
            "total_matching_records": total_known,
            "known_matching_records": len(matches),
            "returned_records": len(page),
            "additional_records_available": True if known_more else False if complete else None,
            "sources": list(source_results.values()),
            "facets": facets,
            "pagination": {
                "limit": bounded_limit,
                "returned_count": len(page),
                "known_matching_records": len(matches),
                "offset": offset,
                "has_more": known_more,
                "next_cursor": _encode_cursor(offset + bounded_limit, fingerprint) if known_more else None,
            },
            "results": page,
        }

    def _canonical_records(self, library: Any) -> list[dict[str, Any]]:
        with self._catalogue_lock:
            if self._canonical_catalogue_cache and self._canonical_catalogue_cache[0] is library:
                return list(self._canonical_catalogue_cache[1])
            records = _canonical_catalogue(library)
            self._canonical_catalogue_cache = (library, records)
            self._canonical_record_ids = {id(record) for record in records}
            self._canonical_search_cache = {}
            self._canonical_reference_cache = {}
            return list(records)

    def _record_reference_spans(self, record: Mapping[str, Any]) -> tuple[Any, ...]:
        key = id(record)
        with self._catalogue_lock:
            if key in self._canonical_record_ids:
                cached = self._canonical_reference_cache.get(key)
                if cached is not None:
                    return cached
                spans = _record_reference_spans(record)
                self._canonical_reference_cache[key] = spans
                return spans
        return _record_reference_spans(record)

    def _searchable_text(self, record: Mapping[str, Any]) -> str:
        key = id(record)
        with self._catalogue_lock:
            if key in self._canonical_record_ids:
                cached = self._canonical_search_cache.get(key)
                if cached is not None:
                    return cached
                text = _searchable_text(record)
                self._canonical_search_cache[key] = text
                return text
        return _searchable_text(record)


def _source_result(
    source_id: str,
    records: list[dict[str, Any]],
    *,
    complete: bool,
    unavailable: bool = False,
    failed: bool = False,
    reason: Any = None,
    reported_total: Any = None,
    draft_only: bool = False,
) -> dict[str, Any]:
    status = "failed" if failed else "unavailable" if unavailable else "empty" if not records else "success"
    if not complete and not unavailable and not failed:
        status = "partial"
    return {
        "id": source_id,
        "label": SOURCE_LABELS[source_id],
        "status": status,
        "completeness": "complete" if complete else "unknown" if unavailable or failed else "partial",
        "total_matching_records": int(reported_total) if reported_total is not None and complete else len(records) if complete else None,
        "returned_records": len(records),
        "additional_records_available": False if complete else None,
        **({"reason": str(reason)} if reason else {}),
        **({"draft_only": True} if draft_only else {}),
    }


def _canonical_catalogue(library: Any) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    payload_loader = getattr(library, "iter_canonical_payloads", None)
    if callable(payload_loader):
        for data in payload_loader():
            if not isinstance(data, Mapping):
                continue
            _append_canonical_payload(output, library, data)
        return output
    inventory = getattr(library, "objects_by_id", {})
    for object_id in sorted(inventory):
        obj = inventory[object_id]
        try:
            if not library._is_retrievable(obj, include_placeholders=False):
                continue
        except (AttributeError, TypeError):
            if getattr(obj, "content_status", "") == "placeholder":
                continue
        data = _as_mapping(obj)
        if not data:
            continue
        _append_canonical_payload(output, library, data, fallback_id=str(object_id), checked=True)
    return output


def _append_canonical_payload(
    output: list[dict[str, Any]],
    library: Any,
    data: Mapping[str, Any],
    *,
    fallback_id: str = "",
    checked: bool = False,
) -> None:
    if not data:
        return
    if not checked:
        if data.get("content_status") in {"placeholder", "deprecated"}:
            return
        if data.get("review_status") == "rejected":
            return
    parent_id = str(data.get("id") or fallback_id)
    parent_refs = _references_from(data.get("scripture_references"))
    source_values = _as_dict_list(data.get("sources"))
    output.append(_record(
        "canonical_knowledge_library", f"ckl:{parent_id}",
        title=data.get("title") or parent_id,
        summary=data.get("summary") or data.get("historical_context") or data.get("description") or "",
        evidence=data.get("type"), references=parent_refs, sources=source_values,
        subjects=_canonical_subjects(data, data.get("type")),
        record_kind="object", navigation={"kind": "canonical_object", "target_id": parent_id},
        review_status=data.get("review_status"), content_status=data.get("content_status"),
        search_extra=_canonical_search_extra(data),
    ))
    for record_kind, entries in (("evidence", data.get("evidence_items", [])), ("claim", data.get("claims", []))):
        for entry in _as_dict_list(entries):
            local_id = str(entry.get("id") or "").strip()
            if not local_id:
                continue
            own_refs = _references_from(entry.get("scripture_references"))
            refs = own_refs or parent_refs
            output.append(_record(
                "canonical_knowledge_library", f"ckl:{parent_id}#{record_kind}:{local_id}",
                title=entry.get("title") or data.get("title") or parent_id,
                summary=entry.get("claim") or entry.get("description") or entry.get("note") or entry.get("text") or "",
                evidence=entry.get("evidence_type") or entry.get("claim_type"),
                references=refs,
                sources=_source_values(entry.get("source_ids"), source_values),
                subjects=_canonical_subjects(data, entry.get("evidence_type") or entry.get("claim_type")),
                record_kind=record_kind,
                navigation={"kind": "canonical_object", "target_id": parent_id},
                parent_id=parent_id,
                relationship_basis="recorded child or parent Scripture relationship",
                review_status=entry.get("review_status", data.get("review_status")),
                content_status=entry.get("content_status", data.get("content_status")),
            ))


def _canonical_subjects(data: Mapping[str, Any], evidence: Any) -> list[str]:
    subjects: list[str] = []
    kind = str(data.get("type") or "").casefold().replace("-", "_")
    if kind in {"person", "people_group", "institution", "event", "timeline"}:
        subjects.append("people_events_relationships")
    elif kind in {"place", "route", "region"}:
        subjects.append("biblical_geography")
    elif kind in {"theme", "covenant", "biblical_theology"}:
        subjects.append("themes_biblical_connections")
    elif kind in {"cultural_background", "archaeology"}:
        subjects.append("archaeology_ancient_history")
    if kind == "book" and any(data.get(key) for key in ("genre", "structure", "literary_context", "intertextuality")):
        subjects.append("biblical_narrative")
    if any(data.get(key) for key in ("key_places", "related_places", "maps")):
        subjects.append("biblical_geography")
    if any(data.get(key) for key in ("key_people", "related_people", "key_events", "related_events", "timeline")):
        subjects.append("people_events_relationships")
    if any(data.get(key) for key in ("major_themes", "covenantal_significance", "new_testament_connections")):
        subjects.append("themes_biblical_connections")
    evidence_text = str(evidence or "").casefold().replace("-", "_")
    search = " ".join(str(data.get(key) or "") for key in (
        "title", "summary", "literary_context", "intertextuality", "major_themes", "keywords"
    )).casefold()
    if any(term in search for term in ("divine council", "cosmic geography", "heavenly assembly", "sacred space")):
        subjects.append("divine_council_cosmic_geography")
    if evidence_text in _LANGUAGE_TYPES or any(term in search for term in ("hebrew", "greek", "manuscript", "textual criticism", "translation question", "grammar")):
        subjects.append("language_text")
    return list(dict.fromkeys(subjects))


def _from_narrative_item(item: Mapping[str, Any], source_id: str) -> dict[str, Any]:
    raw_id = str(item.get("id") or "")
    refs = list(item.get("applicable_passage_anchors") or item.get("passage_anchors") or [])
    subjects = [sid for sid in item.get("section_ids", []) if sid in SUBJECT_LABELS]
    evidence = str(item.get("evidence_category") or item.get("claim_type") or "")
    if evidence.casefold().replace("-", "_") in _LANGUAGE_TYPES:
        subjects.append("language_text")
    navigation = item.get("navigation") or {}
    target_id = str(navigation.get("target_id") or "") if isinstance(navigation, Mapping) else ""
    if source_id == "archaeology":
        identity_id = target_id or raw_id.removeprefix("archaeology:")
    elif source_id == "biblical_geography":
        record_kind = str(item.get("record_kind") or "").casefold()
        map_kind = "route" if "route" in record_kind else "place"
        identity_id = f"{map_kind}:{target_id or raw_id.removeprefix('maps:')}"
    else:
        identity_id = raw_id
    result = _record(
        source_id, identity_id,
        title=item.get("title") or item.get("object_type") or "Research observation",
        summary=item.get("claim_text") or item.get("description") or "",
        evidence=evidence,
        references=refs,
        sources=list(item.get("sources") or []),
        subjects=subjects,
        record_kind=item.get("record_kind") or "research_observation",
        navigation=dict(navigation) if isinstance(navigation, Mapping) else {},
        parent_id=item.get("parent_object_id") or item.get("object_id"),
        relationship_basis="explicit Scripture relationship",
        review_status=item.get("review_status"),
        content_status=item.get("content_status"),
        confidence=item.get("confidence"),
        certainty=item.get("certainty"),
        qualifications=item.get("rationale"),
        source_metadata=item.get("source_metadata"),
        raw_domain=item.get("domain"),
    )
    result["original_relationship_types"] = list(item.get("original_relationship_types") or [])
    return result


def _from_archaeology(item: Mapping[str, Any], *, context: bool = False) -> dict[str, Any]:
    links = item.get("matched_scripture_links") or item.get("scripture_links") or item.get("applicable_passage_anchors") or []
    refs = []
    for link in links if isinstance(links, (list, tuple)) else []:
        if not isinstance(link, Mapping):
            refs.append(link)
            continue
        reference = str(link.get("reference") or "").strip()
        if not reference and link.get("book") and link.get("chapter"):
            reference = _archaeology_reference(link)
        if reference:
            refs.append({
                "reference": reference,
                **({"relationship_type": link.get("relationship_type")} if link.get("relationship_type") else {}),
                **({"notes": link.get("notes")} if link.get("notes") else {}),
            })
    return _record(
        "archaeology", str(item.get("id") or ""),
        title=item.get("title") or item.get("name") or item.get("id"),
        summary=item.get("summary") or item.get("description") or item.get("biblical_relevance") or item.get("why_it_matters") or "",
        evidence=item.get("item_type") or item.get("evidence_category"),
        references=refs,
        subjects=["archaeology_ancient_history"],
        record_kind="archaeology_item",
        navigation={"kind": "archaeology_item", "target_id": str(item.get("id") or "")},
        relationship_basis="related historical context" if context else "recorded Scripture relationship",
        confidence=item.get("confidence"),
        qualifications=item.get("caution") or item.get("cautions") or item.get("interpretive_caution") or item.get("context_basis"),
        source_metadata=item.get("source") or {
            "id": item.get("source_id"), "title": item.get("source_name"),
            "url": item.get("source_url"), "source_type": item.get("source_type"),
        },
    )


def _archaeology_reference(link: Mapping[str, Any]) -> str:
    base = f"{link.get('book')} {link.get('chapter')}"
    start = link.get("verse_start")
    end = link.get("verse_end")
    if not start:
        return base
    return f"{base}:{start}" if not end or end == start else f"{base}:{start}-{end}"


def _from_map(item: Mapping[str, Any], kind: str) -> dict[str, Any]:
    refs = list(item.get("scripture_links") or item.get("related_references") or item.get("scripture_references") or [])
    record_id = str(item.get("id") or item.get("target_id") or "")
    return _record(
        "biblical_geography", f"{kind}:{record_id}",
        title=item.get("name") or item.get("title") or record_id,
        summary=item.get("description") or item.get("summary") or item.get("biblical_relevance") or "",
        evidence=item.get("place_type") or item.get("route_type") or item.get("confidence"),
        references=refs,
        sources=_as_dict_list(item.get("sources")) or ([item["source"]] if isinstance(item.get("source"), Mapping) else []),
        subjects=["biblical_geography"],
        record_kind=f"map_{kind}",
        navigation={"kind": "map_route" if kind == "route" else "map_place", "target_id": record_id},
        confidence=item.get("confidence"),
        qualifications=item.get("identification_notes") or item.get("notes"),
    )


def _from_naked_bible(item: Mapping[str, Any], *, editorial: bool) -> dict[str, Any]:
    relationships = list(item.get("scripture_relationships") or [])
    anchors = item.get("applicable_passage_anchors")
    references = list(anchors if isinstance(anchors, list) else relationships)
    episode = item.get("episode") or {}
    evidence = item.get("evidence_classification") or item.get("evidence_category")
    subjects = _naked_bible_subjects(item, evidence)
    scope = item.get("preview_collection") or item.get("research_collection") or ""
    publication_status = str(item.get("publication_status") or "").strip().casefold()
    community_review = bool(item.get("community_review")) or publication_status == "community_review"
    public_beta = publication_status in {"public_beta", "community_beta", "community_review"} and not editorial
    record = _record(
        "naked_bible_podcast", str(item.get("id") or ""),
        title=item.get("preview_title") or episode.get("title") or item.get("research_domain") or "Naked Bible Podcast observation",
        summary=item.get("original_explanation") or item.get("preview_summary") or item.get("short_reader_summary") or item.get("summary") or "",
        evidence=evidence,
        references=references,
        sources=[{
            "title": episode.get("title") or "Naked Bible Podcast",
            "author": item.get("speaker"),
            "locator": item.get("source_locator"),
            "url": item.get("official_source_url") or episode.get("episode_url"),
            "source_type": "podcast_episode",
        }],
        subjects=subjects,
        record_kind="research_observation",
        navigation={"kind": "naked_bible_observation", "target_id": str(item.get("id") or "")},
        relationship_basis="recorded Scripture relationship" if references else "general research without a supported passage anchor",
        review_status=item.get("review_status"),
        content_status="draft" if editorial else (
            "community_review" if community_review and public_beta else (
                "community_beta" if public_beta and publication_status == "community_beta" else (
                    "public_beta" if public_beta else item.get("content_status") or item.get("publication_status") or "publication_eligible"
                )
            )
        ),
        qualifications=item.get("interpretive_qualifications", []),
        source_metadata={
            "speaker": item.get("speaker"),
            "episode_number": episode.get("episode_number"),
            "episode_title": episode.get("title"),
            "official_source_url": item.get("official_source_url") or episode.get("episode_url"),
            "transcript_url": episode.get("transcript_url"),
            "source_locator": item.get("source_locator"),
            "comparative_literature": item.get("comparative_literature", []),
            "competing_interpretations": item.get("competing_interpretations", []),
            "verification_status": item.get("verification_status"),
            "community_review_reasons": item.get("community_review_reasons", []),
        },
        collection=scope,
        draft_only=editorial,
        raw_domain=item.get("research_domain"),
    )
    if public_beta:
        record["public_beta"] = True
        record["community_beta"] = True
        record["publication_status"] = publication_status or "public_beta"
        record["community_review"] = community_review
        record["review_label"] = item.get("review_label") or (
            "Community review · AI-assisted · not formally reviewed scholarship"
            if community_review
            else "Public beta · AI-assisted · not formally reviewed scholarship"
        )
        record["placeholder"] = bool(item.get("placeholder"))
        record["beta_disclosure"] = item.get("beta_disclosure") or ""
        if community_review:
            record["community_review_collection"] = "community_review"
        if item.get("transcript_overlap_corrected"):
            record["transcript_overlap_corrected"] = True
    return record


def _naked_bible_subjects(item: Mapping[str, Any], evidence: Any) -> list[str]:
    domain = str(item.get("research_domain") or "").casefold()
    evidence_type = str(evidence or "").casefold().replace("-", "_")
    mappings = (
        ("language_text", _LANGUAGE_TYPES, ("hebrew", "greek", "linguistic", "grammatical", "translation", "manuscript", "textual criticism", "language")),
        ("divine_council_cosmic_geography", set(), ("divine council", "divine-council", "divine plurality", "cosmic geography", "heavenly assembly", "sons of god", "cosmology", "angelology", "angel of yahweh", "watchers")),
        ("archaeology_ancient_history", {"historical_observation", "archaeological_observation", "material_evidence", "historical_context"}, ("archaeology", "ancient history", "historical context", "inscription", "material culture", "iconography", "second temple", "ancient near east", "ancient physiology", "ancient recordkeeping", "archaeological")),
        ("biblical_geography", set(), ("biblical geography", "geographical", "geography", "place identification", "route")),
        ("biblical_narrative", {"literary_observation", "narrative_observation"}, ("narrative", "literary", "intertextual", "old testament reuse", "quotation", "pentateuchal", "case law", "prophetic", "poetry", "apocalyptic", "vision", "genre", "levitical", "ritual", "holiness code", "priestly")),
        ("themes_biblical_connections", set(), ("theme", "thematic", "covenant", "biblical connection", "typology", "reception", "theology", "theological", "eschatology", "motif", "resurrection", "sacred space", "purity", "sacrifice", "atonement", "food laws", "ethics", "conscience", "baptism", "christology", "anthropology", "mortality", "messianic")),
        ("people_events_relationships", set(), ("people and events", "historical people", "relationships", "event chronology", "pauline", "paul", "acts", "chronology", "israel", "pentecost", "gentile", "ezekiel", "daniel", "second temple judaism", "abrahamic")),
    )
    subjects = list(dict.fromkeys(
        subject_id for subject_id, evidence_types, phrases in mappings
        if evidence_type in evidence_types or any(phrase in domain for phrase in phrases)
    ))
    if not subjects:
        if evidence_type == "historical_context":
            subjects.append("archaeology_ancient_history")
        elif evidence_type in {"secondary_source_interpretation", "theological_interpretation", "secondary_source_report_of_evidence", "other"}:
            subjects.append("themes_biblical_connections")
    if not subjects:
        subjects.append("themes_biblical_connections")
    return subjects


def _record(
    source_id: str,
    raw_id: str,
    *,
    title: Any,
    summary: Any,
    evidence: Any = "",
    references: Any = (),
    sources: Any = (),
    subjects: Any = (),
    record_kind: Any = "research_observation",
    navigation: Any = None,
    parent_id: Any = None,
    relationship_basis: str = "recorded source relationship",
    review_status: Any = None,
    content_status: Any = None,
    confidence: Any = None,
    certainty: Any = None,
    qualifications: Any = None,
    source_metadata: Any = None,
    collection: Any = "",
    draft_only: bool = False,
    search_extra: Any = "",
    raw_domain: Any = "",
) -> dict[str, Any]:
    refs = _normalize_references(references)
    return {
        "record_identity": f"{source_id}|{raw_id}",
        "id": raw_id,
        "source_id": source_id,
        "source_label": SOURCE_LABELS[source_id],
        "title": str(title or "Research observation"),
        "summary": str(summary or ""),
        "record_kind": str(record_kind or "research_observation"),
        "evidence_classification": str(evidence or ""),
        "references": refs,
        "relationship_basis": relationship_basis if refs else "no supported passage anchor recorded",
        "subject_ids": list(dict.fromkeys(str(value) for value in subjects if str(value) in SUBJECT_LABELS)),
        "subject_labels": [SUBJECT_LABELS[value] for value in dict.fromkeys(str(value) for value in subjects if str(value) in SUBJECT_LABELS)],
        "sources": _normalize_sources(sources),
        "navigation": dict(navigation) if isinstance(navigation, Mapping) else {},
        **({"parent_id": str(parent_id)} if parent_id else {}),
        **({"review_status": review_status} if review_status is not None else {}),
        **({"content_status": content_status} if content_status is not None else {}),
        **({"confidence": confidence} if confidence is not None else {}),
        **({"certainty": certainty} if certainty is not None else {}),
        **({"qualifications": qualifications} if qualifications not in (None, "", [], {}) else {}),
        **({"source_metadata": source_metadata} if source_metadata not in (None, "", [], {}) else {}),
        **({"collection": collection} if collection else {}),
        **({"draft_only": True} if draft_only else {}),
        **({"original_domain": str(raw_domain)} if raw_domain else {}),
        **({"search_extra": _text_value(search_extra)} if search_extra else {}),
    }


def _normalize_references(values: Any) -> list[dict[str, Any]]:
    if not isinstance(values, (list, tuple)):
        return []
    result: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for value in values:
        data = _as_mapping(value)
        reference = str(data.get("reference") or data.get("scripture_reference") or "").strip() if data else str(value or "").strip()
        relationship = str(data.get("relationship") or data.get("relationship_type") or "").strip() if data else ""
        if not reference:
            continue
        signature = (reference, relationship, str(data.get("scope") or "") if data else "")
        if signature in seen:
            continue
        seen.add(signature)
        result.append({
            "reference": reference,
            **({"relationship": relationship} if relationship else {}),
            **({"scope": data.get("relationship_scope") or data.get("scope")} if data and (data.get("relationship_scope") or data.get("scope")) else {}),
            **({"notes": data.get("notes")} if data and data.get("notes") else {}),
            **({"association_status": data.get("association_status")} if data and data.get("association_status") else {}),
            **({"review_label": data.get("review_label")} if data and data.get("review_label") else {}),
            **({"grounding_status": data.get("grounding_status")} if data and data.get("grounding_status") else {}),
        })
    return result


def _normalize_sources(values: Any) -> list[dict[str, Any]]:
    if not isinstance(values, (list, tuple)):
        return []
    result = []
    seen = set()
    for value in values:
        data = _as_mapping(value)
        if not data:
            continue
        identity = str(data.get("id") or data.get("url") or data.get("title") or "")
        if not identity or identity in seen:
            continue
        seen.add(identity)
        result.append({key: data[key] for key in (
            "id", "title", "author", "publisher", "year", "locator", "url", "source_type", "details_available"
        ) if data.get(key) not in (None, "", [])})
    return result


def _filter_reference_spans(reference: str) -> tuple[Any, ...]:
    """Parse a reference filter, including comma-separated verse selections."""
    text = str(reference or "").strip()
    if not text:
        return ()
    spans = standard_reference_spans(text)
    if spans:
        return spans
    match = re.match(r"^(.+?)\s+(\d+)\s*:\s*(.+)$", text)
    if not match:
        return ()
    book_chapter = f"{match.group(1)} {match.group(2)}"
    combined: list[Any] = []
    for part in re.split(r"[,;]", match.group(3)):
        candidate = part.strip()
        if candidate:
            combined.extend(standard_reference_spans(f"{book_chapter}:{candidate}"))
    return tuple(combined)


def _record_reference_spans(record: Mapping[str, Any]) -> tuple[Any, ...]:
    spans: list[Any] = []
    for anchor in record.get("references", []):
        ref = anchor.get("reference") if isinstance(anchor, Mapping) else anchor
        spans.extend(_filter_reference_spans(str(ref or "")))
    return tuple(spans)


def _selected_verse_spans(query: Mapping[str, Any]) -> tuple[Any, ...]:
    selected = query.get("selected_verses") or ()
    if not selected:
        return ()
    book_chapter = f"{query['book']} {query['chapter']}"
    spans: list[Any] = []
    for verse in selected:
        spans.extend(standard_reference_spans(f"{book_chapter}:{verse}"))
    return tuple(spans)


def _matches_selected_verses(
    record: Mapping[str, Any],
    query: Mapping[str, Any],
    *,
    selected_spans: tuple[Any, ...] | None = None,
) -> bool:
    selected = query.get("selected_verses") or ()
    if not selected:
        return True
    spans = selected_spans if selected_spans is not None else _selected_verse_spans(query)
    if not spans:
        return False
    record_spans = _record_reference_spans(record)
    return any(
        scripture_reference_overlaps(selected_span, record_span)
        for selected_span in spans
        for record_span in record_spans
    )


def _matches_reference_filter(
    record: Mapping[str, Any],
    reference: str,
    *,
    reference_spans: tuple[Any, ...] | None = None,
    record_spans: tuple[Any, ...] | None = None,
) -> bool:
    if not reference:
        return True
    if reference_spans is None:
        try:
            reference_spans = _filter_reference_spans(reference)
        except (TypeError, ValueError):
            return False
    if not reference_spans:
        return False
    spans = record_spans if record_spans is not None else _record_reference_spans(record)
    return any(
        scripture_reference_overlaps(reference_span, record_span)
        for reference_span in reference_spans
        for record_span in spans
    )


def _searchable_text(record: Mapping[str, Any]) -> str:
    return _text_value({key: value for key, value in record.items() if key not in {"navigation", "draft_only"}}).casefold()


def _matches_text(
    record: Mapping[str, Any],
    query: str,
    *,
    query_spans: tuple[Any, ...] | None = None,
    record_spans: tuple[Any, ...] | None = None,
    searchable_lookup: Any = None,
) -> bool:
    if not query:
        return True
    if query_spans is None:
        try:
            query_spans = standard_reference_spans(query)
        except (TypeError, ValueError):
            query_spans = ()
    if query_spans:
        spans = record_spans if record_spans is not None else _record_reference_spans(record)
        if any(
            scripture_reference_overlaps(query_span, record_span)
            for query_span in query_spans
            for record_span in spans
        ):
            return True
    text = searchable_lookup(record) if callable(searchable_lookup) else _searchable_text(record)
    return query.casefold() in text


def _facets(records: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    subjects = Counter(subject for record in records for subject in record["subject_ids"])
    sources = Counter(record["source_id"] for record in records)
    evidence = Counter(record["evidence_classification"] for record in records if record.get("evidence_classification"))
    return {
        "subjects": [{"id": key, "label": SUBJECT_LABELS[key], "count": subjects[key]} for key, _ in SUBJECTS if subjects[key]],
        "sources": [{"id": key, "label": SOURCE_LABELS[key], "count": sources[key]} for key in sorted(sources)],
        "evidence_classifications": [{"id": key, "label": key.replace("_", " "), "count": evidence[key]} for key in sorted(evidence)],
    }


def _deduplicate(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for record in records:
        identity = str(record.get("record_identity") or "")
        if not identity:
            continue
        prior = result.get(identity)
        if prior is None:
            result[identity] = record
            continue
        prior = deepcopy(prior)
        result[identity] = prior
        refs = _normalize_references([*prior.get("references", []), *record.get("references", [])])
        prior["references"] = refs
        if refs and prior.get("relationship_basis") == "no supported passage anchor recorded":
            prior["relationship_basis"] = record.get("relationship_basis") or "recorded source relationship"
        prior["subject_ids"] = list(dict.fromkeys([*prior.get("subject_ids", []), *record.get("subject_ids", [])]))
        prior["subject_labels"] = [SUBJECT_LABELS[value] for value in prior["subject_ids"]]
        prior["sources"] = _normalize_sources([*prior.get("sources", []), *record.get("sources", [])])
        if record.get("original_relationship_types"):
            prior["original_relationship_types"] = list(dict.fromkeys([
                *prior.get("original_relationship_types", []), *record["original_relationship_types"],
            ]))
    return list(result.values())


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
        raise UnifiedResearchError("selected verses must be positive integers") from exc
    if any(value < 1 for value in result) or len(result) > 200:
        raise UnifiedResearchError("selected verses must be positive integers")
    return result


def _canonical_book(book: Any) -> str:
    value = str(book or "").strip()
    return value


def _passage_reference(query: Mapping[str, Any]) -> str:
    base = f"{query['book']} {query['chapter']}"
    start, end = query.get("verse_start"), query.get("verse_end")
    if not start:
        return base
    return f"{base}:{start}" if not end or end == start else f"{base}:{start}-{end}"


def _query_fingerprint(query: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(query, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:18]


def _encode_cursor(offset: int, fingerprint: str) -> str:
    raw = json.dumps({"offset": offset, "query": fingerprint}, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode_cursor(value: str, query: Mapping[str, Any]) -> int:
    if not value:
        return 0
    try:
        raw = base64.urlsafe_b64decode(str(value) + "=" * (-len(str(value)) % 4))
        data = json.loads(raw)
        offset = int(data["offset"])
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        raise UnifiedResearchError("invalid continuation cursor") from exc
    if offset < 0 or data.get("query") != _query_fingerprint(query):
        raise UnifiedResearchError("continuation cursor does not match this query")
    return offset


def _references_from(value: Any) -> list[Any]:
    if not isinstance(value, (list, tuple)):
        return []
    output = []
    for entry in value:
        data = _as_mapping(entry)
        output.append(data if data else entry)
    return output


def _source_values(source_ids: Any, all_sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(source_ids, (list, tuple)) or not source_ids:
        return all_sources
    wanted = {str(value) for value in source_ids}
    return [source for source in all_sources if str(source.get("id") or "") in wanted]


def _canonical_search_extra(data: Mapping[str, Any]) -> str:
    fields = (
        "historical_context", "ancient_near_east_context", "hebraic_worldview", "second_temple_context",
        "canonical_context", "later_christian_reception", "literary_context", "covenantal_significance",
        "major_themes", "interpretive_disputes", "keywords", "intertextuality", "hebrew_words", "greek_words",
    )
    return " ".join(str(data.get(key) or "") for key in fields)


def _as_mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        try:
            data = to_dict()
            return dict(data) if isinstance(data, Mapping) else {}
        except Exception:  # noqa: BLE001 - one source record must not break the library
            return {}
    try:
        return dict(vars(value))
    except (TypeError, AttributeError):
        return {}


def _as_dict_list(values: Any) -> list[dict[str, Any]]:
    if not isinstance(values, (list, tuple)):
        return []
    return [data for value in values if (data := _as_mapping(value))]


def _normalize_filter(value: Any) -> str:
    return re.sub(r"[\s-]+", "_", str(value or "").strip().casefold())


def _text_value(value: Any) -> str:
    parts: list[str] = []
    stack: list[Any] = [value]
    while stack:
        entry = stack.pop()
        if isinstance(entry, Mapping):
            stack.extend(reversed(list(entry.values())))
        elif isinstance(entry, (list, tuple, set)):
            stack.extend(reversed(list(entry)))
        elif entry is None:
            parts.append("")
        else:
            parts.append(str(entry))
    return " ".join(parts)


__all__ = [
    "SUBJECTS", "SUBJECT_LABELS", "SOURCE_LABELS", "UnifiedResearchError", "UnifiedResearchService",
]
