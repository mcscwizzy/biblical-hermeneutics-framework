# PLAISIO documentation

PLAISIO is the Bible study workspace built on the Biblical Hermeneutics
Framework (BHF), available at <https://plaisio-bible.vercel.app/>. Narrative
Explorer is the primary evidence-exploration experience, with CKL as the
authoritative reviewed research source.

## Getting started

- [Install and run with Docker](docker.md) — local install, configuration,
  persistent data, and operations.
- [Local development](local-development.md) — setup, databases, tests, and
  package builds.
- [Website and PWA](web-pwa.md) — public beta address, reader workflow,
  installation, and offline behavior.
- [Use with Claude, ChatGPT, or Gemini](how-to-use/claude-chatgpt-gemini.md),
  [local models](how-to-use/local-models.md), and
  [small 7B models](how-to-use/small-models-7b.md).
- [Tyndale Open Study Notes](tyndale-study-notes.md) — active, separately
  attributed notes service and reader.
- [Study Vault Sync](study-vault-sync.md) — personal study record backup and
  optional encrypted sync.

## Application architecture and UX

- [Architecture](architecture.md) — runtime, evidence flow, services, and
  packaging boundaries.
- [Frontend and backend routing](deployment-routing.md) — same-origin and
  split-host deployment configuration.
- [PLAISIO visual identity](brand/plaisio.md) — palette, application icons, and visual acceptance.
- [Study Companion UI modernization roadmap](study-companion-ui-modernization-roadmap.md) —
  follow-on Tyndale integration, Narrative Explorer redesign, and verification.
- [Bible Reader UX Phase 1](bible-reader/phase-1-refinement.md) — Scripture
  typography, verse selection clarity, calm reader controls, and verification.
- [Bible Reader UX Phase 2](bible-reader/phase-2-passage-navigation.md) —
  direct passage references, faster book and chapter navigation, recent
  passages, and reading-position restoration.
- [UI-04 integrated reader acceptance](ui-modernization/ui04/01-integrated-reader-acceptance.md),
  [UI-05 release decision](ui-modernization/ui05/05-release-decision.md),
  [UI-06 UX change report](ui-modernization/ui06/ux-change-report.md),
  [UI-07 reader-first research UX](ui-modernization/ui07/ux-change-report.md),
  and [UI-07A contrast polish](ui-modernization/ui07a/contrast-polish-report.md).
- [PLAISIO navigation reports](navigation/phase5d4-unified-navigation-implementation.md) —
  unified navigation, research library, interactive trails, and release
  acceptance records.
- [Contextual presentation](contextual-presentation.md) and
  [deterministic narration](deterministic_narration.md).

## Research architecture

- [Narrative Explorer](narrative-explorer/README.md) — passage routes,
  evidence navigation, curation inputs, and public research beta labels.
- [Canonical Knowledge Library](canonical_knowledge_library.md) — CKL source,
  authoring, retrieval, and governance.
- [Maps and archaeology](archaeology.md) — catalog, evidence, media rights,
  provenance, and offline behavior.
- [Archaeology data quality audit](archaeology-data-quality-audit-2026-12-17.md)
  and [CKL parent scope integrity audit](ckl-parent-scope-integrity-audit.md).
- [Lexicon architecture](lexicon-architecture.md), [word study](word-study.md),
  and [lexicon sources](lexicon-sources.md).
- [Translation management](translations.md).
- [Philosophy](philosophy.md), [glossary](glossary.md), and
  [framework module specification](module-spec.md).

### PLAISIO research reports

- [Phase 5A research discovery](narrative-explorer/plaisio-phase5a.md) —
  passage discovery usability findings, improvements, coverage gaps, and tests.
- [Phase 5B eligibility report](narrative-explorer/plaisio-phase5b-eligibility-report.md) —
  read-only reason report for the sparse Psalm 82, John 1:1–5, and
  Revelation 1 discovery records.
- [Phase 5C Naked Bible research integration](narrative-explorer/plaisio-phase5c.md) —
  resumable archive inventory workflow, provenance architecture, and current
  completion status.
- [Phase 5D.5A research performance](navigation/phase5d5a-research-performance.md) —
  measured cold-load causes, CKL SQLite index lifecycle, retrieval
  optimizations, and deployment verification.
- [Phase 5D.7 release acceptance](navigation/phase5d7-release-acceptance.md) —
  release-candidate verification, test-infrastructure results, pre-existing
  failures, and limitations.
- [Phase 5D.7B final release verification](navigation/phase5d7b-final-release-verification.md) —
  completed final verification, test-only corrections, Linux-versus-macOS
  comparison, remaining limitations, and release readiness verdict.
- [Naked Bible research rights and retrieval](naked-bible-research-rights-and-retrieval.md).
- [Naked Bible public research beta release report](narrative-explorer/naked-bible-transcript-audit/public-beta/public-beta-release-report.md) —
  public beta counts, excluded observations, remaining limitations, and verification.

### Feedback workflow

- [Contributing guide](../CONTRIBUTING.md#report-a-problem-with-plaisio) — how to
  report application bugs, incorrect Scripture associations, source attribution
  concerns, research inaccuracies, and framework module corrections through
  GitHub Issues.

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

## Editorial and publication workflows

- [Canonical Knowledge Library authoring and review](canonical_knowledge_library.md).
- [NE-9C scholarly relationship curation](narrative-explorer/ne9c-scholarly-curation.md)
  and its [final report](narrative-explorer/ne9c-bulk-curation/final-report.md).
- [NE-7R3 Commentary retirement decision](maintenance/historical-decisions.md).
- [Data retention](bhf-data-retention.md) — what is source data, runtime
  output, and historical evidence.
- [NE-10 evidence discovery audit](narrative-explorer/ne10-evidence-discovery-audit.md)
  and [results](narrative-explorer/ne10-results.md).

## Development and testing

- [Testing guide](../tests/README.md).
- [Test infrastructure performance](testing/test-infrastructure-performance.md) —
  fixture reuse, artifact invalidation, tiers, and measured improvements.
- [Test failure register](testing/test-failure-register.md) — Phase 5D.7A
  failure dispositions, verification, remaining limitations, and owner decisions.
- [Test modernization report](testing/test-modernization-report.md) — Phase
  5D.7A application defect fixes, test/fixture modernization, and observed
  verification results.
- [Tooling reference](../tools/README.md).
- [Examples and sample configurations](../examples/README.md).
- [Compile the lexicon](compile-lexicon.md).
- [Evaluate prompts and models](evals.md).
- [Contributing guide](../CONTRIBUTING.md) and [style guide](style-guide.md).

## Deployment and operations

- [Docker installation and operations](docker.md).
- [Frontend and backend routing](deployment-routing.md).
- [Website and PWA](web-pwa.md).
- [Translation management](translations.md).

## Maintenance and historical archive

- [Repository cleanup report](maintenance/repository-cleanup-report.md).
- [Repository modernization report](maintenance/repository-modernization-report.md) —
  prior cleanup baseline and retention decisions.
- [Worktree, branch, and disk usage audit](maintenance/git-worktree-disk-audit.md).
- [Historical decisions index](maintenance/historical-decisions.md) — Git
  references for major research and architecture milestones.
- [Historical implementation archive](archive/README.md) — dated plans and
  design specifications moved out of the active documentation tree.

## Historical documentation policy

Historical research decisions, CKL methodology, source identities, and
hermeneutical classification rules remain part of the maintained research
record. Superseded implementation reports are moved to the historical archive
or marked as historical snapshots. Git history preserves earlier copies.
