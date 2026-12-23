from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from bhf_web.routes.naked_bible import register_naked_bible_routes
from bhf_web.services.naked_bible_editorial_preview import editorial_preview_enabled, passage_observations


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_PATH = ROOT / "framework/research/naked_bible/archive.json"
DECISIONS_PATH = ROOT / "docs/narrative-explorer/naked-bible-transcript-audit/consolidation/phase5d-owner-decisions.jsonl"
PUBLIC_PATH = ROOT / "bhf_web/data/naked_bible_public.json"
OWNER_IDS = {
    "HD-002", "HD-004", "HD-007", "HD-008", "HD-009", "HD-010", "HD-011",
    "HD-012", "HD-014", "HD-015", "HD-018", "HD-019", "HD-020",
}


def _app(preview: bool) -> FastAPI:
    app = FastAPI()
    register_naked_bible_routes(app, editorial_preview_enabled=preview)
    return app


def _archive():
    return json.loads(ARCHIVE_PATH.read_text(encoding="utf-8"))


def test_all_thirteen_owner_decisions_are_recorded_as_draft_inclusion_only():
    decisions = [json.loads(line) for line in DECISIONS_PATH.read_text(encoding="utf-8").splitlines()]
    assert {item["decision_id"] for item in decisions} == OWNER_IDS
    assert all(item["owner_disposition"] == "approved_for_draft_inclusion" for item in decisions)
    assert all(item["publication_eligibility"] == "not_changed" for item in decisions)
    assert all(item["human_editorial_approval"] == "not_reviewed" for item in decisions)


def test_all_thirteen_decisions_have_their_approved_treatment_in_draft_records():
    archive = _archive()
    records = {item["id"]: item for item in archive["observations"]}
    expected = {
        "HD-002": ("nbp096-draft-01", "Peor"),
        "HD-004": ("nbp160-opus-01", "purgatory"),
        "HD-007": ("nbp068-draft-01", "fictional and theological reception"),
        "HD-008": ("nbp123-sodom-discussion-01", "Genesis 19"),
        "HD-009": ("nbp386-draft-01", "Nahmanides"),
        "HD-010": ("nbp399-draft-01", "no blanket Acts passage relationship"),
        "HD-011": ("nbp029-draft-01", "overlapping or complementary fulfillment"),
        "HD-012": ("nbp220-draft-01", "incarnation is an analogy"),
        "HD-014": ("nbp284-draft-01", "human officials or judges"),
        "HD-015": ("nbp292-draft-01", "commit sacrilege"),
        "HD-018": ("nbp438-draft-01", "1 Enoch 1:9"),
        "HD-019": ("nbp458-textual-reconstruction-13-1", "do not assign Saul a definitive age"),
        "HD-020": ("nbp031-disc-root-fallacy-timao-epitimao", "specialist verification"),
    }
    for decision_id, (observation_id, expected_text) in expected.items():
        record = records[observation_id]
        assert decision_id in record["phase5d_owner_decisions"]
        assert record["review_status"] == "draft"
        assert record.get("publication_status") != "eligible"
        assert record["editorial_review_state"]["publication_eligibility_review"] == "not_changed"
        assert record["editorial_disposition"]["status"].startswith("retained_draft")
        content = json.dumps(record, ensure_ascii=False).casefold()
        assert expected_text.casefold() in content
    assert records["nbp399-draft-01"]["scripture_relationships"] == []
    assert records["nbp220-draft-01"]["scripture_relationships"] == []
    assert any(item["work"] == "2 Maccabees 9:2" for item in records["nbp292-draft-01"]["comparative_literature"])


def test_stable_ids_and_expected_archive_counts_are_preserved():
    archive = _archive()
    ids = {item["id"] for item in archive["observations"]}
    for observation_id in (
        "nbp096-draft-01", "nbp068-draft-01", "nbp386-draft-01", "nbp399-draft-01",
        "nbp029-draft-01", "nbp220-draft-01", "nbp284-draft-01", "nbp292-draft-01",
        "nbp438-draft-01", "nbp458-textual-reconstruction-13-1",
    ):
        assert observation_id in ids
    assert {"nbp160-opus-01", "nbp123-sodom-discussion-01", "nbp031-disc-root-fallacy-timao-epitimao"} <= ids
    assert len(ids) == 610
    assert sum(item["scripture_relationship_count"] for item in archive["observations"]) == 2351
    assert archive["phase5d"]["verification_tasks_baseline_preserved"] == 121


def test_hermeneutical_principles_contains_the_three_approved_method_subjects():
    records = [item for item in _archive()["observations"] if item.get("research_collection") == "hermeneutical_principles"]
    assert {item["id"] for item in records} == {
        "nbp029-draft-01", "nbp220-draft-01", "nbp031-disc-root-fallacy-timao-epitimao",
    }
    by_id = {item["id"]: item for item in records}
    assert by_id["nbp220-draft-01"]["scripture_relationships"] == []


