# Naked Bible transcript sweep: read-only quality audit

**Audit date:** 2026-12-20
**Audit scope:** 451 draft observations across 450 episodes in `framework/research/naked_bible/archive.json`
**Transcript authority:** extracted transcript text in `~/plaisio-source-cache/text/`
**Disposition:** no observation was reviewed, rejected, promoted, or edited.

## Executive findings

The checkpoint is structurally complete for this sweep. All 451 observations point to an existing episode ID, their official episode URL matches the episode record, all cited Scripture references parse, and all 451 corresponding extracted transcript text files are present. One episode (366) has two observations; the other 449 represented episodes have one each. Every observation remains `draft`; all 450 represented episodes remain `pending_review`. There are **zero reviewed and zero publication-eligible observations**.

The corpus is not ready for promotion. The most material findings are:

1. **Source locators usually do not locate the argument.** 317 observations cite pages 1 through essentially the end of the transcript; 129 have no page number; only 5 give a narrower page range. The median page range spans 95% of the transcript. These may point to a valid transcript, but they are not specific enough to verify most claims efficiently.
2. **Five high-risk speaker/summary errors require correction:** `nbp466-draft-01`, `nbp469-draft-01`, `nbp470-draft-01`, `nbp471-draft-01`, and `nbp478-draft-01` (details below).
3. **The 1 Samuel 15–31 run (episodes 463–479, excluding episode 468 which has no transcript) looks summary-derived.** Its observations mostly paraphrase the prefatory episode summaries and describe plot rather than identify a speaker’s discrete interpretive argument. Their broad whole-transcript locators do not establish where the argument is made. Hold this group for transcript-level re-sourcing and substantive revision.
4. **Episode 98 has an unsupported Scripture association.** `nbp098-draft-01` cites Acts 2:42–47 and Romans 16:3–5, but neither reference appears in the transcript. The episode discusses alternative and house-church communities; these references appear to have been attached by thematic association.
5. **Four exclusions contain substantial passage or theological research and should be returned to triage:** episodes 1, 11, 234, and 406.
6. There are no exact duplicate explanations. A clear topical overlap exists between `nb366-revelation-daniel-council` and `nbp366-draft-01`; the latter is a broad summary of the same Revelation 4/Daniel 7 courtroom argument and should be merged, narrowed, or retained only if it captures a distinct claim.
7. **No extended transcript reproduction was detected.** A corpus scan found no 15-word continuous match between any observation explanation and its transcript. A few 10–12-word overlaps are brief biblical wording or prefatory question/summary language; `nbp409-draft-01` repeats the episode’s question wording about “a sin that leads to death and a sin that does not” and should be rewritten from the answer rather than the question prompt.

## Method and limits

I checked every observation’s schema-critical links against the checkpoint and transcript cache: episode identity, official URL, speaker string, locator syntax and cited page bounds, Scripture parsing, review state, repeated explanations, and transcript-file availability. I also screened every explanation against its transcript for long contiguous wording. I then compared a stratified sample of 41 observations directly with the cited transcript text. The sample covers 41 different episodes, multiple biblical books and episode series, and guest and host speakers. All five high-risk speaker records and the excluded-episode review were assessed separately.

The cache contains 472 text files: 471 files matching catalogued episodes, plus the separately named `NB-249-Transcript.txt`. Every observation’s episode-ID-named file is present. The corpus-wide Scripture check confirms that cited book/chapter combinations occur in the corresponding transcript text; it does not prove that each cited verse range is the right interpretive anchor. The full-transcript locators and page-free locators prevent precise claim-to-page verification for most records. “Accurately supported” in the sample means the transcript supports the substance of the summary, not that the observation is independently scholarly adjudicated or publication-ready.

## Corpus validation

