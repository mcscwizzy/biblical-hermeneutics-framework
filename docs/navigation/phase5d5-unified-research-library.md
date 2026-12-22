# PLAISIO Phase 5D.5: Unified Research Library

This implementation starts from `plaisio-unified-navigation` at
`3c066bd83100170a3cf1374dd973e93544ad1431` and is on branch
`plaisio-unified-research-library`.

## 1. Existing retrieval architecture

- **Canonical Knowledge Library:** reviewed objects remain authoritative in
  `framework/canonical_library/objects/`, with identities and release metadata
  in its existing manifest. Object sources and child `source_ids` retain their
  citations and provenance. `VerifiedCKLProvider` supplies a process-shared,
  read-only SQLite index when available and uses the existing JSON fallback in
  local configurations that have no index. Narrative Explorer resolves passage
  records through `retrieve_by_scripture_reference` with the inventory size as
  its limit. The Phase 5D.4 `CompanionContextService._canonical_results`
  requested `limit=100`; this was an adapter/projection limit, not a CKL
  storage limit. Its companion overview separately ranks and displays at most
  three featured discoveries. The unified passage library reads the full
  Narrative Explorer projection and then pages the combined matches.
- **Narrative Explorer:** `NarrativeExplorerService` assembles CKL, map, and
  archaeology adapter results. Its projector preserves the recorded anchors,
  relation types, evidence labels, uncertainty, section IDs, and per-source
  coverage state. The unified passage view uses this projection for CKL and
  maps. The service’s archaeology lookup had a 25-record internal window in
  this starting tree; this change raises that first page to 100 and uses the
  resolver’s total match count to distinguish an exact 100 from a truncated
  result.
- **Archaeology:** reviewed items, source rows, sites, media, and Scripture
  links live in the existing study SQLite database. The Phase 5D.4 overview
  requested eight items from `list_archaeology_passage_summaries` in
  `CompanionContextService`; this was a retrieval-adapter cap, not a database
  cap. The standalone resolver also defaults to eight. General
  `ArchaeologyService.search` accepts at most 100 rows per call. The existing
  Narrative Explorer path keeps its 25-row window and now uses resolver totals
  to distinguish an exact window from a capped result. When it reports a
  partial window, the unified service continues through the direct resolver
  with stable offsets. Optional offsets page both the catalog and passage
  resolver. Passage ordering remains rank-based; catalog paging sorts on the
  stable item ID. The small featured-discovery card limit remains a separate
  presentation policy.
- **Biblical Geography:** existing place and route records and their authored
  reference/source metadata remain in the study database. `map_service` and the
  Narrative Explorer map lookup are the retrieval adapters; the unified general
  catalogue enumerates the existing place and route adapters.
- **Naked Bible Podcast:** the authoritative local draft collection is
  `framework/research/naked_bible/archive.json`. Explicit local preview uses
  `naked_bible_editorial_preview` and its existing trail/verification metadata.
  The public projection is `bhf_web/data/naked_bible_public.json` and requires
  both observation and episode publication gates. The verified inventory is
  610 draft observations, 2,351 Scripture relationships, 61 books, 772
  chapters, 20 draft trails, 479 public catalogue episodes, and 0 public
  observations. Podcast episode entries remain catalogue entries; they are not
  promoted to research observations.
- **General Research and Hermeneutical Principles:** the current seven records
  in these collections are draft records in the existing Naked Bible archive
  (four General Research, three Hermeneutical Principles). They stay available
  only through the explicitly enabled local preview. The 20 draft trails remain
  detail context through the existing preview projection.
- **Source identities:** CKL citations stay on CKL objects and child evidence;
  archaeology links resolve through existing study database source rows; map
  records keep their existing source metadata; Naked Bible observation source
  locators and official links resolve against the existing scholarly source
  registry and episode records. No registry or authoritative research database
  was added.

## 2. Unified projection contract

`GET /api/research/library` composes the existing adapters without writing or
ingesting research. Its versioned response includes:

