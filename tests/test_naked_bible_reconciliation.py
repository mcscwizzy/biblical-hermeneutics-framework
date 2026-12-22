"""Integrity of the frozen Phase 5C.8 draft and its review joins."""

import json
import subprocess
from collections import Counter
from copy import deepcopy

import pytest

from bhf_web.services.naked_bible import load_archive, public_observations
from tools import naked_bible_research as nb
from tools.naked_bible_consolidation import baseline
from tools.naked_bible_reconciliation import ARCHIVE, AUDIT, DECISIONS, ROOT, reconcile, records


# The reconciliation ledger describes the frozen Phase 5C.8 draft (519
# observations). Phase 5C.10 and Phase 5D later changed the live archive, so
# historical replay reads the Phase 5C.10 consolidation checkpoint.
HISTORICAL_CHECKPOINT = "862448f9"


def historical_archive():
    return json.loads(subprocess.check_output(
        ["git", "show", f"{HISTORICAL_CHECKPOINT}:{ARCHIVE.as_posix()}"],
        cwd=ROOT,
    ))


@pytest.fixture(scope="module")
def archive():
    return baseline(historical_archive())


@pytest.fixture(scope="module")
def drafts(archive):
    return {row["id"]: row for row in archive["observations"]}


def test_replay_and_public_boundary(archive, drafts):
    prior = json.loads((AUDIT / "phase5c4-editorial-review-manifest.json").read_text())
    ids = {x["observation_id"] for x in prior["observations"]}
    assert len(ids) == 514 and ids < drafts.keys()
    assert len(drafts) == 519
    current = json.loads((ROOT / ARCHIVE).read_text())
    assert len(current["observations"]) == 610
    assert public_observations(current) == []
    assert reconcile(archive) == archive
    assert nb.validate(archive) == []
    assert public_observations(archive) == []
    assert nb.public_projection(archive) == load_archive()
    conflicting = deepcopy(archive)
    conflicting["observations"][-1]["speaker"] = "Later edit"
    with pytest.raises(ValueError, match="Conflicting edit"):
        reconcile(conflicting)


def test_draft_relationship_evidence(archive, drafts):
    changes = list(records("relationship-changes.jsonl"))
    assert sorted(x["opus_line"] for x in changes if "opus_line" in x) == list(range(1, 2202))
    assert sum(bool(x["original_type"]) for x in changes) == 1774
    actual = Counter()
    for oid, row in drafts.items():
        assert row["review_status"] == "draft"
        relations = row["scripture_relationships"]
        assert len({x["reference"] for x in relations}) == len(relations) == row["scripture_relationship_count"]
        checks = row["automated_grounding"]["relationship_checks"]
        assert len(checks) == len(relations)
        for rel, check in zip(relations, checks):
            assert nb.valid_reference(rel["reference"])
            assert rel.items() <= check.items()
            actual[oid, rel["reference"], rel["relationship_type"]] += 1
    assert actual == Counter((x["observation_id"], y["reference"], y["relationship_type"])
                             for x in changes for y in x["result"])
    assert sum(actual.values()) == archive["research_grounding_verification"]["relationship_checks_total"]


def test_precision_and_attribution(drafts):
    def refs(number):
        return {r["reference"]: r["relationship_type"]
                for r in drafts[f"nbp{number:03}-draft-01"]["scripture_relationships"]}

    assert {"Genesis 31:19", "Genesis 31:34-35"} <= refs(467).keys()
    assert "Genesis 31:19-35" not in refs(467)
    assert "Deuteronomy 19" not in refs(475)
    assert refs(469)["1 Samuel 20:37"] == "primary_passage"
    assert refs(334)["Revelation 12:7-9"] == "comparative_context"
    assert "Jude 1:23-25" in refs(439)
    assert "prepared" in drafts["nbp149-draft-01"]["speaker"]
    assert "Goh" in drafts["nbp247-heiser-cosmic-scope-in-familiar-texts"]["speaker"]
    for oid, phrase in [
        ("nbp046-draft-01", "Automated audio"),
        ("nbp087-draft-01", "11Q5 19:15"),
        ("nbp386-draft-01", "human listening"),
        ("nbp292-draft-01", "2 Maccabees 9:2"),
        ("nbp467-draft-01", "Luther’s position here has not been verified"),
    ]:
        assert phrase in " ".join(drafts[oid]["interpretive_qualifications"])


def test_unlinked_requires_explicit_hold(archive):
    altered = deepcopy(archive)
    item = next(x for x in altered["observations"] if x["id"] == "nbp220-draft-01")
    assert item["scripture_relationships"] == []
    item["publication_status"] = "pending_review"
    assert any("unlinked withheld" in x for x in nb.validate(altered))


def test_sources_decisions_and_trails(drafts):
    mapping = list(records("observation-map.jsonl"))
    assert {x["observation_id"] for x in mapping} == drafts.keys()
    assert sorted(j for x in mapping for j in x["sonnet_lines"]) == list(range(1, 387))
    sources = {x["source_id"] for x in records("../external-verification/scholarly-source-registry.jsonl")}
    assert len(sources) == 46
    assert {s for x in mapping for s in x["sources"]} <= sources
    decisions = {f"hd-{j:03}" for j in (2, 4, 7, 8, 9, 10, 11, 12, 14, 15, 18, 19)}
    assert {x["decision"] for x in mapping if x["decision"]} == decisions
    assert {x["decision_id"] for x in records("unresolved-research.jsonl") if x["kind"] == "owner"} == decisions
    trails = json.loads((DECISIONS / "research-trail-validation.json").read_text())
    assert len(trails) == 9
    for trail in trails:
        ids = {s["observation_id"] for s in trail["steps"]}
        assert len(ids) == len(trail["steps"]) and ids <= drafts.keys()
        assert trail["status"] == "draft"
        for ref, members in trail["anchors"].items():
            assert nb.valid_reference(ref) and set(members) <= ids
