# PLAISIO release management

PLAISIO uses two protected branches and pull requests for every change. Direct
pushes, deletion, and non-fast-forward updates are blocked by the repository
ruleset.

| Branch | Purpose | Required status checks |
| --- | --- | --- |
| `preview` | Protected integration branch and Dependabot target. Feature and fix PRs target this branch. | `validate`, `gui`, `WebKit Safari and PWA research tests` |
| `master` | Protected production branch. Promotion PRs target this branch. | `Production release gate` |

## Pull requests targeting preview

Open normal feature, fix, documentation, and dependency PRs against `preview`.
The standard pull-request checks run once for each PR targeting `preview`:

- **Validate** (`validate`): framework validation, NE-9C and NE-10
  compatibility, retirement and Narrative Explorer acceptance checks, security
  regression tests, committed profile verification, release artifact build and
  content verification, installed-wheel smoke test, and the release management
  workflow contract tests.
- **GUI tests** (`gui`): the ordered Docker and Selenium GUI gates.
- **WebKit Safari and PWA research tests** (`WebKit Safari and PWA research
  tests`): the Playwright WebKit suite in `tests/webkit/`, including Dig Deeper
  research, the research library, detail navigation, and existing PWA upgrades.
- **Scripture Trails** (`validate-build-package`): runs when the path filter
  matches framework or Scripture Trails inputs.

These workflows do not trigger on pushes or on pull requests targeting
`master`. This avoids duplicate execution after merge and during promotion PRs.

## Pull requests targeting master

Only promotion PRs from `preview` (or another reviewed release branch) target
`master`. Every PR targeting `master` runs **Full Release Regression**
automatically. There is no label, PR-number, or branch-name exception.

The full regression runs these checks once each:

- Full non-GUI Python regression (`Full non-GUI Python regression`)
- Full frontend Node regression (`Full frontend Node regression`)
- Firefox and Chrome integration tests (`Firefox and Chrome integration tests`)
- WebKit Safari and PWA research tests (`WebKit Safari and PWA research tests`)
- Dependency security audits (`Dependency security audits`)
- CKL and Naked Bible research integrity (`CKL and Naked Bible research
  integrity`)
- Production Docker runtime and security acceptance (`Production Docker runtime
  and security acceptance`)
- Reused Validate workflow (`Reuse Validate workflow`)
- Reused GUI tests workflow (`Reuse GUI tests workflow`)
- Reused Scripture Trails workflow (`Reuse Scripture Trails workflow`)

The GUI tests workflow is called with `skip_webkit: true` so its WebKit job does
not run a second time. The full regression WebKit job remains the single
full-regression Safari/PWA run. Standard Validate and GUI workflows do not run
directly for `master` PRs, and preview workflows do not run for `master` PRs.

### Production release gate

`Production release gate` is the fail-closed required status check for
`master`. It always runs and checks the result of every mandatory release job.
It passes only when every job result is exactly `success`. A failure,
cancellation, skip, missing result, or malformed result data fails the gate.

The gate itself does not deploy production. It permits an approved merge into
protected `master`; Vercel then deploys the merged commit automatically.

## Branch protection

Add these exact status check names in the repository ruleset or branch
protection for each protected branch:

- `preview`: `validate`, `gui`, `WebKit Safari and PWA research tests`
- `master`: `Production release gate`

Requiring `Production release gate` on `master` transitively requires every
full-regression job. Do not require path-filtered or workflow-specific checks
that can be skipped on unrelated PRs.

## Dependabot

`.github/dependabot.yml` retargets pip, npm, and GitHub Actions updates to
`preview`. Dependency PRs therefore receive the standard preview checks and
enter the normal promotion path.

## Vercel deployments

Vercel keeps automatic preview deployments for branches, including `preview`.
`vercel.json` enables automatic production deployment for `master`. The
protected `master` branch must pass the Production release gate before merge.
Vercel builds and deploys the merged commit through its Git integration.
No GitHub Actions workflow deploys production or requires Vercel credentials.

## Verification

Run the workflow contract tests locally:

```bash
python -m pytest -q \
  tests/test_full_release_regression_workflow.py \
  tests/test_release_management_workflows.py \
  tests/test_gui_ci_gate.py
```

Run other targeted checks from [local build and development](local-development.md)
and [testing](../tests/README.md). Do not weaken or bypass the release gate,
full regression, security tests, packaging checks, or Safari/PWA coverage.