- Normalized query scope, exact selected verse numbers, reference/text filters,
  subject/source/evidence filters, and preview state.
- `results` with stable identities qualified by source, original record ID,
  existing detail navigation, source attribution, evidence classification,
  authored references, relationship basis, reader-facing subjects, and any
  existing qualification/review metadata.
- `sources` with success, empty, partial, unavailable, or failed state,
  source completeness, known totals when available, returned counts, and a
  reason where a source could not finish.
- Overall completeness (`complete`, `partial`, or `unknown`), known and total
  matching counts, additional-result availability, and deterministic facets.
- Stable pagination metadata and query-bound continuation cursors. Results are
  sorted by source-qualified record identity before cursor offsets are applied.

Identical source-qualified records are emitted once; their authored references,
subjects, and source citations are combined. Distinct claims, arguments, and
interpretations retain distinct identities. A filter intersects the exact
selected verse set with each recorded anchor, so `Exodus 21:2,5` does not widen
to include verses 3 or 4. Chapter and passage-range anchors continue to disclose
their recorded scope. The service does not generate Scripture relationships.

Passage records without a supported anchor remain in their general collection.
Comparative, contextual, disputed, or interpretive relationship labels are
retained from their source adapters and are not recast as direct textual
evidence.

## 3. Search and subject mapping

Search is deterministic substring matching over record titles, explanations,
recorded references, subject/source labels, and available source metadata.
Scripture query normalization uses the existing reference parser and overlap
rules. No language model, vector database, or remote search provider is used.

The reversible reader-subject projection leaves original domain metadata on
each record and only adds subject IDs when current source metadata supports
them:

| Reader subject | Current mapping inputs |
| --- | --- |
| Biblical Narrative | Narrative Explorer section IDs; CKL book/literary fields; explicit Naked Bible literary/narrative domains or classifications |
| Archaeology & Ancient History | Narrative Explorer section IDs; CKL cultural-background/archaeology types; archaeology adapter; explicit Naked Bible historical/material-evidence metadata |
| Biblical Geography | Narrative Explorer section IDs; CKL place/route/region fields and recorded place metadata; map adapter; explicit Naked Bible geography metadata |
| Divine Council & Cosmic Geography | Narrative Explorer section IDs; explicit CKL metadata phrases; explicit Naked Bible domain terms |
| Themes & Biblical Connections | Narrative Explorer section IDs; CKL theme/covenant/theology fields; explicit Naked Bible thematic/connection metadata |
| People, Events & Relationships | Narrative Explorer section IDs; CKL person, group, event, institution, and relationship fields; explicit Naked Bible metadata |
| Language & Text | CKL language/text evidence types or explicit textual metadata; Naked Bible language domains/classifications and language, translation, manuscript, or textual criticism terms |

Records with insufficient or ambiguous metadata remain unclassified. A record
can match more than one subject while retaining one stable source-qualified
identity.

## 4. Completeness and pagination verification

The 100-record archaeology source page is no longer treated as a complete
catalog. The resolver exposes the full match count and stable offsets; the
unified service follows continuation pages before it reports a complete passage
result. General archaeology catalog retrieval pages through all reviewed items.
An exact 100-record passage result is complete; a 101-record result is partial
until its continuation is retrieved. If a later source page fails, already
retrieved records remain visible with failed/partial source status and an
unknown total.

Deterministic tests cover 123-record general and passage retrieval, 103-record
archaeology continuation, exact verse sets, source/subject/evidence/reference
filters, cross-adapter identity de-duplication, cursor mismatch, partial-source
failure, and the exact-100 boundary. Browser history coverage verifies Back and
Forward restore selected verses, filters, and the first-page cursor.

## 5. Public and editorial-preview isolation

Public observation retrieval still calls the publication-gated public
projection. All 610 current observations remain drafts. The route returns 404
for `preview=true` unless the application has the explicit local
`BHF_LOCAL_EDITORIAL_PREVIEW=1` opt-in and a local/development environment.
Preview responses use `no-store, private` headers; the frontend uses
`cache: no-store`, and the service worker always sends `/api/research/library`
directly to the network. No draft IDs, totals, facets, or cursor data are
returned by public General Research/Hermeneutical Principles requests.

