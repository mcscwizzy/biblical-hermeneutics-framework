# PLAISIO and BHF repository guidance

PLAISIO is the public Bible study workspace built on the Biblical Hermeneutics
Framework (BHF). BHF is the underlying hermeneutical framework; the Canonical
Knowledge Library (CKL) is the authoritative, reviewed research source.
Narrative Explorer is PLAISIO's primary research experience. Application routes
expose deterministic Scripture, passage evidence, maps, archaeology, language
tools, and private study features.

## Safe repository work

- Read the relevant implementation, tests, and documentation before changing a
  behavior or data format. Follow consumers through imports, path constants,
  dynamic loading, packaging, and deployment configuration.
- Keep CKL JSON objects, source identities, evidence, source locks, schema,
  manifests, curations, and provenance aligned. Run the CKL integrity checks
  after any authorized CKL change. Do not revise scholarly content as a side
  effect of application or maintenance work.
- NE-9C curation records and NE-10 passage bridge records are read-only inputs
  to the Narrative Explorer. Do not alter them unless the task explicitly asks
  for reviewed research curation.
- Tyndale Open Study Notes is an active, separately attributed data service.
  `framework.commentary` includes its schema, importer, repository, service,
  and build hook. Do not remove these when working on retired BHF Commentary.
- Generated BHF Commentary was retired in NE7R3. Its old generation payloads
  and tools are not current runtime inputs. The retired `/api/bhf-commentary`
  routes intentionally return HTTP 410; preserve that compatibility behavior.
- Retain licenses, attribution, immutable source references, and verified
  provenance. Where a dependency or retention claim cannot be established,
  leave the artifact in place and document the uncertainty.
- Do not weaken the active `Validate` workflow, package checks, source
  integrity checks, CKL gates, or Narrative Explorer regression coverage.
- Both `preview` and `master` are protected branches. All changes must go
  through pull requests; do not push directly to either branch.
- Avoid adding generated databases, local study data, temporary research
  output, or private records to Git. Use the repository ignore rules and check
  `git status` before committing.

## Release management

- Open feature, fix, documentation, and dependency pull requests against
  `preview`. Preview PRs run standard validation, security, packaging, GUI, and
  WebKit Safari/PWA checks once. Preserve all Safari/PWA regression coverage.
- Every pull request targeting `master` must run the full release regression
  with all mandatory jobs, including Python, frontend, Firefox/Chrome, WebKit,
  dependency, research integrity, and production Docker checks. There are no
  label, PR-number, or branch-name exceptions.
- `Production release gate` is the fail-closed required status check for
  `master`. It must run and verify every mandatory release job succeeded. Do
  not weaken, skip, or bypass it.
- Avoid duplicate CI execution: preview checks run only for `preview` PRs,
  master PRs run the full regression once with reusable workflow calls, and no
  check runs twice on the same event.
- Keep Dependabot targeted at `preview`. Keep Vercel preview deployments
  automatic and production deployments automatic after an approved merge into
  protected `master`. Never bypass the release gate or deploy production from CI.
- Branch protection required check names are `validate`, `gui`, and
  `WebKit Safari and PWA research tests` for `preview`, and `Production release
  gate` for `master`. See [release management](docs/release-management.md).

## Development and verification

- Create a focused branch for repository changes and keep commits logically
  grouped.
- Run `python tools/validate.py framework/` for framework module changes.
- Follow the hybrid browser test strategy: prefer Playwright Chromium under
  `tests/playwright/` for new interactive browser tests and for Selenium cases
  with documented timing instability; keep existing stable Selenium tests under
  `tests/gui/` and mandatory Playwright WebKit coverage under `tests/webkit/`.
  Run `python -m pytest -q tests/playwright` for Playwright browser changes and
  keep `docs/testing/playwright-migration-register.md` aligned whenever a
  Selenium case is retired. See [browser test strategy](docs/testing/browser-test-strategy.md).
- Run targeted Python and frontend tests for changed behavior. For CKL,
  Narrative Explorer, packaging, or routing changes, run the corresponding
  integrity and route tests as well.
- Validate Markdown links and documented commands when editing documentation.
- Before completion, review `git diff --check`, the full diff, generated-file
  status, and the final commit state. Report tests that could not run and
  pre-existing failures accurately.

The project maps and workflows are documented in [README.md](README.md) and
the [documentation index](docs/README.md).
