# Test infrastructure performance

Measured on the PLAISIO Phase 5D.7 release candidate worktree (Python 3.12.3,
Node 24.18.0, 4 vCPUs, 7.8 GiB RAM, remote Selenium Chrome 4.46.0 container).
The goal was to remove redundant database preparation and repeated full CKL
loads without replacing real-data integration coverage with mocks.

## Identified bottlenecks

Counts below were measured before changing fixtures. Expensive setup happened
repeatedly in several different places:

| Operation | Measured cost | Before |
| --- | ---: | ---: |
| Full CKL JSON `CanonicalLibrary.load()` | 10.223 s | Once in each of 58 `tests/canonical_library/test_*record*.py` modules, plus shared consumers and GUI fixture starts |
| Full CKL SQLite `build_database()` | 41.891 s; 127,057,920 bytes | 58 full builds per full non-GUI run from the 58 record modules alone; additional direct builds in parity/golden/lifecycle tests |
| Cached prepared CKL `prepare_database()` reuse | 0.738 s | Not used by record, projection, or GUI tests |
| `SQLiteCanonicalLibrary.from_path()` | 0.035 s | Unused by record tests |
| Fresh study `initialize_database()` | 1.859 s first, 1.913 s average | 110 direct call sites, with routine repository tests creating the same seeded schema for every test |
| Study database copy | 0.026 s | Not used; each test rebuilt instead |
| Full CKL retrieval service construction | ~14.5 s | Once per record module (58 total) |
| CKL retrieval query | ~0.9–1.2 s | 1,737 query strings across 58 record modules; broad `-ing` progressions and repeated normalization/regex compilation dominated |
| GUI local server start with JSON fallback | ~10.5 s JSON load + ~1.9 s study init per configuration | Repeated `base_url` starts in root, `ne11d1`, and `phase5d6` conftests |
| CKL `copytree` into GUI temp dirs | 0.154 s | Repeated per GUI server fixture |

The baseline two-module record selection
(`test_1_corinthians_record.py`, `test_psalms_record.py`) took **234.47 s**
(17 passed, 248 subtests) and the study database selection
(`test_notes.py`, `test_map_tools.py`) took **104.12 s** (30 passed). A
non-GUI full run was stopped after 291 s because the repeated full CKL builds
and JSON loads were going to take more than an hour.

## Revised fixture architecture

Shared helpers live in `tests/support/ckl.py` and `tests/support/study_db.py`.
Routine pytest fixtures are also exposed from `tests/conftest.py`:
`shared_ckl_index`, `shared_ckl_library`, `shared_ckl_retrieval`, and
`fresh_study_db`.

### Read-only CKL artifacts

- `prepared_ckl_index()` calls the existing framework
  `prepare_database()` lifecycle and returns a cached, verified index under
  `.pytest_cache/bhf-test-artifacts/ckl/<fingerprint>/ckl.sqlite`. The cache
  root can be redirected with `BHF_TEST_ARTIFACT_CACHE`, and falls back to a
  temporary directory when the repository is not writable.
- The fingerprint covers the test artifact format, CKL SQLite schema version,
  CKL retrieval index version, manifest fingerprint, and the full inventory
  content signature. A source or schema change therefore resolves to a new
  cache path; a corrupt/stale index at the same path is rebuilt by
  `prepare_database()`.
- `shared_canonical_library()` loads the immutable full JSON library once per
  process. `shared_retrieval_service()` constructs one read-only retrieval
  service per process from that library.
- All 58 `tests/canonical_library/test_*record*.py` modules, the golden-query
  tests, Narrative Explorer API fixtures, Genesis isolation tests, and the
  NE-6R2 projection parity test use these shared helpers. They still validate
  the real full inventory, claims, relationships, and retrieved evidence.
- `prepare_database()` and its lock provide safe reuse across processes and
  xdist workers; workers only validate/reuse the shared index.

### Study database template and isolation

- `prepared_study_database_template()` builds a clean study database once per
  source/schema fingerprint under
  `.pytest_cache/bhf-test-artifacts/study-db/<fingerprint>/study.sqlite`.
  The fingerprint hashes the template format, `SCHEMA_VERSION`, and the study
  schema/seed inputs (`bhf_agent/study_db.py`, archaeology modules/content,
  `bhf_agent/data/openbible_places.json`, and `bhf_agent/db/*.py`).
