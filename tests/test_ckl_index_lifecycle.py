from __future__ import annotations

import logging
import os
import sqlite3
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from bhf_web.services.ckl_provider import VerifiedCKLProvider
from framework.canonical_library import database_builder
from framework.canonical_library.database_builder import (
    build_database,
    index_inventory_fingerprint,
    prepare_database,
    verify_database,
)
from framework.canonical_library.loader import CanonicalLibrary
from framework.canonical_library.repository import CKLRepositoryConfig
from tests.canonical_library.helpers import make_object, write_library


def _root_with_objects(tmp_path: Path, names: tuple[str, ...] = ("john",)) -> Path:
    root = tmp_path / "ckl-source"
    objects = [
        make_object(name, "book", name.title(), [f"Book of {name.title()}"])
        for name in names
    ]
    write_library(root, objects)
    return root


def _config(
    root: Path,
    database: Path,
    *,
    policy: str = "error",
) -> CKLRepositoryConfig:
    return CKLRepositoryConfig(
        backend="sqlite",
        database_path=str(database),
        json_root=str(root),
        stale_database_policy=policy,
        read_only=True,
    )


def _corrupt_database(path: Path) -> None:
    path.write_bytes(b"this is not a valid SQLite CKL index")


def test_prepare_database_builds_reuses_and_rebuilds_stale_index(tmp_path: Path) -> None:
    root = _root_with_objects(tmp_path)
    output = tmp_path / "index" / "ckl.sqlite"

    first = prepare_database(root, output)
    assert first.reused is False
    assert first.object_count == 1
    assert output.is_file()
    assert sorted(path.name for path in output.parent.iterdir()) == ["ckl.sqlite"]
    assert index_inventory_fingerprint(output, root=root) == first.inventory_fingerprint
    verify_database(output, root=root)

    mtime = output.stat().st_mtime_ns
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            database_builder,
            "build_database",
            lambda *_args, **_kwargs: pytest.fail("fresh index must be reused without rebuilding"),
        )
        reused = prepare_database(root, output)
    assert reused.reused is True
    assert reused.inventory_fingerprint == first.inventory_fingerprint
    assert output.stat().st_mtime_ns == mtime
    assert sorted(path.name for path in output.parent.iterdir()) == ["ckl.sqlite"]

    write_library(root, [
        make_object("john", "book", "John", ["Gospel of John"]),
        make_object("genesis", "book", "Genesis", ["Book of Genesis"]),
    ])
    rebuilt = prepare_database(root, output)
    assert rebuilt.reused is False
    assert rebuilt.object_count == 2
    assert rebuilt.inventory_fingerprint != first.inventory_fingerprint
    verify_database(output, root=root)
    with sqlite3.connect(output) as connection:
        assert connection.execute("SELECT COUNT(*) FROM canonical_objects").fetchone()[0] == 2


def test_prepare_database_atomic_rebuild_and_concurrent_calls_are_safe(tmp_path: Path) -> None:
    root = _root_with_objects(tmp_path)
    output = tmp_path / "index" / "ckl.sqlite"
    prepare_database(root, output)
    _corrupt_database(output)

    original_build = database_builder.build_database
    build_count = 0
    count_lock = threading.Lock()

    def counting_build(*args, **kwargs):
        nonlocal build_count
        with count_lock:
            build_count += 1
        return original_build(*args, **kwargs)

    barrier = threading.Barrier(8)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(database_builder, "build_database", counting_build)

        def prepare() -> object:
            barrier.wait(timeout=5)
            return prepare_database(root, output)

        with ThreadPoolExecutor(max_workers=8) as executor:
            results = [executor.submit(prepare) for _ in range(8)]
            prepared = [result.result(timeout=30) for result in results]

    assert build_count == 1
    assert len({result.inventory_fingerprint for result in prepared}) == 1
    assert sorted(path.name for path in output.parent.iterdir()) == ["ckl.sqlite"]
    verify_database(output, root=root)


def test_prepare_database_reuses_current_index_in_read_only_output_directory(
    tmp_path: Path,
) -> None:
    root = _root_with_objects(tmp_path)
    output = tmp_path / "index" / "ckl.sqlite"
    build_database(root, output)

    if os.name == "posix" and os.geteuid() != 0:
        os.chmod(output, 0o444)
        os.chmod(output.parent, 0o555)
    try:
        prepared = prepare_database(root, output)
        assert prepared.reused is True
        assert prepared.object_count == 1
    finally:
        if os.name == "posix":
            os.chmod(output.parent, 0o755)
            os.chmod(output, 0o644)