| Check | Result | Audit note |
| --- | ---: | --- |
| Draft observations | 451 | All status `draft`. |
| Distinct episode IDs represented | 450 | Episode 366 has two records. |
| Episode IDs resolving to catalog records | 451/451 | No missing or duplicate catalog episode IDs. |
| Official episode URLs matching catalog | 451/451 | No mismatches. |
| Observation transcript files available | 451/451 | No transcript file missing for an observation. |
| Scripture references parseable | 862/862 | 452 primary, 409 supporting, 1 explicit cross-reference. |
| Reviewed observations | 0 | No review-state changes made. |
| Publication-eligible observations | 0 | Rights remain unverified; drafts remain pending. |
| Exact duplicate explanations | 0 | None detected. |
| Broad / page-free locators | 446/451 | 317 nearly whole-transcript ranges and 129 without numeric pages. |
| Narrower page locators | 5/451 | Episodes 14, 15, 23, 249, and 366. |

### Speaker and qualification quality

The `speaker` field is often the featured scholar even when the transcript also attributes the argument to the teacher or another guest. In episodes 412–423, each transcript identifies Dr. Michael S. Heiser as teacher and Dr. Matt Halsted as guest, while the observation field names only Halsted and the explanations commonly credit both. Define whether the field means featured guest or every substantive speaker; if it means the latter, use joint attribution for this series.

There are 472 qualification strings but only 351 unique strings. Six generic review-warning templates recur 127 times. These warnings correctly preserve draft status, but they do not qualify the actual interpretive point. Replace them during substantive review with claim-specific limits, competing readings, and the speaker’s degree of certainty.

### Observations that appear summary- or title-derived

The observations for episodes **463–467 and 469–479** track the chapter plots and moral or thematic takeaways in their transcripts’ prefatory “Episode Summary” blocks. Examples include David’s selection over his brothers in episode 464, David and Goliath in 465, the relationships in 466, David’s deception in 470, and David’s recovery at Ziklag in 479. These are episode descriptions, not yet distinct research observations. Their generic whole-transcript page spans make it impossible to tell whether the body of the discussion independently develops the same claim. Recheck each against the dialogue, cite the pages or timestamps where the speaker makes the interpretive point, and rewrite as a bounded argument. Episode 468 has no observation and no matching transcript.

### High-risk observation corrections

| Observation | Finding | Recommended correction |
| --- | --- | --- |
| `nbp098-draft-01` | Incorrect Scripture association: neither Acts 2:42–47 nor Romans 16:3–5 is discussed in the extracted transcript. The record’s house-church/fellowship synthesis is not enough to establish those passage links. | Remove the associations or supply a transcript-grounded, passage-specific account and a precise locator. |
| `nbp466-draft-01` | `speaker` is `Host: Trey Stricklin`; the transcript identifies Dr. Justin Bass as teacher/guest and the explanation itself names Justin Bass. | Attribute the observation to Dr. Justin Bass (and add Trey only if he makes the claim). |
| `nbp469-draft-01` | The transcript’s teacher is Dr. Michael Brown. The explanation instead credits Matthew Halsted, who is not the episode guest. | Correct attribution to Michael Brown and verify the lexical/context claim against the dialogue before retaining it. |
| `nbp470-draft-01` | The transcript’s teacher is Dr. Ronn Johnson; the explanation incorrectly says Heiser. | Correct attribution to Ronn Johnson; recheck the moral framing against Johnson’s words. |
| `nbp471-draft-01` | The transcript’s teacher is Dr. Justin Bass; the explanation incorrectly says Heiser. | Correct attribution to Justin Bass and verify the contrastive interpretation against the dialogue. |
| `nbp478-draft-01` | Speaker is misspelled `Dr. Matthew Halseted`; transcript and explanation identify Dr. Matthew Halsted. | Correct the speaker string to Dr. Matthew Halsted. |
| `nb366-revelation-daniel-council` + `nbp366-draft-01` | Both cover Revelation 4–5 / Daniel 7 courtroom and council imagery. The first is narrower and distinguishes R. Dean Davis’s scroll proposal; the second repeats the broad setting claim. | Keep one focused record or document the distinct transcript-supported claim in each. |

The 1 Samuel cohort described above is also high risk as a group; its observation IDs are `nbp463-draft-01` through `nbp467-draft-01` and `nbp469-draft-01` through `nbp479-draft-01`. This grouping does not imply that every plot fact is false; it means the current records do not yet demonstrate transcript-grounded research claims.

