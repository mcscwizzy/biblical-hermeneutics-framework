# PLAISIO Phase 5D.6 — Interactive Research Trails

Branch: `plaisio-interactive-research-trails` (based on `plaisio-research-performance` at `4b2b5140`).

This phase turns the existing consolidated research trails into a read-only,
Scripture-scoped study pathway inside the existing Explore library and Study
Companion. It does not create or revise trail records, observations, Scripture
relationships, caveats, verification tasks, publication eligibility, or CKL
scholarship. The consolidated trail and archive files remain unchanged.

## 1. Verified trail inventory

The authoritative input is
`docs/narrative-explorer/naked-bible-transcript-audit/consolidation/consolidated-research-trails.jsonl`,
reconciled with the existing Naked Bible archive and preview projection.

Verified baseline:

- **20** consolidated trails; all 20 have `status: "draft"`.
- **172** ordered steps across the 20 trails.
- **20** unique, stable `trail_id` values.
- **140** unique archive observation IDs referenced by steps; all 172 steps
  resolve to an original draft archive observation in the current snapshot.
- **41** recorded deferred steps (kept as explicit deferred metadata, not silently
  promoted into the ordered steps).
- **504** recorded anchor entries covering **421** unique Scripture references.
- **172** steps have a recorded `linking_rationale` and `relationship_type`.
- **84** recorded trail caveats across all 20 trails; every trail records at
  least three caveats.
- **19** distinct step relationship types are present, most commonly
  `interpretive_association` (71 steps), followed by `intertextual` (13) and
  `language_and_theological` (9).
- **0** missing or unresolved observations in the current archive. The service
  still preserves any future missing or unavailable step explicitly as an
  unavailable step with its recorded order and rationale.

Mapping from existing trail data to the interface:

| Existing field | Interface / retrieval use |
| --- | --- |
| `trail_id` | Stable detail, step, and Explore route identity |
| `title`, `description` | Explore cards, Dig Deeper choices, reader heading and context |
| `status` | Review status badge and draft/public gate |
| `connection_type`, `facets` | Browse metadata and searchable descriptive fields |
| `anchors` | Passage relevance only; also shown as recorded trail anchors |
| `caveats` | Trail-level interpretive caveats in the reader |
| `deferred_steps` | Explicit "Deferred steps not linked in this trail" disclosure |
| ordered `steps[].order` | Reading sequence and direct step navigation, never a relationship claim |
| `steps[].observation_id` | Source-qualified step identity and observation resolution |
| `steps[].linking_rationale`, `relationship_type` | Recorded rationale and relationship type at each step |
| `steps[].episode_number`, `source` | Step attribution alongside the full observation record |

| Trail ID | Title | Steps | Connection type | Deferred |
| --- | --- | ---: | --- | ---: |
| `opus-trail-01-deuteronomy32-worldview` | Deuteronomy 32 and the allotted nations | 16 | interpretive | 2 |
| `opus-trail-02-two-powers-angel-of-yahweh` | The Name, the Angel of Yahweh and a second divine figure | 15 | interpretive | 0 |
| `opus-trail-03-watchers-nephilim-giants` | Watchers, Nephilim and giant clans | 13 | interpretive | 4 |
| `opus-trail-04-ane-comparison` | Ancient Near Eastern comparison in practice | 9 | interpretive | 4 |
| `opus-trail-05-melchizedek` | Melchizedek and royal priesthood | 8 | interpretive | 1 |
| `opus-trail-06-afterlife-sheol-gehenna` | Death, Sheol, Gehenna and necromancy | 12 | interpretive | 5 |
| `opus-trail-07-1-samuel-text-and-history` | 1 Samuel: text-critical and historical questions | 12 | interpretive | 7 |
| `opus-trail-08-jude-second-temple` | Jude and Second Temple sources | 6 | interpretive | 4 |
| `opus-trail-09-servant-and-paul` | Isaiah's servant and Paul's use of the Old Testament | 10 | interpretive | 0 |
| `discovery-trail-01-greek-bible-of-the-apostles` | The Greek Bible of the apostles | 8 | textual_and_intertextual | 1 |
| `discovery-trail-02-moses-and-sinai-in-the-gospels` | Sinai again: Moses and the mountain in the Gospels | 8 | literary_theological | 0 |
| `discovery-trail-03-named-powers-behind-plague` | Famine, plague and pestilence as defeated powers | 3 | ancient_near_eastern_and_theological | 1 |
| `discovery-trail-04-difficult-words-in-worship` | Difficult words in tabernacle and temple worship | 7 | language_and_sacred_space | 2 |
| `discovery-trail-05-day-of-atonement-patterns` | The Day of Atonement beyond Leviticus 16 | 5 | ritual_and_intertextual | 0 |
| `discovery-trail-06-chaos-sea-creation-to-new-creation` | The sea: from creation to "no more sea" | 8 | biblical_theology_and_comparative | 0 |
| `discovery-trail-07-naming-god` | What Israel called its God, and who else shared the words | 8 | language_and_biblical_theology | 1 |
| `discovery-trail-08-gog-bashan-and-the-far-north` | Hermon, Bashan, Zaphon and Gog | 3 | geography_and_comparative_literature | 3 |
| `discovery-trail-09-popular-claims-tested` | Popular claims tested against the evidence | 5 | method_and_misunderstood_passages | 4 |
| `discovery-trail-10-reading-revelation-with-the-old-testament` | Reading Revelation with the Old Testament open | 9 | intertextual | 2 |
| `discovery-trail-11-samuel-as-literature` | Echoes and reversals in 1 Samuel | 7 | literary | 0 |

