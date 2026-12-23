"""G5A Genesis 26–30 isolation, provenance, and applicability checks."""

from __future__ import annotations

import json
from pathlib import Path

from framework.canonical_library.loader import CanonicalLibrary
from tests.support.ckl import shared_canonical_library
from framework.canonical_library.schema import validate_base_object


ROOT = Path(__file__).resolve().parents[1]
CKL_ROOT = ROOT / "framework/canonical_library"
ARTIFACTS = ROOT / ".bhf-data/bhf-commentary-candidates/genesis-g5a-isaac-jacob-transition-evidence-expansion"
OBJECT_ID = "genesis-isaac-jacob-transition-context"
OBJECT_PATH = CKL_ROOT / "objects/cultural_background/genesis-isaac-jacob-transition-context.json"
TARGET_CHAPTERS = {f"Genesis {chapter}" for chapter in range(26, 31)}
CONTROLS = {
    "Genesis 1", "Genesis 5", "Genesis 6", "Genesis 9", "Genesis 10", "Genesis 11",
    "Genesis 12", "Genesis 15", "Genesis 17", "Genesis 18", "Genesis 22", "Genesis 25",
    "Genesis 31", "Genesis 34", "Genesis 36", "Genesis 50", "Isaiah 36", "Acts 16",
    "Revelation 18", "Exodus 25", "1 Kings 6", "Revelation 12",
}


def _read(path: Path):
    return json.loads(path.read_text())


_LIBRARY = None


def _library():
    global _LIBRARY
    if _LIBRARY is None:
        _LIBRARY = shared_canonical_library(CKL_ROOT)
    return _LIBRARY


def test_g5a_object_and_candidate_queue_are_passage_scoped():
    library = _library()
    assert OBJECT_PATH.is_file()
    obj = library.objects_by_id[OBJECT_ID]
    production = _read(OBJECT_PATH)
    packet = _read(ARTIFACTS / "g5a-candidate-evidence.json")
    production_items = {item["id"]: item for item in production["evidence_items"]}
    candidate_items = {
        candidate["evidence_item"]["id"]: candidate["evidence_item"]
        for candidate in packet["candidates"]
    }

    assert obj.type == "cultural_background"
    assert validate_base_object(production, path=OBJECT_PATH)
    assert packet["candidate_count"] == len(packet["candidates"]) == len(candidate_items) == 51
    assert set(candidate_items) <= set(production_items)
    production_source_ids = {source.id for source in obj.sources}
    for item in candidate_items.values():
        assert item["title"] and item["description"] and item["passage_relevance"]
        assert item["source_ids"] and set(item["source_ids"]) <= production_source_ids
        assert item["scripture_references"]
        assert all(ref["relationship"] == "direct" for ref in item["scripture_references"])
        assert all(
            ref["reference"].startswith(tuple(f"Genesis {chapter}:" for chapter in range(26, 31)))
            for ref in item["scripture_references"]
        )
    assert packet["candidate_replay"]["result"] == "PASS"
    assert packet["candidate_replay"]["changed_chapters"] == sorted(
        TARGET_CHAPTERS, key=lambda value: int(value.rsplit(" ", 1)[1])
    )

    for item in production["evidence_items"]:
        assert item["source_ids"]
        assert set(item["source_ids"]) <= {source.id for source in obj.sources}
        assert item["scripture_references"]
        assert all(ref["relationship"] == "direct" for ref in item["scripture_references"])
        assert all(
            ref["reference"].startswith(tuple(f"Genesis {chapter}:" for chapter in range(26, 31)))
            for ref in item["scripture_references"]
        )

    for chapter in range(26, 31):
        selected = library.retrieve_evidence_items(
            "Isaac Jacob", [OBJECT_ID],
            scripture_references=[f"Genesis {chapter}"], limit_per_object=100,
        )
        selected_ids = {item.evidence_id for item in selected[OBJECT_ID]}
        chapter_ids = {
            item_id
            for item_id, item in production_items.items()
            if any(
                ref["reference"].startswith(f"Genesis {chapter}:")
                for ref in item["scripture_references"]
            )
        }
        assert chapter_ids <= selected_ids


def test_g5a_sources_are_local_and_historical_owner_rows_are_unchanged():
    library = _library()
    obj = library.objects_by_id[OBJECT_ID]
    audit = _read(ARTIFACTS / "g5a-source-ownership-audit.json")
    assert audit["existing_historical_source_owner_rows_changed"] == 0
    assert audit["post_apply_audit"]["result"] == "PASS"

    fields = ("title", "author", "publisher", "year", "locator", "url", "source_type")
    for alias in audit["source_aliases"]:
        local = next(source for source in obj.sources if source.id == alias["local_source_id"])
        historical = next(
            source
            for other_id, other in library.objects_by_id.items()
            if other_id != OBJECT_ID
            for source in other.sources
            if source.id == alias["historical_source_id"]
        )
        assert all(getattr(local, field) == getattr(historical, field) for field in fields)
        assert alias["historical_source_id"] in local.notes
        assert "same publication/work" in local.notes or "same work" in local.notes

    local_ids = {source.id for source in obj.sources}
    historical_ids = {
        source.id
        for other_id, other in library.objects_by_id.items()
        if other_id != OBJECT_ID
        for source in other.sources
    }
    assert local_ids.isdisjoint(historical_ids)


def test_g5a_links_are_one_way_and_comparative_reception_is_context_only():
    library = _library()
    obj = library.objects_by_id[OBJECT_ID]
    audit = _read(ARTIFACTS / "g5a-comparative-applicability-audit.json")
    assert audit["result"] == "PASS"
    assert audit["comparative_or_later_passages_used_as_applicability_anchors"] == []
    assert audit["reverse_applicability_created"] is False
    assert {
        int(ref.reference.split()[1].split(":")[0])
        for ref in obj.scripture_references
    } == set(range(26, 31))
    assert all(target.id in library.objects_by_id for target in obj.related_objects)
    assert not any(
        relationship.id == OBJECT_ID
        for other_id, other in library.objects_by_id.items()
        if other_id != OBJECT_ID
        for relationship in other.related_objects
    )


def test_g5a_exact_chapter_impact_contract_remains_recorded():
    _library()
    impact = _read(ARTIFACTS / "g5a-chapter-impact.json")
    post = _read(ARTIFACTS / "g5a-post-apply-validation.json")
    assert impact["base_chapter_count"] == 1189
    assert post["changed_chapters"] == sorted(
        TARGET_CHAPTERS, key=lambda value: int(value.rsplit(" ", 1)[1])
    )
    assert post["whole_corpus_exact_set_pass"] is True
    assert set(post["controls"]) == CONTROLS
    assert all(post["controls"].values())

    assert all(row.get("evidence_hash") for row in impact["control_identities"].values())
