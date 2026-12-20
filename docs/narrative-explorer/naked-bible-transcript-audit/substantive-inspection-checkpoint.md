# Naked Bible substantive source-inspection checkpoint

**Date:** 2026-12-20
**Branch:** `plaisio-naked-bible-content`
**Base commit:** `1bc9effb`
**Scope:** First five batches (episodes 1–15, 22–33, 35–49) of substantive AI-assisted dialogue inspection in `framework/research/naked_bible/archive.json`, using `~/plaisio-source-cache/text/`.

## Status

| Item | Count |
| --- | ---: |
| Observations completed before this session | 8 |
| Observations substantively inspected and completed this session | 41 |
| Total `substantive_ai_assisted_source_inspection: completed` | 49 |
| Pending substantive inspections remaining | 408 |
| Total draft observations | 457 |
| New independent observations created | 1 (`nbp040-restrainer-identity`) |

All observations remain `draft`; `human_editorial_approval` remains `not_reviewed` and publication eligibility is unchanged. Transcript reuse rights remain unknown.

## Processing

Batches were inspected from the actual dialogue pages (not episode summaries or keyword matches). Each batch validated the archive and saved atomically before the next batch started:

1. Episodes 1–8 (baptism/creeds).
2. Episodes 9–15 (baptism problem passages, Lord's Supper series).
3. Episodes 22–29, 32–33 (literary genres, word study).
4. Episodes 35–44 (Acts 1–8).
5. Episodes 45–49 (Acts 9–13).

Batch checkpoints are recorded under `substantive_source_inspection.batch_checkpoints` in `archive.json`.

## Editorial corrections made

- Rewrote explanations from generic episode summaries into bounded, speaker-attributed interpretive claims in the batches above.
- Corrected wrong or unsupported Scripture associations, including:
  - `nbp023-draft-01`: primary passage corrected from Exodus 21:2–11 to Exodus 21:22–23.
  - `nbp004-draft-01`: removed Ephesians 2:8–10 and Romans 4:1–8 (not cited in the transcript); retained Genesis 17 only as an `interpretive_association`.
  - `nbp002-draft-01`, `nbp007-draft-01`, `nbp012-draft-01`, `nbp013-draft-01`, `nbp015-draft-01`, `nbp026-draft-01`, `nbp038-draft-01`: removed or replaced associations not named in the dialogue.
  - `nbp029-draft-01`: removed Isaiah 1:1–20 and Daniel 7:1–14 (not named); recorded Revelation 9 only as an unresolved interpretive association.
- Added the passages each speaker actually cites where the earlier draft omitted them (for example, 1 Corinthians 3:12–13 in `nbp046-draft-01`, Psalm 110 and Ezekiel 36 in `nbp038-draft-01`, 2 Kings 17:25–26 in `nbp044-draft-01`).
- Recorded observation-specific inspection notes with the dialogue pages inspected.
- Created one new independent observation, `nbp040-restrainer-identity`, from the 2 Thessalonians 2 restrainer discussion on p. 4 of episode 40.

## Remaining work and unresolved questions

- 408 pending substantive inspections remain, starting with `nbp050-draft-01` (sorted by episode number).
- Unresolved Scripture anchors flagged for human review: `nbp004-draft-01`, `nbp006-draft-01`, `nbp029-draft-01` (episodes cite no chapter/verse).
- `nbp026-draft-01`: the Lost Sheep example is discussed without a chapter/verse citation; no reference was attached for it.
- Stale catalogue classifications and final cleanup were deferred while substantive processing remains incomplete.

## Verification

- `tools/naked_bible_research.py validate`: passed.
- Coverage CSVs regenerated (`draft_observations`: 457, `draft_episodes`: 454, `draft_scripture_relationships`: 920, `distinct_books`: 55).
