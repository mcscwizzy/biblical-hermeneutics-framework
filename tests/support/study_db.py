"""Clean study-database template reuse for isolated tests.

``initialize_database`` performs schema migrations and deterministic research
seeding, which costs roughly two seconds per fresh database.  Routine tests
copy a verified template instead; each test still receives its own writable
database file and never shares mutable SQLite state.  Tests that verify fresh
initialization, migrations, corruption detection, or concurrent preparation
must continue calling ``initialize_database`` directly.
"""

from __future__ import annotations

import contextlib
import functools
import hashlib
import os
import shutil
import sqlite3
import tempfile
import threading
from pathlib import Path
from typing import Iterator

try:  # pragma: no branch - platform-specific import
    import fcntl
except ImportError:  # pragma: no cover - Windows fallback
    fcntl = None  # type: ignore[assignment]

from bhf_agent.study_db import SCHEMA_VERSION, initialize_database
from tests.support.ckl import REPOSITORY_ROOT, artifact_cache_root


_TEMPLATE_FORMAT_VERSION = "1"
_TEMPLATE_SOURCE_FILES = (
    "bhf_agent/study_db.py",
    "bhf_agent/archaeology.py",
    "bhf_agent/archaeology_content.py",
    "bhf_agent/data/openbible_places.json",
)
_TEMPLATE_SOURCE_DIRS = ("bhf_agent/db",)


def study_db_template_fingerprint() -> str:
    """Hash study schema, seed inputs, and the template format version."""

    digest = hashlib.sha256()
    digest.update(f"template-format={_TEMPLATE_FORMAT_VERSION}\0".encode("utf-8"))
    digest.update(f"schema={SCHEMA_VERSION}\0".encode("utf-8"))
    paths: list[Path] = [REPOSITORY_ROOT / item for item in _TEMPLATE_SOURCE_FILES]
    for directory in _TEMPLATE_SOURCE_DIRS:
        paths.extend(
            sorted(
                path
                for path in (REPOSITORY_ROOT / directory).rglob("*.py")
                if "__pycache__" not in path.parts
            )
        )
    for path in paths:
        digest.update(path.relative_to(REPOSITORY_ROOT).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()[:32]


@functools.lru_cache(maxsize=32)
def _template_thread_lock(path_text: str) -> threading.RLock:
    return threading.RLock()


@functools.lru_cache(maxsize=32)
def _template_lock_handle(path_text: str) -> Path:
    return (
        Path(tempfile.gettempdir())
        / "bhf-test-study-db-locks"
        / (hashlib.sha256(path_text.encode("utf-8")).hexdigest() + ".lock")
    )


@contextlib.contextmanager
def _template_lock(path: Path) -> Iterator[None]:
    key = path.expanduser().resolve(strict=False).as_posix()
    with _template_thread_lock(key):
        if fcntl is None:  # pragma: no cover - Windows fallback
            yield
            return
        handle_path = _template_lock_handle(key)
        handle_path.parent.mkdir(parents=True, exist_ok=True)
        with open(handle_path, "a+", encoding="utf-8") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _template_is_valid(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        uri = f"{path.resolve().as_uri()}?mode=ro"
        with sqlite3.connect(uri, uri=True) as connection:
            quick_check = connection.execute("PRAGMA quick_check").fetchone()
            if quick_check is None or quick_check[0] != "ok":
                return False
            versions = [
                int(row[0])
                for row in connection.execute(
                    "SELECT version FROM schema_migrations ORDER BY version"
                )
            ]
            if versions != list(range(1, SCHEMA_VERSION + 1)):
                return False
            tables = {
                str(row[0])
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            if not {"saved_studies", "archaeology_items", "sources"} <= tables:
                return False
            item_count = connection.execute(
                "SELECT COUNT(*) FROM archaeology_items"
            ).fetchone()
            return bool(item_count and int(item_count[0]) > 0)
    except (OSError, sqlite3.DatabaseError):
        return False


def _remove_sidecars(path: Path) -> None:
    for suffix in ("-wal", "-shm"):
        sidecar = path.with_name(path.name + suffix)
        try:
            sidecar.unlink()
        except FileNotFoundError:
            pass


def prepared_study_database_template(
    *,
    cache_dir: str | Path | None = None,
    refresh: bool = False,
) -> Path:
    """Return the verified clean study database template path."""

    del refresh  # validation below always re-checks the on-disk template
    cache_root = Path(cache_dir).resolve() if cache_dir is not None else artifact_cache_root()
    fingerprint = study_db_template_fingerprint()
    template = cache_root / "study-db" / fingerprint / "study.sqlite"
    template.parent.mkdir(parents=True, exist_ok=True)
    with _template_lock(template):
        if _template_is_valid(template):
            return template
        temporary = template.with_name(
            f".{template.name}.{os.getpid()}.{threading.get_ident()}.tmp"
        )
        _remove_sidecars(temporary)
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
        try:
            initialize_database(temporary)
            _remove_sidecars(temporary)
            if not _template_is_valid(temporary):
                raise RuntimeError("prepared study database template failed validation")
            os.replace(temporary, template)
        finally:
            _remove_sidecars(temporary)
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass
    return template


def initialized_database(
    path: str | Path,
    *,
    cache_dir: str | Path | None = None,
) -> Path:
    """Copy the clean study database template to an isolated writable path."""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    _remove_sidecars(target)
    template = prepared_study_database_template(cache_dir=cache_dir)
    shutil.copyfile(template, target)
    return target
