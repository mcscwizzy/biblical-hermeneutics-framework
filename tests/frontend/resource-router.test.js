const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const explorerCore = require("../../bhf_web/static/narrative-explorer.js");

const route = {
  id: "jonah-1-17-matthew-12-40-sign-of-jonah",
  provenance: "ckl_documented_claim",
  source_passage: "Jonah 1:17",
  destination_passage: "Matthew 12:40",
  relationship_category: "later_canonical_reception",
  explanation: "Matthew compares Jonah's narrated duration with the Son of Man's time in the earth.",
  uncertainty: "The idiom and chronology remain uncertain.",
  supporting_records: [{object_id: "jonah", record_kind: "claim", record_id: "jonah-three-days"}],
};
const identity = {object_id: "jonah", record_kind: "claim", record_id: "jonah-three-days"};

function projection(overrides = {}) {
  return {
    schema_version: "1.0",
    passage: {reference: "Jonah 1:17", book: "Jonah", chapter: 1, verse_start: 17, verse_end: 17},
    coverage: [],
    sections: [],
    items: [],
    connections: [],
    navigation: [],
    related_passages: {
      state: "available",
      query_status: "complete",
      authored_relationships: [],
      evidence_backed_bridges: [route],
    },
    ...overrides,
  };
}

function fixture(options = {}) {
  const records = {trailChanges: [], viewChanges: [], handoffs: [], rendered: [], sessions: [], geographyRenders: [], geographyReady: [], resourceOpens: []};
  let selection = {
    book: "Jonah",
    chapter: 1,
    startVerse: 17,
    endVerse: 17,
    reference: "Jonah 1:17",
    selectedVerses: [17],
  };
  const heading = {
    dataset: {narrativeRouteFocusId: route.id},
    focused: false,
    scrolled: false,
    focus() { this.focused = true; },
    scrollIntoView() { this.scrolled = true; },
  };
  let currentView = null;
  const host = {
    hidden: true,
    attributes: {},
    listeners: {},
    addEventListener(type, listener) { this.listeners[type] = listener; },
    replaceChildren(view) { currentView = view; },
    setAttribute(name, value) { this.attributes[name] = String(value); },
    removeAttribute(name) { delete this.attributes[name]; },
    querySelectorAll(selector) {
      if (selector === "[data-narrative-route-focus-id]" && currentView?.options?.selectedRouteId) return [heading];
      return [];
    },
    querySelector(selector) {
      const marker = selector === "[data-discovery-relationship-focus]"
        ? "discoveryRelationshipFocus"
        : selector === "[data-discovery-general-record-heading]"
          ? "discoveryGeneralRecordHeading"
          : selector === "[data-understand-passage]"
            ? "understandPassage"
            : "";
      return marker ? nodesWithin(currentView).find((node) => node.dataset?.[marker] !== undefined) || null : null;
    },
    get content() { return currentView; },
  };
  const panel = {querySelector: (selector) => selector === "[data-companion-resource-host]" ? host : null};
  const shell = {classList: {add() {}, remove() {}}};
  const document = {
    querySelector() { return null; },
    createElement(tagName) {
      return {
        tagName: String(tagName || "div").toUpperCase(),
        attributes: {},
        dataset: {},
        children: [],
        isConnected: true,
        listeners: {},
        textContent: "",
        classList: {add(...values) { this.values = [...new Set([...(this.values || []), ...values])]; }},
        setAttribute(name, value) { this.attributes[name] = String(value); },
        addEventListener(name, callback) { this.listeners[name] = callback; },
        append(...children) { this.children.push(...children); },
        focus() { this.focused = true; },
        scrollIntoView() { this.scrolled = true; },
        click() { this.listeners.click?.({currentTarget: this, target: this}); },
      };
    },
    createDocumentFragment() {
      return {
        children: [],
        append(child) { this.children.push(child); },
      };
    },
  };
  const explorer = {
    ...explorerCore,
    createSubjectLoader() { return {get: async () => null}; },
    renderOverview(_data, renderOptions) {
      records.rendered.push(renderOptions);
      return {options: renderOptions};
    },
    createSession(sessionOptions) {
      let generation = 0;
      const session = {
        close() { generation += 1; },
        async open(passageSelection) {
          const activeGeneration = generation;
          records.sessions.push({...passageSelection});
          sessionOptions.onLoading?.(passageSelection);
          const response = await (options.loadProjection?.(passageSelection) ?? Promise.resolve(projection(options.projectionOverrides)));
          if (generation !== activeGeneration) return {status: "stale"};
          sessionOptions.onReady?.(response, passageSelection);
          return {status: "ready", projection: response};
        },
      };
      return session;
    },
  };
  let router;
  let currentContextRecord = options.contextRecord || {key: "", status: "ready", context: null};
  const window = {
    BHFRuntimeConfig: {
      narrativeExplorerEnabled: options.enabled !== false,
      editorialPreviewEnabled: options.editorialPreviewEnabled === true,
    },
    BHFApi: options.api || {
      async requestJson(url) {
        records.apiRequests = [...(records.apiRequests || []), url];
        if (options.canonicalDetail) return options.canonicalDetail;
        throw new Error(`Unexpected API request: ${url}`);
      },
    },
    BHFNarrativeExplorer: explorer,
    BHFUnifiedResearchLibrary: options.unifiedResearchLibrary,
    BHFCompanionContext: {
      requestKey(value) {
        return [value?.book, value?.chapter, value?.startVerse || 0, value?.endVerse || 0].join("|");
      },
    },
    BHFCompanionPlacesLocations: {
      render(context, renderOptions) {
        const view = document.createElement("div");
        view.dataset.placesLocationsView = "";
        records.geographyRenders.push({context, renderOptions, view});
        return view;
      },
    },
    BHFReader: {
      async navigateToPassage(book, chapter, startVerse, endVerse, settings = {}) {
        const selectedVerses = settings.selectedVerses || [];
        selection = {
          book,
          chapter,
          startVerse,
          endVerse,
          selectedVerses,
          reference: `${book} ${chapter}:${startVerse}${endVerse && endVerse !== startVerse ? `-${endVerse}` : ""}`,
        };
        const chapterSelection = {
          book,
          chapter,
          startVerse: null,
          endVerse: null,
          selectedVerses: [],
          reference: `${book} ${chapter}`,
        };
        records.managedSelection = [
          router.isManagedReaderSelection(chapterSelection, {source: "reader-chapter"}),
          router.isManagedReaderSelection(selection),
        ];
      },
    },
    requestAnimationFrame(callback) { callback(); },
    performance: {now: () => 1},
  };
  const context = vm.createContext({window, document, console, AbortController, URLSearchParams, performance: {now: () => 1}});
  vm.runInContext(fs.readFileSync("bhf_web/static/resource-router.js", "utf8"), context);
  router = window.BHFResourceRouter.create({
    panel,
    shell,
    getSelection: () => selection,
    getContextRecord: () => currentContextRecord,
    onVerifiedRouteHandoff: (...args) => records.handoffs.push(args),
    onNarrativeTrailChange: (...args) => records.trailChanges.push(args),
    onNarrativeViewChange: (...args) => records.viewChanges.push(args),
    onPlacesLocationsRendered: (...args) => records.geographyReady.push(args),
    openResource: (...args) => records.resourceOpens.push(args),
    backNarrativeView: () => options.backNarrativeView?.() ?? false,
  });
  return {
    router,
    records,
    host,
    heading,
    setSelection(value) { selection = value; },
    setContextRecord(value) { currentContextRecord = value; },
    getSelection() { return selection; },
  };
}

function nodesWithin(node) {
  return [node, ...(node?.children || []).flatMap(nodesWithin)];
}

function renderedText(node) {
  return nodesWithin(node).map((item) => item?.textContent || "").join(" ");
}

function handoff(overrides = {}) {
  return {
    routeId: route.id,
    identity,
    passageReference: "Jonah 1:17",
    ...overrides,
  };
}

test("discovery routes request just the canonical or archaeology detail", async () => {
  const canonical = fixture({canonicalDetail: {id: "temple-theme", title: "Temple"}});
  assert.equal(await canonical.router.open("canonical", {mode: "passage", detailId: "temple-theme"}), true);
  assert.deepEqual(canonical.records.apiRequests, ["/api/canonical/objects/temple-theme"]);
  assert.match(renderedText(canonical.host.content), /Temple/);
  assert.doesNotMatch(renderedText(canonical.host.content), /Back to results/);

  const archaeology = fixture({canonicalDetail: {id: "linked-item", title: "Linked object"}});
  assert.equal(await archaeology.router.open("archaeology", {mode: "passage", detailId: "linked-item"}), true);
  assert.deepEqual(archaeology.records.apiRequests, ["/api/archaeology/items/linked-item"]);
  assert.match(renderedText(archaeology.host.content), /Linked object/);
  assert.doesNotMatch(renderedText(archaeology.host.content), /Back to evidence/);
});


