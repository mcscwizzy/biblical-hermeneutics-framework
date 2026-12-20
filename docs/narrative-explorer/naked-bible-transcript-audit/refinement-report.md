# Naked Bible transcript evidence-refinement pass

**Date:** 2026-12-20
**Branch:** `plaisio-naked-bible-content`
**Scope:** Continuous evidence-refinement pass across the preserved 451-observation draft checkpoint in `framework/research/naked_bible/archive.json`, using the local extracted transcripts in `~/plaisio-source-cache/text/` and their PDF form-feed page boundaries.
**Disposition:** No observation was reviewed or promoted. All 455 observations remain `draft`; no observation is publication-eligible; transcript reuse rights remain unknown.

## Processing and checkpoints

The 451 existing observations were processed in ten resumable batches of up to 46 records. After each batch the archive was saved and `tools/naked_bible_research.py validate` passed. An eleventh batch re-triaged four excluded episodes and added four bounded draft observations; validation passed again. Batch metadata and the unresolved ID list are stored under `research_refinement` in `archive.json`.

The page-match pass used the dialogue text of each transcript (prefatory cover/summary matter excluded), cited Scripture book/chapter/verse forms, and claim terms from each explanation. Records with no grounded page match were left as unresolved drafts with the previous locator retained. Manually corrected and rewritten records (the five attribution corrections, the episode 98 association correction, the 1 Samuel 15–31 run, the episode 409 rewrite, and the four re-triaged episodes) were inspected directly against the transcript pages.

## Verification report

| Item | Result |
| --- | ---: |
| Existing draft observations inspected | 451 |
| New bounded draft observations added during exclusion re-triage | 4 |
| Total draft observations now in archive | 455 |
| Precise source locators established among the existing 451 | 426 |
| — refined by transcript page matching | 397 |
| — retained as narrow locators from the prior checkpoint | 5 (episodes 14, 15, 23, 249, 366) |
| — manually revised to supporting pages | 18 (episode 98, episode 409, and 16 records in the 1 Samuel 15–31 run) |
| — flagged records that also received refined locators | 6 |
| Precise locators established among the 4 new records | 4 |
| Remaining imprecise / unresolved locators | 25 (all among the original 451; previous locator retained, marked `unresolved_locator`) |
| Attribution corrections | 5 records |
| Scripture association corrections | 1 record |
| Generic episode summaries rewritten as bounded observations | 16 (episodes 463–467, 469–479) plus 1 question-wording rewrite (episode 409) |
| Generic/summary-derived records flagged for catalogue-level treatment | 5 |
| Records flagged for overlap/deduplication | 1 (`nbp366-draft-01`) |
| Excluded episodes re-triaged | 4 (episodes 1, 11, 234, 406) |
| Reviewed observations | 0 |
| Publication-eligible observations | 0 |

### Attribution corrections

| Observation | Correction |
| --- | --- |
| `nbp466-draft-01` | Speaker changed from `Host: Trey Stricklin` to `Dr. Justin Bass`; explanation rewritten from Bass's argument. |
| `nbp469-draft-01` | Explanation attribution corrected from Matthew Halsted to Dr. Michael Brown; claim narrowed to Brown's Semitic lexical argument on 1 Samuel 20:22, 37. |
| `nbp470-draft-01` | Explanation attribution corrected from Heiser to Dr. Ronn Johnson; claim narrowed to Johnson's reading of Jesus's appeal to Hosea 6:6 and the Son of Man saying. |
| `nbp471-draft-01` | Explanation attribution corrected from Heiser to Dr. Justin Bass; claim narrowed to the cherem language in the Nob massacre. |
| `nbp478-draft-01` | Speaker corrected from `Dr. Matthew Halseted` to `Dr. Matthew Halsted`. |

### Scripture association correction

- `nbp098-draft-01`: Removed the unsupported `Acts 2:42-47` and `Romans 16:3-5` associations. The record was narrowed to Tim Andrews's statement on page 21 about reading Romans 5 through a "death first" rather than "sin first" framework, with a single grounded `Romans 5` relationship. The record no longer claims a house-church passage basis for that remark.

### 1 Samuel 15–31 run (episodes 463–467, 469–479)

All 16 observations in this run were rewritten from the dialogue rather than the prefatory episode summary. Each now records one bounded interpretive claim, with supporting page ranges, claim-specific qualifications, and any additional explicitly discussed Scripture relationship (for example Genesis 6:6 in 463, Genesis 31:19–35 in 467, Hosea 6:6 in 470, 1 Samuel 15:3 in 471, 1 Samuel 14:37 in 472, 1 Samuel 15:27–28 in 473, and 1 Chronicles 10:13–14 in 477). Episode 468 remains without a transcript and without an observation.

