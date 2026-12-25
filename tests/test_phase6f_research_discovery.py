from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from bhf_web.routes.naked_bible import register_naked_bible_routes
from bhf_web.services.companion_context import CompanionContextService
from bhf_web.services.naked_bible import passage_observations
from bhf_web.services.research_trails import ResearchTrailService
from bhf_web.services.unified_research import UnifiedResearchService

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_BETA_PATH = ROOT / "bhf_web/data/naked_bible_public_beta.json"

JOHN_10_CHAPTER_IDS = [
    "nbp109-draft-01",
    "nbp147-draft-01",
    "nbp341-draft-01",
    "nbp349-draft-01",
]
JOHN_10_34_IDS = ["nbp109-draft-01", "nbp349-draft-01"]


class _Commentary:
    def lookup_passage(self, *_args, **_kwargs):
        return []

    def lookup_chapter(self, *_args, **_kwargs):
        return []

    def count_passage(self, *_args, **_kwargs):
        return 0

    def count_chapter(self, *_args, **_kwargs):
        return 0


class _WordStudy:
    def __init__(self):
        self.repository = SimpleNamespace(count_passage_words=lambda *_args, **_kwargs: 0)


class _CanonicalLibrary:
    def retrieve_by_scripture_reference(self, _reference, **_kwargs):
        return []


def _companion_service(tmp_path):
    return CompanionContextService(
        study_db_path=tmp_path / "study.sqlite",
        commentary_db_path=tmp_path / "commentary.sqlite",
        commentary_service=_Commentary(),
        word_study_service=_WordStudy(),
        canonical_library_provider=lambda: _CanonicalLibrary(),
        translation_provider=lambda: [],
    )


def _naked_bible_ids(payload):
    return [
        record["id"]
        for record in payload["passage_discovery"]["records"]
        if record["domain"] == "naked_bible"
    ]


def _search_ids(service, **params):
    result = service.search(scope="passage", limit=50, **params)
    return [
        record["id"]
        for record in result["results"]
        if record["source_id"] == "naked_bible_podcast"
    ]


def test_phase6f_chapter_and_verse_discovery_through_companion_context(tmp_path):
    service = _companion_service(tmp_path)
    with patch(
        "bhf_web.services.companion_context.list_passage_map_summaries",
        return_value={"places": [], "routes": []},
    ), patch(
        "bhf_web.services.companion_context.list_archaeology_passage_summaries",
        return_value=[],
    ):
        chapter = service.build(book="John", chapter=10)
        assert chapter["scope"] == "chapter"
        assert chapter["reference"] == "John 10"
        assert chapter["passage_discovery"]["status"] == "complete"
        assert _naked_bible_ids(chapter) == JOHN_10_CHAPTER_IDS
        assert all(
            any(anchor["reference"].startswith("John 10:") for anchor in record["applicable_passage_anchors"])
            for record in chapter["passage_discovery"]["records"]
            if record["domain"] == "naked_bible"
        )

        verse = service.build(
            book="John",
            chapter=10,
            verse_start=34,
            verse_end=34,
            selected_verses=[34],
        )
        assert verse["scope"] == "passage"
        assert verse["reference"] == "John 10:34"
        assert _naked_bible_ids(verse) == JOHN_10_34_IDS
        for record in verse["passage_discovery"]["records"]:
            if record["domain"] != "naked_bible":
                continue
            assert all(
                anchor["reference"] != "John 10:11"
                and anchor["reference"] != "John 10:14"
                for anchor in record["applicable_passage_anchors"]
            )

        next_chapter = service.build(book="John", chapter=11)
        assert "nbp109-draft-01" not in _naked_bible_ids(next_chapter)
        assert "nbp349-draft-01" not in _naked_bible_ids(next_chapter)
        assert _naked_bible_ids(next_chapter) == ["nbp342-draft-01"]


def test_phase6f_noncontiguous_verse_selections_filter_to_selected_verses(tmp_path):
    service = _companion_service(tmp_path)
    with patch(
        "bhf_web.services.companion_context.list_passage_map_summaries",
        return_value={"places": [], "routes": []},
    ), patch(
        "bhf_web.services.companion_context.list_archaeology_passage_summaries",
        return_value=[],
    ):
        later_pair = service.build(book="John", chapter=10, selected_verses=[30, 34])
        assert later_pair["reference"] == "John 10"
        assert _naked_bible_ids(later_pair) == JOHN_10_34_IDS

        around_gap = service.build(book="John", chapter=10, selected_verses=[11, 34])
        assert _naked_bible_ids(around_gap) == JOHN_10_CHAPTER_IDS

        gap_only = service.build(book="John", chapter=10, selected_verses=[11])
        assert _naked_bible_ids(gap_only) == ["nbp147-draft-01", "nbp341-draft-01"]

        excluded_gap = service.build(book="John", chapter=10, selected_verses=[2, 3])
        assert "nbp109-draft-01" not in _naked_bible_ids(excluded_gap)
        assert "nbp349-draft-01" not in _naked_bible_ids(excluded_gap)


