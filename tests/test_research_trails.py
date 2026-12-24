from __future__ import annotations

import hashlib
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from bhf_web.routes.unified_research import register_unified_research_routes
from bhf_web.services.naked_bible_editorial_preview import load_preview_snapshot
from bhf_web.services.research_trails import ResearchTrailError, ResearchTrailService


ROOT = Path(__file__).resolve().parents[1]
TRAILS_PATH = ROOT / "docs/narrative-explorer/naked-bible-transcript-audit/consolidation/consolidated-research-trails.jsonl"
ARCHIVE_PATH = ROOT / "framework/research/naked_bible/archive.json"
PUBLIC_PATH = ROOT / "bhf_web/data/naked_bible_public.json"


def _trails() -> list[dict]:
    return [json.loads(line) for line in TRAILS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]


def _hashes() -> dict[str, str]:
    return {
        str(path): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (TRAILS_PATH, ARCHIVE_PATH, PUBLIC_PATH)
    }


class _LibraryStub:
    def __init__(self, trail_service: ResearchTrailService) -> None:
        self.trail_service = trail_service
        self.editorial_preview_enabled = trail_service.editorial_preview_enabled

    def search(self, **kwargs):
        return {
            "schema_version": "1.0",
            "completeness": "complete",
            "total_matching_records": 0,
            "known_matching_records": 0,
            "returned_records": 0,
            "additional_records_available": False,
            "sources": [],
            "facets": {"subjects": [], "sources": [], "evidence_classifications": []},
            "pagination": {"limit": kwargs["limit"], "returned_count": 0, "has_more": False, "next_cursor": None},
            "results": [],
        }


def _preview_service() -> ResearchTrailService:
    return ResearchTrailService(editorial_preview_enabled=True)


def _public_service() -> ResearchTrailService:
    return ResearchTrailService(editorial_preview_enabled=False)


def test_inventory_matches_twenty_drafts_and_172_ordered_steps():
    trails = _trails()
    ids = [trail["trail_id"] for trail in trails]
    assert len(trails) == 20
    assert len(set(ids)) == 20
    assert all(trail["status"] == "draft" for trail in trails)
    steps = [step for trail in trails for step in trail["steps"]]
    assert len(steps) == 172
    assert sum(len(trail.get("deferred_steps") or []) for trail in trails) == 41
    for trail in trails:
        assert trail["trail_id"] == trail["trail_id"].strip()
        assert trail["title"].strip()
        assert trail["description"].strip()
        assert isinstance(trail.get("anchors"), dict) and trail["anchors"]
        assert isinstance(trail.get("caveats"), list)
        orders = [step["order"] for step in trail["steps"]]
        assert orders == sorted(orders)
        assert len(orders) == len(set(orders))
        assert all(step["observation_id"] for step in trail["steps"])
        assert all(step["linking_rationale"] for step in trail["steps"])
        assert all(step["relationship_type"] for step in trail["steps"])


def test_preview_list_is_lightweight_and_searchable_by_title_and_metadata():
    service = _preview_service()
    result = service.list_trails(preview=True, limit=100)
    assert result["total"] == 20
    assert result["returned_count"] == 20
    assert result["available"] is True
    assert result["completeness"] == "complete"
    assert all("steps" not in summary for summary in result["trails"])
    assert all(summary["available_step_count"] == summary["step_count"] for summary in result["trails"])
    assert all(summary["draft_only"] and summary["preview"] for summary in result["trails"])

    by_title = service.list_trails(query="Melchizedek", preview=True)
    assert [item["trail_id"] for item in by_title["trails"]] == ["opus-trail-05-melchizedek"]
    by_metadata = service.list_trails(query="interpretive_association", preview=True)
    assert "opus-trail-01-deuteronomy32-worldview" in {item["trail_id"] for item in by_metadata["trails"]}
    by_metadata_title = service.list_trails(query="Second Temple", preview=True)
    assert [item["trail_id"] for item in by_metadata_title["trails"]] == ["opus-trail-08-jude-second-temple"]
    by_facet = service.list_trails(query="thematic", preview=True, limit=100)
    assert by_facet["total"] == 20


