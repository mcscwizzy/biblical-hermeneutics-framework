# PLAISIO Phase 5D.3: Unified Research Navigation Audit

## Scope and verified baseline

The audit starts from `plaisio-editorial-research-preview` at `70501a3913f6dd38feb9ab1a0da7c49ce3ed7d40`, which matched the freshly fetched `origin/plaisio-editorial-research-preview` ref. The dedicated audit branch was created from that commit.

The working tree already had an uncommitted change to `bhf_web/static/study-companion.js` and an unrelated untracked Markdown file. Both were preserved. The working-tree JavaScript adds `naked_bible` to the companion’s current detail ID handling; neither file is included in this audit commit. State findings below distinguish the committed branch behavior from that working-tree edit where they differ.

The Phase 5D archive and projections currently contain:

| Measure | Verified result |
| --- | ---: |
| Draft observations | 610; all 610 have `review_status: draft` |
| Scripture relationships | 2,351; the sum of record-level declared counts is also 2,351 |
| Biblical books represented | 61 |
| Chapters represented | 772 |
| Consolidated trails | 20, all with `status: draft` |
| Ordered trail steps | 172; the trail schema has no per-step status field |
| Open verification tasks | 121 |
| Public episode catalogue | 479 episodes |
| Public Naked Bible observations | 0 |

The archive’s `phase5d` block says publication eligibility and the public projection did not change. The public JSON projection has 479 episode records and zero observations. These are different surfaces from the local editorial preview.

## 1. Current navigation map

```mermaid
flowchart TD
  Dock["Application dock\nBible · My Study · Explore · More"]
  Dock --> Bible["Bible reader\nsearch · translation · tabs · recent passages"]
  Dock --> MyStudy["My Study\nCurrent: Notes · Highlights · Saved Studies\nProposed: HEAR notes · Reading History"]
  Dock --> Explore["Explore\nCompanion collection cards"]
  Dock --> More["More → Settings dialog\nappearance · offline · app info"]

  Bible --> Actions["Selected-passage actions\nExplore · Note · Highlight"]
  Bible --> Companion["Study Companion"]
  Actions --> Companion
  Companion --> Tyndale["Tyndale Study Notes\npassage commentary"]
  Companion --> Discoveries["Explore this passage\nup to 3 featured records"]
  Companion --> Dig["Dig Deeper"]
  Dig --> Narrative["Explore the Narrative\nNarrative Explorer engine"]
  Narrative --> Topics["6 current topics\nNarrative · History · Geography · Divine Council · Themes · People"]
  Narrative --> Trails["Narrative connection/trail views"]
  Narrative --> Sources["Browse research sources"]
  Dig --> Places["Places & Locations"]
  Explore --> Cards["Archaeology · People · Themes · Timeline\nTyndale · Canonical Knowledge"]
  Sources --> Maps["Maps Explorer"]
  Sources --> Archaeology["Browse All Archaeology"]
  Sources --> Podcast["Naked Bible Podcast episode catalogue"]
  Sources --> Crossrefs["Cross References · Timeline · passage archaeology"]
  More --> Translation["Translation selection/import\ncurrently in the Bible reader header"]

  Preview["Local editorial preview only"] --> PreviewCollections["General Research · Hermeneutical Principles"]
  Preview --> PreviewPassage["Draft observations linked to a passage"]
  PreviewPassage --> Details["Draft observation detail\nsource · qualifications · relationships · open tasks"]
```

The map shows the user-visible route structure, not the underlying API graph. The Narrative Explorer name is presented in the code and documentation; its current button label is “Explore the Narrative.” General Research and Hermeneutical Principles are local-preview collections and are not public navigation destinations.

