from __future__ import annotations

import json
import sqlite3
from unittest.mock import patch

import pytest

import bhf_agent.archaeology_resolver as archaeology_resolver
from bhf_agent.archaeology_resolver import resolve_archaeology_evidence
from bhf_agent.study_db import initialize_database, list_archaeology_items
from tests.support.study_db import initialized_database


def test_exact_scripture_links_are_ranked_and_bounded(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    result = resolve_archaeology_evidence(
        book="John",
        chapter=9,
        verse_start=7,
        verse_end=11,
        passage_text="Then he sent him away to the pool of Siloam.",
        path=path,
    )

    assert result["reference"] == "John 9:7-11"
    assert result["archaeological_items"][0]["id"] == "pool-of-siloam"
    assert result["archaeological_items"][0]["biblical_relationship"] == "direct_context"
    assert result["archaeological_items"][0]["coordinates"]["latitude"] is not None
    assert len(result["archaeological_items"]) <= 8


def test_passage_resolver_offsets_preserve_all_matches_without_gaps(tmp_path) -> None:
    items = [
        {
            "id": f"item-{index:03d}", "name": f"Item {index:03d}",
            "confidence_rank": index % 3,
            "scripture_links": [{
                "book": "Psalm", "chapter": 82, "verse_start": 1, "verse_end": 8,
                "relationship_type": "historical_context", "notes": "Recorded relationship",
            }],
        }
        for index in range(123)
    ]
    with patch("bhf_agent.archaeology_resolver.list_archaeology_sites", return_value=[]), patch(
        "bhf_agent.archaeology_resolver.list_archaeology_items", return_value=items
    ):
        first = resolve_archaeology_evidence(book="Psalm", chapter=82, path=tmp_path / "unused.sqlite", limit=100)
        second = resolve_archaeology_evidence(book="Psalm", chapter=82, path=tmp_path / "unused.sqlite", limit=100, offset=100)

    identities = [item["id"] for item in [*first["archaeological_items"], *second["archaeological_items"]]]
    assert len(first["archaeological_items"]) == 100
    assert first["total_match_count"] == second["total_match_count"] == 123
    assert first["has_more"] is True
    assert second["has_more"] is False
    assert len(identities) == len(set(identities)) == 123


def test_passage_cards_expose_only_the_recorded_links_that_match_the_selected_range(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    john = resolve_archaeology_evidence(
        book="John", chapter=9, verse_start=7, verse_end=11, path=path
    )
    kings = resolve_archaeology_evidence(
        book="2 Kings", chapter=20, verse_start=20, verse_end=20, path=path
    )

    john_card = john["archaeological_items"][0]
    assert john_card["id"] == "pool-of-siloam"
    assert john_card["matched_scripture_links"] == [
        {
            "id": "asl-siloam-pool-1",
            "book": "John",
            "chapter": 9,
            "verse_start": 7,
            "verse_end": 11,
            "relationship_type": "direct_context",
            "notes": "The pool appears directly in the passage.",
        }
    ]
    assert {item["id"]: item["matched_scripture_links"] for item in kings["archaeological_items"]} == {
        "hezekiahs-tunnel-item": [{"id": "asl-tunnel-1", "book": "2 Kings", "chapter": 20, "verse_start": 20, "verse_end": 20, "relationship_type": "direct_context", "notes": "The tunnel provides the archaeological setting for the verse."}],
        "siloam-inscription": [{"id": "asl-siloam-1", "book": "2 Kings", "chapter": 20, "verse_start": 20, "verse_end": 20, "relationship_type": "direct_context", "notes": "Pairs naturally with the tunnel and water-system setting."}],
    }


def test_removed_broad_links_do_not_return_misleading_passage_evidence(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    samuel = resolve_archaeology_evidence(book="1 Samuel", chapter=27, path=path)
    assert "ekron-dedicatory-inscription" not in {
        item["id"] for item in samuel["archaeological_items"]
    }
    kings = resolve_archaeology_evidence(book="2 Kings", chapter=18, path=path)
    assert "lachish-letters" not in {
        item["id"] for item in kings["archaeological_items"]
    }
    lachish_link = resolve_archaeology_evidence(
        book="Jeremiah", chapter=34, verse_start=7, verse_end=7, path=path
    )
    assert "lachish-letters" in {
        item["id"] for item in lachish_link["archaeological_items"]
    }


def test_reviewed_weak_provenance_records_have_object_level_sources(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    items = {item["id"]: item for item in list_archaeology_items(path=path)}
    for item_id in (
        "cyrus-cylinder",
        "dead-sea-scrolls",
        "hezekiahs-tunnel-item",
        "lachish-letters",
        "mesha-stele",
        "pilate-stone",
        "pool-of-bethesda",
        "pool-of-siloam",
        "siloam-inscription",
        "tel-dan-stele",
    ):
        assert items[item_id]["source_url"].startswith("https://")
        assert items[item_id]["source_name"] != "BHF curated local seed"
        assert items[item_id]["evidence_details"]["external_references"]


def test_evidence_role_is_derived_without_changing_evidence_scope(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    direct = resolve_archaeology_evidence(
        book="John", chapter=9, verse_start=7, verse_end=11, path=path
    )["archaeological_items"][0]
    comparative = resolve_archaeology_evidence(
        book="Genesis", chapter=12, verse_start=1, verse_end=9, path=path
    )["archaeological_items"]
    comparative_card = next(item for item in comparative if item["id"] == "mari-tablets")

    assert direct["evidence_scope"] == "passage_linked"
    assert direct["evidence_role"] == "passage_evidence"
    assert comparative_card["evidence_scope"] == "passage_linked"
    assert comparative_card["evidence_role"] == "linked_context"
    assert comparative_card["evidence_role_label"] == "Linked historical and cultural context"


def test_sennacherib_relief_is_linked_comparative_context(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    result = resolve_archaeology_evidence(book="Isaiah", chapter=36, path=path)
    card = next(
        item for item in result["archaeological_items"]
        if item["id"] == "sennacherib-battle-relief"
    )
    assert card["biblical_relationship"] == "comparative_context"
    assert card["evidence_role"] == "linked_context"


def test_broad_uncertain_period_alone_does_not_create_related_context(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE archaeology_items SET periods = ? WHERE id IN (?, ?)",
            (json.dumps(["Broad / uncertain period"]), "pool-of-siloam", "ebla-archives"),
        )
    result = resolve_archaeology_evidence(
        book="John", chapter=9, verse_start=7, verse_end=11, path=path
    )
    assert "ebla-archives" not in {
        item["id"] for item in result["related_context_items"]
    }


def test_v38_upsert_synchronizes_reviewed_item_metadata(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE archaeology_items SET source_url = '', source_name = 'stale', notes = 'stale note' WHERE id = ?",
            ("pilate-stone",),
        )
        connection.execute("DELETE FROM schema_migrations WHERE version = 38")
    initialize_database(path)
    item = next(item for item in list_archaeology_items(path=path) if item["id"] == "pilate-stone")
    assert item["source_url"] == "https://www.imj.org.il/en/collections/395572"
    assert item["source_name"] != "stale"
    assert item["notes"] != "stale note"


def test_chapter_without_recorded_links_returns_no_passage_evidence(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    result = resolve_archaeology_evidence(book="Jeremiah", chapter=32, path=path)

    assert result["archaeological_items"] == []
    assert result["empty_state"] is True
    assert result["empty_reason"] == "no_linked_records"
    assert result["related_context_items"] == []
    assert result["context_empty_state"] is True
    assert result["context_empty_reason"] == "no_linked_record_anchor"


def test_related_context_records_stay_separate_from_passage_evidence(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    john = resolve_archaeology_evidence(
        book="John", chapter=9, verse_start=7, verse_end=11, path=path
    )
    linked_ids = {item["id"] for item in john["archaeological_items"]}
    assert linked_ids == {"pool-of-siloam"}
    assert john["related_context_items"]
    assert john["context_match_count"] == len(john["related_context_items"])
    for item in john["related_context_items"]:
        assert item["evidence_scope"] == "related_context"
        assert item["id"] not in linked_ids
        assert item["matched_scripture_links"] == []
        assert item["scripture_references"] == []
        assert item["context_basis"]
        assert item["relationship_label"] == "Related historical and cultural context"
        assert "not linked to this passage" in item["relationship_definition"]

    acts = resolve_archaeology_evidence(
        book="Acts", chapter=18, verse_start=12, verse_end=17, path=path
    )
    assert acts["related_context_items"]
    assert any(
        any(basis.startswith("Shares the site Corinth ") for basis in item["context_basis"])
        for item in acts["related_context_items"]
    )
    linked_acts_ids = {item["id"] for item in acts["archaeological_items"]}
    assert all(item["id"] not in linked_acts_ids for item in acts["related_context_items"])


def test_empty_catalog_reports_catalog_empty_reason(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)
    with sqlite3.connect(path) as connection:
        connection.execute("DELETE FROM archaeology_media")
        connection.execute("DELETE FROM archaeology_scripture_links")
        connection.execute("DELETE FROM archaeology_ckl_links")
        connection.execute("DELETE FROM archaeology_items")
        connection.execute("DELETE FROM archaeology_sites")

    result = resolve_archaeology_evidence(book="John", chapter=9, path=path)

    assert result["archaeological_items"] == []
    assert result["related_context_items"] == []
    assert result["empty_state"] is True
    assert result["empty_reason"] == "catalog_empty"
    assert result["context_empty_reason"] == "catalog_empty"


@pytest.mark.parametrize(
    ("book", "chapter", "start", "end", "item_id", "expected_label"),
    [
        ("Acts", 18, 12, 17, "gallio-inscription", "Historical context"),
        ("Genesis", 12, 1, 9, "mari-tablets", "Comparative historical context"),
        ("Judges", 14, 1, 5, "timnah-excavations", "Possible association"),
        ("Isaiah", 22, 15, 16, "silwan-tombs", "Disputed association"),
    ],
)
def test_recorded_relationships_expose_plain_meaning(
    tmp_path, book, chapter, start, end, item_id, expected_label
) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    result = resolve_archaeology_evidence(
        book=book, chapter=chapter, verse_start=start, verse_end=end, path=path
    )
    card = next(item for item in result["archaeological_items"] if item["id"] == item_id)

    assert card["relationship_label"] == expected_label
    assert card["relationship_definition"]
    assert card["evidence_scope"] == "passage_linked"


def test_name_in_passage_without_recorded_link_is_not_passage_evidence(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    result = resolve_archaeology_evidence(
        book="John",
        chapter=1,
        passage_text="In Jerusalem near the pool of Siloam and the Temple Mount.",
        path=path,
    )

    assert result["archaeological_items"] == []
    assert result["empty_state"] is True


def test_passage_resolution_does_not_expand_unused_site_details(tmp_path, monkeypatch) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)
    original_list_sites = archaeology_resolver.list_archaeology_sites
    site_query_options: list[dict[str, object]] = []

    def observe_site_query(*, path, **options):
        site_query_options.append(dict(options))
        return original_list_sites(path=path, **options)

    monkeypatch.setattr(archaeology_resolver, "list_archaeology_sites", observe_site_query)
    result = resolve_archaeology_evidence(
        book="John",
        chapter=9,
        verse_start=7,
        verse_end=11,
        path=path,
    )

    assert site_query_options == [{"include_details": False}]
    card = next(item for item in result["archaeological_items"] if item["id"] == "pool-of-siloam")
    assert card["scripture_references"] == ["John 9:7-11"]
    assert card["source"]["id"]
    assert card["media"]


def test_chapter_and_verse_range_resolution_use_link_overlap(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    chapter = resolve_archaeology_evidence(book="2 Kings", chapter=20, path=path)
    verse_range = resolve_archaeology_evidence(
        book="2 Kings", chapter=20, verse_start=20, verse_end=20, path=path
    )

    chapter_ids = {item["id"] for item in chapter["archaeological_items"]}
    range_ids = {item["id"] for item in verse_range["archaeological_items"]}
    assert {"siloam-inscription", "hezekiahs-tunnel-item"}.issubset(chapter_ids)
    assert range_ids == {"siloam-inscription", "hezekiahs-tunnel-item"}


def test_generic_terms_do_not_create_archaeology_matches(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    result = resolve_archaeology_evidence(
        book="John",
        chapter=1,
        verse_start=1,
        verse_end=5,
        passage_text="The king went into the city and saw a stone.",
        path=path,
    )

    assert result["archaeological_items"] == []
    assert result["empty_state"] is True


def test_enriched_records_keep_evidence_and_passage_relevance_distinct(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    items = list_archaeology_items(path=path)
    assert len(items) >= 20
    result = resolve_archaeology_evidence(
        book="John", chapter=9, verse_start=7, verse_end=11, path=path
    )
    card = result["archaeological_items"][0]

    assert card["id"] == "pool-of-siloam"
    assert card["description"]
    assert card["biblical_relevance"]
    assert card["description"] != card["significance"]
    assert card["discovery_context"]
    assert card["evidence_summary"]
    assert card["cautions"]
    assert card["media"]


def test_seeded_media_covers_major_ot_and_nt_archaeology_examples(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    media_by_id = {
        item["id"]: item["media"]
        for item in list_archaeology_items(path=path)
    }

    for item_id in (
        "tel-dan-stele",
        "siloam-inscription",
        "pool-of-siloam",
        "pool-of-bethesda",
        "caesarea-maritima-excavations",
        "capernaum-excavations",
    ):
        assert media_by_id[item_id]
        assert media_by_id[item_id][0]["source_url"].startswith("https://commons.wikimedia.org/")
        assert media_by_id[item_id][0]["can_redistribute"] is True


def test_open_context_provenance_is_exposed_as_reviewed_evidence_metadata(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    result = resolve_archaeology_evidence(
        book="2 Kings", chapter=9, verse_start=14, verse_end=15, path=path
    )
    card = next(
        item for item in result["archaeological_items"]
        if item["id"] == "black-obelisk"
    )

    assert card["evidence_sources"] == [
        {
            "label": "Open Context: Iraq Heritage Program (Nimrud/Calah provenance)",
            "url": "https://opencontext.org/projects/b0a915f3-43cd-1d81-cc89-043d7e11e7c9",
            "source_type": "Research data repository",
            "license": "CC BY 4.0",
            "record_id": "b0a915f3-43cd-1d81-cc89-043d7e11e7c9",
        }
    ]


def test_cross_period_corpus_expansion_keeps_links_specific_and_caveated(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    items = {item["id"]: item for item in list_archaeology_items(path=path)}
    assert len(items) >= 30
    for item_id in (
        "merneptah-stele",
        "shoshenq-karnak-relief",
        "arad-ostraca",
        "temple-warning-inscription",
        "gallio-inscription",
    ):
        assert items[item_id]["evidence_details"]["interpretive_caution"]
        assert items[item_id]["source_url"].startswith("https://")

    acts = resolve_archaeology_evidence(
        book="Acts", chapter=18, verse_start=12, verse_end=17, path=path
    )
    gallio = next(item for item in acts["archaeological_items"] if item["id"] == "gallio-inscription")
    assert gallio["biblical_relationship"] == "historical_context"
    assert "does not mention Paul" in gallio["interpretive_caution"]


def test_babylon_context_is_upgraded_from_text_first_to_reviewed_media(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    with sqlite3.connect(path) as connection:
        connection.execute(
            "DELETE FROM archaeology_scripture_links WHERE item_id = ?",
            ("babylon-ishtar-gate-context",),
        )
        connection.execute(
            "DELETE FROM archaeology_items WHERE id = ?",
            ("babylon-ishtar-gate-context",),
        )
        connection.execute("DELETE FROM archaeology_sites WHERE id = ?", ("babylon",))
        connection.execute("DELETE FROM schema_migrations WHERE version = 32")
        connection.execute("DELETE FROM schema_migrations WHERE version = 33")

    initialize_database(path)
    item = next(
        item
        for item in list_archaeology_items(path=path)
        if item["id"] == "babylon-ishtar-gate-context"
    )
    assert item["site_id"] == "babylon"
    assert {record["id"] for record in item["media"]} == {"wm-babylon-ishtar-gate-1932"}
    assert item["evidence_details"]["interpretive_caution"]

    result = resolve_archaeology_evidence(
        book="Daniel", chapter=1, verse_start=1, verse_end=7, path=path
    )
    card = next(
        candidate
        for candidate in result["archaeological_items"]
        if candidate["id"] == "babylon-ishtar-gate-context"
    )
    assert card["biblical_relationship"] == "historical_setting"
    assert {record["id"] for record in card["media"]} == {"wm-babylon-ishtar-gate-1932"}


def test_cross_period_records_have_reviewed_reusable_media(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    items = {item["id"]: item for item in list_archaeology_items(path=path)}
    assert sum(len(item["media"]) for item in items.values()) >= 20
    expected_media = {
        "merneptah-stele": "wm-merneptah-stele",
        "shoshenq-karnak-relief": "wm-shoshenq-karnak-relief",
        "arad-ostraca": "wm-arad-ostracon-18",
        "temple-warning-inscription": "wm-temple-warning-inscription",
        "gallio-inscription": "wm-gallio-inscription",
    }
    for item_id, media_id in expected_media.items():
        media = next(record for record in items[item_id]["media"] if record["id"] == media_id)
        assert media["source_url"].startswith("https://commons.wikimedia.org/")
        assert media["can_redistribute"] is True
        assert media["can_cache"] is True
        assert media["attribution_text"]


def test_every_seeded_archaeology_record_has_reviewed_image_attribution(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    items = list_archaeology_items(path=path)

    assert items
    assert all(item["media"] for item in items)
    assert all(item["media"][0]["image_url"] for item in items)
    assert all(item["media"][0]["attribution_text"] for item in items)


def test_v20_backfills_cross_period_corpus_for_existing_database(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    item_ids = (
        "merneptah-stele",
        "shoshenq-karnak-relief",
        "arad-ostraca",
        "temple-warning-inscription",
        "gallio-inscription",
    )
    with sqlite3.connect(path) as connection:
        placeholders = ", ".join("?" for _ in item_ids)
        connection.execute(
            f"DELETE FROM archaeology_scripture_links WHERE item_id IN ({placeholders})",
            item_ids,
        )
        connection.execute(
            f"DELETE FROM archaeology_items WHERE id IN ({placeholders})",
            item_ids,
        )
        connection.execute(
            "DELETE FROM archaeology_sites WHERE id IN (?, ?, ?, ?)",
            ("thebes", "karnak", "arad", "delphi"),
        )
        connection.execute("DELETE FROM schema_migrations WHERE version = 20")

    initialize_database(path)
    restored_ids = {item["id"] for item in list_archaeology_items(path=path)}
    assert set(item_ids).issubset(restored_ids)


def test_v21_backfills_reviewed_cross_period_media_for_existing_database(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    media_ids = (
        "wm-merneptah-stele",
        "wm-shoshenq-karnak-relief",
        "wm-arad-ostracon-18",
        "wm-temple-warning-inscription",
        "wm-gallio-inscription",
    )
    with sqlite3.connect(path) as connection:
        placeholders = ", ".join("?" for _ in media_ids)
        connection.execute(f"DELETE FROM archaeology_media WHERE id IN ({placeholders})", media_ids)
        connection.execute(
            "UPDATE archaeology_items SET notes = 'stale text-only note' WHERE id = ?",
            ("merneptah-stele",),
        )
        connection.execute("DELETE FROM schema_migrations WHERE version = 21")

    initialize_database(path)
    items = {item["id"]: item for item in list_archaeology_items(path=path)}
    restored_media_ids = {
        record["id"]
        for item in items.values()
        for record in item["media"]
    }
    assert set(media_ids).issubset(restored_media_ids)
    assert "text-only" not in items["merneptah-stele"]["notes"]


def test_v22_backfills_reviewed_taylor_prism_media_for_existing_database(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    with sqlite3.connect(path) as connection:
        connection.execute(
            "DELETE FROM archaeology_media WHERE id = ?",
            ("wm-sennacherib-taylor-prism",),
        )
        connection.execute(
            "UPDATE archaeology_items SET notes = 'stale text-only note' WHERE id = ?",
            ("sennacherib-prism",),
        )
        connection.execute("DELETE FROM schema_migrations WHERE version = 22")

    initialize_database(path)
    item = next(item for item in list_archaeology_items(path=path) if item["id"] == "sennacherib-prism")
    assert {record["id"] for record in item["media"]} == {"wm-sennacherib-taylor-prism"}
    assert item["media"][0]["rights_status"] == "public_domain"
    assert "text-only" not in item["notes"]


def test_v23_backfills_reviewed_pilate_stone_media_for_existing_database(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    with sqlite3.connect(path) as connection:
        connection.execute("DELETE FROM archaeology_media WHERE id = ?", ("wm-pilate-stone",))
        connection.execute(
            "UPDATE archaeology_items SET notes = 'stale text-only note' WHERE id = ?",
            ("pilate-stone",),
        )
        connection.execute("DELETE FROM schema_migrations WHERE version = 23")

    initialize_database(path)
    item = next(item for item in list_archaeology_items(path=path) if item["id"] == "pilate-stone")
    assert {record["id"] for record in item["media"]} == {"wm-pilate-stone"}
    assert item["media"][0]["rights_status"] == "cc0"
    assert "text-only" not in item["notes"]


def test_v24_backfills_reviewed_hezekiahs_tunnel_media_for_existing_database(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    with sqlite3.connect(path) as connection:
        connection.execute(
            "DELETE FROM archaeology_media WHERE id = ?",
            ("wm-hezekiahs-tunnel-conduit",),
        )
        connection.execute(
            "UPDATE archaeology_items SET notes = 'stale text-only note' WHERE id = ?",
            ("hezekiahs-tunnel-item",),
        )
        connection.execute("DELETE FROM schema_migrations WHERE version = 24")

    initialize_database(path)
    item = next(
        item
        for item in list_archaeology_items(path=path)
        if item["id"] == "hezekiahs-tunnel-item"
    )
    assert {record["id"] for record in item["media"]} == {"wm-hezekiahs-tunnel-conduit"}
    assert item["media"][0]["rights_status"] == "cc_by_sa"
    assert "text-only" not in item["notes"]


def test_v25_backfills_reviewed_lachish_letter_media_for_existing_database(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    with sqlite3.connect(path) as connection:
        connection.execute(
            "DELETE FROM archaeology_media WHERE id = ?",
            ("wm-lachish-letter-israel-museum",),
        )
        connection.execute(
            "UPDATE archaeology_items SET notes = 'stale text-only note' WHERE id = ?",
            ("lachish-letters",),
        )
        connection.execute("DELETE FROM schema_migrations WHERE version = 25")

    initialize_database(path)
    item = next(item for item in list_archaeology_items(path=path) if item["id"] == "lachish-letters")
    assert {record["id"] for record in item["media"]} == {"wm-lachish-letter-israel-museum"}
    assert item["media"][0]["rights_status"] == "cc0"
    assert "text-only" not in item["notes"]


def test_v26_backfills_reviewed_ketef_hinnom_media_for_existing_database(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    with sqlite3.connect(path) as connection:
        connection.execute(
            "DELETE FROM archaeology_media WHERE id = ?",
            ("wm-ketef-hinnom-scrolls",),
        )
        connection.execute(
            "UPDATE archaeology_items SET notes = 'stale text-only note' WHERE id = ?",
            ("ketef-hinnom-scrolls",),
        )
        connection.execute("DELETE FROM schema_migrations WHERE version = 26")

    initialize_database(path)
    item = next(
        item for item in list_archaeology_items(path=path) if item["id"] == "ketef-hinnom-scrolls"
    )
    assert {record["id"] for record in item["media"]} == {"wm-ketef-hinnom-scrolls"}
    assert item["media"][0]["rights_status"] == "cc_by_sa"
    assert "text-only" not in item["notes"]


def test_v27_backfills_reviewed_broad_wall_media_for_existing_database(tmp_path) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    with sqlite3.connect(path) as connection:
        connection.execute(
            "DELETE FROM archaeology_media WHERE id = ?",
            ("wm-jerusalem-broad-wall",),
        )
        connection.execute(
            "UPDATE archaeology_items SET notes = 'stale text-only note' WHERE id = ?",
            ("broad-wall-jerusalem",),
        )
        connection.execute("DELETE FROM schema_migrations WHERE version = 27")

    initialize_database(path)
    item = next(
        item for item in list_archaeology_items(path=path) if item["id"] == "broad-wall-jerusalem"
    )
    assert {record["id"] for record in item["media"]} == {"wm-jerusalem-broad-wall"}
    assert item["media"][0]["rights_status"] == "cc_by"
    assert "text-only" not in item["notes"]


@pytest.mark.parametrize(
    ("version", "item_id", "media_id", "rights_status"),
    [
        (28, "dead-sea-scrolls", "wm-dead-sea-scrolls-before-unraveled", "public_domain"),
        (29, "hazor-excavations", "wm-tel-hazor-zone-m4", "cc0"),
        (30, "megiddo-excavations", "wm-tel-megiddo-excavation", "cc_by"),
        (31, "city-of-david-excavations", "wm-city-of-david-excavation-site", "cc_by_sa"),
        (33, "babylon-ishtar-gate-context", "wm-babylon-ishtar-gate-1932", "public_domain"),
    ],
)
def test_remaining_reviewed_media_backfills_for_existing_database(
    tmp_path, version, item_id, media_id, rights_status
) -> None:
    path = tmp_path / "study.sqlite"
    initialized_database(path)

    with sqlite3.connect(path) as connection:
        connection.execute("DELETE FROM archaeology_media WHERE id = ?", (media_id,))
        connection.execute(
            "UPDATE archaeology_items SET notes = 'stale text-only note' WHERE id = ?",
            (item_id,),
        )
        connection.execute("DELETE FROM schema_migrations WHERE version = ?", (version,))

    initialize_database(path)
    item = next(item for item in list_archaeology_items(path=path) if item["id"] == item_id)
    assert {record["id"] for record in item["media"]} == {media_id}
    assert item["media"][0]["rights_status"] == rights_status
    assert "text-only" not in item["notes"]