## 2. Retrieval and navigation architecture

A read-only `ResearchTrailService` projects the existing consolidated trails;
there is no separate trail database, no new table, and no copied scholarship.

Read endpoints, added to the existing unified research route module:

- `GET /api/research/trails` — browse, search, and passage-filter trail
  summaries. Search covers title, description, connection type, facets, and
  recorded step rationale/relationship text. Each result omits per-step records
  to keep browse payloads light. Filters support `book`/`chapter`,
  `verse_start`/`verse_end`, `selected_verses`, `reference`, `connection_type`,
  and `preview`.
- `GET /api/research/trails/{trail_id}` — trail metadata, recorded ordering,
  step overview metadata, caveats, anchors, deferred steps, coverage, and
  preview/draft state.
- `GET /api/research/trails/{trail_id}/steps/{order}` — one ordered step with
  its recorded rationale/relationship/attribution and resolved original
  observation record. The step carries `source_id` and `record_identity`
  (`naked_bible_podcast|<observation_id>`) for source-qualified identity.
- `GET /api/research/library` retains its existing contract and now also reports
  `research_trails: {available, count, preview_only}` so the existing Explore
  library can gate its trails navigation without a second discovery request.

Passage relevance is computed only from recorded trail `anchors`, using the
existing `standard_reference_spans` and `scripture_reference_overlaps`
helpers. Trail step order is never used to infer relevance or a biblical
relationship, and observation-level Scripture relationships are not used as a
stand-in for trail anchors.

Each step resolves to its original archive observation through the existing
preview record projection (`build_observation_record` in
`naked_bible_editorial_preview.py`), which reuses `_record`, the existing
source-qualified observation detail shape. A missing observation is returned
with `step_status: "unavailable"` and `unavailable_reason:
"source_observation_unavailable"`; an observation not available in a
projection uses `"source_observation_not_available_in_projection"`. Unavailable
steps keep their order and rationale in detail/overview responses.

Navigation reuses the existing Study Companion routing and companion history.
The trail reader is the native `research_trail` resource handled by
`resource-router.js`; it is not a new primary destination or history stack.
History snapshots carry `resource: "research_trail"`, the existing selection
and reader state, `researchState` (including the `"trails"` scope), and a
normalized `trailReader` object for trail ID, step order, preview mode,
connected passage, origin mode, origin selection, origin reader position, and
research view state. Existing back/forward and `returnToPassage` behavior is
used for the surrounding navigation.

## 3. Existing components reused

- **Backend research projection:** `bhf_web/services/research_trails.py` reuses
  `load_trails_only`/`load_preview_snapshot`, `build_observation_record`,
  `trail_caveats`, existing public observation gating (`public_observations`),
  `standard_reference_spans`, and `scripture_reference_overlaps`. The preview
  module now caches its snapshot by file signature so repeat reads avoid
  repeated archive parsing; existing helpers and their behavior were preserved.
