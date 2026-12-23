import csv

from tools import naked_bible_verification as verification


def test_verse_range_requires_overlapping_verse_evidence():
    pages = ["Genesis 1 is discussed. Genesis 1:2–4 is quoted.", "Genesis 1:8 is mentioned."]

    supported = verification.relationship_pages(pages, "Genesis 1:3-5")
    unsupported = verification.relationship_pages(pages, "Genesis 1:6-7")

    assert supported["support_level"] == "explicit_verse_or_overlapping_range"
    assert supported["verse_pages"] == [1]
    assert unsupported["support_level"] == "explicit_chapter_discussion"
    assert unsupported["verse_pages"] == []


def test_book_only_is_not_chapter_or_verse_support():
    result = verification.relationship_pages(["The book of Genesis is important."], "Genesis 12:1-3")

    assert result["support_level"] == "book_mention_only"
    assert result["explicit_pages"] == []


def test_surname_in_later_dialogue_does_not_verify_speaker():
    observation = {"speaker": "Dr. Michael S. Heiser"}
    episode = {"title": "A test episode"}

    result = verification.check_speaker(observation, episode, ["Transcript", "The book by Heiser is cited."])

    assert result["status"] == "speaker_name_not_found"


def test_speaker_in_teacher_label_is_verified():
    observation = {"speaker": "Dr. Michael S. Heiser"}
    episode = {"title": "A test episode"}

    result = verification.check_speaker(observation, episode, ["Teacher: Dr. Michael S. Heiser", "Dialogue."])

    assert result["status"] == "consistent_with_transcript"


def test_guest_name_and_initials_label_verify_dialogue_speaker():
    observation = {"speaker": "Tim Andrews"}
    pages = ["Podcast title", "Dr. Heiser introduces Tim Andrews.", "TA: My name is Tim Andrews."]

    result = verification.check_speaker(observation, {"title": "Test"}, pages)

    assert result["status"] == "consistent_with_transcript"
    assert result["dialogue_labels"] == ["TA"]


def test_speaker_check_ignores_cited_scholars_in_descriptive_attribution():
    observation = {
        "speaker": "Dr. Michael S. Heiser, drawing on Lloyd Bailey and Rachel Elior"
    }
    pages = ["Teacher: Dr. Michael S. Heiser", "Heiser discusses the proposal."]

    result = verification.check_speaker(observation, {"title": "Test"}, pages)

    assert result["status"] == "consistent_with_transcript"
    assert result["surnames"] == ["Heiser"]


def test_speaker_check_verifies_multiple_active_speakers():
    observation = {"speaker": "Holly Pivec, with Dr. Michael S. Heiser"}
    pages = ["Teacher: Dr. Michael S. Heiser; Guest: Holly Pivec", "Dialogue."]

    result = verification.check_speaker(observation, {"title": "Test"}, pages)

    assert result["status"] == "consistent_with_transcript"
    assert result["surnames"] == ["Pivec", "Heiser"]


def test_book_only_support_prevents_automated_confirmation():
    observation = {"id": "test", "scripture_relationships": []}
    relationship_checks = [{"reference": "Genesis 1:1", "relationship_type": "supporting_scripture",
                            "status": "book_mentioned_only", "support_level": "book_mention_only",
                            "explicit_pages": []}]
    speaker = {"status": "consistent_with_transcript"}

    status, _ = verification.classify(observation, {}, ["Genesis"], 0.9, 9, 10,
                                      relationship_checks, True, speaker, False)

    assert status == verification.STATUS_CLARIFICATION


def test_relationship_anchor_is_calculated_after_support_pages_are_finalized(tmp_path):
    text_dir = tmp_path / "text"
    text_dir.mkdir()
    (text_dir / "ep-anchor.txt").write_text(
        "Teacher: Dr. Michael Heiser\fA claim concerns the temple and its role.\f"
        "Other discussion.\fGenesis 1:1 describes the temple and divine council.",
        encoding="utf-8",
    )
    observation = {
        "id": "anchor-test", "speaker": "Dr. Michael Heiser",
        "source_locator": "Official transcript, p. 1",
        "original_explanation": "The temple and divine council frame the claim.",
        "scripture_relationships": [
            {"reference": "Genesis 1:1", "relationship_type": "supporting_scripture"}
        ],
    }

    result = verification.verify_observation(observation, {"id": "ep-anchor", "title": "Test"}, text_dir)

    assert result["supporting_pages"] == [(2, 4)]
    assert result["relationship_checks"][0]["explicit_pages"] == [4]
    assert result["relationship_checks"][0]["anchor_pages"] == [4]


def test_reverification_reprocesses_old_grounding_once_and_keeps_history(tmp_path):
    record = {"id": "draft-1", "episode_id": "ep-1", "speaker": "Dr. A Person",
              "source_locator": "Official transcript, p. 1", "original_explanation": "A concise claim.",
              "scripture_relationships": [], "automated_grounding": {"engine_version": "1", "status": "old"}}
    manifest = {"observations": [record], "episodes": [{"id": "ep-1", "title": "Test"}]}
    text_dir = tmp_path / "text"
    text_dir.mkdir()
    (text_dir / "ep-1.txt").write_text("Teacher: Dr. A Person\fA concise claim appears here.", encoding="utf-8")

    first = verification.apply_batch(manifest, text_dir, 1, reverify=True)
    second = verification.apply_batch(manifest, text_dir, 1, reverify=True)

    assert first["observations"] == 1
    assert second["observations"] == 0
    assert record["automated_grounding_history"][0]["status"] == "old"
    assert record["automated_grounding"]["engine_version"] == verification.VERIFICATION_ENGINE_VERSION


def test_coverage_expands_cross_chapter_scripture_ranges(tmp_path):
    manifest = {
        "episodes": [{"id": "ep-1", "episode_number": 1}],
        "observations": [{
            "id": "draft-1", "episode_id": "ep-1", "review_status": "draft",
            "scripture_relationships": [{
                "reference": "Genesis 1:1-2:3", "relationship_type": "primary_passage"
            }],
        }],
    }

    verification.regenerate_coverage(manifest, tmp_path)

    with (tmp_path / "draft-coverage-by-chapter.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [(row["book"], row["chapter"]) for row in rows] == [("Genesis", "1"), ("Genesis", "2")]
