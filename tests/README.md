# Testing PLAISIO and BHF

PLAISIO and the Biblical Hermeneutics Framework (BHF) test implementation
behavior and responsible interpretive method, not a required doctrinal
conclusion.

## Run the test suite

Create the development environment from the
[local build guide](../docs/local-development.md), then run:

```bash
python -m pytest
```

Run a focused file or directory while iterating:

```bash
python -m pytest tests/test_runner.py
python -m pytest tests/canonical_library/
```

The suite includes agent, adapter, reference, prompt, validation, web/API, PWA,
map, translation, storage, CKL schema/retrieval/content, CLI, and Docker Compose
coverage. Tests should use deterministic adapters and fixtures rather than live
provider calls.

## Test data fixtures and tiers

Reuse the shared helpers in `tests/support/ckl.py` and
`tests/support/study_db.py` (or the session fixtures in `tests/conftest.py`) for
read-only CKL and routine study database tests. They prepare the verified CKL
index once per source fingerprint and copy a clean study database template per
test, keeping every test isolated. Fresh database generation, migrations,
corruption, stale-index, and concurrency tests must keep using the real
initialization/build APIs directly. See
[Test infrastructure performance](../docs/testing/test-infrastructure-performance.md)
for the fixture architecture, invalidation rules, measured timings, and full
command list. The Phase 5D.7A [test failure register](../docs/testing/test-failure-register.md)
and [test modernization report](../docs/testing/test-modernization-report.md)
record failure dispositions, owner decisions, and verification results.

- **Fast development:** `node --test tests/frontend/*.test.js` plus focused
  unit/validation tests such as `python -m pytest -q tests/test_reference_detection.py
  tests/test_response_validation.py tests/test_test_infrastructure_support.py`.
- **Integration:** `python -m pytest -q tests/canonical_library
  tests/test_ne6r2_projection_parity.py tests/test_narrative_explorer_api.py
  tests/test_archaeology_resolver.py tests/test_notes.py`.
- **Browser acceptance:** run ordered gates sequentially, then the full suite:
  `python -m pytest -q -s tests/gui/ne11d1/test_connectivity_smoke.py`,
  `python -m pytest -q -s tests/gui/ne11d1/test_ed5_mobile_acceptance.py`,
  `python -m pytest -q tests/gui -m "not slow"`, and
  `python -m pytest -q tests/playwright`. Do not use xdist for GUI tests.
- **Release verification:** full non-GUI Python regression with controlled xdist
  (`python -m pytest -q -n 2 --dist loadfile --ignore=tests/gui`), frontend tests,
  framework validation, CKL integrity/parity, research archive validation,
  packaging, installed-wheel smoke, and Docker/build checks where available.
  Pull request checks, protected branches, and the fail-closed production
  release gate are described in
  [release management](../docs/release-management.md).

## Structural framework validation

`tools/validate.py` checks module frontmatter, file/id/type agreement, required
sections and ordering, dependency and cross-reference resolution, acyclicity,
and token-estimate plausibility:

```bash
python tools/validate.py framework/
```

This is a required CI gate in `.github/workflows/validate.yml`.

## Behavioral evaluation

Behavioral fixtures live in [`prompts/`](prompts/) and are scored against
[`rubrics/`](rubrics/). Rubrics check observable method—for example, handling
genre, distinguishing evidence from inference, qualifying uncertainty, and not
fabricating sources—without requiring one theological conclusion.

Manual workflow:

1. Compose the modules named by a fixture.
2. Use the composed text as a model system prompt.
3. Send the fixture's user prompt.
4. Score the response against the linked rubric.

`.github/workflows/eval.yml` provides optional manual-dispatch automation. It is
not part of required CI and requires an explicitly configured model provider.
See [Evaluation](../docs/evals.md) for the local deterministic evaluator.

## Browser tests

`tests/test_web_ui_selenium.py` contains direct browser smoke coverage and is
skipped unless Selenium plus a compatible Firefox/geckodriver setup are present.

The stable GUI regression suite is in `tests/gui/` and uses `data-testid` hooks,
isolated databases, and `BHF_TEST_MODE=true` responses:

```bash
python -m pytest tests/gui -m "not slow"
```

The reproducible container path is:

```bash
docker compose -f docker-compose.yml -f docker-compose.selenium.yml up \
  --build --abort-on-container-exit --exit-code-from gui-tests gui-tests
```

Clean it up with:

```bash
docker compose -f docker-compose.yml -f docker-compose.selenium.yml down -v
```

Failed Selenium tests should retain screenshots and browser logs. New major UI
controls should have stable `data-testid` hooks and regression coverage.

### Hybrid browser test strategy

PLAISIO keeps three complementary browser layers:

- **Playwright Chromium (`tests/playwright/`)** is preferred for new interactive
  browser tests and for Selenium cases with documented timing instability such
  as animation timing, asynchronous rendering, viewport transitions, click
  interception, or DOM layout shifts. The shared infrastructure uses isolated
  browser contexts, semantic locators, actionability checks, auto-retrying
  assertions, explicit application-state waits, and failure screenshots,
  traces, console errors, and network diagnostics. Install and run it with:

  ```bash
  python -m pip install "playwright>=1.50,<2"
  python -m playwright install --with-deps chromium
  python -m pytest -q tests/playwright
  ```

- **Selenium Chrome (`tests/gui/`)** remains supported for existing stable
  regression coverage and the ordered Docker Compose GUI gates.
- **Playwright WebKit (`tests/webkit/`)** remains the mandatory Safari and
  installed-PWA acceptance layer.

Migrate additional Selenium tests only when documented timing instability
warrants it. Retire the Selenium case only after its Playwright replacement
demonstrates equivalent coverage and passes in the mandatory `gui` workflow
job. See the [hybrid browser test strategy](../docs/testing/browser-test-strategy.md)
and the [Playwright migration register](../docs/testing/playwright-migration-register.md).

## Phase 6F research discovery and readability coverage

Phase 6F acceptance uses real UI navigation flows across the supported browser
layers:

- Backend data and ranking: `python -m pytest -q
  tests/test_phase6f_research_discovery.py tests/test_unified_research.py`.
  Covers chapter, verse, and noncontiguous selections, comma-separated
  reference filters, complete detail disclosures, and research integrity
  counts.
- Frontend behavior: `node --test tests/frontend/*.test.js`, including
  `tests/frontend/phase6f-research-discovery.test.js` and the Explore/Limit
  cases in `tests/frontend/study-companion-context.test.js`.
- Chrome desktop and mobile navigation:
  `python -m pytest -q tests/gui/phase6f/test_phase6f_research_discovery.py`
  (browser GUI tests run sequentially, not with xdist).
- WebKit iPhone and desktop navigation, stale-response interception, and mobile
  readability: `python -m pytest -q
  tests/webkit/test_phase6f_research_discovery.py`.
- Firefox and Chrome full-regression coverage:
  `tests/test_web_ui_selenium.py` includes the Phase 6F Explore passage
  research and complete-detail test, which runs in the `Firefox web UI
  integration tests` and `Chrome web UI integration tests` full-regression
  jobs.

Use up to four parallel Python workers for non-GUI Python tests. Run browser
and GUI suites sequentially. Do not add arbitrary timeout increases or skip
coverage to make a browser check pass.

## Golden annotations

[`golden/`](golden/) stores reference annotations used to calibrate human rubric
scoring. They document which method criteria a response met; they are not an
answer key for theological conclusions.
