# PLAISIO Phase 5D.7 Release Acceptance

Date: 2026-12-22

Branch: `plaisio-phase5-release-candidate`

Base commit: `d0a5b09a`

Worktree: `.worktrees/plaisio-phase5-release-candidate`

This report records the release-candidate acceptance verification for PLAISIO
Phase 5D.7, including the replacement section 10 test-infrastructure work and
complete verification. No feature redesign, research curation, publication
eligibility change, merge, deployment, or runtime AI change was made.

## 1. Change set and preserved boundaries

Commits on the release-candidate branch before this report:

- `f415f67e` — align release-candidate assets, dependencies, and archived test
  fixtures.
- `f3d9a60f` — preserve reader tab state during history navigation and align
  responsive checks.
- `0659fc09` — cache deterministic CKL retrieval helpers (performance only;
  baseline/current retrieval outputs and scores were compared and match).
- `7274780a` — reuse prepared CKL and study database fixtures across tests
  (test infrastructure, documentation, and stale WebAssetTests expectation
  updates).

Boundaries confirmed:

- The original worktree, its modified `bhf_web/static/study-companion.js`, and
  unrelated untracked files were left untouched.
- The branch diff contains no changes under `framework/research/naked_bible/`,
  no NE-9C or NE-10 curation/checkpoint/ledger files, no CKL object JSON or
  manifest changes, and no public Naked Bible projection change.
- Expected authoritative counts remain: 610 draft Naked Bible observations,
  2,351 relationships, 479 public episodes, 0 eligible public observations,
  61 books, 772 chapters, 20 trails, 172 steps, and 687 CKL objects.
- No merge, push of other branches, deployment, Vercel publish, or production
  publishing operation was performed. This report is committed on the release
  candidate branch as requested.

## 2. Replacement section 10 compliance

1. **Audit and optimize test infrastructure before full regression.** The audit
   identified repeated full CKL JSON loads (~10.2 s), 58 full SQLite CKL builds
   (~41.9 s each in the record modules alone), and 110 direct
   `initialize_database()` call sites. Shared helpers in `tests/support/ckl.py`
   and `tests/support/study_db.py`, session fixtures in `tests/conftest.py`, and
   GUI conftest updates now reuse a fingerprinted prepared CKL index and a
   validated study-database template, copying a private writable database per
   test. Retrieval helper caching is a separate commit (`0659fc09`).
2. **Preserve real integration, migration, corruption, stale-index, and
   concurrency tests.** Routine tests use isolated template copies, while fresh
   generation, schema/migration, corruption, stale-index, and concurrent
   preparation tests continue to call the real initialization, build, prepare,
   and lock code paths. Direct `initialize_database()` references remain for
   intentional tests (26 references, down from 110).
3. **Document tiers, parallel safety, and measurements.**
   `docs/testing/test-infrastructure-performance.md` records the architecture,
   invalidation rules, fast/integration/browser/release tiers, xdist guidance,
   limitations, and before/after measurements; `docs/README.md` and
   `tests/README.md` link to it.
4. **Add regression protection.** `tests/test_test_infrastructure_support.py`
   (5 tests) covers concurrent template preparation, per-test isolation,
   template corruption/schema invalidation, CKL cache reuse/invalidation and
   corruption recovery, shared library caching, record-module guard rails, and
   direct-initialization guard rails for notes tests.
5. **Run complete verification once and report results.** Results are below.
   The complete non-GUI, frontend, framework, CKL, research, packaging, and GUI
   verification was run; failures and unavailable checks are reported rather
   than suppressed.
6. **Keep test infrastructure commits separate from app defect commits.** The
   retrieval performance cache (`0659fc09`) and test fixture reuse
   (`7274780a`) are separate from the earlier app/test alignment commits
   (`f415f67e`, `f3d9a60f`) and this acceptance report.
7. **Create `docs/testing/test-infrastructure-performance.md`.** Created and
   linked as described above.
8. **Honest limitations.** Pre-existing failures are listed in section 4. A full
   Docker image rebuild could not be run on this host (3.8 GiB free disk and
   external lexical/Tyndale downloads); Compose configuration validation and
   the existing remote Selenium Chrome container were used instead. No Vercel
   deploy was attempted.

### Before-and-after infrastructure measurements

Detailed measurements are in `docs/testing/test-infrastructure-performance.md`.
Selected results:

