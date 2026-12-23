# Phase 6B — PLAISIO Repository and Documentation Modernization Audit

Date: 2026-12-23

Branch: `plaisio-phase6b-repository-documentation-modernization`

Base: `docs/plaisio-public-beta` at `86f047cf` (includes documentation commits
`97c3ef1b` and `86f047cf` on top of merged public beta `6debf7a9`)

Public beta: <https://plaisio-bible.vercel.app/>

This pass modernized the repository presentation and documentation for the
PLAISIO public beta. It introduced no application features, changed no CKL
objects, curations, scholarly claims, publication eligibility, database
schemas, APIs, package names, or storage keys, and preserved all active
validation and regression workflows, Tyndale attribution, and the retired
`/api/bhf-commentary` HTTP 410 routes. No merge or deployment was performed.

## 1. Audit scope and method

- Reviewed all root-level documentation (`README.md`, `CONTRIBUTING.md`,
  `CHANGELOG.md`, `CITATION.cff`, `AGENTS.md`, `CODE_OF_CONDUCT.md`,
  `GOVERNANCE.md`, licenses), `.github/` templates and workflows, and the
  `docs/` tree (491 Markdown files before this pass).
- Traced incoming references from Markdown, Python, JavaScript, tests, tools,
  scripts, packaging, and workflows before moving any file.
- Checked packaging inputs (`pyproject.toml`, `MANIFEST.in`, `Dockerfile`,
  `vercel.json`, ignore files), active workflows, and retained provenance
  allowlists.
- Verified that archived files were completed implementation/acceptance/
  performance or research-pilot reports rather than active research inputs,
  runtime resources, tests, or current guides.
- Preserved third-party attribution and licenses for Tyndale Open Study Notes,
  Bible translations, lexical sources, archaeology/media sources, and the Naked
  Bible Podcast archive.

## 2. Summary of decisions

| Action | Scope | Rationale |
| --- | --- | --- |
| Updated | Root docs, docs index, audience guides, archive indexes, citation, changelog, PR/issue templates, selected maintained docs | Complete PLAISIO public-facing rebranding; distinguish PLAISIO (application), BHF (framework), and CKL (research library); fix stale references to retired generated BHF Commentary; organize docs by audience. |
| Added | 4 public beta screenshots in `docs/screenshots/`; 4 public beta issue forms and `config.yml`; archive implementation-reports index; this audit | Representative current public beta visuals; accurate feedback workflow; structured archive navigation; audit record. |
| Archived | 191 completed report, screenshot, and audit files moved with `git mv` into `docs/archive/implementation-reports/` | Historical value and provenance retained out of the active documentation tree; all relative Markdown links updated. |
| Removed | 0 tracked files; empty directories left by moves removed; 0 research/CKL/scholarly files changed | Conservative cleanup: no file was deleted solely for appearing unused. Local ignored artifacts were left untouched. |
| Retained | Active workflows, CKL/NE-9C/NE-10/Naked Bible/evidence-depth/-provenance inputs, NE-7R3 records, Tyndale service, retired 410 routes, UI-07/UI-07A test screenshot directories, historical/unreferenced utilities pending owner decision | Active consumers, test/CI references, provenance, compatibility, or uncertainty documented below. |

## 3. Documentation and repository updates

### Public presentation and rebranding

- `README.md`: added project mission; explicit PLAISIO/BHF/CKL distinction
  table; representative public beta screenshots captured from
  <https://plaisio-bible.vercel.app/> on 2026-12-23; consolidated research
  coverage (687 CKL records across 18 categories plus the Naked Bible public
  beta counts); a dedicated public beta limitations section; feedback and
  contribution links; audience documentation entry points; repository map; and
  acknowledgments for Tyndale, the Naked Bible Podcast, translations, lexical
  data, places/archaeology sources, and open-source software.
- `docs/README.md`: reorganized around **Start here**, **For users**, **For
  developers**, **For research contributors**, and **For maintainers**, with a
  historical archive policy section.
- `docs/screenshots/`: added `bible-reader.png`, `study-companion.png`,
  `explore.png`, and `research-trails.png`. Captions describe the public beta
  state shown; no screenshot claims unavailable functionality.
