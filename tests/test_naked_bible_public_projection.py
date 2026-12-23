from bhf_web.services.naked_bible import passage_observations, public_observations
from fastapi import FastAPI
from fastapi.testclient import TestClient
from bhf_web.routes.naked_bible import register_naked_bible_routes


def _episode(**changes):
    return {"id": "nbp-test", "title": "Naked Bible 249: Test", "episode_number": 249,
            "episode_url": "https://nakedbiblepodcast.com/episode-249/",
            "observation_review_status": "reviewed", "publication_eligibility": "eligible", **changes}


def _observation(**changes):
    return {"id": "obs-test", "episode_id": "nbp-test", "speaker": "Episode speaker",
            "official_source_url": "https://nakedbiblepodcast.com/episode-249/",
            "source_locator": "Transcript p. 11", "original_explanation": "Reviewed observation.",
            "review_status": "reviewed", "publication_status": "eligible",
            "evidence_classification": "textual_observation", "research_domain": "biblical interpretation",
            "scripture_relationships": [{"relationship_type": "primary_passage", "reference": "Psalms 82"}],
            **changes}


def test_public_projection_hides_drafts_and_episode_level_ineligible_records():
    manifest = {"episodes": [_episode(), _episode(id="nbp-held", publication_eligibility="ineligible")],
                "observations": [_observation(), _observation(id="obs-draft", review_status="draft"),
                                 _observation(id="obs-held", episode_id="nbp-held")]}
    assert [row["id"] for row in public_observations(manifest)] == ["obs-test"]


def test_passage_projection_keeps_only_eligible_overlapping_observations():
    manifest = {"episodes": [_episode()], "observations": [
        _observation(interpretive_qualifications=["This records an argument, not a settled conclusion."]),
        _observation(id="obs-draft", review_status="draft")
    ]}
    records = passage_observations("Psalms 82:6", (6,), manifest)
    assert [row["id"] for row in records] == ["obs-test"]
    assert records[0]["applicable_passage_anchors"][0]["reference"] == "Psalms 82"
    assert "Interpretive qualifications: This records an argument" in records[0]["summary"]
    assert passage_observations("John 10:34", (34,), manifest) == []


def test_catalogue_api_lists_episode_metadata_and_public_beta_research():
    app = FastAPI()
    register_naked_bible_routes(app)
    with TestClient(app) as client:
        response = client.get("/api/research/naked-bible?q=249")
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 1
        assert payload["episodes"][0]["episode_number"] == 249
        assert payload["episodes"][0]["catalogue_status"] == "public_beta_research_available"
        assert payload["episodes"][0]["transcript_url"].endswith("NB-249-Transcript.pdf")
        assert "public beta" in payload["research_status"].lower()
        assert "community beta" in payload["research_status"].lower()
        detail = client.get("/api/research/naked-bible/observations/nb249-exodus18-elohim-distinction")
        assert detail.status_code == 200
        detail_payload = detail.json()
        assert detail_payload["publication_status"] == "public_beta"
        assert detail_payload["review_status"] == "draft"
        assert detail_payload["beta_disclosure"]
        assert detail_payload["original_explanation"]
        assert detail_payload["official_source_url"]
        assert detail_payload["episode"]["episode_number"] == 249
        community_review = client.get("/api/research/naked-bible/observations/nbp438-draft-01")
        assert community_review.status_code == 200
        assert community_review.json()["publication_status"] == "community_review"
        assert community_review.json()["community_review"] is True
        corrected = client.get("/api/research/naked-bible/observations/nbp426-opus-02")
        assert corrected.status_code == 200
        assert corrected.json()["transcript_overlap_corrected"] is True
        all_episodes = client.get("/api/research/naked-bible?limit=500").json()
        assert all_episodes["total"] == 479
        assert len(all_episodes["episodes"]) == 479


def test_packaged_catalogue_and_public_beta_preserve_status_boundaries():
    from bhf_web.services.naked_bible import load_archive

    catalogue = load_archive()
    assert len(catalogue["episodes"]) == 479
    assert catalogue["observations"] == []
    records = public_observations()
    assert len(records) == 610
    assert sum(1 for item in records if item.get("publication_status") == "public_beta") == 334
    assert sum(1 for item in records if item.get("publication_status") == "community_review") == 276
    assert all(item.get("publication_status") in {"public_beta", "community_review"} for item in records)
    assert all(item.get("review_status") == "draft" and item.get("content_status") == item.get("publication_status") for item in records)
    assert all(item.get("beta_disclosure") and item.get("verification_status") for item in records)
    assert all(item.get("review_label") and item.get("community_beta_eligible") is True for item in records)
    assert all(item.get("verification_status", {}).get("open_task_count") == 0 for item in records if item.get("publication_status") == "public_beta")
    assert sum(len(item.get("scripture_relationships", [])) for item in records) == 2351
    assert all(item.get("publication_date") is None or __import__("re").fullmatch(r"\d{4}-\d{2}-\d{2}", item["publication_date"])
               for item in catalogue["episodes"])

