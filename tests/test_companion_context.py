import asyncio
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx

from bhf_agent.presentation import (
    DigDeeperAction,
    EvidenceBundle,
    EvidenceItem,
    GeneratedFrom,
    PresentationCard,
    PresentationEngine,
    PresentationPacket,
    PresentationProvider,
    PresentationResult,
    SQLitePresentationCache,
    deterministic_presentation,
)
from bhf_agent.study_actions import StudyActionResult
from bhf_agent.study_db import (
    SCHEMA_VERSION,
    initialize_database,
    list_archaeology_passage_summaries,
    list_passage_map_summaries,
)
from tests.support.study_db import initialized_database
from bhf_web.routes.study import register_study_routes
from bhf_web.services.companion_context import (
    CompanionContextService,
    _discovery_relationship_scope,
    _presentation_payload,
)
from bhf_web.services.web_helpers import build_ask_question, reader_context_from_form


class _Commentary:
    def __init__(self, entries=None):
        self.entries = list(entries or [])
        self.calls = []

    def lookup_passage(self, book, chapter, verse_start, verse_end):
        self.calls.append(("passage", book, chapter, verse_start, verse_end))
        return self.entries

    def lookup_chapter(self, book, chapter):
        self.calls.append(("chapter", book, chapter))
        return self.entries

    def count_passage(self, book, chapter, verse_start, verse_end):
        self.calls.append(("count_passage", book, chapter, verse_start, verse_end))
        return len(self.entries)

    def count_chapter(self, book, chapter):
        self.calls.append(("count_chapter", book, chapter))
        return len(self.entries)


class _WordRepository:
    def __init__(self, count):
        self.count = count
        self.calls = []

    def count_passage_words(self, book, chapter, verse_start, verse_end):
        self.calls.append((book, chapter, verse_start, verse_end))
        return self.count


class _WordService:
    def __init__(self, count):
        self.repository = _WordRepository(count)


class _CanonicalLibrary:
    def __init__(self, objects=None):
        self.objects = list(objects or [])
        self.objects_by_id = {
            str(getattr(item, "id", "")): item
            for item in self.objects
            if getattr(item, "id", None)
        }
        self.calls = []

    def retrieve_by_scripture_reference(self, reference, **options):
        self.calls.append((reference, options))
        return [SimpleNamespace(object=item, score=1.0) for item in self.objects]


def _canonical_objects():
    return [
        SimpleNamespace(
            id="jesus",
            title="Jesus",
            type="person",
            summary="Jesus speaks with the Samaritan woman.",
            cross_references=["John 3:16"],
            intertextuality=[],
            historical_context="Roman Judea",
            literary_context="Gospel dialogue",
            original_audience="Johannine audience",
            scripture_references=[{"reference": "John 4:23", "relationship": "direct"}],
        ),
        SimpleNamespace(
            id="worship",
            title="Worship",
            type="theme",
            summary="Worship in spirit and truth.",
            cross_references=["Romans 12:1"],
            intertextuality=["Psalm 95:6"],
            second_temple_context="Temple and Samaritan worship",
            covenantal_significance="New-covenant worship",
            scripture_references=[{"reference": "John 4:23", "relationship": "direct"}],
        ),
        SimpleNamespace(
            id="samaritan-mission",
            title="Samaritan Mission",
            type="event",
            summary="The good news reaches Samaria.",
            cross_references=["Acts 8:5"],
            intertextuality=[],
            timeline="First-century mission",
            date_ranges=["AD 30-40"],
            scripture_references=[{"reference": "John 4:23", "relationship": "direct"}],
        ),
    ]


