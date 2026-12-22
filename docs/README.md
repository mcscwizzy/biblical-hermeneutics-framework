# BHF documentation

PLAISIO is the Bible study workspace built on the Biblical Hermeneutics Framework (BHF).
Narrative Explorer is the primary evidence-exploration experience, with CKL as
the authoritative reviewed research source.

## Use PLAISIO

- [PLAISIO visual identity](brand/plaisio.md) — palette, application icons, and visual acceptance.
- [Website and PWA](web-pwa.md) — reader workflow, installation, and
  offline behavior.
- [Study Companion UI modernization roadmap](study-companion-ui-modernization-roadmap.md) —
  follow-on Tyndale integration, Narrative Explorer redesign, and verification.
- [UI-07 reader-first research UX report](ui-modernization/ui07/ux-change-report.md) —
  design summary and before/after browser captures.
- [Bible Reader UX Phase 1](bible-reader/phase-1-refinement.md) — Scripture
  typography, verse selection clarity, calm reader controls, and verification.
- [Bible Reader UX Phase 2](bible-reader/phase-2-passage-navigation.md) —
  direct passage references, faster book and chapter navigation, recent
  passages, and reading-position restoration.
- [Docker](docker.md) — local install, configuration, persistent data, and
  operations.
- [Local development](local-development.md) — setup, databases, tests, and
  package builds.
- [Frontend and backend routing](deployment-routing.md) — same-origin and
  split-host deployment configuration.
- [Study Vault Sync](study-vault-sync.md) — personal study record backup and
  optional encrypted sync.
- [Tyndale Open Study Notes](tyndale-study-notes.md) — active, separately
  attributed notes service and reader.

## Understand BHF

- [Architecture](architecture.md) — runtime, evidence flow, services, and
  packaging boundaries.
- [Narrative Explorer](narrative-explorer/README.md) — passage routes,
  evidence navigation, and curation inputs.
- [PLAISIO Phase 5A research discovery](narrative-explorer/plaisio-phase5a.md) —
  passage discovery usability findings, improvements, coverage gaps, and tests.
- [PLAISIO Phase 5C Naked Bible research integration](narrative-explorer/plaisio-phase5c.md) —
  resumable archive inventory workflow, provenance architecture, and current completion status.
- [PLAISIO Phase 5B eligibility report](narrative-explorer/plaisio-phase5b-eligibility-report.md) —
  read-only reason report for the sparse Psalm 82, John 1:1–5, and
  Revelation 1 discovery records.
- [PLAISIO Phase 5D.5A research performance](navigation/phase5d5a-research-performance.md) —
  measured cold-load causes, CKL SQLite index lifecycle, retrieval optimizations,
  and deployment verification.
- [PLAISIO Phase 5D.7 release acceptance](navigation/phase5d7-release-acceptance.md) —
  release-candidate verification, test-infrastructure results, pre-existing
  failures, and limitations.
- [Canonical Knowledge Library](canonical_knowledge_library.md) — CKL source,
  authoring, retrieval, and governance.
- [ED-1A Evidence Depth audit](evidence-depth/ed1a/01-current-inventory.md) —
  current CKL baseline, evidence-depth methodology, chapter coverage, research
  backlog, ten pilots, and the proposed ED-1B transaction.
- [ED-1C Evidence Discoverability](evidence-depth/ed1c/README.md) — reproduced
  inventory, reader-path findings, desktop/mobile acceptance, and remaining
  discoverability backlog.
- [ED-4 Research Quality](evidence-depth/ed4/README.md) — retrieval quality,
  human scholarly review workflow, provenance, compatibility, and reader
  acceptance.
- [ED-6 Reader Discovery Pilot](evidence-depth/ed6/README.md) — participant
  protocol, local data toolkit, live reader readiness, and independent review
  kickoff.
- [ED-7 Reader-First Research Cleanup](evidence-depth/ed7/README.md) — source
  audit, presentation policy, browser evidence, and validation record.
- [Maps and archaeology](archaeology.md) — catalog, evidence, media rights,
  provenance, and offline behavior.
- [Lexicon architecture](lexicon-architecture.md), [word study](word-study.md),
  and [lexicon sources](lexicon-sources.md).
- [Translation management](translations.md).
- [Philosophy](philosophy.md), [glossary](glossary.md), and
  [framework module specification](module-spec.md).
- [Data retention](bhf-data-retention.md) — what is source data, runtime
  output, and historical evidence.
- [Historical decisions index](maintenance/historical-decisions.md) — Git
  references for major research and architecture milestones.

## Develop and maintain

- [Tooling reference](../tools/README.md).
- [Testing guide](../tests/README.md).
- [Test infrastructure performance](testing/test-infrastructure-performance.md) —
  fixture reuse, artifact invalidation, tiers, and measured improvements.
- [Examples and sample configurations](../examples/README.md).
- [Compile the lexicon](compile-lexicon.md).
- [Contributing guide](../CONTRIBUTING.md) and [style guide](style-guide.md).
- [Repository cleanup report](maintenance/repository-cleanup-report.md).

Historical research decisions, CKL methodology, source identities, and
hermeneutical classification rules remain part of the maintained research
record. Superseded implementation reports are removed from the current docs
tree or marked as historical snapshots; Git history preserves earlier copies.
