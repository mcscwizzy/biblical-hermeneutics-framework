const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const policy = require("../../bhf_web/static/narrative-presentation-policy.js");
const discoveries = require("../../bhf_web/static/companion-discoveries.js");
const narrativeExplorer = require("../../bhf_web/static/narrative-explorer.js");


function node() {
  return {
    children: [],
    dataset: {},
    hidden: false,
    inert: false,
    textContent: "",
    classList: {add() {}, remove() {}, toggle() {}, replace() {}},
    addEventListener() {},
    matches() { return false; },
    focus() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    setAttribute() {},
    removeAttribute() {},
    append(...children) { this.children.push(...children); },
    prepend(...children) { this.children.unshift(...children); },
    replaceChildren(...children) { this.children = children; },
  };
}


function loadCompanion(options = {}) {
  const listeners = new Map();
  const panel = node();
  const panelListeners = new Map();
  const shell = node();
  const overview = node();
  const discovery = node();
  const discoveryList = node();
  const discoveryStatus = node();
  const discoveryScopeNote = node();
  const discoveryGuidance = node();
  const discoveryActions = node();
  const discoveryRetry = node();
  const discoveryHeading = node();
  const exploreCatalogue = options.explore ? node() : null;
  const recommended = node();
  const deeper = node();
  const backButton = node();
  const referenceHeading = node();
  const selectionText = node();
  discovery.querySelector = (selector) => ({
    "h4": discoveryHeading,
    "ul": discoveryList,
    "[role='status']": discoveryStatus,
    "[data-companion-discovery-scope-note]": discoveryScopeNote,
    "[data-companion-discovery-guidance]": discoveryGuidance,
    "[data-companion-discovery-empty-actions]": discoveryActions,
    "[data-companion-discovery-retry]": discoveryRetry,
  })[selector] || null;
  panel.addEventListener = (type, callback) => panelListeners.set(type, callback);
  panel.querySelector = (selector) => ({
    ".study-companion": shell,
    "[data-companion-overview]": overview,
    "[data-companion-passage-discovery]": options.discovery ? discovery : null,
    "[data-companion-explore-catalogue]": exploreCatalogue,
    "[data-companion-recommended]": recommended,
    "[data-companion-deeper]": deeper,
    "[data-companion-back]": backButton,
    "[data-companion-reference]": referenceHeading,
    "[data-companion-selected-text]": selectionText,
  })[selector] || null;
  const document = {
    createElement: node,
    body: node(),
    addEventListener(type, callback) { listeners.set(type, callback); },
    querySelector(selector) { return selector === "[data-study-companion]" ? panel : null; },
  };
  const routerCalls = [];
  const historyCalls = [];
  const discoveryRenders = [];
  const projectionCalls = [];
  const contextSelectionCalls = [];
  const contextScheduleCalls = [];
  let selectionListener = null;
  let contextOptions = null;
  let resourceRouterOptions = null;
  let narrativeView = {kind: "overview"};
  let historyApply = null;
  const window = {
    BHFRuntimeConfig: {
      narrativeExplorerEnabled: options.narrativeExplorerEnabled !== false,
      editorialPreviewEnabled: options.editorialPreviewEnabled === true,
    },
    BHFReaderPresentationPolicy: policy,
    matchMedia: () => ({matches: false}),
    addEventListener() {},
    requestAnimationFrame(callback) { callback(); },
    BHFStudySelection: {
      subscribe(callback) { selectionListener = callback; },
      getState() { return options.selection || null; },
    },
    BHFReader: options.reader,
    BHFMaps: options.openMapPanel
      ? {openMapPanel: options.openMapPanel}
      : undefined,
    BHFStudyRecommendations: {
      rank() { return {reason: "", recommended: [], deeper: [], all: []}; },
    },
    BHFCompanionContext: {
      requestKey(value) {
        return [value?.book, value?.chapter, value?.startVerse || 0, value?.endVerse || 0].join("|");
      },
    },
    BHFCompanionDiscoveries: {
      ...discoveries,
      render(_panel, context, renderOptions) {
        discoveryRenders.push({context, renderOptions});
      },
    },
    BHFNarrativeExplorer: {
      ...narrativeExplorer,
      urlFor(value) {
        return `/api/narrative-explorer/v1/passages/${value?.book}/${value?.chapter}`
          + (value?.startVerse ? `?verse_start=${value.startVerse}&verse_end=${value.endVerse || value.startVerse}` : "");
      },
      ...(options.narrativeExplorer || {
        load(selection, requestOptions) {
          projectionCalls.push({selection, requestOptions});
          return Promise.resolve(null);
        },
      }),
    },
    BHFResourceRouter: {
      create(routerOptions) {
        resourceRouterOptions = routerOptions;
        return {
          open(...args) {
            routerCalls.push(args);
            if (args[1]?.view) narrativeView = args[1].view;
            if (args[1]?.routeHandoff) {
              if (options.routeHandoffReady === false) return Promise.resolve(false);
              routerOptions.onVerifiedRouteHandoff?.();
              routerOptions.onNarrativeTrailChange?.({originSelection: {reference: "Jonah 1:17"}, nodes: [], activeIndex: 0}, {push: false});
            }
            return Promise.resolve(true);
          },
          close() {},
          getNarrativeTrail() { return null; },
          getNarrativeView() { return narrativeView; },
          cancelPendingRouteHandoff() {},
        };
      },
    },
    BHFCompanionContextController: {
      create(options) {
        contextOptions = options;
        return {
          setSelection(next, callOptions) {
            contextSelectionCalls.push({selection: next, options: callOptions});
            return {changed: true};
          },
          matchesSelection() { return false; },
          schedule() { contextScheduleCalls.push(true); },
          getRecord() { return {context: null}; },
          invalidate() { return true; },
        };
      },
    },
    BHFCompanionHistory: {
      create(historyOptions) {
        historyApply = historyOptions?.apply || null;
        return {
          initialize() {},
          current() { return {resource: null}; },
          push(snapshot) { historyCalls.push({kind: "push", snapshot}); },
          replace(snapshot) { historyCalls.push({kind: "replace", snapshot}); },
          backFromResource() { return true; },
          forward() { return true; },
        };
      },
    },
  };
  const context = vm.createContext({window, document, console, setTimeout, clearTimeout, Promise, AbortController});
  vm.runInContext(fs.readFileSync("bhf_web/static/study-companion.js", "utf8"), context);
  listeners.get("DOMContentLoaded")();
  return {
    companion: window.BHFStudyCompanion,
    panel,
    contextOptions,
    discoveryList,
    discoveryStatus,
    discoveryScopeNote,
    discoveryGuidance,
    discoveryActions,
    discoveryRetry,
    window,
    select(next) { selectionListener(next); },
    routerCalls,
    historyCalls,
    discoveryRenders,
    projectionCalls,
    discovery,
    discoveryHeading,
    exploreCatalogue,
    recommended,
    deeper,
    referenceHeading,
    selectionText,
    contextSelectionCalls,
    contextScheduleCalls,
    resourceRouterOptions,
    applyHistory: (snapshot) => historyApply?.(snapshot),
    setNarrativeView(value) { narrativeView = value; },
    clickPanel(target) { panelListeners.get("click")?.({target}); },
    async flush() {
      await new Promise((resolve) => setImmediate(resolve));
      await Promise.resolve();
    },
  };
}


test("reader selection changes leave Narrative Explorer passage navigation to its trail", async () => {
  const fixture = loadCompanion();
  await fixture.companion.openResource("narrative_explorer");
  assert.equal(fixture.routerCalls.length, 1);

  fixture.select({book: "Acts", chapter: 7, reference: "Acts 7:19", hasPassageSelection: true});
  assert.equal(fixture.routerCalls.length, 1);

  fixture.contextOptions.onReady({});
  fixture.contextOptions.onError("unavailable");
  assert.equal(fixture.routerCalls.length, 1);
});