test("discovery detail starts with its passage relationship and keeps the general record available", async () => {
  const relationship = {
    passageReference: "Isaiah 6:1-8",
    anchorReference: "Isaiah 6:1-8",
    relationship: "interpretive_association",
    relationshipScope: "partial_chapter",
    summary: "The vision describes the Holy One enthroned in a temple setting.",
    evidenceCategory: "interpretive_association",
    evidenceLabel: "Interpretive connection",
    confidence: "medium",
    why: "The temple setting informs the vision's imagery.",
    uncertainty: "This connection is an interpretation, not proof of a specific event.",
    sources: ["Isaiah commentary"],
  };
  const value = fixture({canonicalDetail: {id: "temple-theme", title: "Temple"}});
  assert.equal(await value.router.open("canonical", {
    mode: "passage", detailId: "temple-theme", discoveryRelationship: relationship,
  }), true);
  const content = renderedText(value.host.content);
  assert.match(content, /Why this appears for Isaiah 6:1-8/);
  assert.match(content, /Partial-chapter relationship.*Isaiah 6:1-8.*Interpretive connection/);
  assert.match(content, /The vision describes the Holy One enthroned in a temple setting/);
  assert.match(content, /Interpretive limit.*This connection is an interpretation/);
  assert.match(content, /Supporting sources.*Isaiah commentary/);
  assert.match(content, /Full research record/);

  const focusHeading = nodesWithin(value.host.content).find((node) => node.dataset?.discoveryRelationshipFocus !== undefined);
  assert.equal(focusHeading.focused, true);
  const generalButton = nodesWithin(value.host.content).find((node) => node.dataset?.discoveryGeneralRecord !== undefined);
  assert.equal(generalButton.textContent, "Open the full research record");
  generalButton.closest = (selector) => selector === "[data-discovery-general-record]" ? generalButton : null;
  value.host.listeners.click({target: generalButton});
  const fullRecordHeading = nodesWithin(value.host.content).find((node) => node.dataset?.discoveryGeneralRecordHeading !== undefined);
  assert.equal(fullRecordHeading.focused, true);
});


test("Naked Bible discovery detail keeps its full public beta record reachable from the relationship summary", async () => {
  const relationship = {
    passageReference: "John 10:34",
    anchorReference: "John 10:22-39",
    relationship: "primary_passage",
    relationshipScope: "partial_chapter",
    summary: "Heiser argues that Jesus quotes Psalm 82 in John 10.",
    evidenceLabel: "Theological interpretation",
    uncertainty: "Transcript reuse permission is not verified.",
    sources: ["Naked Bible Podcast episode 109 (Dr. Michael S. Heiser)"],
  };
  const detail = {
    publication_status: "public_beta",
    content_status: "public_beta",
    beta_disclosure: "Public beta research: AI-assisted observation drafted from the episode and not formally reviewed scholarship. Transcript reuse permission is not verified.",
    original_explanation: "Heiser argues that Jesus quotes Psalm 82 to defend his claims about unity with the Father.",
    speaker: "Dr. Michael S. Heiser",
    source_locator: "Official transcript, pp. 4–8",
    evidence_classification: "theological_interpretation",
    verification_status: {label: "Public beta · AI-assisted · not formally reviewed scholarship"},
    interpretive_qualifications: ["This is Heiser's interpretation of Jesus' argument."],
    episode: {
      episode_number: 109,
      title: "Naked Bible 109: John 10, gods or Men?",
      transcript_url: "https://nakedbiblepodcast.com/transcript-109.pdf",
    },
    official_source_url: "https://nakedbiblepodcast.com/podcast/naked-bible-109-john-10-gods-or-men/",
  };
  const value = fixture({api: {async requestJson() { return detail; }}});
  assert.equal(await value.router.open("naked_bible", {
    mode: "passage", detailId: "nbp109-draft-01", discoveryRelationship: relationship,
  }), true);
  const content = renderedText(value.host.content);
  assert.match(content, /Why this appears for John 10:34/);
  assert.match(content, /Full research record/);
  assert.match(content, /Public beta research · AI-assisted · not formally reviewed scholarship/);
  assert.match(content, /AI-assisted observation drafted from the episode/);
  assert.match(content, /Public beta disclosure/);
  assert.match(content, /Dr\. Michael S\. Heiser/);
  assert.match(content, /Episode 109/);
  const generalButton = nodesWithin(value.host.content).find((node) => node.dataset?.discoveryGeneralRecord !== undefined);
  assert.equal(generalButton.textContent, "Open the full research record");
  generalButton.closest = (selector) => selector === "[data-discovery-general-record]" ? generalButton : null;
  value.host.listeners.click({target: generalButton});
  const fullRecordHeading = nodesWithin(value.host.content).find((node) => node.dataset?.discoveryGeneralRecordHeading !== undefined);
  assert.equal(fullRecordHeading.textContent, "Full research record");
  assert.equal(fullRecordHeading.focused, true);
  assert.equal(fullRecordHeading.scrolled, true);
});


test("failed discovery detail keeps the recorded passage relationship and its qualification visible", async () => {
  const relationship = {
    passageReference: "2 Kings 18",
    anchorReference: "2 Kings 18:17-37",
    relationship: "historical_context",
    relationshipScope: "partial_chapter",
    summary: "The record describes the Assyrian campaign setting.",
    evidenceLabel: "Archaeological evidence",
    uncertainty: "The object does not independently verify the biblical account.",
  };
  const value = fixture({api: {async requestJson() { throw new Error("offline"); }}});
  assert.equal(await value.router.open("archaeology", {
    mode: "passage", detailId: "campaign-record", discoveryRelationship: relationship,
  }), true);
  const content = renderedText(value.host.content);
  assert.match(content, /offline/);
  assert.match(content, /Why this appears for 2 Kings 18/);
  assert.match(content, /The record describes the Assyrian campaign setting/);
  assert.match(content, /does not independently verify the biblical account/);
  assert.match(content, /source details are unavailable/i);
  assert.doesNotMatch(content, /Open the full research record/);
});

test("verified route handoff retains verse scope, records its overview and focused view, and focuses the selected route", async () => {
  const value = fixture();
  const opened = await value.router.open("narrative_explorer", {routeHandoff: handoff()});

  assert.equal(opened, true);
  assert.equal(value.records.sessions.length, 1);
  assert.deepEqual(value.records.sessions[0].selectedVerses, [17]);
  assert.equal(value.records.handoffs.length, 1);
  assert.equal(value.records.viewChanges.length, 1);
  assert.equal(value.records.viewChanges[0][0].kind, "overview");
  assert.equal(value.records.viewChanges[0][1].push, true);
  assert.equal(value.records.trailChanges.length, 1);
  assert.equal(value.records.trailChanges[0][1].push, true);
  assert.equal(value.records.rendered[0].view.kind, "category");
  assert.equal(value.records.rendered[0].view.categoryId, "themes_biblical_connections");
  assert.equal(value.records.rendered[0].selectedRouteId, route.id);
  assert.equal(value.heading.focused, true);
  assert.equal(value.heading.scrolled, true);
  assert.equal(value.router.getNarrativeTrail().originSelection.reference, "Jonah 1:17");
});