- The template is built atomically under a per-path thread lock plus POSIX
  `fcntl` file lock in the system temp directory. It is validated read-only
  before reuse: `PRAGMA quick_check`, migration versions `1..SCHEMA_VERSION`
  (currently 39), required tables (`saved_studies`, `archaeology_items`,
  `sources`), and a non-empty seeded archaeology table. An invalid or corrupted
  template is rebuilt.
- `initialized_database(path)` copies the template to each caller's isolated
  writable file and removes stale `-wal`/`-shm` sidecars. Tests mutate only
  their private copy; no mutable database state is shared between tests.
- Routine tests in archaeology, maps, Study Companion, web app, notes, and GUI
  fixtures use isolated copies. Fresh-generation, migration, corruption, stale
  index, and concurrent-preparation tests continue to invoke the real
  `initialize_database()`/`build_database()`/`prepare_database()`/`initialize_once()`
  code paths. Examples include the schema-version and v1 migration tests in
  `tests/test_notes.py`, schema 37/38/39 migration assertions in
  `tests/test_archaeology_data_integrity.py` and
  `tests/test_archaeology_resolver.py`, thread-safe fresh bootstrap tests in
  `tests/test_companion_context.py`, and CKL lifecycle tests that build
  temporary synthetic indexes directly.
- `tests/gui/conftest.py`, `tests/gui/ne11d1/conftest.py`, and
  `tests/gui/phase5d6/conftest.py` create isolated study database copies,
  point full-CKL local servers at `prepared_ckl_index()`, and restore every
  environment variable they change. `canonical_editor_base_url` keeps its
  private JSON fixture behavior by removing the shared CKL index environment
  variable. The root `base_url`, `ne11d1_base_url`, and phase-specific fixtures
  remain session-scoped per test configuration so healthy servers are reused
  across browser tests. Browser sessions, storage, and app state are still
  reset between tests as before. Fresh-install, upgrade, persistence, and
  offline tests remain in the suite.

### Retrieval implementation optimization

Separate from the fixture work (in its own commit), the retrieval implementation
caches compiled label and Scripture-reference regexes, normalized text and
signature conversions, progressive `-ing` bases, and avoids duplicate coherent
evidence matching. A baseline/after comparison of search results showed
identical result order, payloads, and scores; only index `build_duration_ms`
differed because the index build timestamp changed. The shared fixtures keep
the full real retrieval tests rather than mocking them.

## Test tiers and commands

All commands run from the repository root with the project virtual environment
active. Existing pytest markers (`gui`, `smoke`, `slow`, `llm`, `visual`) are
used; no test coverage was removed.

### Fast development tests

Use these while editing behavior, navigation state, references, filtering, or
validation logic:

```bash
node --test tests/frontend/*.test.js
python -m pytest -q \
  tests/test_reference_detection.py \
  tests/test_response_validation.py \
  tests/test_model_response_validation.py \
  tests/test_presentation_bundle_validation.py \
  tests/test_naked_bible_research.py \
  tests/test_research_trails.py \
  tests/test_test_infrastructure_support.py
```

Frontend `passage-navigation.test.js`, `companion-history.test.js`,
`naked-bible-editorial-preview.test.js`, and the other `tests/frontend/*.test.js`
files cover navigation/editorial UI state without a browser.

### Integration tests

Real database repositories, API contracts, real-data CKL projections, editorial
isolation, migrations, and CKL integrity/equivalence:

```bash
python -m pytest -q \
  tests/canonical_library \
  tests/test_ne6r2_projection_parity.py \
  tests/test_narrative_explorer_api.py \
  tests/test_archaeology_resolver.py \
  tests/test_archaeology_data_integrity.py \
  tests/test_notes.py \
  tests/test_map_tools.py \
  tests/test_companion_context.py \
  tests/test_naked_bible_public_projection.py \
  tests/test_naked_bible_editorial_preview.py \
  tests/test_naked_bible_research.py
```

For the complete non-browser integration regression on a 4-core/8 GiB host:

```bash
python -m pytest -q -n 2 --dist loadfile --ignore=tests/gui
```

### Browser acceptance tests

The Playwright Chromium migration gate uses isolated app servers and browser
contexts from `tests/playwright/`. Install Playwright Chromium once and run:

```bash
python -m pip install "playwright>=1.50,<2"
python -m playwright install --with-deps chromium
python -m pytest -q tests/playwright
```

