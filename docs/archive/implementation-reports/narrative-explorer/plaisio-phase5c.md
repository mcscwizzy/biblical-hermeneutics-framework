# PLAISIO Phase 5C: Naked Bible research integration

## Status

This checkpoint implements the development-time inventory and review control
path. The supplied official HTML snapshot has been reconciled, but the archive
has not been fully researched and application integration is not complete. The
snapshot reports episode 479 as its newest numbered entry. The canonical source
is <https://nakedbiblepodcast.com/episodes/>. Rights findings and a permission
request draft are in [Naked Bible rights and retrieval](../../../naked-bible-research-rights-and-retrieval.md).

No episode transcripts or audio were downloaded or copied. The archive exposes
transcript download links for many entries, but a public link does not establish
permission to reproduce transcript text. Transcript reuse remains unverified.
One official episode page was inspected for source metadata. No synthesized
observations have been written or promoted. Most episode source inspection,
speaker/date attribution, passage review, and rights review remain pending.

## Architecture decision

The collection uses CKL's existing source, evidence, passage-link, certainty,
and review concepts. Episode metadata is kept separate from observations so an
episode never becomes primary evidence merely because it discusses an artifact,
ancient text, or historical event. A future reviewed CKL record must cite the
podcast as a secondary source and distinguish the speaker's argument from the
underlying primary evidence and independently verified scholarly publications.

`framework/research/naked_bible/archive.json` is the resumable source inventory
and draft queue, not a second runtime knowledge library. Only individually
reviewed observations that meet CKL's current eligibility and provenance rules
may be proposed for CKL authoring. This avoids changing CKL source locks,
manifests, reviewed research, or the Narrative Explorer selector before there
is evidence to review. Once approved CKL records exist, the existing Study
Companion and Narrative Explorer retrieval paths will expose them under their
existing relevance ranking and three-discovery limit. No podcast-specific
runtime inference or audio/transcript download is introduced.

Each observation must carry the original speaker, episode stable ID, official
page URL, verifiable timestamp/page locator, explicit Scripture relationship,
evidence classification, recorded publications, interpretive qualification,
and named human review. Reported archaeology and ancient texts remain
`secondary_source_report_of_evidence`; the podcast is not classified as
`primary-evidence`. A passing verse mention is not an association. Scripture
links must be justified and classified as primary passage, supporting
Scripture, explicit cross-reference, literary/theological connection,
comparative context, or interpretive association.

## Workflow

The metadata-only CLI is `tools/naked_bible_research.py`:

```sh
python3 tools/naked_bible_research.py inventory
python3 tools/naked_bible_research.py inventory --html /path/to/official-archive.html --reconcile
python3 tools/naked_bible_research.py pending --limit 20
python3 tools/naked_bible_research.py check-sources --limit 10 --delay 2
python3 tools/naked_bible_research.py enrich --input /path/to/verified-metadata.json
python3 tools/naked_bible_research.py add-drafts --input /path/to/draft-observations.json
python3 tools/naked_bible_research.py validate
python3 tools/naked_bible_research.py review-queue
python3 tools/naked_bible_research.py report
```

The resumable transcript inspection runner is `tools/naked_bible_batch_runner.py`.
It checkpoints valid observations independently and stores exhausted content
validation failures in the runner state directory. Use these commands to resume,
inspect, or explicitly retry one quarantined observation:

```sh
python3 tools/naked_bible_batch_runner.py run
python3 tools/naked_bible_batch_runner.py status
python3 tools/naked_bible_batch_runner.py exceptions
python3 tools/naked_bible_batch_runner.py retry --id nbp149-draft-01
```

Authentication, usage-limit, archive, Git, and infrastructure failures stop the
runner. Quarantined observations remain pending and are skipped by automatic
selection until the explicit `retry` command is used.

