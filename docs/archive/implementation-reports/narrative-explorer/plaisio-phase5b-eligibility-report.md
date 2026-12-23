# PLAISIO Phase 5B read-only eligibility report

This report reviews the raw `passage_discovery` records returned for three
sparse passages. It is a read-only review. No records, curation data,
eligibility rules, or source limits were changed.

## Method

Each passage was requested from the existing
`/api/study/companion-context` route with the repository CKL and study data.
Each raw record was then checked against `tierFor()`,
`featuredDiscoveryForId()`, `rankPassageDiscoveries()`, and the existing
archaeology and curated-relationship criteria. Counts: Psalm 82 has 6 raw
records, John 1:1–5 has 26, and Revelation 1 has 10. All three lookups returned
`status: complete` and no archaeology records.

Reader presentation policy has only two featured-discovery IDs
(`ckl:nahum#evidence:nahum-3-8-9-one-city-text-critical-proposal` and
`ckl:proverbs#evidence:proverbs-15-25-to-16-9-mt-lxx-redaction-debate`). Only
those IDs also have the `featured_discovery` tier. The 71 withheld audited
records and 26 available-on-demand audited records cannot use the featured
gate unless their reviewed record is added to both the policy wording and the
featured tier.

## Psalm 82 (6 records)

| # | Record | Kind | Tier | Recorded anchor | Exact reason not eligible |
| --- | --- | --- | --- | --- | --- |
| 1 | `ckl:ancient-divine-assembly-imagery` | `object` | withheld | Psalm 82:1-8 (`primary`, full chapter) | CKL object records are withheld from reader promotion by `tierFor()`. Complete sources (7) do not override the object rule. Not a curated relationship. |
| 2 | `ckl:ancient-divine-assembly-imagery#claim:psalm-82-assembly-text` | `claim` | withheld | Psalm 82:1-8 (no relationship) | Canonical non-object, so only the featured gate applies. No featured wording or tier, and the anchor has no recorded relationship, so `tierFor()` withholds it. |
| 3 | `ckl:ancient-divine-assembly-imagery#claim:ugaritic-divine-assembly-comparison` | `claim` | withheld | Psalm 82:1-8 (no relationship) | Same: only featured gate applies; not in `FEATURED_DISCOVERIES`; anchor relationship is missing. |
| 4 | `ckl:ancient-divine-assembly-imagery#evidence:psalm-82-assembly-language` | `evidence` | available on demand | Psalm 82:1-8 (`direct`, full chapter) | Direct anchor and detailed sources (3) give the on-demand tier, but it is neither featured nor a `curated_relationship`. |
| 5 | `ckl:ancient-divine-assembly-imagery#evidence:ugaritic-council-comparison` | `evidence` | available on demand | Psalm 82:1-8 (`comparative`, full chapter) | Direct/comparative anchor and detailed sources (3) give the on-demand tier, but it is neither featured nor a `curated_relationship`. |
| 6 | `ckl:ancient-divine-assembly-imagery#interpretive-note:sha256-cd088cceec827e8b5c2c5f5d1749bc9a6cab9d6e76adafce479c7f96ff7334b4` | `interpretive_note` | withheld | Psalm 82:1-8 (no relationship) | Only featured gate applies; not in `FEATURED_DISCOVERIES`; anchor relationship is missing. |

## John 1:1–5 (26 records)

All 24 `object` records are withheld by the CKL object rule in `tierFor()`.
Each has complete source metadata (`details_available: true` for every listed
source), so provenance is not the blocker. Each object anchor is `supporting`,
`primary`, or `parallel`, with `partial_chapter` scope.

