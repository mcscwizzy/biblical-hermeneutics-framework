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


class BatchError(RuntimeError):
    """An expected orchestration failure with a concise, safe message."""


class WorkerError(BatchError):
    def __init__(self, message: str, *, stop_retries: bool = False):
        super().__init__(message)
        self.stop_retries = stop_retries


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


def pending_observations(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    episodes = episode_index(manifest)
    rows = [row for row in manifest["observations"] if is_pending(row)]
    return sorted(
        rows,
        key=lambda row: (
            episodes[row["episode_id"]].get("episode_number") is None,
            episodes[row["episode_id"]].get("episode_number") or 0,
            row["id"],
        ),
    )


def select_batch(manifest: dict[str, Any], batch_size: int) -> list[dict[str, Any]]:
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    return pending_observations(manifest)[:batch_size]


def state_summary(manifest: dict[str, Any]) -> dict[str, int]:
    completed = sum(not is_pending(row) for row in manifest["observations"])
    return {
        "observations": len(manifest["observations"]),
        "completed": completed,
        "pending": len(manifest["observations"]) - completed,
    }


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
    if not isinstance(payload, dict) or set(payload) != {"results", "new_observations"}:
        raise BatchError("worker JSON must contain exactly results and new_observations")
    rows, created = payload["results"], payload["new_observations"]
    if not isinstance(rows, list) or not isinstance(created, list):
        raise BatchError("worker results and new_observations must be arrays")
    expected = {row["id"] for row in assigned}
    by_id: dict[str, dict[str, Any]] = {}
    old_ids = {row["id"] for row in manifest["observations"]}
    assigned_episodes = {row["episode_id"] for row in assigned}
    used_notes: set[str] = set()
    episodes = episode_index(manifest)

    def validate_row(row: Any, *, is_new: bool) -> None:
        if not isinstance(row, dict):
            raise BatchError("worker returned a non-object observation")
        required = {"id", *EDITABLE_FIELDS, "substantive_inspection_note"}
        if is_new:
            required.add("episode_id")
        if set(row) != required:
            raise BatchError(f"worker row {row.get('id', '<unknown>')} has missing or extra fields")
        if not isinstance(row["id"], str) or not row["id"].strip():
            raise BatchError("worker row has an empty observation ID")
        if is_new and row["episode_id"] not in assigned_episodes:
            raise BatchError(f"new observation {row['id']} is outside the assigned episodes")
        if row["evidence_classification"] not in ALLOWED_EVIDENCE:
            raise BatchError(f"observation {row['id']} has an invalid evidence classification")
        for key in ("speaker", "source_locator", "original_explanation", "research_domain", "substantive_inspection_note"):
            if not isinstance(row[key], str) or not row[key].strip():
                raise BatchError(f"observation {row['id']} has an empty {key}")
        if not isinstance(row["interpretive_qualifications"], list) or not all(
            isinstance(item, str) and item.strip() for item in row["interpretive_qualifications"]
        ):
            raise BatchError(f"observation {row['id']} has invalid interpretive qualifications")
        if not isinstance(row["scripture_relationships"], list) or not row["scripture_relationships"]:
            raise BatchError(f"observation {row['id']} needs at least one Scripture relationship")
        for relationship in row["scripture_relationships"]:
            if not isinstance(relationship, dict) or set(relationship) != {"relationship_type", "reference"}:
                raise BatchError(f"observation {row['id']} has a malformed Scripture relationship")
            if relationship["relationship_type"] not in nb.RELATIONSHIPS or not nb.valid_reference(relationship["reference"]):
                raise BatchError(f"observation {row['id']} has an invalid or non-normalized Scripture relationship")
        if not row["source_locator"].casefold().startswith("official transcript,"):
            raise BatchError(f"observation {row['id']} locator must identify the official transcript")
        pages = _page_numbers(row["source_locator"])
        noted_pages = _inspection_note_pages(row["substantive_inspection_note"])
        if not pages or not noted_pages or not noted_pages.issubset(pages):
            raise BatchError(f"observation {row['id']} needs matching precise page citations in its locator and note")
        if len(row["substantive_inspection_note"].strip()) < 45:
            raise BatchError(f"observation {row['id']} has a generic or incomplete inspection note")
        note_key = re.sub(r"\s+", " ", row["substantive_inspection_note"].strip().casefold())
        if note_key in used_notes:
            raise BatchError("worker reused the same inspection note for multiple observations")
        used_notes.add(note_key)
        episode_id = row.get("episode_id") if is_new else next(
            item["episode_id"] for item in assigned if item["id"] == row["id"]
        )
        episode = episodes[episode_id]
        transcript = verification.transcript_pages(episode, text_dir)
        if transcript is None:
            raise BatchError(f"local transcript is missing for observation {row['id']}")
        if max(pages) > len(transcript):
            raise BatchError(f"observation {row['id']} cites a page beyond the local transcript")

    for row in rows:
        validate_row(row, is_new=False)
        rid = row["id"]
        if rid in by_id:
            raise BatchError(f"worker returned observation {rid} more than once")
        by_id[rid] = row
    if set(by_id) != expected:
        missing, extra = sorted(expected - set(by_id)), sorted(set(by_id) - expected)
        raise BatchError(f"worker result is incomplete or out of scope (missing={missing}, extra={extra})")
    new_ids: set[str] = set()
    for row in created:
        validate_row(row, is_new=True)
        rid = row["id"]
        if rid in old_ids or rid in new_ids or rid in expected:
            raise BatchError(f"new observation ID {rid} is not unique")
        new_ids.add(rid)
    return by_id, created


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
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    last_error: Exception | None = None
    for attempt in range(1, retries + 2):
        result_path = job_dir / f"worker-result-attempt-{attempt}.json"
        log.write(f"worker attempt={attempt} assigned={len(assigned)}")
        try:
            attempt_prompt = prompt
            if last_error is not None:
                attempt_prompt += (
                    "\n\nThe previous attempt failed orchestration validation. Correct this issue "
                    "before returning the complete JSON result: " + str(last_error) + "\n"
                )
            invoke_worker(codex_command, attempt_prompt, schema_path, result_path, timeout=timeout)
            parsed = _read_result(result_path)
            return validate_worker_result(parsed, manifest, assigned, text_dir)
        except KeyboardInterrupt:
            raise
        except WorkerError as exc:
            last_error = exc
            if exc.stop_retries:
                raise
        except BatchError as exc:
            last_error = exc
        if attempt <= retries:
            log.write(f"worker attempt failed; retrying with a fresh Codex invocation: {last_error}")
    raise BatchError(f"bounded worker retries exhausted: {last_error}")


def run_batches(args: argparse.Namespace) -> int:
    state_dir: Path = args.state_dir
    log = RunLog(state_dir)
    lock_path = state_dir / "runner.lock"
    archive_path: Path = args.manifest
    text_dir: Path = args.text_dir
    template_path: Path = args.prompt_template
    coverage_dir: Path = args.coverage_dir
    try:
        with exclusive_lock(lock_path):
            log.write(f"run started archive={archive_path} batch_size={args.batch_size} max_batches={args.max_batches or 'unlimited'}")
            if not args.dry_run:
                require_checkpoint_only_index(coverage_dir)
            processed_batches = 0
            if not args.dry_run:
                if not text_dir.is_dir():
                    raise BatchError(f"local transcript directory is missing: {text_dir}")
                if not template_path.is_file():
                    raise BatchError(f"prompt template is missing: {template_path}")
            while True:
                manifest = load_manifest(archive_path)
                pending = pending_observations(manifest)
                summary = state_summary(manifest)
                log.write(f"progress completed={summary['completed']} pending={summary['pending']} total={summary['observations']}")
                if not pending:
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
                original_completed = summary["completed"]
                with tempfile.TemporaryDirectory(prefix="plaisio-nb-batch-", dir=state_dir) as temp:
                    job_dir = Path(temp)
                    schema_path = job_dir / "result-schema.json"
                    schema_path.write_text(json.dumps(output_schema(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    prompt = render_prompt(template_path.read_text(encoding="utf-8"), ids, archive_path, text_dir)
                    by_id, created = _worker_result_with_retries(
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
                    batch_meta = manifest.get("substantive_source_inspection", {})
                    batch_number = len(batch_meta.get("batch_checkpoints", [])) + 1
                    stale_ids, created_ids = apply_worker_result(manifest, assigned, by_id, created)
                    refresh_grounding(manifest, stale_ids, text_dir)
                    append_inspection_checkpoint(manifest, batch_number, ids, created_ids)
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
                    checkpoint = git_checkpoint(
                        f"Inspect Naked Bible research batch {batch_number}", coverage_dir, log,
                    )
                    processed_batches += 1
                    after = state_summary(written)
                    log.write(
                        f"batch accepted inspected={len(ids)} created={len(created_ids)} "
                        f"grounding_refreshed={len(stale_ids)} completed={after['completed']} "
                        f"pending={after['pending']} recovery={recovery.name} git={checkpoint}"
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="process pending observations, checkpointing every batch")
    run.add_argument("--manifest", type=Path, default=nb.DEFAULT_MANIFEST)
    run.add_argument("--text-dir", type=Path, default=DEFAULT_TEXT_DIR)
    run.add_argument("--prompt-template", type=Path, default=DEFAULT_PROMPT_TEMPLATE)
    run.add_argument("--coverage-dir", type=Path, default=DEFAULT_COVERAGE_DIR)
    run.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    run.add_argument("--codex-command", default="codex", help="existing authenticated Codex CLI executable")
    run.add_argument("--batch-size", type=int, default=15)
    run.add_argument("--max-batches", type=int, default=0, help="0 means continue until no pending records remain")
    run.add_argument("--max-retries", type=int, default=2, help="additional fresh worker invocations after a failed attempt")
    run.add_argument("--worker-timeout", type=int, default=1800, help="maximum seconds per worker invocation")
    run.add_argument("--dry-run", action="store_true", help="report the next batch without invoking Codex or writing")
    status = sub.add_parser("status", help="show archive progress and the newest local log")
    status.add_argument("--manifest", type=Path, default=nb.DEFAULT_MANIFEST)
    status.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "status":
        try:
            manifest = load_manifest(args.manifest)
            pending = pending_observations(manifest)
        except BatchError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        summary = state_summary(manifest)
        first = pending[0] if pending else None
        episodes = episode_index(manifest)
        latest_log = max(args.state_dir.glob("runner-*.log"), default=None, key=lambda path: path.stat().st_mtime) if args.state_dir.exists() else None
        print(json.dumps({
            **summary,
            "next_id": first["id"] if first else None,
            "next_episode": episodes[first["episode_id"]].get("episode_number") if first else None,
            "latest_log": str(latest_log) if latest_log else None,
        }, indent=2))
        return 0
    if args.batch_size < 1 or args.max_batches < 0 or args.max_retries < 0 or args.worker_timeout < 1:
        parser.error("batch size and timeout must be positive; batch/retry limits cannot be negative")
    return run_batches(args)


if __name__ == "__main__":
    raise SystemExit(main())