| Selection / metric | Before | After |
| --- | ---: | ---: |
| Record selection (`1 Corinthians`, `Psalms`) | 234.47 s; 17 passed, 248 subtests; 456,480 KB max RSS | 58.09 s; 17 passed, 248 subtests; 294,368 KB max RSS |
| Study DB selection (`test_notes.py`, `test_map_tools.py`) | 104.12 s; 30 passed | 56.90 s; 30 passed |
| GUI selection (7 tests across root, `ne11d1`, `phase5d6`) | 73.02 s; 7 passed; 446,844 KB max RSS | 51.96 s; 7 passed; 318,824 KB max RSS |
| Full CKL SQLite builds from record modules | 58 per full run | 0 warm / 1 cold per fingerprint |
| Direct `initialize_database()` test references | 110 | 26 |

## 3. Verification environment and commands

Environment: Python 3.12.3, Node 24.18.0, Linux, 4 vCPU, 7.8 GiB RAM. Remote
Selenium Chrome container `bhf-plaisio-unified-navigation_selenium-chrome_1`
(healthy at `http://localhost:4444/wd/hub`); `BHF_GUI_BROWSER_HOST=172.18.0.1`.
`docker-compose` v1.29.2 was used because the `docker compose` plugin is not
installed. Commands were run in the worktree with `PYTHONPATH` set to the
worktree and the project virtual environment.

### 3.1 Complete verification results

| Check | Command / scope | Result |
| --- | --- | --- |
| Frontend | `node --test tests/frontend/*.test.js` | **276 passed, 0 failed**, 3.09 s |
| Framework validation | `python tools/validate.py framework/` | **OK — 94 module(s) valid** |
| Dependency / Vercel tests | `pytest -q tests/test_project_dependencies.py tests/test_vercel_ckl_index.py tests/test_vercel_packaging.py` | **20 passed**, 8.57 s |
| Validate-workflow test batch | commentary retirement, Tyndale, CKL structured claims, UI config, Vercel packaging, manifest counts, release | **50 passed**, 60.53 s |
| NE-9C / NE-10 compatibility | `python tools/validate_ne9c_current_compatibility.py` | exit 0; `validation_status: passed`, 44 bridges, 3,925 reviewed relationships |
| CKL validation | `python tools/ckl_validate.py --root framework/canonical_library --json` | exit 0 |
| CKL SQLite verification | `python -m framework.canonical_library verify-db --database .bhf/ckl.sqlite` | exit 0; schema 4 / retrieval 3; **687 objects**, 2,329 claims, 5,348 sources, 1,408 evidence; 127,057,920 bytes; fingerprint `49a56467…38264` |
| CKL projection parity | `pytest -q tests/test_ne6r2_projection_parity.py` | **1 passed**, 36.71 s |
| Naked Bible validation / report | `python tools/naked_bible_research.py validate` and `report` | exit 0; 610 observations, 2,351 relationships, 479 public episodes, 0 approved/publication-eligible observations, 0 unverified publication citations |
| Naked Bible public projection | checked-in `bhf_web/data/naked_bible_public.json` vs `export-public` | identical; 479 episodes, 0 public observations; archive 610/479/2,351 |
| Research safeguard tests | `tests/test_naked_bible_public_projection.py`, `test_naked_bible_editorial_preview.py`, `test_naked_bible_research.py`, `test_unified_research.py`, `test_unified_research_route.py` | **55 passed, 1 skipped**, 4.36 s |
| Package build | `python -m build --no-isolation` | exit 0; wheel ~47 MB, sdist ~46 MB; content gate wheel 1,068 entries / sdist 1,281, no missing required files, no retired payloads |
| Installed-wheel smoke | temporary wheel install, CLI JSON and commentary help, CKL load | exit 0; resolved wheel `bhf_web`/CKL, loaded 687 objects, manifest count 687, fingerprint OK |
| Parallel representative subset | `pytest -q -n 4 --dist loadfile` on representative mixed tests | **111 passed, 8 skipped, 3 subtests**, 51.26 s; no locking/state errors |
| Docker Compose configuration | `docker-compose -f docker-compose.yml -f docker-compose.selenium.yml config --quiet` | exit 0 |
| Full non-GUI regression | `python -m pytest -q -n 4 --dist loadfile --ignore=tests/gui` | **2812 passed, 36 test failures, 77 skipped, 5988 subtests passed**; summary line reports 58 failed (36 test failures + 22 failing subtests); 1798.63 s (29:58) |
| GUI gate 1: connectivity smoke | `pytest -q -s tests/gui/ne11d1/test_connectivity_smoke.py` with remote Selenium env | **3 passed**, 8.73 s |
| GUI gate 2: mobile acceptance | `pytest -q -s tests/gui/ne11d1/test_ed5_mobile_acceptance.py` with remote Selenium env | **5 passed**, 106.28 s (desktop/mobile viewport, themes, compact pathways, disclosures, sources) |
| GUI gate 3: full non-slow GUI suite | `pytest -q tests/gui -m "not slow"` with remote Selenium env, sequential | **224 passed, 23 failed, 5 skipped**, 3436.82 s (57:16); 252 tests collected |