- **Existing routes and runtime:** `bhf_web/routes/unified_research.py` extends
  the unified research router and its `PREVIEW_HEADERS` (`no-store, private,
  max-age=0`); `bhf_web/app.py` wires the service and computes
  `publicResearchTrailsAvailable` for the existing runtime config.
- **Explore library:** `bhf_web/static/unified-research-library.js` retains the
  existing unified library shell and adds a trails scope, scope tab, search and
  connection filters, trail cards, preview disclosure, and
  `onOpenTrail` callback. There is no new primary navigation destination.
- **Resource router and observation detail:** `bhf_web/static/resource-router.js`
  registers the native `research_trail` resource, shares the extracted
  `nakedBibleDetailBody` renderer with Naked Bible observations, and connects
  callbacks for trail state, connected Scripture, return to trail, and return
  to original passage.
- **Study Companion:** `bhf_web/static/study-companion.js` uses the existing
  companion state, Dig Deeper section, Explore overview, history integration,
  reader navigation APIs (`navigateFromReference`, `navigateToPassage`), and
  native resource dispatch. Dig Deeper adds only the trail discovery block;
  the existing featured-discovery cap and full results navigation are
  untouched.
- **History:** `bhf_web/static/companion-history.js` extends the existing
  snapshot normalizer with `trailReader` and the `"trails"` research scope; no
  parallel history system was introduced.
- **Presentation:** `bhf_web/static/styles/companion.css` uses the established
  theme variables and responsive layout; `bhf_web/static/research-trail-reader.js`
  reuses the shared observation detail renderer and existing Study Companion
  sheet/reader shell.
- **Offline boundary:** `bhf_web/static/sw.js` keeps trail API paths out of
  service-worker caching and precaches only versioned static assets, never trail
  JSON or draft content.

## 4. Passage-oriented trail discovery

In Study Companion's Dig Deeper section, the existing template block
`data-companion-trail-discovery` is rendered only when public trails are
available or local editorial preview is enabled. The production default with
zero eligible public trails renders no discovery UI. When a passage is selected
in passage mode, the companion requests `/api/research/trails` with the
passage's book, chapter, range/selected verses, and preview mode when the
explicit local preview gate is enabled.

The discovery block:

- appears only when the selected passage matches at least one recorded trail
  anchor and at least one step is available;
- shows a concise status, for example "This passage appears in N draft research
  trails · local preview." and the action heading "Follow a research trail";
- shows at most **three** trail choices, each with recorded title, available step
  count, total step count, review status, and an accessible "Follow research
  trail: …" label;
- shows "View all matching research trails" when more than three trails match,
  opening the existing Explore library directly in its trails scope;
- does not show unrelated trails, and derives matching only from recorded
  anchors;
- preserves the existing maximum of three featured research discoveries and
  the existing full passage-results navigation controls.

Selecting a choice opens the existing `research_trail` resource at step 1 and
records whether the trail was opened from passage, Explore, or Dig Deeper.

## 5. Interactive trail reader behavior

The trail reader (`bhf_web/static/research-trail-reader.js`) provides an
ordered, accessible study experience inside the existing resource panel:

- trail title, description/research framing, connection type, review/draft
  status, and preview notice;
- an explicit pathway disclosure: *"A research trail is a research pathway, not
  a prescribed theological conclusion. Step order does not create a biblical
  relationship."*;
- interpretive caveats in a disclosure ("Interpretive caveats"), plus any
  recorded "Deferred steps not linked in this trail";
- ordered step overview with direct navigation to every available step,
  including an accessible `Step N of M: title` label and current-step marking;
- current step position ("Step 3 of 8"), recorded linking rationale, source
  attribution, relationship type, and episode metadata;
- the original observation through the shared `nakedBibleDetailBody` renderer,
  preserving speaker and episode attribution, official episode/transcript
  links, source locators, Scripture relationships, original explanation,
  evidence classification, qualifications, comparative literature, verification
  tasks, and competing interpretations where recorded;
- "Scripture in this step" links that open the associated recorded Scripture
  passage in the reader while preserving the trail and step;
