"""FastAPI integration contract for Narrative Explorer NE-3."""

from __future__ import annotations

import asyncio
from copy import deepcopy
from pathlib import Path
from typing import Any

from fastapi import FastAPI
import httpx
import pytest

from bhf_agent.presentation.narrative_explorer import DomainLookup, validate_projection
from bhf_web.routes.narrative_explorer import register_narrative_explorer_routes
from bhf_web.services.narrative_explorer import NarrativeExplorerService


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CKL_ROOT = PROJECT_ROOT / "framework" / "canonical_library"
PILOTS = (
    ("Genesis", 1),
    ("Genesis", 2),
    ("Genesis", 3),
    ("Genesis", 6),
    ("Deuteronomy", 32),
    ("Psalm", 82),
    ("Exodus", 3),
)


def _keep_direct_asgi_loop_waking() -> None:
    """Schedule selector wake-ups for the in-process direct-ASGI harness."""

    loop = asyncio.get_running_loop()
    def schedule_wakeup() -> None:
        loop.call_later(0.05, schedule_wakeup)

    # This in-process harness has no socket activity to wake the selector
    # while a route awaits AnyIO's worker thread. The timer services callbacks
    # for the harness; it does not assert application concurrency behavior.
    schedule_wakeup()

    # Keep the timer alive through asyncio.run()'s executor shutdown; the
    # loop itself cancels pending handles when it closes.


@pytest.fixture(scope="module")
def ckl_library():
    from tests.support.ckl import shared_canonical_library

    return shared_canonical_library(CKL_ROOT)


class _CanonicalLibrary:
    def __init__(self, objects: list[dict[str, Any]] | None = None) -> None:
        self.objects_by_id = {str(item["id"]): item for item in objects or []}
        self.calls: list[tuple[str, int, dict[str, Any]]] = []

    def retrieve_by_scripture_reference(self, reference: str, *, limit: int, **filters: Any):
        self.calls.append((reference, limit, filters))
        return list(self.objects_by_id.values())[:limit]


def _map_record(
    item_id: str,
    name: str,
    reference: str,
    *,
    identification_status: str | None = None,
    identification_confidence: str | None = None,
) -> dict[str, Any]:
    book, scope = reference.split(" ", 1)
    chapter_text, verse_text = scope.split(":", 1)
    start_text, _, end_text = verse_text.partition("-")
    record: dict[str, Any] = {
        "id": item_id,
        "name": name,
        "marker_kind": "place",
        "description": f"Stored map record for {name}.",
        "latitude": 31.0,
        "longitude": 35.0,
        "confidence": "high",
        "source_id": f"map-source-{item_id}",
        "source_name": "BHF map catalog fixture",
        "source_url": "https://example.test/map-source",
        "periods": ["Broad / uncertain period"],
        "related_references": [
            {
                "book": book,
                "chapter": int(chapter_text),
                "verse_start": int(start_text),
                "verse_end": int(end_text or start_text),
                "relationship_type": "contextual",
                "notes": "Stored passage anchor.",
            }
        ],
    }
    if identification_status is not None:
        record["physical_identification_status"] = identification_status
    if identification_confidence is not None:
        record["place_identification_confidence"] = identification_confidence
    return record


def _map_provider(**request: Any) -> DomainLookup:
    book = request["book"]
    chapter = request["chapter"]
    records = []
    if book == "Genesis" and chapter in {2, 3}:
        reference = "Genesis 2:8-14" if chapter == 2 else "Genesis 3:8-24"
        records.append(_map_record("eden", "Garden of Eden", reference))
    if book == "Exodus" and chapter == 3:
        records.extend(
            [
                _map_record(
                    "midian",
                    "Midian",
                    "Exodus 3:1-2",
                    identification_status="established",
                    identification_confidence="high",
                ),
                {
                    **_map_record(
                        "horeb-sinai",
                        "Horeb / Sinai",
                        "Exodus 3:1-6",
                        identification_status="disputed",
                        identification_confidence="disputed",
                    ),
                    "dispute_status": "identification_uncertainty",
                },
            ]
        )
    return DomainLookup(domain="maps", records=records, query_status="complete")


def _empty_archaeology_provider(**_request: Any) -> DomainLookup:
    return DomainLookup(domain="archaeology", records=(), query_status="complete")