| # | Record | Kind | Recorded anchor | Exact reason not eligible |
| --- | --- | --- | --- | --- |
| 1 | `ckl:1-john` | `object` | John 1:1-18 (`parallel`) | CKL object withheld from reader promotion. |
| 2 | `ckl:adonai` | `object` | John 1:1-18 (`supporting`) | CKL object withheld from reader promotion. |
| 3 | `ckl:creation` | `object` | John 1:1-5 (`supporting`) | CKL object withheld from reader promotion. |
| 4 | `ckl:creation-doctrine` | `object` | John 1:1-5 (`supporting`) | CKL object withheld from reader promotion. |
| 5 | `ckl:creation-doctrine-framework` | `object` | John 1:1-5 (`supporting`) | CKL object withheld from reader promotion. |
| 6 | `ckl:creation-theme` | `object` | John 1:1-5 (`supporting`) | CKL object withheld from reader promotion. |
| 7 | `ckl:dabar` | `object` | John 1:1-18 (`supporting`) | CKL object withheld from reader promotion. |
| 8 | `ckl:elohim` | `object` | John 1:1-18 (`supporting`) | CKL object withheld from reader promotion. |
| 9 | `ckl:jesus` | `object` | John 1:1-18 (`primary`) | CKL object withheld from reader promotion. |
| 10 | `ckl:john` | `object` | John 1:1-18 (`primary`) | CKL object withheld from reader promotion. |
| 11 | `ckl:john#claim:john-1-1` | `claim` | John 1:1-2 (no relationship) | Only featured gate applies; not in `FEATURED_DISCOVERIES`; anchor relationship missing, so withheld. |
| 12 | `ckl:john#claim:john-logos` | `claim` | John 1:1-18 (no relationship) | Only featured gate applies; not in `FEATURED_DISCOVERIES`; anchor relationship missing, so withheld. |
| 13 | `ckl:kyrios` | `object` | John 1:1-18 (`supporting`) | CKL object withheld from reader promotion. |
| 14 | `ckl:light-and-darkness-theme` | `object` | John 1:1-9 (`supporting`) | CKL object withheld from reader promotion. |
| 15 | `ckl:logos` | `object` | John 1:1-18 (`supporting`) | CKL object withheld from reader promotion. |
| 16 | `ckl:martyria` | `object` | John 1:1-18 (`supporting`) | CKL object withheld from reader promotion. |
| 17 | `ckl:nephesh` | `object` | John 1:1-18 (`supporting`) | CKL object withheld from reader promotion. |
| 18 | `ckl:new-creation-theme` | `object` | John 1:1-5 (`supporting`) | CKL object withheld from reader promotion. |
| 19 | `ckl:phos` | `object` | John 1:1-9 (`supporting`) | CKL object withheld from reader promotion. |
| 20 | `ckl:ruach` | `object` | John 1:1-18 (`supporting`) | CKL object withheld from reader promotion. |
| 21 | `ckl:shalom` | `object` | John 1:1-18 (`supporting`) | CKL object withheld from reader promotion. |
| 22 | `ckl:skotia` | `object` | John 1:1-9 (`supporting`) | CKL object withheld from reader promotion. |
| 23 | `ckl:theos` | `object` | John 1:1-18 (`supporting`) | CKL object withheld from reader promotion. |
| 24 | `ckl:trinity` | `object` | John 1:1-18 (`supporting`) | CKL object withheld from reader promotion. |
| 25 | `ckl:what-is-intertextuality` | `object` | John 1:1-18 (`supporting`) | CKL object withheld from reader promotion. |
| 26 | `ckl:yahweh` | `object` | John 1:1-18 (`supporting`) | CKL object withheld from reader promotion. |

## Revelation 1 (10 records)

