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


def test_reference_normalization_canonicalizes_alias_spacing_and_unicode_dashes():
    assert runner.normalize_scripture_reference(" Gen.  6 : 1 – 4 ") == "Genesis 6:1-4"
    assert runner.normalize_scripture_reference("1 Cor  13: 4—7") == "1 Corinthians 13:4-7"


def test_reference_normalization_rejects_ambiguous_missing_verse_boundaries():
    assert runner.normalize_scripture_reference("Genesis 6 1-4") is None
    assert runner.normalize_scripture_reference("Genesis 6:1-4") == "Genesis 6:1-4"


def test_explicit_semicolon_reference_list_expands_but_comma_shorthand_stays_rejected():
    assert runner.normalize_scripture_references("Revelation 21:1–4; 22:1–5") == [
        "Revelation 21:1-4", "Revelation 22:1-5",
    ]
    assert runner.normalize_scripture_references("Daniel 10:13, 21") is None
    assert runner.normalize_scripture_references("Genesis 6 1-4; 7:1") is None


def test_worker_validation_normalizes_unambiguous_reference_before_validation(tmp_path):
    manifest = _manifest()
    text_dir = tmp_path / "text"
    _write_transcripts(manifest, text_dir)
    assigned = runner.select_batch(manifest, 1)
    proposal = _proposal(assigned[0]["id"])
    proposal["scripture_relationships"][0]["reference"] = " Gen. 6 : 1 – 4 "

    accepted, created, failures = runner.validate_worker_result_partial(
        {"results": [proposal], "new_observations": []}, manifest, assigned, text_dir,
    )

    assert accepted[assigned[0]["id"]]["scripture_relationships"] == [
        {"relationship_type": "primary_passage", "reference": "Genesis 6:1-4"}
    ]
    assert created == []
    assert failures == {}


def test_worker_validation_expands_explicit_reference_list_into_relationships(tmp_path):
    manifest = _manifest()
    text_dir = tmp_path / "text"
    _write_transcripts(manifest, text_dir)
    assigned = runner.select_batch(manifest, 1)
    proposal = _proposal(assigned[0]["id"])
    proposal["scripture_relationships"] = [{
        "relationship_type": "literary_theological_connection",
        "reference": "Revelation 21:1–4; 22:1–5",
    }]

    accepted, _created, failures = runner.validate_worker_result_partial(
        {"results": [proposal], "new_observations": []}, manifest, assigned, text_dir,
    )

    assert accepted[assigned[0]["id"]]["scripture_relationships"] == [
        {"relationship_type": "literary_theological_connection", "reference": "Revelation 21:1-4"},
        {"relationship_type": "literary_theological_connection", "reference": "Revelation 22:1-5"},
    ]
    assert failures == {}


def test_partial_validation_keeps_fourteen_of_fifteen_valid_assignments(tmp_path):
    episodes = [_episode(number, f"Episode {number}") for number in range(50, 65)]
    manifest = {
        "schema_version": "2.0",
        "episodes": episodes,
        "observations": [_record(episode, f"nbp{number:03d}-draft-01") for number, episode in zip(range(50, 65), episodes)],
    }
    text_dir = tmp_path / "text"
    _write_transcripts(manifest, text_dir)
    assigned = runner.select_batch(manifest, 15)
    results = [
        _proposal(row["id"], page=1, note=f"Inspected p. 1: verified dialogue for {row['id']} in the local transcript.")
        for row in assigned
    ]
    malformed_id = assigned[7]["id"]
    results[7]["scripture_relationships"][0]["reference"] = "Genesis 6 1-4"

    accepted, created, failures = runner.validate_worker_result_partial(
        {"results": results, "new_observations": []}, manifest, assigned, text_dir,
    )

    assert len(accepted) == 14
    assert created == []
    assert set(failures) == {malformed_id}
    assert failures[malformed_id].reference == "Genesis 6 1-4"
    assert failures[malformed_id].relationship_type == "primary_passage"


