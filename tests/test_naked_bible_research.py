from __future__ import annotations

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("naked_bible_research", ROOT / "tools/naked_bible_research.py")
nb = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(nb)


def test_archive_inventory_extracts_episode_metadata_and_links():
    source = """<h4><a href="https://nakedbiblepodcast.com/episode-1/">Naked Bible 7: Example Study</a></h4>
    <p><a href="https://cdn.example/audio.mp3">Download file</a> | Duration: <span class="duration">43:54</span> |
    <a href="https://nakedbiblepodcast.com/wp-content/transcript.pdf">Download transcript</a></p>"""
    rows = nb.inventory(source)
    assert len(rows) == 1
    row = rows[0]
    assert row["episode_number"] == 7
    assert row["episode_url"] == "https://nakedbiblepodcast.com/episode-1/"
    assert row["audio_url"] == "https://cdn.example/audio.mp3"
    assert row["transcript_url"].endswith("transcript.pdf")
    assert row["duration"] == "43:54"
    assert row["processing_status"] == "unprocessed"
    assert row["rights_status"] == "unknown_review_required"


def test_stable_episode_id_uses_episode_url_and_survives_title_changes():
    first = nb.stable_id("https://nakedbiblepodcast.com/episode-one/", "Naked Bible 1: Title")
    revised = nb.stable_id("https://nakedbiblepodcast.com/episode-one/", "Naked Bible 1: Revised title")
    other = nb.stable_id("https://nakedbiblepodcast.com/episode-two/", "Naked Bible 1: Title")
    assert first == revised
    assert first != other


def test_archive_inventory_reads_duration_from_plain_text():
    source = """<h4><a href="https://nakedbiblepodcast.com/episode-2/">Naked Bible 8: Example</a></h4>
    <p>Duration: 1:02:30</p>"""
    assert nb.inventory(source)[0]["duration"] == "1:02:30"


def test_reconciliation_preserves_observations_and_review_state():
    existing = nb.new_manifest(nb.inventory('<h4><a href="https://nakedbiblepodcast.com/ep/">Naked Bible 5: Old title</a></h4>'))
    episode = existing["episodes"][0]
    episode["processing_status"] = "in_review"
    existing["observations"] = [{"id": "obs-1", "review_status": "draft"}]
    changed = nb.inventory('<h4><a href="https://nakedbiblepodcast.com/ep/">Naked Bible 5: New title</a></h4>')
    merged, counts = nb.merge(existing, changed)
    assert counts["matched"] == 1
    assert counts["changed"] == 1
    assert merged["episodes"][0]["processing_status"] == "in_review"
    assert merged["observations"] == existing["observations"]


def test_report_does_not_count_unreviewed_records_as_approved():
    payload = nb.new_manifest(nb.inventory('<h4><a href="https://nakedbiblepodcast.com/ep/">Naked Bible 5: Study</a></h4>'))
    result = nb.report(payload)
    assert result["observations"] == 0
    assert result["observations_by_review_status"] == {}
    assert result["episodes_needing_human_review"] == 1