test("Companion history snapshots include the reader passage and restore it on back navigation", async () => {
  const navigations = [];
  const readerSelection = {
    book: "Genesis", chapter: 1, startVerse: 1, endVerse: 1, selectedVerses: [1],
    selectedText: "In the beginning", translation: "asv", reference: "Genesis 1:1",
  };
  const fixture = loadCompanion({
    selection: readerSelection,
    reader: {
      async navigateToPassage(...args) { navigations.push(args); },
    },
  });
  fixture.select(readerSelection);
  fixture.historyCalls.length = 0;
  await fixture.companion.openResource("archaeology");

  const snapshot = fixture.historyCalls[0].snapshot;
  assert.equal(snapshot.selection.book, "Genesis");
  assert.equal(snapshot.selection.chapter, 1);
  assert.equal(snapshot.selection.reference, "Genesis 1:1");

  await fixture.applyHistory({
    state: "study",
    mode: "passage",
    resource: "archaeology",
    selection: {
      book: "Exodus", chapter: 3, startVerse: 1, endVerse: 6, selectedVerses: [1, 2, 3, 4, 5, 6],
      selectedText: "Moses at the bush", translation: "asv", reference: "Exodus 3:1-6",
    },
  });

  assert.equal(navigations.length, 1);
  assert.equal(navigations[0][0], "Exodus");
  assert.equal(navigations[0][1], 3);
  assert.equal(navigations[0][2], 1);
  assert.equal(navigations[0][3], 6);
  assert.deepEqual(navigations[0][4].selectedVerses, [1, 2, 3, 4, 5, 6]);
});


test("translation-only selection changes and reader history preserve exact verses, tab identity, and scroll position", async () => {
  const navigations = [];
  const selectedTabs = [];
  const restoredPositions = [];
  const readerSelection = {
    book: "Genesis", chapter: 6, startVerse: 1, endVerse: 4, selectedVerses: [1, 4],
    selectedText: "Two nonconsecutive verses", translation: "web", reference: "Genesis 6:1, 4",
  };
  const fixture = loadCompanion({
    selection: readerSelection,
    editorialPreviewEnabled: true,
    reader: {
      getNavigationState: () => ({tabId: "reader-tab-2", verse: 4, verseOffset: 0.37}),
      async selectTab(tabId) { selectedTabs.push(tabId); },
      restoreReadingPosition(state) { restoredPositions.push(state); },
      async navigateToPassage(...args) { navigations.push(args); },
    },
  });
  fixture.select(readerSelection);
  const before = fixture.historyCalls.length;
  fixture.select({...readerSelection, translation: "asv"});
  assert.ok(fixture.historyCalls.length > before);
  assert.equal(fixture.historyCalls.at(-1).snapshot.selection.reference, "Genesis 6:1, 4");
  assert.deepEqual(fixture.historyCalls.at(-1).snapshot.selection.selectedVerses, [1, 4]);
  assert.equal(fixture.historyCalls.at(-1).snapshot.selection.translation, "asv");
  assert.deepEqual(fixture.historyCalls.at(-1).snapshot.reader,
    {tabId: "reader-tab-2", verse: 4, verseOffset: 0.37});
  fixture.select(readerSelection);

  const target = {
    state: "study", mode: "passage", resource: "naked_bible", detailId: "draft-42",
    detailSource: "editorial_preview",
    selection: {...readerSelection, translation: "asv"},
    reader: {tabId: "reader-tab-2", verse: 4, verseOffset: 0.37},
  };
  await fixture.applyHistory(target);
  assert.deepEqual(selectedTabs, ["reader-tab-2"]);
  assert.deepEqual(navigations[0].slice(0, 4), ["Genesis", 6, 1, 4]);
  assert.equal(navigations[0][4].translation, "asv");
  assert.deepEqual(navigations[0][4].selectedVerses, [1, 4]);
  assert.equal(fixture.routerCalls.at(-1)[0], "naked_bible");
  assert.equal(fixture.routerCalls.at(-1)[1].detailSource, "editorial_preview");
  assert.deepEqual(restoredPositions, [target.reader]);
});

test("Narrative Explorer focused view changes are included in Companion history snapshots", async () => {
  const fixture = loadCompanion();
  const view = {kind: "category", categoryId: "themes_biblical_connections"};
  await fixture.companion.openResource("narrative_explorer");
  fixture.setNarrativeView(view);

  fixture.resourceRouterOptions.onNarrativeViewChange(view, {push: true});

  const historyChange = fixture.historyCalls.at(-1);
  assert.equal(historyChange.kind, "push");
  assert.equal(historyChange.snapshot.resource, "narrative_explorer");
  assert.deepEqual(historyChange.snapshot.narrativeView, view);
});

test("category-triggered Companion action opens the Narrative Explorer category and records it in history", async () => {
  const fixture = loadCompanion();
  const button = {
    dataset: {
      companionResource: "narrative_explorer",
      companionResourceLabel: "Biblical Narrative",
      companionCategory: "biblical_narrative",
    },
    closest(selector) {
      if (selector === "[data-companion-resource]") return this;
      return null;
    },
  };

  fixture.clickPanel(button);
  await fixture.flush();

  assert.equal(fixture.routerCalls.length, 1);
  assert.equal(fixture.routerCalls[0][0], "narrative_explorer");
  assert.equal(fixture.routerCalls[0][1].view.kind, "category");
  assert.equal(fixture.routerCalls[0][1].view.categoryId, "biblical_narrative");
  assert.deepEqual(fixture.historyCalls.map((call) => call.kind), ["push", "replace"]);
  assert.equal(fixture.historyCalls[1].snapshot.narrativeView.kind, "category");
  assert.equal(fixture.historyCalls[1].snapshot.narrativeView.categoryId, "biblical_narrative");
});


test("other passage-bound resources still refresh when the reader selection changes", async () => {
  const fixture = loadCompanion();
  await fixture.companion.openResource("archaeology");
  assert.equal(fixture.routerCalls.length, 1);

  fixture.select({book: "Acts", chapter: 7, reference: "Acts 7:19", hasPassageSelection: true});
  assert.equal(fixture.routerCalls.length, 2);
  assert.equal(fixture.routerCalls[1][0], "archaeology");
});


test("Companion returns requested Maps focus acknowledgment without changing legacy opens", async () => {
  const calls = [];
  const acknowledgment = {
    status: "not_found",
    requestedKind: "place",
    requestedId: "openbible-a012705",
    selectedKind: null,
    selectedId: null,
    reason: "requested_item_not_found",
  };
  const fixture = loadCompanion({
    selection: {book: "Acts", chapter: 7, startVerse: 19, endVerse: 19},
    openMapPanel: async (context) => {
      calls.push(context);
      return acknowledgment;
    },
  });

  const result = await fixture.companion.openResource("maps", {
    mapFocus: {kind: "place", targetId: "openbible-a012705", acknowledgeFocus: true},
  });
  const legacy = await fixture.companion.openResource("maps", {
    mapFocus: {kind: "place", targetId: "openbible-a012705"},
  });

  assert.deepEqual(result, acknowledgment);
  assert.equal(calls[0].focusPlaceId, "openbible-a012705");
  assert.equal(calls[0].focusKind, "place");
  assert.equal(calls[0].focusTargetId, "openbible-a012705");
  assert.equal(calls[0].acknowledgeFocus, true);
  assert.equal(legacy, undefined);
  assert.equal(calls[1].acknowledgeFocus, undefined);
});


test("a requested map focus reports unavailable while the MapPanel module is loading", async () => {
  const fixture = loadCompanion({
    selection: {book: "Joshua", chapter: 1, startVerse: 4, endVerse: 4},
  });

  const result = await fixture.companion.openResource("maps", {
    mapFocus: {kind: "place", targetId: "negeb", acknowledgeFocus: true},
  });

  assert.equal(result.status, "unavailable");
  assert.equal(result.requestedKind, "place");
  assert.equal(result.requestedId, "negeb");
  assert.equal(result.reason, "map_panel_not_ready");
});


