"""Reader-subject classification shared by research discovery interfaces.

The Unified Research Library and the Narrative Explorer use the same source
metadata to classify records. Keeping the rules here avoids importing the
Narrative Explorer service into the library adapter (and the reverse).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


SUBJECTS: tuple[tuple[str, str], ...] = (
    ("biblical_narrative", "Biblical Narrative"),
    ("archaeology_ancient_history", "Archaeology & Ancient History"),
    ("biblical_geography", "Biblical Geography"),
    ("divine_council_cosmic_geography", "Divine Council & Cosmic Geography"),
    ("themes_biblical_connections", "Themes & Biblical Connections"),
    ("people_events_relationships", "People, Events & Relationships"),
    ("language_text", "Language & Text"),
)
SUBJECT_LABELS = dict(SUBJECTS)
LANGUAGE_TYPES = {"language_observation", "textual_observation", "textual_witness", "translation_observation"}

# Narrative Explorer exposes six category sections. Language & Text evidence
# has no separate Explorer section, so it joins Biblical Narrative, matching
# how the projection already routes textual observations to that section.
_NARRATIVE_SECTION_BY_SUBJECT = {
    "biblical_narrative": "biblical_narrative",
    "archaeology_ancient_history": "archaeology_ancient_history",
    "biblical_geography": "biblical_geography",
    "divine_council_cosmic_geography": "divine_council_cosmic_geography",
    "themes_biblical_connections": "themes_biblical_connections",
    "people_events_relationships": "people_events_relationships",
    "language_text": "biblical_narrative",
}


def narrative_section_ids(subject_ids: Any) -> tuple[str, ...]:
    """Map shared subject IDs onto the Narrative Explorer category Sections."""

    if not isinstance(subject_ids, (list, tuple, set)):
        return ()
    return tuple(dict.fromkeys(
        _NARRATIVE_SECTION_BY_SUBJECT[str(subject_id)]
        for subject_id in subject_ids
        if str(subject_id) in _NARRATIVE_SECTION_BY_SUBJECT
    ))


def canonical_subjects(data: Mapping[str, Any], evidence: Any) -> list[str]:
    subjects: list[str] = []
    kind = str(data.get("type") or "").casefold().replace("-", "_")
    if kind in {"person", "people_group", "institution", "event", "timeline"}:
        subjects.append("people_events_relationships")
    elif kind in {"place", "route", "region"}:
        subjects.append("biblical_geography")
    elif kind in {"theme", "covenant", "biblical_theology"}:
        subjects.append("themes_biblical_connections")
    elif kind in {"cultural_background", "archaeology"}:
        subjects.append("archaeology_ancient_history")
    if kind == "book" and any(data.get(key) for key in ("genre", "structure", "literary_context", "intertextuality")):
        subjects.append("biblical_narrative")
    if any(data.get(key) for key in ("key_places", "related_places", "maps")):
        subjects.append("biblical_geography")
    if any(data.get(key) for key in ("key_people", "related_people", "key_events", "related_events", "timeline")):
        subjects.append("people_events_relationships")
    if any(data.get(key) for key in ("major_themes", "covenantal_significance", "new_testament_connections")):
        subjects.append("themes_biblical_connections")
    evidence_text = str(evidence or "").casefold().replace("-", "_")
    search = " ".join(str(data.get(key) or "") for key in (
        "title", "summary", "literary_context", "intertextuality", "major_themes", "keywords"
    )).casefold()
    if any(term in search for term in ("divine council", "cosmic geography", "heavenly assembly", "sacred space")):
        subjects.append("divine_council_cosmic_geography")
    if evidence_text in LANGUAGE_TYPES or any(term in search for term in ("hebrew", "greek", "manuscript", "textual criticism", "translation question", "grammar")):
        subjects.append("language_text")
    return list(dict.fromkeys(subjects))


def naked_bible_subjects(item: Mapping[str, Any], evidence: Any) -> list[str]:
    domain = str(item.get("research_domain") or "").casefold()
    evidence_type = str(evidence or "").casefold().replace("-", "_")
    mappings = (
        ("language_text", LANGUAGE_TYPES, ("hebrew", "greek", "linguistic", "grammatical", "translation", "manuscript", "textual criticism", "language")),
        ("divine_council_cosmic_geography", set(), ("divine council", "divine-council", "divine plurality", "cosmic geography", "heavenly assembly", "sons of god", "cosmology", "angelology", "angel of yahweh", "watchers")),
        ("archaeology_ancient_history", {"historical_observation", "archaeological_observation", "material_evidence", "historical_context"}, ("archaeology", "ancient history", "historical context", "inscription", "material culture", "iconography", "second temple", "ancient near east", "ancient physiology", "ancient recordkeeping", "archaeological")),
        ("biblical_geography", set(), ("biblical geography", "geographical", "geography", "place identification", "route")),
        ("biblical_narrative", {"literary_observation", "narrative_observation"}, ("narrative", "literary", "intertextual", "old testament reuse", "quotation", "pentateuchal", "case law", "prophetic", "poetry", "apocalyptic", "vision", "genre", "levitical", "ritual", "holiness code", "priestly")),
        ("themes_biblical_connections", set(), ("theme", "thematic", "covenant", "biblical connection", "typology", "reception", "theology", "theological", "eschatology", "motif", "resurrection", "sacred space", "purity", "sacrifice", "atonement", "food laws", "ethics", "conscience", "baptism", "christology", "anthropology", "mortality", "messianic")),
        ("people_events_relationships", set(), ("people and events", "historical people", "relationships", "event chronology", "pauline", "paul", "acts", "chronology", "israel", "pentecost", "gentile", "ezekiel", "daniel", "second temple judaism", "abrahamic")),
    )
    subjects = list(dict.fromkeys(
        subject_id for subject_id, evidence_types, phrases in mappings
        if evidence_type in evidence_types or any(phrase in domain for phrase in phrases)
    ))
    if not subjects:
        if evidence_type == "historical_context":
            subjects.append("archaeology_ancient_history")
        elif evidence_type in {"secondary_source_interpretation", "theological_interpretation", "secondary_source_report_of_evidence", "other"}:
            subjects.append("themes_biblical_connections")
    if not subjects:
        subjects.append("themes_biblical_connections")
    return subjects


__all__ = [
    "LANGUAGE_TYPES",
    "SUBJECTS",
    "SUBJECT_LABELS",
    "canonical_subjects",
    "naked_bible_subjects",
    "narrative_section_ids",
]
