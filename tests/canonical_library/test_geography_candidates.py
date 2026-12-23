from __future__ import annotations

import json
import hashlib
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from framework.canonical_library.geography_candidates import build_geography_candidate_queue, _typed_targets
from framework.canonical_library.loader import CanonicalLibrary
from framework.canonical_library.expansion import apply_candidate_queue
from framework.canonical_library.expansion import _validate_bootstrap_provenance
from framework.canonical_library.expansion import CandidateValidation, CanonicalStructuralDuplicateConflict
from framework.canonical_library.schema import validate_object
from tools import ckl_geography_candidate_dry_run as dry_run_tool
from tools.ckl_geography_candidate_dry_run import _apply_decisions, _report


ROOT = Path(__file__).resolve().parents[2]
QUEUE_PATH = ROOT / "docs" / "ckl-geography-pilot-source-lock.json"
PILOT_SNAPSHOT_PATH = ROOT / "docs" / "ckl-geography-pilot-candidates.json"
PRE_APPLY_BOOTSTRAP_IDS = frozenset({
    "socoh-1", "azekah", "abana", "pharpar", "italy", "myra", "cyprus",
    "cnidus", "crete", "fair-havens", "lasea", "sychar", "archelaus", "judah-territory",
})


class _PreApplyLibrary:
    """Expose the CKL snapshot before the geography pilot bootstrap entities existed."""

    def __init__(self, base: CanonicalLibrary) -> None:
        self._base = base
        self._objects_by_id = {
            object_id: obj
            for object_id, obj in base.objects_by_id.items()
            if object_id not in PRE_APPLY_BOOTSTRAP_IDS
        }

    def __getattr__(self, name: str):
        return getattr(self._base, name)

    @property
    def objects_by_id(self):
        return self._objects_by_id

    def source_path_for(self, object_id: str):
        if object_id in PRE_APPLY_BOOTSTRAP_IDS:
            return None
        return self._base.source_path_for(object_id)