test("Places & Locations preflights exact Walk the Land records through Narrative Explorer", async () => {
  let resolveProjection;
  const fixture = loadCompanion({
    selection: {
      book: "Jonah",
      chapter: 1,
      startVerse: 17,
      endVerse: 17,
      reference: "Jonah 1:17",
      hasPassageSelection: true,
    },
    narrativeExplorer: {
      load(selection, requestOptions) {
        fixture.projectionCalls.push({selection, requestOptions});
        return new Promise((resolve) => { resolveProjection = resolve; });
      },
    },
  });
  const selection = {
    book: "Jonah",
    chapter: 1,
    startVerse: 17,
    endVerse: 17,
    reference: "Jonah 1:17",
    hasPassageSelection: true,
  };
  fixture.select(selection);
  const context = {
    reference: "Jonah 1:17",
    presentation_packet: {
      cards: [{type: "walk_the_land", evidence_ids: ["jonah-three-days"]}],
    },
    presentation_evidence: [{
      id: "jonah-three-days",
      ckl_record_identity: {object_id: "jonah", record_kind: "claim", record_id: "jonah-three-days"},
    }],
  };

  await fixture.companion.openResource("places_locations");
  fixture.resourceRouterOptions.onPlacesLocationsRendered(context, fixture.panel, selection);
  await Promise.resolve();

  assert.equal(fixture.projectionCalls.length, 1);
  assert.equal(fixture.projectionCalls[0].selection.startVerse, 17);
  assert.equal(fixture.projectionCalls[0].selection.endVerse, 17);
  assert.equal(fixture.projectionCalls[0].requestOptions.signal.aborted, false);
  const projection = {
    passage: {reference: "Jonah 1:17"},
    related_passages: {state: "available", query_status: "complete", authored_relationships: [], evidence_backed_bridges: []},
  };
  resolveProjection(projection);
  await new Promise((resolve) => setImmediate(resolve));

  assert.equal(fixture.discoveryRenders.at(-1).renderOptions.verifiedProjection, projection);
  assert.equal(fixture.discoveryRenders.at(-1).renderOptions.narrativeExplorerEnabled, true);
});


test("projection preflight aborts and discards a stale chapter response", async () => {
  const pending = [];
  const fixture = loadCompanion({
    narrativeExplorer: {
      load(selection, requestOptions) {
        return new Promise((resolve) => pending.push({selection, signal: requestOptions.signal, resolve}));
      },
    },
  });
  const firstSelection = {book: "Jonah", chapter: 1, startVerse: 17, endVerse: 17, reference: "Jonah 1:17"};
  const secondSelection = {book: "Matthew", chapter: 12, startVerse: 40, endVerse: 40, reference: "Matthew 12:40"};
  const contextFor = (reference, recordId) => ({
    reference,
    presentation_packet: {cards: [{type: "walk_the_land", evidence_ids: [recordId]}]},
    presentation_evidence: [{
      id: recordId,
      ckl_record_identity: {object_id: "jonah", record_kind: "claim", record_id: recordId},
    }],
  });

  await fixture.companion.openResource("places_locations");
  fixture.resourceRouterOptions.onPlacesLocationsRendered(
    contextFor("Jonah 1:17", "jonah-three-days"), fixture.panel, firstSelection,
  );
  await new Promise((resolve) => setImmediate(resolve));
  fixture.select(secondSelection);
  fixture.resourceRouterOptions.onPlacesLocationsRendered(
    contextFor("Matthew 12:40", "matthew-sign-of-jonah"), fixture.panel, secondSelection,
  );
  await new Promise((resolve) => setImmediate(resolve));

  assert.equal(pending.length, 2);
  assert.equal(pending[0].signal.aborted, true);
  const staleProjection = {passage: {reference: "Jonah 1:17"}, related_passages: {state: "available", query_status: "complete"}};
  pending[0].resolve(staleProjection);
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(fixture.discoveryRenders.some((entry) => entry.renderOptions.verifiedProjection === staleProjection), false);

  const currentProjection = {passage: {reference: "Matthew 12:40"}, related_passages: {state: "available", query_status: "complete"}};
  pending[1].resolve(currentProjection);
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(fixture.discoveryRenders.at(-1).renderOptions.verifiedProjection, currentProjection);
});


test("disabled Narrative Explorer does not trigger a route projection request", async () => {
  const fixture = loadCompanion({
    selection: {book: "Jonah", chapter: 1, startVerse: 17, endVerse: 17, reference: "Jonah 1:17"},
    narrativeExplorerEnabled: false,
  });
  const selection = {book: "Jonah", chapter: 1, startVerse: 17, endVerse: 17, reference: "Jonah 1:17"};
  fixture.select(selection);
  const context = {
    reference: "Jonah 1:17",
    presentation_packet: {cards: [{type: "did_you_know", evidence_ids: ["jonah-three-days"]}]},
    presentation_evidence: [{
      id: "jonah-three-days",
      ckl_record_identity: {object_id: "jonah", record_kind: "claim", record_id: "jonah-three-days"},
    }],
  };
  await fixture.companion.openResource("places_locations");
  fixture.resourceRouterOptions.onPlacesLocationsRendered(context, fixture.panel, selection);
  await new Promise((resolve) => setImmediate(resolve));

  assert.equal(fixture.projectionCalls.length, 0);
  assert.equal(fixture.discoveryRenders.at(-1).renderOptions.narrativeExplorerEnabled, false);
});


test("Did You Know only evidence does not trigger a projection for the removed overview section", async () => {
  const fixture = loadCompanion({
    selection: {book: "Jonah", chapter: 1, startVerse: 17, endVerse: 17, reference: "Jonah 1:17"},
  });
  const selection = {book: "Jonah", chapter: 1, startVerse: 17, endVerse: 17, reference: "Jonah 1:17"};
  const context = {
    reference: "Jonah 1:17",
    presentation_packet: {cards: [{type: "did_you_know", evidence_ids: ["jonah-three-days"]}]},
    presentation_evidence: [{
      id: "jonah-three-days",
      ckl_record_identity: {object_id: "jonah", record_kind: "claim", record_id: "jonah-three-days"},
    }],
  };

  fixture.contextOptions.onReady(context, selection);
  await Promise.resolve();
  assert.equal(fixture.projectionCalls.length, 0);

  await fixture.companion.openResource("places_locations");
  fixture.resourceRouterOptions.onPlacesLocationsRendered(context, fixture.panel, selection);
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(fixture.projectionCalls.length, 0);
});


test("route handoff records origin history only after the router confirms the verified relationship", async () => {
  const fixture = loadCompanion({
    selection: {book: "Jonah", chapter: 1, startVerse: 17, endVerse: 17, reference: "Jonah 1:17"},
  });
  const routeHandoff = {
    routeId: "jonah-1-17-matthew-12-40-sign-of-jonah",
    identity: {object_id: "jonah", record_kind: "claim", record_id: "jonah-three-days"},
    passageReference: "Jonah 1:17",
  };

  assert.equal(await fixture.companion.openResource("narrative_explorer", {routeHandoff}), true);
  assert.deepEqual(fixture.routerCalls[0][1].routeHandoff, routeHandoff);
  assert.deepEqual(fixture.historyCalls.map((call) => call.kind), ["push", "replace"]);
  assert.equal(fixture.historyCalls[0].snapshot.resource, null);
  assert.equal(fixture.historyCalls[1].snapshot.resource, "narrative_explorer");
  assert.equal(fixture.companion.getState().resource, "narrative_explorer");
});


test("failed route handoff leaves the Companion origin and browser history unchanged", async () => {
  const fixture = loadCompanion({
    selection: {book: "Jonah", chapter: 1, startVerse: 17, endVerse: 17, reference: "Jonah 1:17"},
    routeHandoffReady: false,
  });
  const result = await fixture.companion.openResource("narrative_explorer", {
    routeHandoff: {
      routeId: "jonah-1-17-matthew-12-40-sign-of-jonah",
      identity: {object_id: "jonah", record_kind: "claim", record_id: "jonah-three-days"},
      passageReference: "Jonah 1:17",
    },
  });

  assert.equal(result, false);
  assert.equal(fixture.historyCalls.length, 0);
  assert.equal(fixture.companion.getState().resource, null);
});

