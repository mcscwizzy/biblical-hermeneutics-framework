# PLAISIO Phase 5A: research discovery and navigation

This report records the Phase 5A review and the focused changes made on the
`plaisio-research-discovery` branch. The work preserves Phases 1–4, the PLAISIO
brand identity, the reviewed research data, and existing API compatibility.

## 1. Confirmed research discovery usability problems

The review covered the Study Companion passage overview, the Narrative Explorer
featured overview and categories, the companion history and resource router,
the archaeology and geography resolvers, My Study, and offline behavior.

1. **Sparse and failed discovery states were merged.** The Study Companion used
   `No discoveries for this selection.` for a complete empty lookup and
   `Passage discoveries are unavailable right now.` for both retrieval failure
   and an unavailable source. An offline saved response was not identified as
   saved data.
2. **The Study Companion had no general-collections route from a sparse state.**
   A reader with no linked research had no direct path to the existing general
   research collections, and no wording kept those collections separate from
   the selected passage.
3. **Discovery rows did not state the relationship in plain language.** Rows
   showed the evidence classification, relationship scope, and reference, but
   the underlying relationship (direct, historical context, comparative,
   possible association, and so on) was hidden in the metadata for library
   records.
4. **Dispute uncertainty was not carried into Study Companion rows for library
   records.** Only `caution` and curation uncertainty were shown. A record with
   `dispute_status` such as `major_scholarly_disagreement` or
   `textual_variant` could appear without a qualification.
5. **Some curated relationship classifications used title-cased internal keys.**
   Labels such as `Shared Literary Motif` appeared instead of plain language
   equivalents used in Narrative Explorer.
6. **A missing title fell back to the bare passage reference.** The row could
   show `Isaiah 6:1` as its title instead of the recorded observation.
7. **Featured Narrative Explorer cards lacked an evidence classification line.**
   The card carried a title, notice, relevance, and uncertainty, but not the
   classification or the relationship reference.
8. **A completely empty Narrative Explorer overview did not say that no
   reviewed research was linked.** It showed the category cards without an
   explicit empty statement or a separated general-collections route.

The existing deterministic ranking, deduplication, three-item limit,
verse-scope filtering, relationship-specific source attribution, trail and
history handling, and source-limit policy were working and were preserved.

## 2. Improvements implemented

- `bhf_web/static/companion-discoveries.js`
  - Added plain-language relationship labels (`Direct link`,
    `Historical context`, `Comparative context`, `Possible association`,
    `Shared theme`, `Later use of Scripture`, and others).
  - Added derived dispute and qualification wording through
    `discoveryUncertaintyNotes`, without changing classifications or data.
  - Added an observation-based title fallback through `discoveryTitle`.
  - Mapped curated relationship categories to the same plain-language
    classifications used by Narrative Explorer.
- `bhf_web/static/study-companion.js`
  - Distinguishes loading, complete empty, partial, retrieval failure, offline
    failure, and saved offline research.
  - Shows evidence classification, relationship label, scope, and reference in
    the row meta line.
  - Uses the relationship-specific uncertainty and dispute note.
  - Offers `Browse research collections` and `Check again` only in sparse,
    failed, or unavailable states, with explicit wording that the general
    collections are not linked to the selected passage.
- `bhf_web/templates/index.html`
  - Added the sparse-state guidance and collection controls.
  - Updated the asset versions for the changed scripts.
- `bhf_web/static/narrative-explorer.js`
  - Featured cards now show evidence classification, relationship label, and
    anchor reference.
  - A complete empty overview states that no reviewed research is linked and
    offers the existing general research collections view without implying an
    association.
  - The empty state is withheld when coverage is partial or unknown.
- `bhf_web/static/sw.js`
  - Bumped the shell/static cache version to `v67` and precached the new
    versioned scripts. The API cache `bhf-api-v65` is unchanged.
- Regression coverage added in the frontend and Python tests (see section 6).

No research records, curation records, passage bridges, classifications, or
source limits were changed. No database migration was added.

## 3. Before-and-after study journeys

The scenarios use only records already in the repository. Counts are from a
local request against the current CKL and study databases.

| Passage | Current discoverable records | Routes | Before | After |
| --- | --- | --- | --- | --- |
| Genesis 1:1–5 | 3 featured-ready | 4 | Featured cards lacked classification and anchor meta. | Each card states classification, relationship, and anchor. Rows keep deterministic ranking. |
| Genesis 12:1–3 | 3 featured-ready | 6 | Relationship labels were title-cased keys. | Rows show `Shared theme` or `Interpretive connection` with the anchor. |
| 2 Kings 18 | 3 featured-ready | 5 | Rows showed classification and scope only. | Rows state the relationship label and keep source limits. Archaeology and maps remain available. |
| Psalm 82 | 0 featured-ready (6 raw records) | 0 | `No discoveries for this selection.` | `No reviewed research is linked to Psalms 82 yet.` plus `Browse research collections`, with a note that collections are general. |
| Isaiah 6:1–8 | 1 featured-ready | 0 | Curated temple link appeared with scope and uncertainty. | Same link now carries classification, relationship, scope, and reference in plain language. |
| Isaiah 53 | 3 featured-ready | 7 | Interpretive rows had title-cased classifications. | Rows show `Interpretive connection` and derived dispute qualifications where present. |
| John 1:1–5 | 0 featured-ready (26 raw records) | 1 | Empty list message was internal. | Explicit no-linked-research message and general collections route; the recorded route remains in Narrative Explorer. |
| Acts 2 | 3 featured-ready | 10 | Featured cards lacked classification meta. | Cards state classification, relationship, and anchor; `Later use of Scripture` is used for reception. |
| Revelation 1 | 0 featured-ready (10 raw records) | 0 | Empty list message was internal. | Explicit no-linked-research message and general collections route. |

