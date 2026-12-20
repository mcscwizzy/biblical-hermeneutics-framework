from __future__ import annotations

import importlib.util
from pathlib import Path
import json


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
    assert row["research_processing_status"] == "unprocessed"
    assert row["transcript_redistribution_rights"] == "unknown"


def test_episode_page_metadata_extraction_reads_jsonld_and_og_dates():
    html = '''<meta property="article:published_time" content="2018-12-02T08:00:00Z">
    <script type="application/ld+json">{"@type":"PodcastEpisode","author":{"@type":"Person","name":"Trey Stricklin"}}</script>
    <h1>Naked Bible 249: Judges</h1>'''
    data = nb.extract_episode_metadata(html)
    assert data["publication_date"] == "2018-12-02"
    assert data["contributors"] == ["Trey Stricklin"]
    assert data["page_title"] == "Naked Bible 249: Judges"


def test_episode_metadata_ignores_duration_and_modification_dates():
    html = '''<time datetime="PT0H12M30S">12:30</time>
    <time itemprop="dateModified" datetime="2026-12-19">Updated</time>
    <meta property="article:modified_time" content="2026-12-19T10:00:00Z">
    <script type="application/ld+json">{"@type":"PodcastEpisode","dateModified":"2026-12-19","dateCreated":"2020-01-01"}</script>'''
    data = nb.extract_episode_metadata(html)
    assert data["publication_date"] is None
    assert data["contributors"] == []


def test_episode_metadata_accepts_only_valid_calendar_publication_dates():
    for invalid in ("PT0H12M30S", "2026-02-30", "2026-12", "not-a-date"):
        html = f'<meta property="article:published_time" content="{invalid}">'
        assert nb.extract_episode_metadata(html)["publication_date"] is None
    assert nb.extract_episode_metadata('<time itemprop="datePublished" datetime="2018-12-02">Published</time>')["publication_date"] == "2018-12-02"


def test_repair_dates_preserves_valid_metadata_and_reopens_invalid_fields():
    manifest = {"episodes": [
        {"id": "nbp-bad", "publication_date": "PT0H12M30S", "metadata_verification_status": "verified"},
        {"id": "nbp-good", "publication_date": "2018-12-02", "metadata_verification_status": "verified"},
    ]}
    assert nb.repair_invalid_dates(manifest) == {"invalid_dates_cleared": 1, "valid_dates_preserved": 1}
    assert manifest["episodes"][0]["publication_date"] is None
    assert manifest["episodes"][0]["metadata_verification_status"] == "unverified"
    assert manifest["episodes"][1]["publication_date"] == "2018-12-02"


def test_public_projection_excludes_drafts_and_private_archive_fields():
    episode = {"id": "nbp-test", "episode_number": 1, "title": "Test", "episode_url": "https://nakedbiblepodcast.com/ep/",
               "source_accessibility": "accessible", "metadata_verification_status": "partially_verified",
               "transcript_availability": "not_linked", "transcript_redistribution_rights": "unknown",
               "research_processing_status": "in_review", "observation_review_status": "drafts_present",
               "publication_eligibility": "pending_review", "publication_date": None, "contributors": [], "speakers": []}
    draft = {"id": "obs-draft", "episode_id": "nbp-test", "speaker": "Recorded speaker",
             "official_source_url": episode["episode_url"], "source_locator": "Transcript p. 1",
             "review_status": "draft", "publication_status": "withheld", "evidence_classification": "textual_observation",
             "research_domain": "interpretation", "scripture_relationship_count": 1,
             "scripture_relationships": [{"relationship_type": "primary_passage", "reference": "Psalms 82"}],
             "interpretive_qualifications": [], "original_explanation": "Private draft", "private_review_notes": "do not export"}
    manifest = {"schema_version": "2.0", "episodes": [episode], "observations": [draft]}
    projection = nb.public_projection(manifest)
    assert projection["observations"] == []
    assert "processing_notes" not in projection["episodes"][0]
    assert "private_review_notes" not in json.dumps(projection)
    episode["publication_date"] = "PT0H12M30S"
    assert any("publication_date" in error for error in nb.validate(manifest))
    try:
        nb.public_projection(manifest)
    except ValueError:
        pass
    else:
        raise AssertionError("invalid date must block public export")


