# PLAISIO Phase 6B — Public Beta Stabilization

Date: 2026-12-23
Public beta: <https://plaisio-bible.vercel.app/>
Branch: `plaisio-phase6b-public-beta-stabilization`
Base: `master` (`58a99d6d`, includes merged PR #106)

## Scope

Phase 6B reviewed the public beta web experience, GitHub Issue #53, the user
feedback workflow, and public research labels. The work stayed within existing
routes and data channels: no withheld observation was published, no scholarly
claim or research classification was changed, CKL provenance and personal study
data were preserved, no live AI provider dependency was added, and the retired
BHF Commentary routes keep their HTTP 410 behavior.

## Prioritized findings

### High

1. **Public beta labels did not disclose AI assistance.**
   The public beta artifact, service fallbacks, trail disclosures, discovery
   cards, detail views, catalogue page, and verification label described the
   observations as "not formally reviewed scholarship" but omitted that they
   were AI-assisted drafts. The repository's own audit records use AI-assisted
   drafting terminology (`-opus-` / `-sonnet-` observation IDs and editorial
   review manifests). This made the public provenance label incomplete.
2. **Visitors had no application-level feedback workflow.**
   The repository had GitHub issue forms for framework tooling and module
   corrections, but no forms for public beta application bugs, incorrect
   Scripture associations, source attribution concerns, or research
   inaccuracies, and the web app and catalogue page had no visible feedback
   links.
3. **Issue #53 parable guidance was ambiguous about passage-supplied
   explanations.**
   `genre.gospel` and `book.matthew` warned against allegorizing every detail,
   but did not state that unsupported symbolic meanings should be avoided while
   explanations supplied by the passage should be traced. The issue cited
   Matthew 13:36–43 and requested method clarification without doctrinal
   prescription.

### Medium

4. **CKL review state was not visible in public research results.**
   Most bundled CKL records are `review_status: "in_review"` or `"unreviewed"`
   rather than `"approved"`, but the Research Library did not show review state.
   Scholarship could look uniform or could be mistaken for formally reviewed
   research.
5. **Catalogue-only episodes were not labeled as clearly as the other two
   research states.**
   The catalogue distinguished "Reviewed research available" and public beta
   research, while the remaining label ("Catalogue entry · research not yet
   reviewed") was less explicit that no public research observations exist.
6. **The service-worker shell cache needed a version bump.**
   Shell and static asset changes would not replace cached public beta labels,
   review-state labels, and feedback links unless the cache version advanced.

### Low

7. **No `robots.txt` or `sitemap.xml` was served by the live deployment**
   (both returned 404 during the baseline audit). This does not block use of the
   public beta; a discoverability/SEO pass is recommended for Phase 6C.
8. **The study-vault passphrase dialog produced a Chrome console warning about
   a password field without a username field.** No functional failure was
   observed; the passphrase dialog and encryption behavior were left unchanged.
9. **Warm vs cold research-library latency varied.** Live baseline measurements
   were about 3.56 s cold and 0.38 s warm for `/api/research/library?scope=all`;
   passage lookup was about 0.4 s, trails about 0.16 s, and companion context
   about 0.64–1.0 s. No regression was found, but cold-start optimization is a
   Phase 6C candidate.

## Baseline audit (live public beta)

Headless Chrome checks were run at desktop 1365×900 and mobile 390×844 against
<https://plaisio-bible.vercel.app/> before changes:

- `/` loaded 51 John 1 verses, one `h1`, no console errors (only same-origin
  service-worker info, the password-form hint, and `beforeinstallprompt` info),
  no unnamed controls, and no horizontal overflow at either viewport.
- `/research/naked-bible` loaded `479 of 479 episodes`; episode 109 showed
  `Public beta research available · not formally reviewed scholarship` and all
  external links used `rel="noopener noreferrer"`.
- Endpoint checks: `/`, `/api/health`, `/research/naked-bible`,
  `/manifest.webmanifest`, `/sw.js`, `/offline`, `/api/offline/manifest`,
  Narrative Explorer John 1, and commentary John 1 returned 200;
  `/api/bhf-commentary/John/1` returned the intended 410; `/robots.txt` and
  `/sitemap.xml` returned 404.
- Live catalogue status counts: 306 `public_beta_research_available`, 173
  `catalogue_only`, 0 `reviewed_research_available`.
- Live `/api/research/naked-bible?limit=500` returned 479 episodes.

## Implemented fixes

### Issue #53 — parable method clarification

Updated four framework modules and regenerated all committed profiles
(`profiles/minimal-7b.md`, `profiles/standard.md`, `profiles/scholar.md`):

- `framework/genres/gospel.md`: interpret parables for their central point in
  context; avoid assigning symbolic meanings without textual support; when the
  passage supplies an explanation, trace its correspondences and function in
  context before considering further interpretations.
- `framework/books/matthew.md` and `framework/books/luke.md`: replaced the
  common-error line with the same textually grounded guidance.
- `framework/core/01-genre-awareness.md`: added the same method constraint to
  the embedded-forms move and common-error list.
- Updated declared `tokens` values to match the measured estimates.

The wording remains denomination-neutral: it specifies what to do with textual
support and passage-supplied explanations, without ruling on any tradition's
interpretation of a particular parable.

- Rebuilt generated Scripture Trails plugin references with
  `tools/build_scripture_trails.py --build`: `genre-and-language.md`,
  `interpretive-method.md`, `passage-guides.md`, and
  `source-module-manifest.json` now match the updated framework modules and
  provenance hashes.

### Feedback workflow

- Added four GitHub issue forms under `.github/ISSUE_TEMPLATE/`:
  - `app-bug.yml` — PLAISIO web app, reader, companion, research library,
    notes/highlights, PWA, or offline bugs.
  - `scripture-association.yml` — wrong passage, verse range, or relationship.
  - `source-attribution.yml` — missing, incorrect, or unclear attribution,
    provenance, or rights information.
  - `research-inaccuracy.yml` — factual, interpretive, or label concerns with a
    category selector and optional supporting sources.
- Every form includes a required privacy check and a public-GitHub notice.
- Added a persistent feedback footer to the app shell and the standalone
  `/research/naked-bible` catalogue page, with links to all four issue forms
  using `target="_blank"` and `rel="noopener noreferrer"`.
- Added the same feedback links and privacy note to the About PLAISIO settings
  section.
- Styled the footer in `bhf_web/static/style.css` to wrap on narrow screens.

### Public research labels

- `tools/naked_bible_public_beta.py`, `bhf_web/services/naked_bible.py`, and the
  regenerated `bhf_web/data/naked_bible_public_beta.json` now say:
  - Observation disclosure: `Public beta research: AI-assisted observation
    drafted from the episode and not formally reviewed scholarship. Transcript
    reuse permission is not verified. Interpretive qualifications, competing
    interpretations, and official source links are retained.`
  - Trail disclosure: `Public beta research trail: only eligible AI-assisted
    public beta observations are shown. Recorded steps outside the public beta
    remain withheld pending review. A research trail is a research pathway, not
    a prescribed theological conclusion.`
  - Verification label: `Public beta · AI-assisted · not formally reviewed
    scholarship`
- Updated discovery cards, resource details, research-trail reader, unified
  research library labels, and trail descriptions to carry the AI-assisted
  state.
- Updated the catalogue status labels to distinguish:
  - `Reviewed research available`
  - `Public beta research available · AI-assisted and not formally reviewed
    scholarship`
  - `Catalogue only · no public research observations`
- Added explicit CKL review-state labels in the unified Research Library and
  resource detail/discovery views:
  - `Reviewed CKL scholarship` for `approved`/`reviewed` records
  - `CKL scholarship · in review` for `in_review`
  - `CKL scholarship · unreviewed` for `unreviewed`
  - fallback `CKL scholarship · review status: …` / `review status not recorded`
- Reviewed Naked Bible projections show `Reviewed Naked Bible research`; public
  beta records show `AI-assisted public beta · not formally reviewed
  scholarship`.
- Regenerated the public beta artifact deterministically with the same audit
  boundaries: 610 audited observations, 334 public beta observations, 1,258
  Scripture relationships, 306 episodes, 14 trails, and 276 excluded
  observations.

### Caching

- Bumped `CACHE_VERSION` in `bhf_web/static/sw.js` from `v72` to `v73` so
  deployed browsers fetch updated shell/static assets rather than retaining
  cached labels and footer markup.

## Regression tests and verification

New or updated regression coverage:

- `tests/test_framework_parables.py` — checks that all updated parable modules
  require textual support, follow passage-supplied explanations, avoid the old
  blanket allegorizing wording, and propagate into all generated profiles and
  Scripture Trails references.
- `tests/test_public_beta_feedback.py` — checks the four issue forms (including
  privacy requirements), app-shell feedback links, and catalogue feedback
  links and AI-assisted notice.
- `tests/frontend/public-beta-labels.test.js` — checks the three distinct
  catalogue status labels.
- `tests/frontend/research-trails.test.js` — checks AI-assisted trail and
  observation labels plus CKL review-state labels in the Research Library.
- Updated exact-label assertions in `tests/test_naked_bible_public_beta.py`,
  `tests/frontend/resource-router.test.js`, `tests/frontend/research-trails.test.js`,
  `tests/gui/test_naked_bible_public_beta_journey.py`,
  `tests/gui/test_naked_bible_catalog.py`, and cache-version assertions in
  `tests/test_web_app.py` and `tests/frontend/passage-navigation.test.js`.

Commands run and results:

- `.venv/bin/python tools/naked_bible_public_beta.py export` — passed; same
  publication counts and audit boundaries.
- `.venv/bin/python tools/naked_bible_public_beta.py verify` — passed;
  committed public beta artifact and audit manifest match the deterministic
  rebuild.
- `.venv/bin/python tools/validate.py framework/` — `OK — 94 module(s) valid.`
- `.venv/bin/python tools/build_scripture_trails.py --build` — regenerated
  plugin references and provenance for the updated framework modules.
- `.venv/bin/python tools/build_scripture_trails.py --check` and `--validate`
  — `OK — Scripture Trails workspace is valid.`
- `.venv/bin/python -m pytest tests/test_scripture_trails_build.py -q` —
  33 passed.
- `.venv/bin/python -m pytest tests/test_framework_parables.py
  tests/test_public_beta_feedback.py tests/test_naked_bible_public_beta.py
  tests/test_naked_bible_public_projection.py tests/test_research_trails.py
  tests/test_unified_research.py tests/test_unified_research_route.py
  tests/test_web_app.py -q -k "not slow"` — 124 passed, 55 skipped, 0 failed.
- `node --test tests/frontend/*.test.js` — 282 passed.
- Desktop/mobile local Chrome (headless) verification:
  - `tests/gui/test_naked_bible_public_beta_journey.py` — 2 passed
    (1365×900 desktop, 390×844 mobile), including four feedback footer links.
  - `tests/gui/test_naked_bible_catalog.py -k "light and (390 or 1365)"` — 2
    passed; 479 of 479 episodes, AI-assisted status label, and source links.
  - `tests/gui/test_unified_research_library.py -k "light and (390 or 1440)"`
    — 2 passed.
  - `tests/gui/test_notes_highlights.py` — 2 passed.
  - `tests/gui/test_bible_reader_phase1.py::test_reader_stylesheet_loads_in_normal_navigation_and_offline_reload`
    and
    `tests/gui/test_pwa_offline.py::test_offline_readiness_service_worker_row_becomes_active`
    — 2 passed.
  - Local `/` and `/research/naked-bible` check at 1365×900 and 390×844:
    51 John 1 verses, one `h1`, four feedback links, 479 of 479 catalogue
    episodes, no horizontal overflow, and no severe/warning console entries on
    the home page. Filtering the Research Library by source showed CKL records
    labeled `CKL scholarship · in review` and Naked Bible records labeled
    `AI-assisted public beta · not formally reviewed scholarship` at both
    viewports.
- Not run: full live write/mutation tests of notes, highlights, syncing, and
  offline pack installation against the production deployment; these require
  deployment of this branch first. The full multi-browser GUI matrix was not
  run; targeted desktop/mobile Chrome checks above passed.

## PR #106 GUI timeout investigation

PR #106 GUI workflow run `51420079968` stopped after 3 failures and 134 passes:

- `tests/gui/ne11d1/test_ne11d5_responsive_actions.py::test_overview_actions_and_narrative_entry_fit_at_supported_widths_with_explorer_enabled` — timed out at `test_ne11d5_responsive_actions.py:340` waiting for the Study Companion resource to clear after clicking `[data-companion-back]` from Note view.
- `tests/gui/ne11h/test_genesis_draft_record_acceptance.py::test_genesis_draft_record_disclosure_and_detail[12-genesis-abraham-call-covenant-context-Genesis Abraham Call and Covenant Context-17-46]` — timed out at `test_genesis_draft_record_acceptance.py:160` waiting for the canonical results card after clicking `[data-native-resource-back]`.
- `tests/gui/test_maps.py::test_mobile_map_details_can_be_closed` — timed out at `tests/gui/pages/maps.py:35` waiting for `[data-testid="map-search-input"]` after `open_maps()`.

Comparison and baseline:

- PR #106 (`a9ad3adb`) differs from the passing PR #105 GUI run (`86f047cf`, run `51414907938`, 254 passed) only in documentation, archive, screenshot, and documentation-tooling files; no application or GUI test code changed.
- The exact three tests were rerun against clean `master` (`6debf7a9`): `3 passed in 35.29s`. No full regression cycle was run.
- Failure screenshots showed the pre-click UI unchanged (Note view, canonical detail view, and closed Maps navigator), and failure logs showed HTTP 200 responses with no application or browser console errors. The failures are pre-existing timing/synchronization issues in the GUI tests on mobile/remote Chrome, not regressions from #106.

Test synchronization fixes consolidated on this branch:

- `tests/gui/ne11d1/test_ne11d5_responsive_actions.py` — replaced raw WebDriver clicks in `_exercise_note_and_save_actions` with `HomePage.click`, which waits for target stability, hit-test availability, and running animations during the mobile sheet transition.
- `tests/gui/ne11h/test_genesis_draft_record_acceptance.py` — replaced the raw `[data-native-resource-back]` click with `HomePage.click` after the responsive viewport checks.
- `tests/gui/pages/maps.py` — removed the redundant passage-mode `open_map_panel` call before the browse-mode open, check the async `openMapPanel` error result, and wait for the mobile Navigator button to become visible before clicking it.

Targeted verification on this branch:

- `.venv/bin/python -m pytest` on the exact three failed test node IDs — `3 passed in 49.42s`.
- `.venv/bin/python -m pytest tests/gui/test_maps.py tests/gui/ne11h/test_genesis_draft_record_acceptance.py -q` — `13 passed in 56.45s`.
- The full GUI workflow was not rerun for this timeout investigation.

PR #106 was merged into `master` as `58a99d6d`. This branch was rebased onto updated `master`; this report was moved to `docs/archive/implementation-reports/navigation/phase6b-public-beta-stabilization.md` and linked from the archived implementation reports index. The shared feedback issue forms (`app-bug.yml`, `research-inaccuracy.yml`, `scripture-association.yml`, `source-attribution.yml`) remain the identical versions from `master`, alongside `config.yml`.

Post-sync targeted verification:

- Framework and plugin integrity: `.venv/bin/python tools/validate.py framework/` — `OK — 94 module(s) valid.`; `tools/build_scripture_trails.py --check` and `--validate` — `OK — Scripture Trails workspace is valid.`; `tools/naked_bible_public_beta.py verify` — public beta artifact counts and AI-assisted disclosure intact.
- Targeted Python tests: `tests/test_scripture_trails_build.py` — `33 passed`; `tests/test_framework_parables.py`, `tests/test_public_beta_feedback.py`, `tests/test_naked_bible_public_beta.py`, `tests/test_naked_bible_public_projection.py`, `tests/test_research_trails.py`, `tests/test_unified_research.py`, `tests/test_unified_research_route.py`, `tests/test_web_app.py` (`-k "not slow"`) — `125 passed, 55 skipped`.
- Affected frontend tests (`passage-navigation`, `public-beta-labels`, `research-trails`, `resource-router`) — `58 passed`.
- Affected GUI tests: the PR #106 responsive-actions case, `tests/gui/ne11h/test_genesis_draft_record_acceptance.py`, and `tests/gui/test_maps.py` — `14 passed`.

## Remaining limitations

- The production site still serves the pre-stabilization build until this
  branch is reviewed, merged, and deployed. After deployment, re-run the live
  checks for the new disclosure strings, feedback links, CKL review-state
  labels, and cache version.
- Most public CKL records remain `in_review` or `unreviewed`; the interface now
  discloses that state rather than claiming they are formally reviewed.
  Advancing review status is an editorial/governance task, not a stabilization
  change.
- The Naked Bible formal reviewed-only projection still contains 0 reviewed
  observations; 276 audited observations and 6 trails remain withheld pending
  review or rights clarification. Transcript reuse permission is still
  unverified.
- No new AI capability or live provider dependency was introduced.
- `robots.txt`/`sitemap.xml` and the passphrase-dialog console warning remain
  open low-severity items.
- The repository documentation modernization (`#106`, superseding `#105`)
  covers PLAISIO-first README/docs and feedback guidance. It is merged on
  `master` (`58a99d6d`); this branch was synchronized onto that base, keeps the
  shared feedback issue forms and `config.yml` from `master`, places this report
  under the archived navigation path, and preserves the AI-assisted public beta
  labels, CKL review-state descriptions, stabilization fixes, and regression
  coverage.

## Recommendations for Phase 6C

1. Deploy this branch after acceptance and re-run the desktop/mobile live
   verification, including PWA cache upgrade from `v72` to `v73`.
2. Add an editorial review path for CKL `in_review`/`unreviewed` records so
   "Reviewed CKL scholarship" can be shown for actually approved material.
3. Complete review and rights decisions for the remaining withheld Naked Bible
   observations/trails; never publish them by weakening the audit rules.
4. Investigate cold-start and first-page cost for `/api/research/library` and
   companion context, and add a reusable performance budget check.
5. Add discoverability metadata (`robots.txt`, `sitemap.xml`) and resolve the
   low-severity accessibility/console warnings identified in the audit.
6. Keep the new feedback forms triaged; treat reported Scripture associations,
   attribution issues, and research inaccuracies through the existing CKL
   provenance and review workflow rather than direct unreviewed edits.
