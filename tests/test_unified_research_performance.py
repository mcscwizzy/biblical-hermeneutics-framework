from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from bhf_web.services.unified_research import UnifiedResearchService
from framework.canonical_library.database_builder import build_database
from framework.canonical_library.loader import CanonicalLibrary
from framework.canonical_library.sqlite_repository import SQLiteCanonicalLibrary
from tests.canonical_library.helpers import make_object, write_library


class _LibraryNarrativeService:
    def __init__(self, library: object) -> None:
        self.canonical_library_provider = lambda: library

    def build(self, *_args, **_kwargs):
        raise AssertionError("general scope must not build a passage projection")


class _EmptyArchaeology:
    def __init__(self, *_args, **_kwargs) -> None:
        pass

    def catalog_count(self) -> int:
        return 0

    def search(self, **_kwargs):
        return []


def _service(library: object) -> UnifiedResearchService:
    return UnifiedResearchService(
        narrative_service=_LibraryNarrativeService(library),  # type: ignore[arg-type]
        study_db_path="/nonexistent/bhf/unused.sqlite",
    )


def _canonical_equivalence_fixture(tmp_path: Path):
    root = tmp_path / "ckl-source"
    objects = [
        make_object(
            "place-a",
            "place",
            "Place A",
            ["Place A alias"],
            summary="Psalm 82 place summary",
            content_status="draft",
            review_status="in_review",
            scripture_references=[
                {"reference": "Psalm 82:1-8", "relationship": "primary", "notes": ""},
            ],
        ),
        make_object(
            "place-b",
            "place",
            "Place B",
            ["Place B alias"],
            summary="Second Psalm 82 place summary",
            content_status="draft",
            review_status="in_review",
            scripture_references=[
                {"reference": "Psalm 82:1", "relationship": "primary", "notes": ""},
            ],
        ),
        make_object(
            "theme-a",
            "theme",
            "Theme A",
            ["Theme A alias"],
            summary="Theme summary",
            content_status="draft",
            review_status="in_review",
            scripture_references=[
                {"reference": "Psalm 82", "relationship": "background", "notes": ""},
            ],
        ),
    ]
    write_library(root, objects)
    database = tmp_path / "ckl.sqlite"
    build_database(root, database)
    json_library = CanonicalLibrary(root=root).load()
    sqlite_library = SQLiteCanonicalLibrary.from_path(database, root=root)
    return json_library, sqlite_library


def _transport_patch():
    return (
        patch("bhf_web.services.unified_research.ArchaeologyService", _EmptyArchaeology),
        patch("bhf_web.services.unified_research.get_biblical_place_markers", return_value=[]),
        patch("bhf_web.services.unified_research.get_map_routes", return_value=[]),
        patch("bhf_web.services.unified_research.public_observations", return_value=[]),
    )


@pytest.mark.parametrize(
    "query",
    [
        {"scope": "all", "limit": 20},
        {"scope": "all", "query": "Psalm 82", "limit": 20},
        {"scope": "all", "reference": "Psalm 82:1", "limit": 20},
        {"scope": "all", "subject": "biblical_geography", "limit": 20},
        {"scope": "all", "source": "canonical_knowledge_library", "limit": 1},
    ],
)
def test_unified_research_json_and_sqlite_results_are_equivalent(
    tmp_path: Path,
    query: dict[str, object],
) -> None:
    json_library, sqlite_library = _canonical_equivalence_fixture(tmp_path)
    patches = _transport_patch()
    try:
        with patches[0], patches[1], patches[2], patches[3]:
            json_result = _service(json_library).search(**query)
            sqlite_result = _service(sqlite_library).search(**query)
    finally:
        sqlite_library.close()

    left = json.dumps(json_result, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    right = json.dumps(sqlite_result, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    assert right == left
    assert sqlite_result["known_matching_records"] >= 1
    if query.get("limit") == 1 and sqlite_result["known_matching_records"] > 1:
        assert sqlite_result["pagination"]["has_more"] is True
        assert sqlite_result["pagination"]["next_cursor"]


def test_sqlite_catalogue_cache_reuses_records_and_search_text(tmp_path: Path) -> None:
    _, sqlite_library = _canonical_equivalence_fixture(tmp_path)
    service = _service(sqlite_library)
    patches = _transport_patch()
    try:
        with patches[0], patches[1], patches[2], patches[3]:
            reference = service.search(scope="all", query="Psalm 82", limit=20)
            first = service.search(scope="all", query="Second", limit=20)
            second = service.search(scope="all", query="Second", limit=20)
    finally:
        sqlite_library.close()
    assert reference["known_matching_records"] >= 1
    assert second["results"] == first["results"]
    assert second["facets"] == first["facets"]
    assert len(service._canonical_record_ids) >= 3
    assert service._canonical_search_cache
    assert service._canonical_reference_cache
