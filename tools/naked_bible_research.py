#!/usr/bin/env python3
"""Development-time inventory and validation helpers for Naked Bible research.

This tool stores archive metadata and human-reviewed synthesis records only.
It never downloads audio/transcript bodies and has no runtime AI dependency.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime
from html.parser import HTMLParser
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import sys
import time
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from framework.canonical_library.scripture import (
    build_book_alias_lookup,
    format_scripture_reference,
    parse_scripture_reference,
)


ARCHIVE_URL = "https://nakedbiblepodcast.com/episodes/"
DEFAULT_MANIFEST = ROOT / "framework/research/naked_bible/archive.json"
SCHEMA_VERSION = "2.0"
EPISODE_RE = re.compile(r"\bNaked Bible\s+(\d+)\s*:\s*(.+)$", re.I)
UNNUMBERED_RE = re.compile(r"\bNaked Bible\s*:\s*(.+)$", re.I)
ALLOWED_EPISODE_HOSTS = {"nakedbiblepodcast.com", "www.nakedbiblepodcast.com"}
PUBLIC_EPISODE_FIELDS = ("id", "episode_number", "title", "duration", "publication_date", "contributors", "speakers",
                         "episode_url", "transcript_url", "metadata_verification_status")
PUBLIC_OBSERVATION_FIELDS = ("id", "episode_id", "speaker", "official_source_url", "source_locator", "original_explanation",
                             "interpretive_qualifications", "evidence_classification", "research_domain", "scripture_relationships",
                             "review_status", "publication_status")
REVIEW_STATES = {"unprocessed", "awaiting_source_material", "in_review", "reviewed", "excluded_non_research"}
SOURCE_STATES = {"unchecked", "accessible", "failed", "restricted"}
METADATA_STATES = {"unverified", "partially_verified", "verified"}
TRANSCRIPT_STATES = {"not_linked", "linked_unchecked", "accessible", "failed", "restricted"}
RIGHTS_STATES = {"unknown", "permission_requested", "permission_granted", "permission_denied", "not_applicable"}
OBSERVATION_REVIEW_STATES = {"none", "drafts_present", "in_review", "reviewed", "rejected"}
PUBLICATION_STATES = {"ineligible", "pending_review", "eligible", "withheld"}
RELATIONSHIPS = {
    "primary_passage", "supporting_scripture", "explicit_cross_reference",
    "literary_theological_connection", "comparative_context", "interpretive_association",
}


def stable_id(url: str, title: str) -> str:
    """Use canonical URL identity, with title to disambiguate URL-less entries."""
    canonical = url.strip().rstrip("/").lower() or title.strip().lower()
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]
    return f"nbp-{digest}"


def source_fingerprint(entry: dict[str, Any]) -> str:
    fields = ("episode_number", "title", "duration", "episode_url", "audio_url", "transcript_url")
    raw = json.dumps({key: entry.get(key) for key in fields}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class ArchiveParser(HTMLParser):
    """Extract episode cards and their official audio/transcript links."""

    def __init__(self, source_url: str):
        super().__init__(convert_charrefs=True)
        self.source_url = source_url
        self.entries: list[dict[str, Any]] = []
        self.current: dict[str, Any] | None = None
        self.card_depth = 0
        self.heading_depth = 0
        self.heading_text = ""
        self.heading_url: str | None = None
        self.capture_duration = False
        self.duration_text = ""
        self.link_href: str | None = None
        self.capture_link = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_map = dict(attrs)
        classes = set((attrs_map.get("class") or "").split())
        if tag == "div" and "podcast" in classes and self.current is None:
            self.current = {"episode_url": None, "audio_url": None, "transcript_url": None}
            self.card_depth = 1
        elif self.current is not None and tag == "div" and self.card_depth:
            self.card_depth += 1
        if tag in {"h2", "h3", "h4", "h5", "h6"}:
            if self.current is None:
                self.current = {"episode_url": None, "audio_url": None, "transcript_url": None}
            elif not self.card_depth and self.current.get("title"):
                self.entries.append(finish_entry(self.current))
                self.current = {"episode_url": None, "audio_url": None, "transcript_url": None}
            self.heading_depth = 1
            self.heading_text = ""
            self.heading_url = None
        elif self.heading_depth:
            self.heading_depth += 1
        if tag == "a" and self.heading_depth and attrs_map.get("href"):
            self.heading_url = urljoin(self.source_url, attrs_map["href"] or "")
        if tag == "a" and self.current is not None and attrs_map.get("href"):
            label = (attrs_map.get("aria-label") or "").lower()
            href = urljoin(self.source_url, attrs_map["href"] or "")
            if "transcript" in label or "transcript" in (attrs_map.get("title") or "").lower():
                self.current["transcript_url"] = href
            elif "download file" in label:
                self.current["audio_url"] = href
            self.link_href = href
            self.capture_link = True
        if tag == "audio" and self.current is not None:
            src = attrs_map.get("src")
            if src:
                self.current["audio_url"] = urljoin(self.source_url, src)
        if tag == "span" and "duration" in classes:
            self.capture_duration = True
            self.duration_text = ""

    def handle_data(self, data: str) -> None:
        value = data.strip()
        if not value:
            return
        if self.heading_depth:
            self.heading_text += (" " if self.heading_text else "") + value
        if self.current is not None and self.capture_link:
            label = value.lower()
            if "transcript" in label:
                self.current["transcript_url"] = self.link_href
            elif "download file" in label:
                self.current["audio_url"] = self.link_href
        if self.capture_duration:
            self.duration_text += (" " if self.duration_text else "") + value
            duration_match = re.search(r"(?:Duration\s*:\s*)?(\d{1,2}:\d{2}(?::\d{2})?)", self.duration_text, re.I)
            if duration_match and self.current is not None:
                self.current["duration"] = duration_match.group(1)
        elif self.current is not None:
            duration_match = re.search(r"\bDuration\s*:\s*(\d{1,2}:\d{2}(?::\d{2})?)", value, re.I)
            if duration_match:
                self.current["duration"] = duration_match.group(1)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"h2", "h3", "h4", "h5", "h6"} and self.heading_depth:
            title = re.sub(r"\s+", " ", self.heading_text).strip()
            match = EPISODE_RE.search(title)
            unnumbered = UNNUMBERED_RE.search(title)
            if match or unnumbered:
                self.current["title"] = title
                self.current["episode_url"] = self.heading_url
                if match:
                    self.current["episode_number"] = int(match.group(1))
                self.current["duration"] = self.current.get("duration")
            self.heading_depth = 0
        elif tag == "a" and self.capture_link:
            self.capture_link = False
            self.link_href = None
        elif tag == "span" and self.capture_duration:
            self.capture_duration = False
        if tag == "div" and self.current is not None and self.card_depth:
            self.card_depth -= 1
            if self.card_depth == 0:
                if self.current.get("title"):
                    self.entries.append(finish_entry(self.current))
                self.current = None

    def close(self) -> None:
        super().close()
        if self.current is not None and self.current.get("title") and not self.card_depth:
            self.entries.append(finish_entry(self.current))
            self.current = None


class EpisodeMetadataParser(HTMLParser):
    """Read only metadata exposed in an official episode page."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.metadata: dict[str, list[str]] = {}
        self.jsonld = ""
        self.in_jsonld = False
        self.h1_depth = 0
        self.h1 = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "meta":
            key = values.get("property") or values.get("name") or values.get("itemprop")
            value = values.get("content")
            if key and value:
                self.metadata.setdefault(key.casefold(), []).append(value.strip())
        if tag == "time":
            value = values.get("datetime")
            key = values.get("itemprop")
            if value and key:
                self.metadata.setdefault(key.casefold(), []).append(value.strip())
        if tag == "script" and "ld+json" in (values.get("type") or "").casefold():
            self.in_jsonld = True
        if tag == "h1":
            self.h1_depth = 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self.in_jsonld:
            self.in_jsonld = False
        if tag == "h1":
            self.h1_depth = 0

    def handle_data(self, data: str) -> None:
        if self.in_jsonld:
            self.jsonld += data
        if self.h1_depth:
            self.h1 += " " + data.strip()


