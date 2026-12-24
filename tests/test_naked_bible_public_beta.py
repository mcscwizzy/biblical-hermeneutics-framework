from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from bhf_web.routes.naked_bible import register_naked_bible_routes
from bhf_web.services.naked_bible import passage_observations, public_observations
from bhf_web.services.research_trails import ResearchTrailService
from bhf_web.services.unified_research import UnifiedResearchService
from tools.naked_bible_public_beta import audit_archive, validate_public_beta

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_PATH = ROOT / "framework/research/naked_bible/archive.json"
PUBLIC_BETA_PATH = ROOT / "bhf_web/data/naked_bible_public_beta.json"
AUDIT_PATH = ROOT / "docs/narrative-explorer/naked-bible-transcript-audit/public-beta/public-beta-audit.json"
TRAILS_PATH = ROOT / "docs/narrative-explorer/naked-bible-transcript-audit/consolidation/consolidated-research-trails.jsonl"


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _public_beta():
    return _json(PUBLIC_BETA_PATH)


def _audit():
    return _json(AUDIT_PATH)


def test_committed_public_beta_artifact_matches_audit_boundaries():
    public = _public_beta()
    audit = _audit()
    assert validate_public_beta(public, audit) == []
    publication = public["publication"]
    assert publication["status"] == "community_beta"
    assert publication["archive_observations"] == 610
    assert publication["community_beta_observations"] == 610
    assert publication["public_beta_observations"] == 334
    assert publication["community_review_observations"] == 276
    assert publication["community_beta_scripture_relationships"] == 2351
    assert publication["scripture_relationships_confirmed"] == 1678
    assert publication["scripture_relationships_proposed"] == 626
    assert publication["scripture_relationships_disputed"] == 47
    assert publication["community_beta_episodes"] == 455
    assert publication["catalogue_only_episodes"] == 24
    assert publication["community_beta_trails"] == 20
    assert publication["trail_steps"] == 172
    assert publication["available_trail_steps"] == 172
    assert publication["unavailable_trail_steps"] == 0
    assert publication["deferred_trail_entries"] == 41
    assert publication["deferred_trail_placeholders"] == 36
    assert publication["excluded_observations"] == 0
    assert publication["withheld_observations"] == 0
    assert publication["placeholder_records"] == 0
    assert publication["transcript_overlap_corrected"] == 8
    assert publication["human_review_status"] == "not_reviewed"
    assert publication["rights_reuse_status"] == "transcript_reuse_not_verified"
    assert publication["transcript_content_included"] is False
    archive = _json(ARCHIVE_PATH)
    assert len(archive["observations"]) == 610
    assert all(item["review_status"] == "draft" for item in archive["observations"])
    assert all(item["transcript_redistribution_rights"] == "unknown" for item in archive["episodes"])
    assert len(public["observations"]) == 610
    assert len(public["observations"]) == publication["archive_observations"]
    assert {item["id"] for item in public["observations"]} == {item["id"] for item in archive["observations"]}
    relationship_count = sum(len(item["scripture_relationships"]) for item in public["observations"])
    assert relationship_count == 2351
    assert relationship_count == sum(len(item["scripture_relationships"]) for item in archive["observations"])
    recorded_trails = [json.loads(line) for line in TRAILS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(recorded_trails) == 20
    assert len(public["trails"]) == 20
    assert all(trail["status"] == "community_beta" for trail in public["trails"])
    assert all(trail["review_status"] == "draft" for trail in public["trails"])
    assert all(trail["available_step_count"] == trail["recorded_step_count"] for trail in public["trails"])
    assert sum(trail["available_step_count"] for trail in public["trails"]) == 172


def test_audit_accounts_for_community_review_and_preserves_historical_exclusions():
    public = _public_beta()
    audit = _audit()
    assert audit["release"] == "community_beta"
    eligible_ids = {row["id"] for row in audit["observations"] if row["public_beta_eligible"]}
    review_rows = [row for row in audit["observations"] if row["community_review"]]
    assert len(eligible_ids) == 334
    assert len(review_rows) == 276
    assert len(audit["observations"]) == 610
    assert all(row["community_beta_eligible"] for row in audit["observations"])
    assert all(row["publication_status"] in {"public_beta", "community_review"} for row in audit["observations"])
    assert all(row["review_reasons"] for row in review_rows)
    assert all(not row["review_reasons"] for row in audit["observations"] if not row["community_review"])
    assert audit["counts"]["excluded_observations"] == 0
    assert audit["counts"]["withheld_observations"] == 0
    assert audit["counts"]["community_beta_observations"] == 610
    assert audit["counts"]["community_review_observations"] == 276
    assert audit["before"]["counts"]["public_beta_eligible_observations"] == 334
    assert audit["before"]["counts"]["excluded_observations"] == 276
    assert audit["previously_excluded_by_reason"] == {
        "missing_scripture_relationship": 2,
        "owner_editorial_hold": 13,
        "relationship_grounding_concern": 248,
        "source_grounding_not_confirmed": 232,
        "speaker_attribution_unconfirmed": 3,
        "unresolved_verification_task": 98,
        "unsupported_scripture_anchor": 7,
        "verbatim_transcript_overlap": 8,
    }
    serialized = json.dumps(public, ensure_ascii=False)
    for row in review_rows:
        assert f'"{row["id"]}"' in serialized
        assert row["review_label"] == "Community review · AI-assisted · not formally reviewed scholarship"
    for previously_blocked_id in ("nbp438-draft-01", "nbp426-opus-02", "nbp005-draft-01"):
        assert previously_blocked_id not in eligible_ids
        assert f'"{previously_blocked_id}"' in serialized
    held = next(row for row in audit["observations"] if row["id"] == "nbp438-draft-01")
    assert held["community_review"] is True
    assert any("owner editorial hold" in reason.lower() for reason in held["review_reasons"])
    assert any("unresolved verification" in reason.lower() or "grounding" in reason.lower()
               for row in review_rows for reason in row["review_reasons"])
    verbatim_rows = [row for row in audit["observations"] if row["transcript_overlap_corrected"]]
    assert len(verbatim_rows) == 8
    assert all(row["transcript_overlap_12_word_sequences_before"] > 0 for row in verbatim_rows)
    assert all(row["transcript_overlap_12_word_sequences"] == 0 for row in verbatim_rows)
    assert "nbp426-opus-02" in {row["id"] for row in verbatim_rows}


def test_public_beta_records_preserve_attribution_qualifications_and_beta_status():
    public = _public_beta()
    for item in public["observations"]:
        assert item["publication_status"] in {"public_beta", "community_review"}
        assert item["review_status"] == "draft"
        assert item["content_status"] == item["publication_status"]
        assert item["community_beta_eligible"] is True
        assert item["beta_disclosure"]
        assert item["speaker"]
        assert item["official_source_url"] == item["episode"]["episode_url"]
        assert item["source_locator"]
        assert item["original_explanation"]
        assert isinstance(item["interpretive_qualifications"], list)
        assert isinstance(item["competing_interpretations"], list)
        assert isinstance(item["comparative_literature"], list)
        assert item["verification_status"]["human_editorial_approval"] == "not_reviewed"
        if item["publication_status"] == "public_beta":
            assert item["public_beta_eligible"] is True
            assert item["community_review"] is False
            assert item["review_label"] == "Public beta · AI-assisted · not formally reviewed scholarship"
            assert item["verification_status"]["open_tasks"] == []
        else:
            assert item["public_beta_eligible"] is False
            assert item["community_review"] is True
            assert item["community_review_collection"] == "community_review"
            assert item["review_label"] == "Community review · AI-assisted · not formally reviewed scholarship"
            assert item["community_review_reasons"]
    sample = next(item for item in public["observations"] if item["id"] == "nb249-exodus18-elohim-distinction")
    assert "Exodus 18" in sample["original_explanation"]
    assert sample["interpretive_qualifications"]
    assert sample["verification_status"]["label"] == "Public beta · AI-assisted · not formally reviewed scholarship"
    assert "AI-assisted" in sample["beta_disclosure"]
    assert "AI-assisted" in public["publication"]["disclosure"]
    review_sample = next(item for item in public["observations"] if item["id"] == "nbp438-draft-01")
    assert review_sample["publication_status"] == "community_review"
    assert review_sample["original_explanation"]
    assert review_sample["interpretive_qualifications"]
    assert len(public_observations()) == 610
    assert all(item["publication_status"] in {"public_beta", "community_review"} for item in public_observations())


def test_synthetic_audit_blocks_holds_tasks_grounding_and_verbatim_overlap(tmp_path):
    transcript = "one two three four five six seven eight nine ten eleven twelve thirteen"
    (tmp_path / "ep-1.txt").write_text(transcript, encoding="utf-8")

    def observation(**changes):
        row = {
            "id": "obs-1", "episode_id": "ep-1", "speaker": "Named speaker",
            "official_source_url": "https://example.test/episode-1", "source_locator": "Transcript p. 1",
            "original_explanation": "A distinct explanation written in new words.",
            "review_status": "draft",
            "scripture_relationships": [{"reference": "Psalm 82", "relationship_type": "primary_passage"}],
            "automated_grounding": {
                "status": "Source support confirmed by automated inspection",
                "speaker_check": {"status": "consistent_with_transcript"},
                "relationship_checks": [{"reference": "Psalm 82", "status": "chapter_mentioned_in_transcript"}],
            },
        }
        row.update(changes)
        return row

    archive = {
        "episodes": [{"id": "ep-1", "episode_url": "https://example.test/episode-1"}],
        "observations": [
            observation(),
            observation(id="obs-hold", editorial_disposition={"status": "retained_draft_with_unresolved_scripture_anchor"}),
            observation(id="obs-verbatim", original_explanation="one two three four five six seven eight nine ten eleven twelve"),
            observation(id="obs-draft-grounding", automated_grounding={"status": "Draft source grounding", "speaker_check": {"status": "consistent_with_transcript"}, "relationship_checks": [{"status": "chapter_mentioned_in_transcript"}]}),
        ],
    }
    audit = audit_archive(
        archive,
        queue=[{"existing_observation_id": "obs-1", "verification_needed": "Confirm attribution."}],
        owner_decisions=[{
            "decision_id": "owner-1", "owner_disposition": "approved_for_draft_inclusion",
            "affected_observation_ids": ["obs-hold"],
        }],
        transcript_dir=tmp_path,
    )
    rows = {row["id"]: row for row in audit["observations"]}
    assert rows["obs-1"]["reasons"] == ["unresolved_verification_task"]
    assert "owner_editorial_hold" in rows["obs-hold"]["reasons"]
    assert "unsupported_scripture_anchor" in rows["obs-hold"]["reasons"]
    assert "verbatim_transcript_overlap" in rows["obs-verbatim"]["reasons"]
    assert rows["obs-draft-grounding"]["reasons"] == ["source_grounding_not_confirmed"]
    assert audit["counts"]["public_beta_eligible_observations"] == 0


def test_passage_matching_and_routes_expose_all_community_beta_observations():
    public = _public_beta()
    public_ids = {item["id"] for item in public["observations"]}
    psalm = passage_observations("Psalms 82", (6,))
    assert psalm
    assert "nb249-exodus18-elohim-distinction" in {item["id"] for item in psalm}
    assert all(item["id"] in public_ids for item in psalm)
    assert all(item["publication_status"] in {"public_beta", "community_review"} for item in psalm)
    assert all(item["review_status"] == "draft" for item in psalm)
    assert all(item["content_status"] == item["publication_status"] for item in psalm)
    assert all(item["beta_disclosure"] for item in psalm)
    assert all(item["review_label"] for item in psalm)
    sample = next(item for item in psalm if item["id"] == "nb249-exodus18-elohim-distinction")
    source = next(item for item in public["observations"] if item["id"] == "nb249-exodus18-elohim-distinction")
    assert sample["summary"].startswith(source["original_explanation"])
    assert source["original_explanation"] in sample["summary"]
    assert sample["navigation"] == {"kind": "naked_bible_observation", "target_id": "nb249-exodus18-elohim-distinction"}
    assert passage_observations("Haggai", (1,)) == []

    app = FastAPI()
    register_naked_bible_routes(app)
    with TestClient(app) as client:
        catalogue = client.get("/api/research/naked-bible?q=249").json()
        assert catalogue["episodes"][0]["catalogue_status"] == "public_beta_research_available"
        detail = client.get("/api/research/naked-bible/observations/nb249-exodus18-elohim-distinction")
        assert detail.status_code == 200
        assert detail.json()["publication_status"] == "public_beta"
        assert detail.json()["beta_disclosure"]
        review_detail = client.get("/api/research/naked-bible/observations/nbp438-draft-01")
        assert review_detail.status_code == 200
        assert review_detail.json()["publication_status"] == "community_review"
        assert review_detail.json()["community_review"] is True
        assert review_detail.json()["community_review_reasons"]
        corrected = client.get("/api/research/naked-bible/observations/nbp426-opus-02")
        assert corrected.status_code == 200
        assert corrected.json()["transcript_overlap_corrected"] is True
        collection = client.get("/api/research/naked-bible/collections/community_review").json()
        assert collection["total"] == 276
        assert all(item["publication_status"] == "community_review" for item in collection["observations"])
        assert client.get("/api/research/naked-bible/collections/unknown").status_code == 404
        full = client.get("/api/research/naked-bible?limit=500").json()
        assert sum(1 for item in full["episodes"] if item["catalogue_status"] != "catalogue_only") == 455
        assert sum(1 for item in full["episodes"] if item["catalogue_status"] == "community_review_research_available") == 149
        assert sum(1 for item in full["episodes"] if item["catalogue_status"] == "catalogue_only") == 24


def test_unified_research_and_subject_categories_include_public_beta_records():
    class FakeNarrative:
        def build(self, *_args, **_kwargs):
            return {"coverage": [], "items": []}

        def canonical_library_provider(self):
            return SimpleNamespace(objects_by_id={})

    service = UnifiedResearchService(
        narrative_service=FakeNarrative(),
        study_db_path="/nonexistent/bhf/unused.sqlite",
        editorial_preview_enabled=False,
    )
    with patch("bhf_web.services.unified_research.ArchaeologyService", side_effect=RuntimeError("no local db")), \
         patch("bhf_web.services.unified_research.get_biblical_place_markers", return_value=[]), \
         patch("bhf_web.services.unified_research.get_map_routes", return_value=[]):
        result = service.search(scope="passage", book="Psalms", chapter=82, verse_start=6, verse_end=6, limit=50)
        assert result["completeness"] == "partial"
        bible = [record for record in result["results"] if record["source_id"] == "naked_bible_podcast"]
        assert bible
        assert all(record["public_beta"] is True for record in bible)
        assert all(record["community_beta"] is True for record in bible)
        assert all(record["content_status"] in {"public_beta", "community_review"} for record in bible)
        assert all(record["review_status"] == "draft" for record in bible)
        assert all(record["beta_disclosure"] and record["review_label"] for record in bible)
        sample = next(record for record in bible if record["id"] == "nb249-exodus18-elohim-distinction")
        assert "Exodus 18" in sample["summary"]
        assert sample["subject_ids"]
        assert sample["qualifications"]
        assert sample["source_metadata"]["speaker"] == "Dr. Michael S. Heiser"
        assert sample["source_metadata"]["verification_status"]["human_editorial_approval"] == "not_reviewed"
        assert sample["navigation"]["kind"] == "naked_bible_observation"

        by_subject = service.search(scope="all", subject="divine_council_cosmic_geography", limit=50)
        assert any(record["source_id"] == "naked_bible_podcast" and record.get("public_beta") for record in by_subject["results"])
        assert all(record["source_id"] != "naked_bible_podcast" or record.get("public_beta") for record in by_subject["results"])
        all_records = service.search(scope="all", limit=50)
        assert all(
            record.get("public_beta") and record["content_status"] in {"public_beta", "community_review"}
            for record in all_records["results"] if record["source_id"] == "naked_bible_podcast"
        )
        review_records = []
        cursor = ""
        while True:
            page = service.search(scope="community_review", limit=50, cursor=cursor) if cursor else service.search(scope="community_review", limit=50)
            assert page["pagination"]["known_matching_records"] == 276
            review_records.extend(page["results"])
            cursor = page["pagination"].get("next_cursor")
            if not cursor:
                break
        assert len(review_records) == 276
        assert len({record["id"] for record in review_records}) == 276
        assert all(record["community_review"] is True for record in review_records)
        assert all(record["content_status"] == "community_review" for record in review_records)
        assert all(record["review_label"] == "Community review · AI-assisted · not formally reviewed scholarship"
                   for record in review_records)
        assert all(
            any(ref.get("association_status") in {"confirmed", "proposed", "disputed"} and ref.get("review_label")
                for ref in record.get("references", []))
            for record in review_records if record.get("references")
        )
        relationship_statuses = [
            ref.get("association_status")
            for record in review_records for ref in record.get("references", [])
        ]
        assert set(relationship_statuses) <= {"confirmed", "proposed", "disputed"}
        assert relationship_statuses


def test_community_beta_trails_serve_all_steps_and_label_status():
    service = ResearchTrailService(editorial_preview_enabled=False)
    assert service.availability(preview=False) == {"available": True, "count": 20, "preview_only": False}
    listing = service.list_trails(limit=100)
    assert listing["total"] == 20
    assert all(trail["status"] == "community_beta" and trail["review_status"] == "draft" for trail in listing["trails"])
    assert all(trail["community_beta"] is True and trail["review_label"] for trail in listing["trails"])
    assert sum(trail["step_count"] for trail in listing["trails"]) == 172
    assert sum(trail["available_step_count"] for trail in listing["trails"]) == 172
    assert all(trail["unavailable_step_count"] == 0 for trail in listing["trails"])
    detail = service.trail_detail("opus-trail-02-two-powers-angel-of-yahweh")
    assert detail is not None
    assert detail["status"] == "community_beta"
    assert detail["community_beta"] is True
    assert detail["beta_disclosure"]
    assert detail["available_step_count"] == len(detail["steps"])
    assert detail["unavailable_step_count"] == 0
    public_ids = {item["id"] for item in _public_beta()["observations"]}
    assert all(step["observation_id"] in public_ids for step in detail["steps"])
    assert all(step["review_label"] for step in detail["steps"])
    step = service.trail_step(detail["trail_id"], detail["steps"][0]["order"])
    assert step is not None
    assert step["step"]["observation"]["publication_status"] in {"public_beta", "community_review"}
    assert step["step"]["observation"]["beta_disclosure"]
    assert step["step"]["review_label"]
    assert step["public_beta"] is True
    withheld_trail = service.trail_detail("discovery-trail-01-greek-bible-of-the-apostles")
    assert withheld_trail is not None
    assert withheld_trail["status"] == "community_beta"
    assert withheld_trail["available_step_count"] == withheld_trail["step_count"]
