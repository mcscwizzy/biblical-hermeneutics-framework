# Bible Reader UX Phase 1 — Scripture-first refinement

Branch: `bible-reader-ux-refinement`

## Scope

This phase keeps the existing reader architecture and Study Companion
contracts. It changes reader presentation, selection tap handling, translation
switch position handling, and a dark-mode navigation contrast fix found during
acceptance. No CKL, curation, migration, or curated data changed. No paragraph
markers, reader settings, navigation architecture, or branding were added.

## Confirmed issues addressed

Inspection and browser acceptance covered the index shell, reader rendering
and selection code in `bhf_web/static/htmx-lite.js`, the stylesheet bundle, and
existing reader and Study Companion regression tests.

1. Verse numbers competed with Scripture as bold blue superscript pills.
2. Selection relied on a flat inline background without a clear start/end or
   dark-mode tokens.
3. The reader toolbar gave Search equal visual weight to reading controls.
4. Focus indicators on verse numbers and toolbar controls were weak.
5. Gesture tracking had stale pointer state: `pointercancel` cleared the
   tracker immediately, `pointerup` did not schedule cleanup, and a second
   pointer could replace the primary gesture. A cancelled pointer could then
   allow the ending click to toggle a verse.
6. Translation switching restored a verse by centering it, but the stored
   visible-verse calculation did not match single-pane document scrolling,
   causing the reading position to jump toward the top of the chapter. Missing
   target verses left the reader unscrolled instead of selecting a nearby
   available verse.
7. Narrow screens hid or shrank the selected-passage reference, and some
   mobile reader controls fell below practical touch-target sizes.
8. In dark mode the global `button` accent background overrode inactive
   app-dock navigation items. This was found during screenshot review; the
   navigation and Study Companion visuals are now consistent and readable.

## Corrections implemented

- **Typographic hierarchy:** `reader.css` limits Scripture to a 68-character
  measure, sets a fluid type scale, improves line spacing, and uses the
  available width on mobile.
- **Subordinate verse numbers:** smaller, muted, transparent by default, with
  hover/focus/selection emphasis. An invisible pseudo-element expands the hit
  area above WCAG 2.5.8's 24 px minimum without enlarging the typography.
- **Clearer selection:** selected verses use a cloned inline background and a
  bottom accent edge. Highlight colors take precedence over plain selection;
  highlighted-and-selected verses remain distinguishable by outline/background.
- **Gesture tracker extracted:** new `reader-gesture.js` tracks active pointer
  IDs, movement tolerance (12 px), long-press duration (650 ms), cancellation,
  multi-touch, pointerup cleanup, right-click exclusion, and keyboard clicks
  (`detail === 0`). `htmx-lite.js` wires pointerdown on the reader and
  pointermove/up/cancel and window `blur` cleanup.
- **Selection helper:** `reader-selection.js` exports `toggleSelectedVerse` for
  deterministic single-toggle and nonconsecutive selection behavior.
- **Translation reading position:** translation switches record the visible
  anchor verse and its relative offset, including for single-pane document
  scrolling, then restore that offset after reload. Selection switches restore
  the selected passage start verse and selection state (`tab.selection`), so
  passage restoration is distinct from reading-position restoration. If the
  anchor verse is missing in the target translation, the reader scrolls to the
  nearest available verse while keeping the passage reference and selection
  state. Other reader tabs keep their own chapter, selection, and translation.
- **Accessible controls:** reader tabs, close/new-tab controls, toolbar
  selects/input, import button, and passage action buttons meet 44 px minimum
  heights on narrow/touch layouts. Focus rings are 3 px accent outlines.
  Selected-passage reference is 0.8 rem (0.78 rem at narrow widths) and remains
  visible at 320 px.
- **Theme contrast:** selection tokens, verse-number states, reader tabs, and
  import control have explicit dark treatments. Dark app-dock items now keep
  their surface background instead of inheriting the global button accent.
- **Cache management:** active shell assets use
  `20261219readerux3`; `reader-gesture.js`, `reader.css`, versioned shell
  assets, and the existing reader scripts are precached by service worker
  cache `v62`.

## Files changed