| # | Record | Kind | Tier | Recorded anchor | Exact reason not eligible |
| --- | --- | --- | --- | --- | --- |
| 1 | `ckl:daniel#claim:daniel-new-testament-reuse` | `claim` | withheld | Revelation 1:1-20 (no relationship) | Only featured gate applies; not in `FEATURED_DISCOVERIES`; anchor relationship missing, so withheld. |
| 2 | `ckl:how-should-i-read-apocalyptic-literature` | `object` | withheld | Revelation 1:9-20 (`supporting`, partial chapter) | CKL object withheld from reader promotion. |
| 3 | `ckl:revelation` | `object` | withheld | Revelation 1:1-8 and 1:9-20 (`primary`, partial chapter) | CKL object withheld from reader promotion. |
| 4 | `ckl:revelation#claim:rev-john-named` | `claim` | withheld | Revelation 1:1, 1:4, 1:9 (no relationship) | Only featured gate applies; not in `FEATURED_DISCOVERIES`; anchor relationships missing, so withheld. |
| 5 | `ckl:revelation#claim:rev-mixed-genre` | `claim` | withheld | Revelation 1:1-4 (no relationship) | Only featured gate applies; not in `FEATURED_DISCOVERIES`; anchor relationship missing, so withheld. |
| 6 | `ckl:revelation#claim:rev-patmos` | `claim` | withheld | Revelation 1:9 (no relationship) | Only featured gate applies; not in `FEATURED_DISCOVERIES`; anchor relationship missing, so withheld. |
| 7 | `ckl:revelation#claim:rev-scriptural-reuse` | `claim` | withheld | Revelation 1:1-22:21 (no relationship, wider book range) | Only featured gate applies; not in `FEATURED_DISCOVERIES`; anchor relationship missing. The broad book range also enters the chapter-only raw list. |
| 8 | `ckl:revelation#claim:rev-seven-assemblies` | `claim` | withheld | Revelation 1:4 and 1:11 (no relationship) | Only featured gate applies; not in `FEATURED_DISCOVERIES`; anchor relationships missing, so withheld. |
| 9 | `ckl:revelation#claim:rev-title-genre` | `claim` | withheld | Revelation 1:1-3 (no relationship) | Only featured gate applies; not in `FEATURED_DISCOVERIES`; anchor relationship missing, so withheld. |
| 10 | `ckl:zechariah` | `object` | withheld | Revelation 1:7 (`allusion`, verse specific) | CKL object withheld from reader promotion. |

## Classification summary

- **Intentional presentation restriction:** 28 CKL objects are withheld by the
  object rule. The featured gate is limited to two reviewed featured IDs.
- **Missing metadata:** 12 claim and interpretive-note records have no recorded
  anchor `relationship`, so `tierFor()` withholds them. Their source records
  carry detailed provenance, and the projected `applicable_passage_anchors`
  faithfully reproduce the missing relationship from the authored string
  `scripture_references`.
- **Insufficient provenance:** no record in these 42 failed because of missing
  source detail; every listed source has `details_available: true`.
- **Relationship scope:** no record was excluded by `related_context` or verse
  filtering in these selections. `ckl:revelation#claim:rev-scriptural-reuse`
  has a wider whole-book anchor that is included in a chapter-only raw lookup;
  it is still ineligible for the tier and featured reasons above.
- **Curated relationship coverage:** none of the 42 records is a
  `curated_relationship`, so none can use the curated path.
- **Archaeology coverage:** none of these lookups returned an archaeology
  record, so the archaeology gate was not reached.
- **Potential resolver defects:** none proven. The resolver preserves the
  authored missing relationship and the hardcoded featured policy is explicit.
  Whether string `scripture_references` should carry a reviewed relationship
  default is a policy decision for Phase 5B.

## Prioritized Phase 5B recommendations

1. **P1 — Define a reviewed featured-promotion path.** The two hardcoded
   featured records mean no other claim, evidence, or interpretive note can
   enter featured discovery. Review the two Psalm 82 evidence records
   (`psalm-82-assembly-language` and `ugaritic-council-comparison`) first; both
   already meet the on-demand tier with detailed sources.
2. **P1 — Review missing anchor relationships.** Decide whether the 12
   claim/interpretive records with string-only `scripture_references` should
   receive reviewed relationship metadata. Do not infer relationships
   automatically.
3. **P2 — Commission reviewed curation relationships for sparse passages.**
   Psalm 82 has no curated relationship among its six records; John 1:1–5 and
   Revelation 1 have none either. Curated records require reviewed
   `curation_status`, evidence category, uncertainty, and resolved sources.
4. **P2 — Check Revelation's wider-range anchor scope.** Confirm how
   chapter-only selections should treat `Revelation 1:1-22:21`.
5. **P3 — Keep provenance and object rules intact.** Do not weaken object
   withholding or featured wording just to fill sparse passages.
