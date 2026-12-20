#!/usr/bin/env python3
"""Development-time inventory and validation helpers for Naked Bible research.

This tool stores archive metadata and human-reviewed synthesis records only.
It never downloads audio/transcript bodies and has no runtime AI dependency.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
from html.parser import HTMLParser
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import sys
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen


ARCHIVE_URL = "https://nakedbiblepodcast.com/episodes/"
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "framework/research/naked_bible/archive.json"
SCHEMA_VERSION = "1.0"
EPISODE_RE = re.compile(r"\bNaked Bible\s+(\d+)\s*:\s*(.+)$", re.I)
UNNUMBERED_RE = re.compile(r"\bNaked Bible\s*:\s*(.+)$", re.I)
ALLOWED_EPISODE_HOSTS = {"nakedbiblepodcast.com", "www.nakedbiblepodcast.com"}
REVIEW_STATES = {"unprocessed", "awaiting_source_material", "awaiting_permission", "in_review", "reviewed", "excluded_non_research"}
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


def finish_entry(entry: dict[str, Any]) -> dict[str, Any]:
    title = entry["title"]
    entry["episode_url"] = entry.get("episode_url")
    entry["id"] = stable_id(entry["episode_url"] or "", title)
    entry.setdefault("duration", None)
    entry["transcript_status"] = "available" if entry.get("transcript_url") else "not_linked"
    entry.update({"processing_status": "unprocessed", "rights_status": "unknown_review_required", "speakers": [],
                  "publication_date": None, "scripture_references": [], "contributors": [], "investigation_status": "present_in_archive"})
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
        entry["transcript_status"] = "available" if entry.get("transcript_url") else "not_linked"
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
        errors.append("schema_version must be 1.0")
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
        if episode.get("processing_status") not in REVIEW_STATES:
            errors.append(f"episode {eid} has invalid processing_status")
        if episode.get("review_status", "unreviewed") == "reviewed" and episode.get("processing_status") != "reviewed":
            errors.append(f"episode {eid} cannot claim review without reviewed processing status")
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
        if record.get("review_status") not in {"draft", "in_review", "reviewed", "rejected"}:
            errors.append(f"observation {rid} has invalid review_status")
        if record.get("review_status") == "reviewed" and not record.get("reviewed_by"):
            errors.append(f"reviewed observation {rid} requires reviewed_by")
        if record.get("evidence_classification") not in {"secondary_source_interpretation", "secondary_source_report_of_evidence", "textual_observation", "historical_context", "literary_observation", "language_observation", "theological_interpretation", "other"}:
            errors.append(f"observation {rid} has invalid evidence_classification")
        if not isinstance(record.get("scripture_relationships"), list) or not record["scripture_relationships"]:
            errors.append(f"observation {rid} requires explicit scripture_relationships")
        else:
            for relation in record["scripture_relationships"]:
                if relation.get("relationship_type") not in RELATIONSHIPS:
                    errors.append(f"observation {rid} has invalid Scripture relationship")
                if not valid_reference(relation.get("reference")):
                    errors.append(f"observation {rid} has invalid or non-normalized Scripture reference")
            if record.get("scripture_relationship_count") != len(record["scripture_relationships"]):
                errors.append(f"observation {rid} scripture_relationship_count does not match relationships")
        if record.get("review_status") == "reviewed" and not record.get("source_locator"):
            errors.append(f"reviewed observation {rid} requires verifiable source_locator")
    return errors


BOOKS = "Genesis;Exodus;Leviticus;Numbers;Deuteronomy;Joshua;Judges;Ruth;1 Samuel;2 Samuel;1 Kings;2 Kings;1 Chronicles;2 Chronicles;Ezra;Nehemiah;Esther;Job;Psalms;Proverbs;Ecclesiastes;Song of Solomon;Isaiah;Jeremiah;Lamentations;Ezekiel;Daniel;Hosea;Joel;Amos;Obadiah;Jonah;Micah;Nahum;Habakkuk;Zephaniah;Haggai;Zechariah;Malachi;Matthew;Mark;Luke;John;Acts;Romans;1 Corinthians;2 Corinthians;Galatians;Ephesians;Philippians;Colossians;1 Thessalonians;2 Thessalonians;1 Timothy;2 Timothy;Titus;Philemon;Hebrews;James;1 Peter;2 Peter;1 John;2 John;3 John;Jude;Revelation".split(";")
BOOK_NAMES = tuple(sorted(BOOKS, key=len, reverse=True))
REFERENCE_RE = re.compile(r"^(.+?)\s+(\d+)(?::(\d+)(?:-(\d+)(?::(\d+))?)?)?$")


def valid_reference(value: Any) -> bool:
    if not isinstance(value, str) or value != value.strip() or "  " in value:
        return False
    match = REFERENCE_RE.fullmatch(value)
    if not match or match.group(1) not in BOOK_NAMES:
        return False
    chapter = int(match.group(2))
    verse_start = int(match.group(3)) if match.group(3) else None
    verse_end = int(match.group(4)) if match.group(4) else None
    return chapter > 0 and (verse_start is None or verse_start > 0) and (verse_end is None or verse_end >= verse_start)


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
        "processing_status": dict(Counter(item.get("processing_status", "unprocessed") for item in episodes)),
        "episodes_awaiting_source_permission_or_review": sum(item.get("processing_status") in {"unprocessed", "awaiting_source_material", "awaiting_permission", "in_review"} for item in episodes),
        "observations": len(observations),
        "draft_or_pending_scripture_relationships": sum(len(item.get("scripture_relationships", [])) for item in draft_records),
        "observations_by_review_status": dict(Counter(item.get("review_status", "draft") for item in observations)),
        "approved_research_observations": sum(item.get("review_status") == "reviewed" for item in observations),
        "scripture_relationships": sum(len(item.get("scripture_relationships", [])) for item in observations),
        "scripture_coverage_by_reference": dict(sorted(refs.items())),
        "scripture_coverage_by_book": dict(sorted(books.items())),
        "scripture_coverage_by_chapter": dict(sorted(chapters.items())),
        "research_classification_distribution": dict(sorted(classifications.items())),
        "unverified_or_missing_publication_citations": sum(not item.get("verification_status") == "verified" for item in publications),
        "processing_failures": sum(bool(item.get("last_error")) for item in episodes),
        "episodes_needing_human_review": sum(item.get("processing_status") in {"in_review", "unprocessed", "awaiting_permission", "awaiting_source_material"} for item in episodes),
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
                "speakers", "contributors", "publication_date", "scripture_references", "rights_status",
                "processing_status", "review_status", "reviewed_by", "reviewed_at", "processing_notes",
                "research_observations", "observations", "attempt_count", "last_error", "last_attempt_at",
                "investigation_status", "investigation_notes"}}
            updated = dict(item)
            updated.update(preserved)
            if current.get("source_record_sha256") != item.get("source_record_sha256"):
                counts["changed"] += 1
            for key in ("processing_status", "review_status", "reviewed_by", "reviewed_at", "processing_notes", "attempt_count", "last_error", "last_attempt_at"):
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