test("passage overview uses recorded evidence, limits cards, and restores the detail route", async () => {
  const selection = {book: "Isaiah", chapter: 6, startVerse: 1, endVerse: 8, reference: "Isaiah 6:1-8"};
  const fixture = loadCompanion({discovery: true, selection});
  fixture.select(selection);
  const anchor = {reference: "Isaiah 6:1", relationship: "possible_association", scope: "verse"};
  const archaeology = (id) => ({
    id: "archaeology:" + id,
    domain: "archaeology",
    title: "Record " + id,
    summary: "Historical context for the setting.",
    caution: "The identification is uncertain.",
    evidence_category: "inscription",
    confidence: id === "one" ? "high" : "low",
    applicable_passage_anchors: [anchor],
    navigation: {kind: "archaeology_item", target_id: id},
  });
  const ckl = {
    ...archaeology("temple"), id: "ckl:temple-theme", domain: "ckl", record_kind: "object",
    navigation: {kind: "canonical_object", target_id: "temple-theme"},
  };
  const unlinked = {...archaeology("unlinked"), applicable_passage_anchors: [{...anchor, relationship: "related_context", scope: "chapter"}]};
  const withoutCaution = {...archaeology("no-caution"), caution: ""};
  fixture.contextOptions.onReady({passage_discovery: {
    status: "complete", records: [ckl, unlinked, withoutCaution, archaeology("one"), archaeology("one"),
      archaeology("two"), archaeology("three"), archaeology("four")],
  }});
  const rows = fixture.discoveryList.children;
  assert.deepEqual(rows.map(row => row.children[0].children[0].children[0].textContent), ["Record one", "Record four", "Record three"]);
  assert.match(rows[0].children[0].children[0].children[1].textContent, /possible association.*verse-specific relationship.*Isaiah 6:1/i);
  assert.equal(rows[0].children[0].dataset.companionDiscoveryRelationship.includes("identification is uncertain"), true);
  const button = rows[0].children[0];
  button.closest = selector => selector === "[data-companion-resource]" ? button : null;
  fixture.clickPanel(button);
  await fixture.flush();
  assert.equal(fixture.routerCalls.at(-1)[0], "archaeology");
  assert.equal(fixture.routerCalls.at(-1)[1].detailId, "one");
  assert.equal(fixture.routerCalls.at(-1)[1].discoveryRelationship.anchorReference, "Isaiah 6:1");
  const snapshot = fixture.historyCalls.at(-1).snapshot;
  assert.equal(snapshot.detailId, "one");
  assert.equal(snapshot.discoveryRelationship.anchorReference, "Isaiah 6:1");
  assert.equal(snapshot.selection.reference, selection.reference);
  fixture.contextOptions.onReady({passage_discovery: {status: "complete", records: []}});
  assert.equal(fixture.routerCalls.length, 1);
  await fixture.applyHistory({...snapshot, selection: null});
  assert.equal(fixture.routerCalls.at(-1)[1].detailId, "one");
});


test("passage discovery clears prior cards through loading, sparse results, and failures", () => {
  const selection = {book: "Nahum", chapter: 3, reference: "Nahum 3:8-9"};
  const fixture = loadCompanion({
    discovery: true,
    selection,
  });
  fixture.select(selection);
  fixture.contextOptions.onReady({passage_discovery: {status: "complete", records: [{
    id: "ckl:nahum#evidence:nahum-3-8-9-one-city-text-critical-proposal",
    domain: "ckl",
    record_kind: "evidence",
    summary: "Textual differences in this passage are discussed.",
    applicable_passage_anchors: [{reference: "Nahum 3:8-9", relationship: "direct", scope: "verse"}],
    navigation: {kind: "canonical_object", target_id: "nahum"},
  }]}});
  assert.match(fixture.discoveryList.children[0].children[0].children[0].children[1].textContent, /Nahum 3:8-9/);
  fixture.contextOptions.onLoading();
  assert.equal(fixture.discoveryList.children.length, 0);
  assert.match(fixture.discoveryStatus.textContent, /Looking/);
  fixture.contextOptions.onReady({passage_discovery: {status: "complete", records: []}});
  assert.match(fixture.discoveryStatus.textContent, /No research is linked/);
  fixture.contextOptions.onReady({passage_discovery: {status: "partial", records: []}});
  assert.match(fixture.discoveryStatus.textContent, /Some research sources/);
  fixture.contextOptions.onError("Network error");
  assert.match(fixture.discoveryStatus.textContent, /unavailable/);
  fixture.contextOptions.onReady({resources: {}});
  assert.match(fixture.discoveryStatus.textContent, /unavailable/);
});

test("discovery rows use an observation title, plain relationship label, and derived dispute uncertainty", () => {
  const selection = {book: "Isaiah", chapter: 6, reference: "Isaiah 6:1"};
  const fixture = loadCompanion({discovery: true, selection});
  fixture.select(selection);
  fixture.contextOptions.onReady({passage_discovery: {status: "complete", records: [{
    id: "connection:isaiah-temple-vision",
    domain: "ckl",
    record_kind: "curated_relationship",
    summary: "The vision describes a throne and temple setting. Further detail follows.",
    evidence_category: "historical_context",
    dispute_status: "major_scholarly_disagreement",
    confidence: "medium",
    curation: {
      curation_status: "curated_for_explorer",
      textual_observation: "The vision places a throne in a temple setting.",
      uncertainty: "The setting is debated.",
      supporting_ckl_sources: [{object_id: "isaiah", source_id: "isaiah-text"}],
    },
    supporting_ckl_sources: [{id: "isaiah-text", title: "Isaiah", author: "A. Scholar", year: 2001}],
    applicable_passage_anchors: [{reference: "Isaiah 6:1", relationship: "direct", relationship_scope: "verse_specific"}],
    navigation: {kind: "canonical_object", target_id: "isaiah"},
  }]}});
  const [button] = fixture.discoveryList.children[0].children;
  assert.equal(button.children[0].children[0].textContent, "The vision describes a throne and temple setting.");
  assert.match(button.children[0].children[1].textContent, /Historical context · Direct link · Verse-specific relationship · Isaiah 6:1/);
  assert.match(button.children[0].children[3].textContent, /Limit: The setting is debated\. Scholars disagree on major points about this evidence\./);
  assert.equal(JSON.parse(button.dataset.companionDiscoveryRelationship).relationshipLabel, "Direct link");
});


test("sparse, offline, failure, and loading discovery states stay distinct and offer general collections", () => {
  const selection = {book: "Isaiah", chapter: 53, reference: "Isaiah 53"};
  const fixture = loadCompanion({discovery: true, selection});
  fixture.select(selection);
  const row = {
    id: "archaeology:servant-seal",
    domain: "archaeology",
    record_kind: "archaeology_item",
    title: "Servant seal",
    summary: "A seal with a related inscription.",
    evidence_category: "inscription",
    caution: "The connection remains uncertain.",
    applicable_passage_anchors: [{reference: "Isaiah 53", relationship: "possible_association", relationship_scope: "full_chapter"}],
    navigation: {kind: "archaeology_item", target_id: "servant-seal"},
  };

  fixture.contextOptions.onLoading();
  assert.match(fixture.discoveryStatus.textContent, /Looking for research/);
  assert.equal(fixture.discoveryGuidance.hidden, true);
  assert.equal(fixture.discoveryActions.hidden, true);

  fixture.contextOptions.onReady({passage_discovery: {status: "complete", records: []}});
  assert.equal(fixture.discoveryStatus.textContent, "No research is linked to Isaiah 53 yet.");
  assert.equal(fixture.discoveryGuidance.hidden, false);
  assert.match(fixture.discoveryGuidance.textContent, /general; they are not filtered to Isaiah 53/);
  assert.equal(fixture.discoveryActions.hidden, false);
  assert.equal(fixture.discoveryRetry.hidden, true);

  fixture.contextOptions.onReady({passage_discovery: {status: "partial", records: []}});
  assert.match(fixture.discoveryStatus.textContent, /Some research sources are unavailable.*Results may be incomplete/);
  assert.equal(fixture.discoveryActions.hidden, false);

  fixture.window.navigator = {onLine: false};
  fixture.contextOptions.onError("offline");
  assert.equal(fixture.discoveryStatus.textContent, "Research is not available on this device for Isaiah 53. Connect to load research.");
  assert.equal(fixture.discoveryRetry.hidden, false);
  assert.equal(fixture.discoveryActions.hidden, false);

  fixture.window.navigator = {onLine: true};
  fixture.contextOptions.onError("HTTP 503");
  assert.match(fixture.discoveryStatus.textContent, /unavailable right now because it could not be loaded/);

  fixture.contextOptions.onReady({offline: true, passage_discovery: {status: "complete", records: [row]}});
  assert.equal(fixture.discoveryStatus.textContent, "Showing research available on this device.");
  assert.equal(fixture.discoveryActions.hidden, true);
});


