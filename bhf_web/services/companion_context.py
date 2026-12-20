"""Compact, deterministic resource availability for the Study Companion."""

from __future__ import annotations

import logging
import os
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any

from bhf_agent.bible import normalize_book_name, resolve_chapter
from bhf_agent.ckl import load_canonical_library
from bhf_agent.lexicon import WordStudyService
from bhf_agent.presentation import (
    EvidenceBundle,
    PresentationEngine,
    PresentationResult,
    SQLitePresentationCache,
    build_evidence_bundle,
    default_presentation_cache_path,
    deterministic_presentation,
)
from bhf_agent.presentation.eligibility import (
    canonical_narration_material,
    is_canonical_object_passage_eligible,
)
from bhf_agent.presentation.narrative_explorer import project_canonical_passage_research
from bhf_agent.presentation.references import _BOOK_ALIASES, anchor_specificity, references_overlap
from bhf_agent.runtime_paths import RUNTIME_DATA_PATHS
from bhf_agent.study_db import (
    list_archaeology_passage_summaries,
    list_passage_location_summaries,
    list_passage_map_summaries,
)
from bhf_agent.translation_installer import list_installed_translations
from framework.commentary.service import CommentaryService
from framework.canonical_library import CKLRepositoryConfig
from framework.canonical_library.narration import CanonicalNarrator
from framework.canonical_library.scripture import parse_scripture_references
from framework.lexical.service import DEFAULT_LEXICAL_DATABASE_PATH
from .companion_locations import compose_location_page, select_ckl_locations
from .naked_bible import passage_observations


AVAILABLE = "available"
UNAVAILABLE = "unavailable"
UNKNOWN = "unknown"
LOGGER = logging.getLogger(__name__)

_ENTITY_TYPES = {
    "person", "place", "theme", "people_group", "people-group", "group",
    "institution", "event", "timeline",
}
_CULTURAL_FIELDS = (
    "ancient_near_east_context",
    "hebraic_worldview",
    "second_temple_context",
)


def _default_canonical_library() -> Any:
    """Prefer the persistent Scripture index while retaining JSON fallback."""

    return load_canonical_library(config=CKLRepositoryConfig())


def _default_word_study_service() -> WordStudyService:
    configured = str(os.environ.get("BHF_LEXICAL_DATABASE_PATH") or "").strip()
    packaged = Path(DEFAULT_LEXICAL_DATABASE_PATH)
    local_runtime = RUNTIME_DATA_PATHS.data_dir / "lexicon.sqlite"
    path = Path(configured) if configured else packaged if packaged.exists() else local_runtime
    return WordStudyService(database_path=path)