def test_passage_relevance_uses_recorded_scripture_anchors_only():
    service = _preview_service()
    trails = _trails()
    anchors_by_id = {trail["trail_id"]: set((trail.get("anchors") or {}).keys()) for trail in trails}

    psalm = service.list_trails(book="Psalm", chapter=82, preview=True, limit=100)
    assert psalm["total"] == 4
    for summary in psalm["trails"]:
        assert any(reference.startswith("Psalm") or reference.startswith("Psalms") for reference in anchors_by_id[summary["trail_id"]])

    melchizedek = service.list_trails(book="Genesis", chapter=14, verse_start=17, verse_end=20, preview=True)
    assert [item["trail_id"] for item in melchizedek["trails"]] == ["opus-trail-05-melchizedek"]
    no_match = service.list_trails(book="Genesis", chapter=14, verse_start=1, verse_end=3, preview=True)
    assert no_match["total"] == 0
    assert no_match["available"] is False

    # Selected verses are checked against the anchors: only the trail with a
    # whole-chapter Psalm 82 anchor includes verse 3, while verse 1 matches four.
    verse_three = service.list_trails(book="Psalm", chapter=82, selected_verses="3", preview=True, limit=100)
    assert [item["trail_id"] for item in verse_three["trails"]] == ["opus-trail-01-deuteronomy32-worldview"]


def test_detail_preserves_recorded_order_rationale_caveats_and_deferred_steps():
    service = _preview_service()
    detail = service.trail_detail("opus-trail-08-jude-second-temple", preview=True)
    assert detail is not None
    assert detail["trail_id"] == "opus-trail-08-jude-second-temple"
    assert detail["status"] == "draft"
    assert detail["step_count"] == 6
    assert detail["available_step_count"] == 6
    assert [step["order"] for step in detail["steps"]] == [1, 2, 3, 4, 5, 6]
    assert all(step["step_status"] == "available" for step in detail["steps"])
    assert all(step["linking_rationale"] for step in detail["steps"])
    assert detail["caveats"]
    assert isinstance(detail["deferred_steps"], list)
    assert detail["anchors"]
    assert service.trail_detail("unknown-trail", preview=True) is None


def test_every_recorded_step_resolves_to_its_original_observation_identity():
    service = _preview_service()
    archive = json.loads(ARCHIVE_PATH.read_text(encoding="utf-8"))
    archive_ids = {item["id"] for item in archive["observations"]}
    checked = 0
    for trail in _trails():
        detail = service.trail_detail(trail["trail_id"], preview=True)
        assert detail is not None
        for step in detail["steps"]:
            payload = service.trail_step(trail["trail_id"], step["order"], preview=True)
            assert payload is not None
            assert payload["step"]["order"] == step["order"]
            assert payload["step"]["observation_id"] == step["observation_id"]
            assert payload["step"]["source_id"] == "naked_bible_podcast"
            assert payload["step"]["record_identity"] == f"naked_bible_podcast|{step['observation_id']}"
            assert payload["step"]["observation_id"] in archive_ids
            assert payload["step"]["step_status"] == "available"
            observation = payload["step"]["observation"]
            assert observation["id"] == step["observation_id"]
            assert observation["original_explanation"].strip()
            assert observation["episode"]["episode_number"]
            assert observation["episode"]["episode_url"].endswith("/")
            assert observation["episode"]["transcript_url"]
            assert observation["source_locator"]
            assert observation["evidence_classification"]
            assert isinstance(observation["scripture_relationships"], list)
            assert isinstance(observation["interpretive_qualifications"], list)
            assert isinstance(observation.get("competing_interpretations", []), list)
            assert isinstance(observation.get("comparative_literature", []), list)
            assert "verification_status" in observation
            if step["observation_id"] == "nbp438-draft-01":
                assert observation["competing_interpretations"]
            checked += 1
    assert checked == 172


