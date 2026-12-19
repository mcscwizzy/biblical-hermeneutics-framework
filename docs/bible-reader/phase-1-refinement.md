# Bible Reader UX Phase 1 — Scripture-first refinement

Branch: `bible-reader-ux-refinement`

## Scope

This phase keeps the existing reader architecture and Study Companion
contracts. It changes reader presentation, selection tap handling, and
translation switch position handling only. No CKL or curation data changed.

## Usability problems found during inspection

Inspection covered the index shell, reader rendering and selection code in
`bhf_web/static/htmx-lite.js`, the stylesheet bundle, and existing reader and
Study Companion regression tests. Chromium/ChromeDriver is not installed in
this environment, so live desktop and mobile screenshots were not captured.

1. Verse numbers were bold blue superscripts with a pill background. They
   competed with Scripture instead of staying visually subordinate.
2. Selected verses relied on a single flat background. Inline span background
   fragments did not show a clear start or end, and dark-mode selection colors
   were separate hard-coded values.
3. The reader toolbar gave equal visual weight to Book, Chapter, Version,
   Import Bible, and Search. Search stayed as prominent as chapter navigation.
4. Reader focus styles were weak on verse-number buttons and several toolbar
   controls. Keyboard use worked, but visible focus was hard to confirm.
5. A tap that ended a scroll gesture could toggle a verse or leave reader mode
   because pointer movement was not checked before handling the tap.
6. Changing translation reloaded the chapter and kept the selection, but did
   not restore the reader to the verse the user was reading.
7. On narrow screens the selected-passage reference was hidden, so the
   current study reference was easy to lose.
8. Several reader surfaces still used light-only colors for tabs, controls,
   and selection feedback.

## Improvements implemented

- **Typographic hierarchy:** added a dedicated `reader.css` layer that limits
  Scripture to a 68-character measure, sets a calm fluid type scale, improves
  line spacing, and keeps mobile lines using the available width.
- **Subordinate verse numbers:** verse numbers are smaller, muted, and
  transparent by default. They gain an accent background only on hover, focus,
  or selection. Dark-mode contrast is preserved.
- **Clearer selection:** selected verses now use a cloned inline background
  and a bottom accent edge. Highlight colors still take precedence over plain
  selection. Selected verse numbers receive a subtle accent chip.
- **Touch safety:** added pointer gesture tracking on the reader. A tap is
  ignored when the finger moves more than 12 px, when multiple pointers are
  active, or when the press lasts longer than 650 ms. Keyboard activation and
  existing single, range, shift-range, and nonconsecutive selections keep
  working.
- **Accessible selection state:** verse buttons keep `aria-pressed` and
  `aria-label` updates. Selected verse spans also carry `data-selected="true"`.
- **Simpler reader controls:** Book, Chapter, and Version lead the toolbar.
  Import Bible is quiet text-level secondary action, and Search sits behind a
  soft divider as a secondary tool. Reader tabs are lighter and less
  dashboard-like.
- **Visible focus:** reader selects, search input, toolbar buttons, tabs,
  chapter navigation, verse numbers, and passage action buttons show a 3 px
  accent focus ring.
- **Translation switch position:** changing translation now records the
  selected or visible verse and returns the reader to it after the chapter
  reloads. The intended passage and selection are preserved.
- **Mobile selection reference:** the selected-passage reference remains
  visible on narrow screens in the action strip.
- **Theme contrast:** selection background, selection edge, verse numbers,
  tabs, and secondary import control have explicit dark-mode treatments.
- **Cache management:** bumped the shell asset version to
  `20261219readerux1`, added `reader.css` to the service worker precache list,
  and bumped the service worker cache version from `v58` to `v59`.

## Files changed

- `bhf_web/static/styles/reader.css` (new)
- `bhf_web/static/style.css`
- `bhf_web/static/htmx-lite.js`
- `bhf_web/static/sw.js`
- `bhf_web/templates/index.html`
- `tests/test_web_app.py` (asset version expectation)
- `docs/bible-reader/phase-1-refinement.md`
- `docs/README.md`

## Verification

- `node --check` for `htmx-lite.js` and `sw.js`: passed.
- `npm test`: 220 passed, 0 failed.
- `.venv/bin/python tools/validate.py framework/`: 94 modules valid.
- Focused web and reader tests: 4 passed for index asset links, reader
  script boundaries, and style assertions.
- Narrative Explorer UI config and Companion context tests: 31 passed,
  8 skipped.
- Broader targeted run: 153 passed, 63 skipped, 2 pre-existing failures in
  `tests/test_notes.py` that expect schema migrations through version 37
  while the database currently has versions 38 and 39. These failures are
  unrelated to this change.
- GUI Selenium/Chromium checks could not run: no Chrome/Chromium binary or
  remote WebDriver endpoint is available in this environment. The
  acceptance scenarios in the request still need a browser pass.

## Remaining limitations

- No before/after screenshots were captured in this environment.
- Paragraph and heading rendering cannot be refined further because the
  chapter API delivers verse text without paragraph or heading markers.
- The committed scripture text translations are rendered with the same
  measure; long-verse translations were checked only through CSS behavior,
  not visually.
- Returning from a chapter-level research path without a verse selection
  restores the chapter but not an exact scroll offset.
- Existing harnesses still use their own scroll restoration path for pressed
  slices; this change does not alter that contract.

## Recommended next UX phase

1. Run the requested acceptance matrix in Chromium at 320, 390, 768, and
   1440 px, in both themes, and save before/after captures.
2. Add a browser regression test for scroll-drag taps and translation switch
   position restoration.
3. Decide whether the chapter API should expose paragraph and heading
   markers so Scripture can use them without changing translation data.
4. Consider a small reader text-size control only if user testing shows a
   need; the current implementation avoids adding settings.