| Entry point | Current destination and transition | Return path |
| --- | --- | --- |
| **Bible** dock item | Reader section; passage search, translation selector/import, chapter controls, recent passages, and reader tabs. | Dock item returns to Bible. Reader tab selection is stored separately from Companion history. |
| Selected passage **Explore** action | Opens the passage overview in Study Companion. | Companion back arrow from a detail; dock Bible; browser Back. |
| Selected passage **Note** / **Highlight** | Starts a personal action for the current selection. | Existing action state returns to the reader/companion. |
| Study Companion overview | Tyndale passage notes, passage-linked discoveries, and Dig Deeper. Add Note, Save Passage, and Compare Translations also appear in the overview action row. | Companion back arrow or close/collapse controls; browser history for resource transitions. |
| **Tyndale Study Notes** | Passage commentary in the overview and in the Tyndale workspace pane. The workspace tab is labelled “Tyndale Companion.” | Companion overview / passage; Back to Bible dock. |
| **Explore this passage** | Ranked passage discoveries open Canonical, Archaeology, or Naked Bible observation detail where an eligible record is available. The section currently renders only the ranked top three. | Companion back arrow and browser history. |
| **Dig Deeper → Explore the Narrative** | Opens the Narrative Explorer passage view. Its six categories are Biblical Narrative, Archaeology & Ancient History, Biblical Geography, Divine Council & Cosmic Geography, Themes & Biblical Connections, and People, Events & Relationships. | Narrative view Back controls, Return to Passage, Companion back arrow, browser history. |
| **Dig Deeper → Places & Locations** | Opens passage-oriented places, maps, and journey material. | Companion back arrow / Return to Passage. |
| **Browse research sources** | Opens a source list with Canonical Knowledge, Maps Explorer, Browse All Archaeology, Naked Bible Podcast episodes, plus passage tools for cross references, timeline, archaeology, and places. | In Narrative Explorer, “Return to Passage”; standalone routes return to the reader. |
| **Explore** dock item | Opens `renderExploreOverview()` in the Companion. Its six cards are Archaeology, People, Themes, Timeline, Commentary, and Canonical Knowledge. It does not open a unified search or the full Narrative Explorer taxonomy. | Dock Bible; Companion back/overview controls. |
| **My Study** dock item | Opens Notes, Highlights, and Saved Studies workspace views. The note editor offers optional HEAR prompts. Recent passages are currently a reader feature, not a My Study history view. A hidden “Studies” dock button is an inactive legacy alias in the template. | Dock Bible; Companion back. |
| **More** dock item | Opens a dialog titled “Settings.” It contains appearance, reader mode, install/update, offline storage/readiness, offline packs, sync, and About. | Close Settings; More remains in the dock. |
| Standalone Archaeology | `/archaeology`, with search/filter fields and record details. | “Back to reader.” |
| Naked Bible Podcast | `/research/naked-bible`, an episode catalogue with title/number search and contributor filtering. | “Return to Scripture” or browser Back. |
| Local editorial preview | `/research/naked-bible/editorial-preview`; General Research and Hermeneutical Principles are separate collections. Passage drafts are separately requested from the Companion. | Preview page returns to the podcast catalogue; catalogue then returns to Scripture. |

### Desktop and mobile flow differences

- At widths above 900 px, the dock is a compact control in the upper-right header area and the Companion is shown as a desktop workspace. The main research destinations remain Companion views or standalone routes.
- At 900 px and below, including 768 px, the dock becomes a fixed full-width bottom bar and the Companion becomes a bottom sheet with peek, study, and full states. Opening Explore or My Study requires the compact Companion workspace to become visible.
- The rendered dock order is **Bible → Explore → My Study → More** on both layouts because CSS reorders the HTML groups. The DOM and keyboard focus order remains **Bible → My Study → Explore → More**. This is a confirmed focus-order mismatch.
- The mobile dock can hide at the bottom of a long page to make room for the final content. That behavior is controlled by `updateAppDockVisibilityForScroll()` in `bhf_web/static/htmx-lite.js` and should be included in the responsive acceptance review.

## 2. Confirmed usability problems

The following are observed in code, templates, or stored metadata. Design recommendations are separated in the later sections.

