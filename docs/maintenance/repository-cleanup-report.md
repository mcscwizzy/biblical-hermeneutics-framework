# Repository cleanup report

Date: 2026-12-22

Branch: `plaisio-phase5-release-candidate`

Baseline commit: `773cb85f` (`Document Phase 5D.7 release acceptance verification`)

Worktree: `.worktrees/plaisio-phase5-release-candidate`

This pass completes the section 10 repository hygiene review for PLAISIO. It
builds on the earlier repository modernization recorded in
[`repository-modernization-report.md`](repository-modernization-report.md) and
[`repository-cleanup-preflight.md`](repository-cleanup-preflight.md). No
research scholarship, curation, publication eligibility, runtime behavior, or
deployment state was changed. No merge or deployment was performed.

## 1. Repository inventory

Current tracked inventory at the baseline commit:

| Area | Tracked files | Notes |
| --- | ---: | --- |
| `framework/` | 925 | Active CKL, lexical, and Tyndale modules plus research inputs. |
| `docs/` | 696 | Current guides, research records, reports, and historical snapshots. |
| `tests/` | 350 | Python, API, frontend, GUI, packaging, and integrity coverage. |
| `.bhf-data/` | 289 | Allowlisted CKL and Narrative Explorer provenance artifacts only. |
| `bhf_web/` | 140 | FastAPI app, routes, services, templates, static assets, PWA. |
| `bhf_agent/` | 105 | Agent CLI, retrieval, prompt construction, adapters, validation. |
| `tools/` | 41 | CKL, translation, archaeology, evaluation, and validation utilities. |
| `frontend/` | 28 | Source map, journey, and archaeology data plus validators. |
| `plugins/` | 20 | Active Scripture Trails plugin package. |
| `scripts/` | 14 | Audit, benchmark, GUI, and container entrypoint scripts. |
| `.github/` | 10 | Validate, GUI, eval, Scripture Trails, freeze, and handoff workflows. |
| `examples/`, `data_sources/`, `profiles/` | 19 | Sample configs, archaeology manifests, and framework profiles. |
| Root configuration and entry points | 26 | README, license, governance, packaging, Docker, Vercel, VERSION. |

Local ignored state was also inspected. The main checkout has `.superpowers/`
(3.6 GiB), `.worktrees/` (631 MiB), `.bhf/` (308 MiB), `.bhf-data/`
(190 MiB), `.venv/` (100 MiB), `dist/` (94 MiB), and `build/` (76 MiB). The
release-candidate worktree has its own ignored `.bhf-data/`, `.bhf/`, and
prepared `.pytest_cache/bhf-test-artifacts` caches. Prepared test caches were
preserved; they avoid expensive CKL and study database rebuilds.

## 2. Identified clutter and obsolete components

- **Root orphaned patch kit (Remove).** `scripture-trails-release-polish/`
  and `scripture-trails-release-polish-kit.zip` were a local patch kit created
  when a write to branch `feat/scripture-trails-plugin-pipeline` was denied.
  The applied result is present in `plugins/scripture-trails/`: both PNG assets
  have identical SHA-256 hashes, `plugin.json` is at version 0.1.2 (kit was
  0.1.1), and the manifest includes the logo and composer icon. No workflow,
  test, manifest, or script referenced the kit.
- **Local worktree and agent clutter (Organize).** `.worktrees/`,
  `.superpowers/`, `.freebuff/`, and chat export Markdown files were ignored
  only by local Git configuration or not ignored at all. They now have tracked
  ignore rules.
- **Historical implementation plans (Archive).** `docs/superpowers/` contained
  38 dated agent plans and design specifications. They are provenance records,
  not current instructions. They moved to `docs/archive/superpowers/` with an
  archive index.
- **Documentation navigation (Consolidate).** `docs/README.md` did not group
  the growing evidence-depth, navigation, UI-modernization, archive, and
  maintenance collections. It now has clear sections for getting started,
  architecture, research, editorial and publication, development and testing,
  deployment, and maintenance.
- **Legacy template candidate (Investigate).** `bhf_web/templates/partials/answer.html`
  is referenced only by a static assertion in `tests/test_web_app.py`; no route
  renders it. Ask BHF handoff remains an active Study Companion feature, so the
  file was retained for owner review rather than removed on inference.
- **Duplicated data tree (Investigate).** `frontend/src/data/` overlaps
  `bhf_web/static/data/` (the runtime copy) but includes extra validator and
  index modules read by tests. Both copies were retained because no build sync
  step could be confirmed.
- **Legacy generation residue on the main checkout (Report only).** An ignored
  `bhf_agent/chapter_commentary/` directory (604 KiB), `.bhf-data/jobs.sqlite*`,
  and an untracked chat export exist only in the original checkout. They were
  not deleted or committed and are reported separately.

