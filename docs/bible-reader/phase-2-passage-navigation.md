# Bible Reader UX Phase 2 — Passage navigation

Branch: `passage-navigation-ux`

## Scope

This phase improves direct passage navigation, mobile chapter and book access,
recent passages, and saved reading-position restoration. It reuses the existing
reader toolbar, search form, native selects, local persistence, reader tabs,
and Study Companion selection contracts. No CKL, curation, or personal study
data formats changed.

## Navigation behavior

- **Direct references:** the existing Scripture search field detects passage
  references and navigates directly instead of running a text search. It
  supports canonical names, common abbreviations (`Jn`, `Isa`, `1 Cor`, `Ps`),
  numbered books, chapter-only references, and single-chapter verse ranges
  (`Isaiah 6:1-8`). Book aliases are normalized to canonical names from
  `reader-navigation.js`.
- **Validation:** books, chapters, and verse ranges are checked against the
  installed reader book metadata and loaded chapter verses. Unsupported
  cross-chapter or chapter ranges are rejected with feedback; they are never
  truncated. Invalid references keep the current passage visible and show the
  error in the existing search status area.
- **Mobile controls:** the existing Book select now groups the Old and New
  Testaments with native `<optgroup>` elements. The Chapter select keeps its
  native accessible control and gains previous/next chapter buttons beside
  it. The footer chapter buttons remain.
- **Recent passages:** successful intentional navigation records a small,
  deduplicated list in `localStorage` under `bhf-recent-passages` and mirrors it
  to IndexedDB metadata `recent-passages` using the existing offline store. The
  list stays separate from saved passages and notes and renders as a quiet row
  below the reader tabs.
- **Continue reading:** saved reader tabs, translation, and reading position
  restore on reopen. `verseOffset` now persists with each tab so restoration
  keeps the recorded reading position more closely. No extra dashboard or
  continue-reading layer was added because restoration already happens
  automatically.

## Offline and cache changes

`reader-navigation.js` is precached by the service worker and included in the
core offline pack. Asset query versions move to `20261219passagenav1` and the
service-worker cache version moves to `v63`.