def test_worker_retries_only_invalid_observation_and_preserves_valid_results(tmp_path, monkeypatch):
    manifest = _manifest()
    text_dir = tmp_path / "text"
    _write_transcripts(manifest, text_dir)
    assigned = runner.select_batch(manifest, 2)
    failed_id = assigned[0]["id"]
    calls = []

    def invoke(_command, prompt, _schema, result_path, *, timeout):
        ids = [line.strip().strip("- `") for line in prompt.splitlines() if line.startswith("- `")]
        calls.append(ids)
        results = [
            _proposal(rid, page=1, note=f"Inspected p. 1: verified dialogue for {rid} in the local transcript.")
            for rid in ids
        ]
        if len(calls) == 1:
            results[0]["scripture_relationships"][0]["reference"] = "Genesis 6 1-4"
        result_path.write_text(json.dumps({"results": results, "new_observations": []}), encoding="utf-8")

    monkeypatch.setattr(runner, "invoke_worker", invoke)
    log = runner.RunLog(tmp_path / "state")
    accepted, created, failures, terminal_error = runner._worker_result_with_retries(
        codex_command="codex",
        prompt="Assigned:\n" + "\n".join(f"- `{row['id']}`" for row in assigned),
        schema_path=tmp_path / "schema.json",
        job_dir=tmp_path,
        manifest=manifest,
        assigned=assigned,
        text_dir=text_dir,
        retries=2,
        timeout=10,
        log=log,
    )

    assert calls == [[row["id"] for row in assigned], [failed_id]]
    assert set(accepted) == {row["id"] for row in assigned}
    assert created == []
    assert failures == {}
    assert terminal_error is None
    log_text = log.path.read_text(encoding="utf-8")
    assert f"id={failed_id}" in log_text
    assert "relationship_type='primary_passage'" in log_text
    assert "reference='Genesis 6 1-4'" in log_text
    assert "reference is invalid or ambiguous" in log_text


def test_bounded_invalid_observation_is_returned_after_exact_retry_limit(tmp_path, monkeypatch):
    manifest = _manifest()
    text_dir = tmp_path / "text"
    _write_transcripts(manifest, text_dir)
    assigned = runner.select_batch(manifest, 1)
    calls = []

    def invoke(_command, prompt, _schema, result_path, *, timeout):
        rid = next(row["id"] for row in assigned if f"- `{row['id']}`" in prompt)
        calls.append(rid)
        proposal = _proposal(rid)
        proposal["scripture_relationships"][0]["reference"] = "Genesis 6 1-4"
        result_path.write_text(json.dumps({"results": [proposal], "new_observations": []}), encoding="utf-8")

    monkeypatch.setattr(runner, "invoke_worker", invoke)
    accepted, created, failures, terminal_error = runner._worker_result_with_retries(
        codex_command="codex",
        prompt=f"Assigned:\n- `{assigned[0]['id']}`",
        schema_path=tmp_path / "schema.json",
        job_dir=tmp_path,
        manifest=manifest,
        assigned=assigned,
        text_dir=text_dir,
        retries=2,
        timeout=10,
        log=runner.RunLog(tmp_path / "state"),
    )

    assert calls == [assigned[0]["id"]] * 3
    assert accepted == {}
    assert created == []
    assert failures[assigned[0]["id"]].reference == "Genesis 6 1-4"
    assert terminal_error is None


def test_infrastructure_failure_during_isolated_retry_keeps_prior_valid_results(tmp_path, monkeypatch):
    manifest = _manifest()
    text_dir = tmp_path / "text"
    _write_transcripts(manifest, text_dir)
    assigned = runner.select_batch(manifest, 2)
    calls = []

    def invoke(_command, prompt, _schema, result_path, *, timeout):
        ids = [line.strip().strip("- `") for line in prompt.splitlines() if line.startswith("- `")]
        calls.append(ids)
        if len(calls) == 2:
            raise runner.WorkerError("worker could not start")
        results = [
            _proposal(rid, note=f"Inspected p. 1: verified unique dialogue for {rid} in transcript.")
            for rid in ids
        ]
        results[0]["scripture_relationships"][0]["reference"] = "Genesis 6 1-4"
        result_path.write_text(json.dumps({"results": results, "new_observations": []}), encoding="utf-8")

    monkeypatch.setattr(runner, "invoke_worker", invoke)
    accepted, _created, failures, terminal_error = runner._worker_result_with_retries(
        codex_command="codex",
        prompt="Assigned:\n" + "\n".join(f"- `{row['id']}`" for row in assigned),
        schema_path=tmp_path / "schema.json",
        job_dir=tmp_path,
        manifest=manifest,
        assigned=assigned,
        text_dir=text_dir,
        retries=2,
        timeout=10,
        log=runner.RunLog(tmp_path / "state"),
    )

    assert calls == [[row["id"] for row in assigned], [assigned[0]["id"]]]
    assert set(accepted) == {assigned[1]["id"]}
    assert set(failures) == {assigned[0]["id"]}
    assert str(terminal_error) == "worker could not start"