Note on the complete non-GUI run: pytest reached its final summary after
completing all 2,925 collected tests. The outer `timeout 1800` wrapper was
stopped near the 30-minute limit to avoid interrupting the near-complete run,
then the stopped wrapper was terminated after pytest had printed its summary;
the wrapper therefore reported signal 9/exit 137 even though pytest completed
the suite and produced the summary above. No test result was omitted.

### 3.2 Ordered GUI gates

The three GUI gates were run sequentially without xdist, in the documented
order: connectivity smoke, ED-5 mobile acceptance, then full non-slow GUI.
Connectivity and mobile acceptance passed as shown above.

The full non-slow GUI suite ran sequentially with the remote Selenium Chrome
container (Chrome 155.0.8059.79) and collected 252 tests: **224 passed, 23 failed,
5 skipped** in 57:16. The 23 failures are listed in section 4.7; they are
pre-existing browser-test selector, label, and layout expectation drift in
unchanged test modules, not failures in the ordered connectivity or ED-5
acceptance gates. The suite rewrote one tracked UI-07A screenshot artifact
during the run; that generated change was restored and is not part of this
commit.

## 4. Failure register and baseline attribution

The complete non-GUI run has 36 unique failing test cases plus 22 failing
subtests, and the full GUI suite has 23 failing test cases. None were hidden or
weakened. The classification below distinguishes verified baseline-equivalent
failures from unchanged content/test-expectation drift.

### 4.1 Verified baseline-equivalent ranking failures (20 subtests)

- **Record retrieval (14 subtests across 8 record modules):** Haggai (3), Hosea
  (1), Joel (1), Micah (1), Nahum (2), Matthew (1), Revelation (2), Zechariah (3).
  Baseline `d0a5b09a` retrieval against the same CKL produced the same wrong
  top results and rankings. These are pre-existing book-specific ranking
  mismatches, not caused by the shared fixtures or the retrieval cache commit.
- **Golden query fixture (7 reported failing subtests across 6 assertion
  differences plus threshold/facet checks):** all 10 golden queries were
  compared between baseline `d0a5b09a` retrieval and current retrieval; result
  IDs, order, and rounded scores were identical for all 10 queries. The fixture
  expectation drift is pre-existing.

### 4.2 Genesis isolation and candidate artifacts (9 test cases)

`test_genesis_g4a`, `g4b`, `g5a`, `g5b`, and `g6a`/`g6b` isolation tests fail on
candidate-versus-production payload and historical owner-row counts. These were
previously reproduced as baseline branch behavior; the acceptance changes do
not modify research records or candidate artifacts.

### 4.3 CKL content / candidate-queue expectation drift (14 test cases plus 1 subtest)

- `test_geography_candidates.py` (10 tests): the current candidate payloads lack
  the bootstrap entries expected by the older fixtures and have different
  payload hashes/dry-run decisions.
- `test_ed2a_psalms_wave1.py` (1): candidate/production passage-scoping
  expectation drift.
- `test_cultural_background_expansion.py` (1 failed test + 1 failed subtest):
  candidate/production content drift and missing prioritized cultural lane.
- `test_content_quality_expansion.py` (2): legacy field cleanup expectation and
  evidence-count expectation (current 1,408 evidence vs expected 773).
- These files and the authoritative CKL/candidate artifacts are unchanged by
  the acceptance diff; the failures are pre-existing content/fixture drift.

### 4.4 Prompt, context, and memory expectation drift (4 test cases)

- `test_prompt_building.py::test_prompt_includes_second_temple_context_for_hebrews`
  selects Priesthood rather than Hebrews under the current CKL/context builder
  output.
- `test_cultural_context.py` (2): prompt no longer emits the old
  `# Cultural Context Action` block, and cultural retrieval returns topics
  outside the old type filter.
- `test_memory.py` (1): recorded turn has `answer_mode: unified` instead of the
  stale expected `study`.

These tests use the context/prompt code paths unchanged by the retrieval cache
commit and reflect pre-existing expectation/content drift.

### 4.5 Optional Firefox browser smoke tests (6 test cases)