class CompanionContextService:
    """Build one lightweight response from local, passage-indexed sources."""

    def __init__(
        self,
        *,
        study_db_path: str | Path,
        commentary_db_path: str | Path,
        canonical_library_provider: Callable[[], Any] = _default_canonical_library,
        translation_provider: Callable[[], list[dict[str, Any]]] = list_installed_translations,
        word_study_service: WordStudyService | None = None,
        commentary_service: CommentaryService | None = None,
        canonical_narrator: CanonicalNarrator | None = None,
        presentation_engine: PresentationEngine | None = None,
        presentation_cache_path: str | Path | None = None,
    ) -> None:
        self.study_db_path = Path(study_db_path)
        self.canonical_library_provider = canonical_library_provider
        self._cache_canonical_library = canonical_library_provider is _default_canonical_library
        self.translation_provider = translation_provider
        self.word_study = word_study_service or _default_word_study_service()
        self.commentary = commentary_service or CommentaryService(commentary_db_path)
        self.canonical_narrator = canonical_narrator or CanonicalNarrator()
        if presentation_engine is not None:
            self.presentation_engine = presentation_engine
        else:
            configured_cache = str(
                presentation_cache_path
                or os.environ.get("BHF_PRESENTATION_CACHE_PATH")
                or default_presentation_cache_path(self.study_db_path)
            ).strip()
            self.presentation_engine = PresentationEngine(
                cache=SQLitePresentationCache(configured_cache)
            )
        self._canonical_library: Any | None = None
        self._translation_cache: list[dict[str, Any]] | None = None
        self._translation_cache_time = 0.0
        self._canonical_cache_lock = threading.RLock()
        self._translation_cache_lock = threading.RLock()

    def invalidate_canonical_cache(self) -> None:
        """Drop the cached CKL view after local curation changes."""

        with self._canonical_cache_lock:
            self._canonical_library = None

    def invalidate_translation_cache(self) -> None:
        """Refresh installed-translation availability after local mutations."""

        with self._translation_cache_lock:
            self._translation_cache = None
            self._translation_cache_time = 0.0

    def build(
        self,
        *,
        book: str,
        chapter: int,
        verse_start: int | None = None,
        verse_end: int | None = None,
        selected_verses: Iterable[int] | str | None = None,
        translation: str | None = None,
    ) -> dict[str, Any]:
        canonical_book = normalize_book_name(str(book))
        chapter_number = _positive_int(chapter, "chapter")
        start = _optional_positive_int(verse_start, "verse_start")
        end = _optional_positive_int(verse_end, "verse_end") or start
        if start is not None and end is not None and end < start:
            raise ValueError("verse_end must be greater than or equal to verse_start")
        selected = _selected_verse_numbers(selected_verses, start, end)
        range_start, range_end = (start or 1), (end or 9999)
        reference = _format_reference(canonical_book, chapter_number, start, end)

        resources: dict[str, dict[str, Any]] = {}
        subsystems: dict[str, dict[str, Any]] = {}
        summaries: dict[str, Any] = {}

        commentary_count = self._probe(
            "commentary",
            subsystems,
            lambda: self._commentary_count(
                canonical_book,
                chapter_number,
                start,
                end,
            ),
        )
        resources["commentary"] = _resource_from_count(commentary_count)

        word_count = self._probe(
            "word_study",
            subsystems,
            lambda: self._word_count(canonical_book, chapter_number, start, end),
        )
        resources["word_study"] = _resource_from_count(word_count)

        map_context = self._probe(
            "maps",
            subsystems,
            lambda: self._map_context(canonical_book, chapter_number, range_start, range_end),
        )
        map_count = None if map_context is None else len(map_context["places"]) + len(map_context["routes"])
        resources["maps"] = _resource_from_count(map_count)
        summaries["maps"] = map_context or {"places": [], "routes": []}

        archaeology = self._probe(
            "archaeology",
            subsystems,
            lambda: list_archaeology_passage_summaries(
                canonical_book,
                chapter_number,
                range_start,
                range_end,
                path=self.study_db_path,
                limit=8,
                prepare_schema=False,
            ),
        )
        resources["archaeology"] = _resource_from_probe(archaeology)
        summaries["archaeology"] = archaeology or []

        canonical = self._probe(
            "canonical",
            subsystems,
            lambda: self._canonical_context(reference),
        )
        if canonical is None:
            canonical_results: list[Any] = []
            entities = {
                "people": [], "places": [], "themes": [], "groups": [], "events": []
            }
            for resource_id in (
                "canonical",
                "people",
                "themes",
                "timeline",
                "cross_references",
                "historical_context",
                "cultural_context",
                "literary_context",
                "original_audience",
                "covenant_context",
            ):
                resources[resource_id] = _resource(UNKNOWN, 0, error="canonical_unavailable")
            canonical_places: list[dict[str, Any]] = []
        else:
            canonical_results = list(canonical.pop("_results", []))
            entities = canonical["entities"]
            canonical_places = entities["places"]
            resources.update(canonical["resources"])
            summaries.update(canonical["summaries"])

        locations = self._probe(
            "locations",
            subsystems,
            lambda: self._locations_page(
                book=canonical_book,
                chapter=chapter_number,
                verse_start=range_start,
                verse_end=range_end,
                reference=reference,
                canonical_results=canonical_results,
                limit=5,
            ),
            fallback={
                "reference": reference,
                "items": [],
                "total": 0,
                "page_size": 5,
                "next_cursor": None,
            },
        )

        map_places = (map_context or {}).get("places", [])
        combined_places = _unique_summaries([*canonical_places, *map_places])
        entities["places"] = combined_places
        if map_context is not None:
            if canonical is not None or combined_places:
                resources["places"] = _resource_from_count(len(combined_places))

        translations = self._probe(
            "translations",
            subsystems,
            self._translations,
        )
        translation_count = None if translations is None else len(
            {
                str(item.get("translation_id") or item.get("id") or "").strip().casefold()
                for item in translations
                if item.get("installed", True)
                and str(item.get("translation_id") or item.get("id") or "").strip()
            }
        )
        resources["compare_translations"] = _resource_from_count(
            translation_count,
            minimum_available=2,
        )
        if translation:
            resources["compare_translations"]["selected_translation"] = str(translation).strip().casefold()

        evidence_bundle = build_evidence_bundle(
            reference,
            canonical_results=canonical_results,
            geography=map_context or {},
            archaeology=archaeology or [],
        )
        presentation = self._probe(
            "presentation",
            subsystems,
            lambda: self._local_presentation(evidence_bundle),
        )
        if presentation is None:
            presentation = PresentationResult(
                packet=deterministic_presentation(
                    evidence_bundle,
                    [],
                    maximum_cards=0,
                ),
                mode="deterministic_fallback",
                diagnostics=("presentation subsystem unavailable",),
            )
        visible_discoveries = _visible_discovery_count(
            presentation.packet.cards,
            locations,
        )
        resources["discoveries"] = _resource_from_count(visible_discoveries)

        presentation_payload = _presentation_payload(evidence_bundle, presentation)
        canonical_discoveries = None if canonical is None else self._probe(
            "passage_discovery",
            subsystems,
            lambda: _canonical_discovery_records(
                reference, canonical_results, selected, self._canonical_library
            ),
        )
        naked_bible_discoveries = self._probe(
            "naked_bible",
            subsystems,
            lambda: passage_observations(reference, selected),
            fallback=None,
        )
        if canonical_discoveries is not None and naked_bible_discoveries is not None:
            canonical_discoveries.extend(naked_bible_discoveries)
        return {
            "reference": reference,
            "scope": "passage" if start is not None else "chapter",
            "resources": resources,
            "entities": entities,
            "summaries": summaries,
            "passage_discovery": {
                "status": (
                    "unavailable" if canonical_discoveries is None and archaeology is None and naked_bible_discoveries is None
                    else "partial" if canonical_discoveries is None or archaeology is None or naked_bible_discoveries is None
                    else "complete"
                ),
                "records": [
                    *(canonical_discoveries or []),
                    *_archaeology_discovery_records(
                        canonical_book, chapter_number, archaeology or [], selected, reference
                    ),
                ],
            },
            # A dedicated source-grounded list, independent of compact map
            # summaries, People & Places chips, and presentation ranking.
            "locations": locations,
            "narration": summaries.get("narration", {"reference": reference, "by_context": {}}),
            **presentation_payload,
            "presentation_enhancement": {
                "supported": True,
                "server_configured": bool(
                    getattr(self.presentation_engine, "enhancement_available", False)
                ),
                # Older clients only understand server-side availability.
                "available": bool(
                    getattr(self.presentation_engine, "enhancement_available", False)
                ),
                "evidence_hash": evidence_bundle.evidence_hash,
            },
            "subsystems": subsystems,
        }

    def locations_page(
        self,
        *,
        book: str,
        chapter: int,
        verse_start: int | None = None,
        verse_end: int | None = None,
        cursor: str | int | None = None,
        limit: int = 25,
    ) -> dict[str, Any]:
        """Return a bounded continuation page for the Locations section."""

        canonical_book = normalize_book_name(str(book))
        chapter_number = _positive_int(chapter, "chapter")
        start = _optional_positive_int(verse_start, "verse_start")
        end = _optional_positive_int(verse_end, "verse_end") or start
        if start is not None and end is not None and end < start:
            raise ValueError("verse_end must be greater than or equal to verse_start")
        offset = _location_cursor_offset(cursor)
        reference = _format_reference(canonical_book, chapter_number, start, end)
        return self._locations_page(
            book=canonical_book,
            chapter=chapter_number,
            verse_start=start or 1,
            verse_end=end or 9999,
            reference=reference,
            canonical_results=self._canonical_results(reference),
            cursor=offset,
            limit=limit,
        )

    def _locations_page(
        self,
        *,
        book: str,
        chapter: int,
        verse_start: int,
        verse_end: int,
        reference: str,
        canonical_results: list[Any],
        cursor: str | int | None = None,
        limit: int = 5,
    ) -> dict[str, Any]:
        offset = _location_cursor_offset(cursor)
        bounded_limit = max(1, min(int(limit), 25))
        map_page = list_passage_location_summaries(
            book,
            chapter,
            verse_start,
            verse_end,
            path=self.study_db_path,
            limit=bounded_limit,
            offset=offset,
            prepare_schema=False,
        )
        ckl_items = select_ckl_locations(reference, canonical_results)
        return compose_location_page(
            map_page=map_page,
            ckl_items=ckl_items,
            cursor=offset,
            limit=bounded_limit,
            reference=reference,
        )

    def _local_presentation(self, bundle: EvidenceBundle) -> PresentationResult:
        local = getattr(self.presentation_engine, "present_local", None)
        if callable(local):
            return local(bundle)
        return PresentationResult(
            packet=deterministic_presentation(bundle),
            mode="deterministic_fallback",
        )

    @staticmethod
    def _probe(
        name: str,
        subsystems: dict[str, dict[str, Any]],
        operation: Callable[[], Any],
        *,
        presentation_evidence: bool = False,
        fallback: Any = None,
    ) -> Any | None:
        try:
            value = operation()
        except Exception as exc:  # noqa: BLE001 - one resource must not break the companion
            subsystems[name] = {
                "status": UNKNOWN,
                "error": type(exc).__name__,
            }
            if presentation_evidence:
                LOGGER.warning(
                    "presentation %s evidence unavailable: %s; continuing without %s evidence",
                    name,
                    type(exc).__name__,
                    name,
                    extra={
                        "event": "presentation_evidence_build",
                        "exception_class": type(exc).__name__,
                        "subsystem": name,
                    },
                )
            return fallback
        subsystems[name] = {"status": AVAILABLE}
        return value

    def _map_context(
        self,
        book: str,
        chapter: int,
        verse_start: int,
        verse_end: int,
    ) -> dict[str, list[dict[str, Any]]]:
        return list_passage_map_summaries(
            book,
            chapter,
            verse_start,
            verse_end,
            path=self.study_db_path,
            limit=12,
            prepare_schema=False,
        )

    def _word_count(
        self,
        book: str,
        chapter: int,
        verse_start: int | None,
        verse_end: int | None,
    ) -> int:
        database_path = getattr(self.word_study, "database_path", None)
        if database_path is not None and not Path(database_path).exists():
            return 0
        return self.word_study.repository.count_passage_words(
            book, chapter, verse_start, verse_end
        )

    def _commentary_count(
        self,
        book: str,
        chapter: int,
        verse_start: int | None,
        verse_end: int | None,
    ) -> int:
        repository = getattr(self.commentary, "repository", None)
        if repository is not None and not bool(getattr(repository, "available", True)):
            return 0
        if verse_start is not None:
            return self.commentary.count_passage(
                book,
                chapter,
                verse_start,
                verse_end,
            )
        return self.commentary.count_chapter(book, chapter)

    def _translations(self) -> list[dict[str, Any]]:
        with self._translation_cache_lock:
            now = time.monotonic()
            if self._translation_cache is None or now - self._translation_cache_time >= 30:
                self._translation_cache = self.translation_provider()
                self._translation_cache_time = now
            return self._translation_cache

    def _canonical_context(self, reference: str) -> dict[str, Any]:
        results = self._canonical_results(reference)
        objects = [item.object for item in results]
        eligible_pairs = [
            (item, result)
            for item, result in zip(objects, results)
            if is_canonical_object_passage_eligible(reference, item)
        ]
        eligible_objects = [item for item, _result in eligible_pairs]

        entities: dict[str, list[dict[str, Any]]] = {
            "people": [],
            "places": [],
            "themes": [],
            "groups": [],
            "events": [],
        }
        for item, result in eligible_pairs:
            object_type = str(getattr(item, "type", "") or "").casefold()
            object_id = str(getattr(item, "id", "") or "")
            if object_type not in _ENTITY_TYPES:
                continue
            entities[_entity_bucket(object_type)].append(
                {
                    "id": object_id,
                    "title": str(getattr(item, "title", "") or ""),
                    "type": object_type,
                    "summary": str(getattr(item, "summary", "") or ""),
                    "relationship": "direct Scripture anchor",
                    "score": float(getattr(result, "score", 0.0) or 0.0),
                }
            )
        entities = {key: _unique_summaries(value) for key, value in entities.items()}

        cross_references = _unique_strings(
            value
            for item in eligible_objects
            for value in [
                *list(getattr(item, "cross_references", []) or []),
                *list(getattr(item, "intertextuality", []) or []),
            ]
        )
        timeline_objects = [
            item
            for item in eligible_objects
            if str(getattr(item, "type", "") or "").casefold() in {"event", "timeline"}
        ]
        narration_input = canonical_narration_material(reference, results)
        narrations = {}
        narration_counts = {}
        for narration_type in (
            "historical_context",
            "cultural_context",
            "original_audience",
            "literary_context",
            "archaeology",
            "canonical_context",
            "covenant_context",
        ):
            narrated = self.canonical_narrator.narrate(
                narration_input,
                reference=reference,
                context_type=narration_type,
            )
            if narrated.has_content:
                narrations[narration_type] = narrated.to_dict()
                narration_counts[narration_type] = _narration_evidence_count(narrated)
        resources = {
            "canonical": _resource_from_count(len(eligible_objects)),
            "people": _resource_from_count(len(entities["people"])),
            "places": _resource_from_count(len(entities["places"])),
            "themes": _resource_from_count(len(entities["themes"])),
            "timeline": _resource_from_count(len(timeline_objects)),
            "cross_references": _resource_from_count(len(cross_references)),
            "historical_context": _resource_from_count(_context_resource_count(
                _field_count(eligible_objects, ("historical_context", "historical_setting", "date_ranges")),
                narration_counts.get("historical_context", 0),
            )),
            "cultural_context": _resource_from_count(_context_resource_count(
                _field_count(eligible_objects, _CULTURAL_FIELDS),
                narration_counts.get("cultural_context", 0),
            )),
            "literary_context": _resource_from_count(_context_resource_count(
                _field_count(eligible_objects, ("literary_context", "genre", "structure")),
                narration_counts.get("literary_context", 0),
            )),
            "original_audience": _resource_from_count(_context_resource_count(
                _field_count(eligible_objects, ("original_audience",)),
                narration_counts.get("original_audience", 0),
            )),
            "covenant_context": _resource_from_count(_context_resource_count(
                _field_count(eligible_objects, ("covenantal_significance",)),
                narration_counts.get("covenant_context", 0),
            )),
        }
        return {
            "_results": results,
            "entities": entities,
            "resources": resources,
            "summaries": {
                "cross_references": cross_references[:12],
                "timeline": [
                    {
                        "id": str(getattr(item, "id", "") or ""),
                        "title": str(getattr(item, "title", "") or ""),
                        "summary": str(getattr(item, "summary", "") or ""),
                    }
                    for item in timeline_objects[:8]
                ],
                "canonical": [
                    {
                        "id": str(getattr(item, "id", "") or ""),
                        "title": str(getattr(item, "title", "") or ""),
                        "type": str(getattr(item, "type", "") or ""),
                        "summary": str(getattr(item, "summary", "") or ""),
                        "content_status": getattr(item, "content_status", None),
                        "review_status": getattr(item, "review_status", None),
                        "human_review_required": getattr(item, "human_review_required", None),
                    }
                    for item in eligible_objects[:12]
                ],
                "narration": {
                    "reference": reference,
                    "by_context": narrations,
                },
            },
        }

    def _canonical_results(self, reference: str) -> list[Any]:
        with self._canonical_cache_lock:
            if self._cache_canonical_library and self._canonical_library is None:
                self._canonical_library = self.canonical_library_provider()
            elif not self._cache_canonical_library:
                self._canonical_library = self.canonical_library_provider()
            library = self._canonical_library
        lookup = getattr(library, "retrieve_by_scripture_reference", None)
        if not callable(lookup):
            raise RuntimeError("canonical Scripture index is unavailable")
        return list(lookup(reference, limit=100, include_placeholders=False))

    def build_evidence_bundle_for_passage(
        self,
        *,
        book: str,
        chapter: int,
        verse_start: int | None = None,
        verse_end: int | None = None,
    ) -> EvidenceBundle:
        """Build the same strict local evidence bundle used by Companion.

        This is a read-only projection boundary for commentary citations. It
        reuses the established canonical, map, and archaeology resolvers and
        does not perform semantic or fallback retrieval.
        """
        canonical_book = normalize_book_name(str(book))
        chapter_number = _positive_int(chapter, "chapter")
        start = _optional_positive_int(verse_start, "verse_start")
        end = _optional_positive_int(verse_end, "verse_end") or start
        if start is not None and end is not None and end < start:
            raise ValueError("verse_end must be greater than or equal to verse_start")
        range_start, range_end = (start or 1), (end or 9999)
        reference = _format_reference(canonical_book, chapter_number, start, end)
        geography = self._map_context(canonical_book, chapter_number, range_start, range_end)
        archaeology = list_archaeology_passage_summaries(
            canonical_book,
            chapter_number,
            range_start,
            range_end,
            path=self.study_db_path,
            limit=8,
            prepare_schema=False,
        )
        return build_evidence_bundle(
            reference,
            canonical_results=self._canonical_results(reference),
            geography=geography,
            archaeology=archaeology,
        )


