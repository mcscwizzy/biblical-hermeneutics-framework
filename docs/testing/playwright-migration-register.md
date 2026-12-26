# Selenium-to-Playwright migration register

Date: 2026-12-25

Branch: `test/playwright-gui-migration` (targets `preview`)

This register maps every retired Selenium GUI test to its Playwright Chromium
replacement. It records the audit classification, coverage parity, and
retirement conditions. No CKL research data, scholarly content, branch
protection, or release requirement was changed.

## Audit summary

Reviewed failed GitHub Actions runs for PRs #119, #122, and #123, the
`feature/mobile-reader-refinement` GUI runs, and the
[test failure register](test-failure-register.md).

| Failed test | CI evidence | Classification | Resolution |
| --- | --- | --- | --- |
| `tests/gui/ne11d1/test_phase5d4_unified_navigation.py::test_phase5d4_representative_navigation_screens` | GUI workflow runs 51821749066, 51825805922, and 51848659366 on `feature/mobile-reader-refinement` | Genuine mobile reader toolbar regression on PR #122 (toolbar translated off-screen after desktop-to-mobile viewport change) plus test synchronization sensitivity | Application fix commit `8ca198be` re-anchors the scroll toolbar on viewport changes; migrated journey validates both `preview` and PR #122 |
| `tests/gui/test_study_companion.py::test_mobile_maps_explorer_opens_visible_map_workspace` | Full Release Regression run 51815018124 | Test synchronization defect: peek sheet transition covered the Explore dock button | Explicit animation-idle wait plus Playwright actionability; application behavior was correct |
| `tests/gui/ne11d1/test_ne11d3_journeys.py::test_narrative_explorer_discovery_and_focused_category_history` | Full Release Regression run 51730592146 | Test synchronization defect: asynchronous overview content shifted the Dig Deeper card before the click | Explicit overview-settled state wait before clicking Dig Deeper; PR #119 also fixed a defensive stale router view |
| `tests/gui/ne11d1/test_ui07_reader_first.py::test_enabled_narrative_hub_keeps_context_summaries_and_reader_state` | Full Release Regression run 51730592146 | Test synchronization defect: mobile breakpoint transition had not reached `full` and finished animating | Explicit history, state, and animation waits; Playwright actionability checks |
| `tests/gui/ne11d1/test_ed1c_additional_records.py::test_kephale_record_is_discoverable_through_canonical_research_navigation` (mobile parameterization) | GUI workflow run 51860332566 on PR #124 | Test synchronization defect: stale element reference at line 106 because the canonical browser re-rendered the result card after the detail request replaced the retained Selenium element | Locator-based Playwright assertions re-resolve the result card after each render; both desktop and mobile parameterizations migrated |

Other audited failures (not in this migration scope):

- `tests/gui/phase6f/test_phase6f_research_discovery.py::test_explore_passage_research_updates_for_chapter_verse_and_noncontiguous_selection[mobile]` (run 51717478198) — later fixed separately; no timing register entry.
- `tests/gui/test_study_companion.py::test_translation_comparison_mobile_layout_back_navigation_and_focus` (run 51821749066) — not in the approved candidate list.
- `tests/webkit/test_safari_research_visibility.py::test_webkit_existing_pwa_upgrade_preserves_api_cache_and_personal_data` (run 51821749066) — service-worker cache version drift, corrected by the v79 cache refresh; WebKit coverage preserved.

## Retired Selenium tests and Playwright replacements

