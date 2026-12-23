"""5C.10 acceptance checks use recorded page evidence, never a private cache."""

from collections import Counter
from copy import deepcopy
import json
import subprocess

import pytest

from bhf_web.services.naked_bible import load_archive, public_observations
from tools import naked_bible_consolidation as c


# Phase 5C.10 consolidation checkpoint. Phase 5D later edited some drafts and
# added three observations, so historical replay must read the frozen input
# instead of trying to reconstruct it from the current archive.
HISTORICAL_CHECKPOINT = "862448f9"


def audit(name):
    return c.rows(name, c.OUT)


def historical_archive():
    return json.loads(subprocess.check_output(
        ["git", "show", f"{HISTORICAL_CHECKPOINT}:{c.ARCHIVE.as_posix()}"],
        cwd=c.ROOT,
    ))


@pytest.fixture(scope="module")
def current():
    return json.loads((c.ROOT / c.ARCHIVE).read_text())


@pytest.fixture(scope="module")
def historical():
    return historical_archive()


def test_frozen_replay_and_conflict(historical):
    initial = c.baseline(historical)
    assert len(initial["observations"]) == 519
    assert len(historical["observations"]) == 607
    assert initial["episodes"] == historical["episodes"]
    outputs = c.consolidate(initial)
    assert outputs == c.consolidate(historical)
    for path, value in outputs.items():
        if path == c.ROOT / c.ARCHIVE:
            # The frozen consolidated archive is the historical expected result;
            # the live archive now includes later Phase 5D draft inclusion.
            assert value == c.dump(historical)
            continue
        assert path.read_text() == value
    for version in (historical, initial):
        altered = deepcopy(version)
        altered["observations"][-1]["speaker"] = "Later correction"
        with pytest.raises(ValueError, match="Conflicting edit"):
            c.consolidate(altered)


def test_preserve_reconciled_fields_and_projection(current, historical):
    initial = c.baseline(historical)
    for old, new in zip(initial["observations"], historical["observations"]):
        for key in old.keys() - {"automated_grounding", "scripture_relationships", "scripture_relationship_count"}:
            assert old[key] == new[key]
        size = old["scripture_relationship_count"]
        assert new["scripture_relationships"][:size] == old["scripture_relationships"]
        checks = new["automated_grounding"]["relationship_checks"]
        assert checks[:size] == old["automated_grounding"]["relationship_checks"]
    for obs in historical["observations"]:
        assert obs["review_status"] == "draft"
        assert obs.get("publication_status") != "eligible"
        refs = obs["scripture_relationships"]
        assert len(refs) == len({r["reference"] for r in refs}) == obs["scripture_relationship_count"]
        assert len(refs) == len(obs["automated_grounding"]["relationship_checks"])
    for obs in current["observations"]:
        assert obs["review_status"] == "draft"
        assert obs.get("publication_status") != "eligible"
        refs = obs["scripture_relationships"]
        assert len(refs) == len({r["reference"] for r in refs}) == obs["scripture_relationship_count"]
    assert c.nb.validate(current) == []
    assert public_observations(current) == []
    assert public_observations(historical) == []
    assert c.nb.public_projection(initial) == c.nb.public_projection(historical) == c.nb.public_projection(current) == load_archive()


def test_unique_identity_and_separate_sources(current, historical):
    proposals = c.rows("proposed-observations") + c.rows("existing-observation-enrichments")
    mapping = {x["proposal_id"]: x for x in audit("proposal-observation-map")}
    assert len(mapping) == len(proposals) == 156
    ledger = audit("consolidation-ledger")
    assert [r["proposed_value"] for r in ledger] == proposals
    obs = {r["id"]: r for r in current["observations"]}
    assert len(obs) == 610
    historical_ids = {r["id"] for r in historical["observations"]}
    assert len(historical_ids) == 607
    assert set(obs) - historical_ids == {
        "nbp160-opus-01", "nbp123-sodom-discussion-01", "nbp031-disc-root-fallacy-timao-epitimao",
    }
    for entry in ledger:
        oid = entry["observation_id"]
        if oid:
            assert obs[oid]["episode_id"] == entry["source_episode_id"]
        if entry["decision"] == "independent":
            assert entry["proposal_id"] == oid
            assert obs[oid]["publication_status"] == "withheld"
    assert {r["proposal_id"] for r in audit("deferred-proposals")} == {
        k for k, v in mapping.items() if v["observation_id"] is None}
    cross = audit("cross-episode-attributions")
    assert len(cross) == 10
    for x in cross:
        assert x["target_episode_id"] != x["source_episode_id"]
        assert x["speaker"] and x["source_locator"] and x["rationale"]
    item = next(x for x in cross if x["target_observation_id"] == "nbp138-draft-01")
    assert item["observation_id"] == c.SKY
    assert "cannot prove" in obs[c.SKY]["original_explanation"]
    assert obs[item["target_observation_id"]] == next(x for x in c.baseline(historical)["observations"]
                                                       if x["id"] == item["target_observation_id"])