test("Understand the Passage shows one Companion summary at a time without reopening the projection", async () => {
  const context = {
    reference: "Jonah 1:17",
    resources: {
      historical_context: {state: "available", available: true, count: 1},
      original_audience: {state: "available", available: true, count: 1},
      literary_context: {state: "available", available: true, count: 1},
      cultural_context: {state: "available", available: true, count: 1},
      covenant_context: {state: "available", available: true, count: 1},
    },
    summaries: {narration: {by_context: {
      historical_context: {
        has_content: true,
        source_count: 1,
        lead: {
          text: "The historical summary keeps its original wording.",
          certainty: "probable",
          uncertainty: "the chronology remains open",
          interpretation_status: "historical_interpretation",
          dispute_status: "under_discussion",
          content_status: "draft",
          review_status: "in_review",
          human_review_required: true,
          claim_ids: ["claim-historical"],
          source_ids: ["source-historical"],
          source_details: [{id: "source-historical", title: "Recorded historical source", locator: "p. 12"}],
        },
        sections: [],
      },
      original_audience: {
        has_content: true,
        source_count: 1,
        lead: {text: "The original audience summary remains distinct."},
        sections: [],
      },
      literary_context: {has_content: true, lead: {text: "Literary summary."}, sections: []},
      cultural_context: {has_content: true, lead: {text: "Cultural summary."}, sections: []},
      covenant_context: {has_content: true, lead: {text: "Covenant summary."}, sections: []},
    }}},
  };
  const value = fixture({contextRecord: {key: "Jonah|1|17|17", status: "ready", context}});

  await value.router.open("narrative_explorer");
  const sessionCount = value.records.sessions.length;
  value.records.rendered[0].onOpenUnderstandPassage();

  assert.equal(value.router.getNarrativeView().kind, "understand_passage");
  assert.equal(value.router.getNarrativeView().topicId, "historical_context");
  assert.equal(value.records.viewChanges.at(-1)[1].push, true);
  assert.equal(value.records.sessions.length, sessionCount);
  assert.doesNotMatch(renderedText(value.host.content), /Browse research sources|additional related records|claim-historical|source-historical/);
  assert.match(renderedText(value.host.content), /Supporting sources/);
  assert.match(renderedText(value.host.content), /The historical summary keeps its original wording\./);
  assert.match(renderedText(value.host.content), /Certainty: probable/);
  assert.match(renderedText(value.host.content), /Uncertainty: the chronology remains open/);
  assert.doesNotMatch(renderedText(value.host.content), /Interpretation status:|Dispute:|Status: draft|Review:|Human review required/);
  assert.match(renderedText(value.host.content), /Source: Recorded historical source · p\. 12/);
  assert.doesNotMatch(renderedText(value.host.content), /The original audience summary remains distinct\./);

  const topics = nodesWithin(value.host.content).filter((node) => node.dataset?.contextTopicId);
  assert.deepEqual(topics.map((node) => node.dataset.contextTopicId), [
    "historical_context", "original_audience", "literary_context", "cultural_context", "covenant_context",
  ]);
  topics[1].click();
  assert.equal(value.router.getNarrativeView().topicId, "original_audience");
  assert.equal(value.records.viewChanges.at(-1)[1].push, false);
  assert.match(renderedText(value.host.content), /The original audience summary remains distinct\./);
  assert.doesNotMatch(renderedText(value.host.content), /The historical summary keeps its original wording\./);
  assert.equal(value.records.sessions.length, sessionCount);
});


test("reopening Understand the Passage restores its view when the host shows stale content", async () => {
  const context = {
    reference: "Jonah 1:17",
    resources: {historical_context: {state: "available", available: true, count: 1}},
    summaries: {narration: {by_context: {historical_context: {
      has_content: true,
      lead: {text: "Context belonging to Jonah 1:17."},
      sections: [],
    }}}},
  };
  const value = fixture({contextRecord: {key: "Jonah|1|17|17", status: "ready", context}});

  await value.router.open("narrative_explorer");
  value.records.rendered[0].onOpenUnderstandPassage();
  const viewChangeCount = value.records.viewChanges.length;
  assert.match(renderedText(value.host.content), /Understand the Passage/);

  // The router still records the understand view while the host shows stale overview content.
  value.host.replaceChildren({children: [], dataset: {}});
  value.records.rendered[0].onOpenUnderstandPassage();

  assert.match(renderedText(value.host.content), /Understand the Passage/);
  assert.match(renderedText(value.host.content), /Current passage: Jonah 1:17/);
  assert.match(renderedText(value.host.content), /Context belonging to Jonah 1:17\./);
  assert.equal(value.records.viewChanges.length, viewChangeCount);
});


test("an external passage change refreshes context and projection without retaining the prior trail", async () => {
  const initialContext = {
    reference: "Jonah 1:17",
    resources: {historical_context: {state: "available", available: true, count: 1}},
    summaries: {narration: {by_context: {historical_context: {
      has_content: true,
      lead: {text: "Context belonging to Jonah 1:17."},
      sections: [],
    }}}},
  };
  const value = fixture({
    contextRecord: {key: "Jonah|1|17|17", status: "ready", context: initialContext},
    loadProjection: (selection) => Promise.resolve(projection({
      passage: {reference: selection.reference, book: selection.book, chapter: selection.chapter,
        verse_start: selection.startVerse, verse_end: selection.endVerse},
    })),
  });

  await value.router.open("narrative_explorer");
  value.records.rendered[0].onOpenUnderstandPassage();
  const sessionCount = value.records.sessions.length;

  const nextSelection = {
    book: "Jonah", chapter: 1, startVerse: 16, endVerse: 16,
    selectedVerses: [16], reference: "Jonah 1:16",
  };
  value.setSelection(nextSelection);
  value.setContextRecord({key: "Jonah|1|16|16", status: "loading", context: null});
  assert.equal(value.router.handleReaderSelectionChange(nextSelection), true);
  assert.equal(value.records.sessions.length, sessionCount + 1);
  assert.equal(value.router.getNarrativeTrail().originSelection.reference, "Jonah 1:16");
  assert.match(renderedText(value.host.content), /Loading contextual summaries for Jonah 1:16/);
  assert.doesNotMatch(renderedText(value.host.content), /Context belonging to Jonah 1:17/);

  value.setContextRecord({key: "Jonah|1|16|16", status: "ready", context: {
    reference: "Jonah 1:16",
    resources: {historical_context: {state: "available", available: true, count: 1}},
    summaries: {narration: {by_context: {historical_context: {
      has_content: true, lead: {text: "Context belonging to Jonah 1:16."}, sections: [],
    }}}},
  }});
  value.router.refreshContextView();
  assert.match(renderedText(value.host.content), /Current passage: Jonah 1:16/);
  assert.match(renderedText(value.host.content), /Context belonging to Jonah 1:16/);
  assert.doesNotMatch(renderedText(value.host.content), /Context belonging to Jonah 1:17/);
});


test("context availability distinguishes completed empty, missing summary, unknown, and offline", async () => {
  const cases = [
    {
      resource: {state: "unavailable", available: false, count: 0},
      context: {},
      expected: /Completed lookup: no linked contextual evidence was returned for this topic\./,
    },
    {
      resource: {state: "available", available: true, count: 1},
      context: {summaries: {narration: {by_context: {}}}},
      expected: /Contextual evidence is available, but no summary text is recorded for this topic\./,
    },
    {
      resource: {state: "unknown", available: false, count: 0},
      context: {},
      expected: /Availability is unknown because the source lookup did not complete\./,
    },
    {
      resource: {state: "unknown", available: false, count: 0},
      context: {offline: true},
      expected: /This topic could not be checked while offline\./,
    },
  ];

  for (const {resource, context, expected} of cases) {
    const value = fixture({contextRecord: {
      key: "Jonah|1|17|17",
      status: "ready",
      context: {reference: "Jonah 1:17", resources: {historical_context: resource}, ...context},
    }});
    assert.equal(await value.router.open("understand_passage", {contextTopicId: "historical_context"}), true);
    assert.match(renderedText(value.host.content), expected, JSON.stringify({resource, context}));
    assert.match(renderedText(value.host.content), /Current passage: Jonah 1:17/);
  }
});

test("secondary research browsing keeps CKL, Maps, archaeology, and passage research routes available", async () => {
  const value = fixture();
  assert.equal(await value.router.open("narrative_explorer"), true);
  const sessionCount = value.records.sessions.length;
  value.records.rendered[0].onOpenResearchSources();

  assert.equal(value.router.getNarrativeView().kind, "research_sources");
  assert.equal(value.records.viewChanges.at(-1)[1].push, true);
  const text = renderedText(value.host.content);
  [
    "Open canonical research records",
    "Open Biblical Geography & Maps",
    "Archaeology & Ancient History",
    "Open Cross References",
    "Open Timeline",
    "Archaeology for this Passage",
    "Open Biblical Geography",
  ].forEach((label) => assert.match(text, new RegExp(label.replaceAll("&", "&"))));
  assert.equal(value.records.sessions.length, sessionCount);

  const back = nodesWithin(value.host.content).find((node) => node.textContent === "Back to topics");
  back.click();
  assert.equal(value.router.getNarrativeView().kind, "overview");
  assert.equal(value.records.sessions.length, sessionCount);
});