| Retired Selenium test | Playwright Chromium replacement | Parity and retirement notes |
| --- | --- | --- |
| `tests/gui/ne11d1/test_phase5d4_unified_navigation.py::test_phase5d4_representative_navigation_screens` | `tests/playwright/test_phase5d4_unified_navigation.py::test_phase5d4_representative_navigation_screens` | Preserves desktop 1440×1100 and mobile 390×844 viewports, light/dark themes, Bible → My Study → Explore → Bible journey, verse selection, peek/study sheet states, Dig Deeper narrative explorer readiness, all six screenshots (`bible-reader-navigation.png`, `my-study.png`, `explore-research-library.png`, `study-companion.png`, `dig-deeper.png`, `naked-bible-draft-observation.png`), and local editorial draft browse/detail text. Uses an isolated local editorial preview fixture; preview remains disabled in public fixtures and fails closed outside local environments. |
| `tests/gui/test_study_companion.py::test_mobile_maps_explorer_opens_visible_map_workspace` | `tests/playwright/test_study_companion.py::test_mobile_maps_explorer_opens_visible_map_workspace` | Preserves 390×844 viewport, verse selection/peek state, animation-idle dock wait, Explore mode/study state, Research Library load and `aria-busy=false`, Biblical Geography collection navigation to the maps workspace, `data-companion-state=full`, and closed-state assertion. |
| `tests/gui/ne11d1/test_ne11d3_journeys.py::test_narrative_explorer_discovery_and_focused_category_history` | `tests/playwright/test_ne11d3_journeys.py::test_narrative_explorer_discovery_and_focused_category_history` | Preserves 1440×1400 and 390×844 viewports, Genesis 1 selection, companion context/trails/editorial-preview settle wait, six category cards, absence of overview items and "Current passage" text, header `aria-label`, Follow a Connection text, focused category history forward navigation, return-to-passage reference, overflow check, and all three screenshots (`ui03-discovery-desktop.png`, `ui03-connections-desktop.png`, `ui03-discovery-mobile.png`). |
| `tests/gui/ne11d1/test_ui07_reader_first.py::test_enabled_narrative_hub_keeps_context_summaries_and_reader_state` | `tests/playwright/test_ui07_reader_first.py::test_enabled_narrative_hub_keeps_context_summaries_and_reader_state` | Preserves the full Jonah 1:17 companion journey, mocked companion-context assertions, five context topic buttons, historical lead metadata, qualification/caution text exclusions, projection/context request counts, selection history back/forward checks, all six categories, follow-connection route to Matthew 12:40 and return, canonical search, mobile 390×844 full-sheet state and animation wait, contrast ratios ≥ 4.5, overflow checks, and the optional `BHF_UI07_CAPTURE_SCREENSHOTS=1` screenshot captures (`after-overview-desktop.png`, `after-understand-passage-desktop.png`, `after-overview-mobile-390.png`, `after-understand-passage-mobile-390.png`). |
| `tests/gui/ne11d1/test_ed1c_additional_records.py::test_kephale_record_is_discoverable_through_canonical_research_navigation` (desktop `1440×1200` and mobile `390×844` parameterizations) | `tests/playwright/test_ed1c_additional_records.py::test_kephale_record_is_discoverable_through_canonical_research_navigation` | Preserves both parameterizations, 1 Corinthians 11:3 selection, peek-to-study expansion, Narrative Explorer open with fetch diagnostics, absence of `button[data-narrative-focus-id="item:ckl:1-corinthians#claim:1cor-kephale"]` in the overview, back-to-overview navigation, Canonical Knowledge search for “Kephale”, `1-corinthians` result and detail open, CKL API assertions for `1cor-kephale` (type, claim text, anchor, certainty, dispute status, source IDs `bdag`/`thiselton-1cor`), source-card title parity, viewport/overflow/detail bounds checks, the `ED1C_READER_ACCEPTANCE_<label>` report line, and all four screenshots (`ed1c-kephale-desktop-overview.png`, `ed1c-kephale-desktop-canonical-detail.png`, `ed1c-kephale-mobile-overview.png`, `ed1c-kephale-mobile-canonical-detail.png`). Result cards are addressed with locators instead of retained element references, so the post-detail re-render cannot cause a stale element failure. |

## Remaining Selenium coverage

The remaining tests in the source modules stay in Selenium:

- `tests/gui/ne11d1/test_phase5d4_unified_navigation.py::test_phase5d4_primary_navigation_order_and_targets` (8 parametrized viewport/theme cases).
- The rest of `tests/gui/test_study_companion.py`.
- The rest of `tests/gui/ne11d1/test_ne11d3_journeys.py`.
- `tests/gui/ne11d1/test_ui07_reader_first.py` had no other tests and was removed after its single case was retired; no other test module imported it.
- `tests/gui/ne11d1/test_ed1c_additional_records.py` had no other tests and was removed after its single case (both parameterizations) was retired; no other test module imported it.