- Previous and Next controls, "Return to trail", "Return to research trails",
  and "Return to original passage" when an origin passage is stored;
- a polite status region for loading, unavailable-step, step-change, and
  passage-navigation feedback;
- accessible step regions (`aria-label` updated per step), visible focus
  indicators, keyboard-operable native controls, and 44 px touch targets.

Step updates use an abort controller, a monotonically increasing request
sequence, and current-state comparison so rapid Previous/Next or direct step
changes cannot render stale asynchronous responses. Unavailable steps render an
explicit unavailable message with their recorded rationale rather than dropping
the step silently.

The reader does not synthesize transitions or explanations from step order. It
only displays the existing recorded title, rationale, relationship type,
caveats, deferred records, and source observation details.

## 6. Desktop and mobile screenshots

Screenshots were captured by the Selenium acceptance suite in the local
editorial-preview fixture at 320, 390, 768, and 1440 CSS pixel widths in light
and dark themes. Four existing trails with different sizes and relationship
types were used (3-step Gog/Bashan trail, 6-step Jude trail, 8-step Greek Bible
trail, and 16-step Deuteronomy 32 trail):

- [Discovery — 1440 light](phase5d6-screenshots/phase5d6/trail-discovery-1440-light.png)
- [Greek Bible trail reader — 320 light](phase5d6-screenshots/phase5d6/trail-reader-greek-320-light.png)
- [Greek Bible trail reader — 1440 light](phase5d6-screenshots/phase5d6/trail-reader-greek-1440-light.png)
- [Jude trail reader — 320 dark](phase5d6-screenshots/phase5d6/trail-reader-jude-320-dark.png)
- [Jude trail reader — 768 dark](phase5d6-screenshots/phase5d6/trail-reader-jude-768-dark.png)
- [Gog/Bashan trail reader — 390 light](phase5d6-screenshots/phase5d6/trail-reader-gog-390-light.png)
- [Gog/Bashan trail reader — 1440 dark](phase5d6-screenshots/phase5d6/trail-reader-gog-1440-dark.png)
- [Deuteronomy 32 trail reader — 390 dark](phase5d6-screenshots/phase5d6/trail-reader-deuteronomy-390-dark.png)
- [Deuteronomy 32 trail reader — 768 light](phase5d6-screenshots/phase5d6/trail-reader-deuteronomy-768-light.png)

The screenshots cover both themes, each required width, the mobile Study
Companion sheet layout, dark/antique-gold and light/parchment palettes, and
reader headings/caveats/step controls.

## 7. Navigation continuity verification

The complete round trip was implemented and exercised in both unit and browser
tests:

`Scripture → Dig Deeper → Research Trail → Step → Connected Scripture → Return to Trail → Return to Original Passage`.

Verified behavior:

- Dig Deeper opens the trail at step 1 from the selected passage; the hidden
  discovery UI stays hidden for nonmatching passages and when no eligible
  trails exist.
- Changing steps through Previous/Next or direct overview selection updates the
  reader and pushes the existing companion history snapshot; rapid changes
  ignore stale responses.
- Opening a connected Scripture link moves the existing Bible reader to that
  reference and preserves the active trail, step, and origin metadata. The
  "Return to trail" action reopens the reader at the preserved step.
- "Return to original passage" restores the original reader tab, translation,
  exact verse selection/range, selected text/word, and saved reading position
  through the existing reader navigation APIs.
- Browser Back and Forward restore the trail resource, current step, selection,
  reader position, and research state through `companion-history.js`. The
  existing reader navigation records each visited passage as a history entry;
  the round-trip test accounts for those entries while confirming that the
  trail/step context is preserved and that the original passage returns with
  the documented state.
- Explore opens trails with the existing library state preserved in
  `returnResearchState`; "Return to research trails" returns to the same
  browse/search/filter context.
- Open observation detail is the real shared detail renderer at the selected
  step; no copied observation records are stored for trail navigation.

Unit coverage in `tests/frontend/research-trails.test.js` (7 tests) verifies
reader loading/direct step selection/unavailable steps/returns, rapid stale
response rejection, library trail cards and search/open, hidden navigation,
history normalization, and companion/router wiring. Focused browser coverage
in `tests/gui/phase5d6/test_research_trails.py` verifies the full Dig Deeper
round trip, Explore trail library, and responsive screenshots.

