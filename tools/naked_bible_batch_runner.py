#!/usr/bin/env python3
"""Run resumable, local Codex CLI batches for Naked Bible source inspection.

Workers receive observation IDs and editorial instructions, inspect local
transcript dialogue in read-only Codex sessions, and return a temporary JSON
proposal. This orchestrator validates proposals, refreshes affected automated
grounding, writes the archive atomically, regenerates coverage, and commits a
local Git checkpoint after each successful batch.
"""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import naked_bible_research as nb
from tools import naked_bible_verification as verification
from framework.canonical_library.normalization import normalize_alias
from framework.canonical_library.scripture import parse_scripture_references

DEFAULT_TEXT_DIR = Path.home() / "plaisio-source-cache/text"
DEFAULT_PROMPT_TEMPLATE = ROOT / "tools/prompts/naked_bible_substantive_inspection.md"
DEFAULT_STATE_DIR = Path.home() / ".local/state/plaisio-naked-bible-batch"
DEFAULT_COVERAGE_DIR = ROOT / "docs/narrative-explorer/naked-bible-transcript-audit"
GROUNDING_FIELDS = {
    "speaker", "source_locator", "original_explanation", "interpretive_qualifications",
    "scripture_relationships",
}
EDITABLE_FIELDS = (
    "speaker", "source_locator", "original_explanation", "interpretive_qualifications",
    "evidence_classification", "research_domain", "scripture_relationships",
)
ALLOWED_EVIDENCE = {
    "secondary_source_interpretation", "secondary_source_report_of_evidence",
    "textual_observation", "historical_context", "literary_observation",
    "language_observation", "theological_interpretation", "other",
}
AUTH_OR_LIMIT_RE = re.compile(
    r"authentication|not authenticated|log in|login|\b401\b|\b403\b|"
    r"rate.?limit|usage limit|quota|\b429\b|billing|credits exhausted|limit reached",
    re.IGNORECASE,
)
REFERENCE_SUFFIX_RE = re.compile(
    r"(?:\d+|\d+-\d+|\d+:\d+(?:-\d+(?::\d+)?)?)\Z"
)
REFERENCE_DASHES = str.maketrans({dash: "-" for dash in "‐‑‒–—−"})
EXCEPTION_QUEUE_NAME = "exceptions.json"


class BatchError(RuntimeError):
    """An expected orchestration failure with a concise, safe message."""


class WorkerError(BatchError):
    def __init__(self, message: str, *, stop_retries: bool = False):
        super().__init__(message)
        self.stop_retries = stop_retries


@dataclass(frozen=True)
class ObservationValidationFailure(Exception):
    observation_id: str
    reason: str
    reference: Any = None
    relationship_type: Any = None

    def __str__(self) -> str:
        if self.reference is not None or self.relationship_type is not None:
            return (
                f"observation {self.observation_id}: Scripture relationship "
                f"type={self.relationship_type!r} reference={self.reference!r}: {self.reason}"
            )
        return f"observation {self.observation_id}: {self.reason}"


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def stamp(value: datetime | None = None) -> str:
    return (value or now_utc()).strftime("%Y%m%dT%H%M%SZ")


