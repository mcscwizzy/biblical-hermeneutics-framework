"""Regression protection for reusable test infrastructure."""

from __future__ import annotations

import shutil
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import tests.support.study_db as study_support
from tests.canonical_library.helpers import make_object, write_library
from tests.support.ckl import ckl_artifact_key, prepared_ckl_index, shared_canonical_library
from tests.support.study_db import (
    initialized_database,
    prepared_study_database_template,
    study_db_template_fingerprint,
)
from tests.support.ckl import DEFAULT_CKL_ROOT


def test_study_db_template_builds_once_and_copies_are_isolated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache_dir = tmp_path / "cache"
    build_calls = 0
    original_initialize = study_support.initialize_database

    def counting_initialize(path):
        nonlocal build_calls
        build_calls += 1
        return original_initialize(path)

    monkeypatch.setattr(study_support, "initialize_database", counting_initialize)

    paths = [
        tmp_path / f"worker-{index}.sqlite"
        for index in range(4)
    ]
    with ThreadPoolExecutor(max_workers=4) as executor:
        databases = list(
            executor.map(
                lambda target: initialized_database(target, cache_dir=cache_dir),
                paths,
            )
        )

    assert build_calls == 1
    assert len({database.stat().st_ino for database in databases}) == 4
    for database in databases:
        with sqlite3.connect(database) as connection:
            assert connection.execute("PRAGMA quick_check").fetchone()[0] == "ok"

    with sqlite3.connect(databases[0]) as connection:
        connection.execute("UPDATE archaeology_items SET notes = 'isolated' WHERE id = 'pilate-stone'")
    with sqlite3.connect(databases[1]) as connection:
        assert connection.execute(
            "SELECT notes FROM archaeology_items WHERE id = 'pilate-stone'"
        ).fetchone()[0] != "isolated"

    template = prepared_study_database_template(cache_dir=cache_dir)
    template.write_bytes(b"corrupt template")
    rebuilt = initialized_database(tmp_path / "after-corruption.sqlite", cache_dir=cache_dir)
    assert build_calls == 2
    with sqlite3.connect(rebuilt) as connection:
        assert connection.execute("PRAGMA quick_check").fetchone()[0] == "ok"

    initial_fingerprint = study_db_template_fingerprint()
    monkeypatch.setattr(study_support, "SCHEMA_VERSION", study_support.SCHEMA_VERSION + 1)
    assert study_db_template_fingerprint() != initial_fingerprint


def test_prepared_ckl_index_reuses_and_invalidates_by_fingerprint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "ckl-source"
    cache_dir = tmp_path / "cache"
    write_library(
        root,
        [make_object("john", "book", "John", ["Gospel of John"])],
    )

    from framework.canonical_library import database_builder

    build_calls = 0
    original_build = database_builder.build_database

    def counting_build(*args, **kwargs):
        nonlocal build_calls
        build_calls += 1
        return original_build(*args, **kwargs)

    monkeypatch.setattr(database_builder, "build_database", counting_build)

    first = prepared_ckl_index(root, cache_dir=cache_dir)
    assert build_calls == 1
    assert prepared_ckl_index(root, cache_dir=cache_dir) == first
    assert build_calls == 1
    assert prepared_ckl_index(root, cache_dir=cache_dir, refresh=True) == first
    assert build_calls == 1

    first_key = ckl_artifact_key(root)
    write_library(
        root,
        [
            make_object("john", "book", "John", ["Gospel of John"]),
            make_object("genesis", "book", "Genesis", ["Book of Genesis"]),
        ],
    )
    assert ckl_artifact_key(root) != first_key
    second = prepared_ckl_index(root, cache_dir=cache_dir, refresh=True)
    assert build_calls == 2
    assert second != first
    with sqlite3.connect(second) as connection:
        assert connection.execute("SELECT COUNT(*) FROM canonical_objects").fetchone()[0] == 2

    second.write_bytes(b"corrupt index")
    rebuilt = prepared_ckl_index(root, cache_dir=cache_dir, refresh=True)
    assert build_calls == 3
    assert rebuilt == second
    with sqlite3.connect(rebuilt) as connection:
        assert connection.execute("SELECT COUNT(*) FROM canonical_objects").fetchone()[0] == 2


def test_shared_canonical_library_is_cached_per_root(tmp_path: Path) -> None:
    root = tmp_path / "ckl-source"
    write_library(root, [make_object("jude", "book", "Jude", ["Letter of Jude"])])
    first = shared_canonical_library(root, refresh=True)
    second = shared_canonical_library(root)
    assert first is second
    assert set(first.objects_by_id) == {"jude"}


def test_record_modules_keep_using_shared_read_only_ckl_fixtures() -> None:
    record_modules = sorted((DEFAULT_CKL_ROOT.parents[1] / "tests" / "canonical_library").glob("test_*record*.py"))
    assert len(record_modules) >= 58
    offenders: list[str] = []
    for path in record_modules:
        text = path.read_text(encoding="utf-8")
        if (
            "build_database(self.root" in text
            or "CanonicalLibrary(root=cls.root).load()" in text
            or "CKLRetrievalService(library=self.library)" in text
            or "shared_canonical_library(cls.root)" not in text
            or "prepared_ckl_index()" not in text
        ):
            offenders.append(path.name)
    assert offenders == []


def test_study_database_routine_tests_do_not_reinitialize_per_case() -> None:
    notes = (DEFAULT_CKL_ROOT.parents[1] / "tests" / "test_notes.py").read_text(encoding="utf-8")
    assert "from tests.support.study_db import initialized_database" in notes
    direct_calls = [
        line for line in notes.splitlines()
        if "initialize_database(path=self.path)" in line
    ]
    assert len(direct_calls) == 2  # fresh schema creation and v1 migration tests
    assert "initialized_database(path=self.path)" in notes
