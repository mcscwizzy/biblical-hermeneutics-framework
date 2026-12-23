from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from bhf_agent.archaeology_resolver import resolve_archaeology_evidence
from bhf_web.services.narrative_explorer import NarrativeExplorerService
from bhf_web.services.unified_research import (
    UnifiedResearchError,
    UnifiedResearchService,
    _deduplicate,
    _from_map,
)


def _item(domain: str, identity: str, reference: str, *, subject: str = "", evidence: str = "") -> dict:
    target = identity.rsplit(":", 1)[-1]
    return {
        "id": identity,
        "domain": domain,
        "record_kind": "research_observation" if domain == "ckl" else "archaeology_item" if domain == "archaeology" else "place",
        "object_id": target,
        "parent_object_id": target if domain == "ckl" else None,
        "title": identity,
        "claim_text": f"Observation {identity}",
        "description": "",
        "evidence_category": evidence,
        "section_ids": [subject] if subject else [],
        "sources": [],
        "passage_anchors": [{"reference": reference, "relationship": "direct"}],
        "applicable_passage_anchors": [{"reference": reference, "relationship": "direct", "relationship_scope": "verse_specific"}],
        "original_relationship_types": ["direct"],
        "navigation": {"kind": "canonical_object" if domain == "ckl" else "archaeology_item" if domain == "archaeology" else "map_record", "target_id": target},
    }


class FakeNarrativeService:
    def __init__(self, projection):
        self.projection = projection
        self.canonical_library_provider = lambda: None

    def build(self, *_args, **_kwargs):
        return self.projection


def _projection(items, *, archaeology_status="complete", map_status="complete"):
    counts = {"ckl": "complete", "archaeology": archaeology_status, "maps": map_status}
    return {
        "coverage": [
            {"domain": domain, "query_status": counts[domain], "query_returned_count": sum(item["domain"] == domain for item in items)}
            for domain in ("ckl", "maps", "archaeology")
        ],
        "items": items,
    }


@pytest.fixture(autouse=True)
def _isolate_synthetic_sources_from_packaged_public_beta(monkeypatch):
    monkeypatch.setattr("bhf_web.services.unified_research.public_passage_observations", lambda *args, **kwargs: [])
    monkeypatch.setattr("bhf_web.services.unified_research.public_observations", lambda *args, **kwargs: [])


def _service(items, **projection_options):
    return UnifiedResearchService(
        narrative_service=FakeNarrativeService(_projection(items, **projection_options)),
        study_db_path="/nonexistent/bhf/unused.sqlite",
    )


def test_canonical_and_archaeology_results_continue_beyond_legacy_caps_without_gaps():
    items = [
        _item("ckl", f"ckl:object-{index:03d}#evidence:claim", "Psalm 82:1-8", subject="biblical_narrative")
        for index in range(123)
    ] + [
        _item("archaeology", f"archaeology:item-{index:03d}", "Psalm 82:1-8", subject="archaeology_ancient_history")
        for index in range(12)
    ]
    service = _service(items)
    cursor = ""
    seen = []
    pages = 0
    while True:
        result = service.search(scope="passage", book="Psalm", chapter=82, verse_start=1, verse_end=8, cursor=cursor, limit=50)
        assert result["completeness"] == "complete"
        assert result["total_matching_records"] == 135
        seen.extend(record["record_identity"] for record in result["results"])
        pages += 1
        cursor = result["pagination"]["next_cursor"]
        if not cursor:
            break
    assert pages == 3
    assert len(seen) == len(set(seen)) == 135
    assert {record["id"] for record in result["sources"]} == {"canonical_knowledge_library", "archaeology", "biblical_geography", "naked_bible_podcast"}


