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


def test_catalogue_api_lists_episode_metadata_without_claiming_research():
    app = FastAPI()
    register_naked_bible_routes(app)
    with TestClient(app) as client:
        response = client.get("/api/research/naked-bible?q=249")
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 1
        assert payload["episodes"][0]["episode_number"] == 249
        assert payload["episodes"][0]["catalogue_status"] == "catalogue_only"
        assert payload["episodes"][0]["transcript_url"].endswith("NB-249-Transcript.pdf")
        assert client.get("/api/research/naked-bible/observations/nb249-exodus18-elohim-distinction").status_code == 404
        all_episodes = client.get("/api/research/naked-bible?limit=500").json()
        assert all_episodes["total"] == 479
        assert len(all_episodes["episodes"]) == 479


def test_packaged_catalogue_keeps_all_episodes_and_exposes_no_draft_observation():
    from bhf_web.services.naked_bible import load_archive

    catalogue = load_archive()
    assert len(catalogue["episodes"]) == 479
    assert catalogue["observations"] == []
    assert all(item.get("review_status") != "draft" for item in public_observations(catalogue))
    assert all(item.get("publication_date") is None or __import__("re").fullmatch(r"\d{4}-\d{2}-\d{2}", item["publication_date"])
               for item in catalogue["episodes"])