def test_public_projection_includes_reviewed_observations_with_source_attribution():
    episode = {"id": "nbp-test", "episode_number": 249, "title": "Naked Bible 249: Test",
               "episode_url": "https://nakedbiblepodcast.com/ep/", "observation_review_status": "reviewed",
               "publication_eligibility": "eligible", "metadata_verification_status": "partially_verified",
               "source_accessibility": "accessible", "transcript_availability": "not_linked",
               "transcript_redistribution_rights": "unknown", "research_processing_status": "reviewed",
               "publication_date": None, "contributors": [], "speakers": []}
    observation = {"id": "obs-approved", "episode_id": episode["id"], "speaker": "Verified speaker",
                   "official_source_url": episode["episode_url"], "source_locator": "Transcript p. 4",
                   "original_explanation": "Reviewed explanation", "interpretive_qualifications": ["Qualified claim."],
                   "evidence_classification": "textual_observation", "research_domain": "interpretation",
                   "scripture_relationship_count": 1,
                   "scripture_relationships": [{"relationship_type": "primary_passage", "reference": "Psalms 82"}],
                   "review_status": "reviewed", "reviewed_by": "Reviewer", "publication_status": "eligible",
                   "private_review_notes": "private"}
    projection = nb.public_projection({"schema_version": "2.0", "episodes": [episode], "observations": [observation]})
    assert [row["id"] for row in projection["observations"]] == ["obs-approved"]
    public = projection["observations"][0]
    assert public["official_source_url"] == episode["episode_url"]
    assert public["interpretive_qualifications"] == ["Qualified claim."]
    assert "reviewed_by" not in public and "private_review_notes" not in json.dumps(projection)


def test_fetch_metadata_is_bounded_resumable_and_records_only_observed_fields(monkeypatch):
    payload = nb.new_manifest(nb.inventory('''
      <div class="podcast"><h4><a href="https://nakedbiblepodcast.com/a/">Naked Bible 1: A</a></h4></div>
      <div class="podcast"><h4><a href="https://nakedbiblepodcast.com/b/">Naked Bible 2: B</a></h4></div>'''))
    payload["episodes"][1]["source_accessibility"] = "failed"
    monkeypatch.setattr(nb, "fetch", lambda _url: '<meta property="article:published_time" content="2018-12-02"><h1>Episode</h1>')
    result = nb.fetch_episode_metadata(payload, 1, 0)
    assert result["checked"] == [payload["episodes"][0]["id"]]
    assert payload["episodes"][0]["publication_date"] == "2018-12-02"
    assert payload["episodes"][0]["metadata_verification_status"] == "partially_verified"
    assert payload["episodes"][0]["contributors"] == []
    assert nb.fetch_episode_metadata(payload, 1, 0)["checked"] == []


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
    episode["research_processing_status"] = "in_review"
    episode["speakers"] = ["Verified Speaker"]
    episode["contributors"] = ["Verified Contributor"]
    episode["publication_date"] = "2020-03-04"
    episode["scripture_references"] = ["Genesis 1:1"]
    episode["transcript_redistribution_rights"] = "unknown"
    episode["research_observations"] = ["Human-authored research note"]
    episode["reviewed_by"] = "Reviewer"
    episode["reviewed_at"] = "2025-01-01"
    existing["observations"] = [{"id": "obs-1", "review_status": "draft"}]
    changed = nb.inventory('<h4><a href="https://nakedbiblepodcast.com/ep/">Naked Bible 5: New title</a></h4>')
    merged, counts = nb.merge(existing, changed)
    assert counts["matched"] == 1
    assert counts["changed"] == 1
    assert merged["episodes"][0]["research_processing_status"] == "in_review"
    for key in ("speakers", "contributors", "publication_date", "scripture_references", "transcript_redistribution_rights",
                "research_observations", "reviewed_by", "reviewed_at"):
        assert merged["episodes"][0][key] == episode[key]
    assert merged["observations"] == existing["observations"]


def test_report_does_not_count_unreviewed_records_as_approved():
    payload = nb.new_manifest(nb.inventory('<h4><a href="https://nakedbiblepodcast.com/ep/">Naked Bible 5: Study</a></h4>'))
    result = nb.report(payload)
    assert result["observations"] == 0
    assert result["observations_by_review_status"] == {}
    assert result["episodes_needing_human_review"] == 1