test("records returned but not eligible for featured discovery are stated without exposing them", () => {
  const selection = {book: "Psalms", chapter: 82, reference: "Psalms 82"};
  const fixture = loadCompanion({discovery: true, selection});
  fixture.select(selection);
  fixture.contextOptions.onReady({passage_discovery: {
    status: "complete",
    records: [
      {
        id: "ckl:psalms#evidence:withheld",
        domain: "ckl",
        record_kind: "evidence",
        summary: "Withheld evidence.",
        navigation: {kind: "canonical_object", target_id: "psalms"},
        applicable_passage_anchors: [{reference: "Psalms 82", relationship: "direct", relationship_scope: "full_chapter"}],
      },
      {
        id: "ckl:psalms#claim:unfeatured",
        domain: "ckl",
        record_kind: "claim",
        summary: "Unfeatured claim.",
        applicable_passage_anchors: [{reference: "Psalms 82:1", relationship: "direct", relationship_scope: "verse_specific"}],
      },
    ],
  }});
  assert.equal(fixture.discoveryList.children.length, 0);
  assert.equal(
    fixture.discoveryStatus.textContent,
    "No featured discoveries are available for this selection. Additional research may be available under Biblical Narrative.",
  );
  assert.match(fixture.discoveryGuidance.textContent, /not filtered to Psalms 82/);
  assert.equal(fixture.discoveryActions.hidden, false);
  assert.equal(fixture.discoveryRetry.hidden, true);
});


test("cached empty and partial responses are identified as research available on the device", () => {
  const selection = {book: "Isaiah", chapter: 53, reference: "Isaiah 53"};
  const fixture = loadCompanion({discovery: true, selection});
  fixture.select(selection);
  fixture.contextOptions.onReady({offline: true, passage_discovery: {status: "partial", records: []}});
  assert.equal(
    fixture.discoveryStatus.textContent,
    "Research available on this device has partial coverage for this passage. Results may be incomplete.",
  );
  fixture.contextOptions.onReady({offline: true, passage_discovery: {status: "complete", records: []}});
  assert.equal(
    fixture.discoveryStatus.textContent,
    "No research for Isaiah 53 is available on this device yet.",
  );
  fixture.contextOptions.onReady({offline: true, passage_discovery: {
    status: "complete",
    records: [{id: "unfeatured", domain: "ckl", summary: "Not eligible."}],
  }});
  assert.equal(
    fixture.discoveryStatus.textContent,
    "No featured discoveries are available for this selection in the research available on this device. Additional research may be available under Biblical Narrative.",
  );
});


test("browse research collections opens the general collection view and keeps the passage in history", async () => {
  const selection = {book: "Psalms", chapter: 82, reference: "Psalms 82"};
  const fixture = loadCompanion({discovery: true, selection});
  fixture.select(selection);
  fixture.historyCalls.length = 0;
  const button = {
    dataset: {
      companionResource: "browse_research",
      companionResourceLabel: "Browse research collections",
    },
    closest(selector) {
      return selector === "[data-companion-resource]" ? this : null;
    },
  };
  fixture.clickPanel(button);
  await fixture.flush();
  assert.equal(fixture.routerCalls.at(-1)[0], "browse_research");
  assert.equal(fixture.routerCalls.at(-1)[1].mode, "passage");
  assert.equal(fixture.historyCalls.at(-1).snapshot.selection.reference, "Psalms 82");
});


test("explicit retry bypasses cached unavailable context and requests fresh data", async () => {
  const requests = [];
  let attempt = 0;
  const window = {
    setTimeout,
    clearTimeout,
    BHFApi: {
      requestJson(url) {
        requests.push(url);
        attempt += 1;
        return Promise.resolve(attempt === 1
          ? {reference: "Isaiah 53", passage_discovery: {status: "unavailable", records: []}}
          : {reference: "Isaiah 53", passage_discovery: {status: "complete", records: [{id: "fresh"}]}});
      },
    },
  };
  const document = {addEventListener() {}, dispatchEvent() {}};
  class TestCustomEvent {
    constructor(type, options) { this.type = type; this.detail = options?.detail; }
  }
  const sandbox = {
    window,
    document,
    navigator: {onLine: true},
    CustomEvent: TestCustomEvent,
    URLSearchParams,
    AbortController,
    Date,
    Promise,
    setTimeout,
    clearTimeout,
  };
  vm.runInNewContext(fs.readFileSync("bhf_web/static/companion-context.js", "utf8"), sandbox);
  vm.runInNewContext(fs.readFileSync("bhf_web/static/companion-context-controller.js", "utf8"), sandbox);
  const ready = [];
  const controller = window.BHFCompanionContextController.create({
    delay: 0,
    onReady: (context) => ready.push(context),
  });
  controller.setSelection({book: "Isaiah", chapter: 53, reference: "Isaiah 53"});
  await new Promise((resolve) => setTimeout(resolve, 1));
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(requests.length, 1);
  assert.equal(controller.getRecord().context.passage_discovery.status, "unavailable");

  controller.invalidate(undefined, {load: true, refresh: true});
  await new Promise((resolve) => setTimeout(resolve, 1));
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(requests.length, 2);
  assert.equal(controller.getRecord().context.passage_discovery.status, "complete");
  assert.equal(ready.at(-1).passage_discovery.records[0].id, "fresh");
});


test("discovery uncertainty keeps conservative wording for variant and interpretive records", () => {
  const selection = {book: "Psalms", chapter: 82, reference: "Psalms 82"};
  const fixture = loadCompanion({discovery: true, selection});
  fixture.select(selection);
  fixture.contextOptions.onReady({passage_discovery: {status: "complete", records: [
    {
      id: "archaeology:variant-witness",
      domain: "archaeology",
      record_kind: "archaeology_item",
      title: "Variant witness",
      summary: "Witnesses preserve different wording.",
      evidence_category: "manuscript",
      caution: "The record has limits.",
      dispute_status: "textual_variant",
      applicable_passage_anchors: [{reference: "Psalms 82:1", relationship: "direct", relationship_scope: "verse_specific"}],
      navigation: {kind: "archaeology_item", target_id: "variant-witness"},
    },
    {
      id: "connection:interpretive",
      domain: "ckl",
      record_kind: "curated_relationship",
      title: "Interpretive record",
      summary: "An authored interpretation.",
      evidence_category: "interpretive_association",
      dispute_status: "interpretive_uncertainty",
      curation: {
        curation_status: "curated_for_explorer",
        uncertainty: "This reading is authored as a proposal.",
        supporting_ckl_sources: [{object_id: "psalms", source_id: "psalms-text"}],
      },
      supporting_ckl_sources: [{id: "psalms-text", title: "Psalms", author: "A. Scholar", year: 2001}],
      applicable_passage_anchors: [{reference: "Psalms 82:1", relationship: "interpretive_association", relationship_scope: "verse_specific"}],
      navigation: {kind: "canonical_object", target_id: "psalms"},
    },
  ]}});
  const textByTitle = new Map(fixture.discoveryList.children.map((row) => [
    row.children[0].children[0].children[0].textContent,
    row.children[0].children[0].children.at(-1).textContent,
  ]));
  assert.match(textByTitle.get("Variant witness"), /The record has limits\. Different ancient witnesses preserve different wording\./);
  assert.doesNotMatch(textByTitle.get("Variant witness"), /scholars disagree/i);
  assert.match(textByTitle.get("Interpretive record"), /This reading is authored as a proposal\. This point is recorded as an interpretive uncertainty\./);
  assert.doesNotMatch(textByTitle.get("Interpretive record"), /scholars disagree/i);
});


