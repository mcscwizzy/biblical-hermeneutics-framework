from __future__ import annotations

from unittest.mock import patch

from bhf_agent.archaeology_service import ArchaeologyService
from bhf_agent.archaeology_validation import validate_cross_domain_archaeology_relationships
from bhf_agent.ckl import load_canonical_library
from bhf_agent.study_db import initialize_database
from tests.support.study_db import initialized_database


def test_archaeology_service_browses_and_resolves_cross_domain_links(tmp_path) -> None:
    database = tmp_path / "study.sqlite"
    initialized_database(database)
    service = ArchaeologyService(database)

    records = service.search("Pilate", biblical_book="Matthew")
    assert [record["id"] for record in records] == ["pilate-stone"]
    alias_records = service.search("Pilate", biblical_book="Matt")
    assert [record["id"] for record in alias_records] == ["pilate-stone"]
    compact_records = service.search(
        "Pilate",
        biblical_book="Matthew",
        include_media=False,
    )
    assert compact_records[0]["media"] == []
    assert compact_records[0]["primary_media"] is None
    detail = service.get_item("pilate-stone")
    assert detail["source"]["id"]
    assert detail["source"]["label"]
    assert detail["source"]["url"] == detail["source_url"]
    gallio_source = service.get_item("gallio-inscription")["source"]
    assert gallio_source["url"].startswith("https://")
    assert any(link["ckl_object_id"] == "pontius-pilate" for link in detail["related_ckl"])
    assert service.catalog_count() >= 75
    assert any(record["id"] == "pilate-stone" for record in service.related_to_ckl("pontius-pilate"))


def test_cross_domain_archaeology_links_validate_against_ckl(tmp_path) -> None:
    database = tmp_path / "study.sqlite"
    initialized_database(database)
    validate_cross_domain_archaeology_relationships(
        load_canonical_library().objects_by_id.values(), path=database
    )


def test_archaeology_search_offset_pages_the_full_catalog_deterministically(tmp_path) -> None:
    service = ArchaeologyService(tmp_path / "study.sqlite")
    items = [
        {
            "id": f"record-{index:03d}", "name": f"Record {index:03d}", "item_type": "inscription",
            "period": "Iron Age", "why_it_matters": "Catalog item", "site_id": "",
            "scripture_links": [{"book": "Psalm", "chapter": 82, "verse_start": 1, "verse_end": 8}], "media": [],
        }
        for index in range(123)
    ]
    with patch("bhf_agent.archaeology_service.list_archaeology_sites", return_value=[]), patch(
        "bhf_agent.archaeology_service.list_archaeology_items", return_value=items
    ):
        first = service.search(limit=100, offset=0, include_media=False)
        second = service.search(limit=100, offset=100, include_media=False)

    identities = [record["id"] for record in [*first, *second]]
    assert len(first) == 100
    assert len(second) == 23
    assert identities == [f"record-{index:03d}" for index in range(123)]