See the [hybrid browser test strategy](browser-test-strategy.md) and the
[Playwright migration register](playwright-migration-register.md). Existing
stable Selenium coverage remains in `tests/gui/` and the WebKit suite remains in
`tests/webkit/`.

With a Selenium container reachable at `BHF_WEBDRIVER_URL` (and, for a remote
container, `BHF_GUI_BROWSER_HOST` set to an address the browser can reach):

```bash
export BHF_WEBDRIVER_URL=http://localhost:4444/wd/hub
export BHF_GUI_BROWSER_HOST=172.18.0.1
export BHF_GUI_ARTIFACTS_DIR="$PWD/tests/gui/artifacts/debug"

python -m pytest -q -s tests/gui/ne11d1/test_connectivity_smoke.py
python -m pytest -q -s tests/gui/ne11d1/test_ed5_mobile_acceptance.py
python -m pytest -q tests/gui -m "not slow"
```

Ordered gates run sequentially; do not use xdist for GUI tests. The container
path remains:

```bash
docker compose -f docker-compose.yml -f docker-compose.selenium.yml up \
  --build --abort-on-container-exit --exit-code-from gui-tests gui-tests
```

### Release verification

```bash
# Non-GUI Python regression
python -m pytest -q -n 2 --dist loadfile --ignore=tests/gui

# Frontend regression
node --test tests/frontend/*.test.js

# Structural framework validation and CKL integrity
python tools/validate.py framework/
python tools/ckl_validate.py --root framework/canonical_library --json
python -m framework.canonical_library prepare-db --database .bhf/ckl.sqlite
python -m framework.canonical_library verify-db --database .bhf/ckl.sqlite

# CKL storage/projection parity and research safeguards
python -m pytest -q tests/test_ne6r2_projection_parity.py
python tools/naked_bible_research.py validate
python tools/naked_bible_research.py report
python -m pytest -q tests/test_naked_bible_public_projection.py \
  tests/test_naked_bible_editorial_preview.py tests/test_naked_bible_research.py \
  tests/test_unified_research.py

# Packaging and installed-wheel smoke
python -m build
# extract the wheel content checks and installed-wheel smoke from
# .github/workflows/validate.yml
```

Add the ordered GUI gates and full non-slow GUI command from the browser tier,
and run the Docker build where disk permits.

## Before-and-after measurements

Comparable selections and host unless noted. Every "after" selection passed
with the same test/subtest counts as its baseline.

| Selection / metric | Before | After |
| --- | ---: | ---: |
| Full CKL JSON load | 10.223 s per process/module | 10.47–10.50 s once per test process |
| Full CKL SQLite build | 41.891 s × 58 record modules | 1 cold cache build (42.881 s) per fingerprint shared across all tests and workers; 0 builds on warm cache |
| Prepared CKL index reuse | 0.738 s | 0.85 s verification/cache hit |
| Study DB template preparation | 1.913 s × each routine test | 1 template build per fingerprint (~1.84 s) + ~0.029 s per isolated copy; validation ~0.024 s |
| Record tests (`1 Corinthians`, `Psalms`) | 234.47 s; 17 passed, 248 subtests; 237.09 s elapsed; 456,480 KB max RSS | 58.09 s; 17 passed, 248 subtests; 60.98 s elapsed; 294,368 KB max RSS |
| 1 Corinthians retrieval test | 96.60 s | 44.06 s (includes ~14.5 s shared service construction + full query set) |
| Psalms retrieval test | 25.45 s | 2.24 s |
| 1 Corinthians SQLite preservation test | 44.39 s | 0.95 s |
| Psalms SQLite preservation test | 46.11 s | 0.08 s |
| Study DB selection (`notes`, `map_tools`) | 104.12 s; 30 passed; 104.97 s elapsed; 109,328 KB max RSS | 56.90 s; 30 passed; 58.10 s elapsed; 124,584 KB max RSS |
| GUI selection (7 tests across root, `ne11d1`, `phase5d6`) | 73.02 s; 7 passed; 75.42 s elapsed; 446,844 KB max RSS | 51.96 s; 7 passed; 53.73 s elapsed; 318,824 KB max RSS |
| `ne11d1` server fixture setup | 27.47 s | 10.91 s |
| `phase5d6` fixture setup | 4.15 s | 2.17 s |
| Retrieval query latency (sample queries) | ~0.9–1.2 s | ~0.19–0.42 s |

Additional counts:

- Direct `initialize_database()` references across `tests/` fell from **110**
  to **26**; the remaining calls are intentional fresh-generation, migration,
  corruption, or concurrency tests and protected real fixtures.
