"""Read-only retrieval orchestration for the Narrative Explorer API."""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from bhf_agent.archaeology_service import ArchaeologyService
from bhf_agent.bible import BibleError, resolve_chapter, resolve_passage
from bhf_agent.presentation.narrative_explorer import (
    DomainLookup,
    project_narrative_explorer,
    validate_projection,
)
from bhf_agent.study_db import require_current_study_database
from framework.canonical_library import CKLRepositoryConfig
from framework.canonical_library.json_repository import JsonCanonicalRepository
from framework.canonical_library.repository import (
    is_vercel_runtime,
    repository_config_from_env,
    validate_vercel_runtime_repository,
)
from framework.canonical_library.sqlite_repository import (
    SQLiteCanonicalLibrary,
    SQLiteCanonicalRepository,
)

from ..cold_start_diagnostics import diagnostic_stage
from ..map_service import get_map_routes_for_passage, resolve_places_for_passage
from .map_matching import PassageTextMatcher
from .naked_bible import passage_observations as public_passage_observations
from .research_subjects import naked_bible_subjects, narrative_section_ids


LOGGER = logging.getLogger(__name__)
ARCHAEOLOGY_RESULT_LIMIT = 25
_DEFAULT_PROVIDER = object()


class InvalidNarrativePassage(ValueError):
    """A caller supplied a book/chapter or verse scope that cannot resolve."""

    def __init__(self, message: str, *, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code


class CanonicalLookupUnavailable(RuntimeError):
    """The authoritative CKL lookup could not be completed."""


class NarrativeExplorerService:
    """Assemble existing source records, then delegate projection to NE-2."""

    def __init__(
        self,
        *,
        study_db_path: str | Path,
        canonical_library_provider: Callable[[], Any] | None | object = _DEFAULT_PROVIDER,
        maps_lookup_provider: Callable[..., DomainLookup] | None = None,
        archaeology_lookup_provider: Callable[..., DomainLookup] | None = None,
        naked_bible_lookup_provider: Callable[..., DomainLookup] | None = None,
    ) -> None:
        self.study_db_path = Path(study_db_path)
        self.canonical_library_provider = (
            self._default_canonical_library
            if canonical_library_provider is _DEFAULT_PROVIDER
            else canonical_library_provider
        )
        self._cache_canonical_library = canonical_library_provider is _DEFAULT_PROVIDER
        self.maps_lookup_provider = maps_lookup_provider
        self.archaeology_lookup_provider = archaeology_lookup_provider
        self.naked_bible_lookup_provider = naked_bible_lookup_provider
        self._canonical_library: Any | None = None

    @staticmethod
    def _default_canonical_library() -> Any:
        # Honor the local repository configuration while forcing Vercel to use
        # its packaged, verified, read-only index without request-time fallback.
        with diagnostic_stage("ckl_repository_initialization"):
            config = repository_config_from_env(CKLRepositoryConfig(read_only=True))
        json_root = (
            Path(config.json_root).expanduser()
            if config.json_root
            else Path(__file__).resolve().parents[2] / "framework" / "canonical_library"
        )
        if config.backend == "json":
            return JsonCanonicalRepository(root=json_root).library
        if config.backend != "sqlite":
            raise ValueError("unsupported canonical repository backend")

        database_path = Path(config.database_path).expanduser()
        stale_policy = config.stale_database_policy
        if not database_path.is_file():
            if is_vercel_runtime():
                raise FileNotFoundError(
                    f"Vercel CKL SQLite index is missing at {database_path}; "
                    "the deployment build must generate and bundle it"
                )
            if stale_policy not in {"fallback_to_json", "rebuild"}:
                raise FileNotFoundError("canonical repository is unavailable")
            return JsonCanonicalRepository(root=json_root).library

        with diagnostic_stage("ckl_repository_open"):
            repository = SQLiteCanonicalRepository(
                database_path,
                read_only=True,
                cache_size=config.cache_size,
            )
        try:
            with diagnostic_stage("ckl_freshness_fingerprint_verification"):
                if is_vercel_runtime():
                    validate_vercel_runtime_repository(repository, json_root)
                    stale = False
                else:
                    stale = stale_policy != "ignore" and repository.is_stale(json_root)
        except Exception:
            repository.close()
            raise
        if not stale:
            return SQLiteCanonicalLibrary(repository, root=json_root)

        repository.close()
        if stale_policy in {"fallback_to_json", "rebuild"}:
            return JsonCanonicalRepository(root=json_root).library
        raise RuntimeError("canonical repository is stale")

    def build(
        self,
        book: str,
        chapter: int,
        *,
        verse_start: int | None = None,
        verse_end: int | None = None,
    ) -> dict[str, Any]:
        with diagnostic_stage("passage_text_resolution"):
            passage = self._resolve_passage(book, chapter, verse_start, verse_end)
        reference = (
            f"{passage['book']} {int(passage['chapter'])}"
            if verse_start is None
            else str(passage["reference"])
        )

        # CKL is authoritative for the exploration. If this lookup cannot run,
        # do not hide the failure behind a projection with empty CKL coverage.
        canonical_lookup = self._lookup_canonical(reference)
        lookup_arguments = {
            "book": str(passage["book"]),
            "chapter": int(passage["chapter"]),
            "verse_start": verse_start,
            "verse_end": verse_end if verse_end is not None else verse_start,
            "passage_text": str(passage.get("selected_text") or ""),
        }
        with diagnostic_stage("narrative_map_lookup"):
            map_lookup = self._lookup_domain(
                domain="maps",
                provider=self.maps_lookup_provider or self._lookup_maps,
                arguments=lookup_arguments,
            )
        with diagnostic_stage("narrative_archaeology_lookup"):
            archaeology_lookup = self._lookup_domain(
                domain="archaeology",
                provider=self.archaeology_lookup_provider or self._lookup_archaeology,
                arguments=lookup_arguments,
            )
        with diagnostic_stage("narrative_naked_bible_lookup"):
            naked_bible_lookup = self._lookup_domain(
                domain="naked_bible",
                provider=self.naked_bible_lookup_provider or self._lookup_naked_bible,
                arguments={**lookup_arguments, "reference": reference},
            )

        with diagnostic_stage("narrative_projection_building"):
            result = project_narrative_explorer(
                reference,
                canonical_lookup=canonical_lookup,
                map_lookup=map_lookup,
                archaeology_lookup=archaeology_lookup,
                naked_bible_lookup=naked_bible_lookup,
                source_resolver=self._lookup_bridge_source,
            ).to_dict()
        with diagnostic_stage("narrative_projection_validation"):
            validate_projection(result)
        return result

    @staticmethod
    def _resolve_passage(
        book: str,
        chapter: int,
        verse_start: int | None,
        verse_end: int | None,
    ) -> dict[str, Any]:
        if verse_end is not None and verse_start is None:
            raise InvalidNarrativePassage(
                "verse_end requires verse_start",
                status_code=422,
            )
        if verse_start is not None and verse_start < 1:
            raise InvalidNarrativePassage("verse_start must be positive", status_code=422)
        if verse_end is not None and verse_end < 1:
            raise InvalidNarrativePassage("verse_end must be positive", status_code=422)
        if verse_start is not None and verse_end is not None and verse_end < verse_start:
            raise InvalidNarrativePassage(
                "verse_end must be greater than or equal to verse_start",
                status_code=422,
            )
        try:
            resolve_chapter(book, chapter)
        except (BibleError, ValueError, TypeError) as exc:
            raise InvalidNarrativePassage("book or chapter not found", status_code=404) from exc
        try:
            return resolve_passage(book, chapter, verse_start, verse_end)
        except (BibleError, ValueError, TypeError) as exc:
            raise InvalidNarrativePassage("verse range not found", status_code=422) from exc

    def _lookup_canonical(self, reference: str) -> DomainLookup:
        provider = self.canonical_library_provider
        if not callable(provider):
            raise CanonicalLookupUnavailable("canonical lookup provider is unavailable")
        try:
            if self._cache_canonical_library:
                if self._canonical_library is None:
                    with diagnostic_stage("ckl_repository_initialization"):
                        self._canonical_library = provider()
                library = self._canonical_library
            else:
                with diagnostic_stage("ckl_repository_initialization"):
                    self._canonical_library = provider()
                library = self._canonical_library
            lookup = getattr(library, "retrieve_by_scripture_reference", None)
            if not callable(lookup):
                raise TypeError("canonical Scripture retrieval is unavailable")
            limit = _full_inventory_limit(library)
            with diagnostic_stage("ckl_passage_retrieval"):
                records = lookup(
                    reference,
                    limit=limit,
                    include_placeholders=True,
                )
            if records is None:
                raise TypeError("canonical Scripture retrieval returned no result")
            return DomainLookup(domain="ckl", records=tuple(records), query_status="complete")
        except Exception as exc:  # noqa: BLE001 - public errors must not reveal provider details
            LOGGER.error("Narrative Explorer CKL retrieval failed (%s)", type(exc).__name__)
            raise CanonicalLookupUnavailable("canonical lookup is unavailable") from exc

    def _lookup_naked_bible(
        self,
        *,
        book: str,
        chapter: int,
        verse_start: int | None,
        verse_end: int | None,
        passage_text: str,
        reference: str,
    ) -> DomainLookup:
        """Project public Naked Bible observations with their recorded anchors."""

        records: list[dict[str, Any]] = []
        for observation in public_passage_observations(reference, ()):
            record = dict(observation)
            evidence = record.get("evidence_category") or record.get("evidence_classification")
            subjects = naked_bible_subjects(record, evidence)
            sections = narrative_section_ids(subjects)
            sources: list[dict[str, Any]] = []
            for index, source in enumerate(record.get("sources") or []):
                if not isinstance(source, Mapping):
                    continue
                source_copy = dict(source)
                source_copy.setdefault("id", f"{record.get('id')}:source:{index}")
                sources.append(source_copy)
            record["sources"] = sources
            record["source_ids"] = [source["id"] for source in sources]
            record["subject_ids"] = subjects
            record["narrative_section_ids"] = list(sections)
            records.append(record)
        return DomainLookup(
            domain="naked_bible",
            records=tuple(records),
            query_status="complete",
        )

    def _lookup_bridge_source(self, object_id: str) -> Any | None:
        """Resolve exact CKL support records through the already-open library."""

        library = self._canonical_library
        inventory = getattr(library, "objects_by_id", None)
        getter = getattr(inventory, "get", None)
        if not callable(getter):
            return None
        try:
            return getter(object_id)
        except Exception as exc:  # noqa: BLE001 - an incomplete support lookup stays visibly unknown
            LOGGER.warning("Narrative Explorer bridge support lookup failed (%s)", type(exc).__name__)
            return None

    @staticmethod
    def _lookup_domain(
        *,
        domain: str,
        provider: Callable[..., DomainLookup],
        arguments: Mapping[str, Any],
    ) -> DomainLookup:
        try:
            result = provider(**arguments)
            if not isinstance(result, DomainLookup) or result.domain != domain:
                raise TypeError("source provider returned an invalid lookup")
            return result
        except Exception as exc:  # noqa: BLE001 - source domains fail independently
            LOGGER.error(
                "Narrative Explorer %s retrieval failed (%s)",
                domain,
                type(exc).__name__,
            )
            return DomainLookup(
                domain=domain,  # type: ignore[arg-type]
                query_status="failed",
                reason_code=f"{domain}_lookup_failed",
            )

    def _lookup_maps(
        self,
        *,
        book: str,
        chapter: int,
        verse_start: int | None,
        verse_end: int | None,
        passage_text: str,
    ) -> DomainLookup:
        try:
            require_current_study_database(self.study_db_path)
        except Exception as exc:  # noqa: BLE001 - preserve an unavailable state, never initialize
            LOGGER.error("Narrative Explorer maps unavailable (%s)", type(exc).__name__)
            return DomainLookup(
                domain="maps",
                query_status="failed",
                reason_code="study_database_unavailable",
                missing_subdomains=("places", "routes"),
            )

        # Keep legacy Maps Explorer behavior unchanged, while Narrative
        # Explorer requests both text matches and explicit stored links. Its
        # projection later requires each map record's own overlapping anchor.
        reference_start = verse_start or 1
        reference_end = verse_end if verse_end is not None else (verse_start or 9999)
        records: list[Any] = []
        missing: list[str] = []
        passage_matcher = PassageTextMatcher(passage_text)
        try:
            places = resolve_places_for_passage(
                book=book,
                chapter=chapter,
                verse_start=reference_start,
                verse_end=reference_end,
                passage_text=passage_text,
                path=self.study_db_path,
                include_related_passages=False,
                passage_matcher=passage_matcher,
                include_reference_matches=True,
            )
            records.extend(places.get("markers") or [])
        except Exception as exc:  # noqa: BLE001 - route and place lookup are independent
            LOGGER.error("Narrative Explorer map place lookup failed (%s)", type(exc).__name__)
            missing.append("places")
        try:
            routes = get_map_routes_for_passage(
                book=book,
                chapter=chapter,
                verse_start=reference_start,
                verse_end=reference_end,
                passage_text=passage_text,
                path=self.study_db_path,
                passage_matcher=passage_matcher,
                include_reference_matches=True,
            )
            records.extend(routes.get("routes") or [])
        except Exception as exc:  # noqa: BLE001 - route and place lookup are independent
            LOGGER.error("Narrative Explorer map route lookup failed (%s)", type(exc).__name__)
            missing.append("routes")

        if len(missing) == 2:
            return DomainLookup(
                domain="maps",
                query_status="failed",
                reason_code="map_resolvers_failed",
                missing_subdomains=tuple(missing),
            )
        if missing:
            return DomainLookup(
                domain="maps",
                records=records,
                query_status="partial",
                reason_code="map_subdomain_unavailable",
                missing_subdomains=tuple(missing),
            )
        return DomainLookup(domain="maps", records=records, query_status="complete")

    def _lookup_archaeology(
        self,
        *,
        book: str,
        chapter: int,
        verse_start: int | None,
        verse_end: int | None,
        passage_text: str,
    ) -> DomainLookup:
        try:
            require_current_study_database(self.study_db_path)
            with diagnostic_stage("archaeology_service_initialization"):
                archaeology_service = ArchaeologyService(self.study_db_path)
            with diagnostic_stage("archaeology_lookup"):
                result = archaeology_service.for_passage(
                    book=book,
                    chapter=chapter,
                    verse_start=verse_start,
                    verse_end=verse_end,
                    passage_text=passage_text,
                    limit=ARCHAEOLOGY_RESULT_LIMIT,
                )
            records = list(result.get("archaeological_items") or [])
            total_match_count = result.get("total_match_count")
        except Exception as exc:  # noqa: BLE001 - archaeology is independent of CKL/maps
            LOGGER.error("Narrative Explorer archaeology lookup failed (%s)", type(exc).__name__)
            return DomainLookup(
                domain="archaeology",
                query_status="failed",
                reason_code="archaeology_lookup_failed",
            )
        capped_without_total = total_match_count is None and len(records) >= ARCHAEOLOGY_RESULT_LIMIT
        if capped_without_total or (total_match_count is not None and int(total_match_count) > len(records)):
            return DomainLookup(
                domain="archaeology",
                records=records,
                query_status="partial",
                reason_code="archaeology_result_limit_reached",
                missing_subdomains=("remaining_archaeology_items",),
            )
        return DomainLookup(domain="archaeology", records=records, query_status="complete")


def _full_inventory_limit(library: Any) -> int:
    inventory = getattr(library, "objects_by_id", None)
    if inventory is not None:
        try:
            return max(1, len(inventory))
        except (TypeError, AttributeError):
            pass
    manifest = getattr(library, "manifest", None)
    if isinstance(manifest, Mapping):
        try:
            return max(1, int(manifest.get("object_count", 0)))
        except (TypeError, ValueError):
            pass
    # The retrieval APIs require a limit argument. No finite corpus can reach
    # this value; providers with their own cap must return DomainLookup(partial).
    return sys.maxsize