def test_passage_relevance_does_not_use_step_order_or_observation_relationships_without_anchors():
    snapshot = {
        "archive": {
            "observations": [
                {
                    "id": "draft-one",
                    "review_status": "draft",
                    "episode_id": "ep-1",
                    "original_explanation": "Observation tied to Exodus 20.",
                    "scripture_relationships": [{"reference": "Exodus 20:1", "relationship_type": "direct"}],
                }
            ]
        },
        "episodes": {"ep-1": {"title": "Episode 1"}},
        "trails": [
            {
                "trail_id": "ordered-trail",
                "title": "Ordered trail",
                "description": "Has a step with another passage relationship but a different recorded anchor.",
                "status": "draft",
                "anchors": {"Genesis 1:1": ["draft-one"]},
                "caveats": [],
                "steps": [
                    {"order": 1, "observation_id": "draft-one", "episode_number": 1, "source": "draft", "linking_rationale": "Recorded rationale.", "relationship_type": "interpretive_association"}
                ],
            }
        ],
        "verification_tasks": {},
        "signature": "test-anchor-only",
    }
    service = ResearchTrailService(editorial_preview_enabled=True, snapshot_provider=lambda: snapshot)
    assert service.list_trails(book="Genesis", chapter=1, preview=True)["total"] == 1
    assert service.list_trails(book="Exodus", chapter=20, preview=True)["total"] == 0
    assert service.list_trails(book="Exodus", chapter=20, selected_verses="1", preview=True)["total"] == 0


def test_missing_observation_is_exposed_as_an_explicit_unavailable_step():
    snapshot = {
        "archive": {
            "observations": [
                {
                    "id": "present-draft",
                    "review_status": "draft",
                    "episode_id": "ep-1",
                    "original_explanation": "Present observation.",
                    "competing_interpretations": ["A competing reading."],
                    "comparative_literature": [{"work": "1 Enoch 1:9", "relationship": "comparison"}],
                    "verification_tasks": ["Verify the citation."],
                }
            ]
        },
        "episodes": {"ep-1": {"title": "Episode 1"}},
        "trails": [
            {
                "trail_id": "trail-with-missing-step",
                "title": "Trail with missing step",
                "description": "Keeps unresolved source records visible.",
                "status": "draft",
                "anchors": {"Psalm 82:1": ["missing-draft"]},
                "caveats": [],
                "steps": [
                    {"order": 1, "observation_id": "present-draft", "episode_number": 1, "source": "draft", "linking_rationale": "First rationale.", "relationship_type": "direct"},
                    {"order": 2, "observation_id": "missing-draft", "episode_number": 2, "source": "draft", "linking_rationale": "Second rationale.", "relationship_type": "interpretive_association"},
                ],
            }
        ],
        "verification_tasks": {},
        "signature": "test-missing",
    }
    service = ResearchTrailService(editorial_preview_enabled=True, snapshot_provider=lambda: snapshot)
    detail = service.trail_detail("trail-with-missing-step", preview=True)
    assert detail is not None
    assert detail["step_count"] == 2
    assert detail["available_step_count"] == 1
    assert detail["unavailable_step_count"] == 1
    assert detail["coverage"] == {"status": "partial", "unavailable_step_count": 1}
    assert [step["step_status"] for step in detail["steps"]] == ["available", "unavailable"]
    assert detail["steps"][1]["unavailable_reason"] == "source_observation_unavailable"

    present = service.trail_step("trail-with-missing-step", 1, preview=True)
    assert present is not None
    present_observation = present["step"]["observation"]
    assert present_observation["id"] == "present-draft"
    assert present_observation["competing_interpretations"] == ["A competing reading."]
    assert present_observation["comparative_literature"] == [{"work": "1 Enoch 1:9", "relationship": "comparison"}]
    assert present_observation["verification_status"]["open_tasks"][0]["task"] == "Verify the citation."

    missing = service.trail_step("trail-with-missing-step", 2, preview=True)
    assert missing is not None
    assert missing["step"]["step_status"] == "unavailable"
    assert missing["step"]["observation"] is None
    assert missing["step"]["linking_rationale"] == "Second rationale."
    assert service.trail_step("trail-with-missing-step", 3, preview=True) is None