def _resource(state: str, count: int, *, error: str | None = None) -> dict[str, Any]:
    value: dict[str, Any] = {
        "state": state,
        "available": state == AVAILABLE,
        "count": max(0, int(count)),
    }
    if error:
        value["error"] = error
    return value


def _resource_from_count(value: int | None, *, minimum_available: int = 1) -> dict[str, Any]:
    if value is None:
        return _resource(UNKNOWN, 0)
    count = max(0, int(value))
    return _resource(AVAILABLE if count >= minimum_available else UNAVAILABLE, count)


def _resource_from_probe(value: Any | None) -> dict[str, Any]:
    if value is None:
        return _resource(UNKNOWN, 0)
    try:
        count = len(value)
    except TypeError:
        count = int(value or 0)
    return _resource_from_count(count)


def _field_count(objects: Iterable[Any], fields: Iterable[str]) -> int:
    return sum(
        1
        for item in objects
        if any(bool(getattr(item, field, None)) for field in fields)
    )


def _narration_evidence_count(narration: Any) -> int:
    sentences = []
    lead = getattr(narration, "lead", None)
    if lead is not None:
        sentences.append(lead)
    sentences.extend(
        sentence
        for section in getattr(narration, "sections", ())
        for sentence in getattr(section, "sentences", ())
    )
    return len({
        evidence_id
        for sentence in sentences
        for evidence_id in getattr(sentence, "evidence_ids", ())
    })