## 8. Performance measurements

Measurements were taken on the final implementation with the project virtual
environment. Service measurements are medians of repeated warm calls after one
priming call; HTTP measurements are warm medians through FastAPI's test client
for the existing preview-enabled app (nine samples each).

Service-level:

| Operation | Warm median | Notes |
| --- | ---: | --- |
| Preview trail list (20 summaries) | 0.150 ms | No per-step records in list payload |
| Preview trail detail (`opus-trail-01-deuteronomy32-worldview`) | 0.059 ms | Reuses cached file snapshot and summary cache |
| Preview trail step | 0.262 ms | Resolves one original observation record |
| Preview passage search (Deuteronomy 32) | 0.503 ms | Anchor overlap only |
| Public trail list | 0.032 ms | Empty projection; 0 eligible trails |

Fresh-process cold availability (including the one-time snapshot load) measured
**133.84 ms** for the 20-trail draft preview and **7.35 ms** for the empty public
projection. These measurements vary with disk temperature; the key property is
that repeated requests do not reparse the archive/trail files and the public
path does not read the draft archive.

HTTP-level (preview-enabled TestClient):

| Endpoint | Warm median | Response bytes |
| --- | ---: | ---: |
| `GET /api/research/trails?preview=true` | 5.57 ms | 22,587 |
| `GET /api/research/trails/opus-trail-01-deuteronomy32-worldview?preview=true` | 4.87 ms | 13,315 |
| `GET /api/research/trails/opus-trail-01-deuteronomy32-worldview/steps/1?preview=true` | 5.36 ms | 12,528 |
| `GET /api/research/trails?book=Deuteronomy&chapter=32&preview=true` | 5.64 ms | 5,841 |
| `GET /api/research/trails` (public, no eligible trails) | 4.60 ms | 283 |

Trail retrieval does not touch the CKL SQLite index or CKL JSON sources and
does not load all observation details during browse requests. Browse uses
lightweight summaries; detail reuses the summary projection; only a step request
builds one full observation detail record. File-loading caches are keyed by file
signature/trails identity so repeated requests reuse the parsed snapshot and
file changes invalidate it.

## 9. Editorial isolation verification

- All 20 current trails remain `draft`; no trail record, archive observation,
  relationship, verification task, review status, or publication eligibility
  was modified. The trail/archive/public file hashes were compared before and
  after preview retrieval in `tests/test_research_trails.py`.
- The existing editorial-preview gate (`BHF_LOCAL_EDITORIAL_PREVIEW=1` plus
  local/development environment, rejecting production/Vercel/known deployment
  markers) is required for `preview=true`. Public or preview requests without
  the gate return 404 with `no-store, private, max-age=0`; public endpoints
  fail closed with an empty projection and no draft titles, counts, search
  results, identifiers, or step metadata.
- Preview responses retain `no-store, private, max-age=0` on list, detail, step,
  validation errors, and unavailable errors.
- Public trail eligibility requires a `published` trail whose every step
  observation is in the existing public observation projection. A synthetic
  test verifies an eligible published trail is served publicly while a draft
  sibling with the same public observation is hidden.
- Public UI gates: Explore shows "Research Trails" only when public trails are
  available or local preview is enabled; the library trails tab derives
  availability from `/api/research/library`; Dig Deeper renders the trail
  discovery block only when `publicResearchTrailsAvailable` or local editorial
  preview is enabled. With the default zero-public-trail runtime, the trail
  discovery markup and heading are absent from the rendered page (verified with
  a default-environment request: `publicResearchTrailsAvailable: false`, no
  `data-companion-trail-discovery`).
- Service-worker caching excludes `/api/research/trails` and all detail/step
  paths via the existing no-store network bypass; only package static assets
  (with `phase5d6` cache keys) are added to the precache list. No trail JSON is
  placed in offline packs.
- Existing public catalogue and research projection behavior remains intact;
  public Naked Bible observations remain zero in the current data.

## 10. Actual regression results

Run in the project worktree with the project virtual environment:

