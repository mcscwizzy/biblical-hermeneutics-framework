# PLAISIO documentation

PLAISIO is the public beta Bible study workspace at
<https://plaisio-bible.vercel.app/>, built on the open-source **Biblical
Hermeneutics Framework (BHF)**. The **Canonical Knowledge Library (CKL)** is the
authoritative research library behind Narrative Explorer. See the
[project README](../README.md#plaisio-bhf-and-ckl) for the distinction between
PLAISIO, BHF, and CKL.

## Start here

- [PLAISIO README](../README.md) — public beta address, features, screenshots,
  research coverage, limitations, and acknowledgments.
- [Contributing guide](../CONTRIBUTING.md) — reporting problems and
  contributing to PLAISIO, BHF, documentation, or research.
- [Code of conduct](../CODE_OF_CONDUCT.md) and
  [Governance & Neutrality Charter](../GOVERNANCE.md).
- [Changelog](../CHANGELOG.md) and [citation metadata](../CITATION.cff).

## For users

- [Using the PLAISIO website and PWA](web-pwa.md) — public beta address, reader
  workflow, installation, and offline behavior.
- [Install and run with Docker](docker.md) — local install, configuration,
  persistent data, updates, and operations.
- [Study Vault Sync](study-vault-sync.md) — personal study record backup and
  optional encrypted sync.
- [Tyndale Open Study Notes](tyndale-study-notes.md) — active, separately
  attributed notes service and reader.
- [Word study](word-study.md), [Maps and archaeology](archaeology.md), and
  [Translation management](translations.md).
- [PLAISIO visual identity](brand/plaisio.md) — palette, application icons, and
  visual acceptance.
- [Use BHF prompt profiles with Claude, ChatGPT, or Gemini](how-to-use/claude-chatgpt-gemini.md),
  [local models](how-to-use/local-models.md), and
  [small 7B models](how-to-use/small-models-7b.md).

## For developers

- [PLAISIO architecture](architecture.md) — runtime, evidence flow, services,
  and packaging boundaries.
- [Local build and development](local-development.md) — setup, databases,
  tests, packaging, and maintainer tools.
- [Frontend and backend routing](deployment-routing.md) — same-origin and
  split-host deployment configuration.
- [Website and PWA](web-pwa.md) — hosted, self-hosted, and offline boundaries.
- [UI-07 reader-first research UX](ui-modernization/ui07/ux-change-report.md)
  and [UI-07A contrast polish](ui-modernization/ui07a/contrast-polish-report.md)
  — current reader/Study Companion layout and accessibility checks.
- [Contextual presentation](contextual-presentation.md) and
  [deterministic narration](deterministic_narration.md).
- [Testing guide](../tests/README.md),
  [hybrid browser test strategy](testing/browser-test-strategy.md),
  [Playwright migration register](testing/playwright-migration-register.md),
  [test infrastructure performance](testing/test-infrastructure-performance.md),
  [test failure register](testing/test-failure-register.md), and
  [test modernization report](testing/test-modernization-report.md).
- [Tooling reference](../tools/README.md),
  [examples and sample configurations](../examples/README.md),
  [compile the lexicon](compile-lexicon.md), and
  [local BHF Agent evals](evals.md).
- [Issue templates](../.github/ISSUE_TEMPLATE/) and
  [pull request template](../.github/PULL_REQUEST_TEMPLATE.md).

## For research contributors

- [Philosophy](philosophy.md), [glossary](glossary.md),
  [style guide](style-guide.md), and
  [framework module specification](module-spec.md).
- [Narrative Explorer and PLAISIO research](narrative-explorer/README.md) —
  passage routes, evidence navigation, curation inputs, and public research
  beta labels.
- [Evidence and connection contract](narrative-explorer/03-evidence-and-connection-contract.md)
  — stable evidence identity, source, and connection rules.
- [Canonical Knowledge Library](canonical_knowledge_library.md) — CKL source,
  authoring, retrieval, review states, and governance.
- [NE-9C scholarly relationship curation](narrative-explorer/ne9c-scholarly-curation.md)
  and its [final report](narrative-explorer/ne9c-bulk-curation/final-report.md).
- [NE-10 evidence discovery audit](narrative-explorer/ne10-evidence-discovery-audit.md)
  and [results](narrative-explorer/ne10-results.md).
- [Naked Bible research rights and retrieval](naked-bible-research-rights-and-retrieval.md)
  and the [public beta release report](narrative-explorer/naked-bible-transcript-audit/public-beta/public-beta-release-report.md)
  and [community beta coverage report](narrative-explorer/naked-bible-transcript-audit/community-beta/community-beta-coverage-report.md)
  and [Phase 6C release acceptance](narrative-explorer/naked-bible-transcript-audit/community-beta/community-beta-release-acceptance.md).
- [Phase 6F research discovery and readability report](archive/implementation-reports/navigation/phase6f-research-discovery-refinement.md)
  — passage-aware Explore research, simpler disclosures, mobile/PWA readability,
  and acceptance evidence.
- [Maps and archaeology](archaeology.md),
  [archaeology data quality audit](archaeology-data-quality-audit-2026-12-17.md),
  and [CKL parent scope integrity audit](ckl-parent-scope-integrity-audit.md).
- [Lexicon architecture](lexicon-architecture.md),
  [lexicon sources](lexicon-sources.md), [word study](word-study.md), and
  [translation management](translations.md).
- [Data retention](bhf-data-retention.md) — what is source data, runtime
  output, and historical evidence.

### Evidence depth records

- [ED-1A Evidence Depth audit](evidence-depth/ed1a/01-current-inventory.md) —
  current CKL baseline, evidence-depth methodology, chapter coverage, research
  backlog, ten pilots, and the proposed ED-1B transaction.
- [ED-1B](evidence-depth/ed1b/README.md), [ED-1C](evidence-depth/ed1c/README.md),
  [ED-2A](evidence-depth/ed2a/README.md),
  [ED-2 master](evidence-depth/ed2-master/README.md),
  [ED-3](evidence-depth/ed3/README.md), [ED-4](evidence-depth/ed4/README.md),
  [ED-5](evidence-depth/ed5/README.md), [ED-6](evidence-depth/ed6/README.md),
  and [ED-7](evidence-depth/ed7/README.md).
- [CKL enrichment progress](evidence-depth/ckl-enrichment/README.md).

## For maintainers

- [Security policy](../SECURITY.md) — private vulnerability reporting and safe
  testing scope.
- [Production security architecture](security/production-security-architecture.md)
  — runtime gates, security headers, request limits, PWA caching, packaging,
  and CI boundaries.
- [Phase 6D security findings](security/phase6d-security-findings.md) —
  prioritized audit findings, fixes, verification, and owner actions.
- [Contributing guide](../CONTRIBUTING.md) — feedback workflow, module rules,
  documentation rules, and release checks.
- [Governance & Neutrality Charter](../GOVERNANCE.md) and
  [Code of Conduct](../CODE_OF_CONDUCT.md).
- [Historical decisions index](maintenance/historical-decisions.md) — Git
  references for major research and architecture milestones, including NE-7R3
  Commentary retirement, NE-9C, NE-10, and immutable release tags.
- [Phase 6B repository and documentation audit](maintenance/phase6b-repository-documentation-audit.md)
  — what was updated, archived, removed, and retained in this modernization pass.
- [Release management](release-management.md) — protected preview and master
  branches, pull request checks, mandatory full regression, fail-closed
  production release gate, Dependabot targeting, and Vercel deployment policy.
- [Repository rename audit](maintenance/plaisio-repository-rename-audit.md)
  — post-rename integration checks, updated references, and retained references
  for `mcscwizzy/plaisio`.
- [Repository cleanup report](maintenance/repository-cleanup-report.md),
  [repository modernization report](maintenance/repository-modernization-report.md),
  [repository cleanup preflight](maintenance/repository-cleanup-preflight.md),
  and [worktree, branch, and disk usage audit](maintenance/git-worktree-disk-audit.md).
- [Historical implementation archive](archive/README.md) — superseded plans,
  design specifications, and completed implementation/acceptance reports.
- [Release and packaging workflow](local-development.md#python-package) and
  [data retention](bhf-data-retention.md).

## Historical archive and documentation policy

The [historical archive](archive/README.md) holds superseded planning material
and [completed implementation reports](archive/implementation-reports/README.md).
Git history preserves earlier copies and original paths. Historical research
decisions, CKL methodology, source identities, evidence records, and
hermeneutical classification rules remain part of the maintained research
record and are not moved into the archive. Archive files are dated snapshots:
commands, paths, and phase names inside them describe the state when they were
written.
