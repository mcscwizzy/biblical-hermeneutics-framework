from __future__ import annotations

import sqlite3

from bhf_agent.archaeology import LICENSE_NOT_RECORDED, normalize_source_metadata
from bhf_agent.archaeology_resolver import resolve_archaeology_evidence
from bhf_agent.archaeology_service import ArchaeologyService
from bhf_agent.study_db import initialize_database, list_archaeology_items, list_sources
from tests.support.study_db import initialized_database


def _items(path) -> dict[str, dict]:
    return {item["id"]: item for item in list_archaeology_items(path=path)}


def test_siloam_provenance_distinguishes_louvre_cast_from_istanbul_original(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)
    item = _items(path)["siloam-inscription"]

    assert "plaster cast" in item["source_name"].lower()
    assert "louvre" in item["source_name"].lower()
    assert "AO 1310" in item["source_name"]
    assert item["evidence_details"]["current_location"] == "Istanbul Archaeological Museums"
    assert "Louvre" not in item["evidence_details"]["current_location"]
    assert item["source_type"] == "Museum catalog"
    assert item["license"] == LICENSE_NOT_RECORDED
    assert "not the original" in item["notes"]
    references = item["evidence_details"]["external_references"]
    replica = next(ref for ref in references if "replica" in ref["label"].lower())
    assert replica["scope"]
    assert "Istanbul Archaeological Museum" in replica["scope"]
    assert all(ref["license"] == LICENSE_NOT_RECORDED for ref in references)


def test_dead_sea_scrolls_sources_state_scope_and_limits(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)
    item = _items(path)["dead-sea-scrolls"]

    assert "overview" in item["source_name"].lower()
    assert "general collection background" in item["notes"]
    assert "not an object-level catalogue" in item["notes"]
    assert "Radiocarbon testing covers selected manuscripts" in item["evidence_details"]["scholarly_context"]
    references = item["evidence_details"]["external_references"]
    urls = {ref["url"] for ref in references}
    assert "https://www.deadseascrolls.org.il/learn-about-the-scrolls/discovery-sites" in urls
    assert "https://www.deadseascrolls.org.il/learn-about-the-scrolls/languages-and-scripts?locale=en_US" in urls
    assert any("radiocarbon-dating-of-fourteen-dead-sea-scrolls" in url for url in urls)
    for ref in references:
        assert ref["source_type"]
        assert ref["license"] == LICENSE_NOT_RECORDED
        assert ref["scope"]


