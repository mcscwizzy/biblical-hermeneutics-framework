#!/usr/bin/env python3
"""Development-time source-grounding verification for Naked Bible draft observations.

This tool inspects the locally extracted transcript text (PDF form-feed page
boundaries) and records automated, page-level findings for every draft
observation. It never marks a record human-reviewed or publication eligible.
Results are saved in resumable batches and written beside the archive.
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from datetime import date
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import naked_bible_research as nb
from framework.canonical_library.scripture import parse_scripture_reference

TEXT_DIR_DEFAULT = Path.home() / "plaisio-source-cache/text"
COVERAGE_DIR_DEFAULT = ROOT / "docs/narrative-explorer/naked-bible-transcript-audit"
VERIFICATION_DATE = "2026-12-21"
VERIFICATION_ENGINE_VERSION = "4"

STATUS_CONFIRMED = "Source support confirmed by automated inspection"
STATUS_CLARIFICATION = "Requires editorial clarification"
STATUS_INSUFFICIENT = "Insufficient source support"
STATUS_CATALOGUE = "Catalogue-level material"
STATUS_OVERLAP = "Duplicate or overlapping observation"
STATUS_INVESTIGATE = "Requires further investigation"
STATUSES = (STATUS_CONFIRMED, STATUS_CLARIFICATION, STATUS_INSUFFICIENT,
            STATUS_CATALOGUE, STATUS_OVERLAP, STATUS_INVESTIGATE)

STOPWORDS = set("""
a an and or of to in on for with by from as at into that this these those is are
was were be been being it its he she they them his her their we our you your i me
my not but can could may might will would should do does did have has had than
then so such which who whom whose what when where how why there here also more
most other some any each every all both one two three about after before over
under again further once same own just only very even still yet already because
through during within without against between among upon while if unless until
since per via
""".split())
GENERIC_TERMS = set("""
heiser argues argue argued discusses discuss discussion episode transcript records
record presents present explains explain notes note says say stated states describe
describes treats treat examines examine reads read drawing introducing introduces
introduces proposes proposes proposed proposal offers offers offered considers
consider sees see using used use makes make made shows show guest scholar
conversation discusses
""".split())

# Episode 412-422 transcripts identify Dr. Michael S. Heiser as teacher and
# Dr. Matt Halsted as guest; the explanations credit both in the argument.
JOINT_SPEAKER_IDS = {f"nbp{n}-draft-01" for n in range(412, 423)}
JOINT_SPEAKER = "Dr. Michael S. Heiser and Dr. Matt Halsted"

BOOK_ALIASES = {
    "Genesis": "Genesis|Gen", "Exodus": "Exodus|Exod|Ex", "Leviticus": "Leviticus|Lev",
    "Numbers": "Numbers|Num", "Deuteronomy": "Deuteronomy|Deut", "Joshua": "Joshua|Josh",
    "Judges": "Judges|Judg", "Ruth": "Ruth", "1 Samuel": "1 Samuel|1 Sam|1Samuel",
    "2 Samuel": "2 Samuel|2 Sam", "1 Kings": "1 Kings|1 Kgs|1 King", "2 Kings": "2 Kings|2 Kgs|2 King",
    "1 Chronicles": "1 Chronicles|1 Chr", "2 Chronicles": "2 Chronicles|2 Chr",
    "Ezra": "Ezra", "Nehemiah": "Nehemiah|Neh", "Esther": "Esther", "Job": "Job",
    "Psalms": "Psalms|Psalm|Ps", "Proverbs": "Proverbs|Prov", "Ecclesiastes": "Ecclesiastes|Eccl",
    "Song of Solomon": "Song of Solomon|Song", "Isaiah": "Isaiah|Isa", "Jeremiah": "Jeremiah|Jer",
    "Lamentations": "Lamentations|Lam", "Ezekiel": "Ezekiel|Ezek", "Daniel": "Daniel|Dan",
    "Hosea": "Hosea|Hos", "Joel": "Joel", "Amos": "Amos", "Obadiah": "Obadiah|Obad",
    "Jonah": "Jonah", "Micah": "Micah", "Nahum": "Nahum", "Habakkuk": "Habakkuk|Hab",
    "Zephaniah": "Zephaniah|Zeph", "Haggai": "Haggai|Hag", "Zechariah": "Zechariah|Zech",
    "Malachi": "Malachi|Mal", "Matthew": "Matthew|Matt", "Mark": "Mark", "Luke": "Luke",
    "John": "John", "Acts": "Acts", "Romans": "Romans|Rom", "1 Corinthians": "1 Corinthians|1 Cor",
    "2 Corinthians": "2 Corinthians|2 Cor", "Galatians": "Galatians|Gal", "Ephesians": "Ephesians|Eph",
    "Philippians": "Philippians|Phil", "Colossians": "Colossians|Col", "1 Thessalonians": "1 Thessalonians|1 Thess",
    "2 Thessalonians": "2 Thessalonians|2 Thess", "1 Timothy": "1 Timothy|1 Tim", "2 Timothy": "2 Timothy|2 Tim",
    "Titus": "Titus", "Philemon": "Philemon|Phlm", "Hebrews": "Hebrews|Heb", "James": "James|Jas",
    "1 Peter": "1 Peter|1 Pet", "2 Peter": "2 Peter|2 Pet", "1 John": "1 John", "2 John": "2 John",
    "3 John": "3 John", "Jude": "Jude", "Revelation": "Revelation|Rev",
}


def stem(word: str) -> str:
    word = word.lower()
    for suffix in ("ings", "ing", "ies", "ed", "es", "s", "ly"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[:-len(suffix)]
    return word


def words(text: str) -> set[str]:
    return {stem(w) for w in re.findall(r"[A-Za-z][A-Za-z’'-]+", text.lower())}


def claim_keywords(text: str) -> set[str]:
    return {stem(w) for w in re.findall(r"[A-Za-z][A-Za-z’'-]+", text.lower())
            if len(w) >= 4 and w not in STOPWORDS and w not in GENERIC_TERMS}


def transcript_pages(episode: dict, text_dir: Path) -> list[str] | None:
    path = text_dir / f"{episode['id']}.txt"
    if not path.exists():
        return None
    raw = path.read_text(encoding="utf-8", errors="replace").split("\f")
    pages = []
    for page in raw:
        # Drop the running PDF header line so episode titles do not count as dialogue.
        lines = page.splitlines()
        while lines and not lines[0].strip():
            lines.pop(0)
        if lines and "Naked Bible Podcast" in lines[0] and "Episode" in lines[0]:
            lines.pop(0)
        pages.append(re.sub(r"\s+", " ", "\n".join(lines)))
    return pages


def dialogue_pages(pages: list[str]) -> list[str]:
    """Drop prefatory cover/summary text on page 1 so summaries cannot confirm claims."""
    cleaned = list(pages)
    if not cleaned:
        return cleaned
    first = cleaned[0]
    # WordPress transcripts place a Transcript marker before the dialogue. Pages with
    # an Episode Summary carry the cover marker before it and the dialogue marker after it.
    markers = list(re.finditer(r"\bTranscript\b", first))
    if markers:
        marker = markers[-1] if "Episode Summary" in first else markers[0]
        cleaned[0] = first[marker.end():]
    else:
        # Older cover pages have a repeated title/date block; dialogue starts at the first
        # long paragraph after "Teacher:" or, failing that, after the date line.
        teacher = re.search(r"Teacher:\s*[^\n]+", first)
        if teacher:
            cleaned[0] = first[teacher.end():]
    return cleaned


def cited_page_numbers(locator: str) -> list[int]:
    result: list[int] = []
    # Parse only the page-number list immediately after p./pp. Do not scan
    # explanatory text that may follow the citation: it can contain Scripture
    # chapter and verse numbers (for example, "pp. 7–8: Rev. 12:6, 14").
    page_token = r"\d+(?:\s*[–—-]\s*\d+)?"
    citation = re.compile(
        r"\bpp?\.\s*("
        + page_token
        + r"(?:\s*,\s*(?:and\s+)?"
        + page_token
        + r"|\s+and\s+"
        + page_token
        + r")*)",
        re.IGNORECASE,
    )
    for clause in citation.finditer(locator):
        for match in re.finditer(r"(\d+)(?:\s*[–—-]\s*(\d+))?", clause.group(1)):
            start = int(match.group(1))
            end = int(match.group(2) or start)
            if end < start:
                start, end = end, start
            result.extend(range(start, end + 1))
    return result


def ranges_from_pages(pages: list[int]) -> list[tuple[int, int]]:
    ordered = sorted(set(pages))
    ranges: list[list[int]] = []
    for page in ordered:
        if ranges and page == ranges[-1][1] + 1:
            ranges[-1][1] = page
        else:
            ranges.append([page, page])
    return [(a, b) for a, b in ranges]


def format_ranges(ranges: list[tuple[int, int]]) -> str:
    parts = []
    for start, end in ranges:
        parts.append(f"{start}" if start == end else f"{start}–{end}")
    if len(ranges) == 1:
        start, end = ranges[0]
        return f"p. {start}" if start == end else f"pp. {start}–{end}"
    if len(parts) == 2:
        return f"pp. {parts[0]} and {parts[1]}"
    return "pp. " + ", ".join(parts[:-1]) + f", and {parts[-1]}"


def format_locator(pages: list[int], original: str) -> str:
    base = format_ranges(ranges_from_pages(pages))
    # Preserve a timestamp/PDF suffix when it was present and still comes after the pages.
    suffix_match = re.search(r"\(approximately[^)]*\)", original)
    suffix = f" {suffix_match.group(0)}" if suffix_match else ""
    return f"Official transcript, {base}{suffix}"


def relationship_pages(pages: list[str], reference: str, episode_title: str = "") -> dict:
    """Find book/chapter/verse evidence without widening verse refs to chapters.

    Chapter-only mentions are deliberately not treated as verse-level support.
    The parser canonicalizes references; aliases are used only to locate the
    normalized span in transcript text.
    """
    parsed = parse_scripture_reference(reference, book_alias_lookup=nb.BOOK_ALIAS_LOOKUP)
    empty = {"status": "unparsed", "support_level": "unsupported_or_unresolved",
             "explicit_pages": [], "chapter_pages": [], "book_pages": [], "verse_pages": []}
    if parsed is None:
        return empty
    canonical = parsed.book
    aliases = BOOK_ALIASES.get(canonical, re.escape(canonical)).split("|")
    book_pattern = "(?:" + "|".join(re.escape(alias) for alias in aliases) + ")"
    book_rx = re.compile(r"(?<![A-Za-z0-9])" + book_pattern + r"\.?(?![A-Za-z])", re.I)
    book_pages = [i + 1 for i, text in enumerate(pages) if book_rx.search(text)]
    chapter_pages: list[int] = []
    verse_pages: list[int] = []
    if parsed.start_chapter is not None:
        ch = parsed.start_chapter
        ch_rx = re.compile(r"(?<![A-Za-z0-9])" + book_pattern + r"\.?\s+" + str(ch) + r"(?!\d)", re.I)
        spelled_ch_rx = re.compile(r"\bchapter\s+" + str(ch) + r"\b", re.I)
        chapter_pages = [i + 1 for i, text in enumerate(pages)
                         if ch_rx.search(text) or (book_rx.search(text) and spelled_ch_rx.search(text))]
        if parsed.start_verse is not None:
            end_chapter = parsed.end_chapter or ch
            end_verse = parsed.end_verse or parsed.start_verse
            verse_rx = re.compile(r"(?<![A-Za-z0-9])" + book_pattern + r"\.?\s+(\d+)\s*:\s*(\d+)(?:\s*[-–—]\s*(?:(\d+)\s*:\s*)?(\d+))?", re.I)
            for i, text in enumerate(pages):
                matched = False
                for item in verse_rx.finditer(text):
                    start_c, start_v = int(item.group(1)), int(item.group(2))
                    finish_c = int(item.group(3) or start_c)
                    finish_v = int(item.group(4) or start_v)
                    if start_c != finish_c and start_c == end_chapter and finish_c == ch:
                        start_c, start_v, finish_c, finish_v = finish_c, finish_v, start_c, start_v
                    if start_c == finish_c == ch and max(start_v, parsed.start_verse) <= min(finish_v, end_verse):
                        matched = True
                        break
                if matched:
                    verse_pages.append(i + 1)
    if verse_pages:
        level, status, explicit = "explicit_verse_or_overlapping_range", "explicit_verse_in_transcript", verse_pages
    elif chapter_pages:
        level, status, explicit = "explicit_chapter_discussion", "chapter_mentioned_in_transcript", chapter_pages
    elif book_pages:
        level, status, explicit = "book_mention_only", "book_mentioned_only", []
    else:
        level, status, explicit = "unsupported_or_unresolved", "not_found_in_transcript", []
    return {"status": status, "support_level": level, "explicit_pages": explicit,
            "chapter_pages": chapter_pages, "book_pages": book_pages, "verse_pages": verse_pages}


def window_score(page_words: list[set[str]], keywords: set[str], start: int, end: int) -> tuple[int, float]:
    union: set[str] = set()
    for page in range(start, end + 1):
        if 1 <= page <= len(page_words):
            union |= page_words[page - 1]
    matched = len(keywords & union)
    return matched, matched / max(1, len(keywords))


def best_windows(page_words: list[set[str]], keywords: set[str], limit: int = 4) -> list[tuple[float, int, int, int]]:
    """Rank 1-3 page windows by claim-term coverage, preferring tighter windows."""
    candidates: list[tuple[float, int, int, int]] = []
    n = len(page_words)
    for start in range(1, n + 1):
        for width in (1, 2, 3):
            end = start + width - 1
            if end > n:
                continue
            matched, coverage = window_score(page_words, keywords, start, end)
            # Slight penalty for wider windows when coverage is equal.
            score = coverage - 0.01 * (width - 1)
            candidates.append((round(score, 4), matched, start, end))
    candidates.sort(reverse=True)
    chosen: list[tuple[float, int, int, int]] = []
    for item in candidates:
        if item[1] < 3:
            continue
        _, _, start, end = item
        if any(not (end < c[2] or start > c[3]) for c in chosen):
            continue
        chosen.append(item)
        if len(chosen) >= limit:
            break
    return chosen


def check_speaker(observation: dict, episode: dict, pages: list[str]) -> dict:
    speaker = observation.get("speaker", "")
    nicknames = re.findall(r"[“\"']([A-Z][A-Za-z-]+)[”\"']", speaker)
    # Speaker fields can distinguish a speaker from scholars whose proposals
    # they present. Check named people before those descriptive clauses, not
    # every proper name in the entire attribution string.
    speaker_names = re.sub(r"\([^)]*\)", " ", speaker)
    speaker_names = re.split(
        r"\b(?:presenting|drawing on|citing|engaging|reporting|evaluating|"
        r"quoting|reading|summarizing|responding to|adding|raising|"
        r"interpreting|discussing)\b",
        speaker_names,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    person_pattern = re.compile(
        r"(?:\b(?:Dr|Professor|Prof)\.?\s+)?"
        r"([A-Z][A-Za-z'’.-]*(?:\s+(?:[A-Z][A-Za-z'’.-]*|[A-Z]\.|[a-z]{1,3}[A-Z][A-Za-z'’.-]*)){1,2})"
    )
    name_parts = []
    for match in person_pattern.finditer(speaker_names):
        parts = [re.sub(r"['’]s$", "", part).rstrip(".") for part in match.group(1).split()]
        if parts:
            name_parts.append(parts)
    surnames = [parts[-1] for parts in name_parts]
    header = pages[0] if pages else ""
    dialogue = "\n".join(pages)
    label_matches = list(re.finditer(r"(?<![A-Za-z])([A-Z]{1,4}):\s*", dialogue))
    turns = [(match.group(1), dialogue[match.end():label_matches[index + 1].start()
                                          if index + 1 < len(label_matches) else len(dialogue)])
             for index, match in enumerate(label_matches)]
    label_initials = {label.upper() for label, _ in turns}
    # A name in a later discussion is not evidence that the person is a speaker.
    # Require a transcript header or an explicit Teacher/Guest/Host label.
    labels = re.findall(r"(?i)\b(?:teacher|guest|host|speaker|interviewer)\s*:\s*([^.;]{2,100})", header)
    matched = {}
    for parts in name_parts:
        surname = parts[-1]
        surname_parts = re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z]|$)", parts[-1]) or [parts[-1]]
        surname_initials = "".join(part[0].upper() for part in surname_parts)
        candidate_initials = {
            parts[0][0].upper() + surname_initials,
            "".join(part[0].upper() for part in parts[:-1]) + surname_initials,
        }
        candidate_initials.update(alias[0].upper() + surname_initials for alias in nicknames)
        def name_pattern(selected_parts: list[str]) -> str:
            tokens = []
            for part in selected_parts:
                chunks = re.findall(r"[A-Za-z]+", part)
                tokens.append(r"[-\s.]*".join(re.escape(chunk) for chunk in chunks))
            return r"[-\s.]+".join(tokens)

        patterns = [name_pattern(parts)]
        if len(parts) > 2:
            patterns.append(name_pattern([parts[0], parts[-1]]))
        patterns.extend(name_pattern([alias, parts[-1]]) for alias in nicknames)
        name_rx = r"(?<![A-Za-z])(?:" + "|".join(patterns) + r")(?![A-Za-z])"
        role_match = bool(re.search(name_rx, header, re.I) or
                          any(re.search(name_rx, label, re.I) for label in labels))
        # Many official transcripts identify guests in the host's introduction
        # and use initials as their turn labels. Require both the full name in
        # transcript text and a matching initials label; surname-only mentions
        # do not verify a speaker.
        turn_match = bool(candidate_initials & label_initials and re.search(name_rx, dialogue, re.I))
        matched[surname] = role_match or turn_match
    if matched and all(matched.values()):
        status = "consistent_with_transcript"
    elif matched:
        status = "speaker_name_not_found"
    else:
        status = "speaker_missing"
    return {"status": status, "surnames": surnames, "header": header[:400],
            "labels_present": bool(label_initials), "dialogue_labels": sorted(label_initials)}


def classify(observation: dict, episode: dict, pages: list[str] | None,
             coverage: float, matched: int, keywords: int, relationship_checks: list[dict],
             resolved: bool, speaker_check: dict, locator_changed: bool) -> tuple[str, list[str]]:
    notes: list[str] = []
    if pages is None:
        return STATUS_INVESTIGATE, ["No extracted transcript text is available locally."]
    if not resolved:
        if coverage >= 0.20 and matched >= 3:
            return STATUS_INVESTIGATE, ["Claim terms appear in the transcript, but no precise supporting page range could be established automatically."]
        return STATUS_INSUFFICIENT, ["No precise supporting page range or substantive claim overlap was found in the transcript."]
    ungrounded = [check["reference"] for check in relationship_checks
                  if check["status"] == "not_found_in_transcript"
                  and check.get("relationship_type") == "primary_passage"]
    ungrounded_supporting = [check["reference"] for check in relationship_checks
                             if check.get("relationship_type") != "primary_passage"
                             and check.get("support_level") not in {"explicit_verse_or_overlapping_range",
                                                                      "explicit_chapter_discussion",
                                                                      "contextually_established_passage_discussion"}]
    book_only = [check["reference"] for check in relationship_checks
                 if check["status"] == "book_mentioned_only"]
    if ungrounded_supporting:
        notes.append("Supporting Scripture relationship not named by book/chapter in the transcript; confirm the association is substantive: " + ", ".join(ungrounded_supporting) + ".")
    if ungrounded:
        notes.append("Scripture relationship not located by book/chapter in the transcript: " + ", ".join(ungrounded) + ".")
    if book_only:
        notes.append("Book mentioned without a clear chapter-level discussion of: " + ", ".join(book_only) + ".")
    if speaker_check["status"] != "consistent_with_transcript":
        notes.append("Speaker name could not be matched to transcript header/dialogue.")
    if locator_changed:
        notes.append("Source locator adjusted to transcript pages that carry the claim and its Scripture relationships.")
    elif coverage < 0.35:
        notes.append("Claim wording and cited page wording overlap partially; confirm the paraphrase is faithful.")
    weak_primary = [check["reference"] for check in relationship_checks
                    if check.get("relationship_type") == "primary_passage"
                    and check.get("support_level") not in {"explicit_verse_or_overlapping_range",
                                                             "explicit_chapter_discussion",
                                                             "contextually_established_passage_discussion"}]
    if weak_primary:
        notes.append("Primary passage not explicitly anchored by book/chapter on the cited pages: " + ", ".join(weak_primary) + ".")
    if coverage < 0.15 and matched < 3 and not any(check["explicit_pages"] for check in relationship_checks):
        notes.append("Cited pages contain little substantive overlap with the stated claim.")
        return STATUS_INSUFFICIENT, notes
    if (coverage < 0.30 or matched < 4 or ungrounded or weak_primary or ungrounded_supporting
            or speaker_check["status"] != "consistent_with_transcript"):
        return STATUS_CLARIFICATION, notes
    return STATUS_CONFIRMED, notes + ["Cited pages contain substantive overlap with the claim and its Scripture relationships; automated check only."]


def verify_observation(observation: dict, episode: dict, text_dir: Path) -> dict:
    pages = transcript_pages(episode, text_dir)
    locator = observation.get("source_locator", "")
    keywords = claim_keywords(observation.get("original_explanation", ""))
    if pages is None:
        return {
            "status": STATUS_INVESTIGATE,
            "checked_at": VERIFICATION_DATE,
            "method": "automated transcript page inspection",
            "engine_version": VERIFICATION_ENGINE_VERSION,
            "locator_changed": False,
            "claim_term_coverage": 0.0,
            "matched_claim_terms": 0,
            "relationship_checks": [],
            "speaker_check": {"status": "transcript_missing"},
            "notes": ["No extracted transcript text is available locally."],
            "human_reviewed": False,
        }
    original_pages = pages
    pages = dialogue_pages(pages)
    page_words = [words(text) for text in pages]
    current_pages = [p for p in cited_page_numbers(locator) if 1 <= p <= len(pages)]
    # Locators previously flagged unresolved are re-searched even when they carry a broad page span.
    declared_unresolved = observation.get("refinement_status") == "unresolved_locator"
    resolved = bool(current_pages) and not declared_unresolved
    current_matched, current_cov = 0, 0.0
    # Coverage over a multi-range locator is the union of all cited pages.
    if current_pages:
        union = set()
        for page in set(current_pages):
            union |= page_words[page - 1]
        current_matched = len(keywords & union)
        current_cov = current_matched / max(1, len(keywords))

    ranked = best_windows(page_words, keywords)
    best = ranked[0] if ranked else (0.0, 0, 0, 0)
    support_pages = list(current_pages)
    locator_changed = False

    # Resolve page-less or previously unresolved locators when a clear window exists.
    if not resolved:
        if best[3] and best[1] >= 4 and best[0] >= 0.30:
            support_pages = list(range(best[2], best[3] + 1))
            resolved = True
            locator_changed = True
        else:
            support_pages = list(current_pages)

    # Correct a locator that points away from the strongest dialogue pages.
    if resolved and best[3] and best[1] >= 4 and best[0] >= 0.35 and best[0] >= current_cov + 0.15:
        support_pages = list(range(best[2], best[3] + 1))
        locator_changed = True

    # Add one additional distinct dialogue portion when the claim draws on it.
    added_extra = False
    if resolved and support_pages and not added_extra:
        primary_union: set[str] = set()
        for page in set(support_pages):
            primary_union |= page_words[page - 1]
        for score, count, start, end in ranked[1:]:
            if score < 0.40:
                continue
            window_pages = range(start, end + 1)
            if any(p in support_pages for p in window_pages):
                continue
            window_union: set[str] = set()
            for page in window_pages:
                window_union |= page_words[page - 1]
            new_terms = (keywords & window_union) - primary_union
            if len(new_terms) >= 4 and len(support_pages) < 8:
                support_pages.extend(window_pages)
                primary_union |= window_union
                locator_changed = True
                added_extra = True

    # Verify Scripture relationships and add precise pages that discuss them elsewhere.
    relationship_checks: list[dict] = []
    additions: list[int] = []
    for relationship in observation.get("scripture_relationships", []):
        reference = relationship.get("reference", "")
        found = relationship_pages(pages, reference, episode.get("title", ""))
        explicit = found["explicit_pages"]
        # Anchors are assigned after all relationship pages have had a chance to
        # extend the final supporting locator.
        if explicit and not any(p in support_pages for p in explicit):
            # Add the first contiguous discussion block when it carries claim terms too.
            block = ranges_from_pages(explicit)[0]
            block_pages = list(range(block[0], block[1] + 1))[:5]
            block_union: set[str] = set()
            for page in block_pages:
                block_union |= page_words[page - 1]
            if (keywords & block_union) or relationship.get("relationship_type") == "primary_passage":
                additions.extend(block_pages)
        relationship_checks.append({
            "reference": reference,
            "relationship_type": relationship.get("relationship_type"),
            "status": found["status"],
            "support_level": found["support_level"],
            "explicit_pages": explicit,
            "chapter_pages": found["chapter_pages"],
            "book_pages": found["book_pages"],
            "anchor_pages": [],
        })
    if resolved and additions:
        merged = sorted(set(support_pages) | set(additions))
        if merged != sorted(set(support_pages)):
            support_pages = merged
            locator_changed = True

    # Anchor pages must be computed against the final support set, after every
    # valid relationship page range has been added.
    final_support = set(support_pages)
    for check in relationship_checks:
        check["anchor_pages"] = [page for page in check["explicit_pages"] if page in final_support]

    # Recompute coverage on final support pages; keep the best-window overlap
    # as evidence when no precise locator could be established.
    final_union: set[str] = set()
    for page in set(support_pages):
        final_union |= page_words[page - 1]
    matched = len(keywords & final_union)
    coverage = matched / max(1, len(keywords))
    if not resolved and best[3]:
        coverage = round(best[0] + 0.01 * (best[3] - best[2]), 4)
        matched = best[1]
    speaker_check = check_speaker(observation, episode, original_pages)
    status, notes = classify(observation, episode, original_pages, coverage, matched, len(keywords),
                             relationship_checks, resolved, speaker_check, locator_changed)

    result = {
        "status": status,
        "engine_version": VERIFICATION_ENGINE_VERSION,
        "checked_at": VERIFICATION_DATE,
        "method": "automated transcript page inspection",
        "locator_resolved": resolved,
        "locator_changed": locator_changed,
        "claim_term_coverage": round(coverage, 2),
        "matched_claim_terms": matched,
        "claim_term_count": len(keywords),
        "supporting_pages": ranges_from_pages(support_pages) if support_pages else [],
        "relationship_checks": [
            {key: check[key] for key in ("reference", "relationship_type", "status", "support_level",
                                         "explicit_pages", "chapter_pages", "anchor_pages")}
            for check in relationship_checks
        ],
        "speaker_check": {"status": speaker_check["status"], "surnames": speaker_check["surnames"]},
        "notes": notes,
        "human_reviewed": False,
    }
    if locator_changed and support_pages:
        result["new_source_locator"] = format_locator(support_pages, locator)
    return result


def apply_batch(manifest: dict, text_dir: Path, batch_size: int, *, reverify: bool = False) -> dict:
    observations = manifest.setdefault("observations", [])
    episodes = {episode["id"]: episode for episode in manifest.get("episodes", [])}
    verification_meta = manifest.setdefault("research_grounding_verification", {
        "started_at": VERIFICATION_DATE,
        "scope": "Automated source-grounding verification of all preserved draft observations against locally extracted transcripts.",
        "source_authority": "~/plaisio-source-cache/text/ with PDF form-feed page boundaries; prefatory summary text excluded from page matching.",
        "method": "Page-level claim-term and Scripture-relationship inspection; automated findings only, not human editorial approval.",
        "batch_checkpoints": [],
        "status_counts": {},
        "human_reviewed": 0,
        "publication_eligible": 0,
    })
    pending = [record for record in observations
               if ("automated_grounding" not in record or
                   (reverify and record.get("automated_grounding", {}).get("engine_version") != VERIFICATION_ENGINE_VERSION))]
    checkpoint: dict = {"batch": len(verification_meta["batch_checkpoints"]) + 1}
    processed = 0
    for record in pending[:max(0, batch_size)]:
        episode = episodes[record["episode_id"]]
        # Speaker attribution reviews for the 412–422 series and episode 423.
        if record["id"] in JOINT_SPEAKER_IDS:
            if record.get("speaker") != JOINT_SPEAKER:
                record["speaker_review_before"] = record.get("speaker")
                record["speaker"] = JOINT_SPEAKER
                record["speaker_review_note"] = "Transcript identifies Dr. Michael S. Heiser (teacher) and Dr. Matt Halsted (guest) and the explanation credits both."
        elif record["id"] == "nbp423-draft-01":
            record["speaker_review_note"] = "Transcript identifies Dr. Peter Goeman as guest and Dr. Michael S. Heiser as teacher; the claim is attributed to Goeman."
        result = verify_observation(record, episode, text_dir)
        # Keep the previous automated result for auditability while allowing a
        # deterministic, resumable re-run after verifier changes.
        if "automated_grounding" in record:
            record.setdefault("automated_grounding_history", []).append(record["automated_grounding"])
        record["automated_grounding"] = result
        may_replace_locator = record.get("refinement_status") in {
            None, "unresolved_locator", "locator_resolved_automated"
        }
        if result.get("locator_changed") and result.get("new_source_locator") and may_replace_locator:
            record["source_locator_before_grounding"] = record.get("source_locator")
            record["source_locator"] = result["new_source_locator"]
            if record.get("refinement_status") in {"unresolved_locator", "locator_resolved_automated", None}:
                record["refinement_status"] = "locator_resolved_automated"
                record["refinement_notes"] = "Page-less locator resolved to supporting transcript pages by automated page inspection."
        elif record.get("refinement_status") == "unresolved_locator" and result.get("locator_resolved"):
            record["refinement_status"] = "locator_resolved_automated"
            record["refinement_notes"] = "Outstanding locator verified against supporting transcript pages by automated inspection."
        processed += 1
        checkpoint["last_id"] = record["id"]
        checkpoint["first_id"] = checkpoint.get("first_id", record["id"])
    checkpoint["observations"] = processed
    if processed:
        checkpoint["validation"] = "passed" if not nb.validate(manifest) else "failed"
        verification_meta["batch_checkpoints"].append(checkpoint)
        verification_meta["status_counts"] = dict(Counter(
            record.get("automated_grounding", {}).get("status", "pending") for record in observations
        ))
        verification_meta["processed_observations"] = sum("automated_grounding" in record for record in observations)
        verification_meta["remaining_observations"] = sum("automated_grounding" not in record for record in observations)
        verification_meta["updated_at"] = VERIFICATION_DATE
    return checkpoint


def regenerate_coverage(manifest: dict, output_dir: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    observations = manifest.get("observations", [])
    drafts = [record for record in observations if record.get("review_status") == "draft"]
    reviewed = [record for record in observations if record.get("review_status") == "reviewed"]
    eligible = [record for record in observations if record.get("publication_status") == "eligible"]

    def write_csv(name: str, header: list[str], rows: list[list]) -> None:
        path = output_dir / name
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(rows)

    write_csv("coverage-status.csv",
              ["coverage_set", "observation_count", "episode_count", "status_note"],
              [["draft", len(drafts), len({r.get("episode_id") for r in drafts}),
                "All observations remain draft; automated source-grounding verification does not change review or publication state."],
               ["reviewed", len(reviewed), len({r.get("episode_id") for r in reviewed}),
                "No reviewed observations in checkpoint."],
               ["publication_eligible", len(eligible), len({r.get("episode_id") for r in eligible}),
                "No publication-eligible observations; source reuse rights remain unverified."]])

    def book_of(reference: str) -> str | None:
        match = nb.REFERENCE_RE.fullmatch(reference)
        return match.group(1) if match else None

    def chapters_of(reference: str) -> list[tuple[str, str]]:
        parsed = parse_scripture_reference(reference, book_alias_lookup=nb.BOOK_ALIAS_LOOKUP)
        if parsed is None or parsed.start_chapter is None:
            return []
        end_chapter = parsed.end_chapter or parsed.start_chapter
        return [(parsed.book, str(chapter))
                for chapter in range(parsed.start_chapter, end_chapter + 1)]

    # By book
    book_obs: dict[str, set] = defaultdict(set)
    book_rel = Counter()
    book_ranges: dict[str, set] = defaultdict(set)
    for record in drafts:
        for relation in record.get("scripture_relationships", []):
            book = book_of(relation.get("reference", ""))
            if not book:
                continue
            book_obs[book].add(record["id"])
            book_rel[book] += 1
            book_ranges[book].add(relation["reference"])
    rows = []
    for book in sorted(book_obs):
        rows.append(["draft", book, len(book_obs[book]), book_rel[book], len(book_ranges[book]),
                     " | ".join(sorted(book_obs[book]))])
    write_csv("draft-coverage-by-book.csv",
              ["coverage_status", "book", "distinct_observation_count", "scripture_relationship_count",
               "distinct_verse_ranges", "observation_ids"], rows)

    # By chapter
    chapter_obs: dict[tuple[str, str], set] = defaultdict(set)
    chapter_rel = Counter()
    chapter_ranges: dict[tuple[str, str], set] = defaultdict(set)
    for record in drafts:
        for relation in record.get("scripture_relationships", []):
            reference = relation.get("reference", "")
            for chapter in chapters_of(reference):
                chapter_obs[chapter].add(record["id"])
                chapter_rel[chapter] += 1
                chapter_ranges[chapter].add(reference)
    rows = []
    for (book, chapter) in sorted(chapter_obs, key=lambda item: (item[0], int(item[1]))):
        rows.append(["draft", book, chapter, len(chapter_obs[(book, chapter)]),
                     chapter_rel[(book, chapter)],
                     " | ".join(sorted(chapter_ranges[(book, chapter)])),
                     " | ".join(sorted(chapter_obs[(book, chapter)]))])
    write_csv("draft-coverage-by-chapter.csv",
              ["coverage_status", "book", "chapter", "distinct_observation_count", "scripture_relationship_count",
               "verse_ranges", "observation_ids"], rows)

    # By verse range
    range_obs: dict[tuple[str, str], set] = defaultdict(set)
    range_rel = Counter()
    range_types: dict[tuple[str, str], set] = defaultdict(set)
    range_speakers: dict[tuple[str, str], set] = defaultdict(set)
    range_domains: dict[tuple[str, str], set] = defaultdict(set)
    range_evidence: dict[tuple[str, str], set] = defaultdict(set)
    for record in drafts:
        for relation in record.get("scripture_relationships", []):
            reference = relation.get("reference", "")
            match = nb.REFERENCE_RE.fullmatch(reference)
            if not match:
                continue
            key = (match.group(1), reference)
            range_obs[key].add(record["id"])
            range_rel[key] += 1
            range_types[key].add(relation.get("relationship_type", ""))
            range_speakers[key].add(record.get("speaker", ""))
            range_domains[key].add(record.get("research_domain", ""))
            range_evidence[key].add(record.get("evidence_classification", ""))
    rows = []
    for (book, reference) in sorted(range_obs):
        rows.append(["draft", book, reference, len(range_obs[(book, reference)]), range_rel[(book, reference)],
                     " | ".join(sorted(t for t in range_types[(book, reference)] if t)),
                     " | ".join(sorted(s for s in range_speakers[(book, reference)] if s)),
                     " | ".join(sorted(d for d in range_domains[(book, reference)] if d)),
                     " | ".join(sorted(e for e in range_evidence[(book, reference)] if e)),
                     " | ".join(sorted(range_obs[(book, reference)]))])
    write_csv("draft-coverage-by-verse-range.csv",
              ["coverage_status", "book", "verse_range", "distinct_observation_count",
               "scripture_relationship_count", "relationship_types", "speakers", "research_domains",
               "evidence_classifications", "observation_ids"], rows)

    # By domain
    domain_obs: dict[str, set] = defaultdict(set)
    for record in drafts:
        domain_obs[record.get("research_domain", "")].add(record["id"])
    write_csv("draft-coverage-by-domain.csv",
              ["coverage_status", "research_domain", "distinct_observation_count", "observation_ids"],
              [["draft", domain, len(ids), " | ".join(sorted(ids))] for domain, ids in sorted(domain_obs.items())])

    # By evidence
    evidence_obs: dict[str, set] = defaultdict(set)
    for record in drafts:
        evidence_obs[record.get("evidence_classification", "")].add(record["id"])
    write_csv("draft-coverage-by-evidence.csv",
              ["coverage_status", "evidence_classification", "distinct_observation_count", "observation_ids"],
              [["draft", evidence, len(ids), " | ".join(sorted(ids))] for evidence, ids in sorted(evidence_obs.items())])

    # By speaker
    speaker_obs: dict[str, set] = defaultdict(set)
    for record in drafts:
        speaker_obs[record.get("speaker", "")].add(record["id"])
    write_csv("draft-coverage-by-speaker.csv",
              ["coverage_status", "speaker", "distinct_observation_count", "observation_ids"],
              [["draft", speaker, len(ids), " | ".join(sorted(ids))] for speaker, ids in sorted(speaker_obs.items())])

    # By relationship classification
    rel_obs: dict[str, set] = defaultdict(set)
    pairs: dict[str, list[str]] = defaultdict(list)
    for record in drafts:
        for relation in record.get("scripture_relationships", []):
            relationship_type = relation.get("relationship_type", "")
            rel_obs[relationship_type].add(record["id"])
            pairs[relationship_type].append(f"{record['id']} [{relation.get('reference', '')}]")
    rows = [["draft", relationship_type, len(pairs[relationship_type]), len(rel_obs[relationship_type]),
             " | ".join(sorted(pairs[relationship_type]))]
            for relationship_type in sorted(rel_obs)]
    write_csv("draft-coverage-by-relationship.csv",
              ["coverage_status", "relationship_type", "scripture_relationship_count",
               "distinct_observation_count", "observation_and_reference"], rows)

    return {
        "draft_observations": len(drafts),
        "draft_episodes": len({r.get("episode_id") for r in drafts}),
        "draft_scripture_relationships": sum(len(r.get("scripture_relationships", [])) for r in drafts),
        "distinct_books": len(book_obs),
        "exodus_distinct_observations": len(book_obs.get("Exodus", set())),
        "exodus_scripture_relationships": book_rel.get("Exodus", 0),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="verify pending observations in resumable batches")
    run.add_argument("--manifest", type=Path, default=nb.DEFAULT_MANIFEST)
    run.add_argument("--text-dir", type=Path, default=TEXT_DIR_DEFAULT)
    run.add_argument("--batch-size", type=int, default=51)
    run.add_argument("--max-batches", type=int, default=1)
    run.add_argument("--reverify", action="store_true", help="reprocess records with prior automated_grounding; preserve prior results")
    cov = sub.add_parser("coverage", help="regenerate draft coverage CSVs")
    cov.add_argument("--manifest", type=Path, default=nb.DEFAULT_MANIFEST)
    cov.add_argument("--output-dir", type=Path, default=COVERAGE_DIR_DEFAULT)
    args = parser.parse_args(argv)
    payload = nb.load(args.manifest)
    if args.command == "coverage":
        summary = regenerate_coverage(payload, args.output_dir)
        print(json.dumps(summary, indent=2))
        return 0
    for _ in range(max(0, args.max_batches)):
        checkpoint = apply_batch(payload, args.text_dir, args.batch_size, reverify=args.reverify)
        errors = nb.validate(payload)
        if errors:
            print("VALIDATION FAILED: " + "; ".join(errors), file=sys.stderr)
            return 1
        nb.save(args.manifest, payload)
        print(json.dumps(checkpoint, indent=2))
        if checkpoint.get("observations", 0) == 0:
            break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
