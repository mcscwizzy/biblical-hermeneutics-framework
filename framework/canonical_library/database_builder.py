"""Build and verify the generated SQLite CKL runtime database."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Mapping

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows fallback
    fcntl = None  # type: ignore[assignment]

from .database_schema import (
    CKL_DATABASE_SCHEMA_VERSION,
    CKL_RETRIEVAL_INDEX_VERSION,
    REQUIRED_INDEXES,
    SCHEMA_SQL,
)
from .loader import CanonicalLibrary, _stable_json_fingerprint
from .normalization import normalize_alias, normalize_id
from .retrieval import FIELD_WEIGHTS, collect_field_search_terms
from .retrieval.indexer import inventory_content_signature
from .scripture import (
    build_book_alias_lookup,
    format_scripture_reference,
    parse_scripture_references,
)
from .schema import CanonicalObject, CanonicalValidationError, validate_library, validate_object


LOGGER = logging.getLogger(__name__)
_PREPARE_LOCKS: dict[str, threading.RLock] = {}
_PREPARE_LOCKS_LOCK = threading.Lock()


@dataclass(frozen=True)
class BuildDatabaseResult:
    path: Path
    object_count: int
    inventory_fingerprint: str
    database_schema_version: str = CKL_DATABASE_SCHEMA_VERSION
    reused: bool = False
    duration_ms: int = 0


def build_database(
    root: str | Path | None = None,
    output: str | Path | None = None,
) -> BuildDatabaseResult:
    """Build a deterministic SQLite database from validated CKL JSON files."""

    started = time.perf_counter()
    root_path = Path(root) if root is not None else Path(__file__).resolve().parent
    output_path = Path(output) if output is not None else Path(".bhf/ckl.sqlite")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    library = CanonicalLibrary(root=root_path).load()
    fingerprint = library.inventory_fingerprint()
    manifest_fingerprint = _stable_json_fingerprint(_stable_manifest_payload(library.manifest))
    source_inventory_signature = inventory_content_signature(root_path)

    fd, tmp_name = tempfile.mkstemp(
        prefix=f"{output_path.name}.",
        suffix=".tmp",
        dir=str(output_path.parent),
    )
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        _write_database(
            tmp_path,
            library=library,
            inventory_fingerprint=fingerprint,
            manifest_fingerprint=manifest_fingerprint,
            source_inventory_signature=source_inventory_signature,
        )
        verify_database(
            tmp_path,
            root=root_path,
            compare_fingerprint=True,
            expected_fingerprint=fingerprint,
        )
        os.replace(tmp_path, output_path)
    except Exception:
        try:
            tmp_path.unlink()
        except FileNotFoundError:
            pass
        raise

    return BuildDatabaseResult(
        path=output_path,
        object_count=len(library.objects_by_id),
        inventory_fingerprint=fingerprint,
        reused=False,
        duration_ms=int((time.perf_counter() - started) * 1000),
    )


def prepare_database(
    root: str | Path | None = None,
    output: str | Path | None = None,
) -> BuildDatabaseResult:
    """Reuse a verified current CKL SQLite index or build it atomically.

    Concurrent callers serialize on a lock stored outside the output directory
    so read-only runtimes never observe sidecar files next to the index.
    """

    started = time.perf_counter()
    root_path = Path(root) if root is not None else Path(__file__).resolve().parent
    output_path = Path(output) if output is not None else Path(".bhf/ckl.sqlite")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with _prepare_lock(output_path):
        existing = _current_database_result(output_path, root_path)
        if existing is not None:
            duration_ms = int((time.perf_counter() - started) * 1000)
            LOGGER.info(
                "Reused CKL SQLite index: path=%s objects=%d duration_ms=%d",
                output_path,
                existing.object_count,
                duration_ms,
            )
            return BuildDatabaseResult(
                path=existing.path,
                object_count=existing.object_count,
                inventory_fingerprint=existing.inventory_fingerprint,
                reused=True,
                duration_ms=duration_ms,
            )
        result = build_database(root_path, output_path)
        duration_ms = int((time.perf_counter() - started) * 1000)
        LOGGER.info(
            "Prepared CKL SQLite index: path=%s objects=%d duration_ms=%d",
            output_path,
            result.object_count,
            duration_ms,
        )
        return BuildDatabaseResult(
            path=result.path,
            object_count=result.object_count,
            inventory_fingerprint=result.inventory_fingerprint,
            reused=False,
            duration_ms=duration_ms,
        )


def _current_database_result(path: Path, root: Path) -> BuildDatabaseResult | None:
    if not path.is_file():
        return None
    try:
        report = verify_database(
            path,
            root=root,
            compare_fingerprint=False,
            integrity_mode="quick",
        )
        if report.get("source_manifest_fingerprint") != manifest_fingerprint(root):
            return None
        if report.get("source_inventory_signature") != inventory_content_signature(root):
            return None
        if report.get("inventory_fingerprint") != index_inventory_fingerprint(path, root=root):
            return None
    except (OSError, sqlite3.DatabaseError, RuntimeError, ValueError):
        return None
    return BuildDatabaseResult(
        path=path,
        object_count=int(report["object_count"]),
        inventory_fingerprint=str(report["inventory_fingerprint"]),
        reused=True,
    )


@contextmanager
def _prepare_lock(output_path: Path) -> Iterator[None]:
    key = output_path.expanduser().resolve(strict=False).as_posix()
    with _PREPARE_LOCKS_LOCK:
        thread_lock = _PREPARE_LOCKS.setdefault(key, threading.RLock())
    with thread_lock:
        if fcntl is None:  # pragma: no cover - Windows fallback
            yield
            return
        lock_dir = Path(tempfile.gettempdir()) / "bhf-ckl-prepare-locks"
        lock_dir.mkdir(parents=True, exist_ok=True)
        lock_name = hashlib.sha256(key.encode("utf-8")).hexdigest() + ".lock"
        with open(lock_dir / lock_name, "a+", encoding="utf-8") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def verify_database(
    path: str | Path,
    *,
    root: str | Path | None = None,
    compare_fingerprint: bool = True,
    expected_fingerprint: str | None = None,
    mmap_size_bytes: int = 0,
    integrity_mode: str = "full",
) -> dict[str, Any]:
    """Verify database metadata, integrity, counts, indexes, and freshness."""

    db_path = Path(path)
    if not db_path.exists():
        raise FileNotFoundError(f"CKL SQLite database not found: {db_path}")
    if integrity_mode not in {"full", "quick"}:
        raise ValueError(f"unsupported SQLite integrity mode: {integrity_mode}")

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        bounded_mmap_size = max(0, int(mmap_size_bytes))
        if bounded_mmap_size:
            conn.execute(f"PRAGMA mmap_size = {bounded_mmap_size}")
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        metadata = {
            str(row["key"]): str(row["value"])
            for row in conn.execute("SELECT key, value FROM ckl_metadata")
        }
        schema_version = metadata.get("database_schema_version")
        if schema_version != CKL_DATABASE_SCHEMA_VERSION:
            raise RuntimeError(
                f"CKL SQLite database schema version {CKL_DATABASE_SCHEMA_VERSION} is required, "
                f"but version {schema_version or '<missing>'} was found. Rebuild the database with: "
                "python -m framework.canonical_library build-db"
            )
        retrieval_version = metadata.get("retrieval_index_version")
        if retrieval_version != CKL_RETRIEVAL_INDEX_VERSION:
            raise RuntimeError(
                f"CKL retrieval index version {CKL_RETRIEVAL_INDEX_VERSION} is required, "
                f"but version {retrieval_version or '<missing>'} was found. Rebuild the database with: "
                "python -m framework.canonical_library build-db"
            )
        if integrity_mode == "quick":
            rows = conn.execute("PRAGMA quick_check").fetchall()
            integrity = "ok" if len(rows) == 1 and rows[0][0] == "ok" else "; ".join(str(row[0]) for row in rows)
        else:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"SQLite integrity check failed: {integrity}")
        foreign_key_errors = conn.execute("PRAGMA foreign_key_check").fetchall()
        if foreign_key_errors:
            raise RuntimeError(f"SQLite foreign key check failed: {foreign_key_errors}")

        object_count = int(conn.execute("SELECT COUNT(*) FROM canonical_objects").fetchone()[0])
        metadata_count = int(metadata.get("object_count", "-1"))
        if object_count != metadata_count:
            raise RuntimeError(f"object count mismatch: metadata={metadata_count} actual={object_count}")
        claim_count = int(conn.execute("SELECT COUNT(*) FROM canonical_claims").fetchone()[0])
        source_count = int(conn.execute("SELECT COUNT(*) FROM canonical_sources").fetchone()[0])
        evidence_count = int(conn.execute("SELECT COUNT(*) FROM canonical_evidence_items").fetchone()[0])
        if claim_count != int(metadata.get("claim_count", "-1")):
            raise RuntimeError("claim count does not match CKL SQLite metadata")
        if source_count != int(metadata.get("source_count", "-1")):
            raise RuntimeError("source count does not match CKL SQLite metadata")
        if evidence_count != int(metadata.get("evidence_count", "-1")):
            raise RuntimeError("evidence count does not match CKL SQLite metadata")
        fts_count = int(conn.execute("SELECT COUNT(*) FROM canonical_fts").fetchone()[0])
        if fts_count != object_count:
            raise RuntimeError(f"FTS document count mismatch: objects={object_count} fts={fts_count}")

        indexes = {
            str(row["name"])
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND name NOT LIKE 'sqlite_autoindex%'"
            )
        }
        missing_indexes = sorted(REQUIRED_INDEXES - indexes)
        if missing_indexes:
            raise RuntimeError("missing required CKL SQLite indexes: " + ", ".join(missing_indexes))

        if compare_fingerprint:
            root_path = Path(root) if root is not None else Path(__file__).resolve().parent
            source_fingerprint = expected_fingerprint or source_inventory_fingerprint(root_path)
            if metadata.get("inventory_fingerprint") != source_fingerprint:
                raise RuntimeError("CKL SQLite database fingerprint does not match the JSON inventory")
            source_manifest_fingerprint = manifest_fingerprint(root_path)
            if metadata.get("source_manifest_fingerprint") != source_manifest_fingerprint:
                raise RuntimeError("CKL SQLite source manifest fingerprint does not match the JSON manifest")
            source_inventory_signature = inventory_content_signature(root_path)
            if metadata.get("source_inventory_signature") != source_inventory_signature:
                raise RuntimeError("CKL SQLite source inventory signature does not match the JSON inventory")

        return {
            "path": str(db_path),
            "database_schema_version": schema_version,
            "retrieval_index_version": retrieval_version,
            "framework_version": metadata.get("framework_version"),
            "schema_version": metadata.get("schema_version"),
            "object_count": object_count,
            "claim_count": claim_count,
            "source_count": source_count,
            "evidence_count": evidence_count,
            "build_timestamp": metadata.get("build_timestamp"),
            "inventory_fingerprint": metadata.get("inventory_fingerprint"),
            "source_manifest_fingerprint": metadata.get("source_manifest_fingerprint"),
            "source_inventory_signature": metadata.get("source_inventory_signature"),
            "file_size": db_path.stat().st_size,
        }
    finally:
        conn.close()


def index_inventory_fingerprint(path: str | Path, *, root: str | Path | None = None) -> str:
    """Recompute the canonical inventory fingerprint from stored index payloads.

    The SQLite ``payload_json`` column stores each canonical object in the same
    canonical JSON form used by :func:`CanonicalLibrary.inventory_fingerprint`.
    Streaming those payloads verifies the index without reparsing all JSON.
    """

    db_path = Path(path)
    root_path = Path(root) if root is not None else Path(__file__).resolve().parent
    manifest = json.loads((root_path / "manifest.json").read_text(encoding="utf-8"))
    if not isinstance(manifest, Mapping):
        raise RuntimeError(f"CKL JSON manifest must contain an object: {root_path / 'manifest.json'}")
    manifest_json = json.dumps(
        _stable_manifest_payload(manifest),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    digest = hashlib.sha256()
    digest.update(b'{"manifest":')
    digest.update(manifest_json.encode("utf-8"))
    digest.update(b',"objects":[')
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        first = True
        for (payload_json,) in conn.execute("SELECT payload_json FROM canonical_objects ORDER BY id"):
            if not first:
                digest.update(b",")
            first = False
            digest.update(str(payload_json).encode("utf-8"))
    finally:
        conn.close()
    digest.update(b"]}")
    return digest.hexdigest()


def manifest_fingerprint(root: str | Path | None = None) -> str:
    """Return the stable identity of the CKL manifest without loading objects."""

    root_path = Path(root) if root is not None else Path(__file__).resolve().parent
    manifest_path = root_path / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"CKL JSON manifest cannot be read: {manifest_path}") from exc
    if not isinstance(manifest, Mapping):
        raise RuntimeError(f"CKL JSON manifest must contain an object: {manifest_path}")
    return _stable_json_fingerprint(_stable_manifest_payload(manifest))


def source_inventory_fingerprint(root: str | Path | None = None) -> str:
    """Validate CKL source records and fingerprint their canonical forms.

    This intentionally avoids building the retrieval indexes in
    :class:`CanonicalLibrary`. Runtime SQLite verification needs the same
    canonical inventory fingerprint as a full library load, while it only
    needs to parse and validate the authored records.
    """

    root_path = Path(root) if root is not None else Path(__file__).resolve().parent
    library = CanonicalLibrary(root=root_path)
    errors: list[str] = []
    manifest = library._read_manifest(errors)
    objects_root = root_path / "objects"
    if not objects_root.exists():
        errors.append(f"{objects_root}: objects directory does not exist")
        paths: list[Path] = []
    else:
        paths = sorted(
            (path for path in objects_root.rglob("*.json") if path.is_file()),
            key=lambda path: path.relative_to(objects_root).as_posix(),
        )

    objects: dict[str, CanonicalObject] = {}
    source_paths: dict[str, str] = {}
    for path in paths:
        if path.name.startswith("_"):
            continue
        relative_path = path.relative_to(root_path).as_posix()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            obj = validate_object(raw, path=relative_path)
        except (OSError, json.JSONDecodeError, CanonicalValidationError) as exc:
            errors.append(f"{relative_path}: {exc}")
            continue
        if obj.id in objects:
            errors.append(
                f"duplicate canonical id '{obj.id}' found in "
                f"{relative_path} and {source_paths[obj.id]}"
            )
            continue
        objects[obj.id] = obj
        source_paths[obj.id] = relative_path

    if errors:
        raise CanonicalValidationError("\n".join(errors))
    validate_library(
        objects,
        manifest=manifest,
        source_paths=source_paths,
        objects_are_validated=True,
    )
    payload = {
        "manifest": _stable_manifest_payload(manifest),
        "objects": [objects[object_id].to_dict() for object_id in sorted(objects)],
    }
    return _stable_json_fingerprint(payload)


def database_info(path: str | Path) -> dict[str, Any]:
    db_path = Path(path)
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        conn.row_factory = sqlite3.Row
        metadata = {
            str(row["key"]): str(row["value"])
            for row in conn.execute("SELECT key, value FROM ckl_metadata")
        }
        object_count = int(conn.execute("SELECT COUNT(*) FROM canonical_objects").fetchone()[0])
        claim_count = int(conn.execute("SELECT COUNT(*) FROM canonical_claims").fetchone()[0])
        source_count = int(conn.execute("SELECT COUNT(*) FROM canonical_sources").fetchone()[0])
        evidence_count = int(conn.execute("SELECT COUNT(*) FROM canonical_evidence_items").fetchone()[0])
        return {
            "database_path": str(db_path),
            "database_schema_version": metadata.get("database_schema_version"),
            "retrieval_index_version": metadata.get("retrieval_index_version"),
            "framework_version": metadata.get("framework_version"),
            "schema_version": metadata.get("schema_version"),
            "object_count": object_count,
            "claim_count": claim_count,
            "source_count": source_count,
            "evidence_count": evidence_count,
            "build_timestamp": metadata.get("build_timestamp"),
            "inventory_fingerprint": metadata.get("inventory_fingerprint"),
            "database_file_size": db_path.stat().st_size,
        }
    finally:
        conn.close()


def _write_database(
    path: Path,
    *,
    library: CanonicalLibrary,
    inventory_fingerprint: str,
    manifest_fingerprint: str,
    source_inventory_signature: str,
) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.executescript(SCHEMA_SQL)

        objects = [library.objects_by_id[object_id] for object_id in sorted(library.objects_by_id)]
        book_alias_lookup = build_book_alias_lookup(obj for obj in objects if obj.type == "book")

        with conn:
            for obj in objects:
                source_path = library.source_path_for(obj.id)
                source_path_text = None
                if source_path is not None:
                    try:
                        source_path_text = source_path.relative_to(library.root).as_posix()
                    except ValueError:
                        source_path_text = source_path.as_posix()
                _insert_object(conn, obj, source_path=source_path_text)
            for obj in objects:
                _insert_aliases(conn, obj)
                _insert_keywords(conn, obj)
                _insert_relationships(conn, obj)
                _insert_scripture_references(conn, obj, book_alias_lookup=book_alias_lookup)
                _insert_claims_and_sources(conn, obj, book_alias_lookup=book_alias_lookup)
                _insert_evidence(conn, obj, book_alias_lookup=book_alias_lookup)
                _insert_fts_document(conn, obj)
            _insert_metadata(
                conn,
                library=library,
                inventory_fingerprint=inventory_fingerprint,
                manifest_fingerprint=manifest_fingerprint,
                source_inventory_signature=source_inventory_signature,
                object_count=len(objects),
            )
        checkpoint = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        if checkpoint is not None and int(checkpoint[0]) != 0:
            raise RuntimeError("CKL SQLite WAL checkpoint was busy before finalizing the database")
        journal_mode = str(conn.execute("PRAGMA journal_mode = DELETE").fetchone()[0]).lower()
        if journal_mode != "delete":
            raise RuntimeError(f"CKL SQLite database could not leave WAL mode: {journal_mode}")
    finally:
        conn.close()


def _insert_object(sql: sqlite3.Connection, obj: CanonicalObject, *, source_path: str | None) -> None:
    sql.execute(
        """
        INSERT INTO canonical_objects (
            id, type, title, normalized_title, summary, content_status,
            review_status, confidence, importance, object_version, source_path,
            payload_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            obj.id,
            obj.type,
            obj.title,
            normalize_alias(obj.title),
            obj.summary,
            obj.content_status,
            obj.review_status,
            obj.confidence,
            obj.importance,
            obj.object_version,
            source_path,
            json.dumps(obj.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False),
        ),
    )