| Finding | Evidence | Classification |
| --- | --- | --- |
| Visual dock order differs from keyboard/DOM order. | `bhf_web/templates/index.html` orders My Study before Explore; `bhf_web/static/styles/companion.css` applies group order 1, 3, 2, 4 at desktop and mobile breakpoints. | Confirmed accessibility defect. |
| “Explore” has several overlapping entry paths and does not open a complete library. | The dock calls `handlePrimaryNavigation()` and `renderExploreOverview()` in `bhf_web/static/study-companion.js`; the list is hard-coded to six items. Dig Deeper separately leads to Narrative Explorer and Places & Locations; its “Browse research sources” view has another set of links. | Confirmed duplicate navigation and partial coverage. |
| The Explore overview promises places and maps but its six-card list omits both. | `renderExploreOverview()` sets introductory copy naming places/maps, then renders `archaeology`, `people`, `themes`, `timeline`, `commentary`, and `canonical`. Maps are reachable farther down the research-sources path. | Confirmed label/destination mismatch. |
| Research navigation exposes implementation terms. | `index.html` and `resource-router.js` show “Canonical Knowledge,” “Maps Explorer,” “Advanced research workspaces,” “Research collections,” and “Browse research sources.” A reader must know whether these are subjects, source collections, or tools. | Confirmed terminology problem. |
| The same subject has multiple labels and locations. | “Tyndale Companion” vs “Tyndale Study Notes”; “Explore,” “Explore this passage,” “Explore the Narrative”; “Places & Locations,” “Maps Explorer,” and separate Archaeology. | Confirmed terminology/path overlap; consolidate labels. |
| Featured passage results have no complete-results action. | `rankPassageDiscoveries()` in `bhf_web/static/companion-discoveries.js` sorts and returns `.slice(0, 3)`. `renderPassageDiscovery()` renders only this result. “Browse research collections” is shown only for an empty/error state, not alongside featured results. | Confirmed discovery gap. Eligible records beyond the top three have no direct “all matches” route from this section. |
| Local preview disclosure is inconsistent. | The same `renderEditorialPreview()` maps all returned observations into the Companion without a cap, while reviewed discoveries show three. | Confirmed progressive-disclosure inconsistency; local preview can overwhelm the passage overview. |
| Old preview cards remain visible while a different passage request loads. | `renderEditorialPreview()` updates the status to “Loading local draft research…” but does not clear, hide, or mark the existing list busy before the next response. | Confirmed stale-content presentation defect. |
| Public observation detail navigation tries the local draft endpoint first. | `openNakedBibleDetail()` in `bhf_web/static/resource-router.js` requests `/editorial-preview/observations/{id}` for every ID, then falls back to the public endpoint. In production the gated preview route is not registered, so public records incur an unnecessary failed request. | Confirmed request-routing defect; does not expose drafts, but adds an avoidable request. |
| Naked Bible detail IDs do not survive Companion history normalization. | The current working-tree `study-companion.js` change includes `naked_bible` in `currentDetailId`, but `BHFCompanionHistory.normalize()` in `companion-history.js` retains detail IDs only for `canonical` and `archaeology`. The committed branch base does not include the working-tree change, so the baseline drops the ID even before history restoration. | Confirmed Back/Forward detail-restoration defect. Preserve the uncommitted change and fix/test the serializer in a later implementation phase. |
| Companion history does not snapshot the active reader tab or scroll position. | `historySnapshot()` stores a passage selection but no reader tab ID or viewport offset. `restoreHistorySelection()` calls `BHFReader.navigateToPassage()` on whichever reader tab is active when `popstate` runs. | Confirmed state-model gap; exact user-visible scroll behavior needs GUI verification. |
| Stored selection metadata can be skipped on restoration for the same passage range. | The history snapshot stores translation and selected text, but `selectionHistoryKey()` compares only book/chapter/verse range. `restoreHistorySelection()` returns early when that key matches. | Confirmed mismatch between serialized and compared state; add a regression for same-reference translation/text changes. |
| The public Naked Bible collection is source-browsable but not Scripture/subject-browsable. | `naked_bible_public.json` contains 479 episodes and 0 public observations. `/api/research/naked-bible` projects episode title, number, duration, date, contributors, speakers, URLs, and metadata status. `naked-bible-catalog.js` filters only title/number and contributor. | Confirmed library coverage limitation, consistent with the current public projection. Do not add draft links to production to close it. |
| The proposed My Study destination includes functions that are not all currently presented there. | Current My Study views are Notes, Highlights, and Saved Studies. The note editor has an optional HEAR prompt insertion action; recent passages appear in the Bible reader. There is no dedicated HEAR journal or reading-history view in My Study. | Confirmed current/proposed boundary. Surface recent passages and HEAR-formatted notes there using existing state first; a separate journal model would require a distinct product/data decision. |
| General Research/Hermeneutical Principles require a two-hop return to Scripture when opened from the preview page. | The preview page returns to the Naked Bible episode catalogue; that page returns to Scripture. | Confirmed extra return step in local preview only. Keep the gate; add a direct “Return to Passage/Scripture” path where context exists. |

### Lifecycle findings in `study-companion.js`

`renderEditorialPreview()` keys requests by book, chapter, verse range, and selected verses. It aborts the prior request and checks the pending key before rendering. The Companion context controller also uses a request sequence and selection key, and the resource router uses its own sequence for detail requests. From this inspection:

- A response for a different, earlier passage is guarded from replacing results for the current passage.
- `editorialPreviewLoadedKey` is a single last-successful key. A different passage key triggers a new request; the key alone does not block returning to a previous passage.
- The confirmed issue is that the previous card list remains visible until the new response arrives, so users can temporarily associate old observations with the new passage heading.
- Rapid-selection regression tests are still needed for abort timing and Back/Forward transitions, especially when a passage request is interrupted and retried.

## 3. Proposed unified information architecture

Keep the four primary destinations. Use consistent labels and route all research through one library shell while retaining the existing research engines and record identities.

```mermaid
flowchart TD
  Primary["Primary navigation"] --> Bible["Bible"]
  Primary --> MyStudy["My Study"]
  Primary --> Explore["Explore"]
  Primary --> More["More"]

  Bible --> Reader["Read Scripture\npassage actions · reader tabs"]
  Reader --> Companion["Study Companion"]
  Companion --> PassageActions["Passage actions\nNote · Highlight · Save · Compare"]
  Companion --> Notes["Study Notes\nTyndale Study Notes"]
  Companion --> Dig["Dig Deeper\n3 featured discoveries + View all"]

  Explore --> Library["One research library"]
  Dig --> Library
  Library --> Subjects["Browse by subject"]
  Library --> Sources["Browse by source"]
  Library --> PassageFilter["Filter by Scripture"]
  Library --> Trails["Research Trails"]
  Library --> General["General Research\nseparate from passage-linked results"]
  Library --> Methods["Hermeneutical Principles"]
  Subjects --> NE["Reuse Narrative Explorer retrieval, records, and details"]
  Sources --> Podcast["Naked Bible Podcast\nsource collection"]
  Sources --> TyndaleSource["Tyndale Study Notes"]
  Subjects --> Archaeology["Archaeology & Ancient History"]
  Subjects --> Geography["Biblical Geography"]

  MyStudy --> Personal["Current: Notes · Highlights · Saved Studies\nProposed: HEAR notes · Reading History"]
  More --> Settings["Settings · translations · offline · About"]

  Reader --> Observation["Research observation"]
  Observation --> Connected["Connected Scripture passage"]
  Connected --> Reader
  Observation --> Original["Return to original passage"]
  Original --> Reader
```

