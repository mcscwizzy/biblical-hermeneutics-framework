# PLAISIO

> Scripture in context. Read. Explore. Reflect.

**PLAISIO** is a public beta Bible study workspace at
<https://plaisio-bible.vercel.app/>. Read Scripture, explore passage
connections and research, follow interactive research trails, keep private
notes and highlights, and install the app for supported offline study.

Its name comes from πλαίσιο, Greek for framework or context. PLAISIO is built
on the open-source **Biblical Hermeneutics Framework (BHF)**, which supplies its
study method, research data, and deterministic application services.

## Mission

PLAISIO helps people ask better questions of Scripture. It presents the text,
context, evidence, and research together so readers can distinguish observation
from interpretation, weigh uncertainty, and use their own judgment — without
prescribing a denomination or a doctrinal conclusion.

## PLAISIO, BHF, and CKL

The project uses three related names for different layers of the work:

| Name | What it is | Where it lives |
| --- | --- | --- |
| **PLAISIO** | The public Bible study workspace: reader, Study Companion, research library, trails, personal study, and PWA. | `bhf_web/`, `docs/` |
| **Biblical Hermeneutics Framework (BHF)** | The open-source, model-agnostic hermeneutical method and application core. Its modules teach how to read Scripture in context; they do not prescribe conclusions. | `framework/`, `profiles/`, `bhf_agent/` |
| **Canonical Knowledge Library (CKL)** | The authoritative research library: reviewed and review-tracked records, source identities, evidence, relationships, curations, and provenance. | `framework/canonical_library/` |

Internal package names (`bhf_agent`, `bhf_web`, `framework.canonical_library`)
remain for compatibility. The public application is PLAISIO; BHF is its
underlying framework; CKL is its canonical research source.

## Features

- **Bible reader and passage navigation** — read ASV or KJV Scripture, compare
  translations, import supported device-local translations, search Scripture or
  jump to a passage, and keep recent passages and reading position.
- **Study Companion and Dig Deeper** — open passage-scoped research from the
  reader, including Narrative Explorer evidence, maps, archaeology, word study,
  and attributed Tyndale Open Study Notes.
- **Canonical Knowledge Library (CKL)** — explore CKL research records with
  source identity, evidence, provenance, and visible review state. Narrative
  Explorer connects selected passages to CKL through read-only NE-9C curation
  records and NE-10 passage bridges.
- **Research Library and interactive trails** — search and filter passage and
  all-research views by subject, source, and evidence, and follow research
  trails with visible step counts and disclosures.
- **Naked Bible Podcast research** — browse the episode catalogue and public
  beta research observations, with clear labels that separate catalogue-only
  entries, reviewed scholarship, CKL review state, and AI-assisted public beta
  research (see below).
- **Personal study** — keep notes, highlights, saved studies, and map studies
  in the current browser profile, and back them up with the encrypted study
  vault or device-recovery export.
- **Maps, archaeology, and original-language study** — browse biblical places,
  journeys, historical layers, archaeology records, and Greek and Hebrew word
  study when lexical assets are available.
- **Installable PWA** — install PLAISIO on supported devices and use cached
  Scripture, study packs, maps, and local records without a connection.
- **No AI provider dependency** — the public reader and research experience are
  deterministic and do not require a live AI provider.

## Representative screenshots

These screenshots were captured from the live public beta on 2026-12-23.

| Bible reader and Study Companion | Dig Deeper research and public beta labels |
| --- | --- |
| ![PLAISIO Bible reader showing John 1 with the Study Companion](docs/screenshots/bible-reader.png) | ![PLAISIO Study Companion showing Dig Deeper public beta research for John 10:34](docs/screenshots/study-companion.png) |
| **Explore collections** | **Research trails** |
| ![PLAISIO Explore collections showing research subjects and tools](docs/screenshots/explore.png) | ![PLAISIO Research Trails public beta library](docs/screenshots/research-trails.png) |

## Research coverage

PLAISIO combines the CKL research library with a clearly labeled public beta
for the Naked Bible Podcast archive. The public beta reuses existing audited
archive records and does not revise scholarship, review decisions, or rights
metadata.

