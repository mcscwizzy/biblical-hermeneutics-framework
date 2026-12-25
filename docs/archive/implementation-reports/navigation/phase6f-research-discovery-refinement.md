# PLAISIO Phase 6F — Research Discovery and Readability Refinement

Date: 2026-12-24
Branch: `plaisio-phase6f-research-discovery-refinement`
Base: `origin/preview` (`7d1b68ef`)
Status: Implementation and local verification complete; open for owner approval.
No merge to `master` and no production deployment were performed.

## Scope

Phase 6F improves how PLAISIO exposes research for the current passage and how
research labels and qualifications appear in summary cards and on small screens.

Implemented outcomes:

- Passage-aware research discovery in both the **Passage** and **Explore** study
  views. With no verse selected, research is chapter-wide. With a verse selected,
  verse-linked research is prioritized. Contiguous and noncontiguous selections
  are supported.
- Chapter-wide, verse-specific, partial-chapter, and broader contextual
  relationships are distinguished in research cards.
- Selection changes refresh research for the current book, chapter, and verses,
  cancel earlier research/trail/editorial requests, and clear stale results.
- Explore is presented as two areas: **Research for the current passage** and
  **Explore research collections**. Passage-only study tools are hidden while
  Explore is open, so the two research areas are visible without scrolling past
  Passage actions or Study Notes.
- Research summary cards use concise labels (`Public beta`, `Community review`,
  `AI-assisted`, `Not formally reviewed`) and omit generic disclosure
  paragraphs. `Limit` is shown only for substantive record-specific
  qualifications, cautions, uncertainty, or disputed/proposed relationships.
- Full record details keep complete disclosures, transcript reuse statements,
  competing interpretations, evidence limits, source attribution, verification
  status, and provenance.
- Narrow mobile cards use readable line height, spacing, touch targets, and
  protected horizontal overflow. Existing PLAISIO visual identity, history,
  selected verses, reading positions, and back navigation are preserved.
- Service-worker shell/static assets use the Phase 6F query versions and
  `CACHE_VERSION = "v77"`. Personal notes, highlights, saved studies, imported
  translations, and offline data keys are unchanged.

No CKL research objects, Naked Bible observations, publication statuses, review
decisions, NE-9C curation records, or NE-10 passage bridge records were modified.

## Root causes found and fixed

1. **Explore mode skipped passage research.**
   `study-companion.js` called the context controller with
   `{load: currentMode !== "explore"}`, so Explore did not load the current
   passage context. Passage discovery, trail discovery, and editorial preview
   were explicitly hidden in Explore mode, while Explore showed only the general
   catalogue. The fix loads context in Explore, renders passage research and
   collections together, refreshes on selection changes, and cancels stale
   discovery, trail, and editorial-preview requests. Explore now hides
   passage-only action/notes sections and the outer “Dig Deeper” heading while
   open.

2. **Generic beta boilerplate was repeated as `Limit`.**
   Summary cards passed `review_label`, `beta_disclosure`, and generic review
   strings into the `Limit` field. `companion-discoveries.js` now filters generic
   review/disclosure strings in `isGenericDisclosure` and keeps only substantive
   relationship qualifiers, caution, curation uncertainty, dispute notes, and
   placeholder notes. Disputed and proposed Scripture associations now produce
   a record-specific `Limit`; confirmed links with no substantive qualification
   show no `Limit`. `unified-research-library.js` removed repeated beta
   paragraphs from record/trail summary cards and shortened the trail page
   disclosure. Full detail rendering remains unchanged and keeps complete
   disclosures and provenance.

3. **Noncontiguous selections failed reference filtering.**
   Browser verification found that a selection such as `John 10:11,34` returned
   no passage research in the unified library. `standard_reference_spans()` does
   not parse comma-separated noncontiguous references, so
   `UnifiedResearchService._matches_reference_filter` returned false. Added
   `_filter_reference_spans` to expand same-chapter comma/semicolon verse lists
   and used it for record spans and reference filters. Noncontiguous selections
   now return the expected records.

4. **Stale asynchronous results could survive selection changes.**
   Selection changes now abort in-flight discovery, trail, and editorial-preview
   requests and invalidate request sequences before reloading Explore research.

