"""Deterministic normalization helpers for the Canonical Knowledge Library.

These helpers are intentionally conservative:
- they lowercase input,
- collapse punctuation and repeated whitespace,
- preserve word boundaries,
- and avoid aggressive stemming or synonym expansion.

That keeps exact retrieval predictable and reduces false matches for biblical
names and terms.
"""

from __future__ import annotations

import re
from functools import lru_cache

STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "about",
        "do",
        "does",
        "for",
        "from",
        "how",
        "in",
        "is",
        "it",
        "me",
        "of",
        "on",
        "tell",
        "the",
        "to",
        "what",
        "when",
        "where",
        "why",
        "with",
    }
)

_APOSTROPHE_TRANSLATION = str.maketrans(
    {
        "’": "'",
        "‘": "'",
        "‛": "'",
        "´": "'",
        "`": "'",
    }
)


_DASH_OR_SEPARATOR_RE = re.compile(r"[\u2010-\u2015_/]+")
_NON_WORD_RE = re.compile(r"[^a-z0-9\s'-]+")
_HYPHEN_RE = re.compile(r"[-]+")
_WHITESPACE_RE = re.compile(r"\s+")
_ID_SEPARATOR_RE = re.compile(r"[^a-z0-9]+")
_ID_HYPHEN_RE = re.compile(r"-+")


@lru_cache(maxsize=65536)
def normalize_text(value: str) -> str:
    """Return a conservative normalized text form.

    Apostrophes are removed, punctuation becomes whitespace, and repeated
    whitespace collapses to a single space.
    """

    if not isinstance(value, str):
        raise TypeError("value must be a string")
    text = value.translate(_APOSTROPHE_TRANSLATION).strip().lower()
    text = text.replace("&", " and ")
    text = _DASH_OR_SEPARATOR_RE.sub(" ", text)
    text = _NON_WORD_RE.sub(" ", text)
    text = text.replace("'", "")
    text = _HYPHEN_RE.sub(" ", text)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    return text


@lru_cache(maxsize=65536)
def normalize_id(value: str) -> str:
    """Normalize an identifier into lowercase kebab-case."""

    if not isinstance(value, str):
        raise TypeError("value must be a string")
    normalized = normalize_text(value)
    normalized = _ID_SEPARATOR_RE.sub("-", normalized)
    normalized = _ID_HYPHEN_RE.sub("-", normalized).strip("-")
    return normalized


def normalize_alias(value: str) -> str:
    """Normalize an alias or question phrase for exact comparison."""

    return normalize_text(value)


def tokenize_query(value: str) -> list[str]:
    """Split normalized text into tokens without stemming or synonym logic."""

    normalized = normalize_text(value)
    if not normalized:
        return []
    return normalized.split()

