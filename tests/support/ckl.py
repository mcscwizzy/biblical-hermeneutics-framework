"""Reusable prepared CKL artifacts for tests.

The canonical JSON inventory is immutable during normal tests.  This module
loads the full JSON library once per process and prepares the derived SQLite
index once per source/schema fingerprint in a persistent test cache.  Tests
that verify fresh generation, stale indexes, corruption handling, or
concurrency must call the framework APIs directly instead of using these
helpers.
"""

from __future__ import annotations

import functools
import hashlib
import os
import tempfile
from pathlib import Path

from framework.canonical_library import CanonicalLibrary
from framework.canonical_library.database_builder import (
    inventory_content_signature,
    manifest_fingerprint,
    prepare_database,
)
from framework.canonical_library.database_schema import (
    CKL_DATABASE_SCHEMA_VERSION,
    CKL_RETRIEVAL_INDEX_VERSION,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CKL_ROOT = REPOSITORY_ROOT / "framework" / "canonical_library"
_ARTIFACT_FORMAT_VERSION = "1"


def artifact_cache_root() -> Path:
    """Return the writable cache directory for prepared test artifacts."""

    configured = os.environ.get("BHF_TEST_ARTIFACT_CACHE", "").strip()
    if configured:
        path = Path(configured)
        path.mkdir(parents=True, exist_ok=True)
        return path

    preferred = REPOSITORY_ROOT / ".pytest_cache" / "bhf-test-artifacts"
    try:
        preferred.mkdir(parents=True, exist_ok=True)
        probe = preferred / f".write-probe-{os.getpid()}"
        probe.write_text("", encoding="utf-8")
        probe.unlink()
        return preferred
    except OSError:
        root_hash = hashlib.sha256(str(REPOSITORY_ROOT).encode("utf-8")).hexdigest()[:16]
        fallback = Path(tempfile.gettempdir()) / "bhf-test-artifacts" / root_hash
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def ckl_artifact_key(root: str | Path | None = None) -> str:
    """Compute a cache key from source fingerprints and CKL schema versions."""

    root_path = Path(root).resolve() if root is not None else DEFAULT_CKL_ROOT
    digest = hashlib.sha256()
    for part in (
        f"artifact-format={_ARTIFACT_FORMAT_VERSION}",
        f"database-schema={CKL_DATABASE_SCHEMA_VERSION}",
        f"retrieval-index={CKL_RETRIEVAL_INDEX_VERSION}",
        f"manifest={manifest_fingerprint(root_path)}",
        f"inventory={inventory_content_signature(root_path)}",
    ):
        digest.update(part.encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()[:32]


@functools.lru_cache(maxsize=8)
def _prepared_index_cached(root_text: str, cache_dir_text: str) -> str:
    root = Path(root_text)
    key = ckl_artifact_key(root)
    cache_dir = Path(cache_dir_text) if cache_dir_text else artifact_cache_root()
    output = cache_dir / "ckl" / key / "ckl.sqlite"
    prepare_database(root, output)
    return str(output)


def prepared_ckl_index(
    root: str | Path | None = None,
    *,
    cache_dir: str | Path | None = None,
    refresh: bool = False,
) -> Path:
    """Return a verified CKL SQLite index for read-only tests.

    The index is built atomically once through ``prepare_database`` and reused
    across tests, test sessions, and xdist workers.  Its cache key includes the
    source manifest, source inventory contents, and CKL schema versions.
    ``refresh=True`` re-evaluates the current root fingerprint; it is intended
    for tests that deliberately change a temporary source copy.
    """

    root_path = Path(root).resolve() if root is not None else DEFAULT_CKL_ROOT
    if refresh:
        _prepared_index_cached.cache_clear()
    cache_key = str(Path(cache_dir).resolve()) if cache_dir is not None else ""
    return Path(_prepared_index_cached(str(root_path), cache_key))


@functools.lru_cache(maxsize=8)
def _shared_library_cached(root_text: str) -> CanonicalLibrary:
    return CanonicalLibrary(root=Path(root_text)).load()


def shared_canonical_library(root: str | Path | None = None, *, refresh: bool = False) -> CanonicalLibrary:
    """Load the immutable full CKL JSON library once per process.

    Tests must treat the returned library as read-only.  Tests that create or
    modify temporary CKL roots should construct ``CanonicalLibrary`` directly.
    """

    root_path = Path(root).resolve() if root is not None else DEFAULT_CKL_ROOT
    if refresh:
        _shared_library_cached.cache_clear()
    return _shared_library_cached(str(root_path))


@functools.lru_cache(maxsize=1)
def _shared_retrieval_service_cached() -> object:
    from framework.canonical_library.retrieval import CKLRetrievalService

    return CKLRetrievalService(library=shared_canonical_library())


def shared_retrieval_service():
    """Return the read-only retrieval service for the full CKL JSON library."""

    return _shared_retrieval_service_cached()
