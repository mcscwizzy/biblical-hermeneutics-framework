from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools import naked_bible_batch_runner as runner
from tools import naked_bible_research as nb


def _episode(number: int, slug: str) -> dict:
    url = f"https://nakedbiblepodcast.com/episode-{number}/"
    html = f'<h4><a href="{url}">Naked Bible {number}: {slug}</a></h4>'
    return nb.new_manifest(nb.inventory(html))["episodes"][0]


def _record(episode: dict, rid: str, *, complete: bool = False) -> dict:
    return {
        "id": rid,
        "episode_id": episode["id"],
        "speaker": "Dr. Michael S. Heiser",
        "official_source_url": episode["episode_url"],
        "source_locator": "Official transcript, p. 1",
        "original_explanation": "Heiser makes a bounded interpretive argument about the passage in the episode.",
        "interpretive_qualifications": [],
        "evidence_classification": "secondary_source_interpretation",
        "research_domain": "biblical interpretation",
        "scripture_relationship_count": 1,
        "scripture_relationships": [{"relationship_type": "primary_passage", "reference": "Acts 14:8-20"}],
        "review_status": "draft",
        "editorial_review_state": {
            "automated_text_matching": "completed",
            "human_editorial_approval": "not_reviewed",
            "publication_eligibility_review": "not_changed",
            "substantive_ai_assisted_source_inspection": "completed" if complete else "pending",
            "substantive_inspection_note": "Already inspected on pp. 1–2." if complete else None,
        },
        "automated_grounding": {"status": "old automated result"},
        "automated_grounding_history": [{"status": "older result"}],
    }


def _manifest() -> dict:
    episodes = [_episode(51, "Second"), _episode(50, "First")]
    manifest = {
        "schema_version": "2.0",
        "episodes": episodes,
        "observations": [
            _record(episodes[0], "nbp051-draft-01"),
            _record(episodes[1], "nbp050-draft-01"),
            _record(episodes[1], "nbp050-already-complete", complete=True),
        ],
    }
    return manifest


def _proposal(rid: str, *, page: int = 1, note: str | None = None) -> dict:
    return {
        "id": rid,
        "speaker": "Dr. Michael S. Heiser",
        "source_locator": f"Official transcript, p. {page}",
        "original_explanation": "Heiser argues that the event at Lystra is explained through local recognition of divine visitors; Paul and Barnabas reject that interpretation and redirect the crowd.",
        "interpretive_qualifications": ["This records Heiser's reading of the episode, not an adjudicated historical conclusion."],
        "evidence_classification": "secondary_source_interpretation",
        "research_domain": "biblical interpretation and ancient context",
        "scripture_relationships": [{"relationship_type": "primary_passage", "reference": "Acts 14:8-20"}],
        "substantive_inspection_note": note or f"Inspected p. {page}: verified Heiser's specific reading of Acts 14:8-20, the crowd's reaction, and the apostles' response in the dialogue.",
    }


def _write_transcripts(manifest: dict, path: Path) -> None:
    path.mkdir()
    for episode in manifest["episodes"]:
        (path / f"{episode['id']}.txt").write_text(
            "Header\nDialogue about Acts 14 and the crowd at Lystra.\fSecond dialogue page.\n",
            encoding="utf-8",
        )


def test_pending_selection_is_episode_ordered_and_preserves_completed_records():
    manifest = _manifest()
    rows = runner.select_batch(manifest, 2)
    assert [row["id"] for row in rows] == ["nbp050-draft-01", "nbp051-draft-01"]
    assert runner.state_summary(manifest) == {"observations": 3, "completed": 1, "pending": 2}


def test_worker_result_requires_exact_assigned_ids_and_observation_specific_pages(tmp_path):
    manifest = _manifest()
    text_dir = tmp_path / "text"
    _write_transcripts(manifest, text_dir)
    assigned = runner.select_batch(manifest, 1)
    with pytest.raises(runner.BatchError, match="incomplete or out of scope"):
        runner.validate_worker_result(
            {"results": [], "new_observations": []}, manifest, assigned, text_dir,
        )
    proposal = _proposal(assigned[0]["id"], page=3)
    with pytest.raises(runner.BatchError, match="beyond the local transcript"):
        runner.validate_worker_result(
            {"results": [proposal], "new_observations": []}, manifest, assigned, text_dir,
        )


