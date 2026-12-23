"""Shared deterministic fixtures for test data preparation."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.support.ckl import (
    prepared_ckl_index,
    shared_canonical_library,
    shared_retrieval_service,
)
from tests.support.study_db import initialized_database


@pytest.fixture(scope="session")
def shared_ckl_index() -> Path:
    return prepared_ckl_index()


@pytest.fixture(scope="session")
def shared_ckl_library():
    return shared_canonical_library()


@pytest.fixture(scope="session")
def shared_ckl_retrieval():
    return shared_retrieval_service()


@pytest.fixture
def fresh_study_db(tmp_path: Path) -> Path:
    return initialized_database(tmp_path / "study.sqlite")
