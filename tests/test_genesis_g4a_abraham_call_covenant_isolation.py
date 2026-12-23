"""G4A Genesis 12–17 isolation, provenance, and applicability checks."""

from __future__ import annotations

import json
from pathlib import Path

from framework.canonical_library.loader import CanonicalLibrary
from tests.support.ckl import shared_canonical_library


ROOT = Path(__file__).resolve().parents[1]
CKL_ROOT = ROOT / "framework/canonical_library"
ARTIFACTS = ROOT / ".bhf-data/bhf-commentary-candidates/genesis-g4a-abraham-call-covenant-evidence-expansion"
OBJECT_ID = "genesis-abraham-call-covenant-context"
OBJECT_PATH = CKL_ROOT / "objects/cultural_background/genesis-abraham-call-covenant-context.json"
TARGET_CHAPTERS = {f"Genesis {chapter}" for chapter in range(12, 18)}


def _read(path: Path):
    return json.loads(path.read_text())


_LIBRARY = None


def _library():
    global _LIBRARY
    if _LIBRARY is None:
        _LIBRARY = shared_canonical_library(CKL_ROOT)
    return _LIBRARY


def test_g4a_object_and_candidate_queue_are_passage_scoped():
    library = _library()
    assert OBJECT_PATH.is_file()
    obj = library.objects_by_id[OBJECT_ID]
    production = _read(OBJECT_PATH)
    packet = _read(ARTIFACTS / "g4a-candidate-evidence.json")
    production_items = {item["id"]: item for item in production["evidence_items"]}
    candidate_items = {
        candidate["evidence_item"]["id"]: candidate["evidence_item"]
        for candidate in packet["candidates"]
    }

    assert obj.type == "cultural_background"
    assert len(obj.evidence_items) == 46
    assert {item.id for item in obj.evidence_items}.isdisjoint(
        item.id for item in library.objects_by_id["genesis"].evidence_items
    )
    assert packet["candidate_count"] == len(packet["candidates"]) == len(candidate_items) == 46
    assert set(candidate_items) <= set(production_items)
    production_source_ids = {source.id for source in obj.sources}
    for item in candidate_items.values():
        assert item["title"] and item["description"] and item["passage_relevance"]
        assert item["source_ids"] and set(item["source_ids"]) <= production_source_ids
        assert item["scripture_references"]
        assert all(ref["relationship"] == "direct" for ref in item["scripture_references"])
        assert all(
            ref["reference"].startswith(tuple(f"Genesis {chapter}:" for chapter in range(12, 18)))
            for ref in item["scripture_references"]
        )
    assert packet["candidate_replay"]["result"] == "PASS"
    assert packet["candidate_replay"]["changed_chapters"] == sorted(
        TARGET_CHAPTERS, key=lambda value: int(value.rsplit(" ", 1)[1])
    )

    allowed = {f"Genesis {chapter}:" for chapter in range(12, 18)}
    for item in production["evidence_items"]:
        assert item["source_ids"]
        assert set(item["source_ids"]) <= {source.id for source in obj.sources}
        assert item["scripture_references"]
        assert all(ref["relationship"] == "direct" for ref in item["scripture_references"])
        assert all(ref["reference"].startswith(tuple(allowed)) for ref in item["scripture_references"])

    for chapter in range(12, 18):
        selected = library.retrieve_evidence_items(
            "Abraham covenant", [OBJECT_ID],
            scripture_references=[f"Genesis {chapter}"], limit_per_object=100,
        )
        selected_ids = {item.evidence_id for item in selected[OBJECT_ID]}
        chapter_ids = {
            item_id
            for item_id in production_items
            if any(ref["reference"].startswith(f"Genesis {chapter}:") for ref in production_items[item_id]["scripture_references"])
        }
        assert chapter_ids <= selected_ids


def test_g4a_sources_are_local_and_historical_owner_rows_are_unchanged():
    library = _library()
    obj = library.objects_by_id[OBJECT_ID]
    audit = _read(ARTIFACTS / "g4a-source-ownership-audit.json")
    assert audit["existing_historical_source_owner_rows_changed"] == 0
    assert audit["post_apply_audit"]["result"] == "PASS"
    assert len(obj.sources) == 17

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


def test_g4a_links_are_one_way_and_comparative_reception_is_context_only():
    library = _library()
    obj = library.objects_by_id[OBJECT_ID]
    audit = _read(ARTIFACTS / "g4a-comparative-applicability-audit.json")
    assert audit["result"] == "PASS"
    assert audit["comparative_or_later_passages_used_as_applicability_anchors"] == []
    assert audit["reverse_applicability_created"] is False
    assert {ref.reference for ref in obj.scripture_references} == {
        "Genesis 12:1-20",
        "Genesis 13:1-18",
        "Genesis 14:1-24",
        "Genesis 15:1-21",
        "Genesis 16:1-16",
        "Genesis 17:1-27",
    }
    assert all(target.id in library.objects_by_id for target in obj.related_objects)
    assert not any(
        relationship.id == OBJECT_ID
        for other_id, other in library.objects_by_id.items()
        if other_id != OBJECT_ID
        for relationship in other.related_objects
    )


def test_g4a_exact_chapter_impact_contract_remains_recorded():
    _library()
    impact = _read(ARTIFACTS / "g4a-chapter-impact.json")
    post = _read(ARTIFACTS / "g4a-post-apply-validation.json")
    assert impact["base_chapter_count"] == 1189
    assert post["changed_chapters"] == sorted(
        TARGET_CHAPTERS, key=lambda value: int(value.rsplit(" ", 1)[1])
    )
    assert post["whole_corpus_exact_set_pass"] is True
    assert all(post["controls"].values())

    assert set(post["controls"]) >= {"Genesis 1", "Genesis 5", "Genesis 6"}