def test_prepare_database_cli_is_idempotent(tmp_path: Path) -> None:
    root = _root_with_objects(tmp_path)
    output = tmp_path / "cli" / "ckl.sqlite"
    repository_root = Path(__file__).resolve().parents[1]
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(repository_root)
    command = [
        sys.executable,
        "-m",
        "framework.canonical_library",
        "prepare-db",
        "--root",
        str(root),
        "--output",
        str(output),
    ]
    first = subprocess.run(
        command,
        cwd=repository_root,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )
    second = subprocess.run(
        command,
        cwd=repository_root,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "CKL SQLite database built:" in first.stdout
    assert "CKL SQLite database reused verified:" in second.stdout
    assert sorted(path.name for path in output.parent.iterdir()) == ["ckl.sqlite"]


def test_provider_corrupt_index_fallback_is_explicit_and_observable(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    root = _root_with_objects(tmp_path)
    database = tmp_path / "ckl.sqlite"
    build_database(root, database)
    _corrupt_database(database)
    provider = VerifiedCKLProvider(
        config_provider=lambda: _config(root, database, policy="fallback_to_json"),
    )
    with caplog.at_level(logging.WARNING, logger="bhf_web.services.ckl_provider"):
        library = provider.get_library()
    assert isinstance(library, CanonicalLibrary)
    assert library.retrieve_by_id("john") is not None
    snapshot = provider.snapshot()
    assert snapshot["successful_initializations"] == 1
    assert snapshot["index_integrity_failures"] == 1
    assert snapshot["json_fallbacks"] == 1
    assert "falling back to the authoritative JSON library" in caplog.text
    provider.close()


def test_provider_corrupt_index_errors_without_silent_fallback(tmp_path: Path) -> None:
    root = _root_with_objects(tmp_path)
    database = tmp_path / "ckl.sqlite"
    build_database(root, database)
    _corrupt_database(database)
    provider = VerifiedCKLProvider(config_provider=lambda: _config(root, database))
    with pytest.raises(RuntimeError, match="canonical repository is corrupt"):
        provider.get_library()
    snapshot = provider.snapshot()
    assert snapshot["index_integrity_failures"] == 1
    assert snapshot["json_fallbacks"] == 0
    assert snapshot["failed_initializations"] == 1
    assert snapshot["successful_initializations"] == 0


def test_vercel_corrupt_index_fails_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = _root_with_objects(tmp_path)
    database = tmp_path / "ckl.sqlite"
    build_database(root, database)
    _corrupt_database(database)
    monkeypatch.setenv("VERCEL", "1")
    provider = VerifiedCKLProvider(config_provider=lambda: _config(root, database))
    with pytest.raises(RuntimeError, match="Vercel CKL SQLite index failed verification"):
        provider.get_library()
    snapshot = provider.snapshot()
    assert snapshot["index_integrity_failures"] == 1
    assert snapshot["json_fallbacks"] == 0
    assert snapshot["failed_initializations"] == 1


def test_provider_detects_tampered_payload_fingerprint_and_falls_back(
    tmp_path: Path,
) -> None:
    root = _root_with_objects(tmp_path)
    database = tmp_path / "ckl.sqlite"
    build_database(root, database)
    with sqlite3.connect(database) as connection:
        row = connection.execute(
            "SELECT payload_json FROM canonical_objects WHERE id = 'john'"
        ).fetchone()
        payload = row[0].replace("John", "Tampered")
        connection.execute(
            "UPDATE canonical_objects SET payload_json = ? WHERE id = 'john'",
            (payload,),
        )
    provider = VerifiedCKLProvider(
        config_provider=lambda: _config(root, database, policy="fallback_to_json"),
    )
    library = provider.get_library()
    assert isinstance(library, CanonicalLibrary)
    snapshot = provider.snapshot()
    assert snapshot["source_inventory_fingerprint_computations"] == 1
    assert snapshot["inventory_fingerprint_comparisons"] == 1
    assert snapshot["json_fallbacks"] == 1
    provider.close()


def test_provider_stale_source_fallback_is_observable(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    root = _root_with_objects(tmp_path)
    database = tmp_path / "ckl.sqlite"
    build_database(root, database)
    provider = VerifiedCKLProvider(
        config_provider=lambda: _config(root, database, policy="fallback_to_json"),
    )
    provider.get_library()
    write_library(root, [
        make_object("john", "book", "John", ["Gospel of John"]),
        make_object("genesis", "book", "Genesis", ["Book of Genesis"]),
    ])
    with caplog.at_level(logging.WARNING, logger="bhf_web.services.ckl_provider"):
        library = provider.get_library()
    assert isinstance(library, CanonicalLibrary)
    assert provider.snapshot()["json_fallbacks"] == 1
    assert "reason=sqlite_index_stale" in caplog.text
    provider.close()