def test_selected_verse_sets_are_exact_and_keep_overlapping_authored_ranges():
    items = [
        _item("ckl", "ckl:verse-2", "Exodus 21:2"),
        _item("ckl", "ckl:verse-3", "Exodus 21:3"),
        _item("ckl", "ckl:verse-5", "Exodus 21:5"),
        _item("ckl", "ckl:range", "Exodus 21:2-5"),
        _item("ckl", "ckl:chapter", "Exodus 21"),
    ]
    result = _service(items).search(
        scope="passage", book="Exodus", chapter=21,
        verse_start=2, verse_end=5, selected_verses="2,5", limit=50,
    )
    identities = {record["id"] for record in result["results"]}
    assert identities == {"ckl:verse-2", "ckl:verse-5", "ckl:range", "ckl:chapter"}
    assert all(record["references"] for record in result["results"])


def test_subject_source_evidence_and_reference_search_filters_are_supported():
    items = [
        _item("ckl", "ckl:language", "Hebrews 7:1-3", subject="biblical_narrative", evidence="language_observation"),
        _item("archaeology", "archaeology:inscription", "Hebrews 7:1-3", subject="archaeology_ancient_history", evidence="inscription"),
    ]
    result = _service(items).search(
        scope="passage", book="Hebrews", chapter=7, verse_start=1, verse_end=3,
        reference="Hebrews 7:1-3", query="Hebrews 7", subject="language_text",
        source="canonical_knowledge_library", evidence_classification="language_observation",
    )
    assert [record["id"] for record in result["results"]] == ["ckl:language"]
    keyword = _service(items).search(scope="passage", book="Hebrews", chapter=7, query="inscription")
    assert [record["id"] for record in keyword["results"]] == ["inscription"]


def test_partial_source_failure_is_disclosed_and_total_is_unknown():
    items = [_item("ckl", "ckl:one", "Isaiah 6:1-8")]
    result = _service(items, map_status="failed").search(scope="passage", book="Isaiah", chapter=6)
    assert result["completeness"] == "partial"
    assert result["total_matching_records"] is None
    maps = next(source for source in result["sources"] if source["id"] == "biblical_geography")
    assert maps["status"] == "failed"
    assert maps["completeness"] == "unknown"
    assert result["known_matching_records"] == 1


def test_cross_source_repeats_deduplicate_without_collapsing_independent_records():
    first = {
        "record_identity": "canonical_knowledge_library|ckl:parent#evidence:e1",
        "references": [{"reference": "Psalm 82:1", "relationship": "direct"}],
        "subject_ids": ["biblical_narrative"],
        "sources": [{"id": "source-a", "title": "Source A"}],
    }
    duplicate = {
        "record_identity": "canonical_knowledge_library|ckl:parent#evidence:e1",
        "references": [{"reference": "Psalm 82:1", "relationship": "direct"}],
        "subject_ids": ["themes_biblical_connections"],
        "sources": [{"id": "source-b", "title": "Source B"}],
    }
    distinct = {**first, "record_identity": "canonical_knowledge_library|ckl:parent#claim:c1"}
    records = _deduplicate([first, duplicate, distinct])
    assert len(records) == 2
    assert records[0]["subject_ids"] == ["biblical_narrative", "themes_biblical_connections"]
    assert {source["id"] for source in records[0]["sources"]} == {"source-a", "source-b"}


def test_geography_records_keep_place_or_route_detail_destinations():
    place = _from_map({"id": "jerusalem", "name": "Jerusalem"}, "place")
    route = _from_map({"id": "exodus", "name": "Exodus route"}, "route")
    assert place["navigation"] == {"kind": "map_place", "target_id": "jerusalem"}
    assert route["navigation"] == {"kind": "map_route", "target_id": "exodus"}