def test_phase6f_unified_research_library_passage_search_matches_chapter_and_verse_context():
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
    with patch(
        "bhf_web.services.unified_research.ArchaeologyService",
        side_effect=RuntimeError("no local db"),
    ), patch(
        "bhf_web.services.unified_research.get_biblical_place_markers",
        return_value=[],
    ), patch(
        "bhf_web.services.unified_research.get_map_routes",
        return_value=[],
    ):
        assert _search_ids(service, book="John", chapter=10) == JOHN_10_CHAPTER_IDS
        assert _search_ids(
            service,
            book="John",
            chapter=10,
            verse_start=34,
            verse_end=34,
            selected_verses=[34],
        ) == JOHN_10_34_IDS
        assert _search_ids(service, book="John", chapter=10, selected_verses=[30, 34]) == JOHN_10_34_IDS
        assert _search_ids(service, book="John", chapter=10, selected_verses=[11, 34]) == JOHN_10_CHAPTER_IDS
        assert _search_ids(
            service,
            book="John",
            chapter=10,
            verse_start=11,
            verse_end=34,
            selected_verses="11,34",
            reference="John 10:11,34",
        ) == JOHN_10_CHAPTER_IDS
        assert _search_ids(
            service,
            book="John",
            chapter=10,
            verse_start=34,
            verse_end=34,
            selected_verses="34",
            reference="John 10:34",
        ) == JOHN_10_34_IDS
        assert _search_ids(service, book="John", chapter=11) == ["nbp342-draft-01"]


def test_phase6f_detail_views_keep_complete_disclosures_and_provenance():
    app = FastAPI()
    register_naked_bible_routes(app)
    with TestClient(app) as client:
        detail = client.get("/api/research/naked-bible/observations/nbp109-draft-01")
        assert detail.status_code == 200
        payload = detail.json()
        assert payload["review_label"] == "Public beta · AI-assisted · not formally reviewed scholarship"
        assert "Transcript reuse permission is not verified." in payload["beta_disclosure"]
        assert "not formally reviewed scholarship" in payload["beta_disclosure"]
        assert payload["verification_status"]["human_editorial_approval"] == "not_reviewed"
        assert "Transcript reuse permission is not verified." in payload["verification_status"]["rights_reuse"]
        assert payload["interpretive_qualifications"]
        assert isinstance(payload["competing_interpretations"], list)
        assert isinstance(payload["comparative_literature"], list)
        assert isinstance(payload["verification_status"]["open_tasks"], list)
        assert payload["source_locator"]
        assert payload["official_source_url"]
        assert payload["episode"]["transcript_url"]
        assert payload["verification_status"]["source_grounding"]

        review_detail = client.get("/api/research/naked-bible/observations/nbp004-draft-01")
        assert review_detail.status_code == 200
        review_payload = review_detail.json()
        assert review_payload["community_review"] is True
        assert "previously withheld from the public beta" in review_payload["beta_disclosure"]
        assert "Transcript reuse permission is not verified." in review_payload["beta_disclosure"]

    trail_service = ResearchTrailService(editorial_preview_enabled=False)
    trail = trail_service.trail_detail("opus-trail-02-two-powers-angel-of-yahweh")
    assert trail is not None
    assert trail["beta_disclosure"]
    assert trail["steps"]
    assert all(step["review_label"] for step in trail["steps"])
    step = trail_service.trail_step(trail["trail_id"], trail["steps"][0]["order"])
    assert step is not None
    observation = step["step"]["observation"]
    assert observation["beta_disclosure"]
    assert observation["review_label"]
    assert observation["official_source_url"] or observation.get("episode", {}).get("episode_url")


def test_phase6f_preserves_community_beta_integrity_counts():
    public = json.loads(PUBLIC_BETA_PATH.read_text(encoding="utf-8"))
    publication = public["publication"]
    assert publication["archive_observations"] == 610
    assert len(public["observations"]) == 610
    assert publication["community_beta_episodes"] == 455
    assert sum(len(item["scripture_relationships"]) for item in public["observations"]) == 2351
    assert publication["community_beta_scripture_relationships"] == 2351
    assert publication["community_beta_trails"] == 20
    assert len(public["trails"]) == 20
    assert publication["trail_steps"] == 172
    assert sum(trail["available_step_count"] for trail in public["trails"]) == 172
    assert all(item["review_status"] == "draft" for item in public["observations"])
    assert all(trail["status"] == "community_beta" for trail in public["trails"])
    assert all(trail["review_status"] == "draft" for trail in public["trails"])
    assert publication["human_review_status"] == "not_reviewed"
    assert publication["rights_reuse_status"] == "transcript_reuse_not_verified"
    assert publication["excluded_observations"] == 0
    assert publication["withheld_observations"] == 0


def test_phase6f_passage_observation_projection_keeps_review_labels_and_beta_status():
    records = passage_observations("John 10", (34,))
    assert [record["id"] for record in records] == JOHN_10_34_IDS
    assert all(record["review_status"] == "draft" for record in records)
    assert all(record["publication_status"] in {"public_beta", "community_review"} for record in records)
    assert all(record["beta_disclosure"] for record in records)
    assert all(record["review_label"] for record in records)
    assert all(record["human_review_required"] is True for record in records)
    assert all(record["navigation"]["kind"] == "naked_bible_observation" for record in records)