def valid_publication_date(value: Any) -> bool:
    """Accept only a real ISO calendar date, optionally with an ISO timestamp."""
    if not isinstance(value, str) or not value or value != value.strip():
        return False
    candidate = value[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", candidate):
        return False
    try:
        parsed = date.fromisoformat(candidate)
        if len(value) > 10:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.isoformat() == candidate


def extract_episode_metadata(html: str) -> dict[str, Any]:
    """Extract observable publication and contributor metadata, never infer it."""
    parser = EpisodeMetadataParser()
    parser.feed(html)
    metadata = parser.metadata
    structured: list[dict[str, Any]] = []
    if parser.jsonld:
        try:
            raw = json.loads(parser.jsonld)
            structured = raw if isinstance(raw, list) else [raw]
            index = 0
            while index < len(structured):
                item = structured[index]
                if isinstance(item, dict) and isinstance(item.get("@graph"), list):
                    structured.extend(item["@graph"])
                index += 1
        except json.JSONDecodeError:
            structured = []
    publication_date = next((value[:10] for key in ("article:published_time", "datepublished")
                             for value in metadata.get(key, []) if valid_publication_date(value)), None)
    contributors: list[str] = []
    for item in structured:
        if not isinstance(item, dict):
            continue
        date_value = item.get("datePublished")
        if not publication_date and valid_publication_date(date_value):
            publication_date = date_value[:10]
        author = item.get("author")
        authors = author if isinstance(author, list) else [author]
        for person in authors:
            name = person.get("name") if isinstance(person, dict) else person if isinstance(person, str) else None
            if name and name.strip() and name.strip() not in contributors:
                contributors.append(name.strip())
    for key in ("author", "article:author"):
        for value in metadata.get(key, []):
            if value and value not in contributors:
                contributors.append(value)
    # Author metadata is kept in the contributor field; podcast speakers remain
    # separately attributed from reviewed research records.
    return {"page_title": re.sub(r"\s+", " ", parser.h1).strip() or None,
            "publication_date": publication_date, "contributors": contributors}


def fetch_episode_metadata(manifest: dict[str, Any], limit: int, delay: float, *, retry_failed: bool = False,
                           reverify: bool = False, episode_ids: set[str] | None = None) -> dict[str, Any]:
    """Fetch official episode HTML sequentially and checkpoint observed metadata."""
    checked: list[str] = []
    failures: list[dict[str, str]] = []
    targets = [row for row in manifest.get("episodes", [])
               if (row.get("metadata_verification_status") == "unverified"
                   or (retry_failed and row.get("source_accessibility") == "failed") or reverify
                   or (episode_ids is not None and row.get("id") in episode_ids))
               and (episode_ids is None or row.get("id") in episode_ids)
               and (reverify or retry_failed or row.get("source_accessibility") != "failed")][:max(0, limit)]
    for episode in targets:
        try:
            html = fetch(episode["episode_url"])
            extracted = extract_episode_metadata(html)
            updated = False
            if extracted["publication_date"] and not valid_publication_date(episode.get("publication_date")):
                episode["publication_date"] = extracted["publication_date"]
                updated = True
            if extracted["contributors"] and not episode.get("contributors"):
                episode["contributors"] = extracted["contributors"]
                updated = True
            if extracted["page_title"]:
                episode["page_title"] = extracted["page_title"]
            episode["source_accessibility"] = "accessible"
            episode["source_checked_at"] = date.today().isoformat()
            episode["verified_at"] = date.today().isoformat()
            episode["verification_sources"] = sorted(set(episode.get("verification_sources", [])) | {episode["episode_url"]})
            episode["metadata_verification_status"] = "verified" if extracted["publication_date"] and extracted["contributors"] else "partially_verified"
            episode["source_record_sha256"] = source_fingerprint(episode)
            checked.append(episode["id"])
        except Exception as exc:  # Save independent successes even if a page fails.
            episode["source_accessibility"] = "failed"
            episode["source_failure"] = f"{type(exc).__name__}: {exc}"
            episode["source_checked_at"] = date.today().isoformat()
            failures.append({"id": episode["id"], "reason": episode["source_failure"]})
        if delay and episode is not targets[-1]:
            time.sleep(delay)
    return {"checked": checked, "failures": failures}


def finish_entry(entry: dict[str, Any]) -> dict[str, Any]:
    title = entry["title"]
    entry["episode_url"] = entry.get("episode_url")
    entry["id"] = stable_id(entry["episode_url"] or "", title)
    entry.setdefault("duration", None)
    entry.update({"speakers": [],
                  "publication_date": None, "scripture_references": [], "contributors": [], "investigation_status": "present_in_archive"})
    entry.update({"source_accessibility": "unchecked", "metadata_verification_status": "unverified",
                  "transcript_availability": "linked_unchecked" if entry.get("transcript_url") else "not_linked",
                  "transcript_redistribution_rights": "unknown", "research_processing_status": "unprocessed",
                  "observation_review_status": "none", "publication_eligibility": "ineligible",
                  "verified_at": None, "verification_sources": []})
    entry["source_record_sha256"] = source_fingerprint(entry)
    return entry


def fetch(url: str) -> str:
    request = Request(url, headers={"User-Agent": "BHF research inventory/1.0 (metadata only)"})
    with urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", "replace")


def inventory(html: str, source_url: str = ARCHIVE_URL) -> list[dict[str, Any]]:
    parser = ArchiveParser(source_url)
    parser.feed(html)
    parser.close()
    # WordPress page may repeat cards in navigation or related-content areas.
    unique: dict[str, dict[str, Any]] = {}
    for entry in parser.entries:
        key = entry["episode_url"].rstrip("/") if entry.get("episode_url") else entry["id"]
        if key not in unique:
            unique[key] = entry
        else:
            for field in ("audio_url", "transcript_url", "duration"):
                if not unique[key].get(field) and entry.get(field):
                    unique[key][field] = entry[field]
    for entry in unique.values():
        entry["source_record_sha256"] = source_fingerprint(entry)
    return sorted(unique.values(), key=lambda item: (item.get("episode_number") is None,
                                                     item.get("episode_number") or 0, item["id"]))


def new_manifest(entries: list[dict[str, Any]], archive_url: str = ARCHIVE_URL) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "collection_id": "naked-bible-podcast",
        "archive_url": archive_url,
        "inventory_checked_at": date.today().isoformat(),
        "reconciliation_status": "requires_archive_review",
        "rights_reuse_status": "transcript_reuse_not_verified",
        "episodes": entries,
        "observations": [],
    }