Naked Bible records retain their speaker, episode, official links, exact source
locator, original explanation, authored Scripture relationships, evidence
classification, qualifications, competing interpretations, comparative
literature, verification status, and existing trail context. Public detail
projection now includes the existing competing-interpretation and comparative
literature fields as well. The existing public episode catalogue remains
catalogue-only unless a separately reviewed observation passes its publication
gates.

The archive-to-public-projection equality regression still passes; no public
catalogue or observation eligibility changed. Continuation cursors are bound
to preview state, so a local draft cursor cannot be replayed against a public
query.

## 6. Performance profiling

The Phase 5D.4 local browser measurement was about 41 seconds for the first
canonical collection request. Its local JSON-repository control measured
28.88 seconds to initialize and 0.037 seconds for Psalm 82 retrieval. This
checkout has no `.bhf/ckl.sqlite`, so the default local configuration uses the
same JSON fallback.

In a matched cold/warm profile on this checkout, loading the JSON CKL took
29.304 seconds. Creating the unified projection for 687 CKL objects and 4,424
source-qualified list records took 1.010 seconds on the first call; reusing the
same initialized read-only library and cached list projection took 0.000061
seconds. The cache returns a shallow list view and only copies a record when a
duplicate must be merged, avoiding repeated normalization and deep copies.

The matched HTTP profile used the same Docker container, JSON fallback, and
Psalm 82 Narrative Explorer request in isolated baseline and Phase 5D.5
processes. Baseline cold/warm times were 13.263/1.605 seconds; Phase 5D.5
cold/warm times were 35.422/1.713 seconds. Both returned HTTP 200 with six
items and complete coverage. This measured route did not improve: its cold
request was slower in the Phase 5D.5 run, while warm time was nearly the same.
The separately measured CKL JSON load was about 29 seconds in both revisions
(28.883 seconds baseline, 29.304 seconds Phase 5D.5), indicating that source
loading remains the dominant cost. The request timing difference was not
isolated to a specific internal stage, so no causal improvement is claimed.

The targeted optimization is limited to reusing the initialized CKL provider
and unified list projection; it does not remove cold JSON parsing. The
Phase 5D.4 approximately 41-second first browser collection request is not
claimed as fixed. SQLite-backed Selenium runs verified behavior but were not
used as substitutes for this fallback profile. Serialization and browser
rendering were not isolated as measurable bottlenecks.

## 7. Desktop and mobile screenshots

Selenium captured the passage-scoped library at 320, 390, 768, and 1440 CSS
pixels in both light and dark themes:

- [320 light](phase5d5-screenshots/phase5d5/research-library-320-light.png)
- [320 dark](phase5d5-screenshots/phase5d5/research-library-320-dark.png)
- [390 light](phase5d5-screenshots/phase5d5/research-library-390-light.png)
- [390 dark](phase5d5-screenshots/phase5d5/research-library-390-dark.png)
- [768 light](phase5d5-screenshots/phase5d5/research-library-768-light.png)
- [768 dark](phase5d5-screenshots/phase5d5/research-library-768-dark.png)
- [1440 light](phase5d5-screenshots/phase5d5/research-library-1440-light.png)
- [1440 dark](phase5d5-screenshots/phase5d5/research-library-1440-dark.png)

## 8. Actual test results

The final affected backend set passed **108 tests** in 298.28 seconds, with
one existing Starlette deprecation warning. It covered the unified service and
route, archaeology resolver and service, public projection equality, preview
isolation, and Narrative Explorer API/UI configuration. The frontend suite
passed **21 tests**.

The dedicated Selenium acceptance suite passed **17 tests** in 167.51 seconds,
including passage/library workflows and screenshots at 320, 390, 768, and 1440
pixels in both themes. Separate ordered GUI gates passed connectivity smoke
(**3 tests**) and mobile acceptance (**5 tests**).

