# PLAISIO Phase 5C.7: External scholarly verification

Reviewer: Claude Opus 5.6. Access date for all sources: 2026-12-21.
Baseline: commit 36c2c8a1. Status: review artifacts only. Nothing here changes the
archive, earlier reviews, the catalogue, rights metadata or approval status.

## 1. Main results

- Most Opus corrections hold up against primary texts. Of 66 findings, 47 confirm Opus,
  10 partly confirm it, 2 contradict it, 6 could not be decided and 1 was not retested.
- All three audio questions are settled as to wording.
- The two contradictions are the "Maimonides" charge in episode 386 and the label
  "Lucianic" for the "thirty years" reading at 1 Samuel 13:1.
- 16 questions still need a publication or a human listener. 12 of the 19 decisions still need a person.

## 2. Scope

| Item | Count |
|---|---|
| Section A observations (both earlier models wrong) | 24 |
| Section B concern records | 31 |
| Section C decision records | 19 |
| Distinct observations, all investigated | 58 |
| Findings on those observations | 66 |
| Supplemental findings on topics named in the brief | 6 |
| Primary texts, editions, translations, datasets and recordings | 26 |
| Secondary sources | 20 |

The expected total of 58 was confirmed independently. Section B covers 30 observations,
because nbp475 has two records. Coverage of every observation, concern and decision ID is
checked by script.

"Primary" here includes standard translations and digital editions. Some sources were read
only in part: the registry field `relevant_material_inspected` says how much.

## 3. How to read the labels

- **Verified finding** (44): a text, transcript, recording or citation was checked and settles
  the point. When the check was made through a secondary source, the finding says so.
- **Interpretive judgment** (15): the evidence was checked, but the conclusion depends on interpretation
  or on incomplete evidence.
- **Unresolved** (7): no adequate source was inspected, or the item was not retested.

15 findings cite only the official transcript. 10 of them confirm Opus on what the speaker
said, which is not external corroboration of the speaker's claim. The rest are unresolved.

## 4. Where Opus was wrong or needs qualifying

| Finding | Observation | Result |
|---|---|---|
| ev-022 | nbp386 | **Contradicted, medium confidence.** The recording sounds like "Moshe ben Nachman". The printed "Moshe ben Maimon" looks like a transcript error, so the guest probably named the right man. |
| ev-005 | nbp458 | **Contradicted, medium confidence.** Driver says the Lucianic text reads "a year old". He gives "thirty" to three or four Greek manuscripts and does not call them Lucianic. |
| ev-028 | nbp475 | The speaker says "Deuteronomy 19" in full. Opus was right to defer, but its transcription-error and verse-number explanations are ruled out as accounts of the wording. |
| ev-040 | nbp102 | Heiser's 153 is close to a direct count of 154 in the Hebrew text. It was not doubtful. |
| ev-042 | nbp342 | "Six times" is exact for books translated from the Hebrew Bible. Opus missed Nahum 2:2. |
| ev-034 | nbp057 | The Acts 22 identification has a published defence (Morray-Jones). It is a minority view, but chronology does not rule it out. |
| ev-066 | nbp292 | All reviews missed 2 Maccabees 9:2, where the same verb means robbing temples. |
| ev-055 | nbp463 | The source is confirmed, but the wording is "sorrow", not "pain". |

The full list is in `opus-corrections.jsonl`.

**Earlier conclusions restored.** The speaker's figures in nbp102 and nbp342 are upheld.
Codex's statement in nbp403 that *toxon* can cover a quiver is upheld for one verse, and
Codex's Genesis 1:26 citation in nbp348 stands. No Sonnet conclusion rejected by Opus was
restored. Sonnet's reading of the episode 475 wording as "4:19" is ruled out.

## 5. Audio

| Episode | Time | Result |
|---|---|---|
| 46 | 3:54 | "I **don't** think Paul's prayer is expressing a hope that this guy would get into heaven." The transcript dropped the negative. |
| 93 | 26:15 | "1 Enoch 89, 56, verse 60, and some of verses 66 and 67", that is, 89:56, 60, 66-67. |
| 475 | 13:09 | "Deuteronomy 4, Deuteronomy 19, Deuteronomy 32". What the speaker meant is still unknown. |
| 404 (extra) | 36:19 | "Joseph is excluded" is what Heiser said. |
| 386 (extra) | 11:07 | Sounds like "Moshe ben Nachman". |

The official recordings were transcribed by software, using two model sizes for every
episode except 404. No person listened. The episode 386 result needs a human check, because
"Rambam" and "Ramban" sound almost the same.

## 6. Ten representative findings