def validate(manifest: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if manifest.get("schema_version") != SCHEMA_VERSION:
        errors.append("schema_version must be 2.0")
    episodes = manifest.get("episodes")
    observations = manifest.get("observations")
    if not isinstance(episodes, list) or not isinstance(observations, list):
        return errors + ["episodes and observations must be arrays"]
    ids: set[str] = set()
    urls: set[str] = set()
    for episode in episodes:
        eid = episode.get("id")
        if not isinstance(eid, str) or not eid.startswith("nbp-"):
            errors.append(f"invalid stable episode id: {eid!r}")
        elif eid in ids:
            errors.append(f"duplicate episode id: {eid}")
        ids.add(eid)
        url = episode.get("episode_url")
        if url:
            host = urlparse(url).hostname
            if host not in ALLOWED_EPISODE_HOSTS:
                errors.append(f"episode {eid} has non-official episode URL")
            if url in urls:
                errors.append(f"duplicate episode URL: {url}")
            urls.add(url)
        elif not episode.get("title"):
            errors.append(f"episode {eid} without URL requires title for stable identity")
        number = episode.get("episode_number")
        if number is not None and (not isinstance(number, int) or isinstance(number, bool) or number < 0):
            errors.append(f"episode {eid} has invalid episode_number")
        if not episode.get("title"):
            errors.append(f"episode {eid} requires title")
        if episode.get("publication_date") is not None and not valid_publication_date(episode["publication_date"]):
            errors.append(f"episode {eid} has invalid publication_date")
        if episode.get("transcript_availability") == "accessible" and not episode.get("transcript_url"):
            errors.append(f"episode {eid} cannot mark a missing transcript URL accessible")
        for field in ("transcript_url", "audio_url"):
            value = episode.get(field)
            if value and urlparse(value).scheme != "https":
                errors.append(f"episode {eid} has non-HTTPS {field}")
        for field, values in (("source_accessibility", SOURCE_STATES), ("metadata_verification_status", METADATA_STATES),
                              ("transcript_availability", TRANSCRIPT_STATES), ("transcript_redistribution_rights", RIGHTS_STATES),
                              ("research_processing_status", REVIEW_STATES), ("observation_review_status", OBSERVATION_REVIEW_STATES),
                              ("publication_eligibility", PUBLICATION_STATES)):
            if episode.get(field) not in values:
                errors.append(f"episode {eid} has invalid {field}")
        if episode.get("transcript_redistribution_rights") == "permission_granted" and not episode.get("rights_evidence"):
            errors.append(f"episode {eid} cannot claim permission_granted without rights_evidence")
        if episode.get("publication_eligibility") == "eligible" and episode.get("observation_review_status") != "reviewed":
            errors.append(f"episode {eid} cannot be publication eligible without reviewed observations")
        if episode.get("publication_eligibility") == "eligible" and not any(
            record.get("episode_id") == eid and record.get("review_status") == "reviewed" and record.get("publication_status") == "eligible"
            for record in observations
        ):
            errors.append(f"episode {eid} requires an eligible reviewed observation")
    observation_ids: set[str] = set()
    for record in observations:
        rid = record.get("id")
        if not isinstance(rid, str) or rid in observation_ids:
            errors.append(f"missing or duplicate observation id: {rid!r}")
        observation_ids.add(rid)
        if record.get("episode_id") not in ids:
            errors.append(f"observation {rid} references unknown episode")
        if not record.get("speaker") or not record.get("official_source_url"):
            errors.append(f"observation {rid} requires speaker and official_source_url")
        if record.get("official_source_url") and urlparse(record["official_source_url"]).hostname not in ALLOWED_EPISODE_HOSTS:
            errors.append(f"observation {rid} requires an official episode source URL")
        episode_by_id = next((item for item in episodes if item.get("id") == record.get("episode_id")), None)
        if episode_by_id and record.get("official_source_url") != episode_by_id.get("episode_url"):
            errors.append(f"observation {rid} official_source_url must match its episode")
        if not record.get("source_locator"):
            errors.append(f"observation {rid} requires a transcript page or timestamp locator")
        if not record.get("research_domain") or not record.get("original_explanation"):
            errors.append(f"observation {rid} requires research_domain and original_explanation")
        if not isinstance(record.get("interpretive_qualifications"), list):
            errors.append(f"observation {rid} requires interpretive_qualifications array")
        if record.get("review_status") not in {"draft", "in_review", "reviewed", "rejected"}:
            errors.append(f"observation {rid} has invalid review_status")
        if record.get("review_status") == "reviewed" and not record.get("reviewed_by"):
            errors.append(f"reviewed observation {rid} requires reviewed_by")
        if record.get("evidence_classification") not in {"secondary_source_interpretation", "secondary_source_report_of_evidence", "textual_observation", "historical_context", "literary_observation", "language_observation", "theological_interpretation", "other"}:
            errors.append(f"observation {rid} has invalid evidence_classification")
        # Preserve an unanchored research draft without inventing a passage.
        if record.get("anchor_status") == "withheld_no_supported_passage":
            if (record.get("review_status") != "draft" or record.get("publication_status") != "withheld"
                    or record.get("scripture_relationships") != [] or record.get("scripture_relationship_count") != 0):
                errors.append(f"observation {rid} must remain an unlinked withheld draft")
        elif not isinstance(record.get("scripture_relationships"), list) or not record["scripture_relationships"]:
            errors.append(f"observation {rid} requires explicit scripture_relationships")
        else:
            for relation in record["scripture_relationships"]:
                if relation.get("relationship_type") not in RELATIONSHIPS:
                    errors.append(f"observation {rid} has invalid Scripture relationship")
                if not valid_reference(relation.get("reference")):
                    errors.append(f"observation {rid} has invalid or non-normalized Scripture reference")
            if record.get("scripture_relationship_count") != len(record["scripture_relationships"]):
                errors.append(f"observation {rid} scripture_relationship_count does not match relationships")
        if record.get("publication_status", "withheld") == "eligible" and record.get("review_status") != "reviewed":
            errors.append(f"unreviewed observation {rid} cannot be publication eligible")
    return errors


def repair_invalid_dates(manifest: dict[str, Any]) -> dict[str, int]:
    """Clear only malformed publication dates and reopen those fields for verification."""
    repaired = 0
    preserved = 0
    for episode in manifest.get("episodes", []):
        value = episode.get("publication_date")
        if value is None:
            continue
        if valid_publication_date(value):
            preserved += 1
            continue
        episode["publication_date"] = None
        episode["metadata_verification_status"] = "unverified"
        episode["verified_at"] = None
        episode["source_record_sha256"] = source_fingerprint(episode)
        repaired += 1
    return {"invalid_dates_cleared": repaired, "valid_dates_preserved": preserved}


def public_projection(manifest: dict[str, Any]) -> dict[str, Any]:
    errors = validate(manifest)
    if errors:
        raise ValueError("archive failed validation: " + "; ".join(errors))
    episodes = sorted(manifest["episodes"], key=lambda item: (item.get("episode_number") is None,
                                                               item.get("episode_number") or 0, item["id"]))
    public_episodes = [{key: episode.get(key) for key in PUBLIC_EPISODE_FIELDS} for episode in episodes]
    eligible_ids = {episode["id"] for episode in episodes
                    if episode.get("observation_review_status") == "reviewed"
                    and episode.get("publication_eligibility") == "eligible"}
    observations = [item for item in manifest["observations"]
                    if item.get("episode_id") in eligible_ids and item.get("review_status") == "reviewed"
                    and item.get("publication_status") == "eligible"]
    public_observations = [{key: item.get(key) for key in PUBLIC_OBSERVATION_FIELDS}
                           for item in sorted(observations, key=lambda item: item["id"])]
    return {"schema_version": "1.0", "episodes": public_episodes, "observations": public_observations}


BOOKS = "Genesis;Exodus;Leviticus;Numbers;Deuteronomy;Joshua;Judges;Ruth;1 Samuel;2 Samuel;1 Kings;2 Kings;1 Chronicles;2 Chronicles;Ezra;Nehemiah;Esther;Job;Psalms;Proverbs;Ecclesiastes;Song of Solomon;Isaiah;Jeremiah;Lamentations;Ezekiel;Daniel;Hosea;Joel;Amos;Obadiah;Jonah;Micah;Nahum;Habakkuk;Zephaniah;Haggai;Zechariah;Malachi;Matthew;Mark;Luke;John;Acts;Romans;1 Corinthians;2 Corinthians;Galatians;Ephesians;Philippians;Colossians;1 Thessalonians;2 Thessalonians;1 Timothy;2 Timothy;Titus;Philemon;Hebrews;James;1 Peter;2 Peter;1 John;2 John;3 John;Jude;Revelation".split(";")
BOOK_NAMES = tuple(sorted(BOOKS, key=len, reverse=True))
REFERENCE_RE = re.compile(r"^(.+?)\s+(\d+)(?::(\d+)(?:-(\d+)(?::(\d+))?)?)?$")
BOOK_ALIAS_LOOKUP = build_book_alias_lookup([])


def valid_reference(value: Any) -> bool:
    if not isinstance(value, str) or value != value.strip() or "  " in value:
        return False
    parsed = parse_scripture_reference(value, book_alias_lookup=BOOK_ALIAS_LOOKUP)
    return parsed is not None and format_scripture_reference(parsed) == value


def report(manifest: dict[str, Any]) -> dict[str, Any]:
    episodes = manifest.get("episodes", [])
    observations = manifest.get("observations", [])
    reviewed_records = [item for item in observations if item.get("review_status") == "reviewed"]
    draft_records = [item for item in observations if item.get("review_status") != "reviewed"]
    refs = Counter(
        str(relationship.get("reference"))
        for observation in reviewed_records
        for relationship in observation.get("scripture_relationships", [])
        if relationship.get("reference")
    )
    books = Counter((REFERENCE_RE.fullmatch(reference).group(1) if REFERENCE_RE.fullmatch(reference) else "Unnormalized") for reference in refs)
    chapters = Counter()
    for reference in refs:
        match = re.match(r"^(.*?)\s+(\d+)(?::|$)", reference)
        if match:
            chapters[f"{match.group(1)} {match.group(2)}"] += refs[reference]
    classifications = Counter(item.get("evidence_classification", "unspecified") for item in observations)
    relationship_classes = Counter(
        relationship.get("relationship_type", "unspecified")
        for item in observations for relationship in item.get("scripture_relationships", [])
    )
    pending_refs = Counter(
        str(relationship.get("reference"))
        for observation in draft_records
        for relationship in observation.get("scripture_relationships", [])
        if relationship.get("reference")
    )
    pending_books = Counter((REFERENCE_RE.fullmatch(reference).group(1) if REFERENCE_RE.fullmatch(reference) else "Unnormalized") for reference in pending_refs)
    pending_chapters = Counter()
    for reference in pending_refs:
        match = re.match(r"^(.*?)\s+(\d+)(?::|$)", reference)
        if match:
            pending_chapters[f"{match.group(1)} {match.group(2)}"] += pending_refs[reference]
    publications = [publication for item in observations for publication in item.get("supporting_publications", [])]
    numbered = [item["episode_number"] for item in episodes if item.get("episode_number") is not None]
    missing_numbers = sorted(set(range(min(numbered), max(numbered) + 1)) - set(numbered)) if numbered else []
    return {
        "discovered_episode_rows": len(episodes),
        "unique_episode_ids": len({item.get("id") for item in episodes}),
        "duplicate_episode_numbers": {str(n): count for n, count in Counter(item.get("episode_number") for item in episodes).items() if count > 1},
        "unnumbered_episodes": sum(item.get("episode_number") is None for item in episodes),
        "missing_episode_numbers_within_observed_range": missing_numbers,
        "episodes_missing_duration": sum(not item.get("duration") for item in episodes),
        "duplicate_records_prevented_by_url_deduplication": 0,
        "episodes_with_transcript_links": sum(bool(item.get("transcript_url")) for item in episodes),
        "episodes_without_transcript_links": sum(not item.get("transcript_url") for item in episodes),
        "processing_status": dict(Counter(item.get("research_processing_status", "unprocessed") for item in episodes)),
        "source_pages_inspected": sum(bool(item.get("source_checked_at") or item.get("verification_sources")) for item in episodes),
        "source_pages_accessible": sum(item.get("source_accessibility") == "accessible" for item in episodes),
        "metadata_verified": sum(item.get("metadata_verification_status") == "verified" for item in episodes),
        "metadata_partially_verified": sum(item.get("metadata_verification_status") == "partially_verified" for item in episodes),
        "transcripts_accessible": sum(item.get("transcript_availability") == "accessible" for item in episodes),
        "episodes_processed": sum(item.get("research_processing_status") in {"in_review", "reviewed", "excluded_non_research"} for item in episodes),
        "episodes_remaining": sum(item.get("research_processing_status", item.get("processing_status")) in {"unprocessed", "awaiting_source_material", "awaiting_permission"} for item in episodes),
        "episodes_awaiting_source_or_review": sum(item.get("research_processing_status", item.get("processing_status")) in {"unprocessed", "awaiting_source_material", "in_review"} for item in episodes),
        "observations": len(observations),
        "draft_or_pending_scripture_relationships": sum(len(item.get("scripture_relationships", [])) for item in draft_records),
        "observations_by_review_status": dict(Counter(item.get("review_status", "draft") for item in observations)),
        "approved_research_observations": sum(item.get("review_status") == "reviewed" and item.get("publication_status") == "eligible" for item in observations),
        "reviewed_but_not_publication_eligible_observations": sum(item.get("review_status") == "reviewed" and item.get("publication_status") != "eligible" for item in observations),
        "scripture_relationships": sum(len(item.get("scripture_relationships", [])) for item in observations),
        "scripture_coverage_by_reference": dict(sorted(refs.items())),
        "scripture_coverage_by_book": dict(sorted(books.items())),
        "scripture_coverage_by_chapter": dict(sorted(chapters.items())),
        "pending_scripture_coverage_by_reference": dict(sorted(pending_refs.items())),
        "pending_scripture_coverage_by_book": dict(sorted(pending_books.items())),
        "pending_scripture_coverage_by_chapter": dict(sorted(pending_chapters.items())),
        "scripture_relationships_by_classification": dict(sorted(relationship_classes.items())),
        "research_classification_distribution": dict(sorted(classifications.items())),
        "unverified_or_missing_publication_citations": sum(not item.get("verification_status") == "verified" for item in publications),
        "processing_failures": sum(bool(item.get("last_error")) for item in episodes),
        "episodes_needing_human_review": sum(item.get("research_processing_status", item.get("processing_status")) in {"in_review", "unprocessed", "awaiting_source_material"} for item in episodes),
        "failed_source_requests": sum(item.get("source_accessibility") == "failed" or item.get("transcript_availability") == "failed" for item in episodes),
        "rights_blockers": sum(item.get("transcript_redistribution_rights", "unknown") == "unknown" for item in episodes),
        "rights_reuse_status": manifest.get("rights_reuse_status", "unknown"),
        "source_change_detection": "source_record_sha256 is compared during reconciliation",
    }


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if path.exists():
            backup = path.with_suffix(path.suffix + ".bak")
            if not backup.exists():
                backup_fd, backup_tmp = tempfile.mkstemp(prefix=f".{backup.name}.", suffix=".tmp", dir=path.parent)
                try:
                    with os.fdopen(backup_fd, "wb") as stream:
                        stream.write(path.read_bytes())
                        stream.flush()
                        os.fsync(stream.fileno())
                    try:
                        os.link(backup_tmp, backup)
                    except FileExistsError:
                        pass
                finally:
                    if os.path.exists(backup_tmp):
                        os.unlink(backup_tmp)
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def merge(old: dict[str, Any], discovered: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, int]]:
    """Refresh archive-controlled fields, preserving human processing state."""
    prior = {item["id"]: item for item in old.get("episodes", [])}
    merged: list[dict[str, Any]] = []
    counts = Counter()
    for item in discovered:
        current = prior.get(item["id"])
        if current:
            counts["matched"] += 1
            preserved = {key: value for key, value in current.items() if key not in item or key in {
                "speakers", "contributors", "publication_date", "scripture_references", "transcript_redistribution_rights",
                "research_processing_status", "observation_review_status", "publication_eligibility",
                "review_status", "reviewed_by", "reviewed_at", "processing_notes",
                "research_observations", "observations", "attempt_count", "last_error", "last_attempt_at",
                "investigation_status", "investigation_notes"}}
            updated = dict(item)
            updated.update(preserved)
            if current.get("source_record_sha256") != item.get("source_record_sha256"):
                counts["changed"] += 1
            for key in ("research_processing_status", "transcript_redistribution_rights", "observation_review_status", "publication_eligibility",
                        "review_status", "reviewed_by", "reviewed_at", "processing_notes", "attempt_count", "last_error", "last_attempt_at"):
                if key in current:
                    updated[key] = current[key]
            merged.append(updated)
        else:
            counts["added"] += 1
            merged.append(item)
    current_ids = {item["id"] for item in discovered}
    missing = [item for item in old.get("episodes", []) if item["id"] not in current_ids]
    counts["missing_from_archive"] = len(missing)
    for item in missing:
        retained = dict(item)
        retained["investigation_status"] = "missing_from_current_snapshot"
        retained["investigation_notes"] = "Retained from prior checkpoint; investigate archive omission before disposition."
        merged.append(retained)
    result = dict(old)
    result.update({"inventory_checked_at": date.today().isoformat(), "episodes": merged})
    result["reconciliation_status"] = "reconciled_with_snapshot" if not counts["missing_from_archive"] else "archive_changes_require_review"
    return result, dict(counts)