class CompanionContextServiceTests(unittest.TestCase):
    def _service(
        self,
        *,
        commentary=None,
        word_count=9,
        objects=None,
        translations=2,
        presentation_engine=None,
    ):
        library = _CanonicalLibrary(_canonical_objects() if objects is None else objects)
        service = CompanionContextService(
            study_db_path="unused-study.sqlite",
            commentary_db_path="unused-commentary.sqlite",
            commentary_service=commentary or _Commentary([object(), object()]),
            word_study_service=_WordService(word_count),
            canonical_library_provider=lambda: library,
            translation_provider=lambda: [
                {"translation_id": f"translation-{index}", "installed": True}
                for index in range(translations)
            ],
            presentation_engine=presentation_engine,
        )
        return service, library

    @patch("bhf_web.services.companion_context.list_passage_map_summaries", return_value={})
    @patch("bhf_web.services.companion_context.list_archaeology_passage_summaries")
    def test_isaiah_discovery_keeps_authored_relationships_and_uncertainty(self, archaeology, maps):
        maps.return_value = {"places": [], "routes": []}
        objects = Path(__file__).resolve().parents[1] / "framework/canonical_library/objects"
        service, library = self._service(objects=[
            SimpleNamespace(**json.loads((objects / relative).read_text()))
            for relative in (
                "books/isaiah.json", "themes/temple-theme.json",
                "faq/what-is-holiness.json", "books/mark.json",
            )
        ])
        link = {
            "id": "test-archaeology-record",
            "title": "Test record",
            "item_type": "inscription",
            "summary": "Recorded historical context.",
            "relationship": "possible_association",
            "confidence": "low",
            "caution": "The identification is uncertain.",
            "verse_start": 1,
            "verse_end": 1,
        }
        archaeology.return_value = [link, dict(link), {**link, "relationship": "historical_context"}]
        result = service.build(book="Isaiah", chapter=6, verse_start=1, verse_end=8)
        discovery = result["passage_discovery"]
        self.assertEqual(discovery["status"], "complete")
        records = {item["id"]: item for item in discovery["records"]}
        self.assertNotIn("ckl:mark", records)
        temple = records["ckl:temple-theme"]
        self.assertEqual(temple["applicable_passage_anchors"], [{
            "reference": "Isaiah 6:1-8",
            "relationship": "supporting",
            "notes": "holy throne-room vision",
            "scope": "verse",
            "relationship_scope": "partial_chapter",
        }])
        self.assertIsNone(temple["evidence_category"])
        self.assertTrue(temple["human_review_required"])
        claim = records["ckl:isaiah#claim:isaiah-superscription-prophet"]
        self.assertEqual(claim["certainty"], "textually_explicit")
        self.assertEqual(claim["dispute_status"], "minor_scholarly_disagreement")
        self.assertEqual(claim["interpretation_state"], "disputed")
        self.assertTrue(claim["sources"])
        self.assertIsNone(claim["applicable_passage_anchors"][0].get("relationship"))
        curated = next(item for item in discovery["records"] if item["record_kind"] == "curated_relationship")
        self.assertEqual(curated["navigation"]["target_id"], "temple-theme")
        self.assertEqual(curated["evidence_category"], "interpretive_association")
        self.assertEqual(curated["supporting_ckl_sources"], [{
            "id": "isaiah-6",
            "object_id": "what-is-holiness",
            "title": "Isaiah 6",
            "author": "",
            "publisher": "",
            "year": None,
            "locator": "",
            "url": "",
            "source_type": "scripture",
            "supports": [],
            "notes": "",
        }])
        self.assertEqual(curated["applicable_passage_anchors"][0]["reference"], "Isaiah 6:1-8")
        self.assertEqual(curated["curation"]["ckl_evidence_certainty"]["status"], "not_recorded")
        self.assertEqual(curated["caution"], curated["curation"]["uncertainty"])
        artifact = records["archaeology:test-archaeology-record"]
        self.assertEqual(artifact["evidence_category"], "inscription")
        self.assertEqual(artifact["confidence"], "low")
        self.assertEqual(artifact["caution"], link["caution"])
        self.assertEqual([anchor["relationship"] for anchor in artifact["applicable_passage_anchors"]],
                         ["possible_association", "historical_context"])
        self.assertEqual(len(records), len(discovery["records"]))
        self.assertEqual(result["summaries"]["archaeology"], archaeology.return_value)

        archaeology.return_value = []
        empty = service.build(book="Philemon", chapter=1, verse_start=1)["passage_discovery"]
        self.assertEqual(empty, {"status": "complete", "records": []})
        archaeology.side_effect = RuntimeError("unavailable")
        partial = service.build(book="Isaiah", chapter=6, verse_start=1, verse_end=8)["passage_discovery"]
        self.assertEqual(partial["status"], "partial")
        self.assertTrue(partial["records"])

        with patch.object(library, "retrieve_by_scripture_reference", side_effect=RuntimeError("unavailable")):
            unavailable = service.build(book="Isaiah", chapter=6, verse_start=1, verse_end=8)["passage_discovery"]
        self.assertEqual(unavailable["status"], "partial")
        self.assertTrue(unavailable["records"])
        self.assertTrue(all(record["domain"] == "naked_bible" for record in unavailable["records"]))
        self.assertTrue(all(record["publication_status"] == "public_beta" for record in unavailable["records"]))

    @patch("bhf_web.services.companion_context.list_passage_map_summaries", return_value={"places": [], "routes": []})
    @patch("bhf_web.services.companion_context.list_archaeology_passage_summaries")
    def test_nonconsecutive_discovery_filters_actual_verses_and_retains_authored_scope(self, archaeology, _maps):
        archaeology.return_value = [
            {"id": "gap-only", "title": "Gap only", "item_type": "inscription", "summary": "Gap", "relationship": "historical_context", "verse_start": 2, "verse_end": 2},
            {"id": "span", "title": "Range", "item_type": "inscription", "summary": "Range context", "relationship": "historical_context", "verse_start": 1, "verse_end": 3},
            {"id": "selected", "title": "Selected verse", "item_type": "inscription", "summary": "Verse context", "relationship": "historical_context", "verse_start": 3, "verse_end": 3},
        ]
        objects = [
            SimpleNamespace(
                id=f"isaiah-{label}", title=f"Isaiah {reference}", type="theme",
                summary=f"Relationship for {reference}.", historical_context="Isaiah context",
                scripture_references=[{"reference": reference, "relationship": "direct"}],
            )
            for label, reference in (
                ("one", "Isaiah 6:1"), ("gap", "Isaiah 6:2"),
                ("three", "Isaiah 6:3"), ("range", "Isaiah 6:1-3"),
                ("chapter", "Isaiah 6"),
            )
        ]
        service, _library = self._service(objects=objects)
        result = service.build(
            book="Isaiah", chapter=6, verse_start=1, verse_end=3, selected_verses=[1, 3]
        )
        records = {item["id"]: item for item in result["passage_discovery"]["records"]}
        self.assertNotIn("ckl:isaiah-gap", records)
        self.assertIn("ckl:isaiah-one", records)
        self.assertIn("ckl:isaiah-three", records)
        self.assertEqual(
            records["ckl:isaiah-range"]["applicable_passage_anchors"][0]["relationship_scope"],
            "partial_chapter",
        )
        self.assertEqual(
            records["ckl:isaiah-chapter"]["applicable_passage_anchors"][0]["relationship_scope"],
            "full_chapter",
        )
        self.assertNotIn("archaeology:gap-only", records)
        self.assertEqual(
            records["archaeology:span"]["applicable_passage_anchors"][0]["relationship_scope"],
            "partial_chapter",
        )
        self.assertEqual(
            records["archaeology:selected"]["applicable_passage_anchors"][0]["relationship_scope"],
            "verse_specific",
        )
        self.assertEqual(_discovery_relationship_scope("2 Kings 18:13-19:37"), "broader_range")
        self.assertEqual(_discovery_relationship_scope("2 Kings 18-20"), "broader_range")
        self.assertEqual(_discovery_relationship_scope("Isaiah 6:1-13"), "full_chapter")
        self.assertEqual(_discovery_relationship_scope("Isaiah 6:1-12"), "partial_chapter")
        self.assertEqual(_discovery_relationship_scope("Isaiah 6:13"), "verse_specific")

    def test_compact_presentation_evidence_exposes_complete_ckl_record_identity(self):
        bundle = EvidenceBundle(
            passage_ref="Jonah 1:17",
            entities={},
            evidence_items=[
                EvidenceItem(
                    id="jonah-three-days",
                    claim="Jonah is in the fish for three days and nights.",
                    category="history",
                    source_ids=["jonah-masoretic"],
                    related_entity_ids=[],
                    passage_anchors=["Jonah 1:17"],
                    confidence="high",
                    relevance_metadata={
                        "source_kind": "ckl_claim",
                        "parent_object_id": "jonah",
                    },
                ),
                EvidenceItem(
                    id="john-logos-evidence",
                    claim="The Logos is associated with creation.",
                    category="history",
                    source_ids=["john-greek"],
                    related_entity_ids=[],
                    passage_anchors=["John 1:1-5"],
                    confidence="high",
                    relevance_metadata={
                        "source_kind": "ckl_evidence_item",
                        "parent_object_id": "john",
                    },
                ),
                EvidenceItem(
                    id="legacy-summary",
                    claim="A broad background summary.",
                    category="history",
                    source_ids=["jonah-masoretic"],
                    related_entity_ids=[],
                    passage_anchors=["Jonah 1"],
                    confidence="medium",
                    relevance_metadata={
                        "source_kind": "ckl_legacy_field",
                        "parent_object_id": "jonah",
                    },
                ),
                EvidenceItem(
                    id="orphaned-claim",
                    claim="An identity without a parent is incomplete.",
                    category="history",
                    source_ids=["jonah-masoretic"],
                    related_entity_ids=[],
                    passage_anchors=["Jonah 1:17"],
                    confidence="medium",
                    relevance_metadata={"source_kind": "ckl_claim"},
                ),
                EvidenceItem(
                    id="spaced-parent-claim",
                    claim="A padded parent ID must not be normalized into a match.",
                    category="history",
                    source_ids=["jonah-masoretic"],
                    related_entity_ids=[],
                    passage_anchors=["Jonah 1:17"],
                    confidence="medium",
                    relevance_metadata={
                        "source_kind": "ckl_claim",
                        "parent_object_id": " jonah ",
                    },
                ),
                EvidenceItem(
                    id=" spaced-local-id ",
                    claim="A padded local ID must not be normalized into a match.",
                    category="history",
                    source_ids=["jonah-masoretic"],
                    related_entity_ids=[],
                    passage_anchors=["Jonah 1:17"],
                    confidence="medium",
                    relevance_metadata={
                        "source_kind": "ckl_claim",
                        "parent_object_id": "jonah",
                    },
                ),
                EvidenceItem(
                    id="jonah:interpretive_note:3",
                    claim="An indexed note without its own stable CKL record ID.",
                    category="history",
                    source_ids=["jonah-masoretic"],
                    related_entity_ids=[],
                    passage_anchors=["Jonah 1:17"],
                    confidence="medium",
                    relevance_metadata={
                        "source_kind": "ckl_interpretive_note",
                        "parent_object_id": "jonah",
                    },
                ),
                EvidenceItem(
                    id="jonah-three-days:passage-relevance",
                    claim="This claim is significant in context.",
                    category="history",
                    source_ids=["jonah-masoretic"],
                    related_entity_ids=[],
                    passage_anchors=["Jonah 1:17"],
                    confidence="medium",
                    relevance_metadata={
                        "source_kind": "ckl_claim",
                        "parent_object_id": "jonah",
                        "presentation_role": "significance",
                    },
                ),
            ],
            geography={},
            provenance={
                "sources": [
                    {"id": "jonah-masoretic", "title": "Jonah Hebrew text"},
                    {"id": "john-greek", "title": "John Greek text"},
                ]
            },
        )
        packet = PresentationPacket(
            passage_ref="Jonah 1:17",
            cards=[
                PresentationCard(
                    id="discovery",
                    type="did_you_know",
                    headline="A discovery",
                    body="A brief observation.",
                    evidence_ids=[item.id for item in bundle.evidence_items],
                    confidence="high",
                    interpretation_level="fact",
                )
            ],
            generated_from=GeneratedFrom(
                evidence_hash="hash",
                evidence_bundle_version="1.0",
                presentation_schema_version="1.0",
                prompt_version="test",
                model="test",
            ),
        )

        payload = _presentation_payload(bundle, PresentationResult(packet=packet, mode="local"))
        evidence = {item["id"]: item for item in payload["presentation_evidence"]}

        self.assertEqual(
            evidence["jonah-three-days"]["ckl_record_identity"],
            {"object_id": "jonah", "record_kind": "claim", "record_id": "jonah-three-days"},
        )
        self.assertEqual(
            evidence["john-logos-evidence"]["ckl_record_identity"],
            {"object_id": "john", "record_kind": "evidence", "record_id": "john-logos-evidence"},
        )
        self.assertNotIn("ckl_record_identity", evidence["legacy-summary"])
        self.assertNotIn("ckl_record_identity", evidence["orphaned-claim"])
        self.assertNotIn("ckl_record_identity", evidence["spaced-parent-claim"])
        self.assertNotIn("ckl_record_identity", evidence[" spaced-local-id "])
        self.assertNotIn("ckl_record_identity", evidence["jonah:interpretive_note:3"])
        self.assertNotIn("ckl_record_identity", evidence["jonah-three-days:passage-relevance"])

    def test_default_engine_uses_lazy_cache_outside_study_database(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            study_path = root / "study.sqlite"
            cache_path = root / "custom-presentation-cache.sqlite"
            service = CompanionContextService(
                study_db_path=study_path,
                commentary_db_path=root / "commentary.sqlite",
                commentary_service=_Commentary(),
                word_study_service=_WordService(0),
                canonical_library_provider=lambda: _CanonicalLibrary(),
                translation_provider=lambda: [],
                presentation_cache_path=cache_path,
            )

            self.assertIsInstance(
                service.presentation_engine.cache,
                SQLitePresentationCache,
            )
            self.assertEqual(service.presentation_engine.cache.path, cache_path)
            self.assertFalse(cache_path.exists())

    def test_translation_cache_can_be_invalidated_after_local_install(self):
        installed = [{"translation_id": "asv", "installed": True}]
        calls = []
        service = CompanionContextService(
            study_db_path="unused-study.sqlite",
            commentary_db_path="unused-commentary.sqlite",
            commentary_service=_Commentary(),
            word_study_service=_WordService(0),
            canonical_library_provider=lambda: _CanonicalLibrary(),
            translation_provider=lambda: calls.append(True) or list(installed),
        )

        self.assertEqual(len(service._translations()), 1)
        installed.append({"translation_id": "kjv", "installed": True})
        self.assertEqual(len(service._translations()), 1)
        service.invalidate_translation_cache()
        self.assertEqual(len(service._translations()), 2)
        self.assertEqual(len(calls), 2)

    def test_compact_readers_bootstrap_a_fresh_study_database_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "study.sqlite"

            maps = list_passage_map_summaries(
                "Exodus", 1, 1, 9999, path=database, prepare_schema=False
            )
            archaeology = list_archaeology_passage_summaries(
                "Exodus", 1, 1, 9999, path=database, prepare_schema=False
            )

            self.assertTrue(database.is_file())
            self.assertEqual(set(maps), {"places", "routes"})
            self.assertIsInstance(archaeology, list)
            with sqlite3.connect(database) as connection:
                tables = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    )
                }
                migration = connection.execute(
                    "SELECT MAX(version) FROM schema_migrations"
                ).fetchone()[0]
            self.assertIn("place_references", tables)
            self.assertIn("archaeology_scripture_links", tables)
            self.assertEqual(migration, SCHEMA_VERSION)

    def test_compact_reader_bootstrap_is_thread_safe(self):
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "study.sqlite"
            calls = 0
            calls_lock = threading.Lock()

            def initialize_once(path):
                nonlocal calls
                with calls_lock:
                    calls += 1
                initialize_database(path)

            def read_maps(_index):
                return list_passage_map_summaries(
                    "Exodus", 1, 1, 9999, path=database, prepare_schema=False
                )

            with patch(
                "bhf_agent.study_db.initialize_database",
                side_effect=initialize_once,
            ), ThreadPoolExecutor(max_workers=6) as executor:
                results = list(executor.map(read_maps, range(12)))

            self.assertEqual(calls, 1)
            self.assertTrue(all(set(result) == {"places", "routes"} for result in results))

    def test_fresh_study_database_keeps_companion_context_available(self):
        with tempfile.TemporaryDirectory() as temporary:
            service, _library = self._service()
            service.study_db_path = Path(temporary) / "study.sqlite"

            result = service.build(book="Exodus", chapter=1)

            self.assertEqual(result["reference"], "Exodus 1")
            self.assertEqual(result["subsystems"]["canonical"]["status"], "available")
            self.assertEqual(result["subsystems"]["maps"]["status"], "available")
            self.assertEqual(result["subsystems"]["archaeology"]["status"], "available")
            self.assertTrue(service.study_db_path.is_file())

    @patch("bhf_web.services.companion_context.list_archaeology_passage_summaries")
    @patch("bhf_web.services.companion_context.list_passage_map_summaries")
    def test_single_verse_uses_actual_compact_availability(self, map_lookup, archaeology_lookup):
        map_lookup.return_value = {
            "places": [{"id": "sychar", "title": "Sychar", "type": "place"}],
            "routes": [],
        }
        archaeology_lookup.return_value = [
            {"id": "jacobs-well", "title": "Jacob's Well", "summary": "A linked site."}
        ]
        commentary = _Commentary([object(), object()])
        service, library = self._service(commentary=commentary, word_count=6)

        result = service.build(
            book="John",
            chapter=4,
            verse_start=23,
            verse_end=23,
            translation="ASV",
        )

        self.assertEqual(result["reference"], "John 4:23")
        self.assertEqual(result["scope"], "passage")
        self.assertEqual(result["resources"]["commentary"]["count"], 2)
        self.assertEqual(result["resources"]["word_study"]["count"], 6)
        self.assertTrue(result["resources"]["maps"]["available"])
        self.assertTrue(result["resources"]["archaeology"]["available"])
        self.assertTrue(result["resources"]["people"]["available"])
        self.assertTrue(result["resources"]["themes"]["available"])
        self.assertTrue(result["resources"]["timeline"]["available"])
        self.assertEqual(result["resources"]["compare_translations"]["count"], 2)
        self.assertEqual(result["resources"]["compare_translations"]["selected_translation"], "asv")
        self.assertNotIn("media", result["summaries"]["archaeology"][0])
        self.assertIn("narration", result["summaries"])
        self.assertEqual(result["evidence_bundle"]["version"], "1.0")
        self.assertEqual(
            result["presentation_packet"]["generated_from"]["evidence_hash"],
            result["evidence_bundle"]["evidence_hash"],
        )
        self.assertLessEqual(len(result["presentation_packet"]["cards"]), 3)
        self.assertIn("historical_context", result["summaries"]["narration"]["by_context"])
        self.assertIn("original_audience", result["summaries"]["narration"]["by_context"])
        self.assertEqual(result["narration"], result["summaries"]["narration"])
        self.assertEqual(commentary.calls, [("count_passage", "John", 4, 23, 23)])
        self.assertEqual(library.calls[0][0], "John 4:23")
        map_lookup.assert_called_once_with("John", 4, 23, 23, path=service.study_db_path, limit=12, prepare_schema=False)

    @patch("bhf_web.services.companion_context.list_archaeology_passage_summaries", return_value=[])
    @patch("bhf_web.services.companion_context.list_passage_map_summaries", return_value={"places": [], "routes": []})
    def test_invisible_significance_and_consolidated_map_cards_do_not_inflate_count(
        self, _map_lookup, _archaeology_lookup
    ):
        class LegacyPacketEngine:
            enhancement_available = False

            def present_local(self, bundle):
                factual = PresentationCard(
                    id="fixture-discovery",
                    type="did_you_know",
                    headline="A passage detail",
                    body="A source-backed detail from this passage.",
                    evidence_ids=[],
                    confidence="high",
                    interpretation_level="fact",
                )
                legacy = PresentationCard(
                    id="legacy-why",
                    type="why_it_matters",
                    headline="Why It Matters Here",
                    body="Historical significance text.",
                    evidence_ids=[],
                    confidence=factual.confidence,
                    interpretation_level="inference",
                )
                walk = PresentationCard(
                    id="walk-card",
                    type="walk_the_land",
                    headline="Walk the Land: Selected Place",
                    body="A map-linked place.",
                    evidence_ids=[],
                    confidence="high",
                    interpretation_level="fact",
                    map_focus={"kind": "place", "target_id": "exact-map"},
                    dig_deeper_actions=[
                        DigDeeperAction(
                            type="open_map",
                            label="Open map",
                            target_id="exact-map",
                        )
                    ],
                )
                packet = PresentationPacket(
                    passage_ref=bundle.passage_ref,
                    cards=[factual, walk, legacy],
                    generated_from=GeneratedFrom(
                        evidence_hash=bundle.evidence_hash,
                        evidence_bundle_version=bundle.version,
                        presentation_schema_version="1.0",
                        prompt_version="presentation-v5",
                        model="legacy-fixture",
                    ),
                )
                return PresentationResult(packet=packet, mode="bundled")

        service, _library = self._service(presentation_engine=LegacyPacketEngine())
        with patch.object(
            service,
            "_locations_page",
            return_value={
                "reference": "John 4",
                "items": [{"origin": "maps", "id": "exact-map"}],
                "total": 1,
                "page_size": 5,
                "next_cursor": None,
            },
        ):
            result = service.build(book="John", chapter=4)

        assert [card["type"] for card in result["presentation_packet"]["cards"]] == [
            "did_you_know",
            "walk_the_land",
            "why_it_matters",
        ]
        assert result["resources"]["discoveries"]["count"] == 1

    @patch("bhf_web.services.companion_context.list_archaeology_passage_summaries", return_value=[])
    @patch("bhf_web.services.companion_context.list_passage_map_summaries", return_value={"places": [], "routes": []})
    def test_passage_range_and_whole_chapter_preserve_scope(self, _map_lookup, _archaeology_lookup):
        commentary = _Commentary([object()])
        service, library = self._service(commentary=commentary)

        passage = service.build(book="John", chapter=4, verse_start=21, verse_end=24)
        chapter = service.build(book="John", chapter=4)

        self.assertEqual(passage["reference"], "John 4:21-24")
        self.assertEqual(chapter["reference"], "John 4")
        self.assertEqual(chapter["scope"], "chapter")
        self.assertIn(("count_chapter", "John", 4), commentary.calls)
        self.assertEqual(service.word_study.repository.calls[-1], ("John", 4, None, None))
        self.assertEqual([call[0] for call in library.calls], ["John 4:21-24", "John 4"])

    @patch("bhf_web.services.companion_context.list_archaeology_passage_summaries", return_value=[])
    @patch("bhf_web.services.companion_context.list_passage_map_summaries", return_value={"places": [], "routes": []})
    def test_empty_sources_are_explicitly_unavailable(self, _map_lookup, _archaeology_lookup):
        service, _library = self._service(
            commentary=_Commentary([]),
            word_count=0,
            objects=[],
            translations=1,
        )

        result = service.build(book="John", chapter=4, verse_start=99)

        for resource_id in (
            "commentary",
            "word_study",
            "maps",
            "archaeology",
            "people",
            "places",
            "themes",
            "timeline",
            "cross_references",
            "canonical",
            "compare_translations",
        ):
            self.assertEqual(result["resources"][resource_id]["state"], "unavailable")
            self.assertFalse(result["resources"][resource_id]["available"])

    @patch("bhf_web.services.companion_context.list_archaeology_passage_summaries", return_value=[])
    @patch("bhf_web.services.companion_context.list_passage_map_summaries", return_value={"places": [], "routes": []})
    def test_missing_commentary_database_is_unavailable_not_unknown(self, _map_lookup, _archaeology_lookup):
        commentary = SimpleNamespace(repository=SimpleNamespace(available=False))
        service, _library = self._service(commentary=commentary)

        result = service.build(book="John", chapter=4, verse_start=23)

        self.assertEqual(result["resources"]["commentary"]["state"], "unavailable")
        self.assertEqual(result["resources"]["commentary"]["count"], 0)

    @patch("bhf_web.services.companion_context.list_archaeology_passage_summaries", return_value=[])
    @patch("bhf_web.services.companion_context.list_passage_map_summaries", side_effect=RuntimeError("map database unavailable"))
    def test_one_subsystem_failure_does_not_fail_context(self, _map_lookup, _archaeology_lookup):
        service, _library = self._service()

        result = service.build(book="John", chapter=4, verse_start=23)

        self.assertEqual(result["resources"]["maps"]["state"], "unknown")
        self.assertEqual(result["subsystems"]["maps"]["error"], "RuntimeError")
        self.assertTrue(result["resources"]["commentary"]["available"])
        self.assertTrue(result["resources"]["word_study"]["available"])
        self.assertTrue(result["resources"]["canonical"]["available"])

    @unittest.skip("web runtime presentation inference was removed")
    @patch(
        "bhf_web.services.companion_context.list_archaeology_passage_summaries",
        return_value=[],
    )
    @patch(
        "bhf_web.services.companion_context.list_passage_map_summaries",
        return_value={"places": [], "routes": []},
    )
    def test_unexpected_presentation_failure_does_not_fail_context(
        self,
        _map_lookup,
        _archaeology_lookup,
    ):
        class BrokenPresentationEngine:
            def present_local(self, _bundle):
                raise RuntimeError("unexpected renderer failure")

        service, _library = self._service(
            presentation_engine=BrokenPresentationEngine(),
        )

        result = service.build(book="John", chapter=4, verse_start=23)

        packet = result["presentation_packet"]
        self.assertEqual(packet["presentation_mode"], "deterministic_fallback")
        self.assertEqual(packet["cards"], [])
        self.assertEqual(
            packet["generated_from"]["evidence_hash"],
            result["evidence_bundle"]["evidence_hash"],
        )
        self.assertEqual(result["resources"]["discoveries"]["state"], "unavailable")
        self.assertEqual(result["subsystems"]["presentation"]["status"], "unknown")
        self.assertEqual(result["subsystems"]["presentation"]["error"], "RuntimeError")
        self.assertTrue(result["resources"]["commentary"]["available"])
        self.assertTrue(result["resources"]["canonical"]["available"])

    @unittest.skip("web runtime presentation inference was removed")
    @patch(
        "bhf_web.services.companion_context.list_archaeology_passage_summaries",
        return_value=[],
    )
    @patch(
        "bhf_web.services.companion_context.list_passage_map_summaries",
        return_value={"places": [], "routes": []},
    )
    def test_presentation_diagnostics_do_not_leak_into_reader_context(
        self,
        _map_lookup,
        _archaeology_lookup,
    ):
        secret = "private-provider-detail-123"

        class DiagnosticPresentationEngine:
            def present_local(self, bundle):
                return PresentationResult(
                    packet=deterministic_presentation(bundle),
                    mode="deterministic_fallback",
                    diagnostics=(f"provider failure: {secret}",),
                )

        service, _library = self._service(
            presentation_engine=DiagnosticPresentationEngine(),
        )

        result = service.build(book="John", chapter=4, verse_start=23)

        self.assertNotIn("diagnostics", result["presentation_packet"])
        self.assertNotIn(secret, str(result))
        self.assertEqual(
            result["presentation_packet"]["presentation_mode"],
            "deterministic_fallback",
        )

    @patch("bhf_web.services.companion_context.list_archaeology_passage_summaries", return_value=[])
    @patch("bhf_web.services.companion_context.list_passage_map_summaries", return_value={"places": [], "routes": []})
    def test_provider_latency_is_not_on_companion_critical_path(self, _map_lookup, _archaeology_lookup):
        class SleepingProvider(PresentationProvider):
            model = "sleeping-provider"

            def __init__(self):
                self.calls = 0

            def generate(self, bundle, ranked, generated_from):
                self.calls += 1
                threading.Event().wait(2)
                packet = deterministic_presentation(bundle).to_dict()
                packet["generated_from"] = generated_from.to_dict()
                return packet

        provider = SleepingProvider()
        service, _library = self._service(
            presentation_engine=PresentationEngine(provider=provider),
        )
        started = time.perf_counter()

        result = service.build(book="John", chapter=4, verse_start=23)

        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, 0.5)
        self.assertEqual(provider.calls, 0)
        self.assertTrue(result["presentation_enhancement"]["available"])
        self.assertTrue(result["presentation_enhancement"]["supported"])
        self.assertTrue(result["presentation_enhancement"]["server_configured"])

    @patch("bhf_web.services.companion_context.list_archaeology_passage_summaries", return_value=[])
    @patch("bhf_web.services.companion_context.list_passage_map_summaries", return_value={"places": [], "routes": []})
    def test_companion_and_bundle_share_entity_leakage_filter(self, _map_lookup, _archaeology_lookup):
        cases = [
            ("Ruth", 1, 19, "cornelius", "Acts 10:1-48"),
            ("Genesis", 1, 1, "john", "John 1:1-18"),
            ("Ezra", 7, 1, "ezra-census-person", "Ezra"),
        ]
        for book, chapter, verse, leaking_id, leaking_anchor in cases:
            with self.subTest(book=book):
                objects = [
                    SimpleNamespace(
                        id=leaking_id,
                        title=leaking_id,
                        type="person",
                        summary="Broad retrieval result.",
                        scripture_references=[{
                            "reference": leaking_anchor,
                            "relationship": "primary",
                        }],
                    ),
                    SimpleNamespace(
                        id=f"relevant-{book.casefold()}",
                        title="Relevant person",
                        type="person",
                        summary="Explicitly passage relevant.",
                        scripture_references=[{
                            "reference": f"{book} {chapter}:{verse}",
                            "relationship": "primary",
                        }],
                    ),
                ]
                service, _library = self._service(objects=objects)
                result = service.build(book=book, chapter=chapter, verse_start=verse)
                companion_ids = {item["id"] for item in result["entities"]["people"]}
                bundle_ids = {
                    entity["id"]
                    for bucket in result["evidence_bundle"]["entities"].values()
                    for entity in bucket
                }
                self.assertNotIn(leaking_id, companion_ids)
                self.assertNotIn(leaking_id, bundle_ids)
                self.assertIn(f"relevant-{book.casefold()}", companion_ids)
                self.assertIn(f"relevant-{book.casefold()}", bundle_ids)

    @patch("bhf_web.services.companion_context.list_archaeology_passage_summaries", return_value=[])
    @patch("bhf_web.services.companion_context.list_passage_map_summaries", return_value={"places": [], "routes": []})
    def test_unrelated_canonical_result_cannot_leak_through_companion_side_doors(
        self,
        _map_lookup,
        _archaeology_lookup,
    ):
        objects = [
            SimpleNamespace(
                id="ruth-reader-context",
                title="Ruth's setting",
                type="theme",
                summary="Ruth arrives in Bethlehem.",
                historical_context="A relevant historical setting.",
                ancient_near_east_context="A relevant cultural setting.",
                literary_context="A relevant literary setting.",
                original_audience="A relevant audience.",
                covenantal_significance="A relevant covenant setting.",
                cross_references=["Ruth 2:1"],
                intertextuality=[],
                scripture_references=[{"reference": "Ruth 1:19"}],
            ),
            SimpleNamespace(
                id="cornelius",
                title="Cornelius",
                type="person",
                summary="UNRELATED CORNELIUS SUMMARY",
                historical_context="UNRELATED CORNELIUS HISTORY",
                ancient_near_east_context="UNRELATED CORNELIUS CULTURE",
                literary_context="UNRELATED CORNELIUS LITERARY CONTEXT",
                original_audience="UNRELATED CORNELIUS AUDIENCE",
                covenantal_significance="UNRELATED CORNELIUS COVENANT",
                cross_references=["Acts 10:1"],
                intertextuality=["Acts 10:2"],
                claims=[{
                    "id": "cornelius-centurion",
                    "claim": "UNRELATED CORNELIUS NARRATION",
                    "claim_type": "historical",
                    "scripture_references": ["Acts 10:1"],
                }],
                scripture_references=[{"reference": "Acts 10:1-48"}],
            ),
        ]
        service, _library = self._service(objects=objects)

        result = service.build(book="Ruth", chapter=1, verse_start=19)

        self.assertNotIn("cornelius", {
            item["id"] for item in result["entities"]["people"]
        })
        self.assertEqual(
            [item["id"] for item in result["summaries"]["canonical"]],
            ["ruth-reader-context"],
        )
        self.assertEqual(result["summaries"]["cross_references"], ["Ruth 2:1"])
        for resource_id in (
            "historical_context",
            "cultural_context",
            "literary_context",
            "original_audience",
            "covenant_context",
        ):
            self.assertTrue(result["resources"][resource_id]["available"])
            self.assertEqual(result["resources"][resource_id]["count"], 1)
        serialized = str(result).casefold()
        self.assertNotIn("unrelated cornelius", serialized)
        self.assertNotIn("acts 10", serialized)

        unrelated_only_service, _library = self._service(objects=[objects[1]])
        unrelated_only = unrelated_only_service.build(
            book="Ruth",
            chapter=1,
            verse_start=19,
        )
        self.assertFalse(unrelated_only["resources"]["canonical"]["available"])
        for resource_id in (
            "historical_context",
            "cultural_context",
            "literary_context",
            "original_audience",
            "covenant_context",
        ):
            self.assertFalse(unrelated_only["resources"][resource_id]["available"])

    @patch("bhf_web.services.companion_context.list_archaeology_passage_summaries", return_value=[])
    @patch("bhf_web.services.companion_context.list_passage_map_summaries", return_value={"places": [], "routes": []})
    def test_broad_parent_contributes_only_its_passage_specific_claim_to_narration(
        self,
        _map_lookup,
        _archaeology_lookup,
    ):
        objects = [SimpleNamespace(
            id="ruth-book-background",
            title="Ruth",
            type="book",
            summary="BROAD PARENT SUMMARY",
            historical_context="BROAD PARENT HISTORICAL FIELD",
            scripture_references=[{"reference": "Ruth"}],
            claims=[{
                "id": "ruth-return-claim",
                "claim": "Naomi and Ruth reached Bethlehem at the barley harvest.",
                "claim_type": "historical",
                "scripture_references": ["Ruth 1:19-22"],
            }],
        )]
        service, _library = self._service(objects=objects)

        result = service.build(book="Ruth", chapter=1, verse_start=19, verse_end=22)

        self.assertEqual(result["summaries"]["canonical"], [])
        narration = str(result["summaries"]["narration"])
        self.assertIn("barley harvest", narration)
        self.assertNotIn("BROAD PARENT HISTORICAL FIELD", narration)
        self.assertTrue(result["resources"]["historical_context"]["available"])

    @patch("bhf_web.services.companion_context.list_archaeology_passage_summaries", return_value=[])
    @patch("bhf_web.services.companion_context.list_passage_map_summaries", return_value={"places": [], "routes": []})
    @unittest.skip("web runtime presentation inference was removed")
    def test_lazy_enhancement_generates_and_returns_only_visible_evidence(self, _map_lookup, _archaeology_lookup):
        class WorkingProvider(PresentationProvider):
            model = "fixture-model"

            def __init__(self):
                self.calls = 0

            def generate(self, bundle, ranked, generated_from):
                self.calls += 1
                packet = deterministic_presentation(bundle, ranked).to_dict()
                packet["generated_from"] = generated_from.to_dict()
                return packet

        provider = WorkingProvider()
        service, _library = self._service(
            presentation_engine=PresentationEngine(provider=provider),
        )
        initial = service.build(book="John", chapter=4, verse_start=23)

        enhanced = service.enhance_presentation(
            book="John",
            chapter=4,
            verse_start=23,
            evidence_hash=initial["evidence_bundle"]["evidence_hash"],
        )

        self.assertEqual(provider.calls, 1)
        self.assertEqual(enhanced["presentation_packet"]["presentation_mode"], "generated")
        visible_ids = {
            evidence_id
            for card in enhanced["presentation_packet"]["cards"]
            for evidence_id in card["evidence_ids"]
        }
        self.assertEqual(
            {item["id"] for item in enhanced["presentation_evidence"]},
            visible_ids,
        )
        self.assertNotIn("evidence_items", enhanced["evidence_bundle"])
        self.assertNotIn("provenance", enhanced["evidence_bundle"])

    @unittest.skip("web runtime presentation inference was removed")
    def test_lazy_enhancement_reaches_provider_when_optional_evidence_fails(self):
        class WorkingProvider(PresentationProvider):
            model = "fixture-model"

            def __init__(self):
                self.calls = 0

            def generate(self, bundle, ranked, generated_from):
                self.calls += 1
                packet = deterministic_presentation(bundle, ranked).to_dict()
                packet["generated_from"] = generated_from.to_dict()
                return packet

        failures = ("map", "archaeology", "both")
        for failure in failures:
            with self.subTest(failure=failure):
                provider = WorkingProvider()
                service, _library = self._service(
                    presentation_engine=PresentationEngine(provider=provider),
                )

                def map_lookup(*_args, **_kwargs):
                    if failure in {"map", "both"}:
                        raise sqlite3.OperationalError(
                            "no such table: place_references"
                        )
                    return {"places": [], "routes": []}

                def archaeology_lookup(*_args, **_kwargs):
                    if failure in {"archaeology", "both"}:
                        raise sqlite3.OperationalError(
                            "no such table: archaeology_items"
                        )
                    return []

                with patch(
                    "bhf_web.services.companion_context.list_passage_map_summaries",
                    side_effect=map_lookup,
                ), patch(
                    "bhf_web.services.companion_context.list_archaeology_passage_summaries",
                    side_effect=archaeology_lookup,
                ):
                    initial = service.build(book="John", chapter=4, verse_start=23)
                    enhanced = service.enhance_presentation(
                        book="John",
                        chapter=4,
                        verse_start=23,
                        evidence_hash=initial["evidence_bundle"]["evidence_hash"],
                    )

                self.assertEqual(provider.calls, 1)
                self.assertEqual(
                    enhanced["presentation_packet"]["presentation_mode"],
                    "generated",
                )

    @patch("bhf_web.services.companion_context.list_archaeology_passage_summaries", return_value=[])
    @patch("bhf_web.services.companion_context.list_passage_map_summaries", return_value={"places": [], "routes": []})
    def test_groups_and_events_use_the_same_passage_eligibility(self, _map_lookup, _archaeology_lookup):
        objects = [
            SimpleNamespace(
                id="relevant-group",
                title="Relevant group",
                type="people_group",
                scripture_references=[{"reference": "Acts 2:5"}],
            ),
            SimpleNamespace(
                id="unrelated-group",
                title="Unrelated group",
                type="people_group",
                scripture_references=[{"reference": "Acts 10:1"}],
            ),
            SimpleNamespace(
                id="relevant-event",
                title="Relevant event",
                type="event",
                scripture_references=[{"reference": "Acts 2:1-13"}],
            ),
            SimpleNamespace(
                id="book-only-event",
                title="Book-wide event",
                type="event",
                scripture_references=[{"reference": "Acts"}],
            ),
        ]
        service, _library = self._service(objects=objects)

        result = service.build(book="Acts", chapter=2, verse_start=5)

        self.assertEqual(
            [item["id"] for item in result["entities"]["groups"]],
            ["relevant-group"],
        )
        self.assertEqual(
            [item["id"] for item in result["entities"]["events"]],
            ["relevant-event"],
        )
        bundle_ids = {
            entity["id"]
            for bucket in result["evidence_bundle"]["entities"].values()
            for entity in bucket
        }
        self.assertIn("relevant-group", bundle_ids)
        self.assertIn("relevant-event", bundle_ids)
        self.assertNotIn("unrelated-group", bundle_ids)
        self.assertNotIn("book-only-event", bundle_ids)

    @patch("bhf_web.services.companion_context.list_archaeology_passage_summaries", return_value=[])
    @patch("bhf_web.services.companion_context.list_passage_map_summaries", return_value={"places": [], "routes": []})
    @unittest.skip("web runtime presentation inference was removed")
    def test_lazy_enhancement_rejects_stale_evidence_hash(self, _map_lookup, _archaeology_lookup):
        service, library = self._service()
        initial = service.build(book="John", chapter=4, verse_start=23)
        library.objects[0].historical_context = "Changed canonical evidence"

        with self.assertRaises(StalePresentationEvidenceError):
            service.enhance_presentation(
                book="John",
                chapter=4,
                verse_start=23,
                evidence_hash=initial["evidence_bundle"]["evidence_hash"],
            )