## Source-grounding sample

Classification applies to support in the transcript, not publication eligibility. The record’s current locator is shown because locator specificity is itself a finding.

| Episode / observation | Classification | Transcript comparison |
| --- | --- | --- |
| 5 · `nbp005-draft-01` | Accurately supported | Heiser explicitly compares baptism and circumcision and limits claims about baptism by the Old Testament account of circumcision. Locator is whole-transcript. |
| 10 · `nbp010-draft-01` | Accurately supported | Heiser treats Acts 2:38 as a problem passage, discusses *eis*, and considers Acts’ wider repentance/baptism context. Locator is whole-transcript. |
| 40 · `nbp040-draft-01` | Accurately supported | Q&A directly asks who is included in Acts 2’s Spirit-filling scene and discusses the preceding group in Acts 1. No page number. |
| 55 · `nbp055-draft-01` | Supported but requires clarification | Ronn Johnson’s Deuteronomy 32 research is present, but Heiser frames and conducts much of the interview; clarify which speaker advances the particular synthesis. No page number. |
| 61 · `nbp061-draft-01` | Accurately supported | Burnett explicitly says Romans 4 led him to trace Paul’s use of Genesis 15 and the Abrahamic promise. No page number. |
| 70 · `nbp070-draft-01` | Accurately supported | Heiser directly discusses Hebrews 12:1, the witnesses, and whether they include glorified believers; the qualification reflects his uncertainty. No page number. |
| 80 · `nbp080-draft-01` | Accurately supported | The episode calls Leviticus 19 a representative “mini-Torah,” connects chapter 20 with chapter 18, and discusses prohibited mixtures and worldview. Locator is whole-transcript. |
| 95 · `nbp095-draft-01` | Accurately supported | Burnett’s discussion directly asks why 1 Corinthians 15 lists celestial and earthly bodies and relates the list to Old Testament material. Locator is whole-transcript. |
| 98 · `nbp098-draft-01` | Incorrect Scripture association | The transcript discusses house churches but never mentions either cited reference (Acts 2:42–47 or Romans 16:3–5). Locator is whole-transcript. |
| 110 · `nbp110-draft-01` | Accurately supported | Heiser discusses Psalm 82:5’s shaken foundations as cosmic judgment imagery and considers whether the victims, rather than the gods, are in view. No page number. |
| 130 · `nbp130-draft-01` | Supported but requires clarification | Burnett directly links the 1 Corinthians 15 resurrection-body list to Deuteronomy 4; Heiser is the teacher/interviewer, while Burnett advances the focal proposal. Locator is whole-transcript. |
| 140 · `nbp140-draft-01` | Accurately supported | Heiser calls Ezekiel 24 a turning point and discusses the date, siege, and shift toward judgment on surrounding nations and future restoration. Locator is whole-transcript. |
| 155 · `nbp155-draft-01` | Supported but requires clarification | The transcript is an apologetic/personal interview and includes Romans 1, but the record’s description should identify the brief treatment and avoid implying detailed exegesis. No page number. |
| 160 · `nbp160-draft-01` | Accurately supported | The Q&A asks what people know from nature in Romans 1 and how that relates to salvation; the synopsis preserves the question’s scope. No page number. |
| 163 · `nbp163-draft-01` | Supported but requires clarification | The interview discusses McDermott’s theology of religions and the Deuteronomy 32 worldview; distinguish his book’s thesis from Heiser’s framing. No page number. |
| 170 · `nbp170-draft-01` | Accurately supported | Heiser explicitly explains Hebrews 7’s Melchizedek argument and the superiority of Christ’s priesthood, including Abraham/Levi and Psalm 110. Locator is whole-transcript. |
| 180 · `nbp180-draft-01` | Accurately supported | The episode directly weighs continuation claims, spiritual gifts, and Paul’s ministry/gift passages. Locator is whole-transcript. |
| 190 · `nbp190-draft-01` | Supported but requires clarification | Burnett connects his Romans 4 and 1 Corinthians 15 projects as parts of a research program; distinguish Burnett’s argument from Heiser’s host role. No page number. |
| 200 · `nbp200-draft-01` | Supported but requires clarification | Church application of the Deuteronomy 32 worldview is the topic, but the observation should name the application as the interview’s proposal rather than a passage conclusion. No page number. |
| 205 · `nbp205-draft-01` | Accurately supported | Burnett directly examines the two-swords saying, its figurative/literal readings, and its relation to disciples’ trials and later misuse. Locator is whole-transcript. |
| 207 · `nbp207-draft-01` | Accurately supported | Bandy explicitly proposes Revelation 4–5 as a courtroom/covenant-lawsuit scene and relates the throne room to council and judgment imagery. Locator is whole-transcript. |
| 210 · `nbp210-draft-01` | Accurately supported | Heiser discusses the lying spirit in 1 Kings 22 and distinguishes divine deception from a general ethical rule for humans. Locator is whole-transcript. |
| 220 · `nbp220-draft-01` | Accurately supported | The Q&A explicitly raises the analogy between the human/divine authorship of Scripture and Christ’s two natures. No page number. |
| 230 · `nbp230-draft-01` | Accurately supported | Heiser explains Colossians’ response to angelic/supernatural powers and the fullness believers have in Christ. Locator is whole-transcript. |
| 240 · `nbp240-draft-01` | Accurately supported | The Q&A discusses the wording of Colossians 2:2, “mystery,” Christ, and the letter’s context. No page number. |
| 249 · `nb249-exodus18-elohim-distinction` | Accurately supported | Pages 11–15 directly support Heiser’s distinction between Exodus 18’s human officials and the *elohim* in Exodus 21–22, and his reading of Psalm 82. This is one of the few useful locators. |
| 250 · `nbp250-draft-01` | Supported but requires clarification | Brannan discusses authorship and vocabulary in the Pastorals, but the current summary compresses several separate questions; narrow to the transcript’s specific lexical/authorship claim. Locator is whole-transcript. |
| 251 · `nbp251-draft-01` | Accurately supported | Allert discusses patristic readings of Genesis 1 and how modern creation debates use those witnesses; the qualification appropriately rejects a simple appeal to authority. Locator is whole-transcript. |
| 260 · `nbp260-draft-01` | Accurately supported | Heiser compares Exodus 3 and southern place traditions (Teman, Paran, Seir/Edom) and describes regional boundaries as imprecise. Locator is whole-transcript. |
| 279 · `nbp279-draft-01` | Supported but requires clarification | Ephesians 4 is explicitly mentioned in discussion of equipping people for ministry at home; clarify the connection to the episode’s Deuteronomy 32 application and avoid a broad generic church claim. No page number. |
| 290 · `nbp290-draft-01` | Accurately supported | Heiser explicitly describes Exodus 21–23 as case-law applications of the Decalogue in Israel’s legal/historical context. Locator is whole-transcript. |
| 302 · `nbp302-draft-01` | Accurately supported | Imes discusses representing God’s name, Torah/Sinai, and Christian claims about being free from the law. Locator is whole-transcript. |
| 316 · `nbp316-draft-01` | Accurately supported | The interview centers on Deuteronomy 24 and ancient divorce/remarriage contexts, including prophetic marriage imagery. Locator is whole-transcript. |
| 318 · `nbp318-draft-01` | Accurately supported | The follow-up directly treats Jesus’ divorce teaching, 1 Corinthians 7, and pastoral consequences. Locator is whole-transcript. |
| 323 · `nbp323-draft-01` | Accurately supported | Witherington directly connects Hosea 11’s portrayal of divine love with 1 John 4:9–10; the record preserves their distinct contexts. Locator is whole-transcript. |
| 330 · `nbp330-draft-01` | Accurately supported | Heiser explicitly proposes that “born of water” evokes Israel’s birth in the Exodus and reads it with John 3 and Ezekiel’s restoration language. Locator is whole-transcript. |
| 340 · `nbp340-draft-01` | Accurately supported | Heiser explicitly includes Hebrews 11 believers, the readers, God, angels, and Jesus in his proposed “cloud” reading, and invokes Hebrews 2. Locator is whole-transcript. |
| 348 · `nbp348-draft-01` | Accurately supported | Hilber explains relevance theory as a communication model rather than an interpretive method and uses Genesis 1:26 to illustrate contextual inference. Locator is whole-transcript. |
| 351 · `nbp351-draft-01` | Supported but requires clarification | Jahosky presents Tolkien as extending or reflecting the biblical story; John 4 is a literary analogy, not an exegetical source claim. Make the relationship type and limits explicit. Locator is whole-transcript. |
| 385 · `nbp385-draft-01` | Accurately supported | Mitchell and Heiser explicitly present the Psalter’s order as a possible eschatological story about the king, Israel, and the nations. Locator is whole-transcript. |
| 388 · `nbp388-draft-01` | Supported but requires clarification | Bird names Psalm 110 among texts he uses to introduce Jesus to students; the observation should preserve this as an example in a broader theology interview. Locator is whole-transcript. |