def migrate_manifest(payload: dict[str, Any]) -> dict[str, Any]:
    """Add independent status dimensions without changing stable identities or reviewed data."""
    migrated = dict(payload)
    migrated["schema_version"] = SCHEMA_VERSION
    migrated["rights_reuse_status"] = "transcript_reuse_not_verified"
    for episode in migrated.get("episodes", []):
        legacy = episode.get("processing_status", "unprocessed")
        episode.setdefault("source_accessibility", "unchecked")
        episode.setdefault("metadata_verification_status", "unverified")
        episode.setdefault("transcript_availability", "linked_unchecked" if episode.get("transcript_url") else "not_linked")
        # Old permission waiting was a workflow conflation, not evidence of a rights decision.
        episode.setdefault("transcript_redistribution_rights", "unknown")
        episode.setdefault("research_processing_status", "unprocessed" if legacy == "awaiting_permission" else legacy)
        episode.pop("processing_status", None)
        episode.pop("rights_status", None)
        episode.pop("transcript_status", None)
        episode.setdefault("observation_review_status", "none")
        episode.setdefault("publication_eligibility", "ineligible")
        episode.setdefault("verified_at", None)
        episode.setdefault("verification_sources", [])
    return migrated


def pending(manifest: dict[str, Any], limit: int, status: str | None = None) -> list[dict[str, Any]]:
    rows = manifest.get("episodes", [])
    if status:
        rows = [item for item in rows if item.get("research_processing_status", item.get("processing_status")) == status]
    else:
        rows = [item for item in rows if item.get("research_processing_status", item.get("processing_status")) in {"unprocessed", "awaiting_source_material"}]
    return rows[:max(0, limit)]


