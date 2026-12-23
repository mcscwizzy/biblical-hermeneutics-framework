# PLAISIO Phase 5D.7B Final Release Verification

Date: 2026-12-22  
Branch: `plaisio-phase5-release-candidate`  
Verified candidate commit: `13f1c91f` (`test: reconcile Phase 5D.7A regression failures`)

This report closes the deferred final verification from the Phase 5D.7 and
5D.7A reconciliation. It records the environment, candidate audit, test-only
corrections, complete verification results, remaining limitations, and the
release readiness verdict. No feature, UI redesign, scholarly curation,
publication eligibility, merge, deployment, or Vercel publish was performed.

## 1. Environment and test configuration

| Item | Value |
| --- | --- |
| Host | Apple M2 arm64, macOS 27.2.1 (Darwin 27.2.1), 8 CPU, 16 GiB RAM, 22 GiB free disk |
| Project Python | `.venv` Python 3.13.15; pytest 9.2.0, pytest-xdist 3.9.0, Selenium 4.55.0 |
| Wheel smoke Python | system Python 3.14.7 in a fresh temporary virtual environment |
| Frontend | Node v26.8.2 |
| Browsers | Local headless Google Chrome 159.0.8154.113; Mozilla Firefox 162.0.2 with geckodriver 0.37.1 |
| Docker | Docker 28.3.2, Docker Compose v2.39.1-desktop.1 |
| Local ignored data | `.bhf/ckl.sqlite` (687 objects, 127,057,920 bytes, fingerprint `49a56467d3b935478be6dd585a48145726f3e0fd1051ec10f6f7a49b28438264`) and `.bhf-data/study.sqlite`; neither is tracked |

Browser tests were run sequentially. The parallel non-GUI regression excluded
`tests/gui`, `tests/test_web_ui_selenium.py`, and
`tests/test_ne6_geography_selenium.py`; the two Firefox modules were run
separately in full. Raw evidence logs were kept locally under the ignored
`logs/` directory and are not part of the commit. GUI screenshots regenerated
by browser runs under `docs/ui-modernization/ui07a/screenshots/` were restored
or removed before committing.

## 2. Candidate commit audit (`13f1c91f`)

The release candidate contains the Phase 5D.7 and 5D.7A test modernization and
two application corrections:

- `bhf_agent/ckl.py`: explicit `"book of <Book>"` reference resolution.
- `bhf_web/static/styles/companion.css`: Dig Deeper card contrast specificity.

No `framework/` module, CKL object, schema, manifest, curation, NE-9C decision,
NE-10 passage bridge, or Naked Bible research record was changed. The remaining
candidate diff is test fixtures, test flows, and documentation. Test assertions
were audited for weakened checks; the corrections in section 3 restore missing
coverage or update only obsolete UI selectors and cross-platform driver
discovery.

## 3. Test-only corrections applied during final verification

### 3.1 Assertion-strength and portability corrections

- `tests/canonical_library/test_content_quality_expansion.py`: restored the
  full-library applicability check. Every enabled context dimension without
  authored text is now detected across the library; the explicit
  `known_applicability_gaps` set records the 20 known open pairs across 17
  objects. No CKL content was edited.
- `tests/canonical_library/test_geography_candidates.py`: renamed the frozen
  snapshot test to `test_original_pilot_snapshot_payload_hashes_match_frozen_artifact`
  and documented that it guards the frozen pilot snapshot, not current builder
  output (current builder normalizes source support keys).
- `tests/test_web_ui_selenium.py`: restored the two Genesis 6 `inspect_record`
  checks for scholarly interpretation (`g2-doedens-sons-god`) and Second Temple
  reception (`g2-1-enoch-6`) in the reader-safe categories.
- `tests/test_ne6_geography_selenium.py`: added cross-platform geckodriver
  discovery (`BHF_GECKODRIVER`, `PATH`, legacy Linux cache), updated the skip
  condition, and added a hit-test wait before the mobile peek click.

### 3.2 GUI isolation, selector currency, and click-readiness corrections

All changes are in test code; no application code was changed.

- `tests/gui/conftest.py`: added autouse fixture
  `restore_reader_default_translation` to restore the reader default
  translation after each test. A translation-switch test had leaked ASV into
  later reader visual tests and caused the 390 px light/dark failures.