class _ASGIClient:
    def __init__(self, app: FastAPI) -> None:
        self.app = app

    def get(self, path: str, *, params: dict[str, Any] | None = None) -> httpx.Response:
        async def request() -> httpx.Response:
            _keep_direct_asgi_loop_waking()
            transport = httpx.ASGITransport(app=self.app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:
                return await client.get(path, params=params)

        return asyncio.run(request())


def _client(service: NarrativeExplorerService) -> _ASGIClient:
    app = FastAPI()
    register_narrative_explorer_routes(app, service=service)
    return _ASGIClient(app)


def _service(
    library: Any,
    *,
    map_provider=_map_provider,
    archaeology_provider=_empty_archaeology_provider,
) -> NarrativeExplorerService:
    return NarrativeExplorerService(
        study_db_path=PROJECT_ROOT / ".bhf-data" / "study.sqlite",
        canonical_library_provider=lambda: library,
        maps_lookup_provider=map_provider,
        archaeology_lookup_provider=archaeology_provider,
    )


def _coverage(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {entry["domain"]: entry for entry in payload["coverage"]}


def _item(payload: dict[str, Any], item_id: str) -> dict[str, Any]:
    return next(item for item in payload["items"] if item["id"] == item_id)


def test_versioned_route_returns_valid_deterministic_chapter_and_range_projections(ckl_library):
    client = _client(_service(ckl_library))

    for book, chapter in PILOTS:
        chapter_response = client.get(f"/api/narrative-explorer/v1/passages/{book}/{chapter}")
        assert chapter_response.status_code == 200
        chapter_payload = chapter_response.json()
        validate_projection(chapter_payload)
        assert chapter_payload["schema_version"] == "1.0"
        assert chapter_payload["passage"]["scope"] == "chapter"
        assert client.get(f"/api/narrative-explorer/v1/passages/{book}/{chapter}").json() == chapter_payload

        range_response = client.get(
            f"/api/narrative-explorer/v1/passages/{book}/{chapter}",
            params={"verse_start": 1, "verse_end": 2},
        )
        assert range_response.status_code == 200
        range_payload = range_response.json()
        validate_projection(range_payload)
        assert range_payload["passage"]["scope"] == "verse_range"
        assert range_payload["passage"]["verse_start"] == 1
        assert range_payload["passage"]["verse_end"] == 2


def test_genesis_6_exposes_scoped_cultural_evidence_without_book_level_cross_references(ckl_library):
    payload = _client(_service(ckl_library)).get(
        "/api/narrative-explorer/v1/passages/Genesis/6"
    ).json()
    validate_projection(payload)

    sons = _item(
        payload,
        "ckl:genesis-flood-postflood-context#evidence:g6-sons-of-god-interpretive-positions",
    )
    assert sons["object_type"] == "cultural_background"
    assert sons["certainty"] == "disputed"
    assert sons["dispute_status"] == "major_scholarly_disagreement"
    assert all(
        "Exodus 1" not in str(edge) and "Psalm 105" not in str(edge) and "Matthew 1" not in str(edge)
        for edge in payload["connections"]
    )
    assert not any(
        phrase in str(item.get("claim_text") or "").casefold()
        for item in payload["items"]
        for phrase in ("therefore the divine council interpretation is certain", "proves the sons of god are")
    )

    narrow = _client(_service(ckl_library)).get(
        "/api/narrative-explorer/v1/passages/Genesis/6",
        params={"verse_start": 1, "verse_end": 2},
    ).json()
    evidence_ids = {item["evidence_id"] for item in narrow["items"] if item.get("evidence_id")}
    assert "g6-sons-of-god-interpretive-positions" in evidence_ids
    assert "g6-nephilim-and-mighty-men" not in evidence_ids
    assert "g6-evil-intention-and-violence" not in evidence_ids


def test_literary_and_cultural_evidence_keep_observation_interpretation_and_source_limits(ckl_library):
    client = _client(_service(ckl_library))
    cases = (
        (
            "1 Chronicles", 16,
            "ckl:1-chronicles#evidence:first-chronicles-16-36-five-book-psalter",
            "literary-convention", "1 Chronicles 16:36",
            "longacre-psalter-compiled-2025", "Longacre argues",
        ),
        (
            "John", 10,
            "ckl:john#evidence:john-10-22-dedication-term-and-winter",
            "cultural-practice", "John 10:22",
            "foerster-john10-enkainia-2016", "This proposal is reported from the abstract only",
        ),
    )

    for book, chapter, item_id, evidence_type, anchor, source_id, interpretation_marker in cases:
        response = client.get(f"/api/narrative-explorer/v1/passages/{book}/{chapter}")
        assert response.status_code == 200
        payload = response.json()
        validate_projection(payload)
        item = _item(payload, item_id)

        assert item["record_kind"] == "evidence"
        assert item["evidence_category"] == evidence_type
        assert item["certainty"] in {"disputed", "plausible"}
        assert item["dispute_status"] in {"major_scholarly_disagreement", "interpretive_uncertainty"}
        assert anchor in {entry["reference"] for entry in item["applicable_passage_anchors"]}
        assert source_id in item["source_ids"]
        assert item["rationale"]["primary_observation"]
        assert interpretation_marker in item["rationale"]["scholarly_interpretation"]


def test_obadiah_verse_seven_note_projects_to_its_canonical_chapter(ckl_library):
    payload = _client(_service(ckl_library)).get(
        "/api/narrative-explorer/v1/passages/Obadiah/1"
    ).json()
    validate_projection(payload)

    note = next(
        item for item in payload["items"]
        if item["record_kind"] == "interpretive_note"
        and item["rationale"].get("rationale") == "No ally is named."
    )

    assert note["applicable_passage_anchors"]
    assert {anchor["reference"] for anchor in note["applicable_passage_anchors"]} == {
        "Obadiah 1:7"
    }
    assert note["source_ids"] == ["obadiah-masoretic", "nogalski-obadiah"]


def test_related_passage_routes_cover_real_research_examples_without_shared_scope_inference(ckl_library):
    client = _client(_service(ckl_library))
    references = [
        ("Genesis", 1), ("Genesis", 3), ("Genesis", 6),
        ("Deuteronomy", 32), ("Psalm", 82), ("Job", 1),
        ("Isaiah", 43), ("Ezekiel", 37), ("John", 1), ("John", 2),
        ("Ephesians", 2), ("Revelation", 21),
    ]
    payloads = {}
    for book, chapter in references:
        response = client.get(f"/api/narrative-explorer/v1/passages/{book}/{chapter}")
        assert response.status_code == 200
        payload = response.json()
        validate_projection(payload)
        payloads[(book, chapter)] = payload

    def bridge_destinations(book, chapter):
        return {
            route["destination_passage"]
            for route in payloads[(book, chapter)]["related_passages"]["evidence_backed_bridges"]
        }

    assert "John 1:1-5" in bridge_destinations("Genesis", 1)
    assert {"Revelation 12:9", "Exodus 25:18-22", "1 Kings 6:23-35"}.issubset(bridge_destinations("Genesis", 3))
    assert "Jude 1:6" in bridge_destinations("Genesis", 6)
    assert "Zechariah 3:1-2" in bridge_destinations("Job", 1)
    assert "Genesis 1:1-5" in bridge_destinations("John", 1)
    assert {"1 Kings 8:10-13", "Ephesians 2:19-22"}.issubset(bridge_destinations("John", 2))
    assert {"John 2:19-21", "Revelation 21:1-3"}.issubset(bridge_destinations("Ephesians", 2))
    assert "Ephesians 2:19-22" in bridge_destinations("Revelation", 21)
    assert not bridge_destinations("Deuteronomy", 32)
    assert not bridge_destinations("Psalm", 82)
    assert not bridge_destinations("Isaiah", 43)
    assert not bridge_destinations("Ezekiel", 37)
    assert payloads[("Genesis", 1)]["related_passages"]["authored_relationships"]
    assert payloads[("Revelation", 21)]["related_passages"]["authored_relationships"]


def test_mark_1_composite_quotation_keeps_source_direction_from_both_endpoints(ckl_library):
    client = _client(_service(ckl_library))
    routes = {
        "Exodus 23:20": ("Exodus", 23, "mark-1-exodus-23-20"),
        "Malachi 3:1": ("Malachi", 3, "mark-1-malachi-3-1"),
        "Isaiah 40:3": ("Isaiah", 40, "mark-1-isaiah-40-3"),
    }

    mark_payload = client.get("/api/narrative-explorer/v1/passages/Mark/1").json()
    mark_routes = {
        route["id"]: route
        for route in mark_payload["related_passages"]["evidence_backed_bridges"]
    }
    for source_reference, (book, chapter, bridge_id) in routes.items():
        route = mark_routes[bridge_id]
        assert route["source_passage"] == "Mark 1:2-3"
        assert route["destination_passage"] == source_reference
        assert route["source_text_passage"] == source_reference
        assert route["receiving_text_passage"] == "Mark 1:2-3"
        assert route["relationship_category"] == "direct_quotation"

        source_payload = client.get(
            f"/api/narrative-explorer/v1/passages/{book}/{chapter}"
        ).json()
        reverse = next(
            bridge
            for bridge in source_payload["related_passages"]["evidence_backed_bridges"]
            if bridge["id"] == bridge_id
        )
        assert reverse["source_passage"] == source_reference
        assert reverse["destination_passage"] == "Mark 1:2-3"
        assert reverse["source_text_passage"] == source_reference
        assert reverse["receiving_text_passage"] == "Mark 1:2-3"


def test_jonah_matthew_reception_bridge_projects_exact_support_in_both_directions(ckl_library):
    client = _client(_service(ckl_library))
    bridge_id = "jonah-1-17-matthew-12-40-sign-of-jonah"
    endpoints = (
        ("Jonah", 1, "Jonah 1:17", "Matthew 12:40"),
        ("Matthew", 12, "Matthew 12:40", "Jonah 1:17"),
    )

    routes = []
    for book, chapter, selected, destination in endpoints:
        payload = client.get(f"/api/narrative-explorer/v1/passages/{book}/{chapter}").json()
        validate_projection(payload)
        candidates = [
            route for route in payload["related_passages"]["evidence_backed_bridges"]
            if route["id"] == bridge_id
        ]
        assert len(candidates) == 1
        pair_routes = [
            route for route in payload["related_passages"]["evidence_backed_bridges"]
            if route.get("source_text_passage") == "Jonah 1:17"
            and route.get("receiving_text_passage") == "Matthew 12:40"
        ]
        assert len(pair_routes) == 1
        assert pair_routes[0]["id"] == bridge_id
        route = candidates[0]
        assert route["source_passage"] == selected
        assert route["destination_passage"] == destination
        assert route["source_text_passage"] == "Jonah 1:17"
        assert route["receiving_text_passage"] == "Matthew 12:40"
        assert route["direction"] == "source_to_receiving_text"
        assert route["relationship_category"] == "later_canonical_reception"
        assert route["evidence_layer"] == "later_reception"
        assert "predict" not in route["explanation"].casefold()
        assert route["explanation"] == (
            "Matthew 12:40 explicitly compares Jonah’s narrated three days and nights in the fish "
            "with the Son of Man’s time in the heart of the earth. Jonah 1:17 is standard English "
            "numbering for MT/LXX Jonah 2:1."
        )
        assert route["uncertainty"] == (
            "Ancient time reckoning and idiom leave the chronology unsettled; the expression "
            "‘heart of the earth’ and the comparison’s broader theological interpretation also "
            "remain uncertain."
        )
        assert route["supporting_records"] == [{
            "id": "ckl:jonah#claim:jonah-three-days",
            "object_id": "jonah",
            "record_kind": "claim",
            "record_id": "jonah-three-days",
            "record_locator": None,
            "identity_status": "recorded",
            "statement": (
                "Three days and three nights is a narrated duration for Jonah in the fish and later "
                "becomes important in Matthew 12:40; attempts to derive a precise biological "
                "chronology exceed the text."
            ),
            "certainty": "textually_explicit",
            "dispute_status": "minor_scholarly_disagreement",
            "source_ids": ["jonah-masoretic", "jonah-new-testament"],
        }]
        assert [
            {key: source[key] for key in ("id", "object_id", "title", "locator", "source_type")}
            for source in route["supporting_sources"]
        ] == [
            {
                "id": "jonah-masoretic",
                "object_id": "jonah",
                "title": "Masoretic Text of Jonah",
                "locator": "Jonah 1:1-4:11, with MT chapter numbering",
                "source_type": "scripture",
            },
            {
                "id": "jonah-new-testament",
                "object_id": "jonah",
                "title": "New Testament sign-of-Jonah passages",
                "locator": "Matthew 12:38-41; 16:1-4; Luke 11:29-32",
                "source_type": "scripture",
            },
        ]
        assert all(source["object_id"] == "jonah" for source in route["supporting_sources"])
        assert len(payload["related_passages"]["evidence_backed_bridges"]) == len({
            route["id"] for route in payload["related_passages"]["evidence_backed_bridges"]
        })
        routes.append(route)

    assert routes[0]["source_passage"] == "Jonah 1:17"
    assert routes[1]["source_passage"] == "Matthew 12:40"


def test_handoff_projection_keeps_held_or_unrefined_pairs_out_of_confirmed_routes(ckl_library):
    client = _client(_service(ckl_library))
    for book, chapter in (("Psalm", 22), ("Mark", 15), ("Deuteronomy", 32), ("Psalm", 82)):
        response = client.get(f"/api/narrative-explorer/v1/passages/{book}/{chapter}")
        assert response.status_code == 200
        related = response.json()["related_passages"]
        assert related["authored_relationships"] == []
        assert related["evidence_backed_bridges"] == []
        assert "held_candidates" not in related

    acts = client.get("/api/narrative-explorer/v1/passages/Acts/2").json()["related_passages"]
    authored_psalm_routes = [
        route for route in acts["authored_relationships"]
        if route["destination_passage"] == "Psalm 110:1-7"
    ]
    assert authored_psalm_routes
    assert any(
        "ckl:messiah-theme#source:psalm-110" in route["supporting_record_ids"]
        for route in authored_psalm_routes
    )
    assert "held_candidates" not in acts


def test_psalm_82_discloses_council_context_and_keeps_explicit_text_distinct_from_dispute(ckl_library):
    payload = _client(_service(ckl_library)).get(
        "/api/narrative-explorer/v1/passages/Psalm/82"
    ).json()
    validate_projection(payload)

    claim = _item(payload, "ckl:ancient-divine-assembly-imagery#claim:psalm-82-assembly-text")
    assert claim["certainty"] == "textually_explicit"
    assert claim["dispute_status"] == "major_scholarly_disagreement"
    assert claim["interpretation_state"] == "disputed"
    assert not any(item["object_type"] == "theme" for item in payload["items"])


def test_deuteronomy_32_ckl_manuscript_witness_survives_empty_archaeology_lookup(ckl_library):
    payload = _client(_service(ckl_library)).get(
        "/api/narrative-explorer/v1/passages/Deuteronomy/32"
    ).json()
    validate_projection(payload)

    witness = _item(
        payload,
        "ckl:ancient-divine-assembly-imagery#evidence:deuteronomy-32-8-manuscript-variant",
    )
    assert witness["evidence_category"] == "manuscript"
    assert witness["certainty"] == "disputed"
    assert _coverage(payload)["archaeology"]["state"] == "not_represented"
    assert "ulrich-biblical-qumran-scrolls-2010" in witness["source_ids"]
    assert all(edge["connection_type"] != "direct_quotation" for edge in payload["connections"])


def test_acts7_nile_anchor_is_present_without_displayable_coordinates(ckl_library):
    nile_lookup = DomainLookup(
        domain="maps",
        query_status="complete",
        records=[{
            "id": "openbible-a012705",
            "name": "Nile",
            "marker_kind": "place",
            "description": "Existing Nile passage association.",
            "confidence": "unknown",
            "source_id": "openbible-info-bible-geocoding-data",
            "source_name": "OpenBible.info Bible Geocoding Data",
            "source_url": "https://www.openbible.info/geo/",
            "periods": [],
            "related_references": [{
                "id": "openbible-ref-openbible-a012705-45",
                "book": "Acts",
                "chapter": 7,
                "verse_start": 19,
                "verse_end": 19,
                "relationship_type": "directly_named",
                "notes": "Imported from OpenBible.info Bible Geocoding Data.",
            }],
        }],
    )
    payload = _client(_service(ckl_library, map_provider=lambda **_request: nile_lookup)).get(
        "/api/narrative-explorer/v1/passages/Acts/7"
    ).json()
    validate_projection(payload)

    nile = _item(payload, "maps:openbible-a012705")
    assert nile["title"] == "Nile"
    assert any(
        anchor["reference"] == "Acts 7:19" and anchor["relationship"] == "directly_named"
        for anchor in nile["passage_anchors"]
    )
    assert nile.get("coordinates_displayable") is not True
    assert nile.get("stored_coordinates") is None
    assert nile["navigation"]["target_id"] == "openbible-a012705"


def test_genesis_2_and_3_keep_eden_coordinates_unidentified_and_require_client_selection(ckl_library):
    client = _client(_service(ckl_library))
    for chapter in (2, 3):
        payload = client.get(f"/api/narrative-explorer/v1/passages/Genesis/{chapter}").json()
        eden = _item(payload, "maps:eden")
        assert eden["stored_coordinates"] == {"latitude": 31.0, "longitude": 35.0}
        assert eden["coordinates_displayable"] is False
        assert eden["place_identification_confidence"] == "unknown"
        navigation = next(item for item in payload["navigation"] if item["target_id"] == "eden")
        assert navigation["href"] == "/api/maps/biblical-places"
        assert navigation["selection_required"] is True
        assert "sacred_space" not in eden["geography_kind"]


def test_exodus_3_keeps_physical_places_uncertainty_and_conceptual_language_separate(ckl_library):
    payload = _client(_service(ckl_library)).get(
        "/api/narrative-explorer/v1/passages/Exodus/3"
    ).json()

    midian = _item(payload, "maps:midian")
    horeb = _item(payload, "maps:horeb-sinai")
    assert midian["geography_kind"] == "physical_place"
    assert midian["coordinates_displayable"] is True
    assert horeb["dispute_status"] == "identification_uncertainty"
    assert horeb["coordinates_displayable"] is False
    assert any(item["object_type"] == "theology" and item["geography_kind"] != "physical_place" for item in payload["items"])
    presence_theme = _item(payload, "ckl:presence-theme")
    divine_presence = _item(payload, "ckl:divine-presence")
    cosmic = next(
        section
        for section in payload["sections"]
        if section["id"] == "divine_council_cosmic_geography"
    )
    assert presence_theme["id"] not in cosmic["item_ids"]
    assert divine_presence["id"] not in cosmic["item_ids"]
    # The CKL presence themes remain outside the cosmic section. Public Naked
    # Bible observations with their own cosmic classification remain eligible.
    assert cosmic["item_ids"]
    assert all(item_id.startswith("naked_bible:") for item_id in cosmic["item_ids"])
    assert cosmic["state"] == "available"
    assert "Passage-linked items are available" in cosmic["description"]
    for navigation in payload["navigation"]:
        if navigation["kind"] in {"map_place", "map_route"}:
            assert navigation["selection_required"] is True


def test_invalid_passages_return_safe_errors_and_ckl_failure_is_unavailable():
    empty_library = _CanonicalLibrary()
    client = _client(_service(empty_library))

    assert client.get("/api/narrative-explorer/v1/passages/NotABook/1").status_code == 404
    assert client.get("/api/narrative-explorer/v1/passages/Genesis/999").status_code == 404
    assert client.get(
        "/api/narrative-explorer/v1/passages/Genesis/1",
        params={"verse_start": 3, "verse_end": 2},
    ).status_code == 422
    assert client.get(
        "/api/narrative-explorer/v1/passages/Genesis/1",
        params={"verse_end": 3},
    ).status_code == 422

    empty = client.get("/api/narrative-explorer/v1/passages/Genesis/1")
    assert empty.status_code == 200
    assert _coverage(empty.json())["ckl"]["state"] == "not_represented"

    unavailable_service = NarrativeExplorerService(
        study_db_path=PROJECT_ROOT / ".bhf-data" / "study.sqlite",
        canonical_library_provider=None,
        maps_lookup_provider=_map_provider,
        archaeology_lookup_provider=_empty_archaeology_provider,
    )
    unavailable = _client(unavailable_service).get("/api/narrative-explorer/v1/passages/Genesis/1")
    assert unavailable.status_code == 503
    assert unavailable.json() == {"error": "canonical_lookup_unavailable"}


def test_independent_domain_failures_and_partial_results_keep_accurate_coverage(ckl_library):
    library = ckl_library

    def failed_maps(**_request: Any) -> DomainLookup:
        raise OSError("do-not-disclose-maps-path-/secret/config")

    payload = _client(
        _service(library, map_provider=failed_maps, archaeology_provider=lambda **_: (_ for _ in ()).throw(RuntimeError("do-not-disclose-archaeology-detail")))
    ).get("/api/narrative-explorer/v1/passages/Genesis/1").json()
    validate_projection(payload)
    coverage = _coverage(payload)
    assert coverage["ckl"]["query_status"] == "complete"
    assert coverage["maps"]["query_status"] == "failed"
    assert coverage["maps"]["state"] == "unknown"
    assert coverage["archaeology"]["query_status"] == "failed"
    assert coverage["archaeology"]["state"] == "unknown"
    assert coverage["ckl"]["state"] == "available"
    assert _item(payload, "ckl:genesis")
    cosmic = next(
        section
        for section in payload["sections"]
        if section["id"] == "divine_council_cosmic_geography"
    )
    ancient_cosmology_id = (
        "ckl:mesopotamian-creation-and-flood-comparisons"
        "#evidence:enuma-elish-cosmic-ordering-comparison"
    )
    assert ancient_cosmology_id in cosmic["item_ids"]
    assert cosmic["state"] == "partial"
    assert "do-not-disclose" not in str(payload)
    assert "/secret/config" not in str(payload)
    assert "/home/" not in str(payload)

    partial = _client(
        _service(
            library,
            map_provider=lambda **_: DomainLookup(
                domain="maps",
                records=[_map_record("midian", "Midian", "Exodus 3:1-2")],
                query_status="partial",
                reason_code="map_result_limit_reached",
                missing_subdomains=["routes"],
            ),
        )
    ).get("/api/narrative-explorer/v1/passages/Exodus/3").json()
    assert _coverage(partial)["maps"]["state"] == "partial"
    assert _coverage(partial)["maps"]["reason_code"] == "map_result_limit_reached"


def test_narrative_map_lookup_adds_explicit_links_alongside_text_matches(monkeypatch):
    import bhf_web.services.narrative_explorer as service_module

    calls: list[tuple[str, bool]] = []
    monkeypatch.setattr(service_module, "require_current_study_database", lambda _path: None)

    def places(**arguments: Any) -> dict[str, Any]:
        calls.append(("places", arguments.get("include_reference_matches", False)))
        return {"markers": [{"id": "text-jericho"}, {"id": "anchor-nile"}], "matched_terms": {"text-jericho": ["Jericho"]}}

    def routes(**arguments: Any) -> dict[str, Any]:
        calls.append(("routes", arguments.get("include_reference_matches", False)))
        return {"routes": [], "matched_terms": {}}

    monkeypatch.setattr(service_module, "resolve_places_for_passage", places)
    monkeypatch.setattr(service_module, "get_map_routes_for_passage", routes)
    lookup = NarrativeExplorerService(
        study_db_path=PROJECT_ROOT / ".bhf-data" / "study.sqlite",
    )._lookup_maps(
        book="Acts",
        chapter=7,
        verse_start=None,
        verse_end=None,
        passage_text="They came to Jericho.",
    )

    assert calls == [("places", True), ("routes", True)]
    assert lookup.query_status == "complete"
    assert [record["id"] for record in lookup.records] == ["text-jericho", "anchor-nile"]


def test_api_serializes_curated_reception_with_separate_temporal_and_approval_metadata(ckl_library):
    payload = _client(_service(ckl_library)).get(
        "/api/narrative-explorer/v1/passages/Acts/2"
    ).json()
    validate_projection(payload)
    edge = next(
        connection for connection in payload["connections"]
        if connection["source_id"] == "ckl:messiah-theme"
        and connection["target_id"] == "ckl:resurrection-theme"
        and connection["original_relationship_type"] == "vindication-pattern"
    )

    assert edge["temporal_layer"] == "unknown"
    assert edge["connection_type"] == "later_canonical_reception"
    assert edge["curation"]["classification"] == "later_canonical_reception"
    assert edge["curation"]["curation_confidence"] == "moderate"
    assert edge["curation"]["ckl_evidence_certainty"] == {
        "status": "not_recorded",
        "records": [],
    }
    assert edge["curation"]["human_scholarly_approval"] == "not_recorded"
    assert edge["curation"]["curation_status"] == "curated_for_explorer"
    assert edge["basis"]["notes"] == "suffering leads to vindication"
    assert "Acts 2:22-36" in edge["curation"]["supporting_passages"]
    assert edge["curation"]["supporting_ckl_sources"]


def test_api_serializes_passage_scoped_divine_assembly_curation_and_ckl_provenance(ckl_library):
    payload = _client(_service(ckl_library)).get(
        "/api/narrative-explorer/v1/passages/Deuteronomy/32"
    ).json()
    validate_projection(payload)
    edge = next(
        connection for connection in payload["connections"]
        if connection["source_id"] == "ckl:ancient-divine-assembly-imagery"
        and connection["target_id"] == "ckl:deuteronomy"
        and connection["original_relationship_type"] == "textual-variant-context"
    )

    assert edge["connection_type"] == "interpretive_association"
    assert edge["basis"]["notes"] == "Deuteronomy 32:8-9 requires manuscript-specific handling."
    assert edge["basis"]["weight"] == 9
    assert edge["temporal_layer"] == "unknown"
    assert edge["curation"]["applicable_passages"] == ["Deuteronomy 32:8-9"]
    assert "Masoretic Text" in edge["curation"]["textual_observation"]
    assert "4QDeut-j" in edge["curation"]["textual_observation"]
    assert "Old Greek" in edge["curation"]["textual_observation"]
    assert edge["curation"]["human_scholarly_approval"] == "not_recorded"
    assert edge["curation"]["ckl_evidence_certainty"] == {
        "status": "not_recorded",
        "records": [],
    }
    assert any(
        source["object_id"] == "ancient-divine-assembly-imagery"
        and source["source_id"] == "ulrich-biblical-qumran-scrolls-2010"
        for source in edge["curation"]["supporting_ckl_sources"]
    )
    assert edge["curation"]["supporting_passages"] == ["Deuteronomy 32:8-9"]


def test_reader_journey_passages_return_their_exact_curated_ckl_relationships(ckl_library):
    journeys = (
        (
            "Deuteronomy", 32, 8, 9, "ckl:ancient-divine-assembly-imagery", "ckl:deuteronomy",
            "textual-variant-context", "interpretive_association", "Deuteronomy 32:8-9",
            ["Deuteronomy 32:8-9"], ["Deuteronomy 32:8-9"],
        ),
        (
            "Psalm", 82, 1, 8, "ckl:ancient-divine-assembly-imagery", "ckl:psalms",
            "primary-textual-context", "interpretive_association", "Psalms 82:1-8",
            ["Psalm 82:1-8"], ["Psalm 82:1-8"],
        ),
        (
            "Job", 1, 6, 12, "ckl:ancient-divine-assembly-imagery", "ckl:job",
            "heavenly-scene-context", "shared_literary_motif", "Job 1:6-12",
            ["Job 1:6-12", "Job 2:1-7"], ["Job 1:6-12", "Job 2:1-7"],
        ),
        (
            "Job", 2, 1, 7, "ckl:ancient-divine-assembly-imagery", "ckl:job",
            "heavenly-scene-context", "shared_literary_motif", "Job 2:1-7",
            ["Job 1:6-12", "Job 2:1-7"], ["Job 1:6-12", "Job 2:1-7"],
        ),
        (
            "Exodus", 14, 21, 31, "ckl:the-exodus", "ckl:new-exodus-theme",
            "fulfillment-framework", "thematic_relationship", "Exodus 14:21-31",
            ["Exodus 14:21-31"], ["Exodus 14:21-31", "Isaiah 43:16-21", "Isaiah 40:1-11"],
        ),
        (
            "2 Kings", 24, 8, 20, "ckl:exile-theme", "ckl:babylonian-exile",
            "historical-anchor", "thematic_relationship", "2 Kings 24:8-20",
            ["2 Kings 24:8-20", "2 Kings 25:1-30"],
            ["2 Kings 24:8-20", "2 Kings 25:1-30", "Jeremiah 29:1-14"],
        ),
        (
            "2 Kings", 25, 1, 30, "ckl:exile-theme", "ckl:babylonian-exile",
            "historical-anchor", "thematic_relationship", "2 Kings 25:1-30",
            ["2 Kings 24:8-20", "2 Kings 25:1-30"],
            ["2 Kings 24:8-20", "2 Kings 25:1-30", "Jeremiah 29:1-14"],
        ),
    )
    client = _client(_service(ckl_library))

    for (
        book, chapter, verse_start, verse_end, source_id, target_id, label, classification, passage,
        applicable_passages, supporting_passages,
    ) in journeys:
        payload = client.get(
            f"/api/narrative-explorer/v1/passages/{book}/{chapter}",
            params={"verse_start": verse_start, "verse_end": verse_end},
        ).json()
        validate_projection(payload)
        assert payload["passage"]["reference"] == passage
        edge = next(
            connection for connection in payload["connections"]
            if connection["source_id"] == source_id
            and connection["target_id"] == target_id
            and connection["original_relationship_type"] == label
        )
        assert edge["direction"] == "one_way"
        assert edge["reverse_edge_id"] is None
        assert edge["basis"]["kind"] == "ckl_related_object"
        assert edge["connection_type"] == classification
        assert edge["curation"]["applicable_passages"]
        assert edge["curation"]["applicable_passages"] == applicable_passages
        assert edge["curation"]["supporting_passages"] == supporting_passages
        assert edge["curation"]["human_scholarly_approval"] == "not_recorded"
        assert edge["curation"]["supporting_ckl_sources"]
        assert edge["basis"]["notes"]
        assert edge["basis"]["weight"] is not None
        assert any(item["id"] == source_id for item in payload["items"])


def test_archaeology_resolver_limit_is_reported_as_partial(monkeypatch):
    import bhf_web.services.narrative_explorer as service_module

    records = [{"id": f"archaeology-{index}"} for index in range(25)]

    class _Archaeology:
        def for_passage(self, **arguments):
            assert arguments["limit"] == 25
            return {"archaeological_items": records}

    monkeypatch.setattr(service_module, "require_current_study_database", lambda _path: None)
    monkeypatch.setattr(service_module, "ArchaeologyService", lambda _path: _Archaeology())
    lookup = NarrativeExplorerService(
        study_db_path=PROJECT_ROOT / ".bhf-data" / "study.sqlite",
    )._lookup_archaeology(
        book="Genesis",
        chapter=1,
        verse_start=None,
        verse_end=None,
        passage_text="",
    )

    assert lookup.query_status == "partial"
    assert lookup.reason_code == "archaeology_result_limit_reached"
    assert lookup.missing_subdomains == ("remaining_archaeology_items",)
    assert len(lookup.records) == 25


def test_default_ckl_provider_never_builds_an_index_for_a_read_request(monkeypatch, tmp_path):
    import bhf_web.services.narrative_explorer as service_module
    from framework.canonical_library import CKLRepositoryConfig

    database_path = tmp_path / "missing-ckl.sqlite"
    expected_library = object()
    config = CKLRepositoryConfig(
        backend="sqlite",
        database_path=str(database_path),
        stale_database_policy="rebuild",
        read_only=False,
    )

    class _JsonRepository:
        def __init__(self, *, root):
            self.library = expected_library

    monkeypatch.setattr(service_module, "repository_config_from_env", lambda _base: config)
    monkeypatch.setattr(service_module, "JsonCanonicalRepository", _JsonRepository)

    assert service_module.NarrativeExplorerService._default_canonical_library() is expected_library
    assert not database_path.exists()


def test_ckl_lookup_uses_inventory_bound_not_a_small_fixed_cap_and_keeps_parent_ids_unique():
    objects = []
    for index in range(125):
        objects.append(
            {
                "id": f"large-fixture-{index:03d}",
                "type": "cultural_background",
                "title": f"Fixture {index}",
                "scripture_references": [],
                "sources": [],
                "claims": [],
                "evidence_items": [
                    {
                        "id": "shared-local-evidence",
                        "title": f"Witness {index}",
                        "description": "Recorded evidence " + ("x" * 1300),
                        "evidence_type": "manuscript",
                        "assertion_type": "primary-evidence",
                        "scripture_references": ["Genesis 1:1-2"],
                        "source_ids": ["missing-source"],
                    }
                ],
            }
        )
    library = _CanonicalLibrary(objects)
    response = _client(_service(library)).get("/api/narrative-explorer/v1/passages/Genesis/1")
    assert response.status_code == 200
    payload = response.json()
    validate_projection(payload)
    assert library.calls == [("Genesis 1", 125, {"include_placeholders": True})]
    evidence_items = [item for item in payload["items"] if item["record_kind"] == "evidence"]
    assert len(evidence_items) == 125
    assert _item(payload, "ckl:large-fixture-124#evidence:shared-local-evidence")
    unresolved = evidence_items[0]["sources"][0]
    assert unresolved["id"] == "missing-source"
    assert unresolved["details_available"] is False
    assert len(response.content) > 100_000


def test_projection_does_not_expose_personal_study_data_or_mutate_injected_records():
    record = {
        "id": "privacy-fixture",
        "type": "cultural_background",
        "title": "Public context",
        "scripture_references": [],
        "private_notes": ["private value"],
        "user_study_history": ["private passage"],
        "evidence_items": [
            {
                "id": "evidence",
                "title": "Public evidence",
                "description": "Authored public evidence.",
                "scripture_references": ["Genesis 1:1-2"],
                "personal_note": "private value",
            }
        ],
    }
    before = deepcopy(record)
    payload = _client(_service(_CanonicalLibrary([record]))).get(
        "/api/narrative-explorer/v1/passages/Genesis/1"
    ).json()

    assert "private value" not in str(payload)
    assert "private_notes" not in str(payload)
    assert "user_study_history" not in str(payload)
    assert record == before


def test_app_registers_only_the_versioned_route_and_preserves_existing_api_routes():
    from bhf_web.app import create_app

    paths = {getattr(route, "path", "") for route in create_app().routes}
    assert "/api/narrative-explorer/v1/passages/{book}/{chapter}" in paths
    assert "/api/narrative-explorer/passages/{book}/{chapter}" not in paths
    assert "/api/study/companion-context" in paths
    assert "/api/canonical/entities-for-passage" in paths
    assert "/api/maps/places-for-passage" in paths
    assert "/api/archaeology/for-passage" in paths
    assert "/api/commentary/{book}/{chapter}" in paths


def test_app_ckl_provider_closes_and_reopens_with_application_lifecycle():
    from bhf_web.app import create_app

    app = create_app()
    provider = app.state.ckl_provider

    async def exercise_lifecycles() -> None:
        async with app.router.lifespan_context(app):
            assert provider.snapshot()["closed"] is False
        assert provider.snapshot()["closed"] is True
        async with app.router.lifespan_context(app):
            assert provider.snapshot()["closed"] is False
        assert provider.snapshot()["closed"] is True

    asyncio.run(exercise_lifecycles())


def test_versioned_api_preserves_cosmic_role_and_uncertain_place_safety(ckl_library):
    client = _client(_service(ckl_library))
    payload = client.get("/api/narrative-explorer/v1/passages/Genesis/3").json()

    cherubim = _item(
        payload,
        "ckl:genesis#evidence:g3-cherubim-biblical-sacred-space-context",
    )
    eden = _item(payload, "maps:eden")

    assert cherubim["cosmic_geography_role"] == "sacred_space_guarding_context"
    assert eden["place_identification_confidence"] == "unknown"
    assert eden["coordinates_displayable"] is False
    assert eden["stored_coordinates"] == {"latitude": 31.0, "longitude": 35.0}


def test_explorer_initialization_does_not_block_unrelated_fastapi_route(tmp_path: Path) -> None:
    import threading

    from fastapi import FastAPI

    entered = threading.Event()
    release = threading.Event()
    health_started = threading.Event()

    class Library:
        objects_by_id = {}

        def retrieve_by_scripture_reference(self, _reference, *, limit, **_filters):
            return []

    def blocking_provider():
        entered.set()
        assert release.wait(timeout=3), "the test did not release Explorer initialization"
        return Library()

    service = NarrativeExplorerService(
        study_db_path=tmp_path / "study.sqlite",
        canonical_library_provider=blocking_provider,
        maps_lookup_provider=lambda **_args: DomainLookup(
            domain="maps", records=(), query_status="complete"
        ),
        archaeology_lookup_provider=lambda **_args: DomainLookup(
            domain="archaeology", records=(), query_status="complete"
        ),
    )
    app = FastAPI()
    register_narrative_explorer_routes(app, service=service)

    @app.get("/health")
    async def health():
        health_started.set()
        return {"status": "ok"}

    async def exercise() -> None:
        nonlocal explorer_response
        _keep_direct_asgi_loop_waking()
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://reader.test",
            ) as client:
                explorer = asyncio.create_task(
                    client.get("/api/narrative-explorer/v1/passages/Genesis/2")
                )
                assert await asyncio.to_thread(entered.wait, 1)
                health_response = await asyncio.wait_for(client.get("/health"), timeout=1)
                assert health_response.json() == {"status": "ok"}
                assert health_started.is_set()
                release.set()
                explorer_response = await explorer
        finally:
            release.set()

    explorer_response = None
    asyncio.run(exercise())
    assert explorer_response is not None
    assert explorer_response.status_code == 200


def test_concurrent_explorer_requests_share_one_verified_provider_initialization(
    tmp_path: Path,
) -> None:
    import json
    import threading

    from fastapi import FastAPI

    from bhf_web.services.ckl_provider import VerifiedCKLProvider
    from framework.canonical_library.repository import CKLRepositoryConfig

    root = tmp_path / "ckl-source"
    (root / "objects" / "books").mkdir(parents=True)
    (root / "manifest.json").write_text(
        json.dumps({"framework_version": "test", "schema_version": "test"}),
        encoding="utf-8",
    )
    (root / "objects" / "books" / "fixture.json").write_text(
        '{"id":"fixture"}',
        encoding="utf-8",
    )
    entered = threading.Event()
    release = threading.Event()
    calls = 0
    calls_lock = threading.Lock()

    class Library:
        objects_by_id = {}

        def retrieve_by_scripture_reference(self, _reference, *, limit, **_filters):
            return []

    library = Library()

    def loader(_config):
        nonlocal calls
        with calls_lock:
            calls += 1
        entered.set()
        assert release.wait(timeout=5), "test did not release provider initialization"
        return library

    provider = VerifiedCKLProvider(
        config_provider=lambda: CKLRepositoryConfig(
            backend="json",
            json_root=str(root),
            read_only=True,
        ),
        library_loader=loader,
    )
    service = NarrativeExplorerService(
        study_db_path=tmp_path / "study.sqlite",
        canonical_library_provider=provider.get_library,
        maps_lookup_provider=lambda **_args: DomainLookup(
            domain="maps", records=(), query_status="complete"
        ),
        archaeology_lookup_provider=lambda **_args: DomainLookup(
            domain="archaeology", records=(), query_status="complete"
        ),
    )
    app = FastAPI()
    register_narrative_explorer_routes(app, service=service)

    async def exercise() -> list[httpx.Response]:
        _keep_direct_asgi_loop_waking()
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://reader.test",
            ) as client:
                requests = [
                    asyncio.create_task(
                        client.get("/api/narrative-explorer/v1/passages/Genesis/2")
                    )
                    for _ in range(8)
                ]
                assert await asyncio.to_thread(entered.wait, 2)

                def wait_for_all_requests() -> bool:
                    with provider._condition:
                        return provider._condition.wait_for(
                            lambda: provider._initialization_waiters == 7,
                            timeout=5,
                        )

                all_waiting = await asyncio.to_thread(wait_for_all_requests)
                assert all_waiting
                release.set()
                return list(await asyncio.gather(*requests))
        finally:
            release.set()

    try:
        responses = asyncio.run(exercise())
    finally:
        release.set()
        provider.close()

    assert calls == 1
    assert provider.snapshot()["successful_initializations"] == 1
    assert provider.snapshot()["single_flight_waits"] == 7
    assert all(response.status_code == 200 for response in responses)
    assert all(response.content == responses[0].content for response in responses)