def check_sources(manifest: dict[str, Any], limit: int, delay: float) -> dict[str, Any]:
    """Check a bounded number of official page URLs with sequential request pacing."""
    checked: list[str] = []
    failures: list[dict[str, str]] = []
    targets = [item for item in manifest.get("episodes", []) if item.get("source_accessibility") == "unchecked"][:max(0, limit)]
    for episode in targets:
        url = episode.get("episode_url")
        if not url:
            episode["source_accessibility"] = "failed"
            episode["source_failure"] = "episode URL missing from archive record"
            failures.append({"id": episode["id"], "reason": episode["source_failure"]})
            continue
        try:
            request = Request(url, headers={"User-Agent": "PLAISIO BHF metadata verification/1.0 (+official source link check)"}, method="HEAD")
            with urlopen(request, timeout=20) as response:
                episode["source_accessibility"] = "accessible" if 200 <= response.status < 400 else "failed"
                episode["source_http_status"] = response.status
        except Exception as exc:  # Persist the failure and continue with independent episodes.
            episode["source_accessibility"] = "failed"
            episode["source_failure"] = f"{type(exc).__name__}: {exc}"
            failures.append({"id": episode["id"], "reason": episode["source_failure"]})
        episode["source_checked_at"] = date.today().isoformat()
        checked.append(episode["id"])
        if delay and len(checked) < len(targets):
            time.sleep(delay)
    return {"checked": checked, "failures": failures}