def test_public_projection_and_preview_fail_closed_without_draft_leaks():
    preview = _preview_service()
    public = _public_service()
    before = _hashes()

    assert preview.availability(preview=True) == {"available": True, "count": 20, "preview_only": True}
    assert public.availability(preview=False) == {"available": True, "count": 20, "preview_only": False}
    try:
        public.list_trails(preview=True)
        raise AssertionError("production preview list must fail closed")
    except ResearchTrailError:
        pass
    try:
        public.trail_detail("opus-trail-01-deuteronomy32-worldview", preview=True)
        raise AssertionError("production preview detail must fail closed")
    except ResearchTrailError:
        pass

    public_list = public.list_trails()
    assert public_list["total"] == 20
    assert public_list["available"] is True
    assert all(item["status"] == "community_beta" and item["review_status"] == "draft" for item in public_list["trails"])
    assert all(item["community_beta"] is True and item["review_label"] for item in public_list["trails"])
    assert sum(item["step_count"] for item in public_list["trails"]) == 172
    assert sum(item["available_step_count"] for item in public_list["trails"]) == 172
    assert all(item["unavailable_step_count"] == 0 for item in public_list["trails"])
    assert "discovery-trail-01-greek-bible-of-the-apostles" in json.dumps(public_list)
    assert public.trail_detail("discovery-trail-01-greek-bible-of-the-apostles") is not None
    assert public.trail_step("discovery-trail-01-greek-bible-of-the-apostles", 1) is not None

    detail = public.trail_detail("opus-trail-02-two-powers-angel-of-yahweh")
    assert detail is not None
    assert detail["status"] == "community_beta"
    assert detail["community_beta"] is True
    assert detail["review_status"] == "draft"
    assert detail["step_count"] == 15
    assert detail["available_step_count"] == 15
    assert detail["unavailable_step_count"] == 0
    assert detail["review_label"]
    assert "draft" not in {step.get("step_status") for step in detail["steps"]}
    assert all(step["review_label"] for step in detail["steps"])
    assert all(step["observation_id"] in {row["id"] for row in json.loads((ROOT / "bhf_web/data/naked_bible_public_beta.json").read_text())["observations"]} for step in detail["steps"])
    step = public.trail_step("opus-trail-02-two-powers-angel-of-yahweh", detail["steps"][0]["order"])
    assert step is not None
    assert step["step"]["step_status"] == "available"
    assert step["step"]["observation"]["publication_status"] in {"public_beta", "community_review"}
    assert step["step"]["observation"]["review_status"] == "draft"
    assert step["step"]["review_label"]
    assert step["public_beta"] is True
    assert "nbp438-draft-01" not in json.dumps(detail)
    review_detail = public.trail_detail("discovery-trail-01-greek-bible-of-the-apostles")
    assert review_detail is not None
    assert review_detail["community_beta"] is True
    assert review_detail["available_step_count"] == review_detail["step_count"]

    archive = json.loads(ARCHIVE_PATH.read_text(encoding="utf-8"))
    assert len(archive["observations"]) == 610
    assert len(json.loads(PUBLIC_PATH.read_text(encoding="utf-8")).get("observations", [])) == 0
    assert all(trail["status"] == "draft" for trail in _trails())
    assert _hashes() == before