def test_exception_queue_persists_pending_observation_and_explicit_retry_selection(tmp_path):
    manifest = _manifest()
    failed_id = "nbp050-draft-01"
    runner.save_exceptions(tmp_path, {
        failed_id: {
            "observation_id": failed_id,
            "episode_id": manifest["observations"][1]["episode_id"],
            "failure_reason": "reference 'Genesis 6 1-4' is ambiguous",
            "relationship_type": "primary_passage",
            "reference": "Genesis 6 1-4",
            "attempts": 3,
        },
    })

    queue = runner.load_exceptions(tmp_path)
    assert failed_id in queue
    assert [row["id"] for row in runner.select_batch(manifest, 10, excluded_ids=set(queue))] == ["nbp051-draft-01"]
    assert [row["id"] for row in runner.select_batch(manifest, 10, only_ids={failed_id})] == [failed_id]
    assert runner.is_pending(next(row for row in manifest["observations"] if row["id"] == failed_id))


def test_explicit_retry_command_recovers_quarantined_observation(tmp_path, monkeypatch):
    manifest = _manifest()
    archive_path = tmp_path / "archive.json"
    archive_path.write_text(json.dumps(manifest), encoding="utf-8")
    text_dir = tmp_path / "text"
    _write_transcripts(manifest, text_dir)
    state_dir = tmp_path / "state"
    failed_id = "nbp050-draft-01"
    failed_row = next(row for row in manifest["observations"] if row["id"] == failed_id)
    runner.save_exceptions(state_dir, {
        failed_id: {
            "observation_id": failed_id,
            "episode_id": failed_row["episode_id"],
            "failure_reason": "previous content validation failure",
            "attempts": 3,
        },
    })

    def invoke(_command, prompt, _schema, result_path, *, timeout):
        assert f"- `{failed_id}`" in prompt
        proposal = _proposal(failed_id)
        result_path.write_text(json.dumps({"results": [proposal], "new_observations": []}), encoding="utf-8")

    monkeypatch.setattr(runner, "invoke_worker", invoke)
    monkeypatch.setattr(runner, "require_checkpoint_only_index", lambda _coverage: None)
    monkeypatch.setattr(runner.verification, "regenerate_coverage", lambda _manifest, _coverage: None)
    monkeypatch.setattr(runner, "git_checkpoint", lambda _message, _coverage, _log: "test-checkpoint")

    status = runner.main([
        "retry", "--id", failed_id, "--manifest", str(archive_path), "--text-dir", str(text_dir),
        "--state-dir", str(state_dir), "--coverage-dir", str(tmp_path / "coverage"),
        "--max-retries", "0",
    ])

    written = json.loads(archive_path.read_text(encoding="utf-8"))
    written_row = next(row for row in written["observations"] if row["id"] == failed_id)
    assert status == 0
    assert runner.load_exceptions(state_dir) == {}
    assert not runner.is_pending(written_row)
    assert written["observations"][2]["editorial_review_state"]["substantive_ai_assisted_source_inspection"] == "completed"
    assert nb.public_projection(written) == nb.public_projection(manifest)


