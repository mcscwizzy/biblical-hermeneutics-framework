"""Framework-owned deterministic CKL retrieval service."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from ..normalization import normalize_alias, normalize_id
from ..schema import KNOWLEDGE_LAYER_PRIORITY
from .indexer import CKLIndex, IndexedCKLEntry, load_index
from .models import CKLIndexStats, CKLSearchResponse, CKLSearchResult, QueryAnalysis
from .ranker import MAX_RAW_SCORE, score_indexed_entry
from .tokenizer import analyze_query, normalize_query


_PRIMARY_RELATIONSHIP_QUERY = re.compile(
    r"\bhow\s+(?:does|do|did|is|are|was|were)\b.*?"
    r"\b(?:relate|connect)(?:s|d|ed)?\s+to\b",
    re.IGNORECASE,
)


class CKLRetrievalService:
    """Deterministic search service over the Canonical Knowledge Library."""

    def __init__(
        self,
        *,
        index: CKLIndex | None = None,
        library: Any | None = None,
        root: str | Path | None = None,
        relevance_threshold: float = 0.45,
        max_results_per_category: int = 3,
        max_related_results: int = 4,
    ) -> None:
        self.relevance_threshold = float(relevance_threshold)
        self.max_results_per_category = int(max_results_per_category)
        self.max_related_results = int(max_related_results)

        if index is not None:
            self.index = index
        elif library is not None:
            self.index = CKLIndex.from_library(library)
        else:
            self.index = load_index(root)

    @classmethod
    def load_default(cls) -> "CKLRetrievalService":
        return load_service()

    def search(
        self,
        query: str,
        limit: int = 8,
        *,
        min_score: float | None = None,
        debug: bool = False,
    ) -> CKLSearchResponse:
        normalized_query = normalize_query(query)
        analysis = analyze_query(
            query,
            book_alias_lookup=self.index.book_alias_lookup,
            title_index=self.index.title_index,
            alias_index=self.index.alias_index,
            entries_by_id=self.index.entries_by_id,
        )
        threshold = float(self.relevance_threshold if min_score is None else min_score)

        candidate_entries = self._collect_candidates(analysis)
        related_seed_ids: list[str] = []
        direct_scores: dict[str, CKLSearchResult] = {}
        result_sources: dict[str, int] = {}

        for entry in candidate_entries:
            scored = score_indexed_entry(analysis, entry, debug=debug)
            if scored is None or scored.score < threshold:
                continue
            if not _passes_scripture_noise_guard(analysis, entry, scored):
                continue
            direct_scores[scored.id] = scored
            result_sources[scored.id] = 0
            if scored.score >= 0.7:
                related_seed_ids.append(scored.id)

        related_scores: dict[str, CKLSearchResult] = {}
        if related_seed_ids and self.max_related_results > 0:
            related_candidates = self._collect_related_candidates(related_seed_ids)
            for entry in related_candidates:
                if entry.id in direct_scores:
                    continue
                scored = score_indexed_entry(
                    analysis,
                    entry,
                    related_hit_ids=related_seed_ids,
                    debug=debug,
                )
                if scored is None or scored.score < threshold:
                    continue
                if not _passes_scripture_noise_guard(analysis, entry, scored):
                    continue
                if scored.score < 0.1:
                    continue
                related_scores[scored.id] = scored
                result_sources.setdefault(scored.id, 1)

        merged = list(direct_scores.values()) + list(related_scores.values())
        results = self._rank_and_limit(
            merged,
            limit=limit,
            threshold=threshold,
            query=query,
            analysis=analysis,
            has_scripture_reference=any(
                reference.start_chapter is not None
                for reference in analysis.scripture_references
            ),
            named_books=[
                book
                for book in analysis.matched_terms_by_category.get("books", [])
                if set(normalize_alias(book).split()).issubset(
                    set(normalize_alias(normalized_query).split())
                )
            ],
            primary_relationship_book=_primary_relationship_book(
                query,
                analysis.scripture_references,
            ),
            result_sources=result_sources,
        )

        response = CKLSearchResponse(
            query=query,
            normalized_query=normalized_query,
            analysis=analysis,
            results=results,
            stats=self.index.stats,
        )
        return response

    def to_dict(
        self,
        query: str,
        limit: int = 8,
        *,
        min_score: float | None = None,
        debug: bool = False,
    ) -> dict[str, Any]:
        return self.search(query, limit=limit, min_score=min_score, debug=debug).to_dict(debug=debug)

    def _collect_candidates(self, analysis: QueryAnalysis) -> list[IndexedCKLEntry]:
        candidate_ids: set[str] = set()

        normalized_query = analysis.normalized_query.lower()
        if normalized_query:
            candidate_ids.update(self.index.title_index.get(normalized_query, set()))
            candidate_ids.update(self.index.alias_index.get(normalized_query, set()))

        for phrase in analysis.phrases:
            phrase_normalized = phrase.lower()
            for entry in self.index.iter_entries():
                high_signal_text = normalize_query(str(getattr(entry, "high_signal_text", "") or "")).lower()
                if phrase_normalized in high_signal_text:
                    candidate_ids.add(entry.id)

        for reference in analysis.scripture_references:
            candidate_ids.update(self.index.scripture_index.get(reference.book, set()))

        for term in analysis.terms:
            candidate_ids.update(self.index.keyword_index.get(term, set()))

        for category in analysis.object_categories:
            candidate_ids.update(self.index.category_index.get(category, set()))

        if not candidate_ids and normalized_query:
            for entry in self.index.iter_entries():
                if normalized_query in entry.search_text:
                    candidate_ids.add(entry.id)

        return [self.index.entries_by_id[entry_id] for entry_id in sorted(candidate_ids) if entry_id in self.index.entries_by_id]

    def _collect_related_candidates(self, seed_ids: Sequence[str]) -> list[IndexedCKLEntry]:
        candidate_ids: set[str] = set()
        for seed_id in seed_ids:
            candidate_ids.update(self.index.related_index.get(seed_id, set()))
            candidate_ids.update(self.index.reverse_related_index.get(seed_id, set()))
        candidate_ids.difference_update(seed_ids)
        return [self.index.entries_by_id[entry_id] for entry_id in sorted(candidate_ids) if entry_id in self.index.entries_by_id]

    def _rank_and_limit(
        self,
        results: Sequence[CKLSearchResult],
        *,
        limit: int,
        threshold: float,
        query: str,
        analysis: QueryAnalysis,
        has_scripture_reference: bool = False,
        named_books: Sequence[str] = (),
        primary_relationship_book: str | None = None,
        result_sources: Mapping[str, int] | None = None,
    ) -> list[CKLSearchResult]:
        deduped: dict[str, CKLSearchResult] = {}
        for result in results:
            existing = deduped.get(result.id)
            if existing is None or result.raw_score > existing.raw_score:
                deduped[result.id] = result

        query_alignment = {result.id: _result_alignment_rank(query, result) for result in deduped.values()}
        normalized_query_tokens = set(normalize_query(query).lower().split())
        explicit_result_books = [
            result.title
            for result in deduped.values()
            if result.category == "book"
            and any(
                (label_tokens := set(normalize_query(label).lower().split()))
                and label_tokens.issubset(normalized_query_tokens)
                for label in [result.title, *result.aliases]
            )
        ]
        ranking_named_books = list(dict.fromkeys([*named_books, *explicit_result_books]))
        homonymous_places = {
            result.id
            for result in deduped.values()
            if _explicit_book_place_homonym_rank(result, analysis, ranking_named_books)
        }

        def ordering_key(result: CKLSearchResult) -> tuple[Any, ...]:
            homonym_scope_rank = int(result.id in homonymous_places)
            return (
                (result_sources or {}).get(result.id, 1),
                homonym_scope_rank,
                query_alignment.get(result.id, 3),
                _focused_category_rank(query, result),
                _named_entity_rank(query, result, analysis, ranking_named_books),
                _named_book_rank(
                    result,
                    ranking_named_books,
                    has_scripture_reference=has_scripture_reference,
                    primary_relationship_book=primary_relationship_book,
                ),
                -(
                    result.raw_score
                    - (MAX_RAW_SCORE * _draft_score_penalty(
                        query,
                        result,
                        has_scripture_reference=has_scripture_reference,
                        named_books=ranking_named_books,
                    ))
                ),
                _scripture_scope_rank(
                    result,
                    has_scripture_reference=has_scripture_reference,
                ),
                -result.importance,
                -len(result.scripture_references),
                -len(result.matched_terms),
                _knowledge_layer_rank(result.knowledge_layer),
                result.category,
                normalize_query(result.title).lower(),
                result.id,
            )

        ordered = sorted(deduped.values(), key=ordering_key)

        limited: list[CKLSearchResult] = []
        category_counts: dict[str, int] = {}
        seen_signatures: set[str] = set()
        for result in ordered:
            if result.score < threshold:
                continue
            category_count = category_counts.get(result.category, 0)
            if category_count >= self.max_results_per_category:
                continue
            signatures = _result_signatures(result)
            if signatures and seen_signatures.intersection(signatures):
                continue
            limited.append(result)
            category_counts[result.category] = category_count + 1
            seen_signatures.update(signatures)
            if len(limited) >= limit:
                break
        return limited


def _draft_score_penalty(
    query: str,
    result: CKLSearchResult,
    *,
    has_scripture_reference: bool = False,
    named_books: Sequence[str] = (),
) -> float:
    """Deprioritize broad draft records unless the query names the record.

    Draft records remain available for direct questions about their subject,
    but their newly expanded vocabulary should not displace reviewed,
    topic-specific records in otherwise unaligned searches. A soft penalty
    avoids hiding a highly relevant draft behind marginal complete records.
    """

    if result.content_status != "draft":
        return 0.0
    query_tokens = set(normalize_alias(query).split())
    title_tokens = set(normalize_alias(result.title).split())
    if title_tokens and title_tokens.issubset(query_tokens):
        return 0.0
    normalized_named_books = {
        normalize_query(book).lower()
        for book in named_books
        if normalize_query(book)
    }
    if (
        result.category == "book"
        and normalized_named_books
        and normalize_query(result.title).lower() not in normalized_named_books
    ):
        return 0.32
    if has_scripture_reference and "scripture_references" in result.matched_fields:
        return 0.1
    if "common_questions" in result.matched_fields:
        return 0.16
    return 0.2


def _scripture_scope_rank(
    result: CKLSearchResult,
    *,
    has_scripture_reference: bool = False,
) -> int:
    """Prefer a focused record over a book record when passage scores tie."""

    if not has_scripture_reference:
        return 0
    if "scripture_references" not in result.matched_fields:
        return 0
    return 1 if result.category == "book" else 0


_EXPLICIT_CATEGORY_TERMS: dict[str, frozenset[str]] = {
    "archaeology": frozenset(
        {
            "archaeology",
            "artifact",
            "artifacts",
            "excavation",
            "excavations",
            "inscription",
            "inscriptions",
            "ostracon",
            "ostraca",
            "stele",
        }
    ),
}


def _focused_category_rank(query: str, result: CKLSearchResult) -> int:
    """Honor an explicit object-type request before broad topical coverage."""

    query_tokens = set(normalize_query(query).lower().split())
    for category, terms in _EXPLICIT_CATEGORY_TERMS.items():
        if query_tokens.intersection(terms):
            return 0 if result.category == category else 1
    return 0


def _named_entity_rank(
    query: str,
    result: CKLSearchResult,
    analysis: QueryAnalysis,
    named_books: Sequence[str],
) -> int:
    """Keep explicitly named place records ahead of broad book records."""

    if result.category != "place":
        return 1
    candidate_name_tokens = {
        token
        for candidate in [result.title, *result.aliases]
        for token in normalize_alias(candidate).lower().split()
        if len(token) >= 5
    }
    explicit_book_names = [
        *named_books,
        *analysis.matched_terms_by_category.get("books", []),
        *(reference.book for reference in analysis.scripture_references),
    ]
    for book in dict.fromkeys(explicit_book_names):
        book_name_tokens = normalize_alias(book).lower().split()
        if any(
            SequenceMatcher(None, book_token, candidate_token).ratio() >= 0.8
            for book_token in book_name_tokens
            if len(book_token) >= 5
            for candidate_token in candidate_name_tokens
        ):
            return 1
    query_tokens = set(normalize_query(query).lower().split())
    for reference in analysis.scripture_references:
        query_tokens.difference_update(normalize_query(reference.book).lower().split())
        if reference.start_chapter is not None:
            query_tokens.discard(str(reference.start_chapter))
        if reference.start_verse is not None:
            query_tokens.discard(str(reference.start_verse))
        if reference.end_chapter is not None:
            query_tokens.discard(str(reference.end_chapter))
        if reference.end_verse is not None:
            query_tokens.discard(str(reference.end_verse))

    candidate_tokens = set(normalize_query(result.title).lower().split())
    for alias in result.aliases:
        candidate_tokens.update(normalize_query(alias).lower().split())
    candidate_tokens.difference_update(_ENTITY_TITLE_STOP_WORDS)
    if not query_tokens.intersection(candidate_tokens):
        return 1
    opening_tokens = normalize_query(query).lower().split()
    if not opening_tokens or opening_tokens[0] not in {"why", "what", "where", "who", "how"}:
        return 1
    focus_index = 1
    if focus_index < len(opening_tokens) and opening_tokens[focus_index] in {
        "is", "are", "was", "were", "does", "do", "did",
    }:
        focus_index += 1
    if focus_index < len(opening_tokens) and opening_tokens[focus_index] == "the":
        focus_index += 1
    return (
        0
        if focus_index < len(opening_tokens)
        and opening_tokens[focus_index] in candidate_tokens
        else 1
    )


_ENTITY_TITLE_STOP_WORDS = {
    "the",
    "and",
    "of",
    "son",
    "daughter",
    "king",
    "queen",
    "prophet",
    "apostle",
}


def _named_book_rank(
    result: CKLSearchResult,
    named_books: Sequence[str],
    *,
    has_scripture_reference: bool = False,
    primary_relationship_book: str | None = None,
) -> int:
    """Prefer an explicitly named book after honoring an object-type request."""

    if primary_relationship_book:
        if (
            result.category == "book"
            and normalize_query(result.title).lower()
            == normalize_query(primary_relationship_book).lower()
        ):
            return 0
        return 1
    if not named_books:
        return 0
    normalized_named_books = {
        normalize_query(book).lower()
        for book in named_books
        if normalize_query(book)
    }
    if (
        result.category == "book"
        and normalize_query(result.title).lower() in normalized_named_books
    ):
        return 0
    return 1


def _primary_relationship_book(
    query: str,
    scripture_references: Sequence[Any],
) -> str | None:
    """Return the grammatical subject book for an asymmetric relation question."""

    if len(scripture_references) < 2 or not _PRIMARY_RELATIONSHIP_QUERY.search(query):
        return None
    return str(scripture_references[0].book)


def _named_book_reference_match_count(
    result: CKLSearchResult,
    analysis: QueryAnalysis,
    named_books: Sequence[str],
) -> int:
    """Count passage references shared with an explicitly named book query."""

    if not named_books:
        return 0
    record_references = [
        normalize_alias(reference).lower()
        for reference in result.scripture_references
    ]
    matched = 0
    for reference in analysis.scripture_references:
        if reference.start_chapter is None:
            continue
        prefix = normalize_alias(
            f"{reference.book} {reference.start_chapter}"
        ).lower()
        if any(
            record_reference == prefix
            or record_reference.startswith(f"{prefix} ")
            for record_reference in record_references
        ):
            matched += 1
    return matched


def _explicit_book_place_homonym_rank(
    result: CKLSearchResult,
    analysis: QueryAnalysis,
    named_books: Sequence[str],
) -> int:
    """Keep a referenced book ahead of a similarly named place record."""

    if (
        not named_books
        or result.category != "place"
        or _named_book_reference_match_count(result, analysis, named_books) == 0
    ):
        return 0
    candidate_names = [result.title, *result.aliases]
    for book in named_books:
        book_name = normalize_alias(book).replace(" ", "").lower()
        if len(book_name) < 5:
            continue
        for candidate in candidate_names:
            candidate_name = normalize_alias(candidate).replace(" ", "").lower()
            if len(candidate_name) < 5:
                continue
            if SequenceMatcher(None, book_name, candidate_name).ratio() >= 0.8:
                return 1
    return 0


def _knowledge_layer_rank(value: str | None) -> int:
    try:
        return KNOWLEDGE_LAYER_PRIORITY.index(str(value))
    except ValueError:
        return len(KNOWLEDGE_LAYER_PRIORITY)


def _passes_scripture_noise_guard(
    analysis: QueryAnalysis,
    entry: IndexedCKLEntry,
    result: CKLSearchResult,
) -> bool:
    """Require an authored passage/cross-period link for passage-scoped hits."""

    passage_queries = [
        reference
        for reference in analysis.scripture_references
        if reference.start_chapter is not None
    ]
    if not passage_queries or "scripture_references" in result.matched_fields:
        return True

    queried_book_ids = {normalize_id(reference.book) for reference in passage_queries}
    explicit_relationship_markers = {
        "comparative",
        "cross-period",
        "intertext",
        "quotation",
        "allusion",
        "typology",
    }
    for edge in entry.related_edges:
        if normalize_id(str(edge.get("id") or "")) not in queried_book_ids:
            continue
        relationship = str(edge.get("relationship") or "").lower()
        if any(marker in relationship for marker in explicit_relationship_markers):
            return True
    return False


def load_service(
    root: str | Path | None = None,
    *,
    refresh: bool = False,
    relevance_threshold: float = 0.45,
    max_results_per_category: int = 3,
    max_related_results: int = 4,
) -> CKLRetrievalService:
    index = load_index(root, refresh=refresh)
    return CKLRetrievalService(
        index=index,
        relevance_threshold=relevance_threshold,
        max_results_per_category=max_results_per_category,
        max_related_results=max_related_results,
    )


def search(
    query: str,
    limit: int = 8,
    *,
    root: str | Path | None = None,
    refresh: bool = False,
    debug: bool = False,
    min_score: float | None = None,
    relevance_threshold: float = 0.45,
    max_results_per_category: int = 3,
    max_related_results: int = 4,
) -> dict[str, Any]:
    service = load_service(
        root,
        refresh=refresh,
        relevance_threshold=relevance_threshold,
        max_results_per_category=max_results_per_category,
        max_related_results=max_related_results,
    )
    return service.to_dict(query, limit=limit, min_score=min_score, debug=debug)


_SIGNATURE_STRIP_WORDS = {
    "faq",
    "guide",
    "notes",
    "note",
    "overview",
    "question",
    "questions",
    "study",
    "summary",
    "theme",
    "themes",
    "theology",
    "theologies",
    "doctrine",
    "doctrines",
    "topic",
    "topics",
    "entry",
    "entries",
    "article",
    "articles",
    "meaning",
    "significance",
    "importance",
    "concept",
    "concepts",
    "book",
}


def _result_alignment_rank(query: str, result: CKLSearchResult) -> int:
    normalized_query = normalize_query(query).lower()
    if not normalized_query:
        return 3

    normalized_title = normalize_query(result.title).lower()
    normalized_aliases = [normalize_query(alias).lower() for alias in result.aliases if normalize_query(alias)]
    if normalized_query == normalized_title or normalized_query in normalized_aliases:
        return 0

    query_signature = _signature_text(query)
    candidate_signatures = _result_signatures(result)
    if query_signature and query_signature in candidate_signatures:
        return 1

    if query_signature:
        for signature in candidate_signatures:
            if _signature_is_related(query_signature, signature):
                return 2

    return 3


def _result_signatures(result: CKLSearchResult) -> list[str]:
    signatures: list[str] = []
    for value in [result.title, *result.aliases]:
        signature = _signature_text(value)
        if signature and signature not in signatures:
            signatures.append(signature)
    return signatures


@lru_cache(maxsize=4096)
def _signature_text(value: str) -> str:
    tokens: list[str] = []
    for token in normalize_alias(value).split():
        if not token or token in _SIGNATURE_STRIP_WORDS:
            continue
        if token not in tokens:
            tokens.append(token)
    return " ".join(tokens)


@lru_cache(maxsize=8192)
def _signature_is_related(left: str, right: str) -> bool:
    if not left or not right:
        return False
    if left == right:
        return True
    if left in right or right in left:
        return True
    return SequenceMatcher(None, left, right).ratio() >= 0.9