def test_source_type_and_license_are_separate_and_unknown_license_is_explicit(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    assert normalize_source_metadata(None, "Museum catalog") == ("Museum catalog", LICENSE_NOT_RECORDED)
    assert normalize_source_metadata("Institutional source", "") == ("Institutional source", LICENSE_NOT_RECORDED)
    assert normalize_source_metadata("Research data repository", "CC BY 4.0") == (
        "Research data repository",
        "CC BY 4.0",
    )
    items = _items(path)
    assert items["pilate-stone"]["source_type"] == "Institutional source"
    assert items["pilate-stone"]["license"] == LICENSE_NOT_RECORDED
    assert items["tel-dan-stele"]["source_type"] == "Scholarly publication"
    assert items["sennacherib-battle-relief"]["source_type"] == "Museum catalog"
    assert items["sennacherib-battle-relief"]["license"] == "Public Domain / Met Open Access"

    legacy_labels = {
        "Institutional source",
        "Institutional project page",
        "Scholarly publication",
        "Peer-reviewed research",
        "Museum catalog",
        "Excavation report",
        "Institutional catalog",
        "Local curated data",
    }
    for item in items.values():
        assert item["license"] not in legacy_labels
    for source in list_sources(path=path):
        assert source["license"] not in legacy_labels
        assert "source_type" in source

    detail = ArchaeologyService(path).get_item("pilate-stone")
    assert detail["source"]["source_type"] == "Institutional source"
    assert detail["source"]["license"] == LICENSE_NOT_RECORDED
    card = resolve_archaeology_evidence(book="Matthew", chapter=27, verse_start=2, verse_end=2, path=path)
    pilate = next(item for item in card["archaeological_items"] if item["id"] == "pilate-stone")
    assert pilate["source"]["source_type"] == "Institutional source"
    assert pilate["source"]["license"] == LICENSE_NOT_RECORDED


def test_schema37_upgrade_applies_38_then_39_and_preserves_removed_and_lachish_links(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)
    with sqlite3.connect(path) as connection:
        for table in ("archaeology_sites", "archaeology_items", "sources"):
            connection.execute(f"ALTER TABLE {table} DROP COLUMN source_type")
        connection.execute(
            "UPDATE archaeology_items SET license='Institutional source', source_name='stale', source_url='' WHERE id='pilate-stone'"
        )
        connection.execute("UPDATE archaeology_sites SET license='Local curated data' WHERE source_name='BHF curated local seed'")
        connection.execute("DELETE FROM schema_migrations WHERE version IN (38, 39)")
        connection.execute(
            "INSERT INTO archaeology_scripture_links (id, item_id, book, chapter, verse_start, verse_end, relationship_type, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("asl-ekron-inscription-samuel-1", "ekron-dedicatory-inscription", "1 Samuel", 27, 1, 12, "historical_context", "stale"),
        )
        connection.execute(
            "INSERT INTO archaeology_scripture_links (id, item_id, book, chapter, verse_start, verse_end, relationship_type, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("asl-lachish-1", "lachish-letters", "2 Kings", 18, 13, 37, "historical_context", "stale"),
        )

    initialize_database(path)

    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0] == 39
        pilate = connection.execute(
            "SELECT source_name, source_url, source_type, license FROM archaeology_items WHERE id='pilate-stone'"
        ).fetchone()
        assert pilate == (
            "The Israel Museum, Jerusalem",
            "https://www.imj.org.il/en/collections/395572",
            "Institutional source",
            LICENSE_NOT_RECORDED,
        )
        assert connection.execute(
            "SELECT COUNT(*) FROM archaeology_scripture_links WHERE id IN (?, ?)",
            ("asl-ekron-inscription-samuel-1", "asl-lachish-1"),
        ).fetchone()[0] == 0
        assert connection.execute(
            "SELECT COUNT(*) FROM archaeology_scripture_links WHERE id='asl-lachish-2'"
        ).fetchone()[0] == 1
        assert connection.execute(
            "SELECT COUNT(*) FROM archaeology_sites WHERE source_type=''"
        ).fetchone()[0] == 0


def test_seed_refresh_is_authoritative_but_preserves_user_data_and_missing_metadata(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)
    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE archaeology_items SET notes='stale note', source_type='stale type' WHERE id='pilate-stone'"
        )
        connection.execute(
            "UPDATE archaeology_items SET source_name='Reviewed object source', source_url='https://example.org/black', source_type='Museum catalog', license='Not recorded' WHERE id='black-obelisk'"
        )
        connection.execute(
            "INSERT INTO archaeology_items (id, site_id, name, item_type, period, periods, relationship, why_it_matters, bhf_caution, confidence, confidence_rank, source_name, source_url, source_type, license, notes, evidence_details) VALUES ('user-custom-item', 'jerusalem-archaeology', 'User Custom Item', 'note', 'Roman period', '[]', 'custom', 'custom relevance', '', 'likely', 3, 'User Source', 'https://example.org/user', 'Personal record', 'All rights reserved', 'user note', '{}')"
        )
        connection.execute(
            "INSERT INTO archaeology_scripture_links (id, item_id, book, chapter, verse_start, verse_end, relationship_type, notes) VALUES ('custom-link-1', 'pilate-stone', 'Jude', 1, 1, 1, 'historical_context', 'custom link')"
        )
        connection.execute("DELETE FROM schema_migrations WHERE version = 39")

    initialize_database(path)

    items = _items(path)
    assert items["pilate-stone"]["notes"] != "stale note"
    assert items["pilate-stone"]["source_type"] == "Institutional source"
    assert items["black-obelisk"]["source_name"] == "Reviewed object source"
    assert items["black-obelisk"]["source_url"] == "https://example.org/black"
    assert items["black-obelisk"]["source_type"] == "Museum catalog"
    custom = items["user-custom-item"]
    assert custom["name"] == "User Custom Item"
    assert custom["source_name"] == "User Source"
    assert custom["source_type"] == "Personal record"
    assert custom["license"] == "All rights reserved"
    links = items["pilate-stone"]["scripture_links"]
    assert any(link["id"] == "custom-link-1" for link in links)

    before = {
        item_id: (
            item["source_name"],
            item["source_url"],
            item["source_type"],
            item["license"],
            item["notes"],
        )
        for item_id, item in items.items()
    }
    initialize_database(path)
    after = {
        item_id: (
            item["source_name"],
            item["source_url"],
            item["source_type"],
            item["license"],
            item["notes"],
        )
        for item_id, item in _items(path).items()
    }
    assert before == after


