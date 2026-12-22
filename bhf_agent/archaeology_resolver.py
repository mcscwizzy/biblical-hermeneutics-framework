"""Bounded deterministic passage-to-archaeology evidence resolution."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .archaeology import LICENSE_NOT_RECORDED, normalize_source_metadata
from .bible import BibleError, normalize_book_name
from .study_db import (
    DEFAULT_DB_PATH,
    list_archaeology_items,
    list_archaeology_sites,
)


DEFAULT_MAX_RESULTS = 8
DEFAULT_MAX_CONTEXT_RESULTS = 4

EMPTY_REASON_CATALOG_EMPTY = "catalog_empty"
EMPTY_REASON_NO_LINKED_RECORDS = "no_linked_records"
CONTEXT_REASON_NO_LINKED_ANCHOR = "no_linked_record_anchor"
CONTEXT_REASON_NO_RELATED_RECORDS = "no_related_context_records"

_RELATIONSHIP_RANKS = {
    "direct": 400,
    "direct_context": 350,
    "textual_witness": 340,
    "historical_context": 250,
    "historical_setting": 240,
    "cultural_context": 220,
    "context": 200,
    "comparative_context": 190,
    "possible_association": 170,
    "disputed_association": 160,
    "related_context": 100,
}

_EVIDENCE_ROLE_BY_RELATIONSHIP = {
    "direct": "passage_evidence",
    "direct_context": "passage_evidence",
    "textual_witness": "passage_evidence",
    "historical_context": "linked_context",
    "historical_setting": "linked_context",
    "cultural_context": "linked_context",
    "comparative_context": "linked_context",
    "context": "linked_context",
    "possible_association": "uncertain_association",
    "disputed_association": "uncertain_association",
    "related_context": "related_context",
}

_EVIDENCE_ROLE_LABELS = {
    "passage_evidence": "Direct passage evidence",
    "linked_context": "Linked historical and cultural context",
    "uncertain_association": "Possible or disputed association — context only",
    "related_context": "Related historical and cultural context",
}

_RELATIONSHIP_METADATA = {
    "direct": (
        "Direct relationship",
        "The record has a direct recorded relationship to the passage.",
    ),
    "direct_context": (
        "Direct passage context",
        "The record identifies the place, object, or setting named in the passage.",
    ),
    "textual_witness": (
        "Textual witness",
        "The record preserves or relates to wording in the passage.",
    ),
    "historical_context": (
        "Historical context",
        "The record supplies historical background for the passage.",
    ),
    "historical_setting": (
        "Historical setting",
        "The record supplies the historical setting around the passage.",
    ),
    "cultural_context": (
        "Cultural context",
        "The record supplies cultural background for the passage.",
    ),
    "comparative_context": (
        "Comparative historical context",
        "The record supplies comparative context. It is not evidence for the passage.",
    ),
    "possible_association": (
        "Possible association",
        "The record may be associated with the passage, but the identification is uncertain.",
    ),
    "disputed_association": (
        "Disputed association",
        "The association between the record and the passage is disputed.",
    ),
    "context": (
        "Context",
        "The record supplies background context for the passage.",
    ),
    "related_context": (
        "Related historical and cultural context",
        "The record is not linked to this passage. It shares a site or period with a linked record.",
    ),
}


def resolve_archaeology_evidence(
    *,
    book: str,
    chapter: int | str,
    verse_start: int | str | None = None,
    verse_end: int | str | None = None,
    passage_text: str | None = None,
    path: str | Path = DEFAULT_DB_PATH,
    limit: int = DEFAULT_MAX_RESULTS,
    offset: int = 0,
    context_limit: int = DEFAULT_MAX_CONTEXT_RESULTS,
) -> dict[str, Any]:
    """Return a bounded evidence packet with recorded Scripture-link overlap.

    Only records with a recorded Scripture link that overlaps the selected
    book, chapter, and verse range are returned as passage evidence. A second
    bounded list, ``related_context_items``, holds reviewed records that are
    not linked to the passage but share a site or period with a linked record.
    Incidental item or site names in passage text, and generic terms such as
    ``king`` or ``city``, are not candidates.
    """

    canonical_book = normalize_book_name(book)
    chapter_number = int(chapter)
    has_verse_start = verse_start is not None and str(verse_start).strip()
    start = int(verse_start) if has_verse_start else 1
    # A chapter action means the whole chapter, not verse 1 only.
    end = int(verse_end) if verse_end is not None and str(verse_end).strip() else (start if has_verse_start else 9999)
    if end < start:
        raise ValueError("verse_end must be greater than or equal to verse_start")

    # Passage resolution uses only site identity, location, and source fields.
    # Avoid loading every site's nested items and media before loading the
    # authoritative item list below.
    sites = list_archaeology_sites(path=path, include_details=False)
    sites_by_id = {site["id"]: site for site in sites}
    items = list_archaeology_items(path=path)
    ranked: dict[str, tuple[int, str]] = {}
    links_by_item: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        links = item.get("scripture_links", [])
        links_by_item[item["id"]] = links
        relationship_rank = 0
        for link in links:
            if _overlaps_reference(link, canonical_book, chapter_number, start, end):
                relationship_rank = max(
                    relationship_rank,
                    _RELATIONSHIP_RANKS.get(str(link.get("relationship_type") or ""), 200),
                )
        if relationship_rank:
            ranked[item["id"]] = (relationship_rank, "scripture")

    total_match_count = len(ranked)
    ordered_items = sorted(
        (item for item in items if item["id"] in ranked),
        key=lambda item: (
            -ranked[item["id"]][0],
            -int(item.get("confidence_rank") or 0),
            item["name"],
            item["id"],
        ),
    )
    bounded_offset = max(0, int(offset))
    ordered_items = ordered_items[bounded_offset:bounded_offset + max(1, min(int(limit), 100))]
    cards = [
        _evidence_card(
            item,
            sites_by_id.get(item.get("site_id"), {}),
            links_by_item.get(item["id"], []),
            [
                link
                for link in links_by_item.get(item["id"], [])
                if _overlaps_reference(link, canonical_book, chapter_number, start, end)
            ],
        )
        for item in ordered_items
    ]
    context_cards = _related_context_cards(
        items=items,
        ranked_ids=set(ranked),
        sites_by_id=sites_by_id,
        passage_items=[item for item in items if item["id"] in ranked],
        limit=context_limit,
    )
    if cards:
        empty_reason = ""
    elif not items:
        empty_reason = EMPTY_REASON_CATALOG_EMPTY
    else:
        empty_reason = EMPTY_REASON_NO_LINKED_RECORDS
    if context_cards:
        context_empty_reason = ""
    elif not items:
        context_empty_reason = EMPTY_REASON_CATALOG_EMPTY
    elif not ranked:
        context_empty_reason = CONTEXT_REASON_NO_LINKED_ANCHOR
    else:
        context_empty_reason = CONTEXT_REASON_NO_RELATED_RECORDS
    return {
        "reference": _format_reference(canonical_book, chapter_number, verse_start, verse_end),
        "archaeological_items": cards,
        "related_context_items": context_cards,
        "sites": [
            _site_summary(sites_by_id[item.get("site_id")])
            for item in ordered_items
            if item.get("site_id") in sites_by_id
        ],
        "claims": [],
        "cautions": _unique(caution for card in cards for caution in card["cautions"]),
        "citations": [card["source"] for card in cards if card.get("source")],
        "media_metadata": [media for card in cards for media in card.get("media", [])],
        "match_count": len(cards),
        "total_match_count": total_match_count,
        "returned_count": len(cards),
        "has_more": total_match_count > bounded_offset + len(cards),
        "context_match_count": len(context_cards),
        "empty_state": not cards,
        "empty_reason": empty_reason,
        "context_empty_state": not context_cards,
        "context_empty_reason": context_empty_reason,
        "lookup_status": "complete",
    }


def _related_context_cards(
    *,
    items: list[dict[str, Any]],
    ranked_ids: set[str],
    sites_by_id: dict[str, dict[str, Any]],
    passage_items: list[dict[str, Any]],
    limit: int,
) -> list[dict[str, Any]]:
    """Return reviewed context records without inventing Scripture links."""

    if not passage_items or limit <= 0:
        return []
    linked_sites = {
        str(item.get("site_id") or "")
        for item in passage_items
        if item.get("site_id")
    }
    linked_periods = {
        str(period)
        for item in passage_items
        for period in (item.get("periods") or [item.get("period")])
        if period and str(period) != "Broad / uncertain period"
    }
    candidates: list[tuple[int, dict[str, Any], list[str]]] = []
    for item in items:
        if item["id"] in ranked_ids:
            continue
        item_site_id = str(item.get("site_id") or "")
        basis: list[str] = []
        score = 0
        if item_site_id and item_site_id in linked_sites:
            site_name = str((sites_by_id.get(item_site_id) or {}).get("name") or item_site_id)
            basis.append(f"Shares the site {site_name} with a linked record")
            score += 10
        shared_periods = sorted({
            str(period)
            for period in (item.get("periods") or [item.get("period")])
            if period and str(period) != "Broad / uncertain period"
        } & linked_periods)
        if shared_periods:
            basis.append(
                "Shares the period " + ", ".join(shared_periods) + " with a linked record"
            )
            score += len(shared_periods)
        if basis:
            candidates.append((score, item, basis))
    candidates.sort(
        key=lambda entry: (
            -entry[0],
            -int(entry[1].get("confidence_rank") or 0),
            entry[1]["name"],
            entry[1]["id"],
        )
    )
    bounded_limit = max(0, min(int(limit), 12))
    return [
        _evidence_card(
            item,
            sites_by_id.get(item.get("site_id"), {}),
            [],
            [],
            evidence_scope="related_context",
            context_basis=basis,
        )
        for _score, item, basis in candidates[:bounded_limit]
    ]


def _evidence_card(
    item: dict[str, Any],
    site: dict[str, Any],
    links: list[dict[str, Any]],
    matched_links: list[dict[str, Any]],
    *,
    evidence_scope: str = "passage_linked",
    context_basis: list[str] | None = None,
) -> dict[str, Any]:
    passage_links = matched_links or links
    details = item.get("evidence_details") or {}
    if not isinstance(details, dict):
        details = {}
    description = str(details.get("description") or item.get("why_it_matters") or "")
    biblical_relevance = str(details.get("biblical_relevance") or item.get("why_it_matters") or "")
    caution = str(details.get("interpretive_caution") or item.get("bhf_caution") or "")
    scripture_references = [
        _format_reference(link["book"], link["chapter"], link["verse_start"], link["verse_end"])
        for link in passage_links
    ]
    if evidence_scope == "related_context":
        relationship = "related_context"
    else:
        primary_link = _select_primary_link(passage_links)
        relationship = str(
            (primary_link.get("relationship_type") if primary_link else None)
            or item.get("relationship")
            or "historical_context"
        )
    relationship_label, relationship_definition = _relationship_metadata(relationship)
    evidence_role = _EVIDENCE_ROLE_BY_RELATIONSHIP.get(relationship, "linked_context")
    if evidence_scope == "related_context":
        evidence_role = "related_context"
    evidence_role_label = _EVIDENCE_ROLE_LABELS.get(
        evidence_role, "Linked historical and cultural context"
    )
    if relationship == "textual_witness":
        evidence_role_label = "Direct textual witness"
    external_references = _external_references(details.get("external_references"))
    return {
        "id": item["id"],
        "title": item["name"],
        "item_type": item.get("item_type", ""),
        "site_id": item.get("site_id", ""),
        "site_name": site.get("name", ""),
        "period": item.get("period", ""),
        "date_display": details.get("date_display") or item.get("period", ""),
        "description": description,
        "discovery_context": details.get("discovery_context", ""),
        "dating_basis": details.get("dating_basis", ""),
        "physical_description": details.get("physical_description", ""),
        "evidence_summary": details.get("evidence_summary", ""),
        "biblical_relevance": biblical_relevance,
        # Keep this legacy UI/API alias, but map it to passage relevance rather
        # than duplicating the evidence description.
        "significance": biblical_relevance,
        "scholarly_context": details.get("scholarly_context", ""),
        "interpretive_caution": caution,
        "discovery_year": details.get("discovery_year", ""),
        "current_location": details.get("current_location", ""),
        "biblical_relationship": relationship,
        "relationship_label": relationship_label,
        "relationship_definition": relationship_definition,
        "evidence_scope": evidence_scope,
        "evidence_role": evidence_role,
        "evidence_role_label": evidence_role_label,
        "context_basis": list(context_basis or []),
        "scripture_references": scripture_references,
        "matched_scripture_links": [
            {
                "id": str(link.get("id") or ""),
                "book": str(link.get("book") or ""),
                "chapter": int(link.get("chapter") or 0),
                "verse_start": int(link.get("verse_start") or 0),
                "verse_end": int(link.get("verse_end") or 0),
                "relationship_type": str(link.get("relationship_type") or ""),
                "notes": str(link.get("notes") or ""),
            }
            for link in matched_links
        ],
        "related_places": [site.get("modern_location", ""), site.get("ancient_region", "")],
        "related_events": [],
        "related_ckl_objects": [],
        "coordinates": {
            "latitude": site.get("latitude"),
            "longitude": site.get("longitude"),
        },
        "confidence": item.get("confidence", "unknown"),
        "dispute_status": details.get("dispute_status") or (
            "archaeological_uncertainty" if caution else "not_disputed"
        ),
        "cautions": [caution] if caution else [],
        "evidence_sources": external_references,
        "source": item.get("source") or {
            "id": item.get("source_id", ""),
            "label": item.get("source_name", ""),
            "url": item.get("source_url", ""),
            "source_type": item.get("source_type", ""),
            "license": item.get("license") or LICENSE_NOT_RECORDED,
        },
        "media": item.get("media", []),
    }


def _select_primary_link(links: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Choose the most specific overlapping link deterministically."""

    if not links:
        return None

    def sort_key(entry: tuple[int, dict[str, Any]]) -> tuple[int, str, int]:
        index, link = entry
        relationship_type = str(link.get("relationship_type") or "")
        return (
            -_RELATIONSHIP_RANKS.get(relationship_type, 200),
            str(link.get("id") or ""),
            index,
        )

    return min(enumerate(links), key=sort_key)[1]