- `tests/gui/ne11d1/test_ed5_mobile_acceptance.py`: wait for the mobile peek
  target hit-test before clicking.
- `tests/gui/phase5d6/test_research_trails.py`: wait for sheet animations,
  scroll the Research Trails collection control into view, and verify its hit
  test before clicking.
- `tests/gui/test_unified_research_library.py`: same readiness checks for the
  peek control and `[data-companion-view-all-research]`.
- `tests/gui/ne11d1/test_ui07_reader_first.py`: replaced a stale element wait
  after history navigation with document/JavaScript waits for `aria-pressed`
  and the `[data-context-topic-panel]` text.
- `tests/gui/test_pwa_offline.py`: updated the offline Explore assertion from
  the retired `[data-companion-resource="canonical"]` / summary-card flow to the
  current `[data-companion-explore-catalogue]`, "Research library", and subject
  cards; offline reader search, context, sync, and settings checks remain.
- `tests/gui/pages/base.py`: hardened the shared click helper to wait for
  viewport visibility, animated ancestor completion, hit-testing, and
  scroll/layout stability across animation frames before a native click. This
  closes missed-click races after smooth scrolling (Bible section focus) and
  mobile sheet/overview restoration.
- `tests/gui/test_naked_bible_catalog.py`: routed Explore and catalogue controls
  through the shared click helper, added a catalogue-link hit-test wait, and
  made the return theme check deterministic. The test now asserts the saved
  theme survives in local storage and reloads explicitly to check the
  deterministic light boot under `BHFTestMode` (the catalogue page itself still
  honours the requested theme).
- `tests/gui/test_study_companion.py` (`test_explore_canonical_entity_detail_stays_native`),
  `tests/gui/test_maps.py`, `tests/gui/test_pwa_offline.py`, and
  `tests/gui/test_ui07_reader_first.py`: routed Explore catalogue clicks through
  the shared click helper to avoid the same moving-sheet missed-click race.
- `tests/gui/ne11d1/test_ne11d3_journeys.py` and
  `tests/gui/ne11d1/test_real_ckl_handoff.py`: wait for the narrative trail
  history snapshot before invoking browser back/forward, so a follow action's
  asynchronous history push cannot race the navigation test.
- `tests/gui/ne11d1/test_ui07a_contrast_polish.py`: wait two animation frames
  and for companion sheet animations to settle after each viewport change before
  opening or measuring the responsive companion; this prevents the breakpoint
  transition from racing the peek-to-study click and layout measurements.

## 4. Verification results

### 4.1 Integrity, frontend, packaging, and runtime checks