def test_removed_scripture_links_are_not_reintroduced_by_repeated_initialization(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)
    initialize_database(path)
    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM archaeology_scripture_links WHERE id IN (?, ?)",
            ("asl-ekron-inscription-samuel-1", "asl-lachish-1"),
        ).fetchone()[0] == 0
        assert connection.execute(
            "SELECT COUNT(*) FROM archaeology_scripture_links WHERE id='asl-lachish-2'"
        ).fetchone()[0] == 1


def test_textual_witness_uses_direct_textual_witness_label(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)
    result = resolve_archaeology_evidence(
        book="Numbers", chapter=6, verse_start=24, verse_end=26, path=path
    )
    card = next(item for item in result["archaeological_items"] if item["id"] == "ketef-hinnom-scrolls")
    assert card["biblical_relationship"] == "textual_witness"
    assert card["relationship_label"] == "Textual witness"
    assert card["evidence_role"] == "passage_evidence"
    assert card["evidence_role_label"] == "Direct textual witness"


def test_multiple_overlapping_links_choose_most_specific_relationship_deterministically(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO archaeology_scripture_links (id, item_id, book, chapter, verse_start, verse_end, relationship_type, notes) VALUES ('custom-aaa-comparative', 'pilate-stone', 'Matthew', 27, 2, 2, 'comparative_context', 'lower priority')"
        )
        connection.execute(
            "INSERT INTO archaeology_scripture_links (id, item_id, book, chapter, verse_start, verse_end, relationship_type, notes) VALUES ('custom-zzz-direct', 'pilate-stone', 'Matthew', 27, 2, 2, 'direct_context', 'higher priority')"
        )
        connection.execute(
            "INSERT INTO archaeology_scripture_links (id, item_id, book, chapter, verse_start, verse_end, relationship_type, notes) VALUES ('custom-aaa-unknown', 'pilate-stone', 'Matthew', 27, 2, 2, 'unreviewed_relationship', 'unknown')"
        )

    first = resolve_archaeology_evidence(
        book="Matthew", chapter=27, verse_start=2, verse_end=2, path=path
    )
    second = resolve_archaeology_evidence(
        book="Matthew", chapter=27, verse_start=2, verse_end=2, path=path
    )
    first_card = next(item for item in first["archaeological_items"] if item["id"] == "pilate-stone")
    second_card = next(item for item in second["archaeological_items"] if item["id"] == "pilate-stone")
    assert first_card["biblical_relationship"] == "direct_context"
    assert first_card["biblical_relationship"] == second_card["biblical_relationship"]
    assert first_card["matched_scripture_links"] == second_card["matched_scripture_links"]


def test_unknown_relationship_type_keeps_safe_fallback(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO archaeology_scripture_links (id, item_id, book, chapter, verse_start, verse_end, relationship_type, notes) VALUES ('custom-unknown-link', 'capernaum-excavations', 'John', 1, 1, 1, 'unreviewed_relationship', 'unknown type')"
        )
    result = resolve_archaeology_evidence(
        book="John", chapter=1, verse_start=1, verse_end=1, path=path
    )
    card = next(item for item in result["archaeological_items"] if item["id"] == "capernaum-excavations")
    assert card["biblical_relationship"] == "unreviewed_relationship"
    assert card["relationship_label"] == "Unreviewed relationship"
    assert card["relationship_definition"]
    assert card["evidence_role"] == "linked_context"