- Completed PLAISIO wording in maintained public docs including
  `docs/web-pwa.md`, `docs/docker.md`, `docs/local-development.md`,
  `docs/deployment-routing.md`, `docs/word-study.md`, `docs/compile-lexicon.md`,
  `docs/archaeology.md`, `docs/tyndale-study-notes.md`,
  `docs/bhf-data-retention.md`, `tests/README.md`, `tools/README.md`, and
  `examples/README.md`. BHF remains named where it is the framework/method;
  internal package names were not renamed.
- Corrected an abandoned-feature reference in `docs/tyndale-study-notes.md`
  that described generated BHF Commentary / BHF Context as current; it now
  states that generated BHF Commentary is retired and its old routes return
  HTTP 410, while Tyndale remains active.
- Updated `docs/narrative-explorer/README.md` current records/reader links to
  UI-07/UI-07A and the historical implementation-reports archive.
- Updated titles/intros where BHF was describing the application:
  `AGENTS.md`, `CODE_OF_CONDUCT.md`, `GOVERNANCE.md`, `CHANGELOG.md`,
  `CITATION.cff`, `docs/archaeology-data-quality-audit-2026-12-17.md`,
  `docs/evals.md`, `docs/ui-modernization/ui07/ux-change-report.md`, and
  `docs/canonical_knowledge_library.md`.

### Community, contribution, citation, and templates

- `CONTRIBUTING.md`: added PLAISIO/BHF/CKL roles, docs index link, and
  conditional PR checklist coverage for app, docs, research/CKL, and BHF module
  work; retained the public beta feedback workflow and privacy guidance.
- `.github/PULL_REQUEST_TEMPLATE.md`: replaced the BHF-module-only checklist
  with PLAISIO app/docs/research/tooling/module options, sources, conditional
  verification checklists, retention boundaries, and review notes.
- `.github/ISSUE_TEMPLATE/`: added `app-bug.yml`,
  `scripture-association.yml`, `source-attribution.yml`,
  `research-inaccuracy.yml`, and `config.yml`; clarified the existing tooling
  and BHF module templates. The four public beta forms match the forms in the
  stabilization branch commit `c26a9a51` so the docs/feedback links are true.
- `CITATION.cff`: updated title, type, abstract, authors name, keywords,
  license (MIT for code; CC BY 4.0 content and third-party licenses documented
  in the abstract/README), version `0.2.0`, release date `2026-07-14`, and
  public application URL while keeping the repository code URL.
- `CHANGELOG.md`: added the Phase 6B modernization and archival entries under
  `[Unreleased]`.

### Link updates and reference fixes

- Rewrote relative Markdown links in 23 files affected by relocation, including
  active NE-10 and NE-7R3 records and archived reports.
- Updated maintained plain path references in repository cleanup/testing
  records and `scripts/audit_narrative_explorer_coverage.py` default output so
  regenerated coverage audits target the archived path.
- Updated `docs/maintenance/historical-decisions.md`,
  `docs/maintenance/repository-cleanup-report.md`, and
  `docs/testing/test-failure-register.md` for archive paths.
- Left historical baseline paths in
  `docs/maintenance/repository-cleanup-inventory.csv` unchanged because that CSV
  records the inventory at its baseline commit; Git history and the archive
  README explain old paths.

## 4. Archived materials

All moves used `git mv`; original paths remain in Git history. The structured
index is [docs/archive/implementation-reports/README.md](../archive/implementation-reports/README.md).

| Original location | Archive location | Files | Basis |
| --- | --- | ---: | --- |
| `docs/navigation/` (7 reports + 23 screenshots) | `docs/archive/implementation-reports/navigation/` | 30 | Completed Phase 5D.3–5D.7B navigation, research-library, trails, performance, and release acceptance reports; superseded by current guides and UI-07/UI-07A. |
| `docs/narrative-explorer/` selected reports and audits | `docs/archive/implementation-reports/narrative-explorer/` | 130 | Completed NE-2 through NE-8, NE-A2, NE-11A/B/D/E/G/H/I, connection/coverage audits, UI-03, Vercel bundle, and PLAISIO Phase 5A/5B/5C reports. Verified no active code/test/CI consumer. |
| `docs/ui-modernization/ui04`, `ui05`, `ui06` | `docs/archive/implementation-reports/ui-modernization/` | 28 | Completed UI-04 integrated acceptance, UI-05 release decision, UI-06 geography UX report and screenshots. |
| `docs/bible-reader/` | `docs/archive/implementation-reports/bible-reader/` | 2 | Completed reader UX Phases 1 and 2 implementation reports. |
| `docs/study-companion-ui-modernization-roadmap.md` | `docs/archive/implementation-reports/study-companion-ui-modernization-roadmap.md` | 1 | Superseded roadmap; UI-07/UI-07A remain active and tested. |
| **Total** | | **191** | |