def _insert_aliases(sql: sqlite3.Connection, obj: CanonicalObject) -> None:
    for alias in obj.aliases:
        normalized = normalize_alias(alias)
        if not normalized:
            continue
        sql.execute(
            """
            INSERT INTO canonical_aliases (normalized_alias, object_id, original_alias)
            VALUES (?, ?, ?)
            """,
            (normalized, obj.id, alias),
        )


def _insert_keywords(sql: sqlite3.Connection, obj: CanonicalObject) -> None:
    for field_name, terms in collect_field_search_terms(obj).items():
        weight = FIELD_WEIGHTS.get(field_name, 1)
        for term in sorted(terms):
            normalized = normalize_alias(term)
            if not normalized:
                continue
            sql.execute(
                """
                INSERT OR IGNORE INTO canonical_keywords (term, object_id, field_name, field_weight)
                VALUES (?, ?, ?, ?)
                """,
                (normalized, obj.id, field_name, weight),
            )


def _insert_relationships(sql: sqlite3.Connection, obj: CanonicalObject) -> None:
    relationships: list[dict[str, Any]] = [
        relationship.to_dict() if hasattr(relationship, "to_dict") else dict(relationship)
        for relationship in obj.related_objects
    ]
    for field_name, relationship_type in {
        "related_people": "associated-person",
        "related_places": "associated-place",
        "related_events": "associated-event",
    }.items():
        for related_id in getattr(obj, field_name):
            relationships.append(
                {
                    "id": str(related_id),
                    "relationship": relationship_type,
                    "weight": 1,
                    "notes": "",
                }
            )
    for relationship in relationships:
        sql.execute(
            """
            INSERT OR IGNORE INTO canonical_relationships (
                source_id, target_id, relationship, weight, notes
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                obj.id,
                normalize_id(str(relationship["id"])),
                relationship["relationship"],
                int(relationship.get("weight") or 1),
                str(relationship.get("notes") or ""),
            ),
        )


def _insert_scripture_references(
    sql: sqlite3.Connection,
    obj: CanonicalObject,
    *,
    book_alias_lookup: Mapping[str, str],
) -> None:
    for reference in obj.scripture_references:
        for parsed in parse_scripture_references(
            reference.reference,
            book_alias_lookup=book_alias_lookup,
        ):
            sql.execute(
                """
                INSERT INTO canonical_scripture_references (
                    object_id, reference_text, book, start_chapter, start_verse,
                    end_chapter, end_verse, relationship, notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    obj.id,
                    format_scripture_reference(parsed),
                    parsed.book,
                    parsed.start_chapter,
                    parsed.start_verse,
                    parsed.end_chapter,
                    parsed.end_verse,
                    reference.relationship,
                    reference.notes,
                ),
            )
    for note in obj.interpretive_notes:
        for reference_text in note.scripture_references:
            for parsed in parse_scripture_references(
                reference_text,
                book_alias_lookup=book_alias_lookup,
            ):
                sql.execute(
                    """
                    INSERT INTO canonical_scripture_references (
                        object_id, reference_text, book, start_chapter, start_verse,
                        end_chapter, end_verse, relationship, notes
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        obj.id,
                        format_scripture_reference(parsed),
                        parsed.book,
                        parsed.start_chapter,
                        parsed.start_verse,
                        parsed.end_chapter,
                        parsed.end_verse,
                        "interpretive-note",
                        note.rationale,
                    ),
                )


def _insert_claims_and_sources(
    sql: sqlite3.Connection,
    obj: CanonicalObject,
    *,
    book_alias_lookup: Mapping[str, str],
) -> None:
    """Normalize authored claim/source evidence while JSON remains authoritative."""

    claims_by_id = {claim.id: claim for claim in obj.claims}
    sources_by_id = {source.id: source for source in obj.sources}
    for claim in obj.claims:
        sql.execute(
            """
            INSERT INTO canonical_claims (
                object_id, claim_id, claim_text, claim_type, certainty,
                dispute_status, rationale, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                obj.id,
                claim.id,
                claim.claim,
                claim.claim_type,
                claim.certainty,
                claim.dispute_status,
                claim.rationale,
                claim.notes,
            ),
        )
        for reference_text in claim.scripture_references:
            for parsed in parse_scripture_references(reference_text, book_alias_lookup=book_alias_lookup):
                sql.execute(
                    """
                    INSERT INTO canonical_claim_scripture_references (
                        object_id, claim_id, reference_text, book, start_chapter,
                        start_verse, end_chapter, end_verse
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        obj.id,
                        claim.id,
                        format_scripture_reference(parsed),
                        parsed.book,
                        parsed.start_chapter,
                        parsed.start_verse,
                        parsed.end_chapter,
                        parsed.end_verse,
                    ),
                )

    for source in obj.sources:
        sql.execute(
            """
            INSERT INTO canonical_sources (
                object_id, source_id, title, author, publisher, year, locator,
                url, source_type, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                obj.id,
                source.id,
                source.title,
                source.author,
                source.publisher,
                source.year,
                source.locator,
                source.url,
                source.source_type,
                source.notes,
            ),
        )
        for supported_item in source.supports:
            sql.execute(
                """
                INSERT INTO canonical_source_supports (object_id, source_id, supported_item)
                VALUES (?, ?, ?)
                """,
                (obj.id, source.id, supported_item),
            )

    for claim in obj.claims:
        for source_order, source_id in enumerate(claim.source_ids):
            if source_id not in sources_by_id:
                continue
            sql.execute(
                """
                INSERT OR IGNORE INTO canonical_claim_sources (
                    object_id, claim_id, source_id, relationship, source_order
                ) VALUES (?, ?, ?, 'source_id', ?)
                """,
                (obj.id, claim.id, source_id, source_order),
            )
    for source_order, source in enumerate(obj.sources):
        for supported_item in source.supports:
            if supported_item not in claims_by_id:
                continue
            sql.execute(
                """
                INSERT OR IGNORE INTO canonical_claim_sources (
                    object_id, claim_id, source_id, relationship, source_order
                ) VALUES (?, ?, ?, 'supports', ?)
                """,
                (obj.id, supported_item, source.id, source_order),
            )


