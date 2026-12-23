# Narrative Explorer and PLAISIO research

Narrative Explorer is PLAISIO's primary passage and evidence exploration
experience. It presents CKL-backed evidence and relationships for the selected
passage, with source identity, connection type, uncertainty, and provenance.
The Canonical Knowledge Library is the authoritative research source.

## Research labels

Public research interfaces distinguish three different states:

- **CKL scholarship** — CKL records and curated relationship data with their
  source identity and provenance. The interface shows each record's recorded
  review state: `approved` or `reviewed` records are labeled reviewed CKL
  scholarship, while `in_review` and `unreviewed` records are shown with those
  states rather than being described as formally reviewed.
- **AI-assisted public beta research** — audited Naked Bible Podcast
  observations with `review_status: "draft"` and
  `publication_status: "public_beta"`. They are labeled as AI-assisted
  observations drafted from the episode, not formally reviewed scholarship, and
  disclose that transcript reuse permission is not verified.
- **Catalogue-only episodes** — episode metadata with no public research
  observations. A catalogue entry does not imply that an episode has been
  researched or that a research observation exists.

The Naked Bible public beta currently exposes 334 observations from 306
episodes and 14 trails (52 of 134 recorded trail steps available). The formal
reviewed-only Naked Bible projection contains 479 catalogue episodes and 0
reviewed observations. See the [public beta release report](naked-bible-transcript-audit/public-beta/public-beta-release-report.md).

## Passage route and navigation

The read-only passage route is:

```text
GET /api/narrative-explorer/v1/passages/{book}/{chapter}
    ?verse_start={verse}&verse_end={verse}
```

Verse parameters are optional. Invalid passages return a client error;
unavailable canonical lookup returns HTTP 503. The response is a deterministic
projection over current CKL evidence and curation data. Reader links open a
related passage or subject and preserve a return path to the original passage.

NE-9C relationship curations and NE-10 passage bridge registry records are
read-only inputs. They preserve the reviewed relationship, direction,
eligibility, identity, held-candidate state, and provenance. They do not replace
CKL objects or add evidence during display.

## Research Library and interactive trails

The unified Research Library searches passage and all-research scopes with
subject, source, and evidence filters. Public research trails expose only
eligible public beta steps, while preserving the recorded step count and the
number of withheld steps. Trail and observation details carry their own review
and disclosure labels.

## Neighboring study features

Narrative Explorer shares the Bible reader with translations, Maps and
Archaeology, Greek/Hebrew word study, Tyndale Open Study Notes, personal notes
and highlights, saved studies, and offline packs. Tyndale is a separate
attributed notes service.

Report an incorrect Scripture association, a source attribution concern, or a
research inaccuracy through [GitHub Issues](../../CONTRIBUTING.md#report-a-problem-with-plaisio).

Generated BHF Commentary was retired in NE7R3. `/api/bhf-commentary` URLs keep
HTTP 410 compatibility responses. Current runtime and package inputs do not
include the generated Commentary corpus or generator.

## Historical research and release records

- [NE-7R3 retirement audit and reader results](ne7r3/01-commentary-dependency-audit.md)
- [NE-9C bulk curation final report](ne9c-bulk-curation/final-report.md)
- [NE-10 evidence discovery audit](ne10-evidence-discovery-audit.md) and
  [NE-10 results](ne10-results.md)
- [NE-11C1 Jonah / Matthew bridge implementation](ne11c1-jonah-matthew-bridge.md)
- [NE-11D4 final feature acceptance gate closure](ne11d/13-feature-gate-closure.md)
- [Historical architecture index](../maintenance/historical-decisions.md)

The numbered `ne7`, `ne8`, and earlier pilot/audit pages describe their
original checkpoints. Treat them as historical snapshots rather than current
runtime documentation.

## Current reader experience

- [UI-03 reader acceptance, accessibility, and browser journeys](ui03/01-reader-acceptance.md)
- [UI-03 performance comparison and screenshots](ui03/02-performance-and-visual-results.md)