### Primary destinations

| Destination | Purpose | Implementation direction |
| --- | --- | --- |
| **Bible** | Scripture reading and passage-oriented study, including reader tabs, translation controls, and selected-passage actions. | Keep the reader and current selection model. Frontend navigation/order refinement only. |
| **My Study** | Personal notes, saved passages, highlights, HEAR notes, and reading history. Today it presents Notes, Highlights, and Saved Studies; HEAR prompts are optional note-editor content, and recent passages remain in Bible. | Frontend: expose recent passages here and make HEAR notes easy to find through the existing note editor/template. Reuse existing client state and saved-state views. A distinct journal data type would need backend work and should be avoided unless research shows that template-based notes are insufficient. Remove the hidden “Studies” alias when the nav is consolidated. |
| **Explore** | Complete research library: search, subjects, sources, Scripture filtering, trails, and general collections. | Build the landing and route shell inside current Study Companion/Narrative Explorer presentation. Add only a read-only aggregator if existing endpoints cannot supply the combined result set. Frontend first; backend only for unified search/facets. |
| **More** | Settings, translation management, offline resources, and application information. | Keep appearance, offline, install/update, and About. Add full translation management here while retaining the quick per-reader selector in Bible. Frontend reuse of current translation APIs. |

### Study Companion

Present three stable sections in this order:

1. **Passage actions** — Note, Highlight, Save Passage, and Compare Translations, enabled or scoped to the current selection.
2. **Study Notes** — Tyndale Study Notes, clearly named and readily available in the passage view.
3. **Dig Deeper** — up to three featured discoveries, then “View all research for [reference]” and subject/trail links.

This is a presentation change. Keep Tyndale’s independent attribution and the current Commentary/Study Notes service. Avoid making users infer the feature from “Tyndale Companion.”

## 4. Desktop, mobile, and visual recommendations

### Navigation behavior

- Use the same four labels, order, selected state, and focus order at every breakpoint: **Bible → My Study → Explore → More**. Align source order with visual order rather than using CSS-only reordering.
- Keep the desktop dock at its current header location and the mobile dock fixed at the bottom. Do not add subject categories to the primary dock.
- Keep the Study Companion beside the reader on desktop and as the existing sheet on mobile. At 768 px, continue using the compact sheet behavior unless later GUI evidence suggests a breakpoint change.
- In mobile passage view, keep the reference, Study Notes, “View all research,” and Back to Passage controls reachable without losing the reader’s selected passage. Retain large touch targets and safe-area padding.
- Treat the current bottom-of-page dock auto-hide as an explicit behavior in tests. Ensure the dock can be revealed and is not permanently hidden after navigation or focus changes.

### Visual review status

The browser access host reported unavailable, and the Docker daemon was not accessible in the current sandbox. I could not capture a fresh run at 320, 390, 768, or 1440 px. Existing Phase 5D Selenium captures were visually inspected at 390 and 1365 px in both themes; they show the olive/parchment surfaces, muted gold accents, readable source/qualification labels, and long expanded observation cards. They are preview-page captures, not a fresh audit of all current navigation states.

Existing captures:

- [Editorial preview, light, 390 px](../../../narrative-explorer/naked-bible-transcript-audit/consolidation/phase5d-browser-captures/naked-bible-editorial-preview-light-390.png)
- [Editorial preview, dark, 390 px](../../../narrative-explorer/naked-bible-transcript-audit/consolidation/phase5d-browser-captures/naked-bible-editorial-preview-dark-390.png)
- [Editorial preview, light, 1365 px](../../../narrative-explorer/naked-bible-transcript-audit/consolidation/phase5d-browser-captures/naked-bible-editorial-preview-light-1365.png)
- [Editorial preview, dark, 1365 px](../../../narrative-explorer/naked-bible-transcript-audit/consolidation/phase5d-browser-captures/naked-bible-editorial-preview-dark-1365.png)
- [Prior 390 px Study Companion and dock capture](../narrative-explorer/ui03/screenshots/after-genesis-1-mobile.png) (earlier UI03 capture, not recaptured on this branch)

The Mermaid diagrams in this report are the annotated architecture artifacts for this audit. Keep the existing Scripture typography and olive, parchment, and antique-gold identity in implementation. This work does not call for a visual rebrand.

## 5. Dig Deeper categories and resource mapping

The six current Narrative Explorer sections already cover six of the proposed destinations. Keep those section IDs and retrieval behavior. Add only the two missing browse destinations as views over current resources and trail data.