def _relationship_metadata(value: str) -> tuple[str, str]:
    key = str(value or "").strip()
    if key in _RELATIONSHIP_METADATA:
        return _RELATIONSHIP_METADATA[key]
    label = key.replace("_", " ").strip().capitalize() if key else "Relationship not recorded"
    return label, "The relationship type is recorded in the archaeology link."


def _external_references(value: Any) -> list[dict[str, str]]:
    """Return only display-safe reviewed evidence reference metadata."""

    if not isinstance(value, list):
        return []
    references: list[dict[str, str]] = []
    for entry in value:
        if not isinstance(entry, dict):
            continue
        url = str(entry.get("url") or "").strip()
        if not url.startswith(("https://", "http://")):
            continue
        source_type, license_value = normalize_source_metadata(
            entry.get("source_type"),
            entry.get("license"),
        )
        reference = {
            "label": str(entry.get("label") or "External evidence record").strip(),
            "url": url,
            "source_type": source_type,
            "license": license_value,
            "record_id": str(entry.get("record_id") or "").strip(),
        }
        scope = str(entry.get("scope") or "").strip()
        if scope:
            reference["scope"] = scope
        references.append(reference)
    return references


def _site_summary(site: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": site.get("id", ""),
        "name": site.get("name", ""),
        "latitude": site.get("latitude"),
        "longitude": site.get("longitude"),
        "modern_location": site.get("modern_location", ""),
    }


def _overlaps_reference(link: dict[str, Any], book: str, chapter: int, start: int, end: int) -> bool:
    try:
        return (
            normalize_book_name(str(link.get("book") or "")) == book
            and int(link.get("chapter")) == chapter
            and int(link.get("verse_start")) <= end
            and int(link.get("verse_end")) >= start
        )
    except (TypeError, ValueError, BibleError):
        return False


def _format_reference(book: str, chapter: int, verse_start: int | str | None, verse_end: int | str | None) -> str:
    reference = f"{book} {chapter}"
    if verse_start is None or str(verse_start).strip() == "":
        return reference
    start = str(verse_start)
    end = str(verse_end if verse_end is not None else verse_start)
    return f"{reference}:{start}" if start == end else f"{reference}:{start}-{end}"


def _unique(values: Any) -> list[Any]:
    result: list[Any] = []
    for value in values:
        if value and value not in result:
            result.append(value)
    return result