The Workflow `Scripture -> Discovery -> Supporting research -> Source -> Related research -> Scripture`
was not rebuilt. It continues to use the existing Narrative Explorer trail,
source attribution, history restoration, verse selection snapshot, and My Study
tools.

## 4. Files changed

- `bhf_web/static/companion-discoveries.js`
- `bhf_web/static/study-companion.js`
- `bhf_web/static/narrative-explorer.js`
- `bhf_web/static/sw.js`
- `bhf_web/templates/index.html`
- `tests/frontend/study-companion-context.test.js`
- `tests/frontend/narrative-explorer.test.js`
- `tests/frontend/passage-navigation.test.js`
- `tests/test_web_app.py`
- `tests/test_narrative_explorer_ui_config.py`
- `docs/README.md`
- `docs/narrative-explorer/plaisio-phase5a.md`

## 5. Research coverage gaps encountered

These gaps were observed, not filled.

- **Psalm 82:** 6 raw discovery records are returned, including direct
  divine-assembly evidence and a comparative Ugaritic record, but none meets
  the current featured/curated/archaeology reader criteria. The Study
  Companion therefore shows no linked discovery for this scenario.
- **John 1:1–5:** 26 raw records and 1 recorded passage route exist, but no
  record qualifies for the featured discovery list.
- **Revelation 1:** 10 raw records exist, but no record qualifies for the
  featured list and no passage route is available.
- **Archaeology and maps:** Psalm 82, Isaiah 6, Isaiah 53, John 1, and
  Revelation 1 report archaeology as unavailable for the selected scope;
  geography is unavailable for several of the scenarios. This reflects the
  current data and lookup scope, not a fault in discovery.
- **Secondary-source limits:** several audited records remain available on
  demand with source limits, and some remain withheld from reader promotion.
  These limits were preserved and disclosed.

## 6. Test results

Run on the feature branch after the changes:

- `npm test` (frontend suite): 248 tests passed, 0 failed.
- `.venv/bin/python -m pytest -q tests/test_narrative_explorer_ui_config.py tests/test_web_app.py -k "index_static_assets or manifest_and_offline or narrative_explorer"`: 6 passed, 134 deselected.
- `git diff --check`: clean.
- `.venv/bin/python tools/validate.py framework/`: `OK — 94 module(s) valid.`
- `.venv/bin/python tools/validate_ne9c_current_compatibility.py`: passed
  (`runtime_object_curation_count` 431, `verified_bridge_count` 44).
- Focused frontend coverage added for: observation title fallback, plain
  relationship labels, derived dispute uncertainty, sparse/partial/offline/
  failure/loading states, general-collection guidance, featured-card
  classification, and the complete empty Narrative Explorer overview.
- Existing coverage was retained for ranking, deduplication, exact verse
  selection, relationship-specific sources, stale requests, history
  restoration, mobile behavior, offline fallback, and personal study.

Not run in this environment:

- The full Validate workflow (release build and installed-wheel smoke test).
- Browser GUI acceptance gates (Selenium/geckodriver is not available here).
- New screenshots (no browser was available).

## 7. Screenshots

No new screenshots were captured. The approved PLAISIO brand screenshots in
`docs/brand/` remain unchanged.

## 8. Remaining limitations

- Discovery still depends on the existing reader promotion and curation
  criteria; uncovered passages remain sparse by design.
- Offline research uses the previously saved response. The Study Companion
  now labels it, but it cannot show newer online records until reconnected.
- The new general-collections guidance relies on the existing research
  collections view; it does not add a new browser.
- Desktop and mobile visual appearance of the new sparse-state controls were
  not reviewed in a browser in this environment.

## 9. Focused Phase 5A corrections

Follow-up review corrected five issues without changing eligibility policy or
research data:

- An empty ranked list now separates no linked records, records that are not
  eligible for featured discovery, partial coverage, retrieval failure, and
  offline availability. Records present but not eligible show `No featured
  discoveries are available for this selection. Additional research may be
  available in Explore the Narrative.`
- General collection guidance now says that the collections are not filtered
  to the selected passage.
- `Check again` now sends the existing `refresh` option through the controller
  so an explicit retry bypasses the five-minute memory cache while keeping
  deduplication, stale-response protection, cancellation, and offline fallback.
  A regression test covers cached unavailable followed by a successful retry.
- Dispute notes now keep the recorded classification without inferring
  scholarly disagreement from a textual variant or interpretive uncertainty.
- Cached research is described as research available on the device. Cached
  empty and partial responses have their own wording.
- The sparse-state action container has an explicit `.companion-overview-actions[hidden]`
  display rule so the flex and grid declarations cannot show hidden controls.
- Asset versions for the changed scripts, stylesheet import, and service-worker
  cache (`v68`) were updated. The API cache `bhf-api-v65` is unchanged.

A read-only eligibility report for the sparse Psalm 82, John 1:1–5, and
Revelation 1 records is in
[plaisio-phase5b-eligibility-report.md](plaisio-phase5b-eligibility-report.md).

## 10. Recommendations for Phase 5B

1. Review curation and reader-ready source coverage for the sparse scenarios:
   Psalm 82, John 1:1–5, and Revelation 1.
2. Review whether key evidence records that are currently withheld or
   unclassified should receive reviewed reader promotion, without changing
   scholarly classifications automatically.
3. Run the ordered GUI acceptance gates and capture desktop/mobile screenshots
   in both themes for the new sparse-state controls.
4. Consider showing the relationship-specific supporting source inside the
   Study Companion row when a curated relationship already has a resolved
   source, while keeping the row compact.
5. Confirm offline cache behavior for chapter-level selections in the Study
   Companion, since the legacy fallback currently filters selected verse sets.