`tests/test_web_ui_selenium.py` ran with local Firefox support in the non-GUI
suite: the cold-reader, translation, search, mobile workspace, and other checks
passed, while 6 Narrative Explorer/companion cases failed on old DOM/label
expectations (`data-companion-resource="places_locations"`,
`.narrative-explorer-passage`, `Current passage: Genesis 6:1-4`, and old
preview/evidence text). The test module and current companion/router UI code are
unchanged by the acceptance diff; these are pre-existing UI-smoke expectation
drift. The ED-5/connectivity GUI gates against the release-candidate app passed.

### 4.6 Local tooling and documentation hygiene tests (3 test cases)

- `test_gui_diagnostics.py`: expects `docker compose` state calls in an older
  order; the script currently logs `selenium-chrome` before `ps -aq`.
- `test_gui_driver_cleanup.py`: its `FakeBrowser` lacks the
  `set_window_size` method required by the existing driver fixture.
- `test_release_path_sanitization.py`: two pre-existing narrative-audit
  documents (`docs/narrative-explorer/naked-bible-transcript-audit/...`) contain
  machine-local home-directory paths. The new acceptance and test-infrastructure
  documents do not add machine-local paths.

These files were unchanged by the acceptance commits and are pre-existing local
environment/expectation drift.

### 4.7 Full GUI suite baseline UI expectation drift (23 test cases)

The full non-slow GUI suite failure groups are:

- **Old companion/research DOM selectors, flows, and labels (13 tests):**
  `ne11d1/test_ui07_reader_first.py` (1), `ne11d1/test_ui07a_contrast_polish.py`
  (2), `test_companion_locations.py` (1), `test_maps.py` (1),
  `test_study_companion.py` (6), and `test_ui07_reader_first.py` (2). Assertions
  wait for selectors such as `[data-companion-primary-research]`,
  `[data-companion-recommendation-reason]`, `[data-companion-resource="maps"]`,
  and `.companion-research-sources-view` in the old browse flow, or expect the
  old label `Tyndale passage notes` instead of the current `Tyndale Study Notes`.
  `data-companion-primary-research` and `Tyndale passage notes` are absent from
  the baseline web assets; these test modules were not changed by this branch.
- **Mobile reader layout geometry (5 tests):** `test_mobile_layout.py` expects
  book and chapter controls to have tops within 2 px; the current layout places
  them 71 px apart at 320–430 px widths.
- **Naked Bible catalogue browse flow (4 tests):** `test_naked_bible_catalog.py`
  waits for a `/research/naked-bible` link inside the old resource-host browse
  view, which the current browse flow does not render.
- **Recent-passages selector duplication (1 test):**
  `test_passage_navigation.py` reads both `data-recent-passages` containers
  (reader header and My Study workspace), so each recent reference appears twice
  in its flat list (`recent.count("John 3:16") == 2`); the template has both
  containers in the baseline tree.

These failures are pre-existing baseline GUI-test drift; the ordered
connectivity and ED-5 mobile acceptance gates passed against the same
release-candidate application. The failing test modules and relevant static
assets/templates/CSS were not changed by the acceptance commits (the only
static changes are the earlier reader tab-state and service-worker asset
version fixes).

## 5. Unavailable or not-run checks

- **Full Docker image rebuild:** not run. The host has 3.8 GiB free while the
  Dockerfile installs packages, downloads the Tyndale archive, clones four
  external lexical repositories, and builds the lexical/commentary/CKL
  databases. Existing images were not treated as equivalent to a fresh build
  of this candidate. `docker-compose ... config --quiet` passed.
- **Compose GUI stack (`gui-tests` container):** the ordered GUI gates and
  full non-slow suite were run against the release-candidate worktree using
  the existing healthy Selenium Chrome container and explicit remote Selenium
  environment variables, rather than rebuilding the Compose stack.
- **Vercel deployment / production publish:** not run and not changed.
- **External network/browser services:** no live model provider calls were made;
  tests use deterministic adapters as documented.

## 6. Verdict

**Release acceptance is not clean / not recommended for merge as-is.** The
complete verification run shows the release candidate works for the covered
framework, frontend, CKL integrity, research-safety, packaging, wheel, and the
ordered GUI connectivity and ED-5 mobile gates. However, the full suites still
contain 59 failing test cases (36 non-GUI plus 23 GUI) and 22 failing non-GUI
subtests, including CKL content/candidate-fixture drift, Genesis isolation
artifacts, stale UI smoke and GUI browser expectations, and local
hygiene/expectation tests. These are pre-existing baseline failures or
baseline-equivalent ranking mismatches, not regressions introduced by the
section 10 test-infrastructure work, but they prevent claiming a green release
candidate gate. They should be triaged or explicitly accepted as known issues
before merge or release. No research scholarship, curation, eligibility,
deployment, or publication state was changed to make tests pass.