| Proposed destination | Existing taxonomy or resource | Mapping guidance | Required change |
| --- | --- | --- | --- |
| **Biblical Narrative** | Narrative Explorer `biblical_narrative`; passage narrative records and documented intertextual links. | Use when the record’s existing domain, relationship, or evidence supports narrative structure or literary connection. | Rename/placement only; reuse Narrative Explorer. Frontend. |
| **Archaeology & Ancient History** | `archaeology_ancient_history`; passage archaeology resolver; full `/archaeology` collection; ancient-history context. | Keep physical artifacts, inscriptions, literary sources, and historical reconstruction distinguishable by their evidence classifications. | Add one subject entry that routes to existing views. Frontend; no new data needed. |
| **Biblical Geography** | `biblical_geography`; Places & Locations, map places, routes, and journeys. | Keep geographic identification confidence visible. A symbolic or cosmic location does not become a physical map location. | Reuse map and passage-location views. Frontend. |
| **Divine Council & Cosmic Geography** | `divine_council_cosmic_geography`; CKL evidence and recorded passage relationships. | Present source-based interpretations and alternatives as interpretations. Do not infer physical geography from cosmological language. | Reuse Narrative Explorer category and evidence details. Frontend. |
| **Language & Text** | Current Reader Lexicon/Word Study, manuscript and textual evidence, and `language_observation` / `textual_observation` record classifications. There is no Narrative Explorer section with this name. | Use existing language/text evidence and domain metadata; do not treat every lexical claim as a textual variant. Keep lexical meaning, manuscript evidence, and translation comparison distinct. | Add a category landing that routes to the existing Lexicon, textual-evidence views, and qualified research records. Frontend; a presentation mapping is needed for unified search. |
| **Themes & Biblical Connections** | `themes_biblical_connections`; existing canonical relationships and connection evidence. | Preserve each relationship type, supporting record, scope, uncertainty, and route rationale. | Reuse Narrative Explorer category and connected-passage navigation. Frontend. |
| **People & Events** | `people_events_relationships`; Canonical Knowledge entities, places/events, and timeline. | Keep entity records and event chronology linked through recorded IDs and evidence. | Rename current “People, Events & Relationships” user-facing label while retaining the ID. Frontend. |
| **Research Trails** | Existing Narrative Explorer trail state and the consolidated Phase 5D trail file. | Treat as an ordered way through records, not as a new source or a parallel content database. Current consolidated Naked Bible trails remain local drafts. | Add a trail index/detail view that reuses Narrative Explorer navigation. Frontend; backend read-only trail query only when the public eligible dataset supports it. |

`General Research` and `Hermeneutical Principles` are collection/scope labels, not topical destinations. Keep them distinct from passage-linked research and from subject shelves. The current observation archive has free-text `research_domain`; it has no universal `subject_id`. Only put records into a subject when existing metadata supports it. If it does not, keep the record in All Research and show its existing domain instead of forcing a category. A reviewed, reversible presentation mapping may be added as a separate projection; do not edit the authoritative archive as a navigation side effect.

## 6. Naked Bible source integration

### Current data and browse behavior

The Phase 5D archive has 610 draft observations, 2,351 Scripture relationships, and a 479-episode source inventory. The public catalogue remains an episode catalogue: it exposes title/number search and contributor filtering, but no Scripture filter. The public observation projection is empty at this baseline.

The local preview service has two useful types of existing metadata:

- Passage-linked observations with Scripture relationship type, research domain, evidence classification, speaker, episode and source locator.
- `General Research` / `Hermeneutical Principles` collections. Four observations with `withheld_no_supported_passage` are projected to General Research by existing service logic. These records should remain in that general scope, not acquire an invented passage link.

Examples of metadata-supported future subject placement, all still drafts:

- `nbp109-draft-01` has research domain “John 10 and divine council interpretation” and relationships including Psalms 82:1–8. It is a candidate for Divine Council & Cosmic Geography.
- `nbp033-draft-01` has a Hebrew-language domain and `language_observation` classification, making it a candidate for Language & Text.
- `nbp352-draft-01` has domain “Revelation and Old Testament reuse” and `literary_observation` classification, making Biblical Narrative / Themes & Biblical Connections plausible browse views.
- `nbp156-draft-01` has domain “Hebrew Bible interpretation and temple theology.” Its final shelf should follow the full evidence and relationships; the word “temple” alone does not settle whether it belongs under historical context, narrative, theme, or sacred space.

Psalm 82 is a useful test of the subject/source distinction: the archive contains 25 draft observations with a Psalms 82 relationship, but their recorded domains and classifications differ. The passage filter should return the exact linked records; the Divine Council shelf should include only records whose own metadata supports it. A Psalm 82 relationship alone must not be used as a source- or topic-classification shortcut.

### Integration contract

- Treat Naked Bible as a **source facet and independently browsable episode collection**. Place each eligible observation in subject browsing based on its existing topic/evidence metadata, with the source attributed as Naked Bible Podcast.
- Keep one observation ID and one detail view across subject, source, passage, and trail routes. Do not duplicate source-specific passage navigation.
- Preserve ID, speaker, episode number/title, official episode/transcript URLs, source locator, every Scripture relationship/type, evidence classification, interpretive qualifications, competing interpretations, comparative literature, verification state/tasks, and external source references.
- Keep “speaker says,” underlying evidence, and external scholarship distinct. The podcast remains a secondary source where its recorded evidence classification says so.
- Keep public catalogue output unchanged. Unpublished observations and trail context remain behind the existing local preview gate with no-store responses and no service-worker caching. The preview routes remain absent from production. Do not promote records, close verification tasks, alter rights or eligibility, add drafts to offline packs, or expose them through public endpoints.

### Unified passage preview behavior