test("canonical Companion cards disclose pending editorial review without inventing approval", async () => {
  const notice = "Draft evidence — awaiting human review";
  const draft = fixture({
    contextRecord: {
      key: "Jonah|1|17|17",
      status: "ready",
      context: {
        summaries: {
          canonical: [{
            id: "genesis-context",
            title: "Genesis context",
            type: "cultural background",
            summary: "Existing canonical summary.",
            content_status: "draft",
            review_status: "in_review",
            human_review_required: true,
          }],
        },
      },
    },
  });
  await draft.router.open("canonical");
  const draftNodes = nodesWithin(draft.host.content);
  const draftCard = draftNodes.find((item) => item?.className === "companion-summary-card");
  const noticeNode = draftNodes.find((item) =>
    item?.className?.split(/\s+/).includes("companion-summary-governance"));

  assert.ok(draftCard);
  assert.ok(noticeNode);
  assert.equal(noticeNode.textContent, notice);
  assert.match(draftCard.attributes["aria-label"], /Draft evidence — awaiting human review/);
  assert.match(renderedText(draft.host.content), /Genesis context/);
  assert.match(renderedText(draft.host.content), /Existing canonical summary\./);
  assert.match(renderedText(draft.host.content), /cultural background/);

  for (const governance of [
    {content_status: "complete", review_status: "approved", human_review_required: false},
    {},
  ]) {
    const other = fixture({
      contextRecord: {
        key: "Jonah|1|17|17",
        status: "ready",
        context: {summaries: {canonical: [{id: "other-context", title: "Other context", ...governance}]}},
      },
    });
    await other.router.open("canonical");
    assert.doesNotMatch(renderedText(other.host.content), /Draft evidence — awaiting human review/);
    assert.doesNotMatch(
      nodesWithin(other.host.content).find((item) => item?.className === "companion-summary-card")
        ?.attributes?.["aria-label"] || "",
      /approved/i,
    );
  }
});


test("Places & Locations is a new selection-scoped resource and preserves the places contract", async () => {
  const selectedContext = {
    reference: "Jonah 1:17",
    locations: {reference: "Jonah 1:17", items: [{id: "map-place", origin: "maps", title: "A Place"}]},
    entities: {places: [{id: "jonah-place", title: "Jonah Place", type: "place"}]},
    presentation_packet: {cards: []},
  };
  const value = fixture({contextRecord: {
    key: "Jonah|1|17|17",
    status: "ready",
    context: selectedContext,
  }});

  assert.equal(await value.router.open("places_locations"), true);
  assert.equal(value.records.geographyRenders.length, 1);
  assert.equal(value.records.geographyRenders[0].context, selectedContext);
  assert.deepEqual(value.records.geographyRenders[0].renderOptions.selection, value.getSelection());
  assert.equal(value.records.geographyReady.length, 1);
  assert.equal(value.records.geographyReady[0][0], selectedContext);

  assert.equal(await value.router.open("places"), true);
  assert.equal(value.records.geographyRenders.length, 1);
});

test("Places & Locations refreshes for the selected chapter and holds while context is stale", async () => {
  const firstContext = {
    reference: "Jonah 1:17",
    locations: {reference: "Jonah 1:17", items: [{id: "jonah-map", origin: "maps", title: "Jonah place"}]},
  };
  const value = fixture({contextRecord: {
    key: "Jonah|1|17|17",
    status: "ready",
    context: firstContext,
  }});

  await value.router.open("places_locations");
  assert.equal(value.records.geographyRenders[0].context.reference, "Jonah 1:17");

  const secondSelection = {
    book: "Matthew", chapter: 12, startVerse: 40, endVerse: 40,
    reference: "Matthew 12:40", selectedVerses: [40],
  };
  value.setSelection(secondSelection);
  await value.router.open("places_locations");
  assert.equal(value.records.geographyRenders.length, 1);
  assert.match(renderedText(value.host.content), /Loading Matthew 12:40 resources/);

  const secondContext = {
    reference: "Matthew 12:40",
    locations: {reference: "Matthew 12:40", items: [{id: "matthew-map", origin: "maps", title: "Matthew place"}]},
  };
  value.setContextRecord({key: "Matthew|12|40|40", status: "ready", context: secondContext});
  await value.router.open("places_locations");
  assert.equal(value.records.geographyRenders.length, 2);
  assert.equal(value.records.geographyRenders[1].context, secondContext);
  assert.deepEqual(value.records.geographyRenders[1].renderOptions.selection, secondSelection);
  assert.doesNotMatch(renderedText(value.host.content), /Jonah place/);
});

test("canonical detail uses exact object lookup and keeps source links attached to their evidence", async () => {
  const objectId = "genesis-abraham-call-covenant-context";
  const detail = {
    id: objectId,
    title: "Genesis Abraham Call and Covenant Context",
    summary: "The selected Genesis 12 context record.",
    content_status: "draft",
    review_status: "in_review",
    human_review_required: true,
    sources: [{
      id: "target-source",
      title: "Target source title",
      author: "Recorded author",
      publisher: "Recorded publisher",
      year: 2024,
      locator: "Genesis 12:1–4",
      source_type: "commentary",
      url: "https://example.test/target-source",
      supports: ["target-evidence"],
      notes: "Recorded source note.",
    }],
    evidence_items: [{
      id: "target-evidence",
      title: "Target evidence item",
      description: "Evidence text linked to the target source.",
      primary_observation: "The text names the promise and its stated addressees.",
      scholarly_interpretation: "The promise is interpreted within its literary setting, while later application remains debated.",
      passage_relevance: "This supports a careful reading of Genesis 12 without treating the promise as an unrestricted modern political claim.",
      confidence_rationale: "The wording is explicit; the scope of later application is disputed.",
      source_ids: ["target-source"],
      claim_ids: [],
    }],
    claims: [{
      id: "g12-call-leave-household",
      claim: "Abram's call requires a real departure from household and land.",
      rationale: "The command and journey are explicit; the exact social cost is inferred from the narrated departure.",
      passage_relevance: "This frames the promise as a call with cost, without turning it into a universal migration rule.",
      confidence: "high",
      confidence_rationale: "The departure is explicit, while the wider social implications are interpretive.",
      certainty: "textually_explicit",
      dispute_status: "minor_scholarly_disagreement",
      source_ids: ["target-source"],
      scripture_references: [{reference: "Genesis 12:1-4", relationship: "direct"}],
    }],
  };
  const value = fixture({canonicalDetail: detail});

  await value.router.openCanonicalDetail(objectId);

  assert.deepEqual(value.records.apiRequests, [
    `/api/canonical/objects/${objectId}`,
  ]);
  const body = value.host.content;
  const text = renderedText(body);
  const sourceDisclosure = nodesWithin(body).find((item) =>
    item?.className?.split(/\s+/).includes("companion-canonical-sources"));
  const sourceRecord = nodesWithin(body).find((item) =>
    item?.className?.split(/\s+/).includes("companion-canonical-source"));
  const evidenceRecord = nodesWithin(body).find((item) =>
    item?.dataset?.evidenceId === "target-evidence");

  assert.equal(body.dataset.canonicalObjectId, objectId);
  assert.equal(body.children[0].textContent, "Genesis Abraham Call and Covenant Context");
  assert.match(text, /The selected Genesis 12 context record\./);
  assert.match(text, /Draft evidence — awaiting human review/);
  assert.equal(sourceDisclosure.tagName, "DETAILS");
  assert.match(renderedText(sourceDisclosure), /Sources and attribution · 1 record/);
  assert.equal(sourceRecord.dataset.sourceId, "target-source");
  assert.match(renderedText(sourceRecord), /Recorded author/);
  assert.match(renderedText(sourceRecord), /Recorded publisher/);
  assert.match(renderedText(sourceRecord), /2024/);
  assert.match(renderedText(sourceRecord), /Genesis 12:1–4/);
  assert.match(renderedText(sourceRecord), /Recorded source note\./);
  assert.match(renderedText(sourceRecord), /Recorded support links/);
  assert.match(renderedText(sourceRecord), /Target evidence item/);
  assert.equal(evidenceRecord.tagName, "DETAILS");
  assert.match(renderedText(evidenceRecord), /Understanding this observation/);
  assert.match(renderedText(evidenceRecord), /The text names the promise and its stated addressees/);
  assert.match(renderedText(evidenceRecord), /later application remains debated/);
  assert.match(renderedText(evidenceRecord), /careful reading of Genesis 12/);
  assert.match(renderedText(evidenceRecord), /scope of later application is disputed/);
  assert.match(renderedText(evidenceRecord), /Target source title/);
  const claimExplanation = nodesWithin(body).find((item) => item?.dataset?.claimId === "g12-call-leave-household");
  assert.equal(claimExplanation.tagName, "DETAILS");
  assert.match(renderedText(claimExplanation), /Understanding this observation/);
  assert.match(renderedText(claimExplanation), /exact social cost is inferred/);
  assert.match(renderedText(claimExplanation), /universal migration rule/);
  assert.match(renderedText(claimExplanation), /Genesis 12:1-4/);
  assert.match(renderedText(claimExplanation), /Target source title/);
  assert.doesNotMatch(text, /abraham-only-source/);
});

