# Phase 5C.8 research reconciliation

All 519 observations remain drafts. The catalogue still exposes 479 episodes and no observations. The [owner guide](human-decisions.md) covers the twelve decisions that remain open.

## Evidence and scope

The baseline is f2e91754. Its history contains 4e1f2e18, e2d974b1 and 36c2c8a1. All 514 original explanations matched the [editorial manifest](../phase5c4-editorial-review-manifest.json). Of 479 episode IDs, 471 matched a local transcript file. The extra separately named transcript file was not counted twice.

The [observation map](observation-map.jsonl) uses stable observation and episode IDs. All line numbers and manifest positions start at one. Sonnet supplied 514 editorial rows, 386 Scripture corrections and one proposal. The 515 Opus adjudications include two rows under nbp160-draft-01. One judges the existing Romans observation and one reframes the proposed Luke observation. The map joins the 436 revision instructions, 543 concerns and 19 initial decisions. It records 16 same-episode pairs with shared references. These retain distinct arguments, including the vocabulary of Gehenna versus its geographical background and the Queen of Heaven discussion versus the names in Amos.

The external queue counted 24 observations where both earlier accounts were challenged, 31 concerns and 19 decisions. The 74 issues overlap across 58 observations. Of 66 findings, 47 confirm, 10 qualify and two contradict the earlier assessment. Six lack sufficient evidence and one was not retested. Six supplemental findings in the historical and textual files bring the mapped scope to 62 observations. All 46 identifiers point to the existing [source registry](../external-verification/scholarly-source-registry.jsonl), comprising 26 primary materials, editions, translations, datasets and recordings and 20 secondary sources. Consult the matching finding for the scope of support. Source IDs on ledger rows identify the observation’s evidence set. The registry records which works were directly inspected and which were accessible only indirectly.

This pass used the existing scholarship checks and targeted dialogue lookups. It did not repeat the external research or verify audio by ear. The automated audio evidence qualifies the printed words in episodes 46 and 386. In 475 it supports the wording but cannot establish intent. Editorial instructions were treated as recommendations. The ledger preserves earlier wording and reasons, including cases where attribution or a qualification is more defensible than accepting a historical assertion.

## Results

| Measure | Before | After |
|---|---:|---:|
| Draft observations | 514 | 519 |
| Contributing episodes | 454 | 454 |
| Scripture relationships | 1,774 | 2,141 |
| Books | 60 | 61 |
| Chapters under the repository parser | 718 | 744 |
| Distinct literal reference strings | 1,425 | 1,747 |
| Strings passing the earlier coverage regex | 1,412 | 1,736 |

The old range report excluded 13 baseline strings including book-only and chapter-range entries. Chapter coverage follows parsed spans. Explicit chapter 1 now prevents single-chapter verse numbers in Jude and Philemon from producing fictitious chapters. Nahum enters through the cited Nineveh comparison in episode 390.

Of the originals, 456 changed and 58 were unchanged. The ledger classifies seven observations under historical corrections or qualifications and 44 under attribution, including speaker roles, cited arguments and scholarly credit. These are counts of distinct records by editorial category, not an estimate of every individual factual claim.

Five additional drafts retain their proposal IDs. Episode 426 distinguishes Isaiah’s plural commands from Mark’s use of the passage and separately compares the Genesis serpent with ancient narratives. Episode 441 treats the Valley of Hinnom. Episode 423 examines the names in Amos. Episode 427 explores the function of salt in offerings. Both episode 160 candidates remain deferred under hd-004 because they overlap and the decision controls the choice of emphasis. No observation proposal was rejected outright.

### Relationship accounting

The [relationship decisions](relationship-changes.jsonl) cover every original row and all 427 extra adjudications, then 14 candidate links from the five new drafts. Original and resulting types remain explicit. The principal action counts each input once, even when both type and boundaries changed.

| Original disposition | Rows |
|---|---:|
| Retained | 1,054 |
| Reclassified | 522 |
| Narrowed or corrected to more precise spans | 167 |
| Expanded | 10 |
| Normalized to explicit chapter 1 | 12 |
| Removed from active passage links | 9 |

