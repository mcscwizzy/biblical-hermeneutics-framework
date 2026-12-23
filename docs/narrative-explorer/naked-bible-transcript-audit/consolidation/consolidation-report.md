# PLAISIO Phase 5C.10 research consolidation

**607 private drafts. No change to the public catalogue.** The 479 public episode records are identical and the public observation list is empty.

The premise is context before tradition. Each retained note starts with a question raised in a specific conversation. A proposed explanation, a passage that illustrates it, and independent evidence for it can have different levels of support.

## Inputs and results

The consolidation branch started at the reconciliation tip `9919ad14`. Its merge base with enrichment tip `b2074c0d` is `f2e91754`. Both remote tips matched. All twelve changes on the enrichment side were additions in [research-enrichment](../research-enrichment/). A path-scoped restore and Git comparison preserved those files byte for byte. The 57 previously screened duplicates stay in that collection, outside the 156 proposals evaluated here.

| Measure | Reconciled | Consolidated |
|---|---:|---:|
| Catalogue episodes | 479 | 479 |
| Episodes contributing drafts | 454 | 454 |
| Observations | 519 | 607 |
| Scripture relationships | 2,141 | 2,333 |
| Distinct reference strings | 1,747 | 1,899 |
| Books | 61 | 61 |
| Chapters | 744 | 769 |
| Draft trails | 9 | 20 |
| Active steps | 71 | 172 |
| Open verification tasks | 16 | 121 |
| Owner decisions | 12 | 13 |

[Coverage and projection digest](coverage-comparison.json) count all chapters in explicit spans. A book-only link contributes no chapter.

| Disposition | 115 new candidates | 41 enrichments |
|---|---:|---:|
| Independent draft | 88 | 0 |
| Incorporated under an existing ID | 2 | 20 |
| Duplicate, including one linked duplicate | 0 | 3 |
| External verification hold | 24 | 9 |
| Owner hold | 1 | 0 |
| Separately sourced pending integration | 0 | 9 |
| Rejected outright | 0 | 0 |

The [ledger](consolidation-ledger.jsonl) preserves the full supplied texts, earlier values, revisions, citations, evidence and outstanding checks. The [ID map](proposal-observation-map.jsonl) keeps each proposal key. An empty destination means the suggestion is [held separately](deferred-proposals.jsonl). Twenty-two supplements retain their own speaker and locator. For example, the royal grant analogy in episode 202 deepens the existing account of the faithful witness. Halsted’s use of Alter in 478 adds a historical question to the narrative already under review. Neither requires another search result.

Of the 41 targets, 29 had corrections in the originating episode, two were unchanged and ten belonged to another episode. See [individual attributions](cross-episode-attributions.jsonl). Episode 40, page 11, explicitly qualifies the Revelation connection. It maps to the episode 40 draft, with 138 retained as a proposed comparison. No wording was appended to 138. The other nine links remain separately sourced. The Naaman comparison in 10 and Miller’s qualification in 344 were already represented. No earlier owner decision was closed. [Editorial holds](human-decisions.md) records the additional episode 31 question and the limits of evidence for all twelve earlier decisions.

## Passage evidence

The [relationship decisions](relationship-decisions.jsonl) cover 469 new-candidate links and 117 enrichment links. Of these, 192 were applied (165 and 27 respectively), 231 rejected for the retained scope or insufficient precision, 118 withheld with proposals, 25 suppressed for overlap and 20 identified as duplicates. Nineteen literal matches were on original enrichment targets. The twentieth is Romans 10:18 on the linked episode 40 draft. Its proposed association with episode 138 remains in the attribution file. Different proposed classifications remain visible alongside earlier types.

The parser compares exact, equivalent, contained, containing and intersecting spans. No separated verses were joined. Obadiah 21 becomes Obadiah 1:21. The proposed Jude 6 is normalized to Jude 1:6 even though that link was withheld from the episode 53 argument. A chapter mention alone cannot establish a verse. The [page checks](page-checks.jsonl) record 133 accepted proposals with a verse or intersecting span detected in the dialogue. For the other 59, the decisions identify wording, a distinctive event or abbreviated citation supporting the editorial location. These are passage anchors, not a claim that a speaker recited every verse. For example, Bass names the fall and decapitation of both figures. The comparison does not establish identity of Hebrew wording. Psalm 19:4 uses English numbering. The Hebrew and Greek numbering and readings are flagged for checking in the episode 40 task.

## Research boundaries

The [external literature review](external-literature-review.jsonl) preserves 111 noncanonical connections separately, including 56 ancient comparisons, 31 translations, 13 witnesses, seven inscriptions, two modern reference works, one reported forgery and one material object. The originator’s category and proposed locus remain intact. A mention of the high priest in episode 263 does not verify a Mishnah citation. A discussion of horns in episode 307 does not verify the Vulgate. No ancient work was added to Scripture fields.