test("canonical detail safely reports missing source records and partial attribution", async () => {
  const noSources = fixture({canonicalDetail: {
    id: "ordinary-context",
    title: "Ordinary context",
    summary: "A non-draft CKL record.",
    content_status: "complete",
    review_status: "in_review",
    human_review_required: true,
    sources: [],
    evidence_items: [],
  }});
  await noSources.router.openCanonicalDetail("ordinary-context");
  assert.match(renderedText(noSources.host.content), /No source records are recorded/);
  assert.doesNotMatch(renderedText(noSources.host.content), /Draft evidence — awaiting human review/);

  const unavailable = fixture({canonicalDetail: {
    id: "unavailable-context",
    title: "Unavailable context",
    evidence_items: [],
  }});
  await unavailable.router.openCanonicalDetail("unavailable-context");
  assert.match(renderedText(unavailable.host.content), /Source details are unavailable/);

  const partial = fixture({canonicalDetail: {
    id: "partial-context",
    title: "Partial context",
    sources: [{id: "only-an-id", supports: []}],
    evidence_items: [],
  }});
  await partial.router.openCanonicalDetail("partial-context");
  assert.match(renderedText(partial.host.content), /only-an-id/);
  assert.doesNotMatch(renderedText(partial.host.content), /approved/i);
});

test("canonical detail rejects a response for a different object ID", async () => {
  const value = fixture({canonicalDetail: {
    id: "abraham",
    title: "Abraham",
    sources: [{id: "abraham-only-source", title: "Unrelated source"}],
  }});

  await value.router.openCanonicalDetail("genesis-abraham-call-covenant-context");

  assert.doesNotMatch(renderedText(value.host.content), /Unrelated source/);
  assert.match(renderedText(value.host.content), /does not match the selected canonical record/i);
});

test("canonical detail failure leaves the selected passage intact and exposes an alert", async () => {
  const value = fixture({api: {
    async requestJson(url) {
      value.records.apiRequests = [...(value.records.apiRequests || []), url];
      throw new Error("canonical object not found");
    },
  }});

  await value.router.openCanonicalDetail("not-a-real-ckl-object");

  const alert = nodesWithin(value.host.content).find((item) => item?.attributes?.role === "alert");
  assert.ok(alert);
  assert.match(renderedText(alert), /canonical object not found/);
  assert.equal(value.getSelection().reference, "Jonah 1:17");
});

test("a delayed canonical detail response cannot replace a newer exact selection", async () => {
  const targetId = "genesis-abraham-call-covenant-context";
  let resolveTarget;
  const value = fixture({api: {
    requestJson(url) {
      value.records.apiRequests = [...(value.records.apiRequests || []), url];
      if (url.endsWith(targetId)) {
        return new Promise((resolve) => { resolveTarget = resolve; });
      }
      return Promise.resolve({
        id: "shechem",
        title: "Shechem",
        summary: "Newer selected object.",
        sources: [],
        evidence_items: [],
      });
    },
  }});

  const delayed = value.router.openCanonicalDetail(targetId);
  await Promise.resolve();
  await value.router.openCanonicalDetail("shechem");
  resolveTarget({
    id: targetId,
    title: "Genesis Abraham Call and Covenant Context",
    sources: [{id: "stale-source", title: "Stale target source"}],
    evidence_items: [],
  });
  await delayed;

  assert.equal(value.host.content.dataset.canonicalObjectId, "shechem");
  assert.doesNotMatch(renderedText(value.host.content), /Stale target source/);
  assert.equal(value.getSelection().reference, "Jonah 1:17");
});

test("partial, mismatched, and disabled route handoffs leave no trail or reader visible error", async () => {
  for (const overrides of [
    {related_passages: {state: "available", query_status: "partial", authored_relationships: [], evidence_backed_bridges: [route]}},
    {passage: {reference: "Jonah 2:1"}},
    {related_passages: {state: "unavailable", query_status: "failed", authored_relationships: [], evidence_backed_bridges: []}},
  ]) {
    const value = fixture({projectionOverrides: overrides});
    assert.equal(await value.router.open("narrative_explorer", {routeHandoff: handoff()}), false);
    assert.equal(value.records.handoffs.length, 0);
    assert.equal(value.records.trailChanges.length, 0);
    assert.equal(value.host.hidden, true);
  }
  const disabled = fixture({enabled: false});
  assert.equal(await disabled.router.open("narrative_explorer", {routeHandoff: handoff()}), false);
  assert.equal(disabled.records.sessions.length, 0);
  assert.equal(disabled.records.trailChanges.length, 0);
});

test("a chapter change cancels an in-flight route handoff and prevents a stale trail", async () => {
  let resolveProjection;
  const value = fixture({loadProjection: () => new Promise((resolve) => { resolveProjection = resolve; })});
  const pending = value.router.open("narrative_explorer", {routeHandoff: handoff()});
  await Promise.resolve();
  value.setSelection({book: "Jonah", chapter: 2, reference: "Jonah 2:1"});
  value.router.cancelPendingRouteHandoff();
  resolveProjection(projection());

  assert.equal(await pending, false);
  assert.equal(value.records.handoffs.length, 0);
  assert.equal(value.records.trailChanges.length, 0);
  assert.equal(value.router.getNarrativeTrail(), null);
});

test("a wrong CKL identity fails closed even when the route ID exists", async () => {
  const value = fixture();
  assert.equal(await value.router.open("narrative_explorer", {
    routeHandoff: handoff({identity: {object_id: "matthew", record_kind: "claim", record_id: "jonah-three-days"}}),
  }), false);
  assert.equal(value.records.handoffs.length, 0);
  assert.equal(value.records.trailChanges.length, 0);
});

test("router-driven destination selection preserves the existing origin trail", async () => {
  const origin = {
    book: "Jonah",
    chapter: 1,
    startVerse: 17,
    endVerse: 17,
    selectedVerses: [17],
    reference: "Jonah 1:17",
  };
  const destination = {
    book: "Matthew",
    chapter: 12,
    startVerse: 40,
    endVerse: 40,
    selectedVerses: [40],
    reference: "Matthew 12:40",
  };
  const initialTrail = explorerCore.createTrail(origin);
  const followedTrail = explorerCore.followPassage(
    initialTrail,
    {reference: destination.reference, selection: destination},
    route,
  ).state;
  const value = fixture({
    loadProjection: () => Promise.resolve(projection({
      passage: {reference: "Matthew 12:40", book: "Matthew", chapter: 12, verse_start: 40, verse_end: 40},
    })),
  });

  assert.equal(await value.router.open("narrative_explorer", {trail: followedTrail}), true);
  assert.deepEqual(value.records.managedSelection, [true, true]);
  assert.equal(value.records.sessions.length, 1);
  assert.equal(value.router.getNarrativeTrail().originSelection.reference, "Jonah 1:17");
  assert.equal(value.router.getNarrativeTrail().nodes[value.router.getNarrativeTrail().activeIndex].reference, "Matthew 12:40");
});

test("history restoration follows its requested trail after a managed passage handoff", async () => {
  const category = {kind: "category", categoryId: "themes_biblical_connections"};
  const destination = {
    book: "Matthew",
    chapter: 12,
    startVerse: 40,
    endVerse: 40,
    selectedVerses: [40],
    reference: "Matthew 12:40",
  };
  const value = fixture({
    loadProjection: (selection) => Promise.resolve(projection({
      passage: {
        reference: selection.reference,
        book: selection.book,
        chapter: selection.chapter,
        verse_start: selection.startVerse,
        verse_end: selection.endVerse,
      },
    })),
  });

  assert.equal(await value.router.open("narrative_explorer", {view: category}), true);
  const originTrail = value.router.getNarrativeTrail();
  const controls = value.records.rendered.at(-1);
  await controls.onOpenPassage(destination, route, {
    dataset: {narrativeFocusId: `related-passage:${route.id}`},
  });
  assert.equal(value.getSelection().reference, "Matthew 12:40");

  assert.equal(await value.router.open("narrative_explorer", {trail: originTrail}), true);
  assert.equal(value.getSelection().reference, "Jonah 1:17");
  assert.equal(value.router.getNarrativeTrail().nodes[value.router.getNarrativeTrail().activeIndex].reference, "Jonah 1:17");
});