| Measure | Current public beta |
| --- | ---: |
| CKL research records | 687 across 18 categories |
| CKL Bible-book records | 66 |
| Naked Bible episodes in the catalogue | 479 |
| Archive observations audited | 610 |
| Public beta observations | 334 |
| Public beta Scripture relationships | 1,258 |
| Episodes with public beta research | 306 |
| Public beta trails | 14 of 20 recorded trails |
| Public beta trail steps available | 52 of 134 recorded steps in those trails |
| Excluded observations | 276 |
| Formally reviewed public Naked Bible observations | 0 |

The CKL includes 66 book records, 102 people, 90 places, 76 events, 50 theology
topics, 50 themes, 50 word studies, 50 archaeology records, 52 cultural
background records, and additional institutions, prophecy, FAQ, and reference
records. Its records carry source identities, evidence, relationships, and
recorded review state; the interface labels reviewed, in-review, and unreviewed
CKL scholarship separately.

- The episode catalogue lists 479 Naked Bible episodes. A **catalogue entry
  does not imply research**: catalogue-only episodes are labeled `Catalogue
  only · no public research observations`.
- **Public beta observations** are AI-assisted drafts written from the episode
  and labeled as AI-assisted public beta research, not formally reviewed
  scholarship. They keep `review_status: "draft"` and
  `publication_status: "public_beta"`.
- **CKL scholarship** remains the authoritative research source. The interface
  shows each record's recorded review state: `approved` or `reviewed` records
  are labeled reviewed CKL scholarship, while `in_review` and `unreviewed`
  records are shown with those states. The formal reviewed-only Naked Bible
  projection currently contains 0 reviewed observations; reviewed research is
  labeled as reviewed research where it appears.
- Transcript reuse permission is not verified (`transcript_reuse_not_verified`),
  episode redistribution rights remain `unknown`, and raw transcripts are not
  included in the public beta artifact.
- Observations with unconfirmed automated grounding, open verification tasks,
  editorial holds, unresolved anchors, or detected verbatim transcript overlap
  remain excluded from the public beta.

See the [public beta release report](docs/narrative-explorer/naked-bible-transcript-audit/public-beta/public-beta-release-report.md)
for counts, withheld trails, limitations, and verification, and the
[Naked Bible research rights and retrieval record](docs/naked-bible-research-rights-and-retrieval.md)
for provenance and rights findings.

## Public beta limitations

- **Research is mixed-review.** Only 334 Naked Bible archive observations are
  available in the public beta, and they are AI-assisted drafts that have not
  been formally reviewed. The formal reviewed-only Naked Bible projection
  currently contains 0 reviewed observations. CKL records display their recorded
  review state; many are `in_review` or `unreviewed`. Catalogue-only episodes
  have no public research observations.
- **Some material is withheld.** 276 audited observations and steps outside the
  public beta remain withheld pending review. Transcript reuse permission is
  not verified, episode redistribution rights remain unknown, raw transcripts
  and audio are not included, and the public beta is not a complete commentary
  or a replacement for primary sources and scholarly literature.
- **Personal study is device-local by default.** PLAISIO does not require an
  account. Notes, highlights, saved studies, preferences, and imported
  translations are stored in the current browser profile; clearing browser
  data or switching devices can remove them unless you back them up with the
  encrypted study vault or device-recovery export.
- **Offline use depends on the device and installed assets.** The PWA caches
  the shell and available study packs, maps, and local records. Tyndale notes,
  lexical assets, and maps are available only where installed or already
  cached. There is no live AI provider dependency in the public beta.
- **The beta is evolving.** Interfaces, research labels, route behavior, and
  data coverage may change during the beta. There is no uptime, compatibility,
  or research-completeness guarantee, and beta research should not be treated
  as formal scholarly review.

## Install with Docker

Docker builds the CKL, lexical, and Tyndale databases from checked-in source or
checksum-pinned inputs. The first build downloads lexical sources and takes
longer; later builds can reuse Docker's cache.

```bash
git clone https://github.com/mcscwizzy/plaisio.git
cd plaisio
cp .env.example .env
docker compose up -d --build
```

Open <http://localhost:8080> and check <http://localhost:8080/api/health>.
See [Docker installation and operations](docs/docker.md) for configuration,
persistent data, updates, and uninstallation.

## Run from source