- Full CKL database builds in routine record modules fell from **58 per full
  run** to **0** on a warm cache (1 on the first prepared build per source
  fingerprint).
- Collected tests: **2,925** non-GUI tests (2,920 baseline plus 5 new
  infrastructure regression tests) and **252** non-slow GUI tests.
- Full run peak RSS is controlled by a single process in non-xdist mode;
  retrieval tests peaked at ~294 MB vs ~456 MB before. The largest remaining
  memory consumer is the full CKL library + retrieval index inside one worker.

## Parallel execution safety

`pytest-xdist` is safe for non-GUI tests when controlled:

- Recommended: `-n 2 --dist loadfile` on a 4-core/8 GiB host; `-n 4` is usable
  for CPU-bound non-GUI subsets but individual tests slow under contention.
- `--dist loadfile` keeps each test file on one worker, avoiding split module
  setup and duplicated test data.
- Prepared CKL indexes and study templates are shared on disk. Their locks and
  atomic replacement ensure only one worker builds an artifact; other workers
  validate/reuse it.
- Measured representative non-GUI subset with `-n 4 --dist loadfile`
  (infrastructure, notes, maps, archaeology resolver/data integrity, companion
  context): **111 passed, 8 skipped, 3 subtests passed in 51.26 s**; no
  database-lock or shared-state errors.
- Do **not** use xdist for GUI tests. GUI fixtures mutate process-wide
  environment/settings and start local application servers; the earlier GUI
  parallel run exited with code 137 under memory/resource pressure. A single
  Selenium Chrome container is also a shared resource. Run GUI gates and the
  suite sequentially.
- Do not run multiple full CKL builds concurrently. On a cold cache, let one
  process prepare the index (or run `prepare-db`) before starting workers.

## Regression protection

`tests/test_test_infrastructure_support.py` protects the optimized setup:

- Study template is built once across four concurrent threads, each caller
  receives a distinct writable database, and mutation of one copy does not
  affect another.
- A corrupted template is rebuilt; changing `SCHEMA_VERSION` changes the
  fingerprint.
- Prepared CKL index reuse avoids a second `build_database()`, changing the
  source inventory changes the fingerprint and produces a rebuilt index, and
  a corrupted cached index is rebuilt.
- Shared canonical library instances are cached per root.
- All 58 record modules are checked for the shared library/prepared index
  pattern and for absence of direct full builds/direct retrieval service
  construction.
- `tests/test_notes.py` is checked to keep only the two intentional direct
  `initialize_database()` calls (fresh schema and v1 migration tests) while
  routine tests use `initialized_database()`.

## Remaining limitations

- The prepared CKL SQLite index is a local ignored artifact
  (`.pytest_cache/bhf-test-artifacts`, ~122 MiB), not committed. A clean
  checkout pays one ~43 s cold build; subsequent runs and workers reuse it.
- Within one process, changing a CKL source without calling
  `prepared_ckl_index(..., refresh=True)` does not invalidate the in-process
  LRU cache; cross-process runs recompute the fingerprint and see the new
  source. Tests that mutate temporary sources pass `refresh=True`.
- Each test process still loads the full JSON CKL once (~10.5 s) and each
  worker that runs retrieval tests constructs one ~14.5 s retrieval service.
  The shared index removes the 42 s database builds, not these immutable
  in-memory preparation costs.
- `tests/test_notes.py::StudyDatabaseTests::test_resolve_places_for_passage_matches_aliases_and_falls_back_to_references`
  and `tests/test_map_tools.py::MapToolTests::test_passage_tools_return_curated_data`
  still take ~20–25 s of real passage/place resolution work. They were kept as
  real integration tests rather than mocked or weakened.
- Schema/migration tests intentionally still take ~1.9 s each to exercise
  real database creation/migration.
- POSIX `fcntl` provides cross-process template locking; Windows uses the
  in-process lock and atomic replacement only. Cross-process concurrent
  template preparation on Windows is not exercised here.
- GUI tests require a healthy Selenium container (or the Docker Compose stack);
  they cannot run in a headless Python-only environment. The full non-slow
  GUI suite is run sequentially and its runtime depends on browser/container
  availability.
- Docker image rebuild verification may be unavailable on hosts with tight
  disk space; existing images/containers do not substitute for a fresh build
  of the release candidate and must be reported as not checked when a build
  cannot run.
