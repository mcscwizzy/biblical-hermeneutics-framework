# Naked Bible source-grounding verification report

**Date:** 2026-12-20
**Branch:** `plaisio-naked-bible-content`
**Scope:** All 455 preserved draft observations in `framework/research/naked_bible/archive.json`, checked against the locally extracted transcript collection in `~/plaisio-source-cache/text/` with PDF form-feed page boundaries.
**Method:** `tools/naked_bible_verification.py` inspected dialogue pages (prefatory cover and Episode Summary text excluded), cited page ranges, claim terms, speaker attribution, and every Scripture relationship. Findings were recorded per observation under `automated_grounding`. The collection was processed in nine resumable batches of 51 observations (the last batch 47). Each batch was validated and checkpointed before the next batch started.

**Disposition:** Automated inspection only. All 455 observations remain `draft`; no observation was marked human-reviewed or publication-eligible. Transcript reuse rights remain unknown.

## Classification results

| Classification | Observations |
| --- | ---: |
| Source support confirmed by automated inspection | 382 |
| Requires editorial clarification | 66 |
| Insufficient source support | 0 |
| Catalogue-level material | 5 |
| Duplicate or overlapping observation | 1 |
| Requires further investigation | 1 |
| **Total** | **455** |

A confirmed automated classification means the cited dialogue pages overlap substantively with the stated claim and its cited Scripture anchors. It does not replace scholarly editorial review.

## Source locators

- The 397 automatically matched locators were re-inspected against dialogue pages. Each observation now stores the supporting page ranges and per-relationship page checks.
- 229 locators were adjusted or extended after inspection. 159 observations now record more than one supporting page range where the claim and its Scripture relationships come from separate portions of the dialogue.
- Example: episode 354 (`nbp354-draft-01`) now cites **pp. 3–4, 6–9, and 19**. Pages 3–4 discuss the seven spirits, pages 6–9 discuss Zechariah 4 and the lampstand/eyes imagery, and page 19 discusses Exodus 19:6.
- **24 of the 25 previously unresolved locators were resolved** to page-level dialogue windows. The resolved IDs are listed in `research_grounding_verification.locators_resolved_automated`.
- **1 unresolved locator remains:** `nbp148-draft-01` retains `Official transcript, Q&A discussion`. Direct inspection shows the dialogue discusses Daniel 8:13 ("that particular one who was speaking"), while the prefatory question list and the draft mention Daniel 9. The locator and passage association are not supported as written and the record is classified **Requires further investigation**.

## Scripture relationships

All 878 relationship entries across the 455 drafts were checked against the transcript dialogue:

| Relationship check | Count |
| --- | ---: |
| Explicit book/chapter mention in transcript | 737 |
| Chapter mention for the episode's main book | 12 |
| Book mentioned without explicit chapter | 84 |
| Book/chapter not located in transcript | 45 |

Unlocated supporting relationships and weak primary passage anchors are recorded in each observation's `automated_grounding.notes` and downgrade the record to **Requires editorial clarification**.

## Special reviews

### Five catalogue-level records

Retained as **Catalogue-level material** because their explanations still summarize episode-level content rather than a bounded interpretive claim. Supporting dialogue pages were verified and locators updated:

| Observation | Updated locator |
| --- | --- |
| `nbp346-draft-01` | pp. 8 and 13–14 |
| `nbp376-draft-01` | pp. 1–4 and 8 |
| `nbp421-draft-01` | pp. 1–2 |
| `nbp440-draft-01` | pp. 10–12 and 18–20 |
| `nbp453-draft-01` | pp. 5–6 and 15–17 |

### Episode 366 overlap

`nb366-revelation-daniel-council` was confirmed against pp. 11–13 and 15–17 (Revelation 4–5 / Daniel 7 courtroom imagery, including the attributed R. Dean Davis scroll proposal). `nbp366-draft-01` is classified **Duplicate or overlapping observation** and retained in draft along with a note to keep one focused record or state a distinct claim.

### Speaker attribution, episodes 412–423

- Episodes **412–422**: the transcript identifies Dr. Michael S. Heiser as teacher and Dr. Matt Halsted as guest, and each explanation credits both. The `speaker` field for all 11 observations was changed to `Dr. Michael S. Heiser and Dr. Matt Halsted`.
- Episode **423**: Dr. Peter Goeman remains the speaker because the observation attributes the claim to the guest. The transcript also identifies Dr. Michael S. Heiser as teacher; a `speaker_review_note` records this.
- All 455 observations now pass the automated speaker-to-transcript surname check.

## Coverage reporting correction

All draft coverage CSVs were regenerated with distinct observation IDs counted separately from Scripture relationship counts:

- `draft-coverage-by-book.csv`: `distinct_observation_count` and `scripture_relationship_count`.
- `draft-coverage-by-chapter.csv`: same split.
- `draft-coverage-by-verse-range.csv`: distinct observations and relationship count.
- `draft-coverage-by-relationship.csv`: relationship count and distinct observations.
- Domain, evidence, and speaker files count distinct observation IDs.

Example correction: **Exodus** now reports **74 distinct observations** and **103 associated Scripture relationships** (previously both were reported as 103). `1 Corinthians 7` now reports 2 distinct observations and 3 relationships.

Total draft coverage: **455 observations**, **454 episodes**, **878 Scripture relationships**, **55 books**.

## Persistence and review boundary

- `research_grounding_verification` in `archive.json` stores batch checkpoints, classification counts, resolved and retained unresolved IDs, and coverage correction totals.
- Each observation stores `automated_grounding` with its classification, supporting pages, relationship checks, speaker check, notes, and `human_reviewed: false`.
- No observation changed `review_status` or `publication_status`. No human reviewer, publication, or rights disposition was recorded.