The first inventory creates the JSON checkpoint. Reconciliation preserves
review fields and observations, reports additions, changes, and entries no
longer present, and uses a stable URL-derived identifier so duplicate episode
numbers and multi-part entries remain distinct. The importer never fetches
transcript or audio bodies. Episodes default to `unprocessed`; transcript links
default to `linked_unchecked`, while transcript redistribution rights remain
independently `unknown`. Source accessibility, metadata verification, research
processing, observation review, and publication eligibility are distinct
fields. Drafts are validated before atomic checkpointing and cannot become
publication eligible before review. Source-page scraping currently extracts
title, episode number, duration, episode URL, audio URL, and transcript URL.
The metadata importer requires an official source URL and verification date.

## Archive reconciliation status (2026-12-19)

The supplied official archive HTML snapshot was parsed and reconciled into
`framework/research/naked_bible/archive.json`. The snapshot contains 479 unique
episode URLs, all with numbered titles from 1 through 479; 471 entries have a
transcript link and 8 do not. Every entry has a duration. There are no duplicate
episode numbers, unnumbered entries, or missing numbers in the observed range.
The preliminary independent counts of 479 episode rows and 471 transcript
labels match this parser's results. These counts describe this snapshot, not a
claim that all 479 episodes have been individually researched.

All 479 records are `unprocessed`, 479 redistribution-rights states remain
`unknown`, and source accessibility is unchecked except for the one inspected
episode page. Episode 441 has a partially verified publication date and guest
contributor; its speaker attribution remains unset. No Scripture relationships
or observations have been inferred from episode titles. The 8 entries without
transcript links remain in the inventory for source review. Public metadata
catalogue work can proceed independently of transcript reuse permission.

## Completion report for this checkpoint

| Measure | Current result |
| --- | ---: |
| Episodes in a captured local inventory | 479 |
| Unique episodes reconciled | 479 |
| Transcript-linked episodes | 471 |
| Episodes without transcript links | 8 |
| Episode pages inspected | 1 |
| Metadata fully / partially verified | 0 / 1 |
| Transcript bodies verified accessible | 0 |
| Episodes processed | 0 |
| Episodes remaining | 479 |
| Approved observations | 0 |
| Scripture relationships created | 0 |
| Coverage by book/chapter | Not available |
| Duplicate episode numbers / missing numbers | 0 / 0 |
| Unverified citations | No observations authored |
| Processing failures | 0; episode source processing remains pending |
| Human review queue | 479 episode source and research reviews |

The counts above were reconciled against the supplied rendered archive snapshot.
The transcript links do not establish reuse permission, and archive metadata
does not establish speakers, contributors, publication dates, or episode
arguments. Those fields and research relationships remain pending source review.

## Next session

1. Send the permission request draft to the official contact and record any
   reply and supporting documentation. Do not mark rights granted without it.
2. Inspect and follow each official episode URL to record publication date,
   speakers/contributors, precise episode URL, duration, and official linked
   audio/transcript URLs. Hash each normalized source record and report source
   changes on subsequent reconciliations.
3. Reconcile the full archive, duplicate episode numbers, multipart records,
   and entries without transcripts. Resolve metadata extraction gaps before
   calling inventory complete.
4. Review rights terms with the rights holder or verified terms. Keep transcript
   text out of Git and runtime data absent verified reuse authorization.
5. Process controlled resumable batches from appropriately accessed source material. Mark
   non-research content `excluded_non_research`; leave inaccessible or
   unpermitted episodes pending. Never infer dates, speakers, references,
   timestamps, or citations from titles.
6. Independently verify named publications and passage relations. Draft
   concise original observations, send them through human scholarly review,
   then author only approved CKL changes and run the required CKL and reader
   projection gates.
7. Add reviewed examples to the existing general library and validate Study
   Companion/Narrative Explorer discovery without changing the three-item cap,
   ranking, offline behavior, or current eligibility policy.

## Validation

The archive helper has focused tests for metadata extraction, stable IDs,
review-state-preserving reconciliation, and pending counts. Full repository
and GUI gates remain necessary after the inventory and CKL records are
completed. See the branch commits and test output recorded with this change.
