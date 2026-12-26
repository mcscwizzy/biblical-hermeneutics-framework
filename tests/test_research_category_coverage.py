"""Regression coverage for research category/discovery consistency.

Public Naked Bible observations are fetched by the Unified Research Library.
They must also appear in the appropriate Narrative Explorer categories, with
the same subject classification, Scripture scope, provenance, and review
qualifications preserved.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from bhf_agent.presentation.narrative_explorer import DomainLookup, validate_projection
from bhf_agent.presentation.references import references_overlap
from bhf_web.services.naked_bible import public_observations
from bhf_web.services.narrative_explorer import NarrativeExplorerService
from bhf_web.services.research_subjects import narrative_section_ids
from bhf_web.services.research_trails import ResearchTrailService
from bhf_web.services.unified_research import UnifiedResearchService

PUBLIC_BETA_PATH = Path(__file__).resolve().parents[1] / "bhf_web/data/naked_bible_public_beta.json"

JOHN_10_CHAPTER_IDS = [
    "nbp109-draft-01",
    "nbp147-draft-01",
    "nbp341-draft-01",
    "nbp349-draft-01",
]
JOHN_10_34_IDS = ["nbp109-draft-01", "nbp349-draft-01"]

REPRESENTATIVE_PASSAGES = [
    ("Genesis", 6, 31),
    ("Deuteronomy", 32, 47),
    ("Psalm", 82, 26),
    ("Isaiah", 6, 4),
    ("John", 10, 4),
]


class _EmptyLibrary:
    objects_by_id: dict[str, object] = {}

    def retrieve_by_scripture_reference(self, *_args, **_kwargs):
        return []


def _empty_lookup(domain: str):
    return lambda **_kwargs: DomainLookup(domain, records=(), query_status="complete")


def _narrative_service() -> NarrativeExplorerService:
    return NarrativeExplorerService(
        study_db_path="/nonexistent/bhf/research-category-coverage.sqlite",
        canonical_library_provider=lambda: _EmptyLibrary(),
        maps_lookup_provider=_empty_lookup("maps"),
        archaeology_lookup_provider=_empty_lookup("archaeology"),
    )


def _unified_library(service: NarrativeExplorerService | None = None) -> UnifiedResearchService:
    return UnifiedResearchService(
        narrative_service=service or _narrative_service(),
        study_db_path="/nonexistent/bhf/research-category-coverage.sqlite",
    )


def _naked_bible_items(payload: dict) -> dict[str, dict]:
    return {item["id"]: item for item in payload["items"] if item.get("domain") == "naked_bible"}


def _unified_naked_bible(result: dict) -> dict[str, dict]:
    return {
        record["id"]: record
        for record in result["results"]
        if record.get("source_id") == "naked_bible_podcast"
    }


@pytest.mark.parametrize(("book", "chapter", "expected_count"), REPRESENTATIVE_PASSAGES)
def test_unified_naked_bible_records_remain_discoverable_in_narrative_explorer_categories(
    book: str,
    chapter: int,
    expected_count: int,
) -> None:
    service = _narrative_service()
    projection = service.build(book, chapter)
    validate_projection(projection)

    unified_result = _unified_library(service).search(
        scope="passage", book=book, chapter=chapter, limit=100,
    )
    unified = _unified_naked_bible(unified_result)
    projected = _naked_bible_items(projection)

    assert len(unified) == expected_count
    assert {f"naked_bible:{record_id}" for record_id in unified} == set(projected)

    section_by_id = {section["id"]: section for section in projection["sections"]}
    item_ids = {item["id"] for item in projection["items"]}
    assert all(item_id in item_ids for section in projection["sections"] for item_id in section["item_ids"])

    for record_id, record in unified.items():
        item = projected[f"naked_bible:{record_id}"]
        assert item["section_ids"] == list(narrative_section_ids(record["subject_ids"])), record_id
        assert item["section_ids"], record_id
        for section_id in item["section_ids"]:
            section = section_by_id[section_id]
            assert item["id"] in section["item_ids"], (record_id, section_id)
            assert section["state"] in {"available", "partial"}

        # Publication eligibility, review labels, and recorded scholarly
        # qualifications are preserved and are limited to public beta records.
        metadata = item["source_metadata"]
        assert item["review_status"] == "draft", record_id
        assert item["content_status"] in {"public_beta", "community_review"}, record_id
        assert item["human_review_required"] is True, record_id
        assert metadata["review_label"] == record["review_label"], record_id
        assert metadata["beta_disclosure"] == record["beta_disclosure"], record_id
        assert metadata["publication_status"] == record["publication_status"], record_id
        if record.get("qualifications"):
            assert metadata["interpretive_qualifications"] == record["qualifications"], record_id
        assert metadata["interpretive_qualifications"] == record.get("qualifications", metadata["interpretive_qualifications"]), record_id

        # Citable provenance is projected as available bibliographic details.
        assert item["sources"], record_id
        for source in item["sources"]:
            assert source["details_available"] is True, record_id
            bibliography = source["bibliographic_details"]
            assert bibliography["title"] and bibliography["author"] and bibliography["locator"], record_id

        # Recorded Scripture relationship scope and review/grounding metadata
        # are retained on the projected anchor rather than flattened.
        projected_anchors = item["applicable_passage_anchors"]
        for reference in record["references"]:
            matching = [
                anchor for anchor in projected_anchors
                if anchor.get("reference") == reference.get("reference")
                and anchor.get("relationship") == reference.get("relationship")
            ]
            assert matching, (record_id, reference.get("reference"))
            anchor = matching[0]
            assert anchor.get("relationship_scope") == reference.get("scope"), record_id
            assert anchor.get("association_status") == reference.get("association_status"), record_id
            assert anchor.get("review_label") == reference.get("review_label"), record_id
            assert anchor.get("grounding_status") == reference.get("grounding_status"), record_id

    coverage = {entry["domain"]: entry for entry in projection["coverage"]}
    assert coverage["naked_bible"]["query_status"] == "complete"
    assert coverage["naked_bible"]["state"] == "available"
    assert coverage["naked_bible"]["projected_item_count"] == len(projected)

    # No withheld or editorial-only Naked Bible record is exposed.
    public_ids = {observation["id"] for observation in public_observations()}
    assert all(item["object_id"] in public_ids for item in projected.values())


def test_john_10_chapter_verse_scope_and_multiple_categories_are_preserved() -> None:
    service = _narrative_service()

    chapter = service.build("John", 10)
    chapter_items = _naked_bible_items(chapter)
    assert {item["object_id"] for item in chapter_items.values()} == set(JOHN_10_CHAPTER_IDS)
    assert chapter_items["naked_bible:nbp109-draft-01"]["section_ids"] == ["divine_council_cosmic_geography"]
    assert chapter_items["naked_bible:nbp147-draft-01"]["section_ids"] == [
        "biblical_narrative", "themes_biblical_connections",
    ]
    assert chapter_items["naked_bible:nbp341-draft-01"]["section_ids"] == [
        "biblical_narrative", "people_events_relationships",
    ]
    assert chapter_items["naked_bible:nbp349-draft-01"]["section_ids"] == ["biblical_narrative"]

    verse = service.build("John", 10, verse_start=34, verse_end=34)
    validate_projection(verse)
    verse_items = _naked_bible_items(verse)
    assert {item["object_id"] for item in verse_items.values()} == set(JOHN_10_34_IDS)
    nbp109 = verse_items["naked_bible:nbp109-draft-01"]
    anchor = nbp109["applicable_passage_anchors"][0]
    assert anchor["reference"] == "John 10:22-39"
    assert anchor["relationship_scope"] == "partial_chapter"
    assert anchor["association_status"] == "confirmed"
    assert "not formally reviewed" in anchor["review_label"]

    # A verse outside the recorded partial-chapter anchors is not returned.
    outside = service.build("John", 10, verse_start=2, verse_end=4)
    outside_items = _naked_bible_items(outside)
    assert {item["object_id"] for item in outside_items.values()} == {"nbp341-draft-01"}

    # Unified chapter/verse discovery agrees with the categories for the same
    # chapter and verse selection.
    unified_chapter = _unified_library(service).search(scope="passage", book="John", chapter=10, limit=100)
    assert set(_unified_naked_bible(unified_chapter)) == set(JOHN_10_CHAPTER_IDS)
    unified_verse = _unified_library(service).search(
        scope="passage", book="John", chapter=10, verse_start=34, verse_end=34, limit=100,
    )
    assert set(_unified_naked_bible(unified_verse)) == set(JOHN_10_34_IDS)


def test_noncontiguous_unified_selection_and_narrative_continuous_range_remain_distinct() -> None:
    service = _narrative_service()
    unified = _unified_library(service).search(
        scope="passage", book="Genesis", chapter=6,
        verse_start=1, verse_end=6, selected_verses="1,6", limit=100,
    )
    unified_ids = set(_unified_naked_bible(unified))
    assert "nbp463-draft-01" in unified_ids  # Genesis 6:6
    assert "nbp106-draft-01" not in unified_ids  # Genesis 6:4 only
    assert "nbp244-draft-01" in unified_ids  # full-chapter anchor

    # Narrative Explorer uses its existing continuous range min..max and
    # discloses that range in the UI; it includes the selected verses and the
    # intervening verse.
    projection = service.build("Genesis", 6, verse_start=1, verse_end=6)
    projected_ids = {item["object_id"] for item in _naked_bible_items(projection).values()}
    assert "nbp463-draft-01" in projected_ids
    assert "nbp106-draft-01" in projected_ids
    assert "nbp244-draft-01" in projected_ids


def test_trail_steps_are_not_treated_as_passage_evidence_without_scripture_relationships() -> None:
    service = _narrative_service()
    projection = service.build("Genesis", 6)
    projected_ids = {item["object_id"] for item in _naked_bible_items(projection).values()}
    observations = {observation["id"]: observation for observation in public_observations()}
    trail = ResearchTrailService().trail_detail("opus-trail-03-watchers-nephilim-giants")

    anchored_steps: set[str] = set()
    unanchored_steps: set[str] = set()
    for step in trail["steps"]:
        observation = observations.get(step["observation_id"])
        if observation is None:
            continue
        overlaps = any(
            references_overlap("Genesis 6", relationship.get("reference", ""))
            for relationship in observation.get("scripture_relationships", [])
        )
        (anchored_steps if overlaps else unanchored_steps).add(observation["id"])

    assert anchored_steps
    assert unanchored_steps
    assert anchored_steps <= projected_ids
    assert projected_ids.isdisjoint(unanchored_steps)
    assert "nbp097-draft-01" in anchored_steps
    assert {"nbp090-draft-01", "nbp283-amalek-giant-clan-context", "nbp410-draft-01"} <= unanchored_steps


def test_pagination_does_not_drop_naked_bible_category_coverage() -> None:
    service = _narrative_service()
    library = _unified_library(service)
    seen: list[str] = []
    cursor = ""
    pages = 0
    while True:
        result = library.search(
            scope="passage", book="Genesis", chapter=6, cursor=cursor, limit=10,
        )
        seen.extend(record["id"] for record in _unified_naked_bible(result).values())
        pages += 1
        cursor = result["pagination"]["next_cursor"]
        if not cursor:
            break
    assert pages == 4
    assert len(seen) == len(set(seen)) == 31
    projection = service.build("Genesis", 6)
    assert {item["object_id"] for item in _naked_bible_items(projection).values()} == set(seen)