### Intentionally retained in place

- `docs/narrative-explorer/ne7r3/` — current NE7R3 retirement decision,
  fingerprint, package, regression, and performance records referenced by
  maintained docs/history.
- `docs/narrative-explorer/ne9c-bulk-curation/` and `ne9c-scholarly-curation.md`
  — read-only curation state/decisions/final report used by tests, tools, and
  runtime inputs; untouched.
- `docs/narrative-explorer/ne10-evidence-discovery-audit.md` and
  `ne10-results.md` — accepted NE-10 provenance records referenced by
  historical decisions; untouched.
- `docs/narrative-explorer/naked-bible-transcript-audit/` — active audit inputs,
  public beta artifact sources, and immutable historical evidence referenced by
  tools/tests; untouched.
- `docs/narrative-explorer/03-evidence-and-connection-contract.md` — current
  evidence/connection contract referenced by active research records.
- `docs/evidence-depth/` (236 files) — research provenance and evidence records
  referenced by CKL object notes, tests, and tools; untouched.
- `docs/ui-modernization/ui07/` and `ui07a/` — current UX reports and screenshot
  directories read by GUI regression tests; retained.
- `docs/testing/` — current test infrastructure/register/modernization guides
  linked from `tests/README.md`; retained as developer docs.

## 5. Obsolete scripts, files, and abandoned references audit

No tracked script, tool, or data file was deleted. The following candidates were
inspected for imports, tests, CI/workflow references, packaging, and historical
significance, and were retained:

| Candidate | Finding | Decision |
| --- | --- | --- |
| `scripts/run_gui_tests.sh` | No references in code, tests, workflows, or docs; convenience wrapper around GUI pytest; Docker Compose workflow is documented instead. | Retain pending owner review; historical local convenience, not in packaging/CI. |
| `scripts/benchmark_narrative_explorer_ne10.py` | No active references; one-off NE-10 startup/payload benchmark. | Retain as historical benchmark provenance. |
| `scripts/generate_canonical_placeholders.py` | No references; CKL placeholder generator from initial population. | Retain; CKL generation history and possible reproduction context; do not rerun without curation review. |
| `scripts/populate_wave4_canonical_content.py` | No references; wave-4 CKL population script dated 2026-07-16. | Retain; CKL generation history; do not rerun without curation review. |
| `tools/benchmark_ckl_storage.py` | No active references; CKL storage benchmark utility. | Retain; utility documented by tooling category, no verified replacement. |
| `tools/repair_asv_passage_boundary.py` | No active references; one-off applied Psalm 19:14 ASV repair; boundary regression remains in `tests/test_asv_passage_boundary.py` via `tools/asv_boundary_audit.py`. | Retain for repair provenance/reproducibility; do not delete an applied data-repair record. |
| `bhf_web/templates/partials/answer.html` | Referenced only by a static assertion in `tests/test_web_app.py`; no route currently renders it. | Retain; prior cleanup documented owner review and a test still asserts it. |
| `frontend/src/data/` | Overlaps `bhf_web/static/data/` (runtime copy) but includes validators/index modules and is read by tests. | Retain both until a sync/build ownership decision exists. |
| `.bhf-data/` allowlisted provenance | Genesis G0–G6C evidence trees, corrective attestation, and renderer-qualification handoff are tracked intentionally; workflow `export-sol-qualification-artifact.yml` packages handoff inputs. | Preserve; excluded from normal runtime/packaging bundles. |
| `.github/workflows/export-sol-qualification-artifact.yml` and `commentary-v1.2-freeze.yml` | Active/high-value retained workflows; freeze pinned to immutable `f02122ee…`. | Preserve unchanged. |
| Local ignored state (`unused-study.sqlite`, `.bhf/`, `.bhf-data` local DBs, `.pytest_cache/`, `logs/`, `dist/`, `build/`, `.freebuff/`, `plaisio-source-cache/`, `biblical_hermeneutics_framework.egg-info/`) | Untracked/ignored local artifacts, some pre-existing user state. | Not committed and not deleted. |
| Retired BHF Commentary references | Active docs correctly describe HTTP 410 compatibility; stale "BHF Context" active wording found only in `docs/tyndale-study-notes.md` and corrected. | Preserve Tyndale modules and retired 410 routes; no generation payloads restored. |