For Study Companion, show no more than three featured records across eligible sources, plus a clear “View all research linked to [reference]” action. The all-results view must include every eligible matching observation, including those not featured. Offer Subject, Source, and Evidence Classification filters only where the underlying field supports them. General Research must be labelled as not passage-linked. Historical context must be labelled as related context, not direct evidence.

Keep the existing deterministic rank inputs: exact/verse-range specificity, relationship type/quality, evidence metadata/quality, review/eligibility state, and stable tie-breaking. The current score combines relationship scope, reviewed relationship quality, and evidence quality; it has no explicit cross-source diversity term. If added, source diversity should only break ties among similarly specific and evidence-qualified records. Never rank by theological tradition or doctrinal preference.

## 7. Unified Explore research library

### Smallest coherent design

Use one Explore landing view and one observation detail host inside the existing Companion/Narrative Explorer shell. Provide:

- **Search all research** and an All / Subject / Source browsing mode.
- A Scripture reference filter with explicit relationship types and a distinction between passage-linked records and related historical context.
- Subject shelves for the proposed categories, plus a Research Trails shelf.
- Source browsing including Naked Bible Podcast episodes, Tyndale Study Notes, and other existing collections.
- General Research and Hermeneutical Principles as clearly marked general collections, not as “matching this passage.”
- Archaeology and Biblical Geography entry cards that route to the existing archaeology and map views.
- Observation details using the existing detail renderer, with qualification, evidence, attribution, and links to connected Scripture passages.

Reuse `BHFResourceRouter`, the Narrative Explorer passage projection, current canonical/archaeology APIs, the public Naked Bible catalogue, maps and passage-location views, and Tyndale service. Do not create a parallel reader or duplicate record store.

### Frontend/backend boundary

The first navigation phase needs frontend changes to replace the partial Explore card list, expose subject/source/scope choices, and route cards into existing detail views. A unified search across independent endpoints will need a small backend read-only aggregator or a browser-side query coordinator with stable paging and cancellation. Prefer an aggregator only when it can return the same underlying record identities and evidence metadata; do not copy corpora into a second database. General records must not be returned as passage-linked results.

Use browser history for subject, source, filters, detail IDs, and original passage context. Each observation can open a connected Scripture passage in the existing reader, while the detail view retains a “Return to [original passage]” action.

## 8. Research trail experience

### Current consolidated trail inventory

All 20 records below have `status: draft`. The ordered steps total 172. They also contain trail-level caveats and deferred steps; none has a per-step active status field. The table is an inventory only and does not assign new subject tags or change trail content.

| Trail | Ordered steps |
| --- | ---: |
| Deuteronomy 32 and the allotted nations | 16 |
| The Name, the Angel of Yahweh and a second divine figure | 15 |
| Watchers, Nephilim and giant clans | 13 |
| Ancient Near Eastern comparison in practice | 9 |
| Melchizedek and royal priesthood | 8 |
| Death, Sheol, Gehenna and necromancy | 12 |
| 1 Samuel: text-critical and historical questions | 12 |
| Jude and Second Temple sources | 6 |
| Isaiah’s servant and Paul’s use of the Old Testament | 10 |
| The Greek Bible of the apostles | 8 |
| Sinai again: Moses and the mountain in the Gospels | 8 |
| Famine, plague and pestilence as defeated powers | 3 |
| Difficult words in tabernacle and temple worship | 7 |
| The Day of Atonement beyond Leviticus 16 | 5 |
| The sea: from creation to “no more sea” | 8 |
| What Israel called its God, and who else shared the words | 8 |
| Hermon, Bashan, Zaphon and Gog | 3 |
| Popular claims tested against the evidence | 5 |
| Reading Revelation with the Old Testament open | 9 |
| Echoes and reversals in 1 Samuel | 7 |

The source records provide `title`, `description`, `status`, ordered `steps`, step observation IDs, source/episode metadata, `linking_rationale`, `relationship_type`, `anchors`, `connection_type`, `facets`, `caveats`, and `deferred_steps`. The current `facets` are broad interpretive/thematic labels and do not constitute the proposed subject taxonomy. Avoid auto-assigning every trail to a subject from its title alone.

### Recommended trail interface

1. On a passage view, show only trails whose recorded anchors overlap the selected passage. Give the trail’s central question/description, number of ordered steps, and draft/review status.
2. “Browse all trails” lists the complete eligible collection with search and filters over recorded source, anchor, `connection_type`, and existing facets.
3. Trail detail presents the central question, then the ordered observations with episode/source attribution, locator, Scripture references, relationship type, and linking rationale.
4. Show caveats alongside the question and relevant step. Keep deferred steps visibly distinct from the ordered trail.
5. Opening a step displays the complete observation detail. Opening a connected Scripture passage uses the existing reader and history path; a persistent Return to Trail and Return to Original Passage affordance preserves the starting point.

Use the existing Narrative Explorer trail engine and resource host. Public trails require existing review/publication eligibility; the current 20 consolidated trails stay local-preview-only drafts. Do not invent step connections or alter their order/content in this navigation phase.

## 9. Navigation state and regression risks

