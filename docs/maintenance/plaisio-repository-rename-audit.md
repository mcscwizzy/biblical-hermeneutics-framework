# PLAISIO repository rename audit

- Date: 2026-12-23
- Branch: `plaisio-repository-rename-audit`
- Old repository: `mcscwizzy/biblical-hermeneutics-framework`
- New repository: `mcscwizzy/plaisio`
- Scope: post-rename repository reference and integration audit only. PLAISIO,
  BHF, and CKL remain distinct identities. No research content, scholarly
  conclusion, storage key, API route, environment variable, or internal package
  name was changed.

## 1. Git and repository integrity

- Local `origin` points to `https://github.com/mcscwizzy/plaisio.git` for fetch
  and push.
- `git fetch origin --prune` succeeded. Remote tracking is healthy for
  `master` and remaining remote branches. The fetch pruned one stale
  remote-tracking branch ref that had already been removed after merge.
- Default branch is `master`; `master` matched `origin/master` at
  `9e26a77d` when the audit branch was created.
- Repository history, tags, issues, and pull requests remain accessible through
  the renamed repository. Existing tags include `commentary-v1.0`,
  `commentary-v1.0.1`, and `commentary-v1.1`. No published GitHub Releases were
  listed. Existing issues and pull requests (for example issue #53 and pull
  requests #105–#107) are readable.
- The old repository URL returns HTTP 301 to
  `https://github.com/mcscwizzy/plaisio`.
- Commit history was not rewritten.

## 2. Vercel and production

- The GitHub Deployments API shows the latest Vercel production deployment:
  - Environment: `Production`
  - Ref: `master` at commit `9e26a77d`
  - Creator: `vercel[bot]`
  - Created: 2026-12-23T20:43:44Z
  - Status: `success` ("Deployment has completed")
- GitHub deployment environments remain `Preview` and `Production`. Recent
  preview deployments were also created by `vercel[bot]`, which confirms the
  GitHub integration is active after the rename.
- Production availability checks:
  - `https://plaisio-bible.vercel.app/` returned HTTP 200.
  - `https://plaisio-bible.vercel.app/api/health` returned HTTP 200 with
    `{"status":"ok","service":"bhf-web"}`.
  - The legacy production domain
    `https://biblical-hermeneutics-framework.vercel.app/` and its `/api/health`
    endpoint also returned HTTP 200 with the same health payload.
- `vercel.json` was not changed. The production branch configuration
  (`master` still deploys through Vercel) and existing domain were preserved.
- No DNS, secrets, or production infrastructure were modified.
- Limitation: the Vercel dashboard/API project settings are not available from
  this checkout (`vercel` CLI is not installed and no project link exists in
  `.vercel/`). The owner should confirm in the Vercel dashboard that the project
  is attached to `mcscwizzy/plaisio` and that the internal Vercel project name
  is as desired. Archived reports show the Vercel project used the old name;
  that internal name was intentionally not changed in this task.

## 3. GitHub Actions

- Audited all six workflows:
  `.github/workflows/commentary-v1.2-freeze.yml`, `eval.yml`,
  `export-sol-qualification-artifact.yml`, `gui.yml`,
  `scripture-trails.yml`, and `validate.yml`.
- No workflow contains a hardcoded old repository name, repository URL, badge,
  or repository-specific condition. `actions/checkout` resolves the current
  repository automatically.
- CI requirements and security controls were preserved. No workflow files were
  changed.

## 4. Documentation changes

- Updated active repository URLs, clone commands, CI/issue links, and citation
  metadata in:
  - `README.md`
  - `CITATION.cff` (`repository-code`)
  - `CHANGELOG.md` comparison and release links
  - `.github/ISSUE_TEMPLATE/config.yml` documentation contact link
  - `docs/local-development.md`
  - `docs/docker.md`
  - `docs/web-pwa.md`
- `AGENTS.md`, `CONTRIBUTING.md`, `GOVERNANCE.md`, and `CODE_OF_CONDUCT.md`
  contain no old repository URLs; they were reviewed and left unchanged.
- Added this audit report and linked it from `docs/README.md`.
- Internal relative Markdown links in maintained documentation were checked for
  existing target files; see the verification section below.

## 5. Application and feedback integration

- Updated all public beta feedback links in `bhf_web/templates/index.html`
  (feedback footer and About PLAISIO settings panel) to the renamed repository
  issue forms.
- Updated the Naked Bible catalogue feedback links in
  `bhf_web/routes/naked_bible.py`.
- Updated `tests/test_public_beta_feedback.py` to assert the new issue-form base
  URL.
- The desktop and mobile feedback navigation uses the same markup and issue
  templates. Browser verification is recorded below.

## 6. Plugins and packaging

- Updated `plugins/scripture-trails/plugin.json` (author URL and repository
  field) and `plugins/scripture-trails/ATTRIBUTION.md` source repository link.
- `plugins/scripture-trails/source-module-manifest.json` and generated skill
  references contain repository-relative paths only, not repository URLs. The
  Scripture Trails `--check` and `--validate` commands pass; no generated
  artifact rebuild was required.
- `pyproject.toml`, `MANIFEST.in`, `Dockerfile`, and Docker Compose files were
  audited. They contain no old repository URL except the Python distribution
  name `biblical-hermeneutics-framework`, retained for package compatibility.
- `dist/` contains untracked local build output and was not changed. No release
  artifact rebuild was required for this reference-only update.
- `CITATION.cff` repository metadata was updated; version and citation content
  were not changed.

## 7. Branding and compatibility

- PLAISIO remains the application identity. BHF remains the hermeneutical
  framework identity. CKL remains the research knowledge library identity.
- No Python package names, database tables, API routes, storage keys,
  environment variables, or internal BHF identifiers were renamed.
- PWA caching, saved passages, notes, preferences, and local storage behavior
  were not changed.
- No CKL research object, curation, scholarly conclusion, or interpretation rule
  was changed.

## Remaining old repository references

### Historical (preserved intentionally)

- `docs/archive/**` — dated implementation reports, plans, and specifications
  retain the repository name, old GitHub links, Vercel project/preview names,
  local worktree paths, and a ChatGPT assistant URL identifier from when they
  were written.
- `docs/evidence-depth/**` — historical progress records and reports retain
  old GitHub comparison, pull request, and Actions run URLs. Old GitHub URLs
  redirect to the renamed repository.
- `docs/maintenance/repository-modernization-report.md`,
  `docs/maintenance/repository-cleanup-preflight.md`, and
  `docs/maintenance/git-worktree-disk-audit.md` — dated audit snapshots that
  record the repository name and local paths at the time.

### Intentionally retained for compatibility

- Python distribution name `biblical-hermeneutics-framework` in
  `pyproject.toml`, `framework/canonical_library/public_cache.py`,
  `framework/canonical_library/__main__.py`,
  `tests/canonical_library/test_release.py`, and the install hint in
  `bhf_agent/adapters/anthropic_direct.py`. This keeps installed packages and
  entry points compatible.
- `framework/lexical/schema/lexical_entry.schema.json` `$id` uses
  `https://biblical-hermeneutics-framework.org/schema/...`; it is a schema
  identifier on a separate domain, not a repository URL.
- `tests/test_web_app.py` uses the existing production origin
  `https://biblical-hermeneutics-framework.vercel.app` to test CORS preflight
  compatibility. The production domain was not changed.

### Requires manual intervention or owner decision

- Vercel project dashboard settings and internal project name: confirm the Git
  connection in the Vercel dashboard and decide whether to rename the internal
  Vercel project. This audit did not modify Vercel infrastructure.
- `framework/canonical_library/objects/places/rome.json` contains a CKL source
  pointer URL to the old repository. It was left unchanged to avoid an
  unauthorized CKL mutation; the old URL redirects correctly. If the owner
  wants the new URL in CKL provenance, update it through reviewed CKL curation
  and run the CKL integrity checks.

## Verification

- `python tools/validate.py framework/` — `OK — 94 module(s) valid.`
- `python tools/build_scripture_trails.py --check` — valid.
- `python tools/build_scripture_trails.py --validate` — valid.
- Targeted Python tests (`pytest -q -n 4` on public beta feedback, web app,
  Vercel packaging/startup, Scripture Trails build, CKL release, and CKL
  manifest tests) — 150 passed, 55 skipped, 0 failed. The skips are existing
  environment-dependent test skips.
- Frontend labels test (`node --test
  tests/frontend/public-beta-labels.test.js`) — 1 passed, 0 failed.
- Browser feedback navigation test
  (`tests/gui/test_naked_bible_public_beta_journey.py`, desktop and mobile
  viewports, run sequentially) — 2 passed, 0 failed.
- Internal relative Markdown link check across maintained documentation
  (excluding the historical archive and evidence-depth records) — 293 links
  checked, 0 broken.
- `git diff --check` — clean.

## Approval gate

Changes are committed and pushed on `plaisio-repository-rename-audit` with a
pull request targeting `master`. The pull request was not merged and no manual
production deployment was made. Owner review is required.