## Verification

Verification environment: macOS workspace virtual environment (Python 3.13.15,
pytest 9.2.0, Playwright 1.66.1 Chromium, Selenium 4.55 with local headless
Chrome). CI runs Python 3.11 on Ubuntu. The workflow contract tests and the
Playwright/WebKit suites ran locally on branch `test/playwright-gui-migration`
(`preview` baseline `b121bf15`).

| Check | Result |
| --- | --- |
| Playwright Chromium migration gate (`python -m pytest -q tests/playwright`) | **4 passed** in each of **5 consecutive runs**: 27.25 s, 27.43 s, 27.55 s, 26.99 s, 26.54 s; JUnit test time 26.45–27.40 s |
| Per-test Playwright times across the 5 runs | `test_narrative_explorer_discovery_and_focused_category_history` 6.16–6.90 s; `test_phase5d4_representative_navigation_screens` 6.05–6.35 s; `test_mobile_maps_explorer_opens_visible_map_workspace` 5.93–6.06 s; `test_enabled_narrative_hub_keeps_context_summaries_and_reader_state` 8.16–8.71 s |
| Preview vs PR #122 representative journey | Playwright `test_phase5d4_representative_navigation_screens` passed on `preview`-based branch and on PR #122 worktree at `8ca198be`; all four Playwright tests passed on PR #122 (`4 passed` in 29.71 s with cold CKL cache) |
| WebKit Safari/PWA acceptance (`python -m pytest -q tests/webkit`) | **7 passed** in 33.78 s; shared server fixture refactor preserved coverage |
| Combined browser gates (`python -m pytest -q tests/playwright tests/webkit`) | **11 passed** in 58.52 s |
| Remaining Selenium GUI suite (`python -m pytest -q tests/gui -m "not slow"`) | **260 passed** in 1248.77 s (20:48) locally; migrated cases absent from collection |
| Workflow contract tests (`tests/test_gui_ci_gate.py`, `tests/test_release_management_workflows.py`, `tests/test_full_release_regression_workflow.py`) | **16 passed** in 0.40 s |
| Failure diagnostics check (intentional failing scratch test; removed after check) | Screenshot, browser trace ZIP, and diagnostics log with console/network sections written to `BHF_GUI_ARTIFACTS_DIR` |

### Follow-up verification: ED-1C Kephale research navigation

The ED-1C case was migrated after PR #124 failed in GUI workflow run
51860332566 on the mobile parameterization. Both parameterizations pass in the
Playwright suite:

| Check | Result |
| --- | --- |
| ED-1C Playwright test, five consecutive runs (`tests/playwright/test_ed1c_additional_records.py`) | **2 passed** in each run: 11.87 s, 10.43 s, 10.11 s, 10.48 s, 10.69 s |
| Screenshot captures across the five runs | All four screenshots written in every run: `ed1c-kephale-desktop-overview.png`, `ed1c-kephale-desktop-canonical-detail.png`, `ed1c-kephale-mobile-overview.png`, `ed1c-kephale-mobile-canonical-detail.png` |
| Full Playwright Chromium suite (`python -m pytest -q tests/playwright`) | **6 passed** in 37.95 s |
| Workflow contract tests (`tests/test_gui_ci_gate.py`, `tests/test_release_management_workflows.py`) | **12 passed** in 0.32 s |

The migration changed no workflow, branch protection, release gate, or CKL
research data. `tests/gui/ne11d1/test_ed1c_additional_records.py` had no other
tests and was removed; no other module imported it.

### Follow-up verification: GUI workflow dependency order

GUI workflow run 51867548317 passed all 258 Selenium tests, then failed in
`Install Playwright Chromium test dependencies` on the host runner. The
`gui-tests` container runs as root on the bind-mounted repository and installed
`requirements-gui.txt` (`-e .[dev,gui]`). That created
`biblical_hermeneutics_framework.egg-info` as `root:root` with mode `755`
(files mode `644`). The host runner could not update the directory timestamp,
so `pip install -r tools/requirements.txt` failed with
`Cannot update time stamp of directory 'biblical_hermeneutics_framework.egg-info'`.