5. **Cached browser/PWA assets could retain old labels and layouts.**
   Updated changed asset query versions to `20261224phase6f1` across templates,
   offline shell/routes and the service worker, bumped shell/static cache
   version from `v76` to `v77`, and preserved `bhf-api-v65`. Unchanged research
   scripts keep their existing `20261224safari1` version.

## Changed implementation files

- `bhf_web/static/study-companion.js` — Explore passage research, context loading
  and cancellation, Explore area presentation, selection scope notes, stale
  result prevention.
- `bhf_web/static/companion-discoveries.js` — scope labels, selection scope note,
  generic disclosure filtering, substantive dispute/proposed qualifiers.
- `bhf_web/static/unified-research-library.js` — simplified record/trail summary
  disclosures; complete details retained.
- `bhf_web/static/styles/companion.css` — Explore area separation, card spacing,
  mobile line height, touch targets and overflow protection.
- `bhf_web/services/unified_research.py` — noncontiguous reference span and filter
  fix.
- `bhf_web/static/sw.js`, `bhf_web/static/style.css`, templates and
  `bhf_web/routes/naked_bible.py` — Phase 6F asset versions and cache `v77`.
- `bhf_web/templates/index.html` — Explore headings/copy and asset versions.

## Documentation updated

- `docs/web-pwa.md` — Explore areas, concise labels vs complete record details,
  cache `v77`, and preservation during PWA upgrade.
- `docs/narrative-explorer/README.md` — passage-aware discovery, collections,
  disclosure rules, and report link.
- `docs/security/production-security-architecture.md` — service-worker cache
  version `v77`.
- `tests/README.md` — Phase 6F backend, frontend, Chrome, WebKit, Firefox and
  full-regression coverage commands.
- `docs/README.md` — Phase 6F report link.

## Screenshots

All screenshots were captured with Chrome (Playwright, service workers blocked
for a clean screenshot context) from a local production-like server. “Before”
screenshots use the base commit `7d1b68ef` in a temporary worktree; “after”
screenshots use this branch.

### Desktop: Explore current passage

Before: Explore showed only collections; no research for the current passage.

![Before desktop Explore collections](phase6f-screenshots/before-desktop-explore-collections.png)

After: Explore shows **Research for the current passage** with chapter-wide scope
and prioritized cards. Proposed associations show a record-specific Limit.

![After desktop Explore current passage](phase6f-screenshots/after-desktop-explore-passage.png)

### Desktop: Explore collections

After: **Explore research collections** heading, explanation, subjects, and
`Research Library` collection entry.

![After desktop Explore collections](phase6f-screenshots/after-desktop-explore-collections.png)

### Mobile: Explore current passage

Before: Explore opened `Explore collections` / `Research library` with no
passage research.

![Before mobile Explore collections](phase6f-screenshots/before-mobile-explore-collections.png)

After: compact sheet opens **Research for the current passage** with readable
cards and the current chapter scope.

![After mobile Explore current passage](phase6f-screenshots/after-mobile-explore-passage.png)

After: **Explore research collections** remains available below the passage
research area.

![After mobile Explore collections](phase6f-screenshots/after-mobile-explore-collections.png)

### Passage summary disclosures (`John 10:34`)

Before: verified/confirmed cards repeated generic `Limit` boilerplate.

![Before desktop passage disclosures](phase6f-screenshots/before-desktop-passage-disclosures.png)

After: concise labels, no generic boilerplate, and no `Limit` for confirmed
records without substantive qualifications.

![After desktop passage disclosures](phase6f-screenshots/after-desktop-passage-disclosures.png)

Mobile before: the short `Naked Bible 349` card showed the full generic `Limit`
paragraph after its summary.

![Before mobile passage disclosures](phase6f-screenshots/before-mobile-passage-disclosures.png)

Mobile after: the same card ends after its summary and interpretive
qualification; generic `Limit` text is gone.

![After mobile passage disclosures](phase6f-screenshots/after-mobile-passage-disclosures.png)

### Complete detail disclosure

Full record detail retains verification status, interpretive qualification,
transcript reuse statement, official transcript attribution, and complete
disclosures.

