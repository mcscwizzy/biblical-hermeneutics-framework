# PLAISIO

> Scripture in context. Read. Explore. Reflect.

**PLAISIO** is a Bible study workspace at
<https://plaisio-bible.vercel.app/>. Read Scripture, explore passage
connections and reviewed research, follow interactive research trails, keep
private notes and highlights, and install the app for supported offline study.

Its name comes from πλαίσιο, Greek for framework or context. PLAISIO is built
on the open-source **Biblical Hermeneutics Framework (BHF)**, which supplies its
study method, research data, and deterministic application services. The
project is inspired by BHF's mission: help people ask better questions of
Scripture and distinguish evidence from inference, without prescribing a
denomination or a doctrinal conclusion.

## Features

- **Bible reader and passage navigation** — read ASV or KJV Scripture, compare
  translations, import supported device-local translations, search Scripture or
  jump to a passage, and keep recent passages and reading position.
- **Study Companion and Dig Deeper** — open passage-scoped research from the
  reader, including Narrative Explorer evidence, maps, archaeology, word study,
  and attributed Tyndale Open Study Notes.
- **Canonical Knowledge Library (CKL)** — explore reviewed research records
  with source identity, evidence, and provenance. Narrative Explorer connects
  selected passages to CKL through read-only NE-9C curation records and NE-10
  passage bridges.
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

## Naked Bible Podcast public research beta

PLAISIO includes a clearly labeled, public research beta for the Naked Bible
Podcast archive. The release reuses the existing audited archive records and
does not revise scholarship, review decisions, or rights metadata.

| Measure | Count |
| --- | ---: |
| Archive observations audited | 610 |
| Public beta observations | 334 |
| Public beta Scripture relationships | 1,258 |
| Episodes with public beta research | 306 |
| Public beta trails | 14 of 20 recorded trails |
| Public beta trail steps available | 52 of 134 recorded steps in those trails |
| Excluded observations | 276 |
| Formally reviewed public observations | 0 |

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

## Install with Docker

Docker builds the CKL, lexical, and Tyndale databases from checked-in source or
checksum-pinned inputs. The first build downloads lexical sources and takes
longer; later builds can reuse Docker's cache.

```bash
git clone https://github.com/mcscwizzy/biblical-hermeneutics-framework.git
cd biblical-hermeneutics-framework
cp .env.example .env
docker compose up -d --build
```

Open <http://localhost:8080> and check <http://localhost:8080/api/health>.
See [Docker installation and operations](docs/docker.md) for configuration,
persistent data, updates, and uninstallation.

## Run from source

```bash
git clone https://github.com/mcscwizzy/biblical-hermeneutics-framework.git
cd biblical-hermeneutics-framework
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

BHF teaches users to observe the text, interpret it in literary and historical
context, distinguish evidence from inference, qualify uncertainty, and apply
last. It does not prescribe a denomination or doctrinal conclusion. Read the
[Neutrality Charter](GOVERNANCE.md#1-neutrality-charter-the-constitution) and
[philosophy](docs/philosophy.md).

## Feedback and contributions

Report application bugs, incorrect Scripture associations, source attribution
concerns, and research inaccuracies through
[GitHub Issues](https://github.com/mcscwizzy/biblical-hermeneutics-framework/issues).
Use the issue templates so each report includes the page, passage, or record,
what happened, and any supporting source. Framework module corrections require
a source. See [CONTRIBUTING.md](CONTRIBUTING.md) and the
[code of conduct](CODE_OF_CONDUCT.md).

## Repository map

| Path | Purpose |
|---|---|
| `bhf_web/` | FastAPI app, APIs, reader UI, service worker, and offline support. |
| `bhf_agent/` | Agent CLI, retrieval, prompt construction, and validation. |
| `framework/canonical_library/` | CKL objects, source records, schema, curations, and runtime. |
| `framework/lexical/` | Lexical sources, build tools, and runtime data interfaces. |
| `framework/commentary/` | Active Tyndale Open Study Notes service and importer. |
| `framework/` | Hermeneutics framework modules for method and interpretation. |
| `profiles/` | Copy-and-paste hermeneutics framework profiles. |
| `docs/` | User, development, architecture, and research-method documentation. |
| `tools/` | CKL, translation, archaeology, validation, and evaluation utilities. |
| `tests/` | Python, API, frontend, packaging, and integrity regression coverage. |

Start with the [documentation index](docs/README.md). Read
[CONTRIBUTING.md](CONTRIBUTING.md) before changing framework content or
research data.

## License

- Code is licensed under [MIT](LICENSE).
- Framework content, documentation, profiles, and examples are licensed under
  [CC BY 4.0](LICENSE-CONTENT).
- Imported translation and lexical sources retain their own notices, licenses,
  and attribution. See [Translations](docs/translations.md) and
  [Lexicon sources](docs/lexicon-sources.md). Tyndale Open Study Notes is
  separately attributed; see [Tyndale Open Study Notes](docs/tyndale-study-notes.md).