def test_current_archive_phase5d_integration(current):
    observations = current["observations"]
    relationships = [r for obs in observations for r in obs["scripture_relationships"]]
    spans = [c.reference(r["reference"]) for r in relationships]
    chapters = {(span.book, chapter) for span in spans if span.start_chapter
                for chapter in range(span.start_chapter, (span.end_chapter or span.start_chapter) + 1)}

    assert len(observations) == 610
    assert len(relationships) == 2351
    assert len({span.book for span in spans}) == 61
    assert len(chapters) == 772
    assert len({trail["trail_id"] for trail in audit("consolidated-research-trails")}) == 20
    assert sum(len(trail["steps"]) for trail in audit("consolidated-research-trails")) == 172
    assert len(load_archive().get("episodes", [])) == 479
    assert public_observations(current) == []
    assert current["phase5c10"]["coverage"]["observations"] == 607
    assert current["phase5d"]["baseline_observations"] == 607
    assert current["phase5d"]["observations"] == 610
    assert current["phase5d"]["scripture_relationships"] == 2351
    assert current["phase5d"]["publication_eligibility_changed"] is False
    assert current["phase5d"]["public_projection_changed"] is False


def test_relationship_boundaries(historical):
    assert c.overlap("Jude 6", "Jude 1:6") == "equivalent"
    assert c.overlap("Obadiah 21", "Obadiah 1:21") == "equivalent"
    assert c.overlap("Genesis 31:19", "Genesis 31:34-35") is None
    assert c.overlap("Acts 2", "Acts 2:38") == "broader"
    assert c.overlap("Acts 2:38", "Acts 2:37-41") == "narrower"
    assert c.overlap("Acts 2:36-38", "Acts 2:37-41") == "partial"
    links = audit("relationship-decisions")
    assert Counter(x["source_record_type"] for x in links) == {"proposed_observation": 469, "enrichment": 117}
    assert len({x["relationship_id"] for x in links}) == 586
    assert sum(x["decision"] == "accepted" for x in links) == 192
    old = {x["id"]: x for x in c.baseline(historical)["observations"]}
    assert sum(any(r["reference"] == x["reference"] for r in old[x["existing_observation_id"]]["scripture_relationships"])
               for x in links if "existing_observation_id" in x) == 19
    for x in links:
        if x["applied"]:
            assert not x["overlaps"]
            assert x["mentions"]["verse_pages"] or x["dialogue_cues"]
            assert c.overlap(x["applied"]["reference"], x["reference"]) in ("exact", "equivalent", "narrower")


def test_evidence_and_tasks():
    for name, original, size in [("language-review-queue", "original-language-insights", 84),
                                 ("external-literature-review", "external-literature-connections", 111)]:
        entries = audit(name)
        assert len(entries) == size
        for old, new in zip(c.rows(original), entries, strict=True):
            assert old.items() <= new.items()
            assert new["review_required"] and not new["independently_verified"]
            assert new["supporting_pages"]
            assert not new.get("canonical_scripture")
    tasks = audit("external-verification-queue")
    assert len(tasks) == 121
    assert all(t["status"] == "open" for t in tasks)
    assert all(t["priority"] == "high" for t in tasks[:30])
    incoming = [s for t in tasks for s in t.get("additional_requests", [t])]
    assert Counter(t["priority"] for t in incoming) == {"normal": 77, "high": 30}
    assert sorted(incoming, key=str) == sorted(c.rows("external-verification-queue"), key=str)
    assert {t["queue_id"] for t in tasks if "unresolved_id" in t} == {
        t["unresolved_id"] for t in c.records("unresolved-research.jsonl") if t["kind"] == "verification"}


def test_trails(current):
    trails = audit("consolidated-research-trails")
    assert len({t["trail_id"] for t in trails}) == 20
    assert sum(len(t["steps"]) for t in trails) == 172
    obs = {r["id"]: r for r in current["observations"]}
    for trail in trails:
        ids = {s["observation_id"] for s in trail["steps"]}
        assert len(ids) == len(trail["steps"]) and ids <= obs.keys()
        assert trail["status"] == "draft"
        for reference, members in trail["anchors"].items():
            assert set(members) <= ids
            for oid in members:
                assert reference in {r["reference"] for r in obs[oid]["scripture_relationships"]}
