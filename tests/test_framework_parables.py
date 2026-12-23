from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PARABLE_MODULES = (
    "framework/genres/gospel.md",
    "framework/books/matthew.md",
    "framework/books/luke.md",
    "framework/core/01-genre-awareness.md",
)
PROFILES = (
    "profiles/minimal-7b.md",
    "profiles/standard.md",
    "profiles/scholar.md",
)
SCRIPTURE_TRAILS_REFERENCES = (
    "plugins/scripture-trails/skills/explore-scripture/references/genre-and-language.md",
    "plugins/scripture-trails/skills/explore-scripture/references/interpretive-method.md",
    "plugins/scripture-trails/skills/explore-scripture/references/passage-guides.md",
)


def _normalized(path: str) -> str:
    return re.sub(r"\s+", " ", (ROOT / path).read_text(encoding="utf-8"))


def test_parable_guidance_requires_textual_support_and_follows_supplied_explanations():
    for path in PARABLE_MODULES:
        text = _normalized(path)
        assert "without textual support" in text, path
    for path in (
        "framework/genres/gospel.md",
        "framework/books/matthew.md",
        "framework/books/luke.md",
    ):
        text = _normalized(path)
        assert "passage itself supplies" in text, path
    gospel = _normalized("framework/genres/gospel.md")
    assert (
        "When the passage supplies an explanation, trace its correspondences and "
        "their function in context before considering further interpretations."
    ) in gospel
    assert "allegorizing" not in gospel.casefold()
    for path in PARABLE_MODULES:
        assert "allegorizing" not in _normalized(path).casefold(), path


def test_generated_profiles_include_updated_parable_method_guidance():
    for path in PROFILES:
        text = _normalized(path)
        assert "without textual support" in text, path
    scholar = _normalized("profiles/scholar.md")
    assert "trace its correspondences and their function in context" in scholar


def test_scripture_trails_generated_references_match_updated_parable_guidance():
    for path in SCRIPTURE_TRAILS_REFERENCES:
        text = _normalized(path)
        assert "without textual support" in text, path
        assert "Allegorizing the details of parables" not in text, path