def test_ed1c_additional_record_inputs_keep_exact_scope_and_held_ezekiel_bridge_out(ckl_library):
    client = _client(_service(ckl_library))

    proverbs = client.get("/api/narrative-explorer/v1/passages/Proverbs/31")
    assert proverbs.status_code == 200
    proverbs_payload = proverbs.json()
    greek_order = _item(proverbs_payload, "ckl:proverbs#claim:proverbs-greek-order")
    assert greek_order["section_ids"] == []
    assert [anchor["reference"] for anchor in greek_order["applicable_passage_anchors"]] == [
        "Proverbs 31:1-31"
    ]
    assert [anchor["reference"] for anchor in greek_order["passage_anchors"]] == [
        "Proverbs 24:23-34",
        "Proverbs 30:1-33",
        "Proverbs 31:1-31",
    ]

    mark_range = client.get(
        "/api/narrative-explorer/v1/passages/Mark/2",
        params={"verse_start": 23, "verse_end": 28},
    )
    assert mark_range.status_code == 200
    mark_payload = mark_range.json()
    mark_ids = {item["id"] for item in mark_payload["items"]}
    jewish_debate = _item(mark_payload, "ckl:mark#claim:mark-jewish-debate")
    assert [anchor["reference"] for anchor in jewish_debate["applicable_passage_anchors"]] == [
        "Mark 2:23-28"
    ]
    assert "ckl:mark#claim:mark-disability" not in mark_ids

    ezekiel = client.get("/api/narrative-explorer/v1/passages/Ezekiel/40")
    assert ezekiel.status_code == 200
    ezekiel_payload = ezekiel.json()
    new_jerusalem = _item(ezekiel_payload, "ckl:new-jerusalem-prophecy")
    assert new_jerusalem["record_kind"] == "object"
    assert new_jerusalem["section_ids"] == []
    route_ids = {
        route["id"]
        for route in (
            ezekiel_payload["related_passages"]["authored_relationships"]
            + ezekiel_payload["related_passages"]["evidence_backed_bridges"]
        )
    }
    assert "ezekiel-40-48-revelation-21-22-temple" not in route_ids