| Check | Command / scope | Result |
| --- | --- | --- |
| Frontend | `node --test tests/frontend/*.test.js` | **276 passed, 0 failed, 0 skipped**; 656 ms |
| Framework validation | `.venv/bin/python tools/validate.py framework/` | **OK — 94 module(s) valid** |
| Full non-GUI parallel regression | `.venv/bin/python -m pytest -q -n 6 --dist loadfile --ignore=tests/gui --ignore=tests/test_web_ui_selenium.py --ignore=tests/test_ne6_geography_selenium.py` | **2,835 passed, 0 failed, 65 skipped, 6,024 subtests passed**; 1,608.74 s (26:48); real 26:51 |
| Firefox web UI module | `.venv/bin/python -m pytest -q tests/test_web_ui_selenium.py` | **14 passed, 1 skipped**; 194.93 s (3:15); real 3:22 |
| NE-6 geography Firefox module | `.venv/bin/python -m pytest -q tests/test_ne6_geography_selenium.py` | **11 passed**; 102.84 s (1:42); real 1:47 |
| CKL validation | `.venv/bin/python tools/ckl_validate.py --root framework/canonical_library --json` | exit 0 |
| CKL SQLite verification | `.venv/bin/python -m framework.canonical_library verify-db --database .bhf/ckl.sqlite` | exit 0; schema 4 / retrieval 3; **687 objects**, 2,329 claims, 5,348 sources, 1,408 evidence; 127,057,920 bytes; fingerprint `49a56467d3b935478be6dd585a48145726f3e0fd1051ec10f6f7a49b28438264` |
| NE-9C / NE-10 compatibility | `python tools/validate_ne9c_current_compatibility.py` | exit 0; `validation_status: passed`, `read_only: true`; 44 verified bridges, 3,925 reviewed relationships, 1,895 held, 408 curated, 1,622 excluded; protected artifact hashes recorded and protected inputs untouched in the working tree |
| Naked Bible validation / report | `python tools/naked_bible_research.py validate` and `report` | both exit 0; 479 unique episodes, 610 draft observations, 2,351 draft/pending relationships, **0 approved / publication-eligible observations**, 0 unverified or missing publication citations |
| Naked Bible public projection | `export-public` output compared with `bhf_web/data/naked_bible_public.json` | byte-identical (`cmp` exit 0); 242,440 bytes; 479 episodes, 0 public observations |
| Package build | `.venv/bin/python -m build --no-isolation` | exit 0; 15.65 s; wheel 46 MB, sdist 45 MB; content gate `wheel_entries=1068 sdist_entries=1281 missing=0 retired=0` |
| Installed-wheel smoke | fresh Python 3.14.7 temporary environment, install final wheel, CLI JSON, Vercel app import, commentary help, CKL load | exit 0; 687 objects, manifest 687, fingerprint `49a56467d3b9…`; `app-ok`, `commentary-help-ok` |
| Docker Compose configuration | `docker compose -f docker-compose.yml -f docker-compose.selenium.yml config --quiet` | exit 0 |
| Docker image build | `docker build --progress=plain -t bhf-plaisio-phase5d7b:local .` | exit 0; image 1.41 GB; build included CKL verification and Tyndale/lexical assets |
| Docker runtime smoke | temporary container on localhost:18080 with temporary data volume | `/api/health` HTTP 200 `{"status":"ok","service":"bhf-web"}`; `/`, `/offline`, `/api/commentary/diagnostics`, `/api/research/naked-bible`, `/api/maps/catalog` all HTTP 200; Tyndale diagnostics healthy (17,478 entries/anchors, 1 source, valid integrity); container and volume removed |

Combined non-GUI result: **2,860 passed, 66 skipped, 0 failed, 6,024 subtests
passed** (2,835 + 14 + 11 passed; 65 + 1 skipped). The split browser modules ran
sequentially after the parallel regression.

### 4.2 GUI gates and full GUI suite

| Check | Command / scope | Result |
| --- | --- | --- |
| Connectivity smoke | `.venv/bin/python -m pytest -q -s tests/gui/ne11d1/test_connectivity_smoke.py` (local Chrome, no remote URL env) | **3 passed**; 6.10 s; real 7.13 s |
| ED-5 mobile acceptance | `.venv/bin/python -m pytest -q -s tests/gui/ne11d1/test_ed5_mobile_acceptance.py` | **5 passed**; 34.82 s; real 35.55 s |
| Full non-slow GUI suite first attempt | `.venv/bin/python -m pytest -q tests/gui -m "not slow"` | **19 failed, 233 passed** in 1,099.67 s (18:19); failures corrected as described below |
| Targeted GUI retest of affected modules | 66 tests across the previously failing and edited GUI modules | **65 passed, 1 failed**; remaining UI-07 wait fixed; single UI-07 rerun **1 passed** in 14.83 s |
| Final GUI suite attempt 1 | `.venv/bin/python -m pytest -q tests/gui -m "not slow"` | **3 failed, 249 passed** in 1,229.76 s (20:29); missed-click races in two workspace-panel tests and responsive-actions test; shared click helper hardened |
| Targeted click-helper retest | `tests/gui/test_workspace_panels.py` + `tests/gui/ne11d1/test_ne11d5_responsive_actions.py` | **7 passed**; 47.44 s |
| Targeted gate retest | connectivity smoke + ED-5 mobile acceptance | **8 passed**; 37.21 s |
| Final GUI suite attempt 2 | `.venv/bin/python -m pytest -q tests/gui -m "not slow"` | **2 failed, 250 passed** in 1,145.54 s (19:05); Naked Bible catalogue theme bfcache/reload race and Explore entity missed click; test-only fixes applied |
| Targeted retest after attempt 2 fixes | Naked Bible catalogue (4), Explore entity, maps browse, PWA offline, reader-first module | **11 passed**; 74.10 s |
| Final GUI suite attempt 3 | `.venv/bin/python -m pytest -q tests/gui -m "not slow"` | **1 failed, 251 passed** in 1,225.47 s (20:25); narrative history-push race in one journey test; history-state waits added |
| Targeted retest after attempt 3 fix | `tests/gui/ne11d1/test_ne11d3_journeys.py` + `tests/gui/ne11d1/test_real_ckl_handoff.py` | **9 passed**; 64.16 s |
| Final GUI suite attempt 4 | `.venv/bin/python -m pytest -q tests/gui -m "not slow"` | **1 failed, 251 passed** in 1,222.00 s (20:22); UI-07A viewport-transition race; frame/animation settle wait added |
| Targeted retest after attempt 4 fix | `tests/gui/ne11d1/test_ui07a_contrast_polish.py` | **2 passed**; 31.63 s |
| Final GUI suite attempt 5 | `.venv/bin/python -m pytest -q tests/gui -m "not slow"` | **252 passed, 0 failed, 0 skipped** in 1,140.99 s (19:00); real 19:02 |

