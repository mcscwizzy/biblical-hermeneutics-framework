# Naked Bible Podcast research rights and retrieval

## Current source findings

Checked 2026-12-19. The official [episode archive](https://nakedbiblepodcast.com/episodes/)
lists episode titles, media links, durations, and transcript links. It exposes
some transcripts as PDF downloads. The official [About page](https://nakedbiblepodcast.com/about/)
identifies Trey Stricklin as a podcast contact. An official episode transcript
also gives [treystricklin@gmail.com](https://nakedbiblepodcast.com/wp-content/uploads/2022/02/NB-410-Transcript.pdf#page=11)
as the address for podcast questions.

The inspected archive and About pages did not state a transcript reuse license
or general redistribution permission. A public download link is not permission
to republish. Rights remain `unknown`; no permission is claimed. The intended
catalogue may retain bibliographic metadata and links to official sources while
permission for transcript-derived offline research remains a separate question.

Episode 441's page identifies the publication date as 2022-09-03 and describes
Dr. Justin Bass as the guest in the Afterlife conversation. Its archive record
retains that metadata with `partially_verified` status. The locally available
official episode 249 transcript identifies its date as 2018-12-02 and credits
Dr. Michael S. Heiser as teacher and Trey Stricklin as host. It supports one
independently written draft observation linking Psalm 82 and Exodus 18, 21, and
22. The draft is in the review queue and is not public research. Current
persisted progress is 479 episodes inventoried, 1 episode with verified
metadata, 1 partially verified metadata record, 471 transcript links, 1
transcript available in the local source cache, 1 draft observation, and 0
reviewed or publication eligible observations. Transcript reuse rights remain
unknown.

## Permission request draft

**To:** Trey Stricklin, Naked Bible Podcast (`treystricklin@gmail.com`)
**Subject:** Permission request for attributed Naked Bible research observations in PLAISIO

Hello Trey,

I am writing on behalf of the PLAISIO Scripture study and research application.
We are building a searchable research catalogue that helps people discover
Michael Heiser's scholarship alongside the biblical passages and subjects it
addresses.

We would like to create concise, independently written, attributed research
observations from selected Naked Bible Podcast episodes. Each observation
would identify its speaker and episode, explain its Scripture relationship and
interpretive qualifications, and link directly to the original episode and,
where available, the official transcript. We would not republish episode audio
or transcripts, or create episode-length substitutes.

Would you or the relevant rights holder permit us to make these short,
attributed research observations and associated episode catalogue metadata
available in PLAISIO, including locally and offline for app users? Please let
us know whether the podcast or another rights holder controls the relevant
transcript rights, any attribution or scope requirements, and whether separate
permission is needed for transcript quotations or offline copies. We can
exclude quotations and retain only our own concise summaries if preferred.

The original episode and official transcript links would accompany each
observation. We will not reproduce transcripts or audio, and we will keep any
material whose permission is unclear out of the publication eligible set.

Thank you for your time and for the work behind the podcast.

PLAISIO project team

**Status:** Draft only. Not sent. No authorization received.

## External source retrieval workflow

This environment may be unable to reach individual episode pages or transcript
PDFs. The resumable `fetch-metadata` command requests official episode pages,
extracts visible publication dates and JSON-LD/meta contributor fields, and
checkpoints each bounded sequential batch. Run it from a normal terminal with
network access:

```sh
python3 tools/naked_bible_research.py fetch-metadata --limit 20 --delay 1
python3 tools/naked_bible_research.py fetch-metadata --limit 479 --delay 1
```

To repair and recheck publication dates after a metadata parser correction, run
these commands from a network-enabled checkout. The repair step clears only
invalid date strings and preserves valid dates and all review/enrichment data.
Those repaired rows become unverified, so metadata fetching will include them
even though they had previously been marked verified. `--reverify` is also
available to intentionally recheck any already verified record. The export
step refuses to write if any archive date is invalid and excludes all draft or
otherwise ineligible observations.

```sh
python3 tools/naked_bible_research.py repair-dates
python3 tools/naked_bible_research.py fetch-metadata --limit 479 --delay 1
python3 tools/naked_bible_research.py validate
python3 tools/naked_bible_research.py export-public
```

The first command is a bounded smoke batch. Repeat the second command until all
pages are checked. Failures are checkpointed and skipped on later default runs;
retry them explicitly with `--retry-failed`. The extractor records only fields
it sees in official page metadata and does not guess speakers from the
episode sequence. A metadata status does not mark transcripts accessible or
research reviewed.

Manual `enrich` remains available for facts verified from local official
transcripts or pages. Each row needs a persisted archive `id`,
`verification_source_url`, and `verified_at` (`YYYY-MM-DD`):

```json
[
  {
    "id": "nbp-e214cf642eee",
    "verification_source_url": "https://nakedbiblepodcast.com/podcast/naked-bible-001-baptism-what-you-know-may-not-be-so/",
    "verified_at": "YYYY-MM-DD"
  }
]
```

Only enter facts visible in the cited official source. Leave absent details
empty or null; do not infer a speaker from episode sequence. The importer
preserves stable episode IDs and fingerprints the episode title, number,
duration, and official URLs. It does not alter transcript redistribution
rights. `check-sources` performs bounded, sequential HEAD requests to official
episode pages and saves failures as data:

```sh
python3 tools/naked_bible_research.py check-sources --limit 10 --delay 2
```

## Resumable processing commands

```sh
python3 tools/naked_bible_research.py inventory --html /path/to/archive.html --reconcile
python3 tools/naked_bible_research.py pending --limit 20
python3 tools/naked_bible_research.py enrich --input /path/to/verified-metadata.json
python3 tools/naked_bible_research.py validate
python3 tools/naked_bible_research.py review-queue
python3 tools/naked_bible_research.py add-drafts --input /path/to/draft-observations.json
python3 tools/naked_bible_research.py report
```

`save` uses atomic replacement and keeps a `.bak` recovery copy. Research
observation records remain drafts until a human reviewer marks them reviewed;
publication eligibility is independent and cannot be granted to an unreviewed
record. Unknown transcript rights do not block catalogue metadata enrichment.