- Frontend suite (`node --test tests/frontend/*.test.js`): **276 passed, 0
  failed** (includes 7 new research-trail tests).
- Focused research/backend set (`tests/test_research_trails.py`,
  `tests/test_naked_bible_editorial_preview.py`,
  `tests/test_unified_research.py`, `tests/test_unified_research_route.py`,
  `tests/test_narrative_explorer_ui_config.py`,
  `tests/test_naked_bible_public_projection.py`,
  `tests/test_naked_bible_research.py`): **70 passed** in 4.27 s.
  - `tests/test_research_trails.py` alone: **10 passed** (inventory, lightweight
    list/search, anchor-only relevance including a no-anchor/no-relationship
    negative test, detail/caveats/deferred, all 172 step resolutions, explicit
    unavailable step, public/preview hashes and isolation, synthetic published
    trail vs draft sibling, route contract/gate/no-store).
- Framework validation (`python tools/validate.py framework/`): **OK — 94
  module(s) valid**.
- Focused browser acceptance (`BHF_WEBDRIVER_URL=http://localhost:4444/wd/hub`,
  `BHF_GUI_BROWSER_HOST=172.18.0.1`,
  `BHF_GUI_ARTIFACTS_DIR=docs/navigation/phase5d6-screenshots`): **10 passed**
  in 93.21 s (round-trip flow, Explore trail library, and eight responsive
  screenshots).
- `git diff --check`: clean.
- `tests/test_web_app.py::WebAppTests::test_index_static_assets_are_same_origin_behind_https_proxy`
  remains a **pre-existing failure**: the base commit's template already used
  `phase5d5` asset queries while the test expects `20261221nav1`; this phase
  only advances the changed asset queries to `phase5d6` and did not introduce
  the mismatch. No unrelated baseline failure was used to hide a regression.
- The new/modified asset queries were verified in tests; the existing service
  worker assertion for `study-companion.js?v=phase5d5` remains satisfied by the
  retained legacy precache entry while the template loads the new
  `phase5d6` asset key. `test_manifest_and_offline_assets_load` passes.

No unavailable test is claimed as passing. The full legacy non-slow GUI suite
and unrelated legacy consolidation suites were not rerun in this phase (they
are outside the focused trail change and have separately documented baseline
failures).

## 11. Remaining limitations

- All 20 trail records are still drafts. In production with the current data,
  public Research Trails correctly shows no trails and no Dig Deeper trail
  discovery; a full public trail experience requires reviewed, published trail
  records whose steps reference publication-eligible observations. That is a
  content/publication workflow, not a UI capability added here.
- The public service supports published eligible trails and has synthetic test
  coverage, but no live published trail exists in the current archive to
  inspect in a production browser run.
- Trail detail returns recorded trail anchors as references; it does not
  invent per-trail "central question" text beyond the recorded title and
  description. Any future explicit question field would need a reviewed source
  field.
- Reading a trail still uses the existing companion sheet/panel; the trail
  reader is intentionally an ordered reader, not a network graph or a new
  primary route.
- The existing `test_web_app.py` asset-version expectation mismatch and the
  separately documented legacy baseline suites remain outside this phase.
- Browser acceptance used the local editorial-preview fixture; no Vercel
  deployment or production publishing change was performed.

## 12. Phase 5D.7 acceptance requirements

1. Add reviewed trail publication workflow support only through the existing
   scholarly review/publication authority; do not make trails public by
   changing draft records or bypassing observation eligibility.
2. Verify published trail retrieval, search, passage discovery, and eligible
   public step detail end to end in a production-like browser environment once
   at least one reviewed trail and its public observations exist.
3. If future trail records add a distinct central research question field,
   project and display it explicitly rather than inferring it from title or
   step order.
4. Keep trail/archive/source locks and CKL integrity checks aligned for any
   reviewed curation change; do not revise scholarship as a side effect of
   publication UI work.
5. Preserve the current read-only contract, no-store preview behavior,
   service-worker exclusion, step-level source-qualified identity, rapid-change
   stale-response guards, and full round-trip continuity coverage.
6. Continue to preserve baseline failures accurately and run the focused trail,
   unified research, editorial isolation, frontend, framework, and responsive
   browser acceptance suites before completion.
