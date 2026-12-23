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
    assert publication["status"] == "public_beta"
    assert publication["archive_observations"] == 610
    assert publication["public_beta_observations"] == 334
    assert publication["public_beta_scripture_relationships"] == 1258
    assert publication["public_beta_episodes"] == 306
    assert publication["public_beta_trails"] == 14
    assert publication["excluded_observations"] == 276
    assert publication["human_review_status"] == "not_reviewed"
    assert publication["rights_reuse_status"] == "transcript_reuse_not_verified"
    assert publication["transcript_content_included"] is False
    archive = _json(ARCHIVE_PATH)
    assert len(archive["observations"]) == 610
    assert all(item["review_status"] == "draft" for item in archive["observations"])
    assert all(item["transcript_redistribution_rights"] == "unknown" for item in archive["episodes"])
    assert len(public["observations"]) == 334
    relationship_count = sum(len(item["scripture_relationships"]) for item in public["observations"])
    assert relationship_count == 1258
    recorded_trails = [json.loads(line) for line in TRAILS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(recorded_trails) == 20
    assert len(public["trails"]) == 14
    assert all(trail["status"] == "public_beta" for trail in public["trails"])
    assert all(trail["review_status"] == "draft" for trail in public["trails"])
    assert all(trail["available_step_count"] > 0 for trail in public["trails"])
    assert all(trail["deferred_steps"] == [] for trail in public["trails"])


def test_audit_explains_exclusions_and_keeps_blocked_observations_private():
    public = _public_beta()
    audit = _audit()
    eligible_ids = {row["id"] for row in audit["observations"] if row["public_beta_eligible"]}
    excluded_rows = [row for row in audit["observations"] if not row["public_beta_eligible"]]
    assert len(eligible_ids) == 334
    assert len(excluded_rows) == 276
    assert all(row["reasons"] for row in excluded_rows)
    assert {reason: count for reason, count in audit["excluded_by_reason"].items() if count} == {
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
    for row in excluded_rows:
        assert row["primary_reason"]
        assert f'"{row["id"]}"' not in serialized
    for blocked_id in ("nbp438-draft-01", "nbp426-opus-02", "nbp005-draft-01"):
        assert blocked_id not in eligible_ids
    held = next(row for row in audit["observations"] if row["id"] == "nbp438-draft-01")
    assert "owner_editorial_hold" in held["reasons"]
    assert any(row["open_verification_task_count"] > 0 and "unresolved_verification_task" in row["reasons"]
               for row in excluded_rows)
    verbatim = next(row for row in audit["observations"] if row["id"] == "nbp426-opus-02")
    assert verbatim["transcript_overlap_12_word_sequences"] > 0
    assert "verbatim_transcript_overlap" in verbatim["reasons"]


def test_public_beta_records_preserve_attribution_qualifications_and_beta_status():
    public = _public_beta()
    audit = _audit()
    for item in public["observations"]:
        assert item["publication_status"] == "public_beta"
        assert item["review_status"] == "draft"
        assert item["content_status"] == "public_beta"
        assert item["public_beta_eligible"] is True
        assert item["beta_disclosure"]
        assert item["speaker"]
        assert item["official_source_url"] == item["episode"]["episode_url"]
        assert item["source_locator"]
        assert item["original_explanation"]
        assert isinstance(item["interpretive_qualifications"], list)
        assert isinstance(item["competing_interpretations"], list)
        assert isinstance(item["comparative_literature"], list)
        assert item["verification_status"]["open_tasks"] == []
        assert item["verification_status"]["human_editorial_approval"] == "not_reviewed"
    sample = next(item for item in public["observations"] if item["id"] == "nb249-exodus18-elohim-distinction")
    assert "Exodus 18" in sample["original_explanation"]
    assert sample["interpretive_qualifications"]
    assert sample["verification_status"]["label"] == "Public beta · AI-assisted · not formally reviewed scholarship"
    assert "AI-assisted" in sample["beta_disclosure"]
    assert "AI-assisted" in public["publication"]["disclosure"]
    assert len(public_observations()) == 334
    assert all(item["publication_status"] == "public_beta" for item in public_observations())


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


def test_passage_matching_and_routes_expose_only_public_beta_observations():
    public = _public_beta()
    eligible_ids = {item["id"] for item in public["observations"]}
    psalm = passage_observations("Psalms 82", (6,))
    assert psalm
    assert "nb249-exodus18-elohim-distinction" in {item["id"] for item in psalm}
    assert all(item["id"] in eligible_ids for item in psalm)
    assert all(item["publication_status"] == "public_beta" for item in psalm)
    assert all(item["review_status"] == "draft" for item in psalm)
    assert all(item["content_status"] == "public_beta" for item in psalm)
    assert all(item["beta_disclosure"] for item in psalm)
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
        assert client.get("/api/research/naked-bible/observations/nbp438-draft-01").status_code == 404
        assert client.get("/api/research/naked-bible/observations/nbp426-opus-02").status_code == 404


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
        assert all(record["content_status"] == "public_beta" for record in bible)
        assert all(record["review_status"] == "draft" for record in bible)
        assert all(record["beta_disclosure"] for record in bible)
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
            record.get("public_beta") and record["content_status"] == "public_beta"
            for record in all_records["results"] if record["source_id"] == "naked_bible_podcast"
        )


def test_public_beta_trails_serve_only_eligible_steps_and_label_status():
    service = ResearchTrailService(editorial_preview_enabled=False)
    assert service.availability(preview=False) == {"available": True, "count": 14, "preview_only": False}
    listing = service.list_trails(limit=100)
    assert listing["total"] == 14
    assert all(trail["status"] == "public_beta" and trail["review_status"] == "draft" for trail in listing["trails"])
    detail = service.trail_detail("opus-trail-02-two-powers-angel-of-yahweh")
    assert detail is not None
    assert detail["status"] == "public_beta"
    assert detail["beta_disclosure"]
    assert detail["available_step_count"] == len(detail["steps"])
    assert detail["unavailable_step_count"] == detail["step_count"] - len(detail["steps"])
    eligible_ids = {item["id"] for item in _public_beta()["observations"]}
    assert all(step["observation_id"] in eligible_ids for step in detail["steps"])
    step = service.trail_step(detail["trail_id"], detail["steps"][0]["order"])
    assert step is not None
    assert step["step"]["observation"]["publication_status"] == "public_beta"
    assert step["step"]["observation"]["beta_disclosure"]
    assert step["public_beta"] is True
    assert service.trail_detail("discovery-trail-01-greek-bible-of-the-apostles") is None