| Area | Current behavior / risk | Proposed handling |
| --- | --- | --- |
| Passage selection | The Companion context controller cancels prior loads and validates response sequence/key. | Retain this behavior and test rapid A → B → A selection. |
| Editorial preview | Request is aborted and pending-key checked, but previous cards stay in the DOM while a new passage loads. | Clear or hide old cards immediately; show the new reference and loading state; render only if request sequence and full key still match. |
| Loaded preview key | One last-successful key is tracked. A different key triggers a fetch; returning to an older key does not hit a permanent set of loaded keys. | Preserve this simple cache behavior unless performance data supports more. Test Back/Forward restoration. |
| Resource detail requests | Resource router uses sequence checks for detail responses. Public Naked Bible details still try the preview endpoint first. | Route public IDs directly to the public endpoint; use the preview endpoint only for local draft IDs when the local gate is active. Keep the public endpoint a strict reviewed/public projection. |
| Naked Bible detail history | The uncommitted working-tree change passes the detail ID to the router, but `companion-history.js` drops IDs unless resource is Canonical or Archaeology. The committed branch lacks the working-tree addition. | Add `naked_bible` to validated history detail IDs only under the local/public endpoint policy, then verify detail Back/Forward. Do not stage the current unrelated edit in the audit commit. |
| Passage metadata | History stores translation/text, but its same-passage key ignores both. | Define which metadata belongs in browser history and compare it consistently; test same passage with changed translation/selected text. |
| Reader tabs | Tabs persist separately in `htmx-lite.js`; Companion history stores no tab ID. Back restoration navigates whichever tab is active. | Include tab identity in the state contract or explicitly define history as passage-only and ensure it does not overwrite another tab. Test switching tabs while a detail is open. |
| Reader position | Companion history has no explicit scroll anchor/offset. Open/detail focus usually uses `preventScroll`, but popstate passage restoration can reload the chapter. | Preserve or restore the originating verse/scroll position on the history path. Test opening/closing a detail at mid-page on desktop and mobile. |
| Public/local separation | The service fails closed outside local/development with `BHF_LOCAL_EDITORIAL_PREVIEW=1`; preview routes are registered conditionally, return no-store headers, and are excluded from the service-worker cache path. | Keep all three safeguards. Add a test that public navigation never requests preview endpoints. |

### Proposed regression tests

- Extend `tests/frontend/companion-discoveries.test.js` and `tests/frontend/study-companion-context.test.js` to assert deterministic ordering, a three-card featured cap, and an untruncated “View all” result set with subject/source/evidence filters. Include same-domain ties and cross-source ties; source diversity must not override stronger specificity/evidence.
- Add a focused editorial-preview lifecycle test: load passage A, start passage B, assert A cards are cleared/hidden, resolve B then A out of order, and verify only B is visible. Repeat with Back to A and selected-verse ranges.
- Add GUI coverage that My Study can reach recent passages and HEAR-formatted notes while the same notes remain ordinary note records; do not require a new journal store for the navigation refinement.
- Extend `tests/frontend/resource-router.test.js` to verify public observation details call only `/api/research/naked-bible/observations/{id}`; local draft detail calls the gated endpoint only when the runtime preview flag is true.
- Extend/create `tests/frontend/companion-history.test.js` for Naked Bible detail IDs, selected passage, same-reference translation/text state, and resource Back/Forward.
- Extend `tests/gui/test_study_companion.py`, `tests/gui/test_passage_navigation.py`, and `tests/gui/test_naked_bible_catalog.py` with A → observation → connected passage → Back/Forward and reader-tab/scroll restoration cases.
- Verify dock visual and keyboard order, “More” reachability, and no horizontal overflow at 320, 390, 768, and 1440 px in light and dark themes. Keep targets at least 44 px where feasible and respect reduced motion/safe areas.
- Retain the existing local-preview gate and service-worker assertions in `tests/frontend/naked-bible-editorial-preview.test.js`; add production-mode route absence and no draft response checks if not already covered.

## 10. Before-and-after workflows

### Passage-linked research

**Current:** Open a passage → open Study Companion → scan up to three “Explore this passage” cards → use Dig Deeper or another route to find broader research. If more than three records match, there is no direct complete-results action.

**Proposed:** Open a passage → see Tyndale Study Notes and up to three ranked discoveries → choose “View all research linked to [reference]” → filter by subject, source, or evidence class → open an observation → follow a recorded connected passage or return to the original selection.

### Naked Bible source and subject

**Current:** Browse the podcast episode catalogue by title/number/contributor. Draft observations appear only in the local preview, with passage links in the Companion and two general collection views. Public catalogue browsing does not filter by Scripture.

**Proposed:** From Explore, browse Naked Bible Podcast episodes as one source collection. Separately, any reviewed and eligible observation appears in subject and passage results with its Naked Bible attribution and source locator. The source collection stays independent; its records are not hidden behind a second passage navigation system. Current draft records remain local only.

### General research

**Current:** The local preview’s General Research/Hermeneutical Principles path returns to the podcast catalogue and then Scripture. General records are clearly separate from passage-linked results.

**Proposed:** Explore → General Research or Hermeneutical Principles → full detail → Return to Explore or the originating passage when one exists. Keep the scope label visible and never imply an unsupported passage relationship.

### Research trail