def _queue() -> dict[str, object]:
    return json.loads(QUEUE_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def library() -> CanonicalLibrary:
    return _PreApplyLibrary(CanonicalLibrary().load())


@pytest.fixture(scope="module")
def result(library: CanonicalLibrary) -> dict[str, object]:
    return build_geography_candidate_queue(
        _queue(),
        library=library,
        root=ROOT,
    )


def test_builds_only_locked_candidates_for_eligible_chapters(result: dict[str, object]) -> None:
    records = result["candidates"]
    assert len(records) == 28
    assert {item["source_lock_status"] for item in records} == {"LOCKED"}
    assert {item["chapter_reference"] for item in records}.isdisjoint(
        {"Zechariah 2", "Mark 5", "Psalms 76", "Revelation 18", "Acts 16"}
    )
    assert {item["source_lock_id"] for item in records}.isdisjoint(
        {
            "genesis-34-shechem-person-place-conflation",
            "judges-20-bethel-campaign-movement",
            "acts-27-shipwreck-island-identification",
        }
    )


def test_preserves_locks_anchors_and_temporal_scope_in_accepted_candidate(result: dict[str, object]) -> None:
    candidate = next(
        item
        for item in result["candidates"]
        if item["source_lock_id"] == "matthew-2-bethlehem-judea-territory"
    )

    assert candidate["outcome"] == "NEW"
    assert candidate["source_locks"] == [
        {
            "source_id": "ckl-matthew-primary",
            "locator": "Matthew 2:1",
            "support_type": "direct-textual",
        },
        {
            "source_id": "openbible-geocoding-data",
            "locator": "records openbible-a112427 and openbible-a149f13; https://www.openbible.info/geo/atlas/bethlehem-1 and /judea-1",
            "support_type": "entity-identification-and-occurrence",
        },
    ]
    evidence = candidate["candidate_payload"]["evidence_item"]
    assert evidence["temporal_scope"] == candidate["temporal_scope"]
    assert evidence["scripture_references"] == [
        {
            "reference": "Matthew 2:1",
            "relationship": "direct",
            "temporal_relation": "unknown",
            "relevance_rationale": candidate["material_relevance"],
            "weight": 10,
        }
    ]
    assert evidence["related_objects"] == [
        {
            "id": "judea-1",
            "relationship": "located-in",
            "weight": 10,
            "notes": "ckl-matthew-primary @ Matthew 2:1 (direct-textual); openbible-geocoding-data @ records openbible-a112427 and openbible-a149f13; https://www.openbible.info/geo/atlas/bethlehem-1 and /judea-1 (entity-identification-and-occurrence)",
        }
    ]


def test_typed_families_cover_all_eight_locked_claims(result: dict[str, object]) -> None:
    by_id = {item["source_lock_id"]: item for item in result["candidates"]}
    typed = set(by_id) - set(json.loads((ROOT / "tests/fixtures/canonical_library/geography_original_20_payload_hashes.json").read_text()))
    assert len(typed) == 8
    assert {by_id[item]["outcome"] for item in typed} == {"NEW"}
    assert all(by_id[item]["candidate_payload"]["evidence_item"]["evidence_targets"] for item in typed)
    assert {item["id"] for record in typed for item in by_id[record]["candidate_payload"]["entity_bootstraps"]} == {
        "socoh-1", "azekah", "abana", "pharpar", "italy", "myra", "cyprus",
        "cnidus", "crete", "fair-havens", "lasea", "sychar", "archelaus", "judah-territory",
    }


def test_pilot_bootstrap_identities_match_their_locked_designations(result: dict[str, object]) -> None:
    bootstraps = [
        (bootstrap, record["candidate_payload"])
        for record in result["candidates"]
        for bootstrap in record.get("candidate_payload", {}).get("entity_bootstraps", [])
    ]
    assert len(bootstraps) == 14
    for raw, candidate in bootstraps:
        _validate_bootstrap_provenance(validate_object(raw), candidate)


def test_person_bootstrap_rejects_renamed_canonical_title(result: dict[str, object]) -> None:
    record = next(item for item in result["candidates"] if item["source_lock_id"] == "matthew-2-archelaus-judea-administration")
    candidate = deepcopy(record["candidate_payload"])
    bootstrap = candidate["entity_bootstraps"][0]
    bootstrap["title"] = "Fictional Ruler"
    bootstrap["aliases"] = ["Fictional Ruler in Matthew 2:22"]

    with pytest.raises(ValueError, match="bootstrap identity-binding"):
        _validate_bootstrap_provenance(validate_object(bootstrap), candidate)


def test_territory_bootstrap_requires_typed_canonical_title(result: dict[str, object]) -> None:
    record = next(item for item in result["candidates"] if item["source_lock_id"] == "ruth-1-bethlehem-judah-territory")
    candidate = deepcopy(record["candidate_payload"])
    bootstrap = candidate["entity_bootstraps"][0]
    bootstrap["title"] = "Judah"

    with pytest.raises(ValueError, match="bootstrap identity-binding"):
        _validate_bootstrap_provenance(validate_object(bootstrap), candidate)


def test_openbible_bootstrap_rejects_title_for_different_imported_place(result: dict[str, object]) -> None:
    record = next(item for item in result["candidates"] if item["source_lock_id"] == "1samuel-17-socoh-azekah-encampment")
    candidate = deepcopy(record["candidate_payload"])
    bootstrap = next(item for item in candidate["entity_bootstraps"] if item["id"] == "socoh-1")
    bootstrap["title"] = "Azekah"
    bootstrap["aliases"] = ["Azekah in 1 Samuel 17:1"]

    with pytest.raises(ValueError, match="bootstrap identity-binding"):
        _validate_bootstrap_provenance(validate_object(bootstrap), candidate)


def test_openbible_bootstrap_rejects_designation_not_in_imported_record(result: dict[str, object]) -> None:
    record = next(item for item in result["candidates"] if item["source_lock_id"] == "1samuel-17-socoh-azekah-encampment")
    candidate = deepcopy(record["candidate_payload"])
    bootstrap = next(item for item in candidate["entity_bootstraps"] if item["id"] == "socoh-1")
    bootstrap["title"] = "Fictional Place"
    bootstrap["aliases"] = ["Fictional Place in 1 Samuel 17:1"]
    designation = next(item for item in candidate["entity_designations"] if item["entity_id"] == "socoh-1")
    designation["label"] = "Fictional Place"
    candidate["locked_identity_claim"]["target"]["label"] = "Fictional Place and Azekah"

    with pytest.raises(ValueError, match="bootstrap identity-binding"):
        _validate_bootstrap_provenance(validate_object(bootstrap), candidate)


def test_openbible_bootstrap_accepts_imported_name_alias(result: dict[str, object]) -> None:
    record = next(item for item in result["candidates"] if item["source_lock_id"] == "1samuel-17-socoh-azekah-encampment")
    candidate = deepcopy(record["candidate_payload"])
    bootstrap = next(item for item in candidate["entity_bootstraps"] if item["id"] == "socoh-1")
    bootstrap["aliases"].append("Socoh 1")

    _validate_bootstrap_provenance(validate_object(bootstrap), candidate)


def test_territorial_entitlement_retains_among_israel_scope(result: dict[str, object]) -> None:
    record = next(item for item in result["candidates"] if item["source_lock_id"] == "numbers-18-levites-no-territorial-inheritance")
    target = record["candidate_payload"]["evidence_item"]["evidence_targets"][0]
    assert {"kind": "scope", "normalized_value": "among-israel"} in target["qualifiers"]


def test_typed_scripture_source_uses_exact_locked_locator(result: dict[str, object]) -> None:
    record = next(item for item in result["candidates"] if item["source_lock_id"] == "numbers-18-levites-no-territorial-inheritance")
    payload = record["candidate_payload"]
    assert any(source["locator"] == "Numbers 18:20, 23-24" and source["id"] in payload["evidence_item"]["source_ids"] for source in payload["source_records"])


def test_original_pilot_snapshot_payload_hashes_match_frozen_artifact() -> None:
    # The frozen hashes guard the untouched pilot snapshot. Current builder
    # output normalizes source support keys, so it is not compared here.
    frozen = json.loads((ROOT / "tests/fixtures/canonical_library/geography_original_20_payload_hashes.json").read_text())
    snapshot = json.loads(PILOT_SNAPSHOT_PATH.read_text())
    assert snapshot["queue_id"] == "ckl-geography-pilot-candidates"
    actual = {}
    for record in snapshot["candidates"]:
        if record["source_lock_id"] in frozen:
            payload = record["candidate_payload"]
            canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            actual[record["source_lock_id"]] = hashlib.sha256(canonical.encode()).hexdigest()
    assert actual == frozen


def test_sychar_requires_typed_field_target_and_bootstrap(result: dict[str, object]) -> None:
    record = next(item for item in result["candidates"] if item["source_lock_id"] == "john-4-sychar-well-near-jacob-field")
    assert record["outcome"] == "NEW"
    payload = record["candidate_payload"]
    assert {item["id"] for item in payload["entity_bootstraps"]} == {"sychar"}
    assert payload["evidence_item"]["evidence_targets"] == [{
        "kind": "value", "relationship": "near", "value_type": "geographic-feature",
        "normalized_value": "field", "display_value": "field Jacob gave to Joseph",
        "qualifiers": [
            {"kind": "attributed-giver", "entity_id": "jacob"},
            {"kind": "attributed-recipient", "entity_id": "joseph"},
        ],
    }]


@pytest.mark.parametrize(
    ("claim_id", "family", "mutate", "reason"),
    [
        ("acts-27-sidon-crete-maritime-itinerary", "maritime", lambda c: c["target"].update(label="Italy, Sidon, and Crete visited"), "malformed-maritime-sequence"),
        ("john-4-sychar-well-near-jacob-field", "field", lambda c: c["target"].update(label="Jacob's field somewhere"), "ambiguous-textual-field"),
        ("1samuel-17-socoh-azekah-encampment", "pair", lambda c: c["source_locks"][1].update(locator="record openbible-a39a6b9; https://www.openbible.info/geo/atlas/socoh-1 and /azekah"), "openbible-identity-unresolved"),
        ("matthew-2-archelaus-judea-administration", "person", lambda c: c["target"].update(label="an unnamed ruler"), "unregistered-person"),
    ],
)
def test_typed_grammar_rejects_unlocked_or_ambiguous_input(
    claim_id: str, family: str, mutate: object, reason: str,
) -> None:
    claim = deepcopy(next(
        claim for chapter in _queue()["chapters"] for claim in chapter["claims"]
        if claim["id"] == claim_id
    ))
    mutate(claim)
    with pytest.raises(ValueError, match=reason):
        _typed_targets(claim, family=family, library=None, root=ROOT)


def test_dry_run_uses_candidate_sources_without_writing_production_ckl(
    result: dict[str, object],
) -> None:
    # Bootstrap entities now exist in production, so the dry-run uses the
    # original non-bootstrap candidates to avoid a bootstrap id conflict.
    accepted = [
        item["candidate_payload"]
        for item in result["candidates"]
        if item["outcome"] == "NEW" and not item["candidate_payload"].get("entity_bootstraps")
    ]
    assert len(accepted) == 22
    before = {
        path.relative_to(ROOT).as_posix(): path.read_bytes()
        for path in (ROOT / "framework" / "canonical_library" / "objects").rglob("*.json")
    }

    transaction = apply_candidate_queue(
        ROOT / "framework" / "canonical_library",
        accepted,
        write=False,
    )

    assert transaction.wrote is False
    assert len(transaction.decisions) == len(accepted)
    assert sum(decision.accepted for decision in transaction.decisions) > 0
    after = {
        path.relative_to(ROOT).as_posix(): path.read_bytes()
        for path in (ROOT / "framework" / "canonical_library" / "objects").rglob("*.json")
    }
    assert after == before


def test_report_exposes_structured_duplicate_survivor_and_provenance() -> None:
    record = {
        "source_lock_id": "fixture-existing-duplicate", "outcome": "NEW",
        "target_ckl_object_id": "bethlehem-1", "scripture_anchors": [{"reference": "Ruth 1:1"}],
        "chapter_reference": "Ruth 1", "relationship_type": "near", "subject": {},
        "target": {}, "source_locks": [], "temporal_scope": {},
        "candidate_payload": {"evidence_item": {"temporal_scope": {}}},
    }
    decision = CandidateValidation(
        accepted=True, candidate={"source_lock_id": "fixture-existing-duplicate", "target_object_id": "bethlehem-1"},
        classification="duplicate-existing-provenance-merged",
        survivor_evidence_id="z-canonical", contributing_source_ids=["existing", "new"],
    )
    unrelated = CandidateValidation(
        accepted=True, candidate={"source_lock_id": "other-parent", "target_object_id": "sidon"},
        classification="duplicate-existing", survivor_evidence_id="z-canonical",
    )

    _apply_decisions([record], {"fixture-existing-duplicate": decision, "other-parent": unrelated})

    assert record["outcome"] == "DUPLICATE_EXISTING"
    assert record["dedup_result"] == "duplicate-existing-provenance-merged"
    assert record["survivor_evidence_id"] == "z-canonical"
    assert record["contributing_source_ids"] == ["existing", "new"]
    assert record["contributing_source_lock_ids"] == ["fixture-existing-duplicate"]


def test_report_preserves_conflict_details() -> None:
    record = {"source_lock_id": "fixture-conflict", "outcome": "NEW", "target_ckl_object_id": "bethlehem-1"}
    decision = CandidateValidation(
        accepted=False, candidate={"source_lock_id": "fixture-conflict"},
        reasons=["provenance-conflict"], classification="provenance-conflict",
        survivor_evidence_id="z-canonical",
        provenance_conflicts=[{"source_id": "same", "existing": {"locator": "Ruth 1:1"}, "candidate": {"locator": "Ruth 1:2"}}],
    )

    _apply_decisions([record], {"fixture-conflict": decision})

    assert record["outcome"] == "CONFLICTING"
    assert record["dedup_result"] == "provenance-conflict"
    assert record["survivor_evidence_id"] == "z-canonical"
    assert record["provenance_conflicts"][0]["source_id"] == "same"


def test_report_counts_staged_entities_and_provenance_merges() -> None:
    record = {
        "source_lock_id": "fixture-merge", "outcome": "DUPLICATE_EXISTING",
        "dedup_result": "duplicate-existing-provenance-merged",
        "transaction_classification": "duplicate-existing-provenance-merged",
        "validation_result": "PASS", "survivor_evidence_id": "z-canonical",
        "contributing_source_ids": ["existing", "new"],
        "contributing_source_lock_ids": ["fixture-merge"],
        "target_ckl_object_id": "bethlehem-1",
        "target_ckl_file": "framework/canonical_library/objects/places/bethlehem-1.json",
        "relationship_type": "near", "subject": {}, "target": {}, "source_locks": [],
        "temporal_scope": {}, "chapter_reference": "Ruth 1", "scripture_anchors": [],
        "candidate_payload": {"entity_bootstraps": [{"id": "new-place", "type": "place"}], "evidence_item": {"temporal_scope": {}}},
    }
    source_locks = {"chapters": [{"claims": [{"status": "LOCKED"}]}]}
    transaction = SimpleNamespace(
        changed_object_ids=["new-place", "bethlehem-1"],
        simulated_objects={"new-place": {}, "bethlehem-1": {}}, wrote=False,
    )

    report = _report(
        source_locks, {"candidates": [record]}, transaction=transaction,
        direct=[], dependent=[], direct_chapters=[], dependent_chapters=[],
    )

    assert report["candidates"]["duplicate_existing_provenance_merged"] == 1
    assert report["candidates"]["accepted"] == 1
    assert report["candidates"]["insertions"] == 0
    assert report["dry_run"]["staged_bootstrap_count"] == 1
    assert report["dry_run"]["staged_manifest_object_count"] == 2
    assert "framework/canonical_library/objects/places/new-place.json" in report["dry_run"]["files_that_would_change"]
    assert "framework/canonical_library/objects/places/bethlehem-1.json" in report["dry_run"]["files_that_would_change"]
    assert report["dry_run"]["provenance_merges"][0]["survivor_evidence_id"] == "z-canonical"
    assert report["dry_run"]["wrote"] is False
    assert "commentary_v12_preview" not in report


def test_report_excludes_unchanged_duplicate_files() -> None:
    record = {
        "source_lock_id": "already-present", "outcome": "DUPLICATE_EXISTING",
        "validation_result": "PASS", "dedup_result": "duplicate-existing",
        "target_ckl_object_id": "bethlehem-1",
        "target_ckl_file": "framework/canonical_library/objects/places/bethlehem-1.json",
        "relationship_type": "near", "subject": {}, "target": {}, "source_locks": [],
        "temporal_scope": {}, "chapter_reference": "Ruth 1", "scripture_anchors": [],
        "candidate_payload": {"evidence_item": {"temporal_scope": {}}},
    }
    report = _report(
        {"chapters": [{"claims": [{"status": "LOCKED"}]}]}, {"candidates": [record]},
        transaction=SimpleNamespace(changed_object_ids=[], simulated_objects={}, wrote=False),
        direct=[], dependent=[], direct_chapters=[], dependent_chapters=[],
    )
    assert report["dry_run"]["files_that_would_change"] == []
    assert "commentary_v12_preview" not in report


def test_dry_run_reports_loaded_structural_conflict_without_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    lock_path = tmp_path / "locks.json"
    lock_path.write_text(json.dumps({"chapters": [{"claims": [{"status": "LOCKED"}]}]}))
    queue = {"candidates": [{
        "source_lock_id": "fixture-conflict", "outcome": "NEW", "target_ckl_object_id": "bethlehem-1",
        "candidate_payload": {"evidence_item": {}}, "chapter_reference": "Ruth 1",
        "relationship_type": "near", "subject": {}, "target": {}, "source_locks": [],
        "scripture_anchors": [], "temporal_scope": {},
    }]}
    monkeypatch.setattr(dry_run_tool.CanonicalLibrary, "load", lambda self: self)
    monkeypatch.setattr(dry_run_tool, "build_geography_candidate_queue", lambda *args, **kwargs: queue)
    monkeypatch.setattr(dry_run_tool, "apply_candidate_queue", lambda *args, **kwargs: (_ for _ in ()).throw(
        CanonicalStructuralDuplicateConflict("canonical-structural-duplicate-conflict: bethlehem-1:hash")
    ))

    result = dry_run_tool.run(source_lock_path=lock_path, ckl_root=tmp_path)

    assert result["queue"]["candidates"][0]["dedup_result"] == "canonical-structural-duplicate-conflict"
    assert result["report"]["dry_run"]["full_library_validation"] == "FAIL"
    assert result["report"]["dry_run"]["wrote"] is False


@pytest.mark.parametrize("collision_message", [
    "bootstrap title collision: Bethlehem with bethlehem-1",
    "bootstrap id collision: colliding-place with bethlehem-1",
])
def test_dry_run_reports_bootstrap_collision_without_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, collision_message: str,
) -> None:
    lock_path = tmp_path / "locks.json"
    lock_path.write_text(json.dumps({"chapters": [{"claims": [{"status": "LOCKED"}]}]}))
    queue = {"candidates": [{
        "source_lock_id": "fixture-collision", "outcome": "NEW", "target_ckl_object_id": "bethlehem-1",
        "candidate_payload": {"evidence_item": {}, "entity_bootstraps": [{"id": "colliding-place", "title": "Bethlehem"}]}, "chapter_reference": "Ruth 1",
        "relationship_type": "near", "subject": {}, "target": {}, "source_locks": [],
        "scripture_anchors": [], "temporal_scope": {},
    }, {
        "source_lock_id": "fixture-unrelated", "outcome": "NEW", "target_ckl_object_id": "sidon",
        "candidate_payload": {"evidence_item": {}, "entity_bootstraps": [{"id": "unrelated-place", "title": "Unrelated"}]},
        "chapter_reference": "Ruth 1", "relationship_type": "near", "subject": {}, "target": {},
        "source_locks": [], "scripture_anchors": [], "temporal_scope": {},
    }]}
    monkeypatch.setattr(dry_run_tool.CanonicalLibrary, "load", lambda self: self)
    monkeypatch.setattr(dry_run_tool, "build_geography_candidate_queue", lambda *args, **kwargs: queue)
    monkeypatch.setattr(dry_run_tool, "apply_candidate_queue", lambda *args, **kwargs: (_ for _ in ()).throw(
        ValueError(collision_message)
    ))

    result = dry_run_tool.run(source_lock_path=lock_path, ckl_root=tmp_path)

    assert result["queue"]["candidates"][0]["dedup_result"] == "bootstrap-collision"
    assert result["queue"]["candidates"][1]["dedup_result"] == "NOT_STAGED"
    assert result["queue"]["candidates"][1]["transaction_classification"] == "transaction-blocked"
    assert result["report"]["dry_run"]["full_library_validation"] == "FAIL"
    assert result["report"]["dry_run"]["wrote"] is False