def test_reconciliation_retains_missing_episode_and_flags_investigation():
    old = nb.new_manifest(nb.inventory('<h4><a href="https://nakedbiblepodcast.com/ep/">Naked Bible 5: Study</a></h4>'))
    merged, counts = nb.merge(old, [])
    assert counts["missing_from_archive"] == 1
    assert len(merged["episodes"]) == 1
    assert merged["episodes"][0]["investigation_status"] == "missing_from_current_snapshot"


def test_checkpoint_save_is_atomic_and_keeps_recovery_copy(tmp_path):
    path = tmp_path / "archive.json"
    path.write_text('{"original": true}\n')
    nb.save(path, {"updated": True})
    assert json.loads(path.read_text()) == {"updated": True}
    assert json.loads(path.with_suffix(".json.bak").read_text()) == {"original": True}
    assert not list(tmp_path.glob("*.tmp"))


def test_inventory_refuses_existing_checkpoint_without_reconcile_or_overwrite(tmp_path, capsys):
    html = tmp_path / "archive.html"
    manifest = tmp_path / "archive.json"
    html.write_text('<div class="podcast"><h4>Naked Bible 1: Study</h4></div>')
    manifest.write_text('{"preserve": true}')
    assert nb.main(["inventory", "--html", str(html), "--manifest", str(manifest)]) == 2
    assert json.loads(manifest.read_text()) == {"preserve": True}
    assert "checkpoint exists" in capsys.readouterr().err


def test_unnumbered_and_duplicate_number_episodes_are_supported():
    html = '''<div class="podcast"><h4><a href="https://nakedbiblepodcast.com/a/">Naked Bible 12: First</a></h4></div>
    <div class="podcast"><h4><a href="https://nakedbiblepodcast.com/b/">Naked Bible 12: Second</a></h4></div>
    <div class="podcast"><h4><a href="https://nakedbiblepodcast.com/special/">Naked Bible: Special episode</a></h4></div>'''
    rows = nb.inventory(html)
    assert len(rows) == 3
    assert sum(item.get("episode_number") == 12 for item in rows) == 2
    assert sum(item.get("episode_number") is None for item in rows) == 1
    assert nb.validate(nb.new_manifest(rows)) == []


def test_nested_heading_without_episode_link_is_retained_with_title_identity():
    rows = nb.inventory('<div class="podcast"><h4 class="podcast-title"><span>Naked Bible 3: </span><em>Nested title</em></h4></div>')
    assert len(rows) == 1
    assert rows[0]["episode_number"] == 3
    assert rows[0]["title"] == "Naked Bible 3: Nested title"
    assert rows[0]["episode_url"] is None
    assert nb.validate(nb.new_manifest(rows)) == []


def test_scripture_reference_normalization_and_relationship_count_validation():
    payload = nb.new_manifest(nb.inventory('<h4><a href="https://nakedbiblepodcast.com/ep/">Naked Bible 5: Study</a></h4>'))
    payload["observations"] = [{"id": "o1", "episode_id": payload["episodes"][0]["id"], "speaker": "S",
        "official_source_url": "https://nakedbiblepodcast.com/ep/", "source_locator": "Transcript p. 2", "research_domain": "textual_observation",
        "original_explanation": "Concise example.", "interpretive_qualifications": [], "review_status": "draft",
        "evidence_classification": "textual_observation", "scripture_relationship_count": 1,
        "scripture_relationships": [{"relationship_type": "primary_passage", "reference": "Genesis 1:1"}]}]
    assert nb.validate(payload) == []
    payload["observations"][0]["scripture_relationships"][0]["reference"] = "genesis 1:1"
    payload["observations"][0]["scripture_relationship_count"] = 2
    errors = nb.validate(payload)
    assert any("non-normalized Scripture reference" in error for error in errors)
    assert any("count does not match" in error for error in errors)


def test_report_separates_reviewed_coverage_from_drafts():
    payload = nb.new_manifest(nb.inventory('<h4><a href="https://nakedbiblepodcast.com/ep/">Naked Bible 5: Study</a></h4>'))
    base = {"episode_id": payload["episodes"][0]["id"], "speaker": "S", "official_source_url": "https://nakedbiblepodcast.com/ep/",
        "source_locator": "Transcript p. 2", "research_domain": "textual_observation", "original_explanation": "Concise example.", "interpretive_qualifications": [],
        "evidence_classification": "textual_observation", "scripture_relationship_count": 1,
        "scripture_relationships": [{"relationship_type": "primary_passage", "reference": "Genesis 1:1"}]}
    payload["observations"] = [{**base, "id": "draft", "review_status": "draft"},
                               {**base, "id": "reviewed", "review_status": "reviewed", "reviewed_by": "R", "source_locator": "p. 1"}]
    summary = nb.report(payload)
    assert summary["scripture_coverage_by_reference"] == {"Genesis 1:1": 1}
    assert summary["draft_or_pending_scripture_relationships"] == 1