test("Narrative Explorer router restores a focused category from its view option without another projection", async () => {
  const value = fixture();
  const view = {kind: "category", categoryId: "themes_biblical_connections"};

  assert.equal(await value.router.open("narrative_explorer", {view}), true);

  assert.equal(value.router.getNarrativeView().kind, view.kind);
  assert.equal(value.router.getNarrativeView().categoryId, view.categoryId);
  assert.equal(value.records.rendered.at(-1).view.kind, view.kind);
  assert.equal(value.records.rendered.at(-1).view.categoryId, view.categoryId);
  assert.equal(value.records.sessions.length, 1);
});

test("category navigation reuses the passage projection and supports Back to topics", async () => {
  let historyBacks = 0;
  const value = fixture({backNarrativeView: () => { historyBacks += 1; return false; }});
  assert.equal(await value.router.open("narrative_explorer"), true);
  const initialSessions = value.records.sessions.length;
  const card = {dataset: {narrativeFocusId: "themes_biblical_connections"}};

  value.records.rendered.at(-1).onOpenCategory("themes_biblical_connections", card);

  assert.equal(value.router.getNarrativeView().categoryId, "themes_biblical_connections");
  assert.equal(value.records.rendered.at(-1).view.categoryId, "themes_biblical_connections");
  assert.equal(value.records.sessions.length, initialSessions);
  assert.equal(value.records.viewChanges[0][0].kind, "category");
  assert.equal(value.records.viewChanges[0][0].categoryId, "themes_biblical_connections");
  assert.equal(value.records.viewChanges[0][1].push, true);

  value.records.rendered.at(-1).onBackToOverview(card);

  assert.equal(historyBacks, 1);
  assert.equal(value.router.getNarrativeView().kind, "overview");
  assert.equal(value.records.rendered.at(-1).view.kind, "overview");
  assert.equal(value.records.sessions.length, initialSessions);
});

test("Return to Passage restores the origin selection and clears the focused category", async () => {
  const origin = {
    book: "Jonah", chapter: 1, startVerse: 17, endVerse: 17, selectedVerses: [17], reference: "Jonah 1:17",
  };
  const destination = {
    book: "Matthew", chapter: 12, startVerse: 40, endVerse: 40, selectedVerses: [40], reference: "Matthew 12:40",
  };
  const trail = explorerCore.followPassage(
    explorerCore.createTrail(origin),
    {reference: destination.reference, selection: destination},
    {
      provenance: "ckl_documented_claim",
      source_passage: "Jonah 1:17",
      destination_passage: "Matthew 12:40",
      relationship_category: "later_canonical_reception",
      direction: "source_to_receiving_text",
      explanation: "Matthew compares Jonah's narrated duration with the Son of Man's time in the earth.",
      uncertainty: "The idiom and chronology remain uncertain.",
    },
  ).state;
  const value = fixture({loadProjection: (selection) => Promise.resolve(projection({
    passage: {
      reference: selection.reference,
      book: selection.book,
      chapter: selection.chapter,
      verse_start: selection.startVerse,
      verse_end: selection.endVerse,
    },
  }))});
  value.setSelection(destination);
  assert.equal(await value.router.open("narrative_explorer", {
    trail,
    view: {kind: "category", categoryId: "themes_biblical_connections"},
  }), true);

  await value.records.rendered.at(-1).onReturnToOrigin();

  assert.equal(value.getSelection().reference, "Jonah 1:17");
  assert.equal(value.router.getNarrativeView().kind, "overview");
  assert.equal(value.records.rendered.at(-1).view.kind, "overview");
  assert.equal(value.records.sessions.at(-1).reference, "Jonah 1:17");
});

test("closing during verification discards the delayed route and history", async () => {
  let resolveProjection;
  const value = fixture({loadProjection: () => new Promise((resolve) => { resolveProjection = resolve; })});
  const pending = value.router.open("narrative_explorer", {routeHandoff: handoff()});
  await Promise.resolve();
  value.router.close();
  resolveProjection(projection());
  assert.equal(await pending, false);
  assert.equal(value.records.handoffs.length, 0);
  assert.equal(value.records.trailChanges.length, 0);
  assert.equal(value.heading.focused, false);
  assert.equal(value.router.getNarrativeTrail(), null);
});

test("a removed route at activation does not open or add history", async () => {
  const value = fixture({projectionOverrides: {related_passages: {
    state: "available", query_status: "complete", authored_relationships: [], evidence_backed_bridges: [],
  }}});
  assert.equal(await value.router.open("narrative_explorer", {routeHandoff: handoff()}), false);
  assert.equal(value.records.handoffs.length, 0);
  assert.equal(value.records.trailChanges.length, 0);
  assert.equal(value.heading.focused, false);
});

test("a second rapid activation wins when the first response arrives last", async () => {
  const pending = [];
  const secondRoute = {...route, id: "second-route"};
  const value = fixture({loadProjection: () => new Promise((resolve) => pending.push(resolve))});
  const first = value.router.open("narrative_explorer", {routeHandoff: handoff()});
  await Promise.resolve();
  const second = value.router.open("narrative_explorer", {routeHandoff: handoff({routeId: secondRoute.id})});
  await Promise.resolve();
  const both = projection({related_passages: {state: "available", query_status: "complete", authored_relationships: [], evidence_backed_bridges: [route, secondRoute]}});
  pending[1](both);
  assert.equal(await second, true);
  pending[0](both);
  assert.equal(await first, false);
  assert.equal(value.records.handoffs.length, 1);
  assert.equal(value.records.trailChanges.length, 1);
  assert.equal(value.records.rendered.at(-1).selectedRouteId, secondRoute.id);
});

test("Naked Bible detail uses the public endpoint unless local editorial preview is explicitly enabled and requested", async () => {
  const makeDetail = (editorialPreview = false) => ({
    id: "nbp-observation-1",
    original_explanation: "A qualified observation.",
    speaker: "Michael Heiser",
    source_locator: "Official transcript, pp. 3–4",
    official_source_url: "https://nakedbiblepodcast.com/episode/",
    episode: {episode_number: 42, publication_date: "2019-01-01", title: "Episode 42"},
    editorial_preview: editorialPreview,
    verification_status: {label: "Draft · verification pending", open_tasks: []},
    interpretive_qualifications: ["The identification remains uncertain."],
    competing_interpretations: ["Another interpretation is possible."],
    scripture_relationships: [{reference: "Genesis 6:1–4", relationship_type: "possible_association"}],
  });
  for (const scenario of [
    {enabled: false, source: "editorial_preview", expected: "/api/research/naked-bible/observations/nbp-observation-1"},
    {enabled: true, source: "", expected: "/api/research/naked-bible/observations/nbp-observation-1"},
    {enabled: true, source: "editorial_preview", expected: "/api/research/naked-bible/editorial-preview/observations/nbp-observation-1"},
  ]) {
    const calls = [];
    const value = fixture({
      editorialPreviewEnabled: scenario.enabled,
      api: {async requestJson(url) {
        calls.push(url);
        return makeDetail(scenario.source === "editorial_preview" && scenario.enabled);
      }},
    });
    await value.router.open("naked_bible", {detailId: "nbp-observation-1", detailSource: scenario.source});
    assert.deepEqual(calls, [scenario.expected]);
    assert.match(renderedText(value.host.content), /Episode 42 · 2019-01-01/);
    assert.match(renderedText(value.host.content), /Official transcript, pp\. 3–4/);
    assert.match(renderedText(value.host.content), /Another interpretation is possible/);
  }
});

test("Naked Bible public beta detail shows beta status, disclosure, and preserved interpretations", async () => {
  const value = fixture({
    api: {async requestJson() {
      return {
        id: "nb-beta", publication_status: "public_beta", content_status: "public_beta", review_status: "draft",
        beta_disclosure: "Public beta research: AI-assisted observation drafted from the episode and not formally reviewed scholarship.",
        original_explanation: "A qualified public beta explanation.", speaker: "Dr. Michael Heiser",
        source_locator: "Official transcript, pp. 3–4",
        official_source_url: "https://nakedbiblepodcast.com/episode/",
        episode: {episode_number: 249, publication_date: "2020-01-01", title: "Episode 249"},
        verification_status: {label: "Public beta · AI-assisted · not formally reviewed scholarship", open_tasks: []},
        interpretive_qualifications: ["The identification remains uncertain."],
        competing_interpretations: ["Another interpretation is possible."],
        scripture_relationships: [{reference: "Psalms 82", relationship_type: "primary_passage"}],
      };
    }},
  });
  await value.router.open("naked_bible", {detailId: "nb-beta", detailSource: "public"});
  const text = renderedText(value.host.content);
  assert.match(text, /Public beta research · AI-assisted · not formally reviewed scholarship/);
  assert.match(text, /Public beta disclosure/);
  assert.match(text, /Public beta · AI-assisted · not formally reviewed scholarship/);
  assert.match(text, /A qualified public beta explanation\./);
  assert.match(text, /Competing interpretation/);
  assert.match(text, /Another interpretation is possible\./);
  assert.match(text, /The identification remains uncertain\./);
  assert.match(text, /Open official episode/);
});