### Records flagged for catalogue-level treatment or further investigation

- Catalogue-level flag (explanation tracks prefatory summary wording too closely; needs transcript-level rewrite or catalogue-only disposition): `nbp346-draft-01`, `nbp376-draft-01`, `nbp421-draft-01`, `nbp440-draft-01`, `nbp453-draft-01`.
- Overlap/deduplication flag: `nbp366-draft-01` overlaps `nb366-revelation-daniel-council`; decide whether to keep one record or state distinct claims.
- Unresolved locator drafts (25): `nbp004-draft-01`, `nbp006-draft-01`, `nbp028-draft-01`, `nbp029-draft-01`, `nbp063-draft-01`, `nbp093-draft-01`, `nbp106-draft-01`, `nbp107-draft-01`, `nbp148-draft-01`, `nbp172-draft-01`, `nbp180-draft-01`, `nbp191-draft-01`, `nbp195-draft-01`, `nbp212-draft-01`, `nbp220-draft-01`, `nbp238-draft-01`, `nbp302-draft-01`, `nbp343-draft-01`, `nbp349-draft-01`, `nbp356-draft-01`, `nbp357-draft-01`, `nbp407-draft-01`, `nbp430-draft-01`, `nbp439-draft-01`, `nbp443-draft-01`.
- Speaker-convention question: episodes 412–423 list only the guest in `speaker` although the transcripts identify Dr. Michael S. Heiser as teacher and Dr. Matt Halsted as guest; decide whether the field means featured guest or every substantive speaker.
- Audit-sample records already marked "supported but requires clarification" (episodes 55, 130, 155, 163, 190, 200, 250, 279, 351, 388) still need claim-specific qualification during human review.
- Episodes 1, 11, 234, and 406 are now `in_review` with one draft each; the other 17 exclusions remain `excluded_non_research`. The eight episodes without matching transcript text remain `awaiting_source_material`.

### Excluded episodes re-triaged

| Episode | New draft | Locator | Scripture relationships |
| --- | --- | --- | --- |
| 1 | `nbp001-draft-01` | pp. 3–4 | Colossians 2:11-12 (primary); Genesis 17 (supporting) |
| 11 | `nbp011-draft-01` | pp. 1–2 | 1 Corinthians 11:17-33 (primary); Matthew 26:26-28, Mark 14:22-24, Luke 22:19-20 (supporting) |
| 234 | `nbp234-draft-01` | pp. 11–13 | Colossians 1:15 (primary); Genesis 1 (supporting) |
| 406 | `nbp406-draft-01` | pp. 12–13 | Deuteronomy 32 (primary); Psalms 82 (supporting) |

## Updated draft Scripture coverage

Coverage files in this folder were regenerated from the updated 455-observation draft set.

- Total draft observations: **455**
- Total draft Scripture relationships: **878** (456 primary passage, 421 supporting Scripture, 1 explicit cross-reference)
- Distinct books referenced: **55**
- Distinct chapter headings referenced (by cited starting chapter): **435**
- Distinct verse-range entries: **693**
- Chapters with only one draft observation: **259**
- Research domains represented: **272** (labels not normalized)
- Evidence classifications: secondary-source interpretation 220; literary observation 154; historical context 40; language observation 19; theological interpretation 16; secondary-source report of evidence 5; textual observation 1

Highest draft coverage by book (observations): Exodus 74, Genesis 68, Revelation 47, Ezekiel 47, Psalms 38, Deuteronomy 37, Acts 32, 1 Samuel 28.

Highest draft coverage by chapter (observations): Deuteronomy 32 (21), Daniel 7 (15), Genesis 6 (14), Genesis 1 (10), Colossians 2 (10), Psalms 82 (9), Psalms 110 (9), Acts 2 (9), Exodus 20 (8), Exodus 19 (8), Exodus 12 (8).

Changes from the pre-refinement checkpoint include removal of `Acts 2:42-47` and `Romans 16:3-5` from episode 98; addition of `Romans 5`; and coverage added through the re-triaged episodes and re-sourced 1 Samuel observations (including Genesis 6:6, Genesis 31:19–35, Hosea 6:6, 1 Samuel 14:37, 1 Samuel 15:3, 1 Samuel 15:27–28, and 1 Chronicles 10:13–14).

## Human review and publication

Every record remains in draft status. `research_refinement`, `refinement_status`, and `refinement_notes` are development-time provenance fields; they do not mark review or publication approval. Human scholarly review, claim-level qualification review, and separate transcript-rights clearance are still required before any observation can be promoted.
