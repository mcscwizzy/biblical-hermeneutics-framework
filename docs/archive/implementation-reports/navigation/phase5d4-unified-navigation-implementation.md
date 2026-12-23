# PLAISIO Phase 5D.4: Unified Navigation Implementation

## 1. Confirmed defects corrected

- Passage changes now clear visible passage discoveries before requesting new evidence. Editorial-preview requests are aborted and sequenced so a delayed response from A cannot replace a newer B or second A selection; retries leave the latest request in control.
- Back/Forward restoration now ignores stale asynchronous popstate work. Duplicate snapshots are not pushed, and reader selection identity includes translation, selected text, and the exact verse set. Scroll position and reader tab are restored with the passage.
- Naked Bible observation IDs and the explicit `editorial_preview` source survive history snapshots. Detail requests use the public endpoint by default and call the local draft endpoint only when the source is explicitly local and the runtime preview gate is enabled.
- The dock’s DOM order, keyboard order, and visual order now agree: Bible, My Study, Explore, More. Old hidden primary aliases were removed.
- Reader-facing labels now use Study Notes, Biblical Geography, Archaeology & Ancient History, and Biblical Narrative consistently in the affected navigation and destination views.

## 2. Navigation changes implemented

- Study Companion is grouped into Passage actions, Study Notes, and Dig Deeper. Note, Highlight, Save Passage, Compare Translations, and the full Tyndale Study Notes destination retain their existing action and persistence paths.
- Dig Deeper uses Narrative Explorer for Biblical Narrative, Archaeology & Ancient History, Biblical Geography, Divine Council & Cosmic Geography, Themes & Biblical Connections, and People, Events & Relationships. Explore lists working collections and tools, the Tyndale Study Notes destination, and the public Naked Bible catalogue. General Research and Hermeneutical Principles remain linked only in local editorial preview.
- Passage-linked Naked Bible drafts appear inside Dig Deeper, grouped by their recorded research domain. The complete local preview route retains the records’ draft status, episode, speaker, source locator, relationship labels, qualifications, and full observation detail.
- My Study exposes Recent passages through the existing reader history store and retains Notes, Highlights, Saved Studies, and HEAR notes.
- The four primary destinations retain the current desktop dock and mobile bottom dock/sheet behavior.

## 3. Before-and-after workflows

| Before | After |
| --- | --- |
| Select a verse, then move between separate action and research entry points. | Select a passage and use one Study Companion overview with Passage actions, Study Notes, and Dig Deeper. |
| Open Narrative Explorer, map, archaeology, people, and other destinations from differently named entry points. | Open the six supported research subjects from Dig Deeper; use Explore for the research collections and tools that already have working views. |
| Follow a Naked Bible draft from a separate local-preview feature. | See passage-linked drafts in Dig Deeper, then open the complete local draft list and each full observation detail. |
| Use Back/Forward across passage and resource changes with duplicate entries or stale asynchronous restores possible. | Navigate with deduplicated snapshots; the latest request wins and the selected tab, translation, verses, and reading position are restored. |
| Find recent reading context only beside the reader. | Open My Study → Recent passages using the same local history store. |

## 4. Existing systems reused

- `companion-history.js`, the existing study selection store, and reader navigation state handle passage/resource history and restoration.
- Narrative Explorer remains the passage-research engine. This phase does not add a second subject index, search service, or trail engine.
- My Study recent passages use the existing persistence layer; no journal store or note format was added.
- Naked Bible preview continues to use the explicitly gated local editorial-preview endpoints. Public detail continues to use the public observation endpoint.

## 5. Files modified

- Navigation and presentation: `bhf_web/templates/index.html`, `bhf_web/static/study-companion.js`, `bhf_web/static/resource-router.js`, `bhf_web/static/companion-history.js`, `bhf_web/static/htmx-lite.js`, and `bhf_web/static/narrative-explorer.js`.
- Styling and cache references: `bhf_web/static/styles/companion.css`, `bhf_web/static/styles/utilities.css`, `bhf_web/static/style.css`, `bhf_web/static/sw.js`.
- Regression coverage: changed tests under `tests/frontend/`, `tests/gui/`, `tests/test_web_app.py`, `tests/test_narrative_explorer_ui_config.py`, and `tests/test_web_ui_selenium.py`; added `tests/gui/ne11d1/test_phase5d4_unified_navigation.py`.
- Screenshots: six representative browser captures in `docs/navigation/phase5d4-screenshots/`.
- No CKL, Naked Bible archive, review decision, verification task, trail, source-reference, publication-eligibility, or public projection data was changed.