## Coverage report

Coverage appendices are supplied as CSV files in this folder. They count draft observations and preserve IDs for review. They do not infer coverage from the episode catalog alone.

| Draft coverage dimension | Summary |
| --- | --- |
| Biblical books | 55 books; most observations touch Exodus (74), Genesis (64), Revelation (47), Ezekiel (47), Psalms (37), and Deuteronomy (36). |
| Chapters | 474 chapters; 263 have only one draft observation. Highest counts: Deuteronomy 32 (20), Daniel 7 (15), Genesis 6 (14), Genesis 2 (10), Exodus 12 (10), Acts 2 (10), and Colossians 2 (10). |
| Verse ranges | 678 distinct book/range entries; see the full range and record IDs in the verse-range CSV. Ranges include both narrow verses and whole chapters/books, so counts do not imply equal precision. |
| Research domain | Top labels: New Testament interpretation and biblical intertextuality (24); New Testament interpretation and biblical theology (17); Hebrew Bible interpretation and ritual (17); New Testament interpretation (15); Hebrew Bible narrative and kingship (13). Labels are not normalized. |
| Speaker | 391 records name Dr. Michael S. Heiser, 11 Dr. Matt Halsted, 6 Dr. Justin Bass, and 5 Dr. Ronn Johnson; the remaining speaker counts are in the speaker CSV. Correct the high-risk records before using these counts as verified speaker coverage. |
| Evidence classification | Secondary-source interpretation 218; literary observation 154; historical context 40; language observation 18; theological interpretation 15; secondary-source report of evidence 5; textual observation 1. |
| Relationship classification | Primary passage 452 references; supporting Scripture 409; explicit cross-reference 1. These are draft labels. |
| Reviewed / publication-eligible | 0 / 0. No reviewed or public-facing coverage exists yet. |