def test_parser_against_supplied_official_archive_snapshot():
    snapshot = Path("/tmp/naked-bible-archive.html")
    if not snapshot.exists():
        import pytest
        pytest.skip("official archive snapshot was not supplied")
    rows = nb.inventory(snapshot.read_text(encoding="utf-8"))
    assert len(rows) == 479
    assert sum(bool(item["transcript_url"]) for item in rows) == 471
    assert all(item["episode_url"].startswith("https://nakedbiblepodcast.com/") for item in rows)
    assert all(item["duration"] for item in rows)
    assert any(not item["transcript_url"] for item in rows)


def test_status_dimensions_are_independent_and_unknown_rights_do_not_block_metadata():
    payload = nb.new_manifest(nb.inventory('<h4><a href="https://nakedbiblepodcast.com/ep/">Naked Bible 5: Study</a></h4>'))
    episode = payload["episodes"][0]
    assert episode["source_accessibility"] == "unchecked"
    assert episode["metadata_verification_status"] == "unverified"
    assert episode["transcript_availability"] == "not_linked"
    assert episode["transcript_redistribution_rights"] == "unknown"
    episode.update({"source_accessibility": "accessible", "metadata_verification_status": "verified",
                    "verified_at": "2026-12-19", "verification_sources": [episode["episode_url"]]})
    assert nb.validate(payload) == []


def test_migration_separates_legacy_permission_wait_from_rights_decision():
    old = {"schema_version": "1.0", "episodes": [{"id": "nbp-old", "title": "Old", "processing_status": "awaiting_permission",
        "transcript_url": "https://nakedbiblepodcast.com/old.pdf"}], "observations": []}
    migrated = nb.migrate_manifest(old)
    episode = migrated["episodes"][0]
    assert episode["research_processing_status"] == "unprocessed"
    assert episode["transcript_redistribution_rights"] == "unknown"
    assert episode["transcript_availability"] == "linked_unchecked"
    assert episode["research_processing_status"] == "unprocessed"


def test_unreviewed_observations_cannot_be_publication_eligible():
    payload = nb.new_manifest(nb.inventory('<h4><a href="https://nakedbiblepodcast.com/ep/">Naked Bible 5: Study</a></h4>'))
    episode = payload["episodes"][0]
    payload["observations"] = [{"id": "draft", "episode_id": episode["id"], "speaker": "S",
        "official_source_url": episode["episode_url"], "review_status": "draft", "publication_status": "eligible",
        "source_locator": "Transcript p. 2", "research_domain": "textual_observation", "original_explanation": "Concise example.", "interpretive_qualifications": [],
        "evidence_classification": "textual_observation", "scripture_relationship_count": 1,
        "scripture_relationships": [{"relationship_type": "primary_passage", "reference": "Psalm 82"}]}]
    assert any("cannot be publication eligible" in error for error in nb.validate(payload))


def test_draft_batch_is_validated_and_held_for_review():
    payload = nb.new_manifest(nb.inventory('<h4><a href="https://nakedbiblepodcast.com/ep/">Naked Bible 5: Study</a></h4>'))
    episode = payload["episodes"][0]
    draft = {"id": "draft-1", "episode_id": episode["id"], "speaker": "Named speaker", "official_source_url": episode["episode_url"],
        "source_locator": "Transcript p. 2", "review_status": "draft", "evidence_classification": "textual_observation",
        "research_domain": "biblical narrative", "interpretive_qualifications": [],
        "original_explanation": "An independently written concise observation.", "scripture_relationship_count": 1,
        "scripture_relationships": [{"relationship_type": "primary_passage", "reference": "Psalms 82"}]}
    assert nb.add_drafts(payload, [draft]) == 1
    assert episode["observation_review_status"] == "drafts_present"
    assert episode["publication_eligibility"] == "pending_review"
    with __import__("pytest").raises(ValueError, match="must enter the queue"):
        nb.add_drafts(payload, [{**draft, "id": "reviewed-1", "review_status": "reviewed"}])
