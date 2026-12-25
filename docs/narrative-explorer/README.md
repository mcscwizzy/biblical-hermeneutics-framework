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

## Passage-aware research discovery and disclosures

**Research for the current passage** is available in both the Passage and
Explore study views. With no verse selected, it lists chapter-wide research and
prioritizes closer chapter relationships. When one or more verses are selected,
it prioritizes verse-linked research and distinguishes verse-specific,
chapter-wide, and broader contextual relationships. Contiguous and
noncontiguous selections are supported. Selection changes cancel earlier
requests and replace stale results for the previous passage.

The **Explore research collections** area provides the Research Library, subject
categories, the Naked Bible podcast catalogue, Research Trails, and other
supported collections.

Summary cards use concise labels (`Public beta`, `Community review`,
`AI-assisted`, `Not formally reviewed`) and show `Limit` only for substantive
record-specific qualifications, cautions, uncertainty, or disputed
relationships. Complete disclosures, competing interpretations, evidence
limits, transcript reuse statements, source attribution, verification status,
and provenance remain in each full record. Research data, publication status,
review decisions, and CKL provenance are unchanged by these presentation rules.

See the [Phase 6F implementation and acceptance report](../archive/implementation-reports/navigation/phase6f-research-discovery-refinement.md).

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

## Current research records and governance

- [Evidence and connection contract](03-evidence-and-connection-contract.md)
- [NE-7R3 retirement audit and reader results](ne7r3/01-commentary-dependency-audit.md)
- [NE-9C bulk curation final report](ne9c-bulk-curation/final-report.md)
- [NE-10 evidence discovery audit](ne10-evidence-discovery-audit.md) and
  [NE-10 results](ne10-results.md)
- [Naked Bible public beta release report](naked-bible-transcript-audit/public-beta/public-beta-release-report.md)
- [Historical architecture index](../maintenance/historical-decisions.md)

## Historical implementation reports

Completed implementation, acceptance, performance, and research-pilot reports
are preserved in the
[implementation reports archive](../archive/implementation-reports/narrative-explorer/),
including the numbered NE-2 through NE-11 checkpoints, connection and coverage
audits, UI-03 acceptance, the Vercel bundle investigation, and the PLAISIO
Phase 5 research reports. Treat those files as dated snapshots rather than
current runtime documentation. Git history preserves their original paths.

## Current reader experience

- [UI-07 reader-first research UX](../ui-modernization/ui07/ux-change-report.md)
- [UI-07A contrast polish](../ui-modernization/ui07a/contrast-polish-report.md)