test("Isaiah discovery presents the curated temple link with its interpretive limits", async () => {
  const selection = {book: "Isaiah", chapter: 6, reference: "Isaiah 6:1-8"};
  const fixture = loadCompanion({discovery: true, narrativeExplorerEnabled: false});
  fixture.select(selection);
  fixture.contextOptions.onReady({passage_discovery: {status: "complete", records: [{
    id: "connection:temple-holiness",
    domain: "ckl",
    record_kind: "curated_relationship",
    title: "Temple",
    summary: "Isaiah’s vision places the Holy One enthroned in a temple setting.",
    evidence_category: "interpretive_association",
    curation: {
      curation_status: "curated_for_explorer",
      supporting_ckl_sources: [{object_id: "what-is-holiness", source_id: "isaiah-6"}],
    },
    sources: [{id: "target-only", title: "Target object source"}],
    supporting_ckl_sources: [{
      id: "isaiah-6", object_id: "what-is-holiness", title: "Isaiah 6",
      author: "A. Scholar", year: 2001, locator: "pp. 2–4",
    }],
    caution: "The association has limits.",
    applicable_passage_anchors: [{reference: "Isaiah 6:1-8", relationship: "interpretive_association", scope: "verse"}],
    navigation: {kind: "canonical_object", target_id: "temple-theme"},
  }]}});
  const [button] = fixture.discoveryList.children[0].children;
  assert.equal(button.children[0].children[0].textContent, "Temple");
  assert.match(button.children[0].children[1].textContent, /interpretive connection.*partial-chapter relationship.*Isaiah 6:1-8/i);
  assert.match(button.children[0].children[2].textContent, /temple setting/);
  assert.match(button.children[0].children[3].textContent, /Limit: The association has limits/);
  assert.match(button.dataset.companionDiscoveryRelationship, /association has limits/);
  const relationship = JSON.parse(button.dataset.companionDiscoveryRelationship);
  assert.deepEqual(relationship.sources, ["Isaiah 6 (A. Scholar, 2001) · pp. 2–4"]);
  assert.equal(relationship.sourceResolutionStatus, "resolved");
  button.closest = selector => selector === "[data-companion-resource]" ? button : null;
  fixture.clickPanel(button);
  await fixture.flush();
  assert.equal(fixture.routerCalls.at(-1)[0], "canonical");
  assert.equal(fixture.routerCalls.at(-1)[1].detailId, "temple-theme");
  assert.equal(fixture.routerCalls.at(-1)[1].discoveryRelationship.evidenceLabel, "Interpretive connection");
});