1. **nbp087, verified.** 11Q5 19:15-16 has the Satan lines, 27:9-10 has the songs for the
   stricken, and Psalm 151 begins at 28:3. One manuscript, three compositions.
   [ETCBC Dead Sea Scrolls](https://github.com/ETCBC/dss)
2. **nbp312, verified.** Greek Exodus 4:24 has "an angel of the Lord".
   [NETS Exodus](https://septuaginta.uni-goettingen.de/static/ioscs/pdf/nets/02-exod-nets.pdf)
3. **nbp404, verified.** Revelation 7:5-8 includes Joseph and omits Dan and Ephraim.
   [SBLGNT](https://github.com/morphgnt/sblgnt)
4. **nbp458, verified with one open point.** 1 Samuel 13:1 is not in Old Greek 1 Reigns.
   [NETS 1 Reigns](https://ccat.sas.upenn.edu/nets/edition/09-1reigns-nets.pdf);
   [Driver, Notes, pp. 96-97](https://archive.org/details/notesonhebrewtex00driv)
5. **nbp469, verified.** *hinneh* stands in 1 Samuel 20:21-22 and *halo* in 20:37.
   [Westminster Leningrad Codex](https://github.com/openscriptures/morphhb)
6. **nbp447 and nbp455, verified.** 4QSam-a preserves "nazir" at 1:22. The wine clause at 1:11
   is restored by editors, and nothing survives of 10:1.
   [ETCBC Dead Sea Scrolls](https://github.com/ETCBC/dss)
7. **nbp467, verified for Aquinas only.** He holds that every lie is a sin.
   [Summa II-II q. 110 a. 3](https://www.newadvent.org/summa/3110.htm)
8. **nbp463, verified.** Bass's sentence on divine sorrow comes from
   [Keil and Delitzsch on 1 Samuel 15:11](https://biblehub.com/commentaries/kad/1_samuel/15.htm).
9. **nbp372, verified through secondary sources.** Bauckham reads the 144,000 as an army that
   conquers as Christ did.
   [Dalrymple, Biblica 86, p. 403](https://www.bsw.org/biblica/vol-86-2005/these-are-the-ones/145/article-p403.html)
10. **nbp411, verified through a secondary source.** Dodd did call the Hosea citation "ill-chosen".
    [Battle, GTJ 2.1, pp. 118-19](https://mail.biblicalstudies.org.uk/pdf/gtj/02-1_115.pdf)

## 7. Topics named in the brief

| Topic | Result |
|---|---|
| Gehenna as a rubbish dump | Traced to Kimhi, about 1200 CE, without ancient support (Bailey, as quoted). |
| Binding and loosing | Josephus, War 1.110-111, uses it of the Pharisees' judicial power. |
| Barcelona Disputation | Nahmanides against Pablo Christiani, 1263. |
| Sin or purification offering | "Purification offering" is widely used; its object is disputed. The morphology argument was not checked. |
| Arad altar | Reports seen only second hand point to a fieldstone altar without horns. Excavation reports not inspected. |
| Birth date of 11 September 3 BC | A minority proposal; most scholars prefer 4 BC or earlier. |
| Hekhalot dating | Late antique or later according to search summaries; not verified. |

## 8. Remaining scholarly disagreements

- Whether LXX Psalm 39:7 first read "body" or "ears" (nbp196).
- Whether *elohim* in Exodus 21:6 and 22:8-9 means God, judges or something else (nbp284).
- Whether *hierosyleo* in Romans 2:22 means robbing temples or sacrilege (nbp292).
- Whether 2 Corinthians 12 describes the Acts 22 vision (nbp057).
- Where Saul's first failure lies (nbp455).
- How far cultic prostitution existed (nbp096).
- The identity of the witness in Psalm 89:38 (nbp070).

## 9. Decisions still needing a person

hd-002, hd-004, hd-007, hd-008, hd-009, hd-010, hd-011, hd-012, hd-014, hd-015, hd-018, hd-019. Recommendations and evidence for all 19 items are in
`remaining-human-decisions.jsonl`. The other 7 are factual or simple closures and can go to
reconciliation, but no approval has been granted for any item.

## 10. Unavailable publications

The 16 open items are in `unresolved-sources.jsonl`. The most useful to obtain are Bauckham's
"Christian War Scroll" essay, the Cambridge Septuagint of Samuel, Andersen in OTP 1, Block on
Ezekiel, Hundley in VT 59, and a Luther passage on the officious lie.

## 11. Limits

- Hebrew, Greek and Scrolls texts were read in digital transcriptions, not manuscripts,
  photographs or full critical apparatus.
- Word counts were made by script, and compounds and variant forms can shift them slightly.
- Some sites refused automated access (Sefaria, Encyclopaedia Iranica, the full text of Stewart's
  dissertation). These blocks were not bypassed.
- Some dates and edition details in the registry come from general bibliographic knowledge and
  should be checked before formal citation.
- Statements seen only in search summaries are marked as such and never count as verification.
- Ready-for-reconciliation status covers 37 of 58 observations. It means that the facts are
  settled, not that the wording is approved.

## 12. Files

`external-findings.jsonl`, `scholarly-source-registry.jsonl`,
`textual-and-manuscript-findings.jsonl`, `historical-corrections.jsonl`,
`opus-corrections.jsonl`, `proposed-final-revisions.jsonl`,
`remaining-human-decisions.jsonl`, `unresolved-sources.jsonl`, `verification-progress.json`.

No transcripts, recordings, publications or downloaded texts are committed.