The full non-slow ordered GUI run had **65 passed and 3 failed**. Each failure
was reproduced on a clean baseline worktree at `3c066bd83100170a3cf1374dd973e93544ad1431`:
the Acts/route Back/Forward return timeout, the controlled empty-projection
recovery timeout, and an existing responsive test expecting three overview
actions while the baseline already renders four. None involved the new
research-library assertions.

Framework validation passed (**94 modules valid**). A package wheel built
successfully with `pip wheel --no-deps --no-build-isolation` (48,346,673 bytes).
The package/dependency checks had **8 passed, 1 failed**: the existing
undeclared-import audit reports `anthropic` and `starlette`. The same audit
failed identically on the clean baseline (`anthropic`, `starlette`; 1 failed,
2 passed), and this change adds no direct Starlette import. Python compilation,
Markdown screenshot-link checks, and `git diff --check` passed.

## 9. Files modified

- Backend aggregation and routing: `bhf_web/services/unified_research.py`,
  `bhf_web/routes/unified_research.py`, `bhf_web/app.py`.
- Existing retrieval adapters and public/local detail projection:
  `bhf_agent/archaeology_resolver.py`, `bhf_agent/archaeology_service.py`,
  `bhf_web/services/narrative_explorer.py`,
  `bhf_web/services/naked_bible_editorial_preview.py`,
  `bhf_web/routes/naked_bible.py`.
- Companion/library UI and release assets: `bhf_web/static/unified-research-library.js`,
  `bhf_web/static/resource-router.js`, `bhf_web/static/study-companion.js`,
  `bhf_web/static/companion-history.js`, `bhf_web/static/styles/companion.css`,
  `bhf_web/static/style.css`, `bhf_web/static/sw.js`,
  `bhf_web/templates/index.html`.
- Regression tests modified: `tests/frontend/companion-history.test.js`,
  `tests/frontend/passage-navigation.test.js`,
  `tests/frontend/resource-router.test.js`,
  `tests/frontend/study-companion-layout.test.js`,
  `tests/test_archaeology_resolver.py`, `tests/test_archaeology_service.py`,
  `tests/test_narrative_explorer_ui_config.py`,
  `tests/test_unified_research.py`, `tests/test_unified_research_route.py`, and
  `tests/gui/test_unified_research_library.py`. Existing Narrative Explorer API,
  public projection, and editorial-preview suites were also run.
- Eight responsive screenshots in `docs/navigation/phase5d5-screenshots/`.

No CKL object, source identity, source lock, Naked Bible archive record,
relationship, research trail, verification task, review status, publication
eligibility, or generated database was changed.

## 10. Remaining limitations

- A missing local CKL SQLite index leaves cold JSON source loading near 29
  seconds. The cache reduces repeated projection work, not initial source
  loading.
- Public Naked Bible currently has zero publication-eligible observations, so
  the public unified service reports no NBP observations while retaining its
  public catalogue as a separate destination.
- The library exposes existing research trails only through observation detail
  context. Interactive trail browsing remains Phase 5D.6 work.
- The unified pagination contract is deterministic while its underlying source
  snapshots remain unchanged between requests; the existing sources do not
  expose a versioned cross-database snapshot token.

## 11. Phase 5D.6 implementation requirements

1. Add an interactive trail reader over the existing 20 draft trails and their
   source observation metadata. Keep the current trail records read-only.
2. Preserve exact source observation identities, authored relationships,
   competing interpretations, caveats, and open verification tasks at each
   step. Do not synthesize new relationship edges from trail order.
3. Keep any trail containing unpublished research behind the same explicit
   local preview gate and no-store policy; keep public catalogue entries
   distinct from reviewed research observations.
4. Reuse unified research record details, companion history, and current
   responsive Study Companion layout. Preserve reader selection and trail
   position through Back, Forward, and Return to Passage.
5. Add deterministic trail-step navigation, skip/return behavior, accessibility,
   publication-isolation, and desktop/mobile browser regression coverage.