test("archaeology discovery cards retain relationship type and essential uncertainty", () => {
  const fixture = loadCompanion({
    discovery: true,
    selection: {book: "John", chapter: 1, startVerse: 1, endVerse: 5, reference: "John 1:1-5"},
  });
  fixture.select({book: "John", chapter: 1, startVerse: 1, endVerse: 5, reference: "John 1:1-5"});
  fixture.contextOptions.onReady({passage_discovery: {status: "complete", records: [
    {
      id: "comparative", domain: "archaeology", title: "Comparative record",
      summary: "A parallel is noted.", evidence_category: "inscription",
      caution: "Comparison does not establish the passage's source or historicity.",
      navigation: {kind: "archaeology_item", target_id: "comparative-record"},
      applicable_passage_anchors: [{
        reference: "John 1:1-5", relationship: "comparative_context", relationship_scope: "partial_chapter",
      }],
    },
    {
      id: "possible", domain: "archaeology", title: "Possible record",
      summary: "An identification has been proposed.", evidence_category: "artifact",
      caution: "The identification remains uncertain.",
      navigation: {kind: "archaeology_item", target_id: "possible-record"},
      applicable_passage_anchors: [{
        reference: "John 1:1", relationship: "possible_association", relationship_scope: "verse_specific",
      }],
    },
  ]}});
  const labels = fixture.discoveryList.children.map((row) => row.children[0].children[0].children[1].textContent);
  assert.match(labels.join("\n"), /Comparative context/);
  assert.match(labels.join("\n"), /Possible association/);
  assert.doesNotMatch(labels.join("\n"), /Archaeological evidence/);
  const cardText = fixture.discoveryList.children.map((row) => row.children[0].children[0].children.at(-1).textContent).join("\n");
  assert.match(cardText, /Comparative context is not evidence for the passage/);
  assert.match(cardText, /does not establish the passage's source or historicity/);
  assert.match(cardText, /identification remains uncertain/);
  const comparativeButton = fixture.discoveryList.children.find((row) =>
    row.children[0].children[0].children[0].textContent === "Comparative record",
  ).children[0];
  const comparative = JSON.parse(comparativeButton.dataset.companionDiscoveryRelationship);
  assert.equal(comparative.relationship, "comparative_context");
  assert.equal(comparative.evidenceLabel, "Inscription");
});


test("late companion responses cannot publish discoveries for a previous selection", async () => {
  const requests = [];
  const ready = [];
  const window = {
    setTimeout,
    clearTimeout,
    BHFCompanionContext: {
      requestKey: selection => selection.reference,
      load: (_, {signal}) => new Promise(resolve => requests.push({signal, resolve})),
    },
  };
  vm.runInNewContext(fs.readFileSync("bhf_web/static/companion-context-controller.js", "utf8"),
    {window, AbortController});
  const controller = window.BHFCompanionContextController.create({delay: 0, onReady: data => ready.push(data)});
  controller.setSelection({book: "Isaiah", chapter: 6, reference: "Isaiah 6:1-8"});
  await new Promise(resolve => setTimeout(resolve, 1));
  controller.setSelection({book: "Isaiah", chapter: 6, reference: "Isaiah 6:9-10"});
  await new Promise(resolve => setTimeout(resolve, 1));
  assert.equal(requests[0].signal.aborted, true);
  requests[1].resolve({passage_discovery: {status: "complete", records: []}});
  requests[0].resolve({passage_discovery: {status: "complete", records: [{id: "stale"}]}});
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(ready.length, 1);
  assert.equal(controller.getRecord().context.passage_discovery.records.length, 0);
});


test("rapid A to B to A passage changes keep only the latest request and retry state", async () => {
  const requests = [];
  const loading = [];
  const ready = [];
  const errors = [];
  const window = {
    setTimeout,
    clearTimeout,
    BHFCompanionContext: {
      requestKey: selection => `${selection.book}:${selection.chapter}:${selection.startVerse || 0}`,
      load: (selection, {signal}) => new Promise((resolve, reject) => requests.push({selection, signal, resolve, reject})),
    },
  };
  vm.runInNewContext(fs.readFileSync("bhf_web/static/companion-context-controller.js", "utf8"), {window, AbortController});
  const controller = window.BHFCompanionContextController.create({
    delay: 0,
    onLoading: record => loading.push(record.key),
    onReady: context => ready.push(context.id),
    onError: message => errors.push(message),
  });
  const a = {book: "Genesis", chapter: 1, startVerse: 1, reference: "Genesis 1:1"};
  const b = {book: "Exodus", chapter: 3, startVerse: 1, reference: "Exodus 3:1"};
  controller.setSelection(a);
  await new Promise(resolve => setTimeout(resolve, 1));
  controller.setSelection(b);
  await new Promise(resolve => setTimeout(resolve, 1));
  controller.setSelection(a);
  await new Promise(resolve => setTimeout(resolve, 1));
  assert.equal(requests.length, 3);
  assert.equal(requests[0].signal.aborted, true);
  assert.equal(requests[1].signal.aborted, true);
  requests[2].resolve({id: "latest-A", passage_discovery: {records: []}});
  requests[0].resolve({id: "stale-A", passage_discovery: {records: [{id: "old"}]}});
  requests[1].resolve({id: "stale-B", passage_discovery: {records: [{id: "wrong"}]}});
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(ready, ["latest-A"]);
  assert.equal(controller.getRecord().context.id, "latest-A");
  assert.deepEqual(loading, ["Genesis:1:1", "Exodus:3:1", "Genesis:1:1"]);

  controller.invalidate(undefined, {load: true, refresh: true});
  await new Promise(resolve => setTimeout(resolve, 1));
  requests[3].reject(new Error("temporary failure"));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(controller.getRecord().status, "error");
  assert.equal(controller.getRecord().context, null);
  assert.deepEqual(errors, ["temporary failure"]);

  controller.invalidate(undefined, {load: true, refresh: true});
  await new Promise(resolve => setTimeout(resolve, 1));
  requests[4].resolve({id: "retry-A", passage_discovery: {records: []}});
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(controller.getRecord().status, "ready");
  assert.equal(controller.getRecord().context.id, "retry-A");
});


test("nonconsecutive selections show the continuous research range and filter unselected verse anchors", () => {
  const selection = {
    book: "Isaiah", chapter: 6, startVerse: 1, endVerse: 3,
    selectedVerses: [1, 3], reference: "Isaiah 6:1, 3",
  };
  assert.equal(
    narrativeExplorer.selectionScopeNote(selection, "Isaiah 6:1-3"),
    "This view covers Isaiah 6:1-3. Your selected verses are 1, 3; research records are shown for the continuous range.",
  );
  const policyForTest = {
    tierFor(item) { return item.domain === "archaeology" ? "available_on_demand" : "withheld_from_reader_promotion"; },
    featuredDiscoveryForId() { return null; },
  };
  const record = (id, target, domain, reference, scope, overrides = {}) => ({
    id,
    domain,
    record_kind: "archaeology_item",
    title: id,
    summary: `Observation ${id}`,
    evidence_category: "inscription",
    caution: "Context has limits.",
    confidence: "medium",
    navigation: {kind: "archaeology_item", target_id: target},
    applicable_passage_anchors: [{reference, relationship: "historical_context", scope, relationship_scope: scope}],
    ...overrides,
  });
  const ranked = discoveries.rankPassageDiscoveries([
    record("unselected-gap", "gap", "archaeology", "Isaiah 6:2", "verse_specific"),
    record("foreign-book", "foreign", "archaeology", "John 1:1", "verse_specific"),
    record("verse-three", "selected", "archaeology", "Isaiah 6:3", "verse_specific"),
    record("partial-range", "range", "archaeology", "Isaiah 6:1-3", "partial_chapter"),
    record("full-chapter", "chapter", "archaeology", "Isaiah 6", "full_chapter"),
  ], selection, policyForTest);
  assert.deepEqual(ranked.map((entry) => entry.item.id), ["verse-three", "partial-range", "full-chapter"]);
  assert.equal(discoveries.discoveryScopeLabel(ranked[1].anchor), "Partial-chapter relationship");
  const crossChapterAnchor = (reference) => record("cross-chapter", "cross-chapter", "archaeology", reference, "broader_range");
  assert.deepEqual(discoveries.rankPassageDiscoveries([
    crossChapterAnchor("Isaiah 6:13-7:2"),
  ], {...selection, selectedVerses: [1, 3]}, policyForTest), []);
  assert.deepEqual(discoveries.rankPassageDiscoveries([
    crossChapterAnchor("Isaiah 6:13-7:2"),
  ], {...selection, startVerse: 13, endVerse: 13, selectedVerses: [13]}, policyForTest)
    .map((entry) => entry.item.id), ["cross-chapter"]);
  assert.deepEqual(discoveries.rankPassageDiscoveries([
    crossChapterAnchor("Isaiah 7-8"),
  ], {...selection, chapter: 7, selectedVerses: [1]}, policyForTest)
    .map((entry) => entry.item.id), ["cross-chapter"]);
  assert.deepEqual(discoveries.rankPassageDiscoveries([
    record("psalm-alias", "psalm-alias", "archaeology", "Psalm 23:1", "verse_specific"),
  ], {book: "Psalms", chapter: 23, selectedVerses: [1]}, policyForTest)
    .map((entry) => entry.item.id), ["psalm-alias"]);
  const widerRangeCompanion = loadCompanion({discovery: true, selection});
  widerRangeCompanion.select(selection);
  widerRangeCompanion.contextOptions.onReady({reference: "Isaiah 6:1-3", passage_discovery: {
    status: "complete",
    records: [record("wider", "wider", "archaeology", "Isaiah 6-8", "broader_range")],
  }});
  assert.equal(
    JSON.parse(widerRangeCompanion.discoveryList.children[0].children[0].dataset.companionDiscoveryRelationship).selectionScopeNote,
    "The recorded Scripture link covers Isaiah 6-8; your selected verses are 1, 3.",
  );
  const companion = loadCompanion({discovery: true, selection});
  companion.select(selection);
  companion.contextOptions.onLoading();
  assert.equal(companion.discoveryScopeNote.textContent, "Showing research linked to selected verses 1, 3 in Isaiah 6.");
});


test("companion context requests include the exact selected verse set", async () => {
  const requestUrls = [];
  const window = {
    BHFApi: {
      requestJson(url) {
        requestUrls.push(url);
        return Promise.resolve({reference: "Isaiah 6:1-3", passage_discovery: {records: []}});
      },
    },
  };
  const document = {addEventListener() {}, dispatchEvent() {}};
  class TestCustomEvent {
    constructor(type, options) { this.type = type; this.detail = options?.detail; }
  }
  vm.runInNewContext(fs.readFileSync("bhf_web/static/companion-context.js", "utf8"), {
    window,
    document,
    navigator: {onLine: true},
    CustomEvent: TestCustomEvent,
    URLSearchParams,
  });
  const selected = {
    book: "Isaiah", chapter: 6, startVerse: 1, endVerse: 3,
    selectedVerses: [3, 1, 3], translation: "asv",
  };
  const otherSelection = {...selected, selectedVerses: [1, 2, 3]};
  assert.notEqual(
    window.BHFCompanionContext.requestKey(selected),
    window.BHFCompanionContext.requestKey(otherSelection),
  );
  await window.BHFCompanionContext.load(selected);
  assert.equal(new URL(requestUrls[0], "https://reader.example").searchParams.get("selected_verses"), "1,3");
});


test("offline companion context falls back to and filters an older continuous-range cache entry", async () => {
  const requests = [];
  const cacheReads = [];
  const window = {
    BHFApi: {
      requestJson(url) {
        requests.push(url);
        return Promise.reject(new Error("offline"));
      },
    },
    BHFOfflineDB: {
      async readApiResponse(url) {
        cacheReads.push(url);
        return {
          reference: "Isaiah 6:1-3",
          passage_discovery: {status: "complete", records: [
            {id: "gap", applicable_passage_anchors: [{reference: "Isaiah 6:2"}]},
            {id: "selected", applicable_passage_anchors: [{reference: "Isaiah 6:3"}]},
            {id: "range", applicable_passage_anchors: [{reference: "Isaiah 6:1-3"}]},
          ]},
        };
      },
    },
    BHFCompanionDiscoveries: discoveries,
  };
  const document = {addEventListener() {}, dispatchEvent() {}};
  class TestCustomEvent {
    constructor(type, options) { this.type = type; this.detail = options?.detail; }
  }
  vm.runInNewContext(fs.readFileSync("bhf_web/static/companion-context.js", "utf8"), {
    window,
    document,
    navigator: {onLine: true},
    CustomEvent: TestCustomEvent,
    URLSearchParams,
    Date,
  });
  const selection = {
    book: "Isaiah", chapter: 6, startVerse: 1, endVerse: 3,
    selectedVerses: [1, 3], reference: "Isaiah 6:1, 3", translation: "asv",
  };
  const cached = await window.BHFCompanionContext.load(selection);
  assert.equal(requests.length, 1);
  assert.equal(new URL(requests[0], "https://reader.example").searchParams.get("selected_verses"), "1,3");
  assert.equal(cacheReads.length, 1);
  const legacyParameters = new URL(cacheReads[0], "https://reader.example").searchParams;
  assert.equal(legacyParameters.has("selected_verses"), false);
  assert.deepEqual(cached.passage_discovery.records.map((record) => record.id), ["selected", "range"]);
  assert.equal(cached.offline, true);
  assert.equal(cached.cache_scope_fallback, "continuous_range");
  assert.match(
    narrativeExplorer.selectionScopeNote(selection, cached.reference),
    /view covers Isaiah 6:1-3.*selected verses are 1, 3.*continuous range/,
  );
});


test("reviewed relationships rank deterministically while preserving distinct contributions", () => {
  const policyForTest = {
    tierFor(item) { return item.domain === "archaeology" ? "available_on_demand" : "withheld_from_reader_promotion"; },
    featuredDiscoveryForId() { return null; },
  };
  const record = (id, target, domain, anchor, overrides = {}) => ({
    id,
    domain,
    title: id,
    summary: `Observation ${id}`,
    evidence_category: "textual_observation",
    confidence: "medium",
    caution: "The record does not establish more than this relationship.",
    navigation: {kind: domain === "archaeology" ? "archaeology_item" : "canonical_object", target_id: target},
    applicable_passage_anchors: [anchor],
    ...overrides,
  });
  const selection = {book: "John", chapter: 1, selectedVerses: [1, 3], reference: "John 1:1, 3"};
  const ranked = discoveries.rankPassageDiscoveries([
    record("archaeology-chapter", "history", "archaeology", {
      reference: "John 1", relationship: "historical_context", relationship_scope: "full_chapter",
    }, {confidence: "high"}),
    record("literary-range", "literary", "ckl", {
      reference: "John 1:1-5", relationship: "interpretive_association", relationship_scope: "partial_chapter",
    }, {
      record_kind: "curated_relationship",
      curation: {curation_status: "curated_for_explorer", uncertainty: "This is a reading, not proof."},
      confidence: "medium",
    }),
    record("literary-specific", "literary-specific", "ckl", {
      reference: "John 1:3", relationship: "historical_context", relationship_scope: "verse_specific",
    }, {
      record_kind: "curated_relationship",
      curation: {curation_status: "curated_for_explorer", uncertainty: "This remains an interpretation."},
      confidence: "low",
    }),
    record("selected-verse", "selected", "archaeology", {
      reference: "John 1:1", relationship: "historical_context", relationship_scope: "verse_specific",
    }, {confidence: "low"}),
    record("selected-verse-duplicate", "selected", "archaeology", {
      reference: "John 1:1", relationship: "historical_context", relationship_scope: "verse_specific",
    }, {confidence: "high"}),
  ], selection, policyForTest);
  assert.deepEqual(ranked.map((entry) => entry.item.id), [
    "literary-specific", "selected-verse-duplicate", "literary-range",
  ]);
  assert.deepEqual(ranked.map((entry) => entry.key), [
    "canonical:literary-specific", "archaeology:selected", "canonical:literary",
  ]);
  assert.equal(ranked.length, 3);
});


function recursiveText(value) {
  if (!value) return "";
  const own = typeof value.textContent === "string" ? value.textContent : "";
  const children = (value.children || []).map(recursiveText).join(" ");
  return `${own} ${children}`.trim();
}


test("Explore keeps passage research visible and refreshes it when the selection changes", () => {
  const chapterSelection = {book: "John", chapter: 10, reference: "John 10"};
  const fixture = loadCompanion({discovery: true, explore: true});
  fixture.select(chapterSelection);
  fixture.companion.showOverview({mode: "explore", focus: false, history: false});
  assert.equal(fixture.exploreCatalogue.hidden, false);
  assert.equal(fixture.discovery.hidden, false);
  assert.equal(fixture.discoveryHeading.textContent, "Research for the current passage");
  assert.equal(fixture.discoveryScopeNote.textContent, "Showing chapter-wide research for John 10. Select a verse to narrow results.");
  assert.equal(fixture.contextSelectionCalls.at(-1).options.load, true);
  assert.equal(fixture.contextScheduleCalls.length, 1);
  assert.match(recursiveText(fixture.deeper), /Research Library/);

  fixture.contextOptions.onReady({reference: "John 10", passage_discovery: {status: "complete", records: [{
    id: "naked-bible:nbp109",
    domain: "naked_bible",
    record_kind: "research_observation",
    title: "Psalm 82 and John 10",
    summary: "A chapter-wide observation.",
    evidence_category: "textual_observation",
    content_status: "public_beta",
    publication_status: "public_beta",
    review_status: "draft",
    review_label: "Community review · AI-assisted · not formally reviewed",
    beta_disclosure: "Community beta research: AI-assisted observation drafted from the episode and not formally reviewed scholarship. Transcript reuse permission is not verified.",
    applicable_passage_anchors: [{reference: "John 10:34", relationship: "primary_passage", relationship_scope: "verse_specific"}],
    navigation: {kind: "naked_bible_observation", target_id: "nbp109"},
  }]}});
  assert.equal(fixture.discoveryList.children.length, 1);
  const chapterCardText = recursiveText(fixture.discoveryList.children[0]);
  assert.match(chapterCardText, /Public beta · AI-assisted · not formally reviewed/);
  assert.match(chapterCardText, /Verse-specific relationship/);
  assert.doesNotMatch(chapterCardText, /Limit:/);

  const verseSelection = {
    book: "John", chapter: 10, startVerse: 34, endVerse: 34,
    selectedVerses: [34], reference: "John 10:34",
  };
  fixture.select(verseSelection);
  assert.equal(fixture.companion.getState().mode, "explore");
  assert.equal(fixture.contextSelectionCalls.at(-1).options.load, true);
  assert.equal(fixture.discovery.hidden, false);
  assert.equal(fixture.exploreCatalogue.hidden, false);
  assert.equal(fixture.discoveryScopeNote.textContent, "Prioritizing research linked to John 10:34.");
  assert.equal(fixture.discoveryList.children.length, 0);
  fixture.contextOptions.onLoading();
  assert.match(fixture.discoveryStatus.textContent, /Looking for research linked to this passage/);
  assert.equal(fixture.discoveryList.children.length, 0);
});


test("summary cards drop generic beta boilerplate from Limit but keep genuine qualifications", () => {
  const selection = {book: "John", chapter: 10, startVerse: 34, endVerse: 34, selectedVerses: [34], reference: "John 10:34"};
  const fixture = loadCompanion({discovery: true, selection});
  fixture.select(selection);
  const shared = {
    domain: "naked_bible",
    record_kind: "research_observation",
    evidence_category: "textual_observation",
    content_status: "public_beta",
    publication_status: "public_beta",
    review_status: "draft",
    review_label: "Public beta · AI-assisted · not formally reviewed",
    beta_disclosure: "Public beta research: AI-assisted observation drafted from the episode and not formally reviewed scholarship. Transcript reuse permission is not verified.",
    applicable_passage_anchors: [{reference: "John 10:34", relationship: "primary_passage", relationship_scope: "verse_specific"}],
  };
  fixture.contextOptions.onReady({passage_discovery: {status: "complete", records: [
    {
      ...shared,
      id: "naked-bible:generic-only",
      title: "Generic only",
      summary: "This observation keeps its source qualification elsewhere.",
      navigation: {kind: "naked_bible_observation", target_id: "generic-only"},
    },
    {
      ...shared,
      id: "naked-bible:genuine",
      title: "Genuine qualification",
      summary: "This observation has a substantive caution.",
      caution: "The link to John 10:34 is proposed and disputed.",
      navigation: {kind: "naked_bible_observation", target_id: "genuine"},
    },
  ]}});
  const byTitle = new Map(fixture.discoveryList.children.map((row) => [
    row.children[0].children[0].children[0].textContent,
    recursiveText(row.children[0]),
  ]));
  assert.doesNotMatch(byTitle.get("Generic only"), /Limit:/);
  assert.doesNotMatch(byTitle.get("Generic only"), /Transcript reuse permission is not verified/);
  assert.match(byTitle.get("Genuine qualification"), /Limit: The link to John 10:34 is proposed and disputed\./);
});