def _insert_evidence(
    sql: sqlite3.Connection,
    obj: CanonicalObject,
    *,
    book_alias_lookup: Mapping[str, str],
) -> None:
    """Normalize temporal/evidence records into indexed relationship tables."""

    temporal = obj.temporal_scope
    sql.execute(
        """
        INSERT INTO canonical_temporal_scopes (
            object_id, start_year, end_year, approximate, periods_json,
            narrative_setting, source_composition_start_year,
            source_composition_end_year, source_composition_approximate, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            obj.id,
            temporal.start_year,
            temporal.end_year,
            int(temporal.approximate),
            json.dumps(temporal.periods, sort_keys=True, separators=(",", ":")),
            temporal.narrative_setting,
            temporal.source_composition_start_year,
            temporal.source_composition_end_year,
            int(temporal.source_composition_approximate),
            temporal.notes,
        ),
    )

    for item in obj.evidence_items:
        item_temporal = item.temporal_scope
        sql.execute(
            """
            INSERT INTO canonical_evidence_items (
                object_id, evidence_id, title, evidence_type, description,
                assertion_type, confidence, confidence_rationale,
                passage_relevance, certainty, dispute_status,
                primary_observation, scholarly_interpretation,
                start_year, end_year, approximate, periods_json,
                narrative_setting, source_composition_start_year,
                source_composition_end_year, source_composition_approximate,
                temporal_notes, metadata_json, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                obj.id,
                item.id,
                item.title,
                item.evidence_type,
                item.description,
                item.assertion_type,
                item.confidence,
                item.confidence_rationale,
                item.passage_relevance,
                item.certainty,
                item.dispute_status,
                item.primary_observation,
                item.scholarly_interpretation,
                item_temporal.start_year,
                item_temporal.end_year,
                int(item_temporal.approximate),
                json.dumps(item_temporal.periods, sort_keys=True, separators=(",", ":")),
                item_temporal.narrative_setting,
                item_temporal.source_composition_start_year,
                item_temporal.source_composition_end_year,
                int(item_temporal.source_composition_approximate),
                item_temporal.notes,
                json.dumps(item.metadata, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
                item.notes,
            ),
        )
        for claim_id in item.claim_ids:
            sql.execute(
                "INSERT INTO canonical_evidence_claims (object_id, evidence_id, claim_id) VALUES (?, ?, ?)",
                (obj.id, item.id, claim_id),
            )
        for source_order, source_id in enumerate(item.source_ids):
            sql.execute(
                """
                INSERT INTO canonical_evidence_sources (
                    object_id, evidence_id, source_id, source_order
                ) VALUES (?, ?, ?, ?)
                """,
                (obj.id, item.id, source_id, source_order),
            )
        for reference in item.scripture_references:
            for parsed in parse_scripture_references(reference.reference, book_alias_lookup=book_alias_lookup):
                sql.execute(
                    """
                    INSERT INTO canonical_evidence_scripture_references (
                        object_id, evidence_id, reference_text, book, start_chapter,
                        start_verse, end_chapter, end_verse, relationship,
                        temporal_relation, relevance_rationale, weight
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        obj.id,
                        item.id,
                        format_scripture_reference(parsed),
                        parsed.book,
                        parsed.start_chapter,
                        parsed.start_verse,
                        parsed.end_chapter,
                        parsed.end_verse,
                        reference.relationship,
                        reference.temporal_relation,
                        reference.relevance_rationale,
                        reference.weight,
                    ),
                )
        relationship_groups: tuple[tuple[str, Any], ...] = (
            ("evidence", item.related_evidence),
            ("object", item.related_objects),
            (
                "geography",
                [
                    {
                        "id": geography_id,
                        "relationship": "geographic-context",
                        "weight": 5,
                        "notes": "",
                    }
                    for geography_id in item.geography_ids
                ],
            ),
        )
        for target_kind, relationships in relationship_groups:
            for relationship in relationships:
                candidate = relationship.to_dict() if hasattr(relationship, "to_dict") else relationship
                sql.execute(
                    """
                    INSERT INTO canonical_evidence_relationships (
                        object_id, evidence_id, target_kind, target_id,
                        relationship, weight, notes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        obj.id,
                        item.id,
                        target_kind,
                        str(candidate["id"]),
                        str(candidate["relationship"]),
                        int(candidate.get("weight") or 1),
                        str(candidate.get("notes") or ""),
                    ),
                )
        for external in item.external_references:
            sql.execute(
                """
                INSERT INTO canonical_evidence_external_references (
                    object_id, evidence_id, domain, external_id, relationship, notes
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (obj.id, item.id, external.domain, external.id, external.relationship, external.notes),
            )


def _insert_fts_document(sql: sqlite3.Connection, obj: CanonicalObject) -> None:
    retrieval_metadata = obj.retrieval_metadata if isinstance(obj.retrieval_metadata, Mapping) else {}
    contexts = [
        obj.historical_context,
        obj.ancient_near_east_context,
        obj.hebraic_worldview,
        obj.second_temple_context,
        obj.canonical_context,
        obj.literary_context,
        obj.covenantal_significance,
        *obj.interpretive_disputes,
        *(note.note for note in obj.interpretive_notes),
        *(
            text
            for item in obj.evidence_items
            for text in (
                item.title,
                item.description,
                item.primary_observation,
                item.scholarly_interpretation,
                item.passage_relevance,
                item.confidence_rationale,
            )
            if text
        ),
    ]
    sql.execute(
        """
        INSERT INTO canonical_fts (
            object_id, title, aliases, summary, common_questions, keywords,
            claims, contexts, retrieval_metadata
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            obj.id,
            obj.title,
            " ".join(obj.aliases),
            obj.summary,
            " ".join(obj.common_questions),
            " ".join([*obj.keywords, *obj.major_themes, *obj.hebrew_words, *obj.greek_words]),
            " ".join(
                part
                for claim in obj.claims
                for part in (claim.claim, claim.rationale, claim.notes)
                if part
            ),
            " ".join(part for part in contexts if part),
            " ".join(
                str(item)
                for key in (
                    "aliases",
                    "search_terms",
                    "common_questions",
                    "related_topics",
                    "semantic_keywords",
                )
                for item in (retrieval_metadata.get(key) or [])
            ),
        ),
    )


def _insert_metadata(
    sql: sqlite3.Connection,
    *,
    library: CanonicalLibrary,
    inventory_fingerprint: str,
    manifest_fingerprint: str,
    source_inventory_signature: str,
    object_count: int,
) -> None:
    metadata = {
        "framework_version": str(library.manifest.get("framework_version") or ""),
        "schema_version": str(library.manifest.get("schema_version") or ""),
        "database_schema_version": CKL_DATABASE_SCHEMA_VERSION,
        "retrieval_index_version": CKL_RETRIEVAL_INDEX_VERSION,
        "inventory_fingerprint": inventory_fingerprint,
        "build_timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "object_count": str(object_count),
        "claim_count": str(sum(len(obj.claims) for obj in library.objects_by_id.values())),
        "source_count": str(sum(len(obj.sources) for obj in library.objects_by_id.values())),
        "evidence_count": str(sum(len(obj.evidence_items) for obj in library.objects_by_id.values())),
        "source_manifest_fingerprint": manifest_fingerprint,
        "source_inventory_signature": source_inventory_signature,
    }
    sql.executemany(
        "INSERT INTO ckl_metadata (key, value) VALUES (?, ?)",
        sorted(metadata.items()),
    )


def _stable_manifest_payload(manifest: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "framework_version": manifest.get("framework_version"),
        "schema_version": manifest.get("schema_version"),
        "object_count": manifest.get("object_count"),
        "categories": manifest.get("categories"),
    }