def test_public_research_scope_does_not_return_local_drafts_or_draft_counts():
    projection = _projection([])
    service = UnifiedResearchService(
        narrative_service=FakeNarrativeService(projection),
        study_db_path="/nonexistent/bhf/unused.sqlite",
        editorial_preview_enabled=True,
    )
    with patch("bhf_web.services.unified_research.preview_observations", return_value=[
        {"id": "draft-only", "review_status": "draft", "original_explanation": "Draft text", "episode": {"title": "Episode"}},
        {"id": "draft-only-2", "review_status": "draft", "original_explanation": "Draft text 2", "episode": {"title": "Episode"}},
    ]):
        public = service.search(scope="all", preview=False)
        assert all(record["id"] != "draft-only" for record in public["results"])
        private = service.search(scope="all", source="naked_bible_podcast", preview=True, limit=1)
        assert any(record["id"] == "draft-only" and record["draft_only"] for record in private["results"])
        assert private["sources"][-1]["draft_only"] is True
        with pytest.raises(UnifiedResearchError):
            service.search(
                scope="all", source="naked_bible_podcast", preview=False,
                cursor=private["pagination"]["next_cursor"],
            )

    gated = UnifiedResearchService(narrative_service=FakeNarrativeService(projection), study_db_path="/nonexistent/bhf/unused.sqlite")
    with pytest.raises(UnifiedResearchError):
        gated.search(scope="all", preview=True)


def test_public_general_collections_do_not_reveal_draft_counts():
    result = _service([]).search(scope="general_research", preview=False)
    assert result["results"] == []
    assert result["completeness"] == "unknown"
    source = result["sources"][0]
    assert source["status"] == "unavailable"
    assert source["total_matching_records"] is None
    assert "returned_records" not in source or source["returned_records"] == 0


def test_continuation_cursor_cannot_be_reused_for_different_query():
    items = [_item("ckl", f"ckl:{index}", "Revelation 4:1-11") for index in range(25)]
    service = _service(items)
    first = service.search(scope="passage", book="Revelation", chapter=4, limit=10)
    with pytest.raises(UnifiedResearchError, match="does not match"):
        service.search(scope="passage", book="Revelation", chapter=4, subject="language_text", cursor=first["pagination"]["next_cursor"])


def test_archaeology_adapter_returns_more_than_the_old_eight_record_limit():
    items = [
        {
            "id": f"item-{index:02d}", "name": f"Item {index:02d}", "item_type": "inscription",
            "scripture_links": [{"book": "Psalm", "chapter": 82, "verse_start": 1, "verse_end": 8, "relationship_type": "historical_context"}],
        }
        for index in range(12)
    ]
    with patch("bhf_agent.archaeology_resolver.list_archaeology_sites", return_value=[]), patch(
        "bhf_agent.archaeology_resolver.list_archaeology_items", return_value=items
    ):
        result = resolve_archaeology_evidence(book="Psalm", chapter=82, verse_start=1, verse_end=8, limit=100)
    assert len(result["archaeological_items"]) == 12
    assert result["total_match_count"] == 12
    assert result["has_more"] is False


def test_unified_passage_retrieval_continues_past_the_100_record_archaeology_cap():
    records = [
        {
            "id": f"arch-{index:03d}", "title": f"Archaeology {index:03d}", "item_type": "inscription",
            "matched_scripture_links": [{
                "book": "Psalm", "chapter": 82, "verse_start": 1, "verse_end": 8,
                "relationship_type": "historical_context",
            }],
        }
        for index in range(103)
    ]

    class PagedArchaeology:
        def for_passage(self, *, offset=0, limit=100, **_kwargs):
            rows = records[offset:offset + limit]
            return {
                "archaeological_items": rows,
                "total_match_count": len(records),
                "has_more": offset + len(rows) < len(records),
            }

    service = _service([], archaeology_status="partial")
    with patch("bhf_web.services.unified_research.ArchaeologyService", return_value=PagedArchaeology()):
        result = service.search(scope="passage", book="Psalm", chapter=82, verse_start=1, verse_end=8, limit=50)
        assert result["completeness"] == "complete"
        assert result["total_matching_records"] == 103
        assert len(result["results"]) == 50
        archaeology = next(source for source in result["sources"] if source["id"] == "archaeology")
        assert archaeology["total_matching_records"] == 103
        seen = [record["record_identity"] for record in result["results"]]
        cursor = result["pagination"]["next_cursor"]
        while cursor:
            page = service.search(scope="passage", book="Psalm", chapter=82, verse_start=1, verse_end=8, cursor=cursor, limit=50)
            seen.extend(record["record_identity"] for record in page["results"])
            cursor = page["pagination"]["next_cursor"]
    assert len(seen) == len(set(seen)) == 103