def load_manifest(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BatchError(f"cannot read archive JSON at {path}: {exc.__class__.__name__}") from exc
    if not isinstance(payload, dict):
        raise BatchError("archive root must be a JSON object")
    errors = nb.validate(payload)
    if errors:
        raise BatchError("archive validation failed: " + "; ".join(errors[:8]))
    return payload


def episode_index(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {episode["id"]: episode for episode in manifest["episodes"]}


def is_pending(record: dict[str, Any]) -> bool:
    state = record.get("editorial_review_state")
    if not isinstance(state, dict):
        return True
    return state.get("substantive_ai_assisted_source_inspection") != "completed"


def pending_observations(
    manifest: dict[str, Any],
    *,
    excluded_ids: set[str] | None = None,
    only_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    episodes = episode_index(manifest)
    excluded_ids = excluded_ids or set()
    rows = [
        row for row in manifest["observations"]
        if is_pending(row)
        and (only_ids is None or row["id"] in only_ids)
        and (row["id"] not in excluded_ids or (only_ids is not None and row["id"] in only_ids))
    ]
    return sorted(
        rows,
        key=lambda row: (
            episodes[row["episode_id"]].get("episode_number") is None,
            episodes[row["episode_id"]].get("episode_number") or 0,
            row["id"],
        ),
    )


def select_batch(
    manifest: dict[str, Any],
    batch_size: int,
    *,
    excluded_ids: set[str] | None = None,
    only_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    return pending_observations(manifest, excluded_ids=excluded_ids, only_ids=only_ids)[:batch_size]


def state_summary(manifest: dict[str, Any]) -> dict[str, int]:
    completed = sum(not is_pending(row) for row in manifest["observations"])
    return {
        "observations": len(manifest["observations"]),
        "completed": completed,
        "pending": len(manifest["observations"]) - completed,
    }


def exception_queue_path(state_dir: Path) -> Path:
    return state_dir / EXCEPTION_QUEUE_NAME


def load_exceptions(state_dir: Path) -> dict[str, dict[str, Any]]:
    path = exception_queue_path(state_dir)
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BatchError(f"cannot read exception queue at {path}: {exc.__class__.__name__}") from exc
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise BatchError("exception queue has an unsupported or malformed schema")
    rows = payload.get("exceptions")
    if not isinstance(rows, dict):
        raise BatchError("exception queue exceptions must be an object")
    for observation_id, row in rows.items():
        if (
            not isinstance(observation_id, str) or not isinstance(row, dict)
            or row.get("observation_id") != observation_id
            or not isinstance(row.get("failure_reason"), str)
        ):
            raise BatchError("exception queue contains a malformed observation entry")
    return rows


def save_exceptions(state_dir: Path, exceptions: dict[str, dict[str, Any]]) -> Path:
    state_dir.mkdir(parents=True, exist_ok=True)
    path = exception_queue_path(state_dir)
    payload = {"schema_version": 1, "exceptions": exceptions}
    fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=state_dir)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory_fd = os.open(state_dir, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if temporary.exists():
            temporary.unlink()
    return path


def normalize_scripture_reference(value: Any) -> str | None:
    """Canonicalize a single unambiguous Scripture reference or reject it."""
    if not isinstance(value, str):
        return None
    text = value.translate(REFERENCE_DASHES).strip()
    text = re.sub(r"\s*([:-])\s*", r"\1", text)
    text = re.sub(r"\s+", " ", text)
    if not text:
        return None

    book_lookup = nb.BOOK_ALIAS_LOOKUP
    book_key = normalize_alias(text)
    if book_key in book_lookup:
        parsed = nb.parse_scripture_reference(text, book_alias_lookup=book_lookup)
        return nb.format_scripture_reference(parsed) if parsed is not None else None

    if " " not in text:
        return None
    book, suffix = text.rsplit(" ", 1)
    if normalize_alias(book) not in book_lookup or not REFERENCE_SUFFIX_RE.fullmatch(suffix):
        return None
    parsed = nb.parse_scripture_reference(f"{book} {suffix}", book_alias_lookup=book_lookup)
    return nb.format_scripture_reference(parsed) if parsed is not None else None


def normalize_scripture_references(value: Any) -> list[str] | None:
    """Normalize one reference or an explicitly semicolon-separated list."""
    if not isinstance(value, str):
        return None
    text = value.translate(REFERENCE_DASHES).strip()
    text = re.sub(r"\s*([:-])\s*", r"\1", text)
    text = re.sub(r"\s+", " ", text)
    if ";" not in text:
        single = normalize_scripture_reference(text)
        return [single] if single is not None else None

    parts = [part.strip() for part in text.split(";")]
    if any(not part for part in parts):
        return None
    canonical_parts: list[str] = []
    current_book: str | None = None
    for part in parts:
        canonical = normalize_scripture_reference(part)
        if canonical is None and current_book is not None and REFERENCE_SUFFIX_RE.fullmatch(part):
            canonical = normalize_scripture_reference(f"{current_book} {part}")
        if canonical is None:
            return None
        parsed = nb.parse_scripture_reference(canonical, book_alias_lookup=nb.BOOK_ALIAS_LOOKUP)
        if parsed is None:
            return None
        current_book = parsed.book
        canonical_parts.append(canonical)

    parsed_parts = parse_scripture_references(text, book_alias_lookup=nb.BOOK_ALIAS_LOOKUP)
    if [nb.format_scripture_reference(item) for item in parsed_parts] != canonical_parts:
        return None
    return canonical_parts


def output_schema() -> dict[str, Any]:
    relationship = {
        "type": "object",
        "additionalProperties": False,
        "required": ["relationship_type", "reference"],
        "properties": {
            "relationship_type": {"type": "string", "enum": sorted(nb.RELATIONSHIPS)},
            "reference": {"type": "string", "minLength": 3},
        },
    }
    common_properties = {
        "speaker": {"type": "string", "minLength": 2},
        "source_locator": {"type": "string", "minLength": 10},
        "original_explanation": {"type": "string", "minLength": 50},
        "interpretive_qualifications": {"type": "array", "items": {"type": "string"}},
        "evidence_classification": {"type": "string", "enum": sorted(ALLOWED_EVIDENCE)},
        "research_domain": {"type": "string", "minLength": 3},
        "scripture_relationships": {
            "type": "array", "minItems": 1, "items": relationship,
        },
        "substantive_inspection_note": {"type": "string", "minLength": 40},
    }
    existing = {
        "type": "object", "additionalProperties": False,
        "required": ["id", *common_properties],
        "properties": {"id": {"type": "string", "minLength": 3}, **common_properties},
    }
    created = {
        "type": "object", "additionalProperties": False,
        "required": ["id", "episode_id", *common_properties],
        "properties": {
            "id": {"type": "string", "minLength": 3},
            "episode_id": {"type": "string", "minLength": 3},
            **common_properties,
        },
    }
    return {
        "type": "object", "additionalProperties": False,
        "required": ["results", "new_observations"],
        "properties": {
            "results": {"type": "array", "items": existing},
            "new_observations": {"type": "array", "items": created},
        },
    }


def render_prompt(
    template: str,
    ids: list[str],
    archive_path: Path,
    text_dir: Path,
) -> str:
    rendered = template.replace("{{observation_ids}}", "\n".join(f"- `{item}`" for item in ids))
    rendered = rendered.replace("{{archive_path}}", str(archive_path))
    rendered = rendered.replace("{{transcript_dir}}", str(text_dir))
    if "{{" in rendered or "}}" in rendered:
        raise BatchError("prompt template contains an unresolved placeholder")
    return rendered


@contextmanager
def exclusive_lock(path: Path) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        try:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise BatchError(f"another batch runner holds the lock at {path}") from exc
        try:
            yield
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


class RunLog:
    def __init__(self, state_dir: Path):
        state_dir.mkdir(parents=True, exist_ok=True)
        self.path = state_dir / f"runner-{stamp()}.log"

    def write(self, message: str) -> None:
        line = f"{now_utc().isoformat(timespec='seconds')} {message}"
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")
            stream.flush()
        print(line, flush=True)


def _terminate_process(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGINT)
        proc.wait(timeout=20)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=5)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()


def invoke_worker(
    codex_command: str,
    prompt: str,
    schema_path: Path,
    result_path: Path,
    *,
    timeout: int,
) -> None:
    command = [
        codex_command, "exec", "--no-subagents", "--ephemeral", "--sandbox", "read-only",
        "--output-schema", str(schema_path), "--output-last-message", str(result_path),
        "-C", str(ROOT), "-",
    ]
    try:
        proc = subprocess.Popen(
            command,
            cwd=ROOT,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
    except OSError as exc:
        raise WorkerError(f"could not start configured Codex CLI ({exc.__class__.__name__})") from exc
    try:
        _, stderr = proc.communicate(prompt, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        _terminate_process(proc)
        raise WorkerError(f"Codex worker timed out after {timeout} seconds") from exc
    except KeyboardInterrupt:
        _terminate_process(proc)
        raise
    if proc.returncode != 0:
        limited = bool(AUTH_OR_LIMIT_RE.search(stderr or ""))
        reason = "authentication or usage limit reported" if limited else f"Codex worker exited with status {proc.returncode}"
        raise WorkerError(reason, stop_retries=limited)
    if not result_path.is_file():
        raise WorkerError("Codex worker exited without writing its JSON result")


def _page_numbers(text: str) -> set[int]:
    return set(verification.cited_page_numbers(text))


def _inspection_note_pages(note: str) -> set[int]:
    """Read only the opening page citation, excluding Bible refs in the note."""
    match = re.match(r"^\s*Inspected\s+([^:]+):", note, re.IGNORECASE)
    return _page_numbers(match.group(1)) if match else set()


def validate_worker_result(
    payload: Any,
    manifest: dict[str, Any],
    assigned: list[dict[str, Any]],
    text_dir: Path,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    by_id, created, failures = validate_worker_result_partial(payload, manifest, assigned, text_dir)
    expected = {row["id"] for row in assigned}
    missing = sorted(
        rid for rid in expected - set(by_id)
        if rid not in failures or failures[rid].reason == "worker omitted the assigned observation"
    )
    if missing:
        raise BatchError(f"worker result is incomplete or out of scope (missing={missing}, extra=[])")
    if failures:
        raise BatchError(str(next(iter(failures.values()))))
    if set(by_id) != expected:
        extra = sorted(set(by_id) - expected)
        raise BatchError(f"worker result is incomplete or out of scope (missing=[], extra={extra})")
    return by_id, created


def validate_worker_result_partial(
    payload: Any,
    manifest: dict[str, Any],
    assigned: list[dict[str, Any]],
    text_dir: Path,
    *,
    reserved_notes: set[str] | None = None,
    reserved_new_ids: set[str] | None = None,
) -> tuple[
    dict[str, dict[str, Any]], list[dict[str, Any]], dict[str, ObservationValidationFailure]
]:
    """Validate each worker observation independently and retain valid rows."""
    if not isinstance(payload, dict) or set(payload) != {"results", "new_observations"}:
        raise BatchError("worker JSON must contain exactly results and new_observations")
    rows, created = payload["results"], payload["new_observations"]
    if not isinstance(rows, list) or not isinstance(created, list):
        raise BatchError("worker results and new_observations must be arrays")
    expected = {row["id"] for row in assigned}
    by_id: dict[str, dict[str, Any]] = {}
    failures: dict[str, ObservationValidationFailure] = {}
    old_ids = {row["id"] for row in manifest["observations"]}
    assigned_episodes = {row["episode_id"] for row in assigned}
    used_notes = set(reserved_notes or ())
    reserved_new_ids = set(reserved_new_ids or ())
    episodes = episode_index(manifest)
    assigned_by_id = {row["id"]: row for row in assigned}

    def reject(row_id: str, reason: str, *, reference: Any = None, relationship_type: Any = None) -> None:
        raise ObservationValidationFailure(row_id, reason, reference, relationship_type)

    def validate_row(row: Any, *, is_new: bool) -> str:
        if not isinstance(row, dict):
            raise BatchError("worker returned a non-object observation without an identifiable ID")
        row_id = row.get("id") if isinstance(row.get("id"), str) else "<missing-id>"
        required = {"id", *EDITABLE_FIELDS, "substantive_inspection_note"}
        if is_new:
            required.add("episode_id")
        if set(row) != required:
            reject(row_id, "worker row has missing or extra fields")
        if not isinstance(row["id"], str) or not row["id"].strip():
            reject(row_id, "worker row has an empty observation ID")
        row_id = row["id"]
        if is_new and (
            not isinstance(row["episode_id"], str) or row["episode_id"] not in assigned_episodes
        ):
            reject(row_id, "new observation is outside the assigned episodes")
        if (
            not isinstance(row["evidence_classification"], str)
            or row["evidence_classification"] not in ALLOWED_EVIDENCE
        ):
            reject(row_id, "invalid evidence classification")
        for key in (
            "speaker", "source_locator", "original_explanation", "research_domain",
            "substantive_inspection_note",
        ):
            if not isinstance(row[key], str) or not row[key].strip():
                reject(row_id, f"empty {key}")
        if not isinstance(row["interpretive_qualifications"], list) or not all(
            isinstance(item, str) and item.strip() for item in row["interpretive_qualifications"]
        ):
            reject(row_id, "invalid interpretive qualifications")
        if not isinstance(row["scripture_relationships"], list) or not row["scripture_relationships"]:
            reject(row_id, "needs at least one Scripture relationship")
        normalized_relationships: list[dict[str, str]] = []
        for relationship in row["scripture_relationships"]:
            if not isinstance(relationship, dict) or set(relationship) != {"relationship_type", "reference"}:
                raw_reference = relationship.get("reference") if isinstance(relationship, dict) else repr(relationship)
                relation_type = relationship.get("relationship_type") if isinstance(relationship, dict) else None
                reject(row_id, "malformed Scripture relationship object", reference=raw_reference,
                       relationship_type=relation_type)
            raw_reference = relationship["reference"]
            relation_type = relationship["relationship_type"]
            canonical_references = normalize_scripture_references(raw_reference)
            if canonical_references is None or not all(nb.valid_reference(item) for item in canonical_references):
                reject(
                    row_id,
                    "reference is invalid or ambiguous under supported Scripture syntax",
                    reference=raw_reference,
                    relationship_type=relation_type,
                )
            if not isinstance(relation_type, str) or relation_type not in nb.RELATIONSHIPS:
                reject(
                    row_id,
                    "relationship type is not supported",
                    reference=raw_reference,
                    relationship_type=relation_type,
                )
            normalized_relationships.extend(
                {"relationship_type": relation_type, "reference": reference}
                for reference in canonical_references
            )
        row["scripture_relationships"] = normalized_relationships
        if not row["source_locator"].casefold().startswith("official transcript,"):
            reject(row_id, "locator must identify the official transcript")
        pages = _page_numbers(row["source_locator"])
        noted_pages = _inspection_note_pages(row["substantive_inspection_note"])
        if not pages or not noted_pages or not noted_pages.issubset(pages):
            reject(row_id, "needs matching precise page citations in its locator and note")
        if len(row["substantive_inspection_note"].strip()) < 45:
            reject(row_id, "has a generic or incomplete inspection note")
        note_key = re.sub(r"\s+", " ", row["substantive_inspection_note"].strip().casefold())
        if note_key in used_notes:
            reject(row_id, "worker reused the same inspection note for multiple observations")
        used_notes.add(note_key)
        episode_id = row["episode_id"] if is_new else assigned_by_id[row_id]["episode_id"]
        episode = episodes.get(episode_id)
        if episode is None:
            reject(row_id, "observation refers to an unknown episode")
        episode_number = episode.get("episode_number")
        if is_new and isinstance(episode_number, int):
            expected_prefix = f"nbp{episode_number:03d}-"
            if not row_id.startswith(expected_prefix):
                reject(row_id, f"new observation ID must identify source episode {episode_number}")
        transcript = verification.transcript_pages(episode, text_dir)
        if transcript is None:
            reject(row_id, "local transcript is missing")
        if max(pages) > len(transcript):
            reject(row_id, "cites a page beyond the local transcript")
        return note_key

    rows_by_id: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise BatchError("worker returned a result without an identifiable observation ID")
        rid = row["id"]
        if rid not in expected:
            raise BatchError(f"worker returned unassigned observation {rid}")
        rows_by_id.setdefault(rid, []).append(row)
    for rid, assigned_row in assigned_by_id.items():
        candidates = rows_by_id.get(rid, [])
        if not candidates:
            failures[rid] = ObservationValidationFailure(rid, "worker omitted the assigned observation")
            continue
        if len(candidates) != 1:
            failures[rid] = ObservationValidationFailure(rid, "worker returned the observation more than once")
            continue
        try:
            validate_row(candidates[0], is_new=False)
        except ObservationValidationFailure as failure:
            failures[rid] = failure
        else:
            by_id[rid] = candidates[0]

    created_counts = Counter(
        row["id"] for row in created if isinstance(row, dict) and isinstance(row.get("id"), str)
    )
    new_ids: set[str] = set()
    for row in created:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise BatchError("worker returned a new observation without an identifiable ID")
        rid = row["id"]
        if created_counts[rid] > 1 or rid in old_ids or rid in new_ids or rid in expected or rid in reserved_new_ids:
            failures[rid] = ObservationValidationFailure(rid, "new observation ID is not unique")
            continue
        try:
            validate_row(row, is_new=True)
        except ObservationValidationFailure as failure:
            failures[rid] = failure
            continue
        new_ids.add(rid)
    accepted_created = [row for row in created if row.get("id") in new_ids]
    return by_id, accepted_created, failures


def _new_observation(row: dict[str, Any], episode: dict[str, Any]) -> dict[str, Any]:
    record = {key: row[key] for key in EDITABLE_FIELDS}
    record.update({
        "id": row["id"],
        "episode_id": row["episode_id"],
        "official_source_url": episode["episode_url"],
        "scripture_relationship_count": len(row["scripture_relationships"]),
        "review_status": "draft",
        "editorial_review_state": {
            "automated_text_matching": "completed",
            "human_editorial_approval": "not_reviewed",
            "publication_eligibility_review": "not_changed",
        },
        "editorial_disposition": {
            "status": "retained_draft_pending_human_editorial_approval",
            "reason": "AI-assisted dialogue inspection recorded; human approval remains pending.",
        },
        "refinement_status": "revised_source_grounded",
        "refinement_notes": row["substantive_inspection_note"],
    })
    return record


def apply_worker_result(
    manifest: dict[str, Any],
    assigned: list[dict[str, Any]],
    by_id: dict[str, dict[str, Any]],
    created_rows: list[dict[str, Any]],
) -> tuple[list[str], list[str]]:
    episodes = episode_index(manifest)
    records = {row["id"]: row for row in manifest["observations"]}
    stale_ids: list[str] = []
    created_ids: list[str] = []
    original_ids = set(records)
    controls_before = {
        rid: (row.get("review_status"), row.get("publication_status"),
              json.dumps(row.get("editorial_review_state", {}).get("human_editorial_approval"), sort_keys=True))
        for rid, row in records.items()
    }
    episode_controls_before = {
        eid: (episode.get("publication_eligibility"), episode.get("transcript_redistribution_rights"))
        for eid, episode in episodes.items()
    }

    for assigned_row in assigned:
        rid = assigned_row["id"]
        record = records[rid]
        if record.get("review_status") != "draft":
            raise BatchError(f"assigned observation {rid} is not a draft")
        proposal = by_id[rid]
        grounding_changed = any(record.get(field) != proposal[field] for field in GROUNDING_FIELDS)
        if record.get("speaker") != proposal["speaker"] and not record.get("speaker_review_before"):
            record["speaker_review_before"] = record.get("speaker")
        for field in EDITABLE_FIELDS:
            record[field] = proposal[field]
        record["scripture_relationship_count"] = len(proposal["scripture_relationships"])
        record["refinement_status"] = "revised_source_grounded"
        record["refinement_notes"] = proposal["substantive_inspection_note"]
        state = record.setdefault("editorial_review_state", {})
        if not isinstance(state, dict):
            raise BatchError(f"observation {rid} has malformed editorial review state")
        state["substantive_ai_assisted_source_inspection"] = "completed"
        state["substantive_inspection_note"] = proposal["substantive_inspection_note"]
        state.setdefault("automated_text_matching", "completed")
        state.setdefault("human_editorial_approval", "not_reviewed")
        state.setdefault("publication_eligibility_review", "not_changed")
        record["editorial_disposition"] = {
            "status": "retained_draft_pending_human_editorial_approval",
            "reason": "AI-assisted dialogue inspection recorded; human approval remains pending.",
        }
        if grounding_changed:
            stale_ids.append(rid)

    for proposal in created_rows:
        episode = episodes[proposal["episode_id"]]
        record = _new_observation(proposal, episode)
        record["editorial_review_state"]["substantive_ai_assisted_source_inspection"] = "completed"
        record["editorial_review_state"]["substantive_inspection_note"] = proposal["substantive_inspection_note"]
        manifest["observations"].append(record)
        created_ids.append(record["id"])
        stale_ids.append(record["id"])

    if not set(records).issubset({row["id"] for row in manifest["observations"]}):
        raise BatchError("existing observation IDs changed during consolidation")
    for row in manifest["observations"]:
        if row["id"] in original_ids:
            previous = controls_before[row["id"]]
            current = (row.get("review_status"), row.get("publication_status"),
                       json.dumps(row.get("editorial_review_state", {}).get("human_editorial_approval"), sort_keys=True))
            if current != previous:
                raise BatchError(f"consolidation changed approval or publication controls for {row['id']}")
    for eid, episode in episodes.items():
        if (episode.get("publication_eligibility"), episode.get("transcript_redistribution_rights")) != episode_controls_before[eid]:
            raise BatchError(f"consolidation changed publication or reuse rights for episode {eid}")
    return sorted(set(stale_ids)), created_ids


def refresh_grounding(manifest: dict[str, Any], ids: list[str], text_dir: Path) -> None:
    episodes = episode_index(manifest)
    records = {row["id"]: row for row in manifest["observations"]}
    meta = manifest.setdefault("research_grounding_verification", {
        "started_at": now_utc().date().isoformat(),
        "scope": "Automated source-grounding verification of draft observations against locally extracted transcripts.",
        "source_authority": str(text_dir),
        "method": "Automated transcript-page and Scripture-relationship checks after editorial correction.",
        "batch_checkpoints": [],
        "status_counts": {},
        "human_reviewed": 0,
        "publication_eligible": 0,
    })
    for rid in ids:
        record = records[rid]
        previous = record.pop("automated_grounding", None)
        if previous is not None:
            record.setdefault("automated_grounding_history", []).append(previous)
        record["automated_grounding"] = verification.verify_observation(record, episodes[record["episode_id"]], text_dir)
    meta["status_counts"] = dict(Counter(
        row.get("automated_grounding", {}).get("status", "pending")
        for row in manifest["observations"]
    ))
    meta["processed_observations"] = sum("automated_grounding" in row for row in manifest["observations"])
    meta["remaining_observations"] = sum("automated_grounding" not in row for row in manifest["observations"])
    meta["updated_at"] = now_utc().date().isoformat()


def append_inspection_checkpoint(
    manifest: dict[str, Any], batch_number: int, inspected_ids: list[str], created_ids: list[str]
) -> None:
    meta = manifest.setdefault("substantive_source_inspection", {
        "started_at": now_utc().date().isoformat(),
        "scope": "Substantive AI-assisted inspection of cited transcript dialogue for draft observations.",
        "method": "Page-level dialogue reading, editorial review and correction; human approval and publication eligibility unchanged.",
        "batch_checkpoints": [],
    })
    meta.setdefault("batch_checkpoints", []).append({
        "batch": batch_number,
        "label": f"Autonomous dialogue inspection batch {batch_number}",
        "inspected_ids": inspected_ids + created_ids,
        "created_ids": created_ids,
        "updated_at": now_utc().date().isoformat(),
    })
    meta["completed_count"] = sum(
        row.get("editorial_review_state", {}).get("substantive_ai_assisted_source_inspection") == "completed"
        for row in manifest["observations"]
    )
    meta["remaining_pending_count"] = sum(is_pending(row) for row in manifest["observations"])
    meta["updated_at"] = now_utc().date().isoformat()


def atomic_archive_write(path: Path, payload: dict[str, Any], state_dir: Path, batch_number: int) -> Path:
    state_dir.mkdir(parents=True, exist_ok=True)
    recovery = state_dir / f"archive-before-batch-{batch_number:04d}.json"
    if path.exists():
        recovery_temp = recovery.with_suffix(".json.tmp")
        shutil.copyfile(path, recovery_temp)
        os.replace(recovery_temp, recovery)
    fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if temporary.exists():
            temporary.unlink()
    return recovery


def checkpoint_targets(coverage_dir: Path) -> list[str]:
    targets = [
        "framework/research/naked_bible/archive.json",
        *[str(path.relative_to(ROOT)) for path in sorted(coverage_dir.glob("draft-coverage-*.csv"))],
        str((coverage_dir / "coverage-status.csv").relative_to(ROOT)),
    ]
    return targets


def validate_staged_paths(staged: list[str], allowed: set[str]) -> None:
    unrelated = set(staged) - allowed
    if unrelated:
        raise BatchError("refusing to checkpoint unrelated staged paths: " + ", ".join(sorted(unrelated)))


def git_checkpoint(message: str, coverage_dir: Path, log: RunLog) -> str:
    targets = checkpoint_targets(coverage_dir)
    subprocess.run(["git", "add", "--", *targets], cwd=ROOT, check=True, capture_output=True, text=True)
    staged = subprocess.run(
        ["git", "diff", "--cached", "--name-only"], cwd=ROOT, check=True,
        capture_output=True, text=True,
    ).stdout.splitlines()
    validate_staged_paths(staged, set(targets))
    diff_check = subprocess.run(["git", "diff", "--cached", "--check"], cwd=ROOT, capture_output=True, text=True)
    if diff_check.returncode:
        raise BatchError("Git checkpoint contains whitespace errors")
    changed = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode != 0
    if not changed:
        return "no file changes"
    result = subprocess.run(
        ["git", "commit", "-m", message], cwd=ROOT, capture_output=True, text=True,
    )
    if result.returncode:
        raise BatchError("Git checkpoint commit failed; archive and coverage changes remain local")
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, check=True,
        capture_output=True, text=True,
    ).stdout.strip()
    log.write(f"checkpoint commit={commit}")
    return commit


def require_checkpoint_only_index(coverage_dir: Path) -> None:
    staged = subprocess.run(
        ["git", "diff", "--cached", "--name-only"], cwd=ROOT,
        check=True, capture_output=True, text=True,
    ).stdout.splitlines()
    validate_staged_paths(staged, set(checkpoint_targets(coverage_dir)))


def _read_result(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BatchError(f"worker JSON result is malformed ({exc.__class__.__name__})") from exc


def _log_validation_failure(log: RunLog, failure: ObservationValidationFailure) -> None:
    if failure.reference is not None or failure.relationship_type is not None:
        log.write(
            "observation validation rejected "
            f"id={failure.observation_id} relationship_type={failure.relationship_type!r} "
            f"reference={failure.reference!r} reason={failure.reason}"
        )
    else:
        log.write(f"observation validation rejected id={failure.observation_id} reason={failure.reason}")


def _prompt_for_isolated_retry(prompt: str, assigned_ids: set[str], observation_id: str) -> str:
    lines = prompt.splitlines()
    selected: list[str] = []
    inserted = False
    for line in lines:
        match = re.match(r"^\s*-\s+`([^`]+)`\s*$", line)
        if match and match.group(1) in assigned_ids:
            if not inserted:
                selected.append(f"- `{observation_id}`")
                inserted = True
        else:
            selected.append(line)
    if not inserted:
        raise BatchError("cannot isolate a retry because the prompt assignment list was not found")
    return "\n".join(selected) + (
        "\n\nThis is an isolated retry for the single assigned observation above. "
        "Return no new observations; set new_observations to an empty array.\n"
    )


def _worker_result_with_retries(
    *,
    codex_command: str,
    prompt: str,
    schema_path: Path,
    job_dir: Path,
    manifest: dict[str, Any],
    assigned: list[dict[str, Any]],
    text_dir: Path,
    retries: int,
    timeout: int,
    log: RunLog,
) -> tuple[
    dict[str, dict[str, Any]], list[dict[str, Any]],
    dict[str, ObservationValidationFailure], BatchError | None,
]:
    if not assigned:
        return {}, [], {}, None
    result_path = job_dir / "worker-result-attempt-1.json"
    log.write(f"worker attempt=1 assigned={len(assigned)}")
    invoke_worker(codex_command, prompt, schema_path, result_path, timeout=timeout)
    by_id, created, failures = validate_worker_result_partial(
        _read_result(result_path), manifest, assigned, text_dir,
    )
    for failure in failures.values():
        _log_validation_failure(log, failure)

    reserved_notes = {
        re.sub(r"\s+", " ", row["substantive_inspection_note"].strip().casefold())
        for row in [*by_id.values(), *created]
    }
    reserved_new_ids = {row["id"] for row in created}
    assigned_by_id = {row["id"]: row for row in assigned}
    assigned_ids = set(assigned_by_id)
    terminal_error: BatchError | None = None
    for retry_number in range(1, retries + 1):
        pending_ids = [rid for rid in assigned_by_id if rid in failures]
        if not pending_ids:
            break
        for rid in pending_ids:
            previous_failure = failures[rid]
            result_path = job_dir / f"worker-result-attempt-{retry_number + 1}-{rid}.json"
            log.write(f"worker attempt={retry_number + 1} assigned=1 observation={rid}")
            attempt_prompt = _prompt_for_isolated_retry(prompt, assigned_ids, rid)
            attempt_prompt += f"Previous validation reason: {previous_failure}\n"
            try:
                invoke_worker(codex_command, attempt_prompt, schema_path, result_path, timeout=timeout)
                retry_by_id, retry_created, retry_failures = validate_worker_result_partial(
                    _read_result(result_path), manifest, [assigned_by_id[rid]], text_dir,
                    reserved_notes=reserved_notes,
                    reserved_new_ids=reserved_new_ids,
                )
            except BatchError as exc:
                terminal_error = exc
                log.write(f"isolated retry stopped safely observation={rid} reason={exc}")
                break
            for failure in retry_failures.values():
                _log_validation_failure(log, failure)
            if rid in retry_by_id:
                by_id[rid] = retry_by_id[rid]
                failures.pop(rid, None)
                note = retry_by_id[rid]["substantive_inspection_note"]
                reserved_notes.add(re.sub(r"\s+", " ", note.strip().casefold()))
                created.extend(retry_created)
                reserved_new_ids.update(row["id"] for row in retry_created)
            else:
                failures[rid] = retry_failures.get(
                    rid, ObservationValidationFailure(rid, "worker omitted the assigned observation"),
                )
        if terminal_error is not None:
            break

    return (
        by_id,
        created,
        {rid: failures[rid] for rid in assigned_by_id if rid in failures},
        terminal_error,
    )


def run_batches(args: argparse.Namespace) -> int:
    state_dir: Path = args.state_dir
    try:
        log = RunLog(state_dir)
    except OSError as exc:
        print(
            "stopped safely before starting: runner state is unavailable "
            f"({exc.__class__.__name__})",
            file=sys.stderr,
        )
        return 1
    lock_path = state_dir / "runner.lock"
    archive_path: Path = args.manifest
    text_dir: Path = args.text_dir
    template_path: Path = args.prompt_template
    coverage_dir: Path = args.coverage_dir
    try:
        with exclusive_lock(lock_path):
            log.write(
                f"run started archive={archive_path} batch_size={args.batch_size} "
                f"max_batches={args.max_batches or 'unlimited'}"
            )
            if not args.dry_run:
                require_checkpoint_only_index(coverage_dir)
            processed_batches = 0
            while True:
                manifest = load_manifest(archive_path)
                exceptions = load_exceptions(state_dir)
                all_pending = pending_observations(manifest)
                pending_ids = {row["id"] for row in all_pending}
                stale_exception_ids = set(exceptions) - pending_ids
                if stale_exception_ids:
                    for observation_id in stale_exception_ids:
                        exceptions.pop(observation_id, None)
                    save_exceptions(state_dir, exceptions)
                only_ids = getattr(args, "only_ids", None)
                pending = pending_observations(
                    manifest,
                    excluded_ids=set(exceptions),
                    only_ids=only_ids,
                )
                summary = state_summary(manifest)
                log.write(
                    f"progress completed={summary['completed']} pending={summary['pending']} "
                    f"quarantined={len(exceptions)} total={summary['observations']}"
                )
                if not pending:
                    if all_pending:
                        log.write(
                            "only quarantined observations remain "
                            f"count={len(set(row['id'] for row in all_pending) & set(exceptions))}"
                        )
                        return 0
                    if not args.dry_run:
                        verification.regenerate_coverage(manifest, coverage_dir)
                        git_checkpoint("Refresh Naked Bible inspection coverage", coverage_dir, log)
                    log.write("all pending substantive inspections are complete")
                    return 0
                assigned = pending[:args.batch_size]
                ids = [row["id"] for row in assigned]
                eps = episode_index(manifest)
                episode_range = ",".join(str(eps[row["episode_id"]].get("episode_number")) for row in assigned)
                log.write(f"next batch observations={len(assigned)} episodes={episode_range} ids={','.join(ids)}")
                if args.dry_run:
                    return 0
                if args.max_batches and processed_batches >= args.max_batches:
                    log.write("maximum batch count reached; rerun the same command to resume")
                    return 0
                if not text_dir.is_dir():
                    raise BatchError(f"local transcript directory is missing: {text_dir}")
                if not template_path.is_file():
                    raise BatchError(f"prompt template is missing: {template_path}")
                original_completed = summary["completed"]
                with tempfile.TemporaryDirectory(prefix="plaisio-nb-batch-", dir=state_dir) as temp:
                    job_dir = Path(temp)
                    schema_path = job_dir / "result-schema.json"
                    schema_path.write_text(
                        json.dumps(output_schema(), ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8",
                    )
                    prompt = render_prompt(template_path.read_text(encoding="utf-8"), ids, archive_path, text_dir)
                    by_id, created, failures, terminal_error = _worker_result_with_retries(
                        codex_command=args.codex_command,
                        prompt=prompt,
                        schema_path=schema_path,
                        job_dir=job_dir,
                        manifest=manifest,
                        assigned=assigned,
                        text_dir=text_dir,
                        retries=args.max_retries,
                        timeout=args.worker_timeout,
                        log=log,
                    )
                    assigned_successfully = [row for row in assigned if row["id"] in by_id]
                    if terminal_error is None:
                        for failed_id, failure in failures.items():
                            prior = exceptions.get(failed_id, {})
                            # Existing observations are the only quarantined work items.
                            source_row = next(row for row in assigned if row["id"] == failed_id)
                            exceptions[failed_id] = {
                                "observation_id": failed_id,
                                "episode_id": source_row["episode_id"],
                                "failure_reason": str(failure),
                                "relationship_type": failure.relationship_type,
                                "reference": failure.reference,
                                "attempts": int(prior.get("attempts", 0)) + args.max_retries + 1,
                                "first_failed_at": prior.get(
                                    "first_failed_at", now_utc().isoformat(timespec="seconds"),
                                ),
                                "updated_at": now_utc().isoformat(timespec="seconds"),
                            }
                    for successful_id in by_id:
                        exceptions.pop(successful_id, None)
                    if not assigned_successfully and not created:
                        if terminal_error is not None:
                            raise BatchError(f"worker stopped safely during isolated retry: {terminal_error}")
                        save_exceptions(state_dir, exceptions)
                        log.write(f"batch accepted inspected=0 created=0 quarantined={len(failures)}; continuing")
                        continue
                    batch_meta = manifest.get("substantive_source_inspection", {})
                    batch_number = len(batch_meta.get("batch_checkpoints", [])) + 1
                    stale_ids, created_ids = apply_worker_result(manifest, assigned_successfully, by_id, created)
                    refresh_grounding(manifest, stale_ids, text_dir)
                    append_inspection_checkpoint(manifest, batch_number, list(by_id), created_ids)
                    errors = nb.validate(manifest)
                    if errors:
                        raise BatchError("consolidated archive failed validation: " + "; ".join(errors[:8]))
                    if state_summary(manifest)["completed"] <= original_completed:
                        raise BatchError("batch made no substantive inspection progress")
                    previous_public = nb.public_projection(load_manifest(archive_path))
                    next_public = nb.public_projection(manifest)
                    if previous_public != next_public:
                        raise BatchError("draft inspection changed the public archive projection")
                    recovery = atomic_archive_write(archive_path, manifest, state_dir, batch_number)
                    verification.regenerate_coverage(manifest, coverage_dir)
                    written = load_manifest(archive_path)
                    if nb.public_projection(written) != previous_public:
                        raise BatchError("written archive changed the public projection")
                    save_exceptions(state_dir, exceptions)
                    checkpoint = git_checkpoint(
                        f"Inspect Naked Bible research batch {batch_number}", coverage_dir, log,
                    )
                    processed_batches += 1
                    after = state_summary(written)
                    log.write(
                        f"batch accepted inspected={len(by_id)} created={len(created_ids)} "
                        f"quarantined={len(failures)} exception_queue={len(exceptions)} "
                        f"grounding_refreshed={len(stale_ids)} completed={after['completed']} "
                        f"pending={after['pending']} recovery={recovery.name} git={checkpoint}"
                    )
                    if terminal_error is not None:
                        raise BatchError(
                            f"worker stopped safely after checkpointing valid observations: {terminal_error}"
                        )
                if args.max_batches and processed_batches >= args.max_batches:
                    log.write("maximum batch count reached; rerun the same command to resume")
                    return 0
    except KeyboardInterrupt:
        log.write("interrupted gracefully; completed archive checkpoints are resumable")
        return 130
    except BatchError as exc:
        log.write(f"stopped safely: {exc}")
        return 1
    except (OSError, subprocess.SubprocessError) as exc:
        log.write(f"stopped safely after infrastructure failure: {exc.__class__.__name__}")
        return 1


def _add_run_arguments(command: argparse.ArgumentParser, *, retry: bool = False) -> None:
    command.add_argument("--manifest", type=Path, default=nb.DEFAULT_MANIFEST)
    command.add_argument("--text-dir", type=Path, default=DEFAULT_TEXT_DIR)
    command.add_argument("--prompt-template", type=Path, default=DEFAULT_PROMPT_TEMPLATE)
    command.add_argument("--coverage-dir", type=Path, default=DEFAULT_COVERAGE_DIR)
    command.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    command.add_argument("--codex-command", default="codex", help="existing authenticated Codex CLI executable")
    command.add_argument("--batch-size", type=int, default=1 if retry else 15)
    command.add_argument("--max-batches", type=int, default=1 if retry else 0,
                         help="0 means continue until no pending records remain")
    command.add_argument("--max-retries", type=int, default=2,
                         help="additional fresh worker invocations after a failed attempt")
    command.add_argument("--worker-timeout", type=int, default=1800,
                         help="maximum seconds per worker invocation")
    command.add_argument("--dry-run", action="store_true",
                         help="report the next batch without invoking Codex or writing")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="process pending observations, checkpointing every batch")
    _add_run_arguments(run)
    run.set_defaults(only_ids=None)
    status = sub.add_parser("status", help="show archive progress and the newest local log")
    status.add_argument("--manifest", type=Path, default=nb.DEFAULT_MANIFEST)
    status.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    exceptions = sub.add_parser("exceptions", help="list persistently quarantined observations")
    exceptions.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    retry = sub.add_parser("retry", help="explicitly retry one quarantined observation in isolation")
    _add_run_arguments(retry, retry=True)
    retry.add_argument("--id", required=True, help="observation ID from the exception queue")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "status":
        try:
            manifest = load_manifest(args.manifest)
            exceptions = load_exceptions(args.state_dir)
            pending = pending_observations(manifest, excluded_ids=set(exceptions))
        except BatchError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        summary = state_summary(manifest)
        first = pending[0] if pending else None
        episodes = episode_index(manifest)
        latest_log = max(args.state_dir.glob("runner-*.log"), default=None, key=lambda path: path.stat().st_mtime) if args.state_dir.exists() else None
        print(json.dumps({
            **summary,
            "exception_count": len(exceptions),
            "next_id": first["id"] if first else None,
            "next_episode": episodes[first["episode_id"]].get("episode_number") if first else None,
            "latest_log": str(latest_log) if latest_log else None,
        }, indent=2))
        return 0
    if args.command == "exceptions":
        try:
            exceptions = load_exceptions(args.state_dir)
        except BatchError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(json.dumps({"count": len(exceptions), "exceptions": exceptions}, indent=2, ensure_ascii=False))
        return 0
    if args.command == "retry":
        try:
            manifest = load_manifest(args.manifest)
            exceptions = load_exceptions(args.state_dir)
        except BatchError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        if args.id not in exceptions:
            print(f"error: observation {args.id} is not in the exception queue", file=sys.stderr)
            return 1
        if not any(row["id"] == args.id and is_pending(row) for row in manifest["observations"]):
            print(f"error: observation {args.id} is no longer pending", file=sys.stderr)
            return 1
        args.only_ids = {args.id}
    if args.batch_size < 1 or args.max_batches < 0 or args.max_retries < 0 or args.worker_timeout < 1:
        parser.error("batch size and timeout must be positive; batch/retry limits cannot be negative")
    return run_batches(args)


if __name__ == "__main__":
    raise SystemExit(main())