## 3. Files removed, relocated, consolidated, or retained

| Action | Paths | Notes |
| --- | --- | --- |
| Removed | `scripture-trails-release-polish/` (4 files) and `scripture-trails-release-polish-kit.zip` | Duplicate/obsolete local patch kit; 5 files, about 2.5 MB. |
| Relocated | `docs/superpowers/plans/*` (20 files) and `docs/superpowers/specs/*` (18 files) | Moved verbatim to `docs/archive/superpowers/`; relative links updated. |
| Added | `docs/archive/README.md` | Explains archive scope and historical status. |
| Consolidated | `docs/README.md` | Reorganized navigation; added links to previously unlisted maintained docs. |
| Updated links | 4 Markdown files plus one archived spec | Point to the new archive paths; no other content changed. |
| Renamed | `docs/maintenance/repository-cleanup-report.md` to `docs/maintenance/repository-modernization-report.md` | Preserves the prior cleanup baseline record; this report is the current deliverable. |
| Ignore rules | `.gitignore`, `.dockerignore`, `.vercelignore` | Ignore local worktrees, agent state, chat exports, logs, coverage, and temp files. |
| Retained | All CKL, NE-9C, NE-10, Naked Bible, archaeology, lexical, Bible, plugin, and test material | See section 5. |

Files were retained rather than removed where an active consumer or protected
record existed: `framework/commentary` Tyndale modules, `bhf_web/routes/retired_commentary.py`
(HTTP 410 compatibility), `plugins/scripture-trails`, Bible and lexical data,
maps and archaeology resources, and all tests.

## 4. Justification for each significant removal

- **`scripture-trails-release-polish-kit.zip`** (1,239,975 bytes): compressed
  copy of the adjacent patch-kit directory. Its contents are byte-identical to
  the extracted directory and its two images are byte-identical to the assets
  already present in `plugins/scripture-trails/assets/`.
- **`scripture-trails-release-polish/`** (4 files): README states it is a local
  patch kit for an earlier branch; the changes it describes are already in
  `plugins/scripture-trails/` and its tests. Repository-wide search found no
  references outside the kit itself. Git history preserves the exact files.

No other tracked files or directories were removed in this pass.

## 5. Research and historical artifacts preserved

- CKL objects, schema, manifest, licenses, source locks, and curations were not
  modified. The branch diff contains no changes under `framework/` or
  `.bhf-data/`.
- NE-9C and NE-10 curation, held-candidate, bridge, and provenance records were
  not modified.
- Naked Bible observations, research trails, editorial decisions, verification
  queues, source registries, reconciliation ledgers, and publication
  eligibility records were not modified.
- Protected research content that contains an inline reference to the old
  `docs/superpowers/...` path (for example the Genesis G5B review digest) was
  left byte-for-byte unchanged, as required. The historical path remains in Git
  history and in the archive.
- Historical implementation plans and specs were relocated verbatim. One
  archived specification link to the NE-6 interaction contract was updated for
  its new relative location. No replay command or research input depends on
  those plan paths.
- `docs/maintenance/repository-cleanup-inventory.csv` remains as the immutable
  baseline inventory from the earlier modernization pass; paths in it record
  the baseline tree, not the current tree.
- The active Tyndale service, retired-commentary 410 routes, Scripture Trails
  plugin, and all intentionally tracked documentation screenshots remain.

## 6. Documentation organization

`docs/README.md` now provides navigation for:

- Getting started: Docker, local development, PWA, how-to-use guides, Tyndale,
  Study Vault Sync.
- Application architecture and UX: architecture, routing, brand, reader UX,
  UI-04 through UI-07A, navigation reports, presentation and narration.
- Research architecture: Narrative Explorer, CKL, maps and archaeology,
  lexicon, translations, philosophy, glossary, module specification, PLAISIO
  Phase 5 reports, and ED evidence-depth records.
- Editorial and publication workflows: CKL authoring, NE-9C curation, NE-10
  results, NE7R3 retirement decision, data retention.
- Development and testing: tests, test infrastructure performance, tools,
  examples, lexicon compilation, evals, contributing, and style guide.
- Deployment and operations: Docker, routing, PWA, translations.
- Maintenance and historical archive: cleanup and modernization reports, the
  worktree/disk audit, historical decisions index, and the archive index.

The main `README.md` already introduces PLAISIO as it exists today with current
Docker, source, testing, and documentation instructions. Legacy BHF identifiers
are preserved where compatibility requires them (package name, routes, CKL,
and historical records).

## 7. Generated-artifact ignore rules

Added to `.gitignore`:

- `/.worktrees/`, `/.superpowers/`, `/.freebuff/` — local worktrees and agent
  session state.