### Strongest and weakest draft coverage

By draft volume, **Deuteronomy 32**, **Daniel 7**, and **Genesis 6** are the strongest-covered chapters. Deuteronomy 32 alone appears in 20 observations, Daniel 7 in 15, and Genesis 6 in 14. These are concentration counts, not quality scores: they reflect repeated divine-council / intertextual themes and remain entirely unreviewed.

The weakest coverage includes the **263 single-observation chapters**, the **1 Samuel 15–31 run** (16 observations covering the range, with 30–31 combined) where the records currently read as generic summaries, and the associations in `nbp098-draft-01` (Romans 16:3–5 and Acts 2:42–47), which lack transcript support. Ephesians 4:11–16 in `nbp279-draft-01` is a single, loosely framed ministry application. The chapter CSV and verse-range CSV identify every low-count passage and observation ID.

## Exclusion review

All 21 episode records currently marked `excluded_non_research` were checked against their stored reason and local transcript material. **Three exclusions appear to have discarded substantive passage-focused research:**

| Episode | Finding | Recommendation |
| --- | --- | --- |
| 1 · *Baptism: What You Know May Not Be So* | The transcript develops Heiser’s argument about baptism and circumcision, explicitly works from Genesis 17 and Colossians 2:11–12, and discusses implications for infant baptism. This is more than an introductory announcement. | Return to the research queue; draft a bounded observation with precise pages and qualifications. |
| 11 · *Introducing the Lord’s Supper Series* | The episode evaluates claims about the Lord’s Supper and explicitly identifies 1 Corinthians 11:17–33 and the institution narratives in Matthew 26, Mark 14, and Luke 22 as its scriptural basis. | Return to the research queue; separate the opening episode’s argument from later series claims. |
| 234 · *Apps and Art* | Although much of the episode is about Bible-study tools and art, its Colossians segment gives a substantive word-study example on *eikōn* in Colossians 1:15 and word-study method. | Re-triage the Colossians segment; include only the passage-focused material, not the app promotion. |
| 406 · *The Year Ahead* | Though the episode is introduced as announcements and planning, the latter discussion directly argues for accepting the biblical supernatural worldview, engaging Deuteronomy 32 and Heiser’s Psalm 82 “watershed” reading. This exceeds the stored description of planning alone. | Re-triage the theology segment; decide whether it supports a distinct, properly qualified observation about the Deuteronomy 32 worldview and scriptural authority. |