test("Narrative Explorer Naked Bible category items open the public observation detail", async () => {
  const item = {
    id: "naked_bible:nbp109-draft-01",
    domain: "naked_bible",
    record_kind: "research_observation",
    title: "Naked Bible 109: John 10, gods or Men?",
    section_ids: ["divine_council_cosmic_geography"],
    navigation: {
      kind: "naked_bible_observation",
      target_id: "nbp109-draft-01",
      href: "/api/research/naked-bible/observations/nbp109-draft-01",
    },
  };
  const calls = [];
  const value = fixture({
    projectionOverrides: {
      passage: {reference: "John 10", book: "John", chapter: 10, verse_start: null, verse_end: null},
      items: [item],
      sections: [{id: "divine_council_cosmic_geography", state: "available", item_ids: [item.id], source_domains: ["naked_bible_podcast"], description: "Available."}],
    },
    api: {async requestJson(url) {
      calls.push(url);
      return {
        id: "nbp109-draft-01", publication_status: "public_beta", content_status: "public_beta", review_status: "draft",
        beta_disclosure: "Public beta research: AI-assisted observation drafted from the episode and not formally reviewed scholarship.",
        original_explanation: "A qualified public beta explanation.", speaker: "Dr. Michael S. Heiser",
        source_locator: "Official transcript, pp. 4–8",
        official_source_url: "https://nakedbiblepodcast.com/podcast/naked-bible-109-john-10-gods-or-men/",
        episode: {episode_number: 109, title: "Naked Bible 109"},
        verification_status: {label: "Public beta · AI-assisted · not formally reviewed scholarship", open_tasks: []},
        interpretive_qualifications: ["This reading contests another interpretation."],
      };
    }},
  });
  value.setSelection({book: "John", chapter: 10, startVerse: null, endVerse: null, reference: "John 10", selectedVerses: []});
  assert.equal(await value.router.open("narrative_explorer"), true);
  const renderOptions = value.records.rendered.at(-1);
  assert.equal(typeof renderOptions.onNavigate, "function");
  assert.equal(await renderOptions.onNavigate(item, {type: "open"}), true);
  assert.deepEqual(calls, ["/api/research/naked-bible/observations/nbp109-draft-01"]);
  assert.match(renderedText(value.host.content), /Public beta research/);
  assert.match(renderedText(value.host.content), /A qualified public beta explanation/);
});

test("unified research details reuse source detail routes and focus geography records", async () => {
  let libraryOptions;
  const value = fixture({unifiedResearchLibrary: {
    create(options) {
      libraryOptions = options;
      return {dispose() {}};
    },
  }});
  assert.equal(await value.router.open("browse_research", {researchState: {scope: "all"}}), true);

  libraryOptions.onOpenDetail({
    source_id: "biblical_geography",
    navigation: {kind: "map_route", target_id: "exodus-route"},
  });
  assert.deepEqual(JSON.parse(JSON.stringify(value.records.resourceOpens)), [["maps", {
    mode: "explore",
    mapFocus: {kind: "route", targetId: "exodus-route", acknowledgeFocus: true},
  }]]);

  libraryOptions.onOpenDetail({
    source_id: "naked_bible_podcast",
    draft_only: true,
    navigation: {target_id: "nbp-observation-1"},
  });
  assert.equal(value.records.resourceOpens.at(-1)[0], "naked_bible");
  assert.equal(value.records.resourceOpens.at(-1)[1].detailSource, "editorial_preview");
});


test("the complete local Naked Bible passage view retains every returned draft and groups only by recorded domain", async () => {
  const observations = Array.from({length: 7}, (_value, index) => ({
    id: `draft-${index + 1}`,
    preview_title: `Draft ${index + 1}`,
    preview_summary: `Summary ${index + 1}`,
    research_domain: index % 2 ? "textual_observation" : "historical_context",
    episode: {episode_number: index + 1},
    speaker: "Named speaker",
    source_locator: `Transcript, p. ${index + 1}`,
    applicable_passage_anchors: [{reference: "Genesis 6:1", relationship: "direct"}],
    interpretive_qualifications: ["A qualification remains visible."],
  }));
  const calls = [];
  const value = fixture({
    editorialPreviewEnabled: true,
    api: {async requestJson(url) { calls.push(url); return {observations}; }},
  });
  value.setSelection({book: "Genesis", chapter: 6, startVerse: 1, endVerse: 4,
    selectedVerses: [1, 4], reference: "Genesis 6:1, 4"});
  await value.router.open("naked_bible_preview");
  assert.equal(calls.length, 1);
  assert.match(calls[0], /selected_verses=1%2C4/);
  const buttons = nodesWithin(value.host.content).filter((node) => node.dataset?.companionDetailId);
  assert.equal(buttons.length, 7);
  assert.equal(new Set(buttons.map((button) => button.dataset.companionDetailId)).size, 7);
  assert.ok(buttons.every((button) => button.dataset.companionDetailSource === "editorial_preview"));
  assert.match(renderedText(value.host.content), /textual_observation/);
  assert.match(renderedText(value.host.content), /historical_context/);
  assert.match(renderedText(value.host.content), /A qualification remains visible/);
  assert.match(renderedText(value.host.content), /Transcript, p\. 7/);
});

test("opening a different resource cancels delayed verification", async () => {
  let resolveProjection;
  const value = fixture({loadProjection: () => new Promise((resolve) => { resolveProjection = resolve; })});
  const pending = value.router.open("narrative_explorer", {routeHandoff: handoff()});
  await Promise.resolve();
  const other = value.router.open("cross_references");
  resolveProjection(projection());
  assert.equal(await pending, false);
  assert.equal(await other, true);
  assert.equal(value.records.handoffs.length, 0);
  assert.equal(value.records.trailChanges.length, 0);
  assert.equal(value.heading.focused, false);
  assert.equal(value.router.getNarrativeTrail(), null);
});

test("passage archaeology uses recorded resolver relationships and explains each eligible record", async () => {
  const requests = [];
  const value = fixture({api: {async requestJson(url) {
    requests.push(url);
    return {reference: "John 9:7-11", archaeological_items: [
      {
        id: "pool-of-siloam",
        title: "Pool of Siloam",
        item_type: "pool",
        period: "Second Temple period",
        confidence: "likely",
        matched_scripture_links: [{id: "asl-siloam-pool-1", book: "John", chapter: 9,
          verse_start: 7, verse_end: 11, relationship_type: "direct_context",
          notes: "The pool appears directly in the passage."}],
        biblical_relevance: "The Gospel names the pool as the destination.",
        source: {id: "seed", label: "Reviewed local archaeology record", url: "https://example.org/pool", license: "CC BY 4.0"},
        evidence_sources: [{label: "Excavation report", url: "https://example.org/report", license: "Open access"}],
        interpretive_caution: "The pool has multiple phases; the archaeology does not establish the miracle account.",
      },
      {
        id: "jeremiah-generic-match",
        title: "Unrelated City Artifact",
        matched_scripture_links: [],
      },
    ], related_context_items: [{
      id: "corinth-excavations",
      title: "Corinth Excavations",
      item_type: "excavation",
      period: "NT / Roman period",
      confidence: "secure",
      evidence_scope: "related_context",
      matched_scripture_links: [],
      context_basis: ["Shares the period NT / Roman period with a linked record"],
      relationship_label: "Related historical and cultural context",
      relationship_definition: "The record is not linked to this passage. It shares a site or period with a linked record.",
      biblical_relevance: "Corinth is a city in the Roman province of Achaia.",
    }]};
  }}});
  value.setSelection({book: "John", chapter: 9, startVerse: 7, endVerse: 11,
    hasPassageSelection: true, reference: "John 9:7-11"});

  assert.equal(await value.router.open("archaeology"), true);

  assert.match(requests[0], /^\/api\/archaeology\/for-passage\?/);
  assert.match(requests[0], /book=John/);
  assert.match(requests[0], /chapter=9/);
  assert.match(requests[0], /verse_start=7/);
  assert.match(requests[0], /verse_end=11/);
  assert.doesNotMatch(requests[0], /^\/api\/archaeology\?/);
  assert.match(renderedText(value.host.content), /Archaeology for this Passage/);
  assert.match(renderedText(value.host.content), /Recorded Scripture relationship/);
  assert.match(renderedText(value.host.content), /John 9:7-11 · Direct passage context/);
  assert.match(renderedText(value.host.content), /The record identifies the place, object, or setting named in the passage\./);
  assert.match(renderedText(value.host.content), /The Gospel names the pool as the destination/);
  assert.match(renderedText(value.host.content), /Reviewed local archaeology record/);
  assert.match(renderedText(value.host.content), /CC BY 4\.0/);
  assert.match(renderedText(value.host.content), /Excavation report · https:\/\/example\.org\/report/);
  assert.match(renderedText(value.host.content), /does not establish the miracle account/);
  assert.doesNotMatch(renderedText(value.host.content), /Unrelated City Artifact/);
  const cards = nodesWithin(value.host.content).filter((node) => node.dataset?.archaeologyScope);
  assert.deepEqual(cards.map((node) => node.dataset.archaeologyScope), ["passage_linked", "related_context"]);
  assert.match(renderedText(value.host.content), /Related historical and cultural context/);
  assert.match(renderedText(value.host.content), /not linked to this passage/);
  assert.match(renderedText(value.host.content), /Shares the period NT \/ Roman period with a linked record/);
});