The [language queue](language-review-queue.jsonl) preserves all 84 forms and transliterations. The working classifications are 40 speaker arguments, 18 interpretive inferences, 15 unresolved readings or grammatical questions and 11 proposed etymologies. Forty-seven have a normalized transliteration cue. The other 37 have contextual cues, such as the discussion of surgical needles rather than the Greek spelling. A cue can be indirect, partial or ambiguous. None of these forms was independently established. All require qualified review.

The [verification queue](external-verification-queue.jsonl) places 30 high-priority requests first, followed by 16 prior unresolved tasks and 75 standalone normal requests. The remaining two of 77 normal requests are nested under us-02 (Miller) and us-14 (Mullen). The [findings](../external-verification/external-findings.jsonl) leave Miller’s historical comparison open in ev-021. The [registry](../external-verification/scholarly-source-registry.jsonl) identifies SRC-PS89 as indirect support for the distinction in ev-038. Direct inspection remains pending. The Samuel findings ev-004 and ev-005 cover specific variants and cannot verify the entire proposed manuscript inventory.

The [draft trails](consolidated-research-trails.jsonl) retain all 71 historical steps, add 30 steps across nine extensions and 71 steps across eleven new trails. The episode IDs in the proposals form sets, not ordered pairings. The replay joins each step by observation ID and checks its episode. Held and repeated steps remain inactive. The siege discussion alone cannot support a Resheph identification, and the Sinai analogy cannot locate the transfiguration on Hermon. Trail anchors index the active observations. Sequence implies no agreement between speakers.

## Ten examples for editorial review

1. **Impossible on purpose · 28, pp. 4–5.** Lamerson asks why the disciples despair at Jesus’ camel saying. A gate negotiable with effort would spoil the force of the answer in Matthew 19:24–26.
2. **A voice in the sky · 40, pp. 10–11.** Heiser asks why Paul answers a question about hearing in Romans 10:18 with Psalm 19:4. He suspects a link with Revelation 12:1 and explicitly concedes that he cannot prove it.
3. **How many ways? · 59, pp. 8–10.** Drawing on Wallace, Heiser questions whether the missing Greek article in Acts 16:17 establishes that the speaker considers salvation one option among many.
4. **A meal after a death · 73, pp. 10–11.** Heiser reads Aaron’s objection in Leviticus 10:16–20 in light of bereavement. Moses accepts the priest’s judgment about eating in those circumstances.
5. **A surviving place name · 104, p. 9.** Heiser asks whose day is meant by the narrator’s remark about Jair in Deuteronomy 3:14. A later clarification would leave the age of the larger work open.
6. **A region or a peak? · 172, pp. 19–20.** Heiser compares the journey to the land of Moriah in Genesis 22:2 with the named mountain in 2 Chronicles 3:1. The shared name alone does not pinpoint the binding.
7. **A witness to a promise · 202, pp. 10–13.** Heiser reports Mullen’s suggestion that a heavenly witness guarantees the promise to David in Psalm 89. The identity of that witness is disputed.
8. **A vacant office · 337, pp. 9–14.** Heiser understands Peter’s use of Psalms 69 and 109 in Acts 1 as an analogy for replacing Judas. This reading does not require either psalm to predict him by name.
9. **A burning mountain · 376, pp. 7–9.** Following Beale, Heiser asks whether Jeremiah’s image of Babylon and the millstone in Revelation 18 illuminate the mountain thrown into the sea in Revelation 8.
10. **Two fallen opponents · 465, p. 11.** Bass compares Dagon falling before the ark with Goliath falling before David. Both fall face down and lose their heads. A literary parallel can be explored while the Hebrew comparison remains open.

## Replay and checks

Run from the repository root with the project environment active.

```sh
python -m tools.naked_bible_consolidation
python -m tools.naked_bible_consolidation --inspect --apply
python tools/naked_bible_reconciliation.py
python -m pytest -q tests/test_naked_bible*.py
python tools/validate.py framework/
npm test
python -m pytest -q tests/gui/test_naked_bible_catalog.py
```

The default replay uses the [editorial decisions](editorial-decisions.jsonl) and recorded evidence offline. Inspection requires the local transcript cache under ~/plaisio-source-cache/text/. Apply checks existing outputs before writing. The ledger reverses the applied changes in memory to recover the exact hash of 9919ad14 on later runs. The historical command alone uses Git history to compare the earlier replay with its frozen checkpoint. Historical grounding totals remain scoped to that phase. Current coverage is under phase5c10.

The replay, private page recheck, 74 Python tests, 94 framework modules and 20 frontend tests passed. The Python suite ran outside the sandbox after the in-process API test stalled inside it. The full projection matched the captured input and packaged catalogue. Selenium passed three of four cases before and after consolidation. The light desktop case also timed out in isolation at test_naked_bible_catalog.py line 31, before catalogue navigation. The screenshot showed discovery loading and a visible fallback. Two controls match the selector. The first is inside the hidden empty-state actions while discovery loads. The wait targets that first match. Why discovery remained pending was not established. No UI or test workaround was applied.

All drafts remain suppressed. Verification, linguistic review, owner decisions, human approval and rights clearance remain publication barriers as applicable. No new critical editions, audio review by ear or raw publication material were used. Local page and speaker checks cannot substitute for those reviews.