Twenty-five split records yield 30 extra spans. Of the 427 outside entries, 317 were accepted, 107 deferred and three rejected. Of the 54 labeled retain, 45 had adequate support and nine were deferred. The new drafts supplied 13 accepted links and one deferral. Altogether 330 accepted recommendations produced 346 relationships. The total is 1,774 minus nine plus 30 plus 346. Two Psalm 151 proposals were rejected for the same misidentification and one Kings proposal duplicated an already narrowed primary passage.

A quotation or named reference can support an explicit link. A recognizable but unnamed allusion is an interpretive link. Comparisons added to explain a correction carry comparative scope. Where the dialogue did not justify a proposed passage, the rationale remains available for review. Noncanonical sources stay in the evidence and proposal records. See [unresolved research](unresolved-research.jsonl) for 108 deferred link candidates, including ancient literature and compound references, and 16 follow-up source checks. A deferred canonical link is separate from the value of a comparative text as evidence.

Episodes 132, 192, 220 and 399 have no defensible passage anchor for the claim. Their records are explicitly withheld. Validation requires an empty list, zero count, draft status and withheld publication together for this exception. The long-term treatment of unlinked studies remains open. No runtime route changed.

### Representative revisions

| Episode | Earlier wording or linkage | Reconciled draft |
|---|---|---|
| 46 | Ruled out prayer for the dead | Describes reward for Onesiphorus and flags a probable dropped negative |
| 87 | Psalm 151 associated with the Satan petition | Identifies 11Q5 19:15–16 and distinguishes 27:9–10 |
| 149 | Single undifferentiated speaker label | Identifies prepared remarks and Heiser’s added Genesis comment |
| 247 | Heiser credited for both examples | Goh supplies Philippians and Heiser adds Matthew |
| 292 | Broad sacrilege preference | Weighs the verb in 2 Maccabees 9:2 separately from the noun in 13:6 |
| 312 | Denial of an angel left uncorrected | Distinguishes Greek Exodus 4:24 from the ambiguity in 4:25 |
| 344 | Psalm 87 without 68 and 86 | Includes separately bounded passages and distinguishes Miller, Goldingay and Heiser |
| 404 | Other tribal omission left unnamed | Names Dan and Ephraim and confirms Joseph and Manasseh |
| 458 | English reconstruction attributed to a Greek witness | Explains the omission and minority reading without assigning a manuscript family |
| 469 | One particle across planned and actual signals | Distinguishes hinneh in verses 21–22 from halo in verse 37 |

## Checks and limits

The [nine draft trails](research-trail-validation.json) retain 71 unique steps within their respective sequences. The unadopted episode 160 proposal is held out. Each active anchor maps to a covering span in a surviving step. Deferred references and the deferred step are recorded separately from active anchors. Connections are interpretive and the caveats travel with each trail.

Grounding was refreshed for affected drafts against the existing cache. There are 378 automated confirmations and 141 clarification flags. Page suggestions remain automated recommendations. The editorial locator is authoritative. An automated result never grants approval.

Run `python tools/naked_bible_reconciliation.py` from the repository root to replay the [field ledger](reconciliation-ledger.jsonl) against f2e91754 and check idempotence. The script does not write the archive. Aggregate entries use null observation and episode IDs. The [coverage comparison](coverage-comparison.json) includes episode totals and the public projection digest.

Archive validation passed. The projected catalogue matched both the original and packaged JSON, with SHA-256 233d18cd58e5304b5907fa9ec6eba2ab286ca2fc747e8e53c25008b9f632318e using sorted Python JSON keys. The Naked Bible and companion Python suites produced 114 passes and eight skips for removed presentation inference. Both targeted Study Companion browser tests passed. All 20 frontend tests and 94 framework modules passed. The light desktop catalogue browser test timed out waiting for the browse_research control at line 31 on both this branch and an isolated f2e91754 checkout. The combined browser run timed out before its final summary. No navigation change was made.