### 4.3 Failure dispositions

The first full GUI run had 19 failures, all resolved by test-only changes:

- **15 mobile click-readiness failures** in ED-5 mobile acceptance,
  research-trails, and unified-research-library flows: sheet animations and
  dock/peek overlap caused native clicks to land before the control was the
  hit target. Fixed by animation and hit-test waits.
- **2 reader visual failures at 390 px (light/dark)**: caused by default
  translation state leaking from an earlier translation test. Fixed by the
  per-test translation restore fixture; no CSS or CKL change.
- **1 UI-07 history navigation failure**: stale element lookup and delayed
  context panel update after forward navigation. Fixed with JavaScript waits
  and a text wait.
- **1 outdated offline Explore assertion**: updated to the current Explore
  catalogue and subject-card UI.

The subsequent full GUI attempt exposed 3 missed-click timing failures
(2 workspace-panel navigation tests, 1 responsive-actions test). The shared
`BasePage.click` readiness gate was hardened to wait for scroll/layout
stability before clicking. Targeted retests passed.

Final GUI attempt 2 then exposed 2 further test-only failures:

- **Naked Bible catalogue theme (dark, desktop):** the test set the theme
  directly, then depended on browser back-forward cache to keep it after
  returning from the separate catalogue page. In test mode the reader shell
  intentionally boots light on a full reload. The test now checks local-storage
  retention and explicitly reloads to assert the deterministic test-mode boot,
  while still checking the requested theme on the initial reader and catalogue
  pages.
- **Explore canonical entity detail:** raw Selenium clicks missed the moving
  mobile sheet and catalogue control. The test now uses the shared click helper.

Final GUI attempt 3 exposed 1 further test-only failure:

- **Acts 2 to Psalm 110 journey history:** the test called browser back as soon
  as the reader selection changed to Psalm 110, before the asynchronous
  narrative trail snapshot was pushed to history. Forward then restored the
  earlier overview state. The test and the shared handoff helper now wait for
  the active passage node in the history snapshot before using back/forward.

Final GUI attempt 4 exposed 1 further test-only failure:

- **UI-07A responsive card layout:** after resizing to 768 px, the test checked
  the peek control before the asynchronous breakpoint transition had applied,
  skipped the expansion, and then timed out waiting for hidden overview cards
  to gain width. A frame/animation settle wait now runs after each viewport
  change and after opening the responsive companion.

Targeted retests passed. Final GUI suite attempt 5 completed with **252 passed,
0 failed, 0 skipped in 1,140.99 s (19:00)**.

## 5. Linux-versus-macOS comparison

The Linux figures are the earlier Phase 5D.7 / 5D.7A baselines on a 4 vCPU,
7.8 GiB host (Python 3.12.3, Node 24.18.0, remote Chrome 155.0.8059.79). The
macOS figures are this final verification on an 8 CPU, 16 GiB Apple M2 with
local Chrome 159. Differences are not a controlled benchmark: the test tree,
fixes, Python versions, browser versions, worker counts, and local-versus-remote
browser transport differ.