## 6. GitHub repository metadata and community profile review

Reviewed on 2026-12-23 with `gh repo view` and the GitHub community profile API:

- **Description:** `PLAISIO — Scripture in context. A Bible study workspace
  built on the open-source Biblical Hermeneutics Framework.` Accurate; retained.
- **Homepage:** `https://plaisio-bible.vercel.app/` Accurate; retained.
- **Topics:** were empty; updated on the repository to `plaisio`, `bible`,
  `bible-study`, `biblical-hermeneutics`, `canonical-knowledge-library`,
  `narrative-explorer`, `fastapi`, `pwa`, `digital-humanities`, and `open-source`.
- **Community profile:** listed README, CONTRIBUTING, CODE_OF_CONDUCT, LICENSE,
  and PR template with health 85%; issue-template detection was null on the
  default branch at review time. This branch adds `config.yml` plus seven issue
  forms (four new public beta feedback forms and the three existing tooling and
  BHF module forms, with updated descriptions) so the profile is complete after
  merge. No GitHub Discussions or security-policy change was made.

## 7. Verification results

| Check | Result |
| --- | --- |
| Markdown local-link scan (all 645 repository Markdown files) | PASS — 898 local links checked, 0 missing |
| YAML parse of issue templates, `config.yml`, and `CITATION.cff` | PASS — all parsed as mappings |
| `python tools/validate.py framework/` | PASS — `OK — 94 module(s) valid.` |
| Packaging/dependency/docs/route regression batch: `tests/test_project_dependencies.py`, `test_vercel_packaging.py`, `test_vercel_ckl_index.py`, `test_public_cache.py`, `test_commentary_retirement.py`, `test_release_path_sanitization.py`, `test_narrative_explorer_coverage_audit.py`, `test_naked_bible_public_beta.py` | PASS — 45 passed, 1 warning in 4.39 s |
| Deployment/Tyndale batch: `tests/test_tyndale_vercel_provisioning.py`, `test_vercel_startup.py` | PASS — 14 passed in 3.35 s |
| `git diff --check` | PASS — exit 0 |
| Public beta availability during pass | `HEAD https://plaisio-bible.vercel.app/` returned 200; `/api/health` returned `{"status":"ok","service":"bhf-web"}` |
| Scope check | No changes to `framework/`, `.bhf-data/`, CKL/curation/scholarly records, application code, APIs, schemas, storage keys, active workflows, or deployment configuration |
| Full regression suite and full GUI suite | Not run for this documentation/archive/template-only pass; existing targeted route, packaging, PWA-cache, retirement, public beta artifact, and docs checks passed |

Screenshots were captured from the live public beta with headless Chrome on
2026-12-23; no application UI code was changed or newly verified by this pass.
`git status` contains only the intended documentation, screenshot, template,
archive, and script-default edits; no generated databases or local study data
were added.

## 8. Delivery notes

- Committed on focused branch `plaisio-phase6b-repository-documentation-modernization`
  and pushed to GitHub for review.
- The branch contains `docs/plaisio-public-beta` commits `97c3ef1b` and
  `86f047cf` from open PR #105, so the new pull request includes and supersedes
  that documentation PR. PR #105 can be closed when this PR is accepted.
- The stabilization branch `plaisio-phase6b-public-beta-stabilization`
  (`c26a9a51`) carries separate app/UI and framework-module changes. Its four
  public beta issue forms are identical to the ones added here; coordinate merge
  order to avoid duplicate review. No application code from that branch was
  included here.