- `freebuff-chat-*.md` — local chat exports.
- `*.log`, `.coverage`, `htmlcov/`, `*.tmp` — logs, coverage, and temporary
  files.

Existing rules already cover Python bytecode, virtual environments, pytest
caches, `.bhf/`, `.bhf-data/` (with explicit CKL provenance allowlist),
SQLite WAL/SHM files, build outputs, local config and credentials, source
retrieval caches, and GUI browser artifacts.

`.dockerignore` and `.vercelignore` now also exclude `.worktrees/`,
`.freebuff/`, and chat exports. Intentionally tracked fixtures, documentation
screenshots, prepared test caches, and runtime assets were preserved.

## 8. Before-and-after tracked file counts and working-tree size

| Measure | Baseline `773cb85f` | After cleanup |
| --- | ---: | ---: |
| Tracked files | 2,666 | 2,664 (including this report and audit) |
| Tracked content bytes | 190,645,782 | 188,181,154 |
| Working tree size (excluding `.git`) | about 634 MiB | about 631 MiB |
| Files removed | — | 5 |
| Files relocated | — | 38 plans/specs |

Working-tree size remains dominated by ignored local runtime and test caches
(`.bhf-data/`, `.bhf/`, `.pytest_cache/bhf-test-artifacts`). Git object store
size was not reduced because history was not rewritten.

## 9. Remaining cleanup recommendations

- Review `bhf_web/templates/partials/answer.html` and its single test assertion
  for removal in a separately approved change if no external consumer exists.
- Decide whether `frontend/src/data/` should remain a source copy or be
  generated from `bhf_web/static/data/`; keep both until that decision.
- Triage the pre-existing failing tests listed in
  [Phase 5D.7 release acceptance](../archive/implementation-reports/navigation/phase5d7-release-acceptance.md):
  CKL/geography candidate fixture drift, Genesis isolation artifacts, prompt
  and context expectation drift, stale GUI selectors, and local tooling tests.
- Consider archiving the numbered historical Narrative Explorer reports and
  UI-modernization reports after link review; they were retained because many
  research records link to them.
- Follow the separate [worktree, branch, and disk usage audit](git-worktree-disk-audit.md)
  for branch/worktree/Docker cleanup.

## 10. Owner approval requirements

The following actions were not performed and need explicit owner approval:

- Deleting or pruning local branches (121 are merged into `master`; 19 are
  unmerged development branches).
- Removing any registered Git worktree or running `git worktree prune` for the
  26 prunable worktree records.
- Pruning Docker images, containers, or volumes (about 5.9 GB of images and
  13.9 GB of unused local volumes are reclaimable).
- Rewriting Git history to reduce object store size.
- Deleting the prepared test caches in `.pytest_cache/bhf-test-artifacts`.
- Removing ignored legacy directories on the original checkout
  (`bhf_agent/chapter_commentary/`, local job databases).
- Deleting untracked user files such as `freebuff-chat-2026-12-18T17-24-52.287Z.md`
  and the user's local modification to `bhf_web/static/study-companion.js`.

## 11. Verification results

Checks run on the release-candidate worktree after cleanup:

| Check | Result |
| --- | --- |
| `python tools/validate.py framework/` | PASS — 94 modules valid |
| `pytest -q tests/test_scripture_trails_build.py tests/test_project_dependencies.py tests/test_vercel_packaging.py tests/test_commentary_retirement.py` | PASS — 45 passed in 42.65 s |
| Application import and route registration | PASS — 107 routes; Narrative Explorer, Tyndale commentary, retired Commentary, and health routes registered |
| Markdown local-link scan | PASS — 625 Markdown files scanned, 0 broken local links |
| Branch diff scope | Only `docs/`, `.gitignore`, `.dockerignore`, `.vercelignore`, and the removed root kit; no `framework/` or `.bhf-data/` changes |
| Prepared test fixtures | Preserved; no fixture or test-infrastructure change |
| Public projection parity and editorial isolation | Unchanged inputs; Phase 5D.7 verification remains valid; no research or CKL file changed |
| Full regression suite | Not re-run for this documentation/ignore-rule cleanup; Phase 5D.7 results in `docs/archive/implementation-reports/navigation/phase5d7-release-acceptance.md` remain the latest complete run |

Pre-existing failures from Phase 5D.7 are unchanged and not hidden. The
`test_release_path_sanitization.py` failure comes from machine-local paths in
protected historical narrative-audit documents; those documents were not
altered.

## Commits in this cleanup pass

- `chore: ignore local worktrees, agent state, and chat exports`
- `chore: remove orphaned scripture-trails release polish kit`
- `docs: archive historical implementation plans and reorganize docs index`
- `docs: record repository cleanup and worktree disk audit`

No merge, deployment, branch deletion, worktree removal, Docker prune, or
history rewrite was performed.