def test_eligible_published_trail_is_served_publicly_while_draft_sibling_stays_hidden():
    snapshot = {
        "archive": {
            "observations": [
                {"id": "public-1", "review_status": "published", "original_explanation": "Public.", "episode": {"title": "Episode 1"}},
                {"id": "draft-1", "review_status": "draft", "original_explanation": "Draft.", "episode": {"title": "Episode 2"}},
            ]
        },
        "episodes": {},
        "trails": [
            {
                "trail_id": "published-trail",
                "title": "Published trail",
                "description": "Eligible trail.",
                "status": "published",
                "anchors": {"Psalm 82:1": ["public-1"]},
                "steps": [{"order": 1, "observation_id": "public-1", "linking_rationale": "Reason.", "relationship_type": "direct"}],
            },
            {
                "trail_id": "draft-trail",
                "title": "Draft trail title must not leak",
                "description": "Draft trail.",
                "status": "draft",
                "anchors": {"Psalm 82:1": ["public-1"]},
                "steps": [{"order": 1, "observation_id": "public-1", "linking_rationale": "Reason.", "relationship_type": "direct"}],
            },
        ],
        "verification_tasks": {},
        "signature": "test-public",
    }
    service = ResearchTrailService(
        editorial_preview_enabled=False,
        snapshot_provider=lambda: snapshot,
        public_observation_provider=lambda: [snapshot["archive"]["observations"][0]],
    )
    listing = service.list_trails(book="Psalm", chapter=82)
    assert [item["trail_id"] for item in listing["trails"]] == ["published-trail"]
    assert "Draft trail title must not leak" not in json.dumps(listing)
    detail = service.trail_detail("published-trail")
    assert detail is not None
    assert detail["status"] == "published"
    step = service.trail_step("published-trail", 1)
    assert step is not None
    assert step["step"]["observation"]["id"] == "public-1"
    assert step["step"]["observation"]["editorial_preview"] is False
    assert service.trail_detail("draft-trail") is None


def test_route_contract_preview_gate_no_store_and_validation():
    service = _preview_service()
    app = FastAPI()
    register_unified_research_routes(app, service=service, trail_service=service)
    with TestClient(app) as client:
        listing = client.get("/api/research/trails", params={"preview": "true", "limit": 100})
        assert listing.status_code == 200
        assert listing.headers["cache-control"] == "no-store, private, max-age=0"
        assert listing.json()["total"] == 20
        detail = client.get("/api/research/trails/opus-trail-05-melchizedek", params={"preview": "true"})
        assert detail.status_code == 200
        assert detail.headers["cache-control"] == "no-store, private, max-age=0"
        assert detail.json()["trail_id"] == "opus-trail-05-melchizedek"
        step = client.get("/api/research/trails/opus-trail-05-melchizedek/steps/1", params={"preview": "true"})
        assert step.status_code == 200
        assert step.json()["step"]["step_status"] == "available"
        assert client.get("/api/research/trails/unknown", params={"preview": "true"}).status_code == 404
        assert client.get("/api/research/trails/opus-trail-05-melchizedek", params={"preview": "true", "limit": 5}).status_code == 200
        assert client.get("/api/research/trails/opus-trail-05-melchizedek/steps/0", params={"preview": "true"}).status_code == 422
        bad = client.get("/api/research/trails", params={"preview": "true", "book": "Psalm"})
        assert bad.status_code == 422
        assert client.get("/api/research/trails", params={"limit": 999}).status_code == 422

    public_service = _public_service()
    public_app = FastAPI()
    register_unified_research_routes(public_app, service=_LibraryStub(public_service), trail_service=public_service)
    with TestClient(public_app) as client:
        assert client.get("/api/research/trails", params={"preview": "true"}).status_code == 404
        assert client.get("/api/research/trails/opus-trail-01-deuteronomy32-worldview", params={"preview": "true"}).status_code == 404
        assert client.get("/api/research/trails/opus-trail-01-deuteronomy32-worldview/steps/1", params={"preview": "true"}).status_code == 404
        public_list = client.get("/api/research/trails")
        assert public_list.status_code == 200
        assert public_list.json()["total"] == 20
        assert all(item["status"] == "community_beta" for item in public_list.json()["trails"])
        assert "discovery-trail-01-greek-bible-of-the-apostles" in public_list.text
        assert client.get("/api/research/trails/discovery-trail-01-greek-bible-of-the-apostles").status_code == 200
        library = client.get("/api/research/library")
        assert library.status_code == 200
        assert library.json()["research_trails"] == {"available": True, "count": 20, "preview_only": False}