- `bhf_web/static/reader-gesture.js` (new)
- `bhf_web/static/reader-selection.js`
- `bhf_web/static/htmx-lite.js`
- `bhf_web/static/styles/reader.css`
- `bhf_web/static/styles/utilities.css`
- `bhf_web/static/style.css`
- `bhf_web/static/sw.js`
- `bhf_web/templates/index.html`
- `tests/frontend/reader-interaction.test.js` (new)
- `tests/frontend/narrative-explorer-sw.test.js`
- `tests/gui/test_bible_reader_phase1.py` (new)
- `tests/gui/conftest.py` (secure-origin flag for configured Docker HTTP test host)
- `tests/gui/test_pwa_offline.py` (allow time for full pack refresh)
- `tests/test_web_app.py`
- `tests/test_notes.py`
- `.gitignore` (ignore generated GUI artifacts)
- `docs/bible-reader/phase-1-refinement.md`

## Verification

### Automated checks

- `node --check bhf_web/static/htmx-lite.js`, `reader-gesture.js`, and
  `sw.js`: passed.
- `npm test`: 232 passed, 0 failed.
- `.venv/bin/python tools/validate.py framework/`: 94 modules valid.
- Focused web asset/service-worker test: 1 passed.
- `tests/test_notes.py`: 26 passed. The two earlier failures expected schema
  versions `range(1, 38)` while `study_db.py` already applies migrations
  through version 39. The test expectations were updated to
  `range(1, 40)`; migrations and data were not modified. These failures were
  unrelated to reader changes.

### Browser acceptance (Docker Selenium, Chrome 155)

Local Chromium was unavailable, so browser checks ran with the established
Selenium standalone Chrome container against the containerized BHF web app.

- New `tests/gui/test_bible_reader_phase1.py`: **12 passed**.
  - Tap/deselect, continuous shift range, nonconsecutive selection, drag,
    long press, pointer cancellation, multi-touch, text selection, keyboard
    focus/activation, and highlighted-verse interaction.
  - Translation switch reading-position preservation, selected passage and
    nonconsecutive selection retention, independent tabs, and missing target
    verse fallback.
  - Visual matrix at 320, 390, 768, and 1440 px in light and dark modes:
    no horizontal overflow or clipped controls; Scripture type 16.32–19.04 px
    with 1.74–1.82 line height; selected-passage reference 12.48–12.8 px with
    at least 4.5:1 contrast; visible 3 px keyboard focus ring; 44 px mobile
    controls and expanded verse-number hit area; distinguishable highlighted
    and selected verses; readable navigation and Study Companion actions.
  - Offline PWA reload with `reader.css` and versioned scripts served through
    the service worker; computed reader styles remained active (`68ch`
    measure, 1.82 line height).
- Screenshots and JSON metrics captured locally in `tests/gui/artifacts/`
  (ignored by Git):
  `bible-reader-phase1-{320,390,768,1440}-{light,dark}.png`,
  `bible-reader-phase1-offline.png`, and matching `.json` metrics files.
  Screenshots were visually reviewed, and the dark app-dock defect was found
  and corrected from that review.
- Workflow gates: connectivity smoke and ED5 mobile acceptance **8 passed**.
- Existing reader/PWA GUI tests (`test_reader.py`, `test_reader_mode.py`,
  `test_mobile_layout.py`, `test_notes_highlights.py`, `test_pwa_offline.py`):
  35 passed before `test_pwa_reader_search_context_and_sync_status_work_offline`
  timed out during full offline-pack refresh at the default 20 s script
  timeout. After allowing up to 120 s for that refresh (matching the existing
  install-pack allowance), the test passed, and the remaining two PWA tests
  also passed (2 passed). The full `tests/gui` suite was not run in this pass.

## Remaining limitations

- The full non-slow GUI regression suite was not run in this environment;
  only the new acceptance file, workflow smoke/mobile gates, and the reader/PWA
  regression subset were run.
- Screenshots and metrics are local artifacts and are intentionally not
  committed.
- Paragraph and heading rendering still depends on the chapter API exposing
  paragraph or heading markers, which is outside Phase 1.
- Persistent reading location stores a verse anchor only; precise relative
  offset retention is applied during translation switching, not across full
  page reloads.

## Future work

1. Run the full `tests/gui -m 'not slow'` gate in CI before merge.
2. Decide whether the chapter API should expose paragraph and heading markers.
3. Consider a reader text-size control only if user testing shows a need.
