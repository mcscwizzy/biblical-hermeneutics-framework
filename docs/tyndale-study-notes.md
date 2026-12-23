# Tyndale Open Study Notes

**Tyndale Companion** displays the independent, published Tyndale Open Study
Notes beside the PLAISIO Bible reader. It is separate from Scripture,
**Compare translations**, which shows parallel Bible text, and the retired
generated **BHF Commentary** (whose old `/api/bhf-commentary` routes return
HTTP 410). The reader pane works without an AI provider and does not
automatically inject Tyndale material into PLAISIO answers.

## License and attribution

The supported source is Tyndale Open Study Notes, Copyright © 2022 Tyndale House Publishers, licensed under Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0): <https://creativecommons.org/licenses/by-sa/4.0/>.

PLAISIO stores this provenance in the commentary database. The generated SQLite file is an adapted storage/format conversion; the underlying commentary wording is not intentionally altered. This source license is separate from the MIT and CC BY 4.0 licenses for the project.

## Obtain and import the official source

For the standalone importer, obtain the official Tyndale Open Study Notes archive through a lawful source and save it locally. PLAISIO does not scrape a website or download the archive automatically during local imports. The Dockerfile has a separate checksum-pinned build step that downloads the official archive and validates it before creating the image seed database.

From the repository root, run:

```sh
.venv/bin/python -m framework.commentary import-tyndale \
  --source /path/to/tyndale_open_studynotes.zip \
  --output .bhf/commentary.sqlite
```

The importer inspects the supplied archive, safely rejects ZIP path traversal and symlinks, supports structured JSON/XML/CSV/TSV records, normalizes Bible book names using PLAISIO's Bible logic, preserves source text, and reports entry/anchor counts, recognized books, warnings, and records that could not be mapped. It never calls the network or an LLM.

The official Tyndale Open Study Notes download uses XML files (`BookIntros.xml`, `BookIntroSummaries.xml`, `Profiles.xml`, `StudyNotes.xml`, and `ThemeNotes.xml`) with OSIS-style references such as `Gen.1.1-2.3`; this archive format is supported directly. The publisher's download page is <https://tyndaleopenresources.com/>.

For a production import, add `--fail-on-unmapped`. The importer then leaves the existing database untouched if a supplied Scripture reference cannot be mapped. Rebuilds are atomic, so an interrupted or failed import does not leave a partially written runtime database.

Before installing an unfamiliar archive, qualify it with a non-mutating dry run:

```sh
.venv/bin/python -m framework.commentary import-tyndale \
  --source /path/to/tyndale_open_studynotes.zip \
  --dry-run
```

Review `recognized_files`, `entry_count`, `anchor_count`, `recognized_books`, `unmapped_records`, `unrecognized_records`, and `warnings` in the JSON report. Use `--strict` for the final import after review; it rejects unmapped references, unsupported records, parser warnings, and empty archives before the installed database can be replaced.

The default runtime database is `.bhf/commentary.sqlite`. It is generated local data and is ignored by Git. To rebuild it, run the same command again; the existing commentary tables are replaced from the supplied source archive. To remove the installed resource, delete `.bhf/commentary.sqlite`.

After importing, run the read-only installation check:

```sh
.venv/bin/python -m framework.commentary check-tyndale \
  --database .bhf/commentary.sqlite
```

The command exits successfully only when SQLite integrity, schema compatibility,
required tables, and source/entry/anchor relationships are healthy. It does not
modify the database. The same validation result is available from
`GET /api/commentary/diagnostics` under `validation`, alongside the import
report and source provenance.

## Reader behavior

The Bible reader has a labeled, collapsible Tyndale Study Notes companion pane. It automatically follows book/chapter changes, previous/next chapter navigation, translation-reader navigation, and restored reader tabs. The current chapter is fetched from:

`GET /api/commentary/{book}/{chapter}`

The pane retains the persisted workspace tab ID `commentary` and the
`/api/commentary/...` compatibility endpoints. This identifier means Tyndale
Study Notes; it does not refer to retired BHF Commentary or translation comparison.

The API returns structured entries, anchors, and one source/provenance block. If the database is absent, it returns an ordinary `available: false` response with `reason: commentary_not_installed` and no error page.

Installation and import status are available at `GET /api/commentary/diagnostics`. The response includes the source provenance and the persisted import report, including unresolved reference indexes and intentionally anchorless records.

Selecting one verse or a verse range focuses overlapping notes in the chapter pane and scrolls the first match into view. Other chapter notes remain visible. A selection with no matching note leaves the pane usable and does not show an error.

The browser caches the current response and lightly prefetches adjacent chapters. The standard PLAISIO API cache and service worker include commentary responses, so an installed local database can support offline reading after the relevant chapter response has been cached. No AI or network call is required to read an installed/cached resource.

## Architecture boundary

The flow is:

`official local archive → framework.commentary importer → .bhf/commentary.sqlite → CommentaryRepository → CommentaryService → reader API and pane`

The service is deterministic, indexed, and read-only at runtime. The optional
AI evidence integration is described below; it remains separate from CKL
retrieval, CKL ranking, and lexicon lookup.

## Optional AI evidence integration

The selective AI evidence path is enabled separately from the reader. Add this
to the agent or web configuration after installing the database:

```json
{
  "commentary": {
    "enabled": true,
    "database_path": ".bhf/commentary.sqlite",
    "max_entries": 4
  }
}
```

When enabled, PLAISIO retrieves a small set of locally stored notes only when the
question explicitly requests Tyndale/commentary/source material or when the
deterministic coverage pass identifies a narrow historical, cultural, original-
audience, customs, or difficult-passage gap. Ordinary questions do not receive
Tyndale context automatically. The notes are inserted under a clearly labeled
`SECONDARY TYNDALE EVIDENCE` block and remain distinct from Scripture, CKL, and
lexicon evidence. Coverage is evaluated again after retrieval, and source
provenance is retained in developer metadata.