def enrich(manifest: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, int]:
    """Apply explicitly verified metadata supplied by a human source inspector."""
    by_id = {item["id"]: item for item in manifest.get("episodes", [])}
    allowed = {"title", "publication_date", "speakers", "contributors", "scripture_references", "primary_passages",
               "supporting_scripture", "academic_publications", "duration", "episode_url", "audio_url", "transcript_url",
               "source_accessibility", "transcript_availability"}
    counts = Counter()
    for row in rows:
        eid = row.get("id")
        episode = by_id.get(eid)
        if not episode:
            counts["unknown_ids"] += 1
            continue
        source_url = row.get("verification_source_url")
        verified_at = row.get("verified_at")
        if not source_url or not verified_at:
            raise ValueError(f"metadata row {eid} requires verification_source_url and verified_at")
        if urlparse(source_url).hostname not in ALLOWED_EPISODE_HOSTS:
            raise ValueError(f"metadata row {eid} verification_source_url must be an official episode source")
        try:
            date.fromisoformat(str(verified_at))
        except ValueError as exc:
            raise ValueError(f"metadata row {eid} verified_at must use YYYY-MM-DD") from exc
        for field, value in row.items():
            if field in allowed:
                episode[field] = value
        episode["verification_sources"] = sorted(set(episode.get("verification_sources", [])) | {source_url})
        if row.get("source_accessibility"):
            episode["source_checked_at"] = verified_at
        episode["verified_at"] = verified_at
        verification_level = row.get("metadata_verification_status", "partially_verified")
        if verification_level not in METADATA_STATES:
            raise ValueError(f"metadata row {eid} has invalid metadata_verification_status")
        episode["metadata_verification_status"] = verification_level
        episode["source_record_sha256"] = source_fingerprint(episode)
        counts["verified"] += 1
    return dict(counts)