**Current:** Consolidated trails are draft records; observation detail may show “Draft research trail context,” but there is no browsable trail index for the full collection.

**Proposed:** Open a passage → see only trails with recorded matching anchors → open the trail’s question and ordered steps → open a step or connected passage → return to the trail or original passage. “Browse all trails” uses the same Explore library and status gates.

## 11. Recommended implementation phases

| Priority | Phase | Changes | Frontend/backend |
| --- | --- | --- | --- |
| **P0** | State and request safety | Clear stale editorial cards on selection change; route public IDs directly to public detail; serialize and restore Naked Bible detail IDs; define tab, translation, and scroll expectations. | Frontend. No new backend behavior. Preserve conditional local routes and service-worker exclusions. |
| **P1** | Navigation labels and Companion sections | Align dock DOM/visual/keyboard order; keep four destinations; align Tyndale labels; organize passage actions, Study Notes, and Dig Deeper; expose recent passages and HEAR-formatted notes in My Study using existing state; replace internal workspace names with subject language. | Frontend using current routes, note format, and recent-passage state. No separate journal backend unless product requirements demand one. |
| **P2** | Unified Explore shell | Replace the six-card list with search, subject/source modes, Scripture filter, and separate general scope. Reuse Narrative Explorer records and detail host. | Frontend. Add a read-only search aggregator only if existing APIs cannot support coherent search, paging, and filters. |
| **P3** | Research classification and source facets | Add a reviewed, reversible presentation mapping from existing domain/relationship/evidence metadata to subjects. Keep ambiguous records visible in All Research and preserve original fields. Integrate eligible Naked Bible observations as source-attributed records. | Small backend projection or query mapping plus frontend filters. No authoritative archive edits. Public records only; local drafts remain gated. |
| **P4** | Trail index and connected-passage flow | Add trail browse/detail over existing data, matching recorded anchors, ordered steps, rationale, caveats, and return state. Keep current drafts local. | Frontend; backend read-only trail query if needed for public eligible records. No trail-content changes. |
| **P5** | Responsive and visual acceptance | Capture current navigation, Companion, collection, and preview states at 320/390/768/1440 px in both themes. Check keyboard order, overflow, text wrapping, touch targets, sheet recovery, and olive/parchment/gold consistency. | Frontend acceptance; screenshots/design artifacts only. |

## 12. Acceptance criteria

- The application has exactly four primary destinations: Bible, My Study, Explore, and More. Visual order, keyboard order, and screen-reader order agree at desktop and mobile breakpoints. My Study exposes Notes, Highlights, Saved Studies, HEAR-formatted notes, and recent passages; this navigation change does not create a separate journal data store.
- Bible remains Scripture-first. Passage selection, reader tabs, Tyndale Study Notes, and personal actions retain their current behavior.
- Study Companion presents Passage actions, Study Notes, and Dig Deeper as distinct sections. Tyndale Study Notes stays readily available.
- Dig Deeper is the user-facing home for the existing Narrative Explorer categories and functionality. The internal engine name is not required in primary navigation; existing narrative relationships, canonical links, entities, evidence classes, trails, and detail behavior remain intact.
- A passage view shows no more than three featured discoveries and a clear route to every matching eligible result. Filters cannot hide records outside the featured cap. General and passage-linked scope are visibly distinct; related historical context is not labelled as direct evidence.
- Ranking is deterministic and explainable from passage specificity, relationship quality, evidence metadata, and source coverage. It contains no theological-preference signal.
- Explore supports unified search, subject/source browsing, Scripture filtering, trails, General Research, Hermeneutical Principles, Archaeology, and Biblical Geography without a second research application or duplicated record identities.
- Naked Bible records appear in subject views only when existing metadata supports the subject. Source attribution and the complete detail contract are preserved. The episode catalogue remains independently browsable.
- All current unpublished observations and all 20 draft trails remain local-preview-only. Public projection, publication eligibility, rights, verification tasks, offline packs, and service-worker behavior remain unchanged. No runtime AI is added.
- Back/Forward restores the intended passage, detail, relevant reader tab, and return path. Opening/closing detail does not lose the reader’s passage position.
- Desktop and mobile acceptance is recorded at 320, 390, 768, and 1440 px in light and dark themes. No dock focus-order mismatch, clipped navigation, unusable sheet state, or horizontal page overflow remains.

## Verification and limitations

- Verified branch baseline against the remote-tracking ref after fetch; inspected the current working tree without changing its pre-existing files.
- Counted archive observations, relationship arrays/declarations, trails/steps, and public projection directly from the repository data; cross-checked the 61-book/772-chapter counts against the Phase 5D publication-readiness report.
- Inspected navigation templates, route registration, Study Companion/resource-router/history code, Narrative Explorer taxonomy, editorial service, service-worker policy, prior GUI screenshots, and existing focused test files.
- Reviewed existing Phase 5D preview screenshots in both themes at 390 and 1365 px. Fresh screenshots at 320, 768, and 1440 px and fresh navigation/collection captures could not be produced because the browser host was unavailable and the Docker daemon was blocked by the sandbox.
- This is an audit/design report only. No application code, authoritative research, public projection, or publication status was changed. Proposed tests were not run as implementation tests.