def test_runner_checkpoints_valid_rows_and_queues_only_exhausted_invalid_row(tmp_path, monkeypatch):
    manifest = _manifest()
    archive_path = tmp_path / "archive.json"
    archive_path.write_text(json.dumps(manifest), encoding="utf-8")
    text_dir = tmp_path / "text"
    _write_transcripts(manifest, text_dir)
    state_dir = tmp_path / "state"
    before_public = nb.public_projection(manifest)
    assigned = runner.select_batch(manifest, 2)
    failed_id = assigned[0]["id"]
    original_failed_row = json.loads(json.dumps(assigned[0]))
    worker_calls = []

    def invoke(_command, prompt, _schema, result_path, *, timeout):
        ids = [line.strip().strip("- `") for line in prompt.splitlines() if line.startswith("- `")]
        worker_calls.append(ids)
        results = [
            _proposal(rid, note=f"Inspected p. 1: verified distinct dialogue for {rid} in the local transcript.")
            for rid in ids
        ]
        results[0]["scripture_relationships"][0]["reference"] = "Genesis 6 1-4"
        result_path.write_text(json.dumps({"results": results, "new_observations": []}), encoding="utf-8")

    monkeypatch.setattr(runner, "invoke_worker", invoke)
    monkeypatch.setattr(runner, "require_checkpoint_only_index", lambda _coverage: None)
    monkeypatch.setattr(runner.verification, "regenerate_coverage", lambda _manifest, _coverage: None)
    monkeypatch.setattr(runner, "git_checkpoint", lambda _message, _coverage, _log: "test-checkpoint")

    status = runner.main([
        "run", "--manifest", str(archive_path), "--text-dir", str(text_dir),
        "--state-dir", str(state_dir), "--coverage-dir", str(tmp_path / "coverage"),
        "--batch-size", "2", "--max-batches", "1", "--max-retries", "0",
    ])

    written = json.loads(archive_path.read_text(encoding="utf-8"))
    rows = {row["id"]: row for row in written["observations"]}
    assert status == 0
    assert worker_calls == [[row["id"] for row in assigned]]
    assert runner.is_pending(rows[failed_id])
    assert rows[failed_id] == original_failed_row
    assert not runner.is_pending(rows[assigned[1]["id"]])
    exceptions = runner.load_exceptions(state_dir)
    assert set(exceptions) == {failed_id}
    assert exceptions[failed_id]["attempts"] == 1
    assert exceptions[failed_id]["reference"] == "Genesis 6 1-4"
    assert "reference is invalid or ambiguous" in exceptions[failed_id]["failure_reason"]
    assert nb.public_projection(written) == before_public


def test_runner_exits_cleanly_when_only_quarantined_observations_remain(tmp_path, monkeypatch, capsys):
    manifest = _manifest()
    archive_path = tmp_path / "archive.json"
    archive_path.write_text(json.dumps(manifest), encoding="utf-8")
    runner.save_exceptions(tmp_path / "state", {
        row["id"]: {
            "observation_id": row["id"],
            "episode_id": row["episode_id"],
            "failure_reason": "isolated test failure",
            "attempts": 3,
        }
        for row in manifest["observations"] if runner.is_pending(row)
    })
    monkeypatch.setattr(runner, "require_checkpoint_only_index", lambda _coverage: None)

    status = runner.main([
        "run", "--manifest", str(archive_path), "--state-dir", str(tmp_path / "state"),
        "--text-dir", str(tmp_path / "missing-text"), "--coverage-dir", str(tmp_path / "coverage"),
    ])

    assert status == 0
    assert "only quarantined observations remain" in capsys.readouterr().out


def test_partial_application_preserves_completed_records_and_public_projection(tmp_path):
    manifest = _manifest()
    text_dir = tmp_path / "text"
    _write_transcripts(manifest, text_dir)
    assigned = runner.select_batch(manifest, 1)
    before_public = nb.public_projection(manifest)
    completed_before = json.loads(json.dumps(manifest["observations"][2]))
    proposals = {row["id"]: _proposal(row["id"]) for row in assigned[:1]}

    runner.apply_worker_result(manifest, assigned[:1], proposals, [])

    assert manifest["observations"][2] == completed_before
    assert nb.public_projection(manifest) == before_public
    assert runner.is_pending(manifest["observations"][0])
    proposal = _proposal(assigned[0]["id"], page=3)
    with pytest.raises(runner.BatchError, match="beyond the local transcript"):
        runner.validate_worker_result(
            {"results": [proposal], "new_observations": []}, manifest, assigned, text_dir,
        )


def test_note_page_parser_ignores_scripture_chapter_and_verse_numbers():
    note = "Inspected pp. 2–3: verified the Acts 14:8–20 discussion and Paul's response."
    assert runner._inspection_note_pages(note) == {2, 3}


def test_locator_page_parser_stops_before_scripture_references():
    locator = "Official transcript, pp. 6–7, 10, and 19–20: Revelation 12:6, 14"
    assert runner.verification.cited_page_numbers(locator) == [6, 7, 10, 19, 20]


def test_note_page_parser_reads_supported_multi_range_format_only():
    note = "Inspected pp. 6–7 and 10: checked Revelation 12:6 and 14."
    assert runner._inspection_note_pages(note) == {6, 7, 10}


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
    assert new["episode_id"] == assigned[0]["episode_id"]
    episode = runner.episode_index(manifest)[assigned[0]["episode_id"]]
    assert new["official_source_url"] == episode["episode_url"]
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