The other 17 exclusions appear consistent with the current passage-focused queue after checking the reasons and transcript summaries: episodes **16–21, 30–31, 100, 120, 169, 186, 209, 253, 305, 364, and 398**. These are Bible-study methods/resources, celebration or personal testimony, general ministry updates, or research-tool introductions without a comparable discrete passage argument in the inspected material. This is a queue judgment, not a claim that those episodes have no biblical value.

### Eight episodes without matching transcript text

These eight catalog entries have no episode-ID-matched file in `~/plaisio-source-cache/text/`; they have no observation in this sweep and remain `awaiting_source_material`:

| Episode | Catalog ID | Title |
| ---: | --- | --- |
| 34 | `nbp-256d393cbe3e` | Version 2.0 |
| 77 | `nbp-e6c8aa686b9d` | Conference Interviews Part 1 |
| 78 | `nbp-66141d0a8b26` | Conference Interviews Part 2 |
| 459 | `nbp-a3ae8bdef23f` | Honoring Dr. Michael S. Heiser |
| 460 | `nbp-1d2b96ebc37d` | Honoring Dr. Michael S. Heiser Part 2 |
| 461 | `nbp-9232f022e992` | Honoring Dr. Michael S. Heiser Part 3 |
| 462 | `nbp-e2862f3adfb4` | Honoring Dr. Michael S. Heiser Part 4 |
| 468 | `nbp-b6949bd1a019` | Miqlat |

No substantive content can be confirmed or excluded from these eight without transcripts. Keep their current awaiting-source state; do not infer from titles.

## Recommended review order

1. Correct speaker and Scripture-association defects (`nbp098-draft-01`, `nbp466-draft-01`, `nbp469-draft-01`, `nbp470-draft-01`, `nbp471-draft-01`, `nbp478-draft-01`).
2. Re-source and rewrite the 1 Samuel 15–31 observation run from transcript dialogue, with narrow pages or timestamps and actual interpretive claims.
3. Re-triage excluded episodes 1, 11, 234, and 406 and add observations only after transcript-level editorial review.
4. Resolve the overlapping episode 366 records and clarify featured-speaker versus all-speaker attribution for episodes 412–423.
5. Replace broad/page-free locators and generic qualifications with claim-specific evidence, uncertainty, and relevant alternatives.
6. Leave every record in draft until human scholarly review and separate rights clearance are complete.

## Coverage appendices

- [Draft coverage by book](draft-coverage-by-book.csv)
- [Draft coverage by chapter](draft-coverage-by-chapter.csv)
- [Draft coverage by verse range](draft-coverage-by-verse-range.csv)
- [Draft coverage by research domain](draft-coverage-by-domain.csv)
- [Draft coverage by speaker](draft-coverage-by-speaker.csv)
- [Draft coverage by evidence classification](draft-coverage-by-evidence.csv)
- [Draft coverage by relationship classification](draft-coverage-by-relationship.csv)
- [Draft / reviewed / publication-eligible status counts](coverage-status.csv)