![After desktop record detail](phase6f-screenshots/after-desktop-record-detail.png)

## Verification

### Research integrity

Command:

```bash
.venv/bin/python -m pytest -q \
  tests/test_phase6f_research_discovery.py \
  tests/test_naked_bible_public_beta.py \
  tests/test_research_trails.py \
  tests/test_naked_bible_public_projection.py \
  tests/test_ckl_structured_claims.py
```

Result: **29 passed**.

Confirmed unchanged research counts: **610 observations**, **455 summarized
episodes**, **2,351 Scripture relationships**, **20 trails**, and **172 trail
steps**.

### Backend and route tests

Command:

```bash
.venv/bin/python -m pytest -q \
  tests/test_phase6f_research_discovery.py \
  tests/test_unified_research.py \
  tests/test_companion_context.py \
  tests/test_naked_bible_public_beta.py \
  tests/test_web_app.py \
  tests/test_narrative_explorer_ui_config.py
```

Result: **140 passed, 63 skipped, 7 subtests passed** (63 skips are existing
optional/environment-dependent skips).

### Frontend Node tests

Command: `node --test tests/frontend/*.test.js`

Result: **299 passed, 0 failed**. Includes
`tests/frontend/phase6f-research-discovery.test.js` and updated Explore,
disclosure, ranking, stale-response, security-hardening, cache-version, and
passage-navigation checks.

### Chrome GUI acceptance (desktop and mobile)

Command:

```bash
.venv/bin/python -m pytest -q tests/gui/phase6f/test_phase6f_research_discovery.py
```

Result: **2 passed** (desktop 1365×900 and mobile 390×844). Uses real
navigation: Explore dock, chapter selection, verse selection, noncontiguous
verse text click, view-all Research Library, record detail, and back navigation.

### WebKit Safari/PWA acceptance

Command:

```bash
.venv/bin/python -m pytest -q tests/webkit/test_phase6f_research_discovery.py
```

Result: **3 passed**:
- iPhone-sized mobile Explore chapter → verse → chapter flow, area A/B
  visibility, card readability, no horizontal overflow, touch heights ≥ 44 px.
- Desktop noncontiguous selection and Research Library/detail/back flow.
- Stale response interception with service workers blocked.

WebKit baseline PWA/upgrade suite:

```bash
.venv/bin/python -m pytest -q tests/webkit/test_safari_research_visibility.py
```

Result: **4 passed**. Verifies `bhf-shell-v77`, `bhf-static-v77`,
Phase 6F asset query versions, preserved `bhf-api-v65`, Safari research
visibility, and existing PWA upgrade behavior.

### Firefox and Chrome full-regression browser coverage

Added two Phase 6F tests to `tests/test_web_ui_selenium.py` (desktop Explore
passage → verse → complete detail, and mobile Explore passage → verse
readability). These run in the existing full-regression
`Firefox web UI integration tests` and `Chrome web UI integration tests` jobs.

Local results:

```bash
BHF_BROWSER=chrome .venv/bin/python -m pytest -q \
  tests/test_web_ui_selenium.py -k phase6f
# 2 passed

BHF_BROWSER=firefox .venv/bin/python -m pytest -q \
  tests/test_web_ui_selenium.py -k phase6f
# 2 passed
```

### Existing updated GUI regressions

Commands and results after Phase 6F fixes:

```bash
.venv/bin/python -m pytest -q \
  tests/gui/test_study_companion.py \
  tests/gui/phase6c/test_phase6c_release_acceptance.py
# 40 passed

.venv/bin/python -m pytest -q \
  tests/gui/test_pwa_offline.py \
  tests/gui/test_naked_bible_public_beta_journey.py
# 5 passed
```

## Limitations and remaining checks

- Automated mobile coverage uses Chrome at 390×844, WebKit iPhone 13 emulation,
  and Firefox/Chrome compact viewport Selenium checks. A physical installed PWA
  on a real phone was not tested locally; existing WebKit PWA-upgrade coverage
  and service-worker tests were run and passed.
- Vercel preview deployment and required GitHub Actions checks for this PR are
  the remaining remote verification steps.
- Production deployment remains manual and owner-controlled; this branch stops
  at the owner approval gate.