def _context_resource_count(field_count: int, narration_count: int) -> int:
    return field_count if field_count else narration_count


def _unique_strings(values: Iterable[Any]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        text = str(value or "").strip()
        key = text.casefold()
        if text and key not in seen:
            result.append(text)
            seen.add(key)
    return result


def _unique_summaries(values: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for value in values:
        key = str(value.get("id") or value.get("title") or "").strip().casefold()
        if key and key not in seen:
            result.append(value)
            seen.add(key)
    return result


def _entity_bucket(object_type: str) -> str:
    return {
        "person": "people",
        "place": "places",
        "theme": "themes",
        "people_group": "groups",
        "people-group": "groups",
        "group": "groups",
        "institution": "groups",
        "event": "events",
        "timeline": "events",
    }[object_type]


def _visible_discovery_count(cards: list[Any], locations: Any) -> int:
    location_items = locations.get("items", []) if isinstance(locations, Mapping) else []
    visible_map_ids = {
        str(item.get("map_focus_id") or item.get("id") or "")
        for item in location_items
        if isinstance(item, Mapping)
        and item.get("origin") == "maps"
        and (item.get("map_focus_id") or item.get("id"))
    }
    count = 0
    for card in cards:
        card_type = getattr(card, "type", None)
        if card_type == "did_you_know":
            count += 1
            continue
        if card_type != "walk_the_land":
            continue
        consolidated = any(
            getattr(action, "type", None) == "open_map"
            and str(getattr(action, "target_id", None) or "") in visible_map_ids
            for action in getattr(card, "dig_deeper_actions", [])
        )
        if not consolidated:
            count += 1
    return count


def _canonical_discovery_records(
    reference: str,
    results: list[Any],
    selected_verses: tuple[int, ...] = (),
    canonical_library: Any | None = None,
) -> list[dict[str, Any]]:
    items, connections = project_canonical_passage_research(reference, results)
    by_id = {item.id: item for item in items}
    records = []
    for item in items:
        anchors = [
            {
                **anchor,
                "scope": anchor_specificity(anchor["reference"]),
                "relationship_scope": _discovery_relationship_scope(anchor["reference"]),
            }
            for anchor in item.applicable_passage_anchors
            if anchor_specificity(anchor["reference"]) in {"verse", "chapter"}
            and _anchor_matches_selection(anchor["reference"], selected_verses, reference)
        ]
        if not anchors or item.navigation is None:
            continue
        records.append({
            "id": item.id,
            "domain": item.domain,
            "record_kind": item.record_kind,
            "title": item.title,
            "summary": item.claim_text,
            "evidence_category": item.evidence_category,
            "claim_type": item.claim_type,
            "assertion_type": item.assertion_type,
            "applicable_passage_anchors": anchors,
            "certainty": item.certainty,
            "confidence": item.confidence,
            "dispute_status": item.dispute_status,
            "interpretation_state": item.interpretation_state,
            "review_status": item.review_status,
            "content_status": item.content_status,
            "human_review_required": item.human_review_required,
            "sources": [source.to_dict() for source in item.sources],
            "navigation": item.navigation.to_dict(),
        })
    for edge in connections:
        curation = edge.curation
        target = by_id.get(edge.target_id)
        # Evidence-to-evidence edges stay in Narrative Explorer, where both
        # evidence records can be checked against the reader policy.
        if curation["relationship_kind"] != "object" or not target or not target.navigation:
            continue
        anchors = [
            {
                "reference": anchor,
                "scope": anchor_specificity(anchor),
                "relationship_scope": _discovery_relationship_scope(anchor),
                "relationship": edge.connection_type,
            }
            for anchor in curation["applicable_passages"]
            if anchor_specificity(anchor) in {"verse", "chapter"}
            and references_overlap(reference, anchor)
            and _anchor_matches_selection(anchor, selected_verses, reference)
        ]
        if not anchors:
            continue
        supporting_sources = _resolve_curated_relationship_sources(
            curation.get("supporting_ckl_sources"), canonical_library
        )
        records.append({
            "id": edge.id,
            "domain": "ckl",
            "record_kind": "curated_relationship",
            "title": target.title,
            "summary": curation["textual_observation"],
            "evidence_category": edge.connection_type,
            "applicable_passage_anchors": anchors,
            "original_relationship_type": edge.original_relationship_type,
            "relationship_mode": edge.relationship_mode,
            "curation": curation,
            # Relationship sources can belong to any CKL object named by the
            # reviewed curation. Resolve their exact identities in that
            # object's provenance instead of borrowing the target's sources.
            "supporting_ckl_sources": supporting_sources,
            "caution": curation["uncertainty"],
            "navigation": target.navigation.to_dict(),
        })
    return records


def _resolve_curated_relationship_sources(
    references: Any,
    canonical_library: Any | None,
) -> list[dict[str, Any]]:
    """Resolve reviewed relationship citations through their owning CKL objects."""

    inventory = getattr(canonical_library, "objects_by_id", None)
    getter = getattr(inventory, "get", None)
    if not callable(getter) or not isinstance(references, list):
        return []
    resolved: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for reference in references:
        if not isinstance(reference, Mapping):
            continue
        object_id = str(reference.get("object_id") or "").strip()
        source_id = str(reference.get("source_id") or "").strip()
        identity = (object_id, source_id)
        if not object_id or not source_id or identity in seen:
            continue
        seen.add(identity)
        try:
            parent = getter(object_id)
        except Exception:  # noqa: BLE001 - unavailable provenance is not a citation
            continue
        parent_id = parent.get("id") if isinstance(parent, Mapping) else getattr(parent, "id", None)
        if parent is None or str(parent_id or "") != object_id:
            continue
        source_values = getattr(parent, "sources", None)
        if isinstance(parent, Mapping):
            source_values = parent.get("sources")
        if not isinstance(source_values, (list, tuple)):
            continue
        for source in source_values:
            to_dict = getattr(source, "to_dict", None)
            value = to_dict() if callable(to_dict) else source
            if not isinstance(value, Mapping) or str(value.get("id") or "") != source_id:
                continue
            resolved.append({
                "id": source_id,
                "object_id": object_id,
                **{
                    key: value[key]
                    for key in (
                        "title", "author", "publisher", "year", "locator", "url",
                        "source_type", "supports", "notes",
                    )
                    if key in value
                },
            })
            break
    return resolved


def _archaeology_discovery_records(
    book: str,
    chapter: int,
    summaries: list[dict[str, Any]],
    selected_verses: tuple[int, ...] = (),
    selection_reference: str = "",
) -> list[dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    for summary in summaries:
        target_id = summary.get("id")
        start, end = summary.get("verse_start"), summary.get("verse_end")
        relationship = summary.get("relationship")
        if not target_id or not relationship or start is None or end is None:
            continue
        anchor = {
            "reference": _format_reference(book, chapter, start, end),
            "relationship": relationship,
            "scope": "verse",
            "relationship_scope": _discovery_relationship_scope(
                _format_reference(book, chapter, start, end)
            ),
        }
        if not _anchor_matches_selection(anchor["reference"], selected_verses, selection_reference):
            continue
        record = records.setdefault(target_id, {
            "id": f"archaeology:{target_id}",
            "domain": "archaeology",
            "record_kind": "archaeology_item",
            "title": summary.get("title"),
            "summary": summary.get("summary"),
            "evidence_category": summary.get("item_type"),
            "confidence": summary.get("confidence"),
            "caution": summary.get("caution"),
            "applicable_passage_anchors": [],
            "navigation": {"kind": "archaeology_item", "target_id": target_id},
        })
        if anchor not in record["applicable_passage_anchors"]:
            record["applicable_passage_anchors"].append(anchor)
    return list(records.values())


def _selected_verse_numbers(
    value: Iterable[int] | str | None,
    start: int | None,
    end: int | None,
) -> tuple[int, ...]:
    if value in (None, ""):
        return ()
    raw = value.split(",") if isinstance(value, str) else value
    verses: set[int] = set()
    try:
        for item in raw:
            verse = _positive_int(item, "selected_verses")
            if (start is not None and verse < start) or (end is not None and verse > end):
                raise ValueError("selected_verses must fall within the selected verse range")
            verses.add(verse)
            if len(verses) > 200:
                raise ValueError("selected_verses may contain at most 200 verses")
    except TypeError as exc:
        raise ValueError("selected_verses must be a list of positive verse numbers") from exc
    return tuple(sorted(verses))


def _discovery_relationship_scope(reference: str) -> str:
    """Classify the authored Scripture anchor without rewriting its scope."""

    specificity = anchor_specificity(reference)
    spans = parse_scripture_references(reference, book_alias_lookup=_BOOK_ALIASES)
    if len(spans) > 1 or any(
        span.end_chapter is not None and span.end_chapter != span.start_chapter
        for span in spans
    ):
        return "broader_range"
    if specificity == "chapter":
        return "full_chapter"
    if specificity == "verse" and len(spans) == 1:
        span = spans[0]
        if span.start_verse == 1 and span.end_verse is not None:
            verse_count = _canonical_chapter_verse_count(span.book, span.start_chapter)
            if verse_count is not None and span.end_verse == verse_count:
                return "full_chapter"
    if specificity == "verse" and any(
        span.end_verse is not None and span.end_verse != span.start_verse
        for span in spans
    ):
        return "partial_chapter"
    if specificity == "verse":
        return "verse_specific"
    return "unknown"


@lru_cache(maxsize=512)
def _canonical_chapter_verse_count(book: str, chapter: int) -> int | None:
    """Use the bundled canonical verse inventory when classifying authored ranges."""

    if not book or not chapter:
        return None
    try:
        verses = resolve_chapter(book, chapter).get("verses")
    except Exception:  # noqa: BLE001 - unavailable canon data preserves the conservative scope
        return None
    return len(verses) if isinstance(verses, list) and verses else None


def _anchor_matches_selection(
    reference: str,
    selected_verses: tuple[int, ...],
    selection_reference: str,
) -> bool:
    if not selected_verses:
        return True
    if _discovery_relationship_scope(reference) == "full_chapter":
        return True
    passages = parse_scripture_references(
        selection_reference,
        book_alias_lookup=_BOOK_ALIASES,
    )
    return any(
        references_overlap(f"{passage.book} {passage.start_chapter}:{verse}", reference)
        for passage in passages
        if passage.start_chapter is not None
        for verse in selected_verses
    )


def _presentation_payload(
    bundle: EvidenceBundle,
    presentation: PresentationResult,
) -> dict[str, Any]:
    """Serialize only evidence required by the cards visible to the reader."""

    evidence_ids = {
        evidence_id
        for card in presentation.packet.cards
        for evidence_id in card.evidence_ids
    }
    sources_by_id = {
        str(source.get("id") or ""): source
        for source in bundle.provenance.get("sources", [])
    }
    compact_evidence = []
    for item in bundle.evidence_items:
        if item.id not in evidence_ids:
            continue
        evidence_payload = {
            "id": item.id,
            "claim": item.claim,
            "category": item.category,
            "confidence": item.confidence,
            "sources": [
                {
                    "id": source_id,
                    "title": str(
                        sources_by_id.get(source_id, {}).get("title") or source_id
                    ),
                    "source_type": str(
                        sources_by_id.get(source_id, {}).get("source_type") or ""
                    ),
                }
                for source_id in item.source_ids
            ],
        }
        record_identity = _presentation_ckl_record_identity(item)
        if record_identity is not None:
            evidence_payload["ckl_record_identity"] = record_identity
        compact_evidence.append(evidence_payload)
    return {
        # A compatibility shell retains fingerprint and map navigation fields
        # without exposing the full internal EvidenceBundle to the browser.
        "evidence_bundle": {
            "passage_ref": bundle.passage_ref,
            "version": bundle.version,
            "evidence_hash": bundle.evidence_hash,
            "compact": True,
            "entities": {
                bucket: [
                    {"id": entity.id, "title": entity.title, "type": entity.type}
                    for entity in bundle.entities.get(bucket, [])
                ]
                for bucket in bundle.entities
            },
            "geography": {
                "map_location_refs": list(
                    bundle.geography.get("map_location_refs") or []
                ),
                "map_route_refs": list(bundle.geography.get("map_route_refs") or []),
            },
        },
        "presentation_packet": presentation.to_dict(include_diagnostics=False),
        "presentation_evidence": compact_evidence,
    }


def _presentation_ckl_record_identity(item: Any) -> dict[str, str] | None:
    """Return a complete identity only for structured, standalone CKL records."""

    metadata = getattr(item, "relevance_metadata", None)
    if not isinstance(metadata, Mapping) or metadata.get("presentation_role") == "significance":
        return None
    source_kind = metadata.get("source_kind")
    record_kind = {
        "ckl_claim": "claim",
        "ckl_evidence_item": "evidence",
    }.get(source_kind) if isinstance(source_kind, str) else None
    object_id = metadata.get("parent_object_id")
    record_id = getattr(item, "id", None)
    if any(
        not isinstance(value, str) or not value or value.strip() != value
        for value in (object_id, record_id)
    ) or not record_kind:
        return None
    return {
        "object_id": object_id,
        "record_kind": record_kind,
        "record_id": record_id,
    }


def _positive_int(value: Any, label: str) -> int:
    number = _optional_positive_int(value, label)
    if number is None:
        raise ValueError(f"{label} must be a positive integer")
    return number


def _optional_positive_int(value: Any, label: str) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a positive integer") from exc
    if number <= 0:
        raise ValueError(f"{label} must be a positive integer")
    return number


def _location_cursor_offset(value: str | int | None) -> int:
    if value in (None, ""):
        return 0
    try:
        offset = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("location cursor must be a non-negative integer") from exc
    if offset < 0:
        raise ValueError("location cursor must be a non-negative integer")
    return offset


def _format_reference(book: str, chapter: int, start: int | None, end: int | None) -> str:
    base = f"{book} {chapter}"
    if start is None:
        return base
    return f"{base}:{start}" if not end or end == start else f"{base}:{start}-{end}"


__all__ = ["AVAILABLE", "UNAVAILABLE", "UNKNOWN", "CompanionContextService"]