The Playwright Chromium dependency installation, browser installation, and
migration tests now run before `Start app and Selenium services`, so the host
editable installation completes before the root container touches the bind
mount. The workflow contract test asserts that order. No permission changes
were made, and the mandatory `gui` check, failure artifacts, WebKit job, and
release gate are preserved.

### Before-and-after execution times

| Measurement | Before | After |
| --- | --- | --- |
| Four migrated cases, combined test time | 57.39 s in CI run 51848659366 (`test_phase5d4...` 24.91 s including its failing timeout, `test_ne11d3...` 7.66 s, `test_ui07...` 15.05 s, `test_mobile_maps...` 9.77 s) | 26.45–27.40 s per full Playwright run for all four cases |
| Full non-slow GUI suite | 274 collected tests in CI run 51848659366, 1860.62 s with 1 failure | 260 remaining Selenium tests passed in 1248.77 s locally plus 4 Playwright tests in ~27 s in the mandatory `gui` job |

The before CI run used the PR #122 feature branch and remote Selenium Chrome in
Docker; after timings use local headless Chromium and a different branch. The
comparison is directional, not a controlled benchmark of identical hosts. The
after timings use a warm prepared CKL test cache; a cold cache added about 22 s
on the first run in the PR #122 worktree.

### Migrated test count and assertion parity

- **Retired Selenium cases:** 5 test functions (the ED-1C case keeps both its
  desktop and mobile parameterizations in the Playwright replacement).
- **Playwright replacements:** 5, one-for-one, with the full assertion and
  journey parity listed in the table above.
- **Playwright Chromium tests added:** 5 test functions (6 collected cases
  including the desktop and mobile ED-1C parameterizations; no extra duplicate
  Selenium coverage remains).
- **New workflow coverage:** mandatory `gui` job installs Playwright Chromium
  and runs `tests/playwright` before the Selenium Docker stack starts. It
  writes `tests/gui/artifacts/playwright/junit.xml` and uploads failure
  artifacts through the existing `tests/gui/artifacts` upload path. Required
  check names, WebKit job, remaining Selenium coverage, and the fail-closed
  Production release gate are unchanged.

### Remaining known unstable tests and limits

- `tests/gui/test_study_companion.py::test_translation_comparison_mobile_layout_back_navigation_and_focus`
  failed in run 51821749066 and was not in the approved migration candidate
  list. It remains Selenium coverage and is a candidate for a later documented
  migration if instability recurs.
- `tests/gui/phase6f/test_phase6f_research_discovery.py::test_explore_passage_research_updates_for_chapter_verse_and_noncontiguous_selection[mobile]`
  failed in run 51717478198 and remains outside this migration scope.
- PR #122 exposed a genuine mobile reader toolbar regression after a
  desktop-to-mobile viewport change. Its application fix is kept separately on
  the PR #122 branch (`8ca198be`); this migration branch has no application code
  changes.
- Not run locally: the Docker Compose Selenium container stack, the full
  `tests/test_web_ui_selenium.py` and `tests/test_ne6_geography_selenium.py`
  Firefox/Chrome full-regression modules, and the full master release
  regression. CI must verify the mandatory browser workflows and the
  fail-closed Production release gate after review.
- The Playwright Chromium suite requires the optional `playwright` dependency
  and `python -m playwright install --with-deps chromium`; the WebKit job keeps
  its existing WebKit installation path.

### Retirement decision

The five Selenium cases are retired because each replacement preserves its
assertions, journeys, viewports, and screenshots; each passed five consecutive
CI-equivalent runs (the ED-1C desktop and mobile cases passed five consecutive
local runs of 10.1–11.9 s each); the representative journey passed against both
`preview` and PR #122; WebKit acceptance and workflow contract tests passed;
and the remaining Selenium GUI suite passed locally. Merge and deployment
remain for owner review and approval.