def add_drafts(manifest: dict[str, Any], rows: list[dict[str, Any]]) -> int:
    if not isinstance(rows, list):
        raise ValueError("draft input must be a JSON array")
    if any(row.get("review_status") != "draft" for row in rows):
        raise ValueError("new observations must enter the queue with review_status=draft")
    candidate = {**manifest, "observations": [*manifest.get("observations", []), *rows]}
    errors = validate(candidate)
    if errors:
        raise ValueError("draft observations failed validation: " + "; ".join(errors))
    manifest["observations"] = candidate["observations"]
    for episode in manifest.get("episodes", []):
        episode_rows = [row for row in rows if row.get("episode_id") == episode.get("id")]
        if episode_rows:
            episode["research_processing_status"] = "in_review"
            episode["observation_review_status"] = "drafts_present"
            episode["publication_eligibility"] = "pending_review"
    return len(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    inv = sub.add_parser("inventory", help="discover metadata from the official archive page")
    inv.add_argument("--html", type=Path, help="use a saved official HTML snapshot instead of the network")
    inv.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    inv.add_argument("--reconcile", action="store_true", help="merge into an existing checkpoint without losing review fields")
    inv.add_argument("--overwrite", action="store_true", help="explicitly replace an existing checkpoint without reconciliation")
    val = sub.add_parser("validate", help="validate archive and observation provenance")
    val.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    rep = sub.add_parser("report", help="print archive processing counts")
    rep.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    migrate = sub.add_parser("migrate", help="upgrade a legacy checkpoint to independent status dimensions")
    migrate.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    queue = sub.add_parser("pending", help="list a bounded batch of research episodes")
    queue.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    queue.add_argument("--limit", type=int, default=20)
    queue.add_argument("--status", choices=sorted(REVIEW_STATES))
    sources = sub.add_parser("check-sources", help="check episode page reachability with sequential pacing")
    sources.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    sources.add_argument("--limit", type=int, default=10)
    sources.add_argument("--delay", type=float, default=2.0)
    metadata = sub.add_parser("fetch-metadata", help="extract observable metadata from official episode pages")
    metadata.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    metadata.add_argument("--limit", type=int, default=20)
    metadata.add_argument("--delay", type=float, default=1.0)
    metadata.add_argument("--retry-failed", action="store_true", help="include pages that failed a previous fetch")
    metadata.add_argument("--reverify", action="store_true", help="include previously verified metadata")
    metadata.add_argument("--id", action="append", dest="episode_ids", help="limit re-verification to this stable episode id (repeatable)")
    repair = sub.add_parser("repair-dates", help="clear invalid publication dates and reopen metadata verification")
    repair.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    export = sub.add_parser("export-public", help="deterministically export safe public catalogue and approved observations")
    export.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    export.add_argument("--output", type=Path, default=ROOT / "bhf_web/data/naked_bible_public.json")
    enrich_cmd = sub.add_parser("enrich", help="apply a verified metadata batch in JSON form")
    enrich_cmd.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    enrich_cmd.add_argument("--input", type=Path, required=True)
    review_queue = sub.add_parser("review-queue", help="emit unreviewed observations for human review")
    review_queue.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    drafts = sub.add_parser("add-drafts", help="validate and checkpoint a batch of draft observations")
    drafts.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    drafts.add_argument("--input", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "inventory":
            text = args.html.read_text(encoding="utf-8") if args.html else fetch(ARCHIVE_URL)
            entries = inventory(text)
            if args.manifest.exists() and not args.reconcile and not args.overwrite:
                raise ValueError(f"checkpoint exists; use --reconcile or explicitly authorize replacement with --overwrite: {args.manifest}")
            if args.reconcile and args.manifest.exists():
                payload, counts = merge(load(args.manifest), entries)
                print(json.dumps({"reconciliation": counts}, indent=2))
            else:
                payload = new_manifest(entries)
            if args.html:
                payload["source_snapshot_sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
            save(args.manifest, payload)
            print(json.dumps(report(payload), indent=2))
            return 0
        payload = load(args.manifest)
        if args.command == "migrate":
            payload = migrate_manifest(payload)
            save(args.manifest, payload)
            print(json.dumps({"migrated": True, **report(payload)}, indent=2))
            return 0
        if args.command == "pending":
            print(json.dumps({"count": len(pending(payload, args.limit, args.status)), "episodes": pending(payload, args.limit, args.status)}, indent=2))
            return 0
        if args.command == "check-sources":
            result = check_sources(payload, max(0, args.limit), max(0.0, args.delay))
            save(args.manifest, payload)
            print(json.dumps(result, indent=2))
            return 0
        if args.command == "fetch-metadata":
            result = fetch_episode_metadata(payload, max(0, args.limit), max(0.0, args.delay), retry_failed=args.retry_failed,
                                            reverify=args.reverify, episode_ids=set(args.episode_ids) if args.episode_ids else None)
            save(args.manifest, payload)
            print(json.dumps(result, indent=2))
            return 0
        if args.command == "repair-dates":
            result = repair_invalid_dates(payload)
            save(args.manifest, payload)
            print(json.dumps(result, indent=2))
            return 0
        if args.command == "export-public":
            projection = public_projection(payload)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(projection, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(json.dumps({"output": str(args.output), "episodes": len(projection["episodes"]),
                              "public_observations": len(projection["observations"])}, indent=2))
            return 0
        if args.command == "enrich":
            result = enrich(payload, json.loads(args.input.read_text(encoding="utf-8")))
            save(args.manifest, payload)
            print(json.dumps(result, indent=2))
            return 0
        if args.command == "review-queue":
            rows = [item for item in payload.get("observations", []) if item.get("review_status") in {"draft", "in_review"}]
            print(json.dumps({"count": len(rows), "observations": rows}, indent=2))
            return 0
        if args.command == "add-drafts":
            count = add_drafts(payload, json.loads(args.input.read_text(encoding="utf-8")))
            save(args.manifest, payload)
            print(json.dumps({"drafts_added": count}, indent=2))
            return 0
        if args.command == "validate":
            errors = validate(payload)
            if errors:
                print("\n".join(errors), file=sys.stderr)
                return 1
            print(json.dumps({"valid": True, **report(payload)}, indent=2))
            return 0
        print(json.dumps(report(payload), indent=2))
        return 0
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