def test_unified_general_library_pages_past_100_archaeology_catalog_records():
    rows = [
        {"id": f"arch-{index:03d}", "title": f"Archaeology {index:03d}", "item_type": "artifact", "scripture_links": []}
        for index in range(123)
    ]

    class PagedCatalog:
        def catalog_count(self):
            return len(rows)

        def search(self, *, limit=100, offset=0, **_kwargs):
            return rows[offset:offset + limit]

    service = _service([])
    service.narrative_service.canonical_library_provider = lambda: SimpleNamespace(objects_by_id={})
    with patch("bhf_web.services.unified_research.ArchaeologyService", return_value=PagedCatalog()), patch(
        "bhf_web.services.unified_research.get_biblical_place_markers", return_value=[]
    ), patch("bhf_web.services.unified_research.get_map_routes", return_value=[]):
        result = service.search(scope="all", limit=50)
        seen = [record["record_identity"] for record in result["results"]]
        cursor = result["pagination"]["next_cursor"]
        while cursor:
            page = service.search(scope="all", cursor=cursor, limit=50)
            seen.extend(record["record_identity"] for record in page["results"])
            cursor = page["pagination"]["next_cursor"]

    assert result["completeness"] == "complete"
    assert result["total_matching_records"] == 123
    assert len(seen) == len(set(seen)) == 123


def test_unified_passage_retains_known_archaeology_records_when_a_later_page_fails():
    rows = [
        {
            "id": f"arch-{index:03d}", "title": f"Archaeology {index:03d}", "item_type": "inscription",
            "matched_scripture_links": [{
                "book": "Isaiah", "chapter": 6, "verse_start": 1, "verse_end": 8,
                "relationship_type": "historical_context",
            }],
        }
        for index in range(100)
    ]

    class FailingPagedArchaeology:
        def for_passage(self, *, offset=0, **_kwargs):
            if offset:
                raise OSError("second page is unavailable")
            return {"archaeological_items": rows, "total_match_count": 120, "has_more": True}

    service = _service([], archaeology_status="partial")
    with patch("bhf_web.services.unified_research.ArchaeologyService", return_value=FailingPagedArchaeology()):
        result = service.search(scope="passage", book="Isaiah", chapter=6, verse_start=1, verse_end=8)

    archaeology = next(source for source in result["sources"] if source["id"] == "archaeology")
    assert result["completeness"] == "partial"
    assert result["total_matching_records"] is None
    assert archaeology["status"] == "failed"
    assert archaeology["returned_records"] == 100
    with patch("bhf_web.services.unified_research.ArchaeologyService", return_value=FailingPagedArchaeology()):
        cursor = ""
        observed = []
        while True:
            page = service.search(
                scope="passage", book="Isaiah", chapter=6, verse_start=1, verse_end=8,
                cursor=cursor, limit=20,
            )
            observed.extend(record["id"] for record in page["results"] if record["source_id"] == "archaeology")
            cursor = page["pagination"]["next_cursor"]
            if not cursor:
                break
    assert len(observed) == len(set(observed)) == 100


def test_narrative_archaeology_completeness_uses_total_matches_at_the_25_result_boundary():
    for total, expected in ((25, "complete"), (26, "partial")):
        service = NarrativeExplorerService(
            study_db_path="/nonexistent/bhf/unused.sqlite",
            canonical_library_provider=lambda: None,
        )
        result = {
            "archaeological_items": [{"id": str(index)} for index in range(min(total, 25))],
            "total_match_count": total,
        }
        with patch("bhf_web.services.narrative_explorer.require_current_study_database"), patch(
            "bhf_web.services.narrative_explorer.ArchaeologyService",
            return_value=SimpleNamespace(for_passage=lambda **_kwargs: result),
        ):
            lookup = service._lookup_archaeology(
                book="Psalm", chapter=82, verse_start=1, verse_end=8, passage_text="",
            )
        assert lookup.query_status == expected
        assert len(lookup.records) == min(total, 25)