```bash
git clone https://github.com/mcscwizzy/plaisio.git
cd plaisio
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev,gui]"
python -m framework.canonical_library prepare-db --output .bhf/ckl.sqlite
uvicorn bhf_web.app:app --reload --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. See [local development](docs/local-development.md)
for database preparation, tests, packaging, and maintainer tools.

## Study method

BHF teaches readers to observe the text, interpret it in literary and historical
context, distinguish evidence from inference, qualify uncertainty, and apply
last. It does not prescribe a denomination or doctrinal conclusion. Read the
[Neutrality Charter](GOVERNANCE.md#1-neutrality-charter-the-constitution) and
[philosophy](docs/philosophy.md).

## Feedback and contributions

Report application bugs, incorrect Scripture associations, source attribution
concerns, and research inaccuracies through
[GitHub Issues](https://github.com/mcscwizzy/plaisio/issues).
Use the issue templates so each report includes the page, passage, or record,
what happened, and any supporting source. Framework module corrections require
a source. Do not report suspected security vulnerabilities in a public issue;
follow the [security policy](SECURITY.md) instead. See
[CONTRIBUTING.md](CONTRIBUTING.md) and the
[code of conduct](CODE_OF_CONDUCT.md). Branch protection, required pull request
checks, and the production release gate are described in
[release management](docs/release-management.md).

Documentation is organized by audience in the [documentation index](docs/README.md):
users, developers, research contributors, and maintainers. Historical
implementation reports and design plans live in the
[historical archive](docs/archive/README.md).

## Repository map

| Path | Purpose |
|---|---|
| `bhf_web/` | FastAPI app, APIs, PLAISIO reader UI, service worker, and offline support. |
| `bhf_agent/` | Agent CLI, retrieval, prompt construction, and validation. |
| `framework/canonical_library/` | CKL objects, source records, schema, curations, and runtime. |
| `framework/lexical/` | Lexical sources, build tools, and runtime data interfaces. |
| `framework/commentary/` | Active Tyndale Open Study Notes service and importer. |
| `framework/` | BHF hermeneutics modules for method and interpretation. |
| `profiles/` | Copy-and-paste BHF hermeneutics profiles. |
| `docs/` | User, developer, research, architecture, and maintainer documentation. |
| `tools/` | CKL, translation, archaeology, validation, and evaluation utilities. |
| `tests/` | Python, API, frontend, packaging, and integrity regression coverage. |

Start with the [documentation index](docs/README.md). Read
[CONTRIBUTING.md](CONTRIBUTING.md) before changing framework content or
research data.

## Acknowledgments

- **Tyndale Open Study Notes** — Copyright © 2022 Tyndale House Publishers,
  licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
  Tyndale notes are a separately attributed, independent source service with an
  adapted storage/format conversion; see [Tyndale Open Study Notes](docs/tyndale-study-notes.md).
- **Naked Bible Podcast** — episode catalogue, metadata, and audited research
  beta derived from the Naked Bible Podcast archive and the work of
  Dr. Michael S. Heiser. Source attribution and limitations are retained in
  each record; see [Naked Bible research rights and retrieval](docs/naked-bible-research-rights-and-retrieval.md).
- **Bible translations** — the ASV and KJV datasets and imported translations
  retain their source notices and licenses; see [Translations](docs/translations.md).
- **Lexical sources** — Open Scriptures Strong's dictionaries, MorphHB, and
  MorphGNT/SBLGNT retain their own licenses and attribution; see
  [Lexicon sources](docs/lexicon-sources.md).
- **Places, maps, and archaeology** — place, map, and archaeology records cite
  and preserve attribution for their sources, including OpenBible.info,
  Wikimedia Commons contributors, Open Context's Iraq Heritage Program, the
  Metropolitan Museum of Art, and other reviewed sources; see
  [Archaeology](docs/archaeology.md).
- **Open-source software** — PLAISIO is built with FastAPI, Leaflet, and other
  open-source dependencies. Their licenses and notices remain in effect.

## License

- Code is licensed under [MIT](LICENSE).
- Framework content, documentation, profiles, and examples are licensed under
  [CC BY 4.0](LICENSE-CONTENT).
- Imported translation and lexical sources retain their own notices, licenses,
  and attribution. See [Translations](docs/translations.md) and
  [Lexicon sources](docs/lexicon-sources.md). Tyndale Open Study Notes is
  separately attributed; see [Tyndale Open Study Notes](docs/tyndale-study-notes.md).