def test_general_research_does_not_fabricate_passage_relationships():
    with TestClient(_app(True)) as client:
        payload = client.get("/api/research/naked-bible/editorial-preview/collections/general_research").json()
        keener = next(item for item in payload["observations"] if item["id"] == "nbp399-draft-01")
        assert keener["scripture_relationships"] == []
        assert keener["anchor_status"] == "withheld_no_supported_passage"
        assert keener["episode"]["episode_url"].endswith("naked-bible-399-miracles-today/")
        assert keener["source_locator"] == "Official transcript, pp. 3–7"


def test_local_preview_activation_is_explicit_and_production_fails_closed():
    assert editorial_preview_enabled({}) is False
    local = {"BHF_LOCAL_EDITORIAL_PREVIEW": "1", "BHF_ENVIRONMENT": "local"}
    assert editorial_preview_enabled(local) is True
    assert editorial_preview_enabled({**local, "NODE_ENV": "production"}) is False
    assert editorial_preview_enabled({**local, "VERCEL": "1"}) is False
    assert editorial_preview_enabled({"BHF_LOCAL_EDITORIAL_PREVIEW": "1"}) is False
    with TestClient(_app(False)) as client:
        assert client.get("/api/research/naked-bible/editorial-preview/collections/hermeneutical_principles").status_code == 404
        assert client.get("/research/naked-bible/editorial-preview").status_code == 404


def test_enabled_preview_returns_draft_details_no_store_and_source_attribution():
    with TestClient(_app(True)) as client:
        response = client.get("/api/research/naked-bible/editorial-preview/observations/nbp031-disc-root-fallacy-timao-epitimao")
        assert response.status_code == 200
        assert response.headers["cache-control"].startswith("no-store")
        detail = response.json()
        assert detail["editorial_preview"] is True
        assert detail["review_status"] == "draft"
        assert detail["publication_status"] == "withheld"
        assert detail["speaker"] == "Dr. Michael S. Heiser"
        assert detail["source_locator"] == "Official transcript, pp. 2–3"
        assert detail["episode"]["transcript_url"].endswith("NB-31-Transcript.pdf")
        assert any("Specialist verification" in task["task"] for task in detail["verification_status"]["open_tasks"])


def test_unverified_tertullian_recantation_stays_out_of_reader_facing_preview():
    with TestClient(_app(True)) as client:
        response = client.get("/api/research/naked-bible/editorial-preview/observations/nbp438-draft-01")
        assert response.status_code == 200
        assert "tertullian" not in json.dumps(response.json(), ensure_ascii=False).lower()


def test_preview_passages_return_drafts_without_changing_public_projection():
    with TestClient(_app(True)) as client:
        response = client.get("/api/research/naked-bible/editorial-preview/passages?book=Jude&chapter=1&verse_start=7&verse_end=7")
        assert response.status_code == 200
        ids = {item["id"] for item in response.json()["observations"]}
        assert "nbp123-sodom-discussion-01" in ids
        assert "nbp438-draft-01" not in ids
        assert response.headers["cache-control"].startswith("no-store")
        jude = client.get("/api/research/naked-bible/editorial-preview/passages?book=Jude&chapter=1&verse_start=14&verse_end=15")
        assert "nbp438-draft-01" in {item["id"] for item in jude.json()["observations"]}

    spec = importlib.util.spec_from_file_location("naked_bible_research", ROOT / "tools/naked_bible_research.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    assert module.public_projection(_archive()) == json.loads(PUBLIC_PATH.read_text(encoding="utf-8"))


def test_representative_passages_only_show_records_with_existing_relationships():
    expected = {
        ("Genesis", 6): "nbp068-draft-01",
        ("Deuteronomy", 32): "nbp286-deuteronomy-32-worldview-draft-01",
        ("Psalms", 82): "nbp284-draft-01",
        ("Isaiah", 6): "nbp217-draft-01",
        ("Ezekiel", 16): "nbp123-sodom-discussion-01",
        ("Exodus", 18): "nbp284-draft-01",
        ("Matthew", 19): "nbp031-disc-root-fallacy-timao-epitimao",
        ("Mark", 1): "nbp031-disc-root-fallacy-timao-epitimao",
        ("Romans", 2): "nbp292-draft-01",
        ("1 Samuel", 13): "nbp458-textual-reconstruction-13-1",
    }
    for (book, chapter), observation_id in expected.items():
        records = passage_observations(book, chapter)
        assert observation_id in {record["id"] for record in records}
        assert all(record["applicable_passage_anchors"] for record in records)


def test_preview_code_and_service_worker_keep_draft_responses_out_of_offline_caches():
    service_worker = (ROOT / "bhf_web/static/sw.js").read_text(encoding="utf-8")
    assert 'requestUrl.pathname.startsWith("/api/research/naked-bible/editorial-preview/")' in service_worker
    assert 'fetch(event.request, {cache: "no-store"})' in service_worker
    preview_client = (ROOT / "bhf_web/static/naked-bible-editorial-preview.js").read_text(encoding="utf-8")
    assert 'cache: "no-store"' in preview_client