class CompactPassageRepositoryTests(unittest.TestCase):
    def test_map_and_archaeology_summaries_use_passage_links_without_heavy_payloads(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "study.sqlite"
            initialized_database(path)

            maps = list_passage_map_summaries(
                "Acts", 10, 1, 48, path=path, prepare_schema=False
            )
            archaeology = list_archaeology_passage_summaries(
                "John", 9, 7, 11, path=path, prepare_schema=False
            )

        self.assertIn("caesarea-maritima", [item["id"] for item in maps["places"]])
        self.assertTrue(all("source_name" in item for item in maps["places"]))
        self.assertIn("pool-of-siloam", [item["id"] for item in archaeology])
        self.assertTrue(all("geojson" not in item for item in maps["routes"]))
        self.assertTrue(all("media" not in item for item in archaeology))

    def test_archaeology_summary_orders_multiple_anchors_for_one_item(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "study.sqlite"
            initialized_database(path)
            with sqlite3.connect(path) as connection:
                connection.executemany(
                    """
                    INSERT INTO archaeology_scripture_links (
                        id, item_id, book, chapter, verse_start, verse_end,
                        relationship_type, notes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        ("determinism-v10", "pilate-stone", "John", 9, 10, 10, "possible_association", ""),
                        ("determinism-v2", "pilate-stone", "John", 9, 2, 2, "historical_context", ""),
                    ],
                )

            rows = list_archaeology_passage_summaries(
                "John", 9, 1, 20, path=path, prepare_schema=False
            )
            anchors = [
                (row["verse_start"], row["relationship"])
                for row in rows
                if row["id"] == "pilate-stone"
            ]

        self.assertEqual(anchors, [(2, "historical_context"), (10, "possible_association")])


class CompanionContextRouteTests(unittest.TestCase):
    @patch("bhf_web.services.companion_context.list_archaeology_passage_summaries", return_value=[])
    @patch("bhf_web.services.companion_context.list_passage_map_summaries", return_value={"places": [], "routes": []})
    def test_companion_context_api_preserves_ckl_governance_without_approval_defaults(
        self,
        _map_lookup,
        _archaeology_lookup,
    ):
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "study.sqlite"
            objects = [
                SimpleNamespace(
                    id="draft-genesis-context",
                    title="Genesis context",
                    type="event",
                    summary="A concise passage summary.",
                    scripture_references=[{"reference": "Genesis 6", "relationship": "direct"}],
                    content_status="draft",
                    review_status="in_review",
                    human_review_required=True,
                ),
                SimpleNamespace(
                    id="governance-metadata-absent",
                    title="Context without governance metadata",
                    type="theme",
                    summary="A second passage summary.",
                    scripture_references=[{"reference": "Genesis 6", "relationship": "direct"}],
                ),
            ]
            service = CompanionContextService(
                study_db_path=database,
                commentary_db_path=Path(temporary) / "commentary.sqlite",
                commentary_service=_Commentary(),
                word_study_service=_WordService(0),
                canonical_library_provider=lambda: _CanonicalLibrary(objects),
                translation_provider=lambda: [],
            )
            app = FastAPI()
            register_study_routes(
                app,
                study_db_path=str(database),
                templates=None,
                companion_context_service=service,
            )

            async def request_context():
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(
                    transport=transport,
                    base_url="http://testserver",
                ) as client:
                    return await client.get(
                        "/api/study/companion-context",
                        params={"book": "Genesis", "chapter": 6},
                    )

            async def test_threadpool(callable_, *args, **kwargs):
                return callable_(*args, **kwargs)

            with patch("bhf_web.routes.study.run_in_threadpool", new=test_threadpool):
                response = asyncio.run(request_context())

            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertEqual(payload["passage_discovery"]["status"], "complete")
            discovered = {item["id"]: item for item in payload["passage_discovery"]["records"]}
            anchor = discovered["ckl:draft-genesis-context"]["applicable_passage_anchors"][0]
            self.assertEqual(anchor["scope"], "chapter")
            self.assertEqual(anchor["relationship"], "direct")
            summaries = payload["summaries"]["canonical"]
            by_id = {item["id"]: item for item in summaries}
            self.assertEqual(by_id["draft-genesis-context"]["content_status"], "draft")
            self.assertEqual(by_id["draft-genesis-context"]["review_status"], "in_review")
            self.assertIs(by_id["draft-genesis-context"]["human_review_required"], True)
            self.assertIsNone(by_id["governance-metadata-absent"]["content_status"])
            self.assertIsNone(by_id["governance-metadata-absent"]["review_status"])
            self.assertIsNone(by_id["governance-metadata-absent"]["human_review_required"])

    def test_fresh_study_database_returns_http_200_with_canonical_context(self):
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "study.sqlite"
            library = _CanonicalLibrary(_canonical_objects())
            service = CompanionContextService(
                study_db_path=database,
                commentary_db_path=Path(temporary) / "commentary.sqlite",
                commentary_service=_Commentary(),
                word_study_service=_WordService(0),
                canonical_library_provider=lambda: library,
                translation_provider=lambda: [
                    {"translation_id": "asv", "installed": True},
                    {"translation_id": "kjv", "installed": True},
                ],
            )
            app = FastAPI()
            register_study_routes(
                app,
                study_db_path=str(database),
                templates=None,
                companion_context_service=service,
            )

            async def request_context():
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(
                    transport=transport,
                    base_url="http://testserver",
                ) as client:
                    return await client.get(
                        "/api/study/companion-context",
                        params={"book": "Exodus", "chapter": 1},
                    )

            async def test_threadpool(callable_, *args, **kwargs):
                return callable_(*args, **kwargs)

            with patch("bhf_web.routes.study.run_in_threadpool", new=test_threadpool):
                response = asyncio.run(request_context())

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["reference"], "Exodus 1")
            self.assertEqual(
                response.json()["subsystems"]["canonical"]["status"],
                "available",
            )
            self.assertNotIn(
                "OperationalError",
                str(response.json()["subsystems"]),
            )
            self.assertTrue(database.is_file())

    def test_api_accepts_reference_fields_and_returns_compact_context(self):
        class FakeService:
            def __init__(self):
                self.calls = []

            def build(self, **values):
                self.calls.append(values)
                return {
                    "reference": "John 4:23",
                    "scope": "passage",
                    "resources": {"commentary": {"state": "available", "available": True, "count": 1}},
                    "entities": {"people": [], "places": [], "themes": []},
                    "summaries": {},
                    "subsystems": {},
                }

        service = FakeService()
        app = FastAPI()
        register_study_routes(
            app,
            study_db_path="unused.sqlite",
            templates=None,
            companion_context_service=service,
        )

        async def request_context():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:
                return await client.get(
                    "/api/study/companion-context",
                    params={
                        "book": "John",
                        "chapter": 4,
                        "verse_start": 23,
                        "verse_end": 23,
                        "selected_verses": "23",
                        "translation": "asv",
                    },
                )

        async def test_threadpool(callable_, *args, **kwargs):
            return callable_(*args, **kwargs)

        with patch("bhf_web.routes.study.run_in_threadpool", new=test_threadpool):
            response = asyncio.run(request_context())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["reference"], "John 4:23")
        self.assertEqual(
            service.calls,
            [{
                "book": "John",
                "chapter": 4,
                "verse_start": 23,
                "verse_end": 23,
                "selected_verses": "23",
                "translation": "asv",
            }],
        )
        self.assertNotIn("selected_text", response.json())

    def test_companion_build_runs_outside_the_event_loop_thread(self):
        class ThreadRecordingService:
            def __init__(self):
                self.thread_id = None

            def build(self, **values):
                self.thread_id = threading.get_ident()
                return {"reference": "John 4", "resources": {}}

        service = ThreadRecordingService()
        app = FastAPI()

        @app.get("/event-loop-thread")
        async def event_loop_thread():
            return {"thread_id": threading.get_ident()}

        register_study_routes(
            app,
            study_db_path="unused.sqlite",
            templates=None,
            companion_context_service=service,
        )

        async def request_context():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:
                event_loop_id = (
                    await client.get("/event-loop-thread")
                ).json()["thread_id"]
                response = await client.get(
                    "/api/study/companion-context",
                    params={"book": "John", "chapter": 4},
                )
                return event_loop_id, response

        async def test_threadpool(callable_, *args, **kwargs):
            outcome = []
            worker = threading.Thread(
                target=lambda: outcome.append(callable_(*args, **kwargs))
            )
            worker.start()
            worker.join()
            return outcome[0]

        with patch("bhf_web.routes.study.run_in_threadpool", new=test_threadpool):
            event_loop_id, response = asyncio.run(request_context())

        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(service.thread_id)
        self.assertNotEqual(service.thread_id, event_loop_id)

    @unittest.skip("web runtime presentation inference routes were removed")
    def test_lazy_presentation_endpoint_uses_explicit_evidence_fingerprint(self):
        class FakeService:
            def __init__(self):
                self.calls = []

            def build(self, **_values):
                return {}

            def enhance_presentation(self, **values):
                self.calls.append(values)
                return {
                    "reference": "John 4:23",
                    "evidence_bundle": {"evidence_hash": values["evidence_hash"]},
                    "presentation_packet": {"cards": [], "presentation_mode": "cached"},
                    "presentation_evidence": [],
                }

        service = FakeService()
        with tempfile.TemporaryDirectory() as directory:
            store = AskJobStore(Path(directory) / "jobs.sqlite")
            app = FastAPI()
            app.state.presentation_runtime = SimpleNamespace(
                settings=SimpleNamespace(timeout_seconds=20),
                provider_for_request=lambda _profile, _key: (object(), "test:model"),
            )
            register_study_routes(
                app,
                study_db_path="unused.sqlite",
                templates=None,
                job_store=store,
                companion_context_service=service,
            )

            async def request_presentation():
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(
                    transport=transport,
                    base_url="http://testserver",
                ) as client:
                    response = await client.post(
                        "/api/study/presentation",
                        json={
                            "book": "John",
                            "chapter": 4,
                            "verse_start": 23,
                            "verse_end": 23,
                            "evidence_hash": "a" * 64,
                        },
                    )
                    job_id = response.json()["job_id"]
                    for _attempt in range(100):
                        status = (
                            await client.get(
                                f"/api/study/presentation/jobs/{job_id}"
                            )
                        ).json()
                        if status["done"]:
                            return response, status
                        await asyncio.sleep(0.01)
                    raise AssertionError("presentation job did not finish")

            response, status = asyncio.run(request_presentation())
            self.assertEqual(response.status_code, 202)

        self.assertEqual(status["status"], "succeeded")
        self.assertEqual(
            status["result"]["evidence_bundle"]["evidence_hash"],
            "a" * 64,
        )
        self.assertEqual(service.calls[0]["book"], "John")
        self.assertEqual(service.calls[0]["chapter"], 4)

    @unittest.skip("web runtime presentation inference routes were removed")
    def test_lazy_presentation_endpoint_rejects_unsupported_request_provider(self):
        class FakeService:
            def __init__(self):
                self.calls = []

            def build(self, **_values):
                return {}

            def enhance_presentation(self, **values):
                self.calls.append(values)
                return {}

        service = FakeService()
        adapter_calls = []
        app = FastAPI()
        register_study_routes(
            app,
            study_db_path="unused.sqlite",
            templates=None,
            job_store=None,
            companion_context_service=service,
        )
        with tempfile.TemporaryDirectory() as temporary_directory:
            app.state.presentation_runtime = configure_presentation_runtime(
                study_db_path=Path(temporary_directory) / "study.sqlite",
                environ={},
                adapter_factory=lambda config: adapter_calls.append(config),
            )
            async def request_presentation():
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(
                    transport=transport,
                    base_url="http://testserver",
                ) as client:
                    return await client.post(
                        "/api/study/presentation",
                        headers={"X-BHF-OpenRouter-Key": "transient-key"},
                        json={
                            "book": "John",
                            "chapter": 4,
                            "evidence_hash": "a" * 64,
                            "ai_profile": {
                                "adapter": "openai_compatible",
                                "model": "test-model",
                                "base_url": "http://169.254.169.254/",
                            },
                        },
                    )

            response = asyncio.run(request_presentation())

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json()["error"],
            "Request-scoped presentation supports OpenRouter browser credentials only.",
        )
        self.assertEqual(adapter_calls, [])
        self.assertEqual(service.calls, [])

    @unittest.skip("web runtime presentation inference was removed")
    def test_ai_context_presenter_runs_outside_the_event_loop_thread(self):
        class FakeRouter:
            def execute(self, action, **values):
                return StudyActionResult(
                    action="cultural_context",
                    status="complete",
                    source="ckl",
                    title="Cultural Context",
                    evidence_packet={"reference": "John 4", "evidence": []},
                )

        presenter_thread = []

        def presenter(packet):
            presenter_thread.append(threading.get_ident())
            return {"mode": "ai", "sections": []}

        app = FastAPI()

        @app.get("/event-loop-thread")
        async def event_loop_thread():
            return {"thread_id": threading.get_ident()}

        register_study_routes(
            app,
            study_db_path="unused.sqlite",
            templates=None,
            job_store=None,
            study_action_router=FakeRouter(),
            context_presenter=presenter,
        )

        async def request_action():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:
                event_loop_id = (
                    await client.get("/event-loop-thread")
                ).json()["thread_id"]
                response = await client.post(
                    "/api/study/actions",
                    json={
                        "action": "cultural_context",
                        "book": "John",
                        "chapter": 4,
                        "presentation": "ai",
                    },
                )
                return event_loop_id, response

        async def test_threadpool(callable_, *args, **kwargs):
            outcome = []
            worker = threading.Thread(
                target=lambda: outcome.append(callable_(*args, **kwargs))
            )
            worker.start()
            worker.join()
            return outcome[0]

        with patch("bhf_web.routes.study.record_action"), patch(
            "bhf_web.routes.study.run_in_threadpool",
            new=test_threadpool,
        ):
            event_loop_id, response = asyncio.run(request_action())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(presenter_thread), 1)
        self.assertNotEqual(presenter_thread[0], event_loop_id)


class AskSelectionContextTests(unittest.TestCase):
    @staticmethod
    def _translation():
        return {
            "translation": {"id": "KJV", "name": "King James Version", "language": "en"},
            "books": [{
                "name": "John",
                "chapters": [{
                    "chapter": 4,
                    "verses": [
                        {"book": "John", "chapter": 4, "verse": 21, "text": "Woman, believe me."},
                        {"book": "John", "chapter": 4, "verse": 22, "text": "Ye worship ye know not what."},
                        {"book": "John", "chapter": 4, "verse": 23, "text": "The true worshippers shall worship the Father."},
                        {"book": "John", "chapter": 4, "verse": 24, "text": "God is a Spirit."},
                    ],
                }],
            }],
        }

    @patch("bhf_web.services.web_helpers.load_translation_bible")
    def test_reader_context_matches_single_range_chapter_translation_and_word(self, load_translation):
        load_translation.return_value = self._translation()

        single = reader_context_from_form({
            "reader_book": "John",
            "reader_chapter": "4",
            "reader_start_verse": "23",
            "reader_end_verse": "23",
            "reader_selected_verses": "[23]",
            "reader_selected_text": "The true worshippers shall worship the Father.",
            "reader_selected_word": '{"surfaceForm":"worshippers","lemma":"proskynetes","strongsNumber":"G4353","wordPosition":2}',
            "reader_translation": "kjv",
        })
        passage_range = reader_context_from_form({
            "reader_book": "John",
            "reader_chapter": "4",
            "reader_start_verse": "21",
            "reader_end_verse": "24",
            "reader_selected_verses": "[21,22,23,24]",
            "reader_selected_text": "Exact selected range text.",
            "reader_translation": "kjv",
        })
        chapter = reader_context_from_form({
            "reader_book": "John",
            "reader_chapter": "4",
            "reader_translation": "kjv",
        })

        self.assertEqual(single["reference"], "John 4:23")
        self.assertEqual(single["selected_text"], "The true worshippers shall worship the Father.")
        self.assertEqual(single["translation_id"], "kjv")
        self.assertEqual(single["selected_word"], {
            "surface_form": "worshippers",
            "lemma": "proskynetes",
            "strongs_number": "G4353",
            "word_position": "2",
        })
        self.assertEqual(passage_range["reference"], "John 4:21-24")
        self.assertEqual(passage_range["selected_text"], "Exact selected range text.")
        self.assertEqual(chapter["reference"], "John 4")
        self.assertIsNone(chapter["start_verse"])
        self.assertIsNone(chapter["end_verse"])
        self.assertEqual(chapter["selected_verses"], [])

    @patch("bhf_web.services.web_helpers.load_translation_bible")
    def test_ask_prompt_inherits_selected_word_without_restatement(self, load_translation):
        load_translation.return_value = self._translation()
        question, reference = build_ask_question({
            "reader_book": "John",
            "reader_chapter": "4",
            "reader_start_verse": "23",
            "reader_end_verse": "23",
            "reader_selected_verses": "[23]",
            "reader_selected_text": "worshippers",
            "reader_selected_word": '{"surfaceForm":"worshippers","lemma":"proskynetes","strongsNumber":"G4353"}',
            "reader_translation": "kjv",
            "question": "Why does this word matter?",
        })

        self.assertEqual(reference, "John 4:23")
        self.assertIn("Using BHF, explain KJV John 4:23.", question)
        self.assertIn("Selected text (KJV John 4:23):\nworshippers", question)
        self.assertIn("Selected word: worshippers, lemma proskynetes, Strong's G4353", question)


if __name__ == "__main__":
    unittest.main()