## 6. Screenshots and browser verification

Browser verification uses the repository’s Docker/Selenium stack with Chromium. The test matrix covers 320 px, 390 px, 768 px, and 1440 px in light and dark themes. The requested representative screenshots are:

- [Bible reader and primary navigation](phase5d4-screenshots/bible-reader-navigation.png)
- [Reorganized Study Companion](phase5d4-screenshots/study-companion.png)
- [Dig Deeper](phase5d4-screenshots/dig-deeper.png)
- [Naked Bible draft observation detail](phase5d4-screenshots/naked-bible-draft-observation.png)
- [My Study](phase5d4-screenshots/my-study.png)
- [Explore](phase5d4-screenshots/explore-research-library.png)

The representative screenshot workflow passed in Docker/Selenium. The responsive navigation matrix also passed at all four widths in both themes, including a tab-key focus sequence assertion for Bible, My Study, Explore, and More. Affected reader-first and mobile acceptance flows passed after updating their checks to follow the current research-library and archaeology navigation.

## 7. Actual test results

- Frontend regression suite: `npm test` passed all 21 test files, 0 failed.
- Targeted navigation, editorial-preview, public-projection, and runtime-gate checks: 50 passed, 1 skipped, 1 Starlette deprecation warning in 136.75 seconds. Public projection equality checks passed.
- Framework validation: 94 framework modules valid.
- Phase 5D.4 screenshot and reader-first browser suite: 11 passed in 207.65 seconds.
- Responsive navigation and focus-order matrix: 8 cases passed across 320, 390, 768, and 1440 px in light and dark themes.
- Existing ordered GUI gates: connectivity smoke passed (3 checks); ED5 mobile acceptance passed (5 cases). The targeted terminology-guide acceptance passed for all 3 configured cases.
- `git diff --check`: passed after the final test changes.
- The broader repository GUI suite was not completed: an earlier runner attempt exited with code 137 before producing a final report. No unavailable GUI case is counted as passing here.

## 8. Public projection and editorial isolation

The baseline archive contains 610 draft observations; its draft records contain 2,351 Scripture relationships. The draft research-trail source contains 20 draft trails, and the public podcast catalogue contains 479 entries. Public observation projection and catalogue equality checks pass. No public draft endpoint was added; the local endpoint is requested only when editorial preview is enabled. Production remains closed by the runtime gate. This phase adds no offline pack or service-worker route for unpublished observations and no AI/chatbot path.

The passage overview keeps its featured list at no more than three discoveries. The local draft browse action uses the existing uncapped passage-preview endpoint and reports the returned count. The cross-source passage projection is capped for canonical and archaeology records (100 and 8 respectively) and does not expose a completeness or pagination contract. This phase therefore does not label that combined projection complete or add a misleading cross-source “View all research” action.

## 9. Remaining architecture gaps

- The current cross-source passage projection cannot guarantee complete retrieval. Its capped canonical and archaeology projections do not expose continuation or completeness metadata.
- Language & Text and Research Trails remain future destinations until their metadata and working reader views support safe navigation. Draft trails remain contextual metadata in local observation details.
- The existing public catalogue is a catalogue of episodes; catalogue presence is not evidence that an episode has an approved passage observation.
- The first local canonical collection request took about 41 seconds in the Docker browser run while Narrative Explorer loaded its data. The loading state remained visible; first-load latency remains a follow-up performance concern.

## 10. Specific requirements for Phase 5D.5

1. Define a single passage-research projection contract over the existing source adapters. Include per-source status, total/returned counts, stable pagination or continuation tokens, and an explicit completeness signal.
2. Preserve direct versus related passage relationships and never infer missing Scripture links. Keep general historical context separate from direct passage evidence.
3. Include public records only when they pass their existing publication gates. Include drafts only in the explicit local editorial-preview projection and keep that projection unavailable in production, service-worker caches, and offline packs.
4. Add “View all research linked to [selected passage]” only when its target can retrieve and disclose the complete cross-source result set. Preserve a separately scoped complete browse action for local drafts.
5. Reuse Narrative Explorer, companion history, and current source adapters. Do not introduce a parallel research system or alter curated research data.
6. Add deterministic pagination/completeness tests, public projection equality checks, editorial isolation tests, and Back/Forward restoration coverage before presenting the result set as complete.