def test_note_page_parser_ignores_scripture_chapter_and_verse_numbers():
    note = "Inspected pp. 2–3: verified the Acts 14:8–20 discussion and Paul's response."
    assert runner._inspection_note_pages(note) == {2, 3}


def test_consolidation_preserves_ids_review_state_rights_and_public_projection(tmp_path):
    manifest = _manifest()
    text_dir = tmp_path / "text"
    _write_transcripts(manifest, text_dir)
    assigned = runner.select_batch(manifest, 1)
    proposal = _proposal(assigned[0]["id"])
    created = {
        **_proposal("nbp050-distinct-language-claim"),
        "episode_id": assigned[0]["episode_id"],
        "id": "nbp050-distinct-language-claim",
    }
    before_public = nb.public_projection(manifest)
    previous_ids = {row["id"] for row in manifest["observations"]}
    stale, created_ids = runner.apply_worker_result(manifest, assigned, {proposal["id"]: proposal}, [created])
    assert stale == ["nbp050-distinct-language-claim", "nbp050-draft-01"]
    assert created_ids == ["nbp050-distinct-language-claim"]
    assert previous_ids.issubset({row["id"] for row in manifest["observations"]})
    changed = next(row for row in manifest["observations"] if row["id"] == proposal["id"])
    assert changed["review_status"] == "draft"
    assert changed["editorial_review_state"]["human_editorial_approval"] == "not_reviewed"
    assert changed["editorial_review_state"]["substantive_ai_assisted_source_inspection"] == "completed"
    assert changed["automated_grounding"] == {"status": "old automated result"}
    new = next(row for row in manifest["observations"] if row["id"] == created["id"])
    assert new["review_status"] == "draft"
    runner.refresh_grounding(manifest, stale, text_dir)
    assert new["automated_grounding"]["method"] == "automated transcript page inspection"
    assert new["automated_grounding"]["human_reviewed"] is False
    assert nb.validate(manifest) == []
    assert nb.public_projection(manifest) == before_public


def test_refresh_grounding_keeps_editorial_locator_and_archives_stale_result(tmp_path):
    manifest = _manifest()
    text_dir = tmp_path / "text"
    _write_transcripts(manifest, text_dir)
    record = manifest["observations"][1]
    record["refinement_status"] = "revised_source_grounded"
    old_locator = record["source_locator"]
    runner.refresh_grounding(manifest, [record["id"]], text_dir)
    assert record["source_locator"] == old_locator
    assert record["automated_grounding"]["method"] == "automated transcript page inspection"
    assert record["automated_grounding_history"] == [{"status": "older result"}, {"status": "old automated result"}]
    assert manifest["research_grounding_verification"]["processed_observations"] == 3


def test_atomic_archive_write_keeps_recovery_copy(tmp_path):
    path = tmp_path / "archive.json"
    path.write_text('{"old": true}\n', encoding="utf-8")
    recovery = runner.atomic_archive_write(path, {"new": True}, tmp_path / "state", 7)
    assert json.loads(path.read_text(encoding="utf-8")) == {"new": True}
    assert json.loads(recovery.read_text(encoding="utf-8")) == {"old": True}
    assert not list(tmp_path.glob("*.tmp"))


def test_git_checkpoint_recovery_allows_only_its_staged_archive_paths():
    allowed = {"framework/research/naked_bible/archive.json", "docs/naked-bible/coverage.csv"}
    runner.validate_staged_paths(["framework/research/naked_bible/archive.json"], allowed)
    with pytest.raises(runner.BatchError, match="unrelated staged paths"):
        runner.validate_staged_paths(["README.md"], allowed)


def test_dry_run_reports_next_batch_without_editing_archive(tmp_path, capsys):
    manifest = _manifest()
    archive_path = tmp_path / "archive.json"
    archive_path.write_text(json.dumps(manifest), encoding="utf-8")
    before = archive_path.read_bytes()
    status = runner.main([
        "run", "--manifest", str(archive_path), "--state-dir", str(tmp_path / "state"),
        "--text-dir", str(tmp_path / "missing-text"), "--dry-run", "--batch-size", "1",
    ])
    assert status == 0
    assert archive_path.read_bytes() == before
    assert "nbp050-draft-01" in capsys.readouterr().out