test("passage archaeology reports an empty state when resolver results lack a matching Scripture link", async () => {
  const value = fixture({api: {async requestJson() {
    return {reference: "Jeremiah 32", archaeological_items: [{
      id: "name-only-result", title: "Name Only Result", matched_scripture_links: [],
    }]};
  }}});
  value.setSelection({book: "Jeremiah", chapter: 32, hasPassageSelection: true, reference: "Jeremiah 32"});

  await value.router.open("archaeology");

  assert.match(renderedText(value.host.content), /No archaeology is linked to Jeremiah 32 in the recorded Scripture relationships/);
  assert.doesNotMatch(renderedText(value.host.content), /Name Only Result/);
});

test("passage archaeology distinguishes an empty catalog from a passage with no linked records", async () => {
  const value = fixture({api: {async requestJson() {
    return {reference: "John 9:7-11", archaeological_items: [], related_context_items: [],
      empty_state: true, empty_reason: "catalog_empty",
      context_empty_state: true, context_empty_reason: "catalog_empty"};
  }}});
  value.setSelection({book: "John", chapter: 9, startVerse: 7, endVerse: 11,
    hasPassageSelection: true, reference: "John 9:7-11"});

  await value.router.open("archaeology");

  assert.match(renderedText(value.host.content), /No reviewed archaeology records are available in the local database\./);
  assert.doesNotMatch(renderedText(value.host.content), /No archaeology is linked to John 9:7-11/);
  assert.equal(nodesWithin(value.host.content)
    .filter((node) => node.dataset?.archaeologyContextEmpty === "catalog_empty").length, 1);
});

test("passage archaeology shows a retrieval error instead of empty or stale results", async () => {
  const value = fixture({api: {async requestJson() {
    throw new Error("Network unavailable");
  }}});
  value.setSelection({book: "John", chapter: 9, startVerse: 7, endVerse: 11,
    hasPassageSelection: true, reference: "John 9:7-11"});

  await value.router.open("archaeology");

  assert.match(renderedText(value.host.content), /Resource unavailable/);
  assert.match(renderedText(value.host.content), /Network unavailable/);
  assert.doesNotMatch(renderedText(value.host.content), /No archaeology is linked|Related historical and cultural context/);
});

test("archaeology detail shows recorded provenance and explicit missing-link notes", async () => {
  const value = fixture({api: {async requestJson(url) {
    assert.equal(url, "/api/archaeology/items/pool-of-siloam");
    return {
      id: "pool-of-siloam",
      name: "Pool of Siloam",
      item_type: "pool",
      period: "Second Temple period",
      confidence: "likely",
      evidence_details: {
        description: "A rock-cut pool outside the city wall.",
        evidence_summary: "Steps and pools show a public water site.",
        current_location: "City of David, Jerusalem",
        dating_basis: "Coins and pottery under the steps.",
        dispute_status: "not_disputed",
        scholarly_context: "Excavators debate the pool phases.",
        external_references: [{
          label: "Excavation report", url: "https://example.org/report",
          license: "CC BY 4.0", record_id: "report-1",
        }],
      },
      scripture_links: [],
      source: {id: "seed", label: "Reviewed local archaeology record", url: "", license: "CC BY 4.0"},
    };
  }}});

  await value.router.openArchaeologyDetail("pool-of-siloam");

  const text = renderedText(value.host.content);
  assert.match(text, /Current location/);
  assert.match(text, /City of David, Jerusalem/);
  assert.match(text, /Dispute status/);
  assert.match(text, /Not disputed/);
  assert.match(text, /No Scripture relationship is recorded for this record\./);
  assert.match(text, /No external source URL is recorded for this record\./);
  assert.match(text, /External evidence sources/);
  assert.match(text, /Excavation report/);
  assert.doesNotMatch(text, /Why it matters for this passage/);
  const sourceLink = nodesWithin(value.host.content).find((node) => node.textContent === "Excavation report");
  assert.equal(sourceLink.href, "https://example.org/report");
  assert.equal(sourceLink.target, "_blank");
  assert.equal(sourceLink.rel, "noopener noreferrer");
});

test("full archaeology browsing stays on the general catalog and offers passage navigation", async () => {
  const requests = [];
  const value = fixture({api: {async requestJson(url) {
    requests.push(url);
    return {results: [{id: "catalog-record", title: "Catalog Record", item_type: "inscription"}], count: 1, total_count: 75};
  }}});
  value.setSelection({book: "John", chapter: 9, startVerse: 7, endVerse: 11,
    hasPassageSelection: true, reference: "John 9:7-11"});

  await value.router.open("archaeology", {mode: "explore"});

  assert.match(requests[0], /^\/api\/archaeology\?limit=12&include_media=false$/);
  assert.match(renderedText(value.host.content), /Archaeology & Ancient History/);
  assert.match(renderedText(value.host.content), /75 records available in the full catalog\./);
  assert.match(renderedText(value.host.content), /Catalog Record/);
  assert.doesNotMatch(renderedText(value.host.content), /No archaeology is linked/);
  const passageButton = nodesWithin(value.host.content).find((node) => node.textContent === "Archaeology for this Passage");
  passageButton.click();
  assert.match(requests[1], /^\/api\/archaeology\/for-passage\?/);
});

test("full-library navigation asks for a passage before enabling passage-specific archaeology", async () => {
  const value = fixture({api: {async requestJson() { return {results: [], count: 0}; }}});
  value.setSelection({book: "John", chapter: 9, hasPassageSelection: false, reference: "John 9"});

  await value.router.open("archaeology", {mode: "explore"});

  const passageButton = nodesWithin(value.host.content).find((node) => node.textContent === "Archaeology for this Passage");
  assert.equal(passageButton.disabled, true);
  assert.match(renderedText(value.host.content), /Select a Bible passage/);
});

test("archaeology cards show source type, explicit unknown license, and reference scope", async () => {
  const value = fixture({api: {async requestJson() {
    return {reference: "2 Kings 20:20", archaeological_items: [{
      id: "siloam-inscription",
      title: "Siloam Inscription",
      matched_scripture_links: [{id: "asl-siloam-1", book: "2 Kings", chapter: 20,
        verse_start: 20, verse_end: 20, relationship_type: "direct_context", notes: "Tunnel context."}],
      biblical_relevance: "Water-system context.",
      source: {id: "louvre", label: "Louvre plaster cast", url: "https://collections.louvre.fr/en/ark:/53355/cl010137796",
        source_type: "Museum catalog", license: "Not recorded"},
      evidence_sources: [{label: "Israel Museum: The Siloam inscription (replica)",
        url: "https://www.imj.org.il/en/collections/372810-0", source_type: "Museum catalog",
        license: "Not recorded", scope: "Catalogue record for an Israel Museum replica."}],
    }]};
  }}});
  value.setSelection({book: "2 Kings", chapter: 20, startVerse: 20, endVerse: 20,
    hasPassageSelection: true, reference: "2 Kings 20:20"});

  await value.router.open("archaeology");

  const text = renderedText(value.host.content);
  assert.match(text, /Louvre plaster cast · Museum catalog · License: Not recorded/);
  assert.match(text, /Israel Museum: The Siloam inscription \(replica\) · Museum catalog · https:\/\/www\.imj\.org\.il\/en\/collections\/372810-0 · License: Not recorded · Catalogue record for an Israel Museum replica\./);
});
