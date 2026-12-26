# Changelog

All notable changes to PLAISIO and the Biblical Hermeneutics Framework (BHF)
are documented here. PLAISIO is the Bible study workspace; BHF is the
underlying hermeneutical framework; the Canonical Knowledge Library (CKL) is
the authoritative research library.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Versioning is two-level for the framework: this file tracks the **framework**
version (also in [`VERSION`](VERSION)); each module additionally carries its own
`version` in frontmatter. See [`docs/architecture.md`](docs/architecture.md#versioning).

## [Unreleased]

### Added

- **Phase 6B repository and documentation modernization** — organized the
  [documentation index](docs/README.md) for users, developers, research
  contributors, and maintainers; added mission, PLAISIO/BHF/CKL distinctions,
  representative public beta screenshots, research coverage, beta limitations,
  and acknowledgments to the [README](README.md); added public beta issue forms
  and refreshed the pull request template and citation metadata; and recorded
  the repository audit.
- **PLAISIO public beta** — public launch at <https://plaisio-bible.vercel.app/>,
  with the Bible reader, Study Companion and Dig Deeper, unified Research
  Library, interactive research trails, Naked Bible Podcast public research
  beta (334 AI-assisted public beta observations from 306 episodes across 14
  trails, clearly labeled as not formally reviewed scholarship), personal notes and highlights,
  and installable PWA offline support.
- **PLAISIO documentation** — public README, docs index, architecture,
  contributing feedback workflow, and PWA guidance now describe PLAISIO, the
  public beta address, and the Naked Bible public research beta labels.
- **Scripture Trails standalone plugin pipeline**: added a deterministic,
  source-tracked build for a skills-only conversational Bible exploration
  plugin, with modular BHF references, ZIP validation, checksum generation,
  manual behavior evaluations, and a focused CI workflow. The plugin has no
  BHF service runtime dependency.
- **Unified documentation set**: added a task-oriented documentation index,
  current answer-flow and component diagrams, a complete Docker lifecycle
  guide, a source-build guide, and hosted website/PWA usage and offline-boundary
  documentation.
- **CKL Bible-book record metadata**: the 66 book records now carry book-level authorship, date-range, original-audience, historical-setting, genre, structure, thematic, canonical-placement, key-entity, interpretive-dispute, and primary-source fields so the book layer can be searched and ranked with consistent metadata.
- **CKL wave 3 content population**: the people, places, events, and institutions families now carry deterministic profile-based content, explicit scripture references, and populated relationship links so the core narrative and institutional layer can be searched before model calls.
- **CKL wave 4 content population**: the theology, themes, prophecy, word studies, and archaeology families are now fully populated with deterministic summaries, scriptural anchors, review metadata, and relationship links; the FAQ bridge layer remains complete.

### Changed

- **Mobile reader refinement** — added a compact two-row mobile reader toolbar,
  scroll-aware header and toolbar hiding with interaction locks, and local
  reading-appearance controls with persistence. Refreshed the reader shell
  assets to `20261225reader2` (`reader-gesture.js` to `20261225reader1`), moved
  the service-worker shell cache to `v79`, and kept bounded
  `bhf.map-service:v2:` local storage with legacy cache cleanup and
  blocked-storage tolerance.
- Completed the repository rename integration audit for `mcscwizzy/plaisio`:
  updated active repository URLs in documentation, citation metadata, issue
  templates, plugin metadata, feedback links, and tests; preserved historical
  records, package compatibility names, CKL provenance, and the production
  domain; recorded findings in the
  [repository rename audit](docs/maintenance/plaisio-repository-rename-audit.md).
- Moved verified superseded implementation, acceptance, and research-pilot
  reports into the structured [historical archive](docs/archive/implementation-reports/README.md)
  and updated relative links; active NE-7R3, NE-9C, NE-10, Naked Bible public
  beta, evidence-depth, and research provenance records remain in place.
- Removed completed repair plans, implementation prompts, and the superseded
  dated AI-flow audit from the maintained documentation; Git history retains
  those records.

## [0.2.0] — 2026-07-14

### Added

- **Packaging and release plumbing for CKL**: the repository now ships a
  `pyproject.toml`/wheel build for the agent core plus CKL inventory, includes
  the CKL JSON payload in release artifacts, exposes a `ckl-version` command
  (also `python -m framework.canonical_library`), and verifies the built wheel
  in CI before release.
- **Prerequisite modules for the Book-layer expansion** (method only,
  denomination-neutral): `language.hebrew` (Biblical Hebrew and Aramaic, paired
  with `language.greek`); `genre.law` (legal/covenant material, the eighth genre
  named by `core.genre-awareness`); and four Context modules —
  `context.israelite-monarchy`, `context.exile-and-restoration`,
  `context.greco-roman-world`, and `context.wisdom-tradition` — supplying
  background reused across the remaining canonical books. The `scholar` profile
  now foregrounds all of them.
- **Book modules** (hermeneutic profiles, the top framework layer):
  `book.genesis`, `book.psalms`, `book.matthew`, `book.revelation`, and a
  rewritten `book.romans`. Each assumes Core/Genre/Context/Language are already
  loaded and specializes — teaching what to notice and what questions to ask,
  not what the book means. Method only; denomination-neutral.
- **Torah Book modules** completing the Pentateuch: `book.exodus`,
  `book.leviticus`, `book.numbers`, and `book.deuteronomy` (joining
  `book.genesis`). Each is a hermeneutic profile keyed to the book's mix of
  narrative, law, and ritual; method only, denomination-neutral.
- **General Epistles Book modules** (8): `book.hebrews` (homiletic; temple,
  heavy intertextuality), `book.james` (epistle + wisdom; honor-shame),
  `book.1-peter`, `book.2-peter`, `book.jude`, `book.1-john`, `book.2-john`, and
  `book.3-john`. This **completes the Book layer for all 66 canonical books.**
  Jude's use of extra-canonical Jewish tradition (1 Enoch, the Moses tradition)
  is presented as an observation whose bearing on canon/inspiration "is read
  differently across traditions and is not settled here"; the Petrine/Pastoral/
  Johannine authorship and Jude–2 Peter relationship questions are likewise left
  to the reader.
- **Pauline Book modules** (12): `book.1-corinthians`, `book.2-corinthians`,
  `book.galatians`, `book.ephesians`, `book.philippians`, `book.colossians`,
  `book.1-thessalonians`, `book.2-thessalonians`, `book.1-timothy`,
  `book.2-timothy`, `book.titus`, and `book.philemon` (joining the existing
  `book.romans`). All primary `genre.epistle`, wired to the Greco-Roman social
  world (`context.greco-roman-world`, `context.roman-empire`,
  `context.patronage`, `context.honor-shame`), `language.greek`, and
  `core.intertextuality`; Galatians foregrounds `context.second-temple-judaism`.
  Authorship debates (Ephesians, Colossians, 2 Thessalonians, the Pastorals) are
  presented as approaches to weigh, not verdicts to assume; Philemon centers the
  ancient slavery/patronage setting. Conclusions left to the reader.
- **Gospels & Acts Book modules** (4): `book.mark`, `book.luke`, `book.john`
  (primary `genre.gospel`, joining the existing `book.matthew`), and `book.acts`
  (primary `genre.narrative`). All wired to `context.second-temple-judaism`,
  `context.roman-empire`/`context.greco-roman-world`, `language.greek`, and
  `core.intertextuality`. John is treated on its own distinctive terms (signs,
  discourses, "I am" sayings) rather than as a Synoptic variant; Luke and Acts
  are presented as the two-volume Luke–Acts, with Acts flagging the
  description-versus-prescription question.
- **Minor Prophets Book modules** (12): `book.hosea`, `book.joel`, `book.amos`,
  `book.obadiah`, `book.jonah`, `book.micah`, `book.nahum`, `book.habakkuk`,
  `book.zephaniah`, `book.haggai`, `book.zechariah`, and `book.malachi`. Primary
  `genre.prophecy` (most with `genre.poetry`), wired to `context.israelite-monarchy`
  (pre-exilic) or `context.exile-and-restoration` (post-exilic) by setting.
  Exceptions per design: `book.jonah` is primary `genre.narrative` (prophetic
  story carried by irony); `book.zechariah` adds `genre.apocalyptic` for its
  night-visions. Joel's and Obadiah's debated dates are held loosely. All
  reference `core.intertextuality`.
- **Major Prophets Book modules** (5): `book.isaiah`, `book.jeremiah` (prophecy +
  poetry; monarchy into exile), `book.lamentations` (poetry, not prophecy —
  communal lament over the fallen city), `book.ezekiel` (prophecy + apocalyptic;
  exile, temple), and `book.daniel` (apocalyptic + narrative; exile, Second
  Temple). All reference `core.intertextuality` and note the Aramaic portions
  where relevant (Daniel). Contested matters — Isaiah's composition and the
  Servant songs, Daniel's date, Ezekiel's closing temple vision — presented via
  the major approaches with the conclusion left to the reader.
- **Wisdom Book modules** (4): `book.job`, `book.proverbs`, `book.ecclesiastes`
  (all primary `genre.wisdom`), and `book.song-of-songs` (primary
  `genre.poetry`). Each draws on the new `context.wisdom-tradition` and reads the
  book within the tradition's internal debate. Contested matters — the speakers'
  standing in Job, the limits of a proverb, the sense of *hevel*, and above all
  the major interpretive approaches to the Song of Songs (human love poetry vs.
  allegory vs. drama) — are presented as approaches to argue, not presupposed.
- **Historical Books Book modules** (12): `book.joshua`, `book.judges`,
  `book.ruth`, `book.1-samuel`, `book.2-samuel`, `book.1-kings`, `book.2-kings`,
  `book.1-chronicles`, `book.2-chronicles`, `book.ezra`, `book.nehemiah`, and
  `book.esther`. All primary `genre.narrative`, drawing on the new
  `context.israelite-monarchy` and `context.exile-and-restoration` modules as
  each book's setting requires. Method only, denomination-neutral; sensitive
  material (conquest/ḥerem, the separation texts in Ezra–Nehemiah, the violence
  and divine silence in Esther) is handled by presenting the major approaches
  and leaving the conclusion to the reader.
- **Context layer** (`framework/context/`): a category for historical, cultural,
  and literary background reusable across books and genres. New modules:
  `context.ancient-near-east`, `context.second-temple-judaism`, `context.temple`,
  `context.covenant`, and `context.honor-shame` (joining the migrated
  `context.roman-empire` and `context.patronage`). Method only — they teach what
  questions to ask about the world behind the text, not what a passage concludes.
- **`scholar` profile** — full-depth assembly (all core, genre, and context
  modules plus `language.greek`) for frontier models with large context windows.
- **Genre modules** completing the set of seven: `genre.narrative`,
  `genre.poetry`, `genre.wisdom`, `genre.prophecy`, `genre.gospel`, and
  `genre.apocalyptic` (joining the existing `genre.epistle`). Each follows the
  genre template and `genre.epistle`'s structure: how the genre communicates,
  common misreadings, and uncertainty handling — method only, no doctrine.
- **Core module `core.genre-awareness`** — identify literary genre before
  interpreting (the universal reflex; depth stays in the `genre/` modules).
- **Core module `core.intertextuality`** — recognize where a text quotes,
  alludes to, or develops earlier Scripture, framed as literary observation
  (a neutral reframing of the proposed "Scripture interprets Scripture"; the
  doctrinal canonical-unity assumption was deliberately not adopted).
- Optional `order` frontmatter field: a within-type sequencing hint so the
  composed prompt follows a hermeneutical workflow instead of alphabetical id
  order. Composition now sorts by `(type, order, id)`.

### Changed

- `load_framework_version()` now prefers installed distribution metadata and
  falls back to the repository `VERSION` file so the same version string is
  available in a checkout and in an installed wheel.
- Cross-reference wiring follow-ups now that the new modules exist:
  `core.genre-awareness` recommends and links `genre.law` (the eighth genre it
  names), and the Old Testament genre modules (`genre.poetry`, `genre.wisdom`,
  `genre.prophecy`) now recommend `language.hebrew` — matching how `genre.epistle`
  already recommends `language.greek`. `scholar.md` regenerated.
- **Book module section contract** redefined as a hermeneutic profile:
  Purpose, When to apply, Genre signals, Historical anchors, Literary features,
  Key interpretive questions, Common misreadings, Handling uncertainty,
  Cross-references (replacing the v0.1 placeholder book sections). `validate.py`
  and `docs/module-spec.md` updated accordingly.
- Reordered and renumbered the `core/` modules to a workflow sequence:
  framework → genre awareness → original audience → observe/interpret/apply →
  intertextuality → epistemic humility → anti-hallucination.
- Profiles updated: `minimal-7b` now includes genre awareness; `standard`
  includes all seven core modules in workflow order.
- **Renamed the `historical` module type/category to `context`** (folder
  `framework/historical/` → `framework/context/`; type `historical` → `context`).
  This is a pre-1.0 breaking change to two module ids
  (`historical.roman-empire` → `context.roman-empire`,
  `historical.patronage` → `context.patronage`); all cross-references, tooling,
  spec, and docs were updated. "Context" better fits a layer that includes
  cultural systems (honor/shame, patronage) and literary themes (temple,
  covenant), not only history.

- `LICENSE` now contains the canonical MIT text (no preamble) so GitHub's
  license detection recognizes it; the code/content split is documented in
  `README.md`.
- `LICENSE-CONTENT` now contains the full official CC BY 4.0 legal code.
- Reformatted the Python tooling to PEP 8 (88-column limit); composed output is
  byte-for-byte unchanged.

### Added

- `SPDX-License-Identifier` headers to the Python tooling (MIT) and to
  `LICENSE-CONTENT` (CC-BY-4.0).
- Contributor notes: virtualenv/PEP 668 setup tip and a documented code-style
  convention in `tools/README.md` and `CONTRIBUTING.md`.

## [0.1.0] — 2026-06-19

### Added

- **Core framework** (5 modules): `core.core-framework`,
  `core.observe-interpret-apply`, `core.original-audience`,
  `core.epistemic-humility`, `core.anti-hallucination`.
- **Genre module:** `genre.epistle`.
- **Book module:** `book.romans`.
- **Historical modules:** `historical.roman-empire`, `historical.patronage`
  (renamed to `context.*` in a later release — see Unreleased).
- **Language module:** `language.greek`.
- **Tooling:** `tools/validate.py` (frontmatter + structure + dependency +
  link + token-budget validation) and `tools/compose.py` (dependency-resolving
  prompt assembly).
- **Profiles:** `minimal-7b`, `standard`.
- **Docs:** philosophy, architecture, module spec, style guide, glossary,
  how-to-use guides, governance/neutrality charter, contributor guide.
- **Tests:** behavioral rubric (`core-behaviors`) + Romans fixture.
- **Licensing:** dual CC BY 4.0 (content) + MIT (code).

[Unreleased]: https://github.com/mcscwizzy/plaisio/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/mcscwizzy/plaisio/releases/tag/v0.2.0
[0.1.0]: https://github.com/mcscwizzy/plaisio/releases/tag/v0.1.0