| Check | Linux baseline (Phase 5D.7 / 5D.7A) | macOS final (Phase 5D.7B) |
| --- | --- | --- |
| Frontend | 276 passed, 0 failed; 3.09 s | 276 passed, 0 failed; 0.66 s |
| Full non-GUI | 2,812 passed, 36 test failures + 22 failing subtests, 77 skipped, 5,988 subtests; 1,798.63 s. After NE-6 test modernization: 2,853 passed, 7 failed (all NE-6), 66 skipped, 6,024 subtests; 1,848.74 s | 2,835 passed, 0 failed, 65 skipped, 6,024 subtests; 1,608.74 s (parallel split excludes 2 browser modules) |
| Firefox web UI module | 14 passed, 1 skipped; 298.73 s | 14 passed, 1 skipped; 194.93 s |
| NE-6 Firefox module | 11 passed; 238.53 s | 11 passed; 102.84 s |
| Connectivity smoke gate | 3 passed; 5.04 s | 3 passed; 6.10 s |
| ED-5 mobile gate | 5 passed; 119.57 s | 5 passed; 34.82 s |
| Full non-slow GUI suite | 252 collected: 224 passed, 23 failed, 5 skipped; 3,436.82 s (57:16), remote Chrome | 252 collected: **252 passed, 0 failed, 0 skipped**; 1,140.99 s (19:00), local Chrome |
| Packaging | wheel ~47 MB, sdist ~46 MB; content gate 1,068 / 1,281 entries | wheel 46 MB, sdist 45 MB; content gate 1,068 / 1,281 entries, missing 0, retired 0 |
| Docker runtime | Image rebuild not run (3.8 GiB free disk); Compose config passed | Image built (1.41 GB), runtime smoke passed on listed endpoints; Compose config passed |
| CKL / research integrity | 687 objects, fingerprint `49a56467…38264`; NE-9C/NE-10 compatibility passed; Naked Bible 0 publication-eligible observations | Same 687 objects and fingerprint; all integrity commands passed; Naked Bible export byte-identical |

The non-GUI totals agree on scope: 2,926 non-GUI tests collected on Linux before
the split (2,853 passed + 7 failed + 66 skipped) and on macOS after the split
(2,860 passed + 66 skipped). The remaining Linux non-GUI failures were all
addressed by test corrections and the final tree.

## 6. Remaining limitations and non-blocking observations

- **Vercel deployment / production publish:** not run and not changed; out of
  scope for this release stabilization.
- **Docker verification:** limited to a local build and local runtime smoke test.
  The container and temporary volume were removed after verification. This is
  not a production deployment.
- **Naked Bible publication state:** 479 episodes, 610 draft observations, and
  2,351 draft/pending relationships remain; 0 observations are approved or
  publication-eligible, 0 publication citations are unverified, and 479
  episodes retain rights blockers (`rights_reuse_status:
  transcript_reuse_not_verified`). No publication eligibility was changed.
- **Open CKL research-quality findings:** the 20 known applicability gaps across
  17 objects remain tracked explicitly in the content-quality test. They are
  pre-existing research-curation findings, not release regressions; no
  scholarly content was changed.
- **NE-9C / NE-10 records:** read-only inputs remain unchanged. The compatibility
  validator reports `historical_ckl_fingerprint_matches: false` because the
  current CKL fingerprint differs from the historical checkpoint fingerprint;
  the current-state validation status is `passed` with all protected artifact
  hashes reported unchanged.
- **Minor non-blocking layout observation:** at 390 px the ASV translation's
  line break gives `#chapter-reader` a 5 px scroll width from the invisible
  `.verse-number::before` hit area; the document itself does not overflow
  horizontally, and the official reader visual test passes with the default
  KJV. No application CSS was changed during this test-only stabilization.
- **GUI suite duration:** the full non-slow GUI suite is sequential and takes
  about 18–20 minutes on this host. Optional slow tests remain excluded from
  this gate, as in the documented baseline.
- **Raw logs:** evidence logs remain under the ignored `logs/` directory and
  machine-specific generated files are not committed.

## 7. Release readiness verdict

**Release verification is clean on this macOS host for candidate `13f1c91f`
with the test-only corrections above, subject to the owner release approval
gate.** The full non-GUI regression, both full Firefox browser modules,
frontend, framework, CKL and NE-9C/NE-10 integrity checks, Naked Bible
projection, packaging/wheel smoke, Docker runtime smoke, ordered GUI gates, and
the final full non-slow GUI suite all passed with no failing tests. No
application code, CKL content, research curation, publication eligibility,
merge, deployment, or Vercel publish was changed in this verification block.
Release approval, merge, and deployment remain owner decisions.
