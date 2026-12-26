# Hybrid browser test strategy

Date: 2026-12-25

PLAISIO uses a hybrid browser test strategy. Python Playwright Chromium is the
preferred layer for new interactive browser tests and for cases with documented
timing instability. Existing stable Selenium tests remain supported, and the
Playwright WebKit suite remains the mandatory Safari and installed-PWA
acceptance layer.

## Browser layers

| Layer | Location | Purpose | CI path |
| --- | --- | --- | --- |
| Playwright Chromium | `tests/playwright/` | New interactive tests and migrated timing-sensitive journeys | Mandatory `gui` job in `.github/workflows/gui.yml` |
| Selenium Chrome | `tests/gui/` and `tests/test_*_selenium.py` | Existing stable regression coverage and ordered Docker GUI gates | Mandatory `gui` job and full-regression browser integration |
| Playwright WebKit | `tests/webkit/` | Safari, installed PWA, and iOS research acceptance | Mandatory `WebKit Safari and PWA research tests` job |

## When to use Playwright Chromium

Use Playwright for new interactive browser tests. Migrate an existing Selenium
case only when the failure register, CI history, or a pull request documents
timing instability such as:

- Animation or transition timing.
- Asynchronous rendering or delayed overview content.
- Viewport and breakpoint transitions.
- Click interception by a moving sheet or sticky control.
- DOM layout shifts between locating and clicking a target.

Do not migrate a test merely to conceal an application regression. A failure
must first be classified as a test synchronization defect or a genuine
application defect. Fix genuine application defects in application code, and
preserve every meaningful assertion, navigation journey, viewport, and
screenshot requirement when migrating a test.

## Required Playwright test practices

- Reuse the shared, browser-independent structure in `tests/playwright/`
  (`conftest.py` and `support.py`), including isolated app servers and private
  study data.
- Use semantic locators and existing `data-testid` hooks.
- Use Playwright actionability checks and auto-retrying assertions (`expect`).
- Wait on explicit application state for asynchronous navigation; do not use
  fixed sleeps, forced clicks, broad timeout increases, or retries.
- Use isolated browser contexts for every test.
- Keep public and editorial-preview fixtures separate. Local editorial preview
  runs only on a private local test server with an isolated fixture and never
  in public production environments.
- On failure, retain a screenshot, browser trace, console errors, page errors,
  failed requests, and HTTP error diagnostics in `BHF_GUI_ARTIFACTS_DIR`.

## Retiring a Selenium case

Retire the equivalent Selenium case only after its Playwright replacement:

1. Preserves all meaningful assertions and journeys.
2. Passes repeatedly in the CI-equivalent environment.
3. Runs in the mandatory `gui` workflow job with artifact upload.
4. Is recorded in the [migration register](playwright-migration-register.md)
   with the retired and replacement node IDs.

Avoid running equivalent Selenium and Playwright tests permanently. Workflow
contract tests in `tests/test_gui_ci_gate.py` and
`tests/test_release_management_workflows.py` protect the Playwright gate,
artifact upload, retired-case absence, and migration register mapping.

## Local commands

```bash
python -m pip install "playwright>=1.50,<2"
python -m playwright install --with-deps chromium
python -m pytest -q tests/playwright
python -m pytest -q tests/webkit
```

The existing Selenium Docker stack remains:

```bash
docker compose -f docker-compose.yml -f docker-compose.selenium.yml up \
  --build --abort-on-container-exit --exit-code-from gui-tests gui-tests
docker compose -f docker-compose.yml -f docker-compose.selenium.yml down -v
```
