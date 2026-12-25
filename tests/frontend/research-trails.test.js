const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const readerSource = fs.readFileSync(path.resolve(__dirname, "../../bhf_web/static/research-trail-reader.js"), "utf8");
const librarySource = fs.readFileSync(path.resolve(__dirname, "../../bhf_web/static/unified-research-library.js"), "utf8");
const companionSource = fs.readFileSync(path.resolve(__dirname, "../../bhf_web/static/study-companion.js"), "utf8");
const routerSource = fs.readFileSync(path.resolve(__dirname, "../../bhf_web/static/resource-router.js"), "utf8");
const historySource = fs.readFileSync(path.resolve(__dirname, "../../bhf_web/static/companion-history.js"), "utf8");
const serviceWorkerSource = fs.readFileSync(path.resolve(__dirname, "../../bhf_web/static/sw.js"), "utf8");
const templateSource = fs.readFileSync(path.resolve(__dirname, "../../bhf_web/templates/index.html"), "utf8");

class FakeNode {
  constructor(tagName) {
    this.tagName = String(tagName || "div").toUpperCase();
    this.children = [];
    this.attributes = {};
    this.dataset = {};
    this.listeners = {};
    this.className = "";
    this.hidden = false;
    this.disabled = false;
    this._text = "";
    this.parentNode = null;
    const classes = new Set();
    this.classList = {
      add: (...values) => values.filter(Boolean).forEach((value) => classes.add(value)),
      remove: (...values) => values.filter(Boolean).forEach((value) => classes.delete(value)),
      contains: (value) => classes.has(value),
    };
  }
  get textContent() {
    return this._text + this.children.map((child) => typeof child === "string" ? child : child.textContent).join("");
  }
  set textContent(value) {
    this._text = String(value ?? "");
    this.children = [];
  }
  setAttribute(name, value) {
    this.attributes[name] = String(value);
  }
  removeAttribute(name) {
    delete this.attributes[name];
  }
  addEventListener(name, callback) {
    (this.listeners[name] ||= []).push(callback);
  }
  append(...nodes) {
    for (const node of nodes) {
      if (typeof node === "string") this.children.push(node);
      else if (node) {
        if (node.parentNode) node.parentNode.children = node.parentNode.children.filter((child) => child !== node);
        node.parentNode = this;
        this.children.push(node);
      }
    }
  }
  replaceChildren(...nodes) {
    this.children.forEach((child) => { if (child && typeof child === "object") child.parentNode = null; });
    this._text = "";
    this.children = [];
    this.append(...nodes);
  }
  contains(node) {
    if (node === this) return true;
    return this.children.some((child) => child && typeof child === "object" && child.contains(node));
  }
  querySelector(selector) {
    const match = /^\[([^\]=]+)(?:="([^"]*)")?\]$/.exec(selector);
    if (!match) return null;
    const [, name, expected] = match;
    const visit = (node) => {
      for (const child of node.children) {
        if (!child || typeof child !== "object") continue;
        let value = child.attributes?.[name];
        if (value === undefined && name.startsWith("data-")) {
          const key = name.slice(5).replace(/-([a-z])/g, (_all, letter) => letter.toUpperCase());
          value = child.dataset?.[key];
        }
        if (value !== undefined && (expected === undefined || String(value) === expected)) return child;
        const nested = visit(child);
        if (nested) return nested;
      }
      return null;
    };
    return visit(this);
  }
  click() {
    (this.listeners.click || []).forEach((callback) => callback({currentTarget: this, target: this, preventDefault() {}}));
  }
  focus() {
    if (global.document) global.document.activeElement = this;
  }
}

function installDocument() {
  const document = {
    activeElement: null,
    createElement(tagName) { return new FakeNode(tagName); },
    createTextNode(text) { return {textContent: String(text), children: [], contains() { return false; }}; },
  };
  global.document = document;
  return document;
}

function deferredFetch() {
  const requests = [];
  const fetchImpl = (url, options = {}) => {
    const entry = {url: String(url), options, resolved: false};
    entry.promise = new Promise((resolve, reject) => { entry.resolve = resolve; entry.reject = reject; });
    requests.push(entry);
    return entry.promise;
  };
  return {requests, fetch: fetchImpl};
}

function respond(entry, payload, {ok = true, status = 200} = {}) {
  entry.resolved = true;
  entry.resolve({ok, status, async json() { return payload; }});
}

function nodeText(node) {
  return node?.textContent || "";
}

function findAll(node, predicate, found = []) {
  for (const child of node?.children || []) {
    if (!child || typeof child !== "object") continue;
    if (predicate(child)) found.push(child);
    findAll(child, predicate, found);
  }
  return found;
}

function trailDetail(overrides = {}) {
  return {
    trail_id: "trail-a",
    title: "Trail A title",
    description: "Trail A description.",
    status: "draft",
    review_status: "draft",
    connection_type: "interpretive_association",
    step_count: 3,
    available_step_count: 2,
    unavailable_step_count: 1,
    draft_only: true,
    preview: true,
    caveats: ["Recorded caveat."],
    deferred_steps: [{reference: "Psalm 82", reason: "Deferred reason."}],
    anchors: [{reference: "Psalm 82:1", observation_ids: ["obs-1"]}],
    steps: [
      {order: 1, observation_id: "obs-1", observation_title: "First observation", linking_rationale: "First rationale.", relationship_type: "direct", step_status: "available"},
      {order: 2, observation_id: "obs-2", observation_title: "Second observation", linking_rationale: "Second rationale.", relationship_type: "interpretive_association", step_status: "available"},
      {order: 3, observation_id: "obs-3", observation_title: "obs-3", linking_rationale: "Third rationale.", relationship_type: "thematic", step_status: "unavailable", unavailable_reason: "source_observation_unavailable"},
    ],
    ...overrides,
  };
}

function observation(id) {
  return {
    id,
    original_explanation: `Explanation for ${id}.`,
    speaker: "Dr. Michael Heiser",
    source_locator: "Official transcript, p. 2",
    evidence_classification: "original_language_observation",
    episode: {episode_number: 331, title: "Episode title", episode_url: "https://example.test/episode/", transcript_url: "https://example.test/transcript/"},
    scripture_relationships: [{reference: "Psalm 82:1", relationship_type: "direct"}],
    interpretive_qualifications: ["A recorded qualification."],
    competing_interpretations: ["A recorded competing interpretation."],
    comparative_literature: [{work: "1 Enoch 1:9", relationship: "comparison"}],
    verification_status: {label: "Draft", open_tasks: [{task: "Verify citation."}], open_task_count: 1},
  };
}

function stepPayload(order, overrides = {}) {
  return {
    trail_id: "trail-a",
    trail_title: "Trail A title",
    trail_status: "draft",
    step_count: 3,
    step: {
      order,
      observation_id: order === 3 ? "obs-3" : `obs-${order}`,
      linking_rationale: `Rationale for step ${order}.`,
      relationship_type: "direct",
      step_status: order === 3 ? "unavailable" : "available",
      ...(order === 3 ? {unavailable_reason: "source_observation_unavailable"} : {observation: observation(`obs-${order}`)}),
      ...overrides,
    },
  };
}

async function flush() {
  await Promise.resolve();
  await Promise.resolve();
  await new Promise((resolve) => setImmediate(resolve));
}

test("research trail reader loads detail and step, supports direct selection, and keeps step position", async () => {
  const document = installDocument();
  const requests = deferredFetch();
  global.fetch = requests.fetch;
  const reader = require("../../bhf_web/static/research-trail-reader.js");
  const states = [];
  const opened = [];
  const host = document.createElement("div");
  const session = reader.create({
    host,
    state: {trailId: "trail-a", stepOrder: 1, preview: true, originSelection: {book: "Psalm", chapter: 82, startVerse: 1, endVerse: 1, selectedVerses: [1], reference: "Psalm 82:1"}, originReader: {tabId: "tab-1", verse: 1, verseOffset: 0.4}},
    onStateChange: (state, behavior) => states.push({state, behavior}),
    onOpenScripture: async (reference) => { opened.push(reference); return {ok: true, reference}; },
    onReturnToOriginalPassage: async () => true,
    onReturnToResearch: () => {},
    renderObservationDetail: (body, detail) => {
      const text = document.createElement("p");
      text.textContent = `${detail.speaker} · ${detail.source_locator} · ${detail.evidence_classification} · ${detail.original_explanation}`;
      body.append(text);
    },
  });

  assert.equal(requests.requests.length, 1);
  assert.equal(requests.requests[0].url, "/api/research/trails/trail-a?preview=true");
  assert.equal(requests.requests[0].options.cache, "no-store");
  respond(requests.requests[0], trailDetail());
  await flush();
  assert.equal(requests.requests.length, 2);
  assert.equal(requests.requests[1].url, "/api/research/trails/trail-a/steps/1?preview=true");
  respond(requests.requests[1], stepPayload(1));
  await flush();

  const section = host.children[0];
  assert.match(nodeText(section), /Trail A title/);
  assert.match(nodeText(section), /research pathway, not a prescribed theological conclusion/);
  assert.match(nodeText(section), /1 of 3/);
  assert.match(nodeText(section), /Rationale for step 1/);
  assert.match(nodeText(section), /Dr\. Michael Heiser · Official transcript, p\. 2 · original_language_observation · Explanation for obs-1/);
  assert.match(nodeText(section), /Interpretive caveats \(1\)/);
  assert.match(nodeText(section), /Deferred steps not linked in this trail/);
  assert.match(nodeText(section), /Draft · not publication eligible/);

  const overviewButtons = findAll(section, (node) => node.tagName === "BUTTON" && node.dataset?.trailStepOrder !== undefined);
  assert.deepEqual(overviewButtons.map((node) => node.dataset.trailStepOrder), ["1", "2"]);
  const unavailable = findAll(section, (node) => node.dataset?.trailStepUnavailable !== undefined);
  assert.equal(unavailable.length, 1);
  assert.match(unavailable[0].textContent, /3\. Unavailable source observation \(obs-3\)/);

  // Direct navigation to any available step.
  overviewButtons[1].click();
  await flush();
  assert.equal(requests.requests.length, 3);
  assert.equal(requests.requests[2].url, "/api/research/trails/trail-a/steps/2?preview=true");
  respond(requests.requests[2], stepPayload(2));
  await flush();
  assert.match(nodeText(section), /2 of 3/);
  assert.match(nodeText(section), /Rationale for step 2/);
  assert.equal(states.at(-1).state.stepOrder, 2);
  assert.equal(states.at(-1).behavior.push, true);

  // Next moves to the unavailable step and renders it explicitly.
  const next = findAll(section, (node) => node.dataset?.trailNext !== undefined)[0];
  assert.equal(next.disabled, false);
  next.click();
  await flush();
  assert.equal(requests.requests.length, 4);
  assert.equal(requests.requests[3].url, "/api/research/trails/trail-a/steps/3?preview=true");
  respond(requests.requests[3], stepPayload(3));
  await flush();
  assert.match(nodeText(section), /3 of 3/);
  assert.match(nodeText(section), /This step is unavailable/);
  assert.match(nodeText(section), /could not be resolved/);
  assert.match(nodeText(section), /Rationale for step 3/);
  assert.equal(findAll(section, (node) => node.dataset?.trailNext !== undefined)[0].disabled, true);

  // Previous returns to step 2; connected Scripture navigation preserves the step.
  const previous = findAll(section, (node) => node.dataset?.trailPrevious !== undefined)[0];
  previous.click();
  await flush();
  assert.equal(requests.requests.length, 5);
  assert.equal(requests.requests[4].url, "/api/research/trails/trail-a/steps/2?preview=true");
  respond(requests.requests[4], stepPayload(2));
  await flush();
  const scriptureButton = findAll(section, (node) => node.dataset?.trailOpenScripture !== undefined)[0];
  scriptureButton.click();
  await flush();
  assert.deepEqual(opened, ["Psalm 82:1"]);
  assert.equal(states.at(-1).state.connectedPassage, "Psalm 82:1");
  assert.equal(states.at(-1).state.stepOrder, 2);
  const connected = findAll(section, (node) => node.dataset?.trailConnected !== undefined)[0];
  assert.equal(connected.hidden, false);
  assert.match(connected.textContent, /The reader opened Psalm 82:1/);

  const returnTrail = findAll(connected, (node) => node.dataset?.trailReturn !== undefined)[0];
  returnTrail.click();
  await flush();
  assert.equal(states.at(-1).state.connectedPassage, "");
  assert.equal(states.at(-1).state.stepOrder, 2);
  assert.equal(connected.hidden, true);

  const returnOriginal = findAll(section, (node) => node.dataset?.trailReturnOriginal !== undefined)[0];
  returnOriginal.click();
  await flush();
  assert.equal(states.at(-1).state.stepOrder, 2);
  assert.match(findAll(section, (node) => node.dataset?.trailStatus !== undefined)[0].textContent, /Returned to Psalm 82:1/);

  session.dispose();
});

test("rapid trail step changes ignore stale asynchronous responses", async () => {
  const document = installDocument();
  const requests = deferredFetch();
  global.fetch = requests.fetch;
  const reader = require("../../bhf_web/static/research-trail-reader.js");
  const host = document.createElement("div");
  const session = reader.create({
    host,
    state: {trailId: "trail-a", stepOrder: 1, preview: true},
    renderObservationDetail: (body, detail) => { body.textContent = detail.original_explanation; },
  });
  respond(requests.requests[0], trailDetail());
  await flush();
  respond(requests.requests[1], stepPayload(1));
  await flush();
  const section = host.children[0];
  const overviewButtons = findAll(section, (node) => node.tagName === "BUTTON" && node.dataset?.trailStepOrder !== undefined);

  overviewButtons[1].click();
  await flush();
  const stepTwoRequest = requests.requests[2];
  overviewButtons[0].click();
  await flush();
  const stepOneRequest = requests.requests[3];

  // The older step-2 response arrives last; the reader must keep step 1.
  respond(stepOneRequest, stepPayload(1));
  await flush();
  assert.match(nodeText(section), /1 of 3/);
  assert.match(nodeText(section), /Explanation for obs-1/);
  respond(stepTwoRequest, stepPayload(2));
  await flush();
  assert.match(nodeText(section), /1 of 3/);
  assert.match(nodeText(section), /Explanation for obs-1/);
  assert.doesNotMatch(nodeText(section), /Explanation for obs-2/);
  session.dispose();
});

test("trail reader can return to original passage and to research trails", async () => {
  const document = installDocument();
  const requests = deferredFetch();
  global.fetch = requests.fetch;
  const reader = require("../../bhf_web/static/research-trail-reader.js");
  const host = document.createElement("div");
  const returnedTo = [];
  const researchReturns = [];
  const session = reader.create({
    host,
    state: {trailId: "trail-a", stepOrder: 1, preview: true, originMode: "explore", returnResearchState: {scope: "trails", preview: true}},
    onReturnToOriginalPassage: async (state) => { returnedTo.push(state); return true; },
    onReturnToResearch: (state) => researchReturns.push(state),
    renderObservationDetail: (body, detail) => { body.textContent = detail.original_explanation; },
  });
  respond(requests.requests[0], trailDetail());
  await flush();
  respond(requests.requests[1], stepPayload(1));
  await flush();
  const section = host.children[0];
  const returnResearch = findAll(section, (node) => node.dataset?.trailReturnResearch !== undefined)[0];
  assert.ok(returnResearch);
  returnResearch.click();
  assert.equal(researchReturns.length, 1);
  assert.deepEqual(researchReturns[0].returnResearchState, {scope: "trails", preview: true});
  session.dispose();
});

test("unified research library lists trails with recorded metadata and opens a trail", async () => {
  const document = installDocument();
  const requests = deferredFetch();
  global.fetch = requests.fetch;
  const library = require("../../bhf_web/static/unified-research-library.js");
  const states = [];
  const opened = [];
  const host = document.createElement("div");
  const session = library.create({
    host,
    state: {scope: "trails", preview: true},
    editorialPreviewEnabled: true,
    trailsAvailable: true,
    onStateChange: (state, behavior) => states.push({state, behavior}),
    onOpenTrail: (trail, behavior) => opened.push({trail, behavior}),
  });
  assert.equal(requests.requests.length, 1);
  assert.equal(requests.requests[0].url, "/api/research/trails?limit=50&preview=true");
  respond(requests.requests[0], {
    available: true,
    total: 2,
    returned_count: 2,
    has_more: false,
    trails: [
      {
        trail_id: "trail-a", title: "Trail A title", description: "Trail A description.",
        status: "draft", review_status: "draft", draft_only: true,
        connection_type: "interpretive_association", scripture_references: ["Psalm 82:1", "John 10:34"],
        step_count: 3, available_step_count: 2, unavailable_step_count: 1,
      },
      {
        trail_id: "trail-b", title: "Trail B title", description: "Trail B description.",
        status: "draft", review_status: "draft", draft_only: true,
        connection_type: "thematic", scripture_references: ["Genesis 6:1-4"],
        step_count: 1, available_step_count: 1, unavailable_step_count: 0,
      },
    ],
  });
  await flush();
  const text = nodeText(host.children[0]);
  assert.match(text, /Research Trails/);
  assert.match(text, /2 matching research trails/);
  assert.match(text, /Trail A title/);
  assert.match(text, /Trail A description/);
  assert.match(text, /Psalm 82:1; John 10:34/);
  assert.match(text, /2 of 3 ordered steps available · 1 unavailable/);
  assert.match(text, /Local draft · not publication eligible/);
  assert.match(text, /Local editorial preview: these research trails remain drafts/);

  const openButtons = findAll(host.children[0], (node) => node.textContent === "Open research trail");
  assert.equal(openButtons.length, 2);
  openButtons[0].click();
  assert.equal(opened.length, 1);
  assert.equal(opened[0].trail.trail_id, "trail-a");
  assert.deepEqual(opened[0].behavior, {preview: true});
  session.dispose();
});

test("public beta trail reader and library label beta status, disclosure, and partial trail availability", async () => {
  const document = installDocument();
  const requests = deferredFetch();
  global.fetch = requests.fetch;
  const reader = require("../../bhf_web/static/research-trail-reader.js");
  const host = document.createElement("div");
  const session = reader.create({
    host,
    state: {trailId: "trail-beta", stepOrder: 1, preview: false},
    renderObservationDetail: (body, detail) => {
      const text = document.createElement("p");
      text.textContent = `${detail.publication_status} · ${detail.beta_disclosure}`;
      body.append(text);
    },
  });
  assert.equal(requests.requests[0].url, "/api/research/trails/trail-beta");
  respond(requests.requests[0], trailDetail({
    trail_id: "trail-beta", status: "public_beta", review_status: "draft", draft_only: false, preview: false,
    beta_disclosure: "Public beta research trail: only eligible AI-assisted public beta observations are shown. Not formally reviewed scholarship.",
    available_step_count: 2, unavailable_step_count: 1,
    steps: [
      {order: 1, observation_id: "obs-beta", linking_rationale: "Reason.", relationship_type: "direct", step_status: "available"},
    ],
  }));
  await flush();
  assert.equal(requests.requests[1].url, "/api/research/trails/trail-beta/steps/1");
  const betaStep = stepPayload(1, {
    trail_status: "public_beta", step_count: 3,
    observation: {
      ...observation("obs-beta"),
      publication_status: "public_beta", review_status: "draft", content_status: "public_beta",
      beta_disclosure: "Public beta research: AI-assisted observation drafted from the episode and not formally reviewed scholarship.",
      scripture_relationships: [
        {reference: "Psalm 82:1", relationship_type: "primary_passage", association_status: "confirmed", review_label: "Confirmed in transcript (automated check) · not formally reviewed"},
        {reference: "Genesis 3", relationship_type: "comparative_context", association_status: "proposed", review_label: "Proposed or interpretive association · not formally reviewed"},
        {reference: "John 10:34", relationship_type: "explicit_cross_reference", association_status: "disputed", review_label: "Disputed association · not found in transcript · not formally reviewed"},
      ],
    },
  });
  betaStep.trail_id = "trail-beta";
  respond(requests.requests[1], betaStep);
  await flush();
  const section = host.children[0];
  assert.match(nodeText(section), /2 of 3 available in public beta/);
  assert.match(nodeText(section), /Public beta · AI-assisted · not formally reviewed scholarship/);
  assert.match(nodeText(section), /Public beta research trail: only eligible AI-assisted public beta observations are shown\./);
  assert.match(nodeText(section), /public_beta · Public beta research: AI-assisted observation drafted from the episode and not formally reviewed scholarship\./);
  assert.match(nodeText(section), /Confirmed in transcript \(automated check\) · not formally reviewed/);
  assert.match(nodeText(section), /Proposed or interpretive association · not formally reviewed/);
  assert.match(nodeText(section), /Disputed association · not found in transcript · not formally reviewed/);
  assert.doesNotMatch(nodeText(section), /Local editorial preview/);
  session.dispose?.();

  const requests2 = deferredFetch();
  global.fetch = requests2.fetch;
  const library = require("../../bhf_web/static/unified-research-library.js");
  const libraryHost = document.createElement("div");
  const librarySession = library.create({host: libraryHost, state: {scope: "trails", preview: false}, editorialPreviewEnabled: false, trailsAvailable: true});
  assert.equal(requests2.requests[0].url, "/api/research/trails?limit=50");
  respond(requests2.requests[0], {
    available: true, total: 1, returned_count: 1, has_more: false,
    trails: [{
      trail_id: "trail-beta", title: "Beta trail", description: "Beta trail description.",
      status: "public_beta", review_status: "draft", publication_status: "public_beta", draft_only: false,
      beta_disclosure: "Public beta research trail: only eligible AI-assisted public beta observations are shown. Not formally reviewed scholarship.",
      connection_type: "thematic", scripture_references: ["Psalm 82:1"],
      step_count: 3, available_step_count: 2, unavailable_step_count: 1,
    }],
  });
  await flush();
  const libraryText = nodeText(libraryHost.children[0]);
  assert.match(libraryText, /Community beta research trails · AI-assisted · not formally reviewed scholarship\./);
  assert.match(libraryText, /Public beta · AI-assisted · not formally reviewed scholarship/);
  assert.doesNotMatch(libraryText, /Public beta research trail: only eligible AI-assisted public beta observations are shown\./);
  assert.match(libraryText, /2 of 3 ordered steps available · 1 unavailable/);
  librarySession.dispose();
});


test("unified research library labels public beta records with qualifications and source links", async () => {
  const document = installDocument();
  const requests = deferredFetch();
  global.fetch = requests.fetch;
  const library = require("../../bhf_web/static/unified-research-library.js");
  const host = document.createElement("div");
  const session = library.create({host, state: {scope: "all"}, editorialPreviewEnabled: false, trailsAvailable: true});
  respond(requests.requests[0], {
    completeness: "complete", total_matching_records: 1, known_matching_records: 1,
    sources: [], facets: {subjects: [], sources: [], evidence_classifications: []},
    pagination: {limit: 20, returned_count: 1, has_more: false, next_cursor: null},
    research_trails: {available: true, count: 14, preview_only: false},
    results: [{
      id: "obs-beta", source_id: "naked_bible_podcast", source_label: "Naked Bible Podcast",
      title: "Episode title", summary: "Independently written explanation.", subject_labels: [],
      qualifications: ["A recorded qualification."],
      source_metadata: {competing_interpretations: ["A recorded competing interpretation."]},
      content_status: "public_beta", review_status: "draft", public_beta: true,
      beta_disclosure: "Public beta research: AI-assisted observation drafted from the episode and not formally reviewed scholarship.",
      sources: [{author: "Dr. Michael Heiser", title: "Episode", url: "https://nakedbiblepodcast.com/episode/", locator: "Transcript p. 2"}],
      references: [
        {reference: "Psalm 82:1", relationship: "primary_passage", association_status: "confirmed", review_label: "Confirmed in transcript (automated check) · not formally reviewed"},
        {reference: "John 10:34", relationship: "interpretive_association", association_status: "disputed", review_label: "Disputed association · not found in transcript · not formally reviewed"},
      ],
      navigation: {kind: "naked_bible_observation", target_id: "obs-beta"},
    }],
  });
  await flush();
  const text = nodeText(host.children[0]);
  assert.match(text, /Independently written explanation\./);
  assert.match(text, /AI-assisted public beta · not formally reviewed scholarship/);
  assert.doesNotMatch(text, /Public beta research: AI-assisted observation drafted from the episode and not formally reviewed scholarship\./);
  assert.doesNotMatch(text, /Transcript reuse permission is not verified/);
  assert.match(text, /Psalm 82:1 · primary passage · Confirmed in transcript \(automated check\) · not formally reviewed/);
  assert.match(text, /John 10:34 · interpretive association · Disputed association · not found in transcript · not formally reviewed/);
  assert.match(text, /Interpretive qualifications: A recorded qualification\./);
  assert.match(text, /Competing interpretations: A recorded competing interpretation\./);
  assert.match(text, /Open official source/);
  session.dispose();
});


test("unified research library distinguishes reviewed CKL scholarship from in-review and reviewed Naked Bible records", async () => {
  const document = installDocument();
  const requests = deferredFetch();
  global.fetch = requests.fetch;
  const library = require("../../bhf_web/static/unified-research-library.js");
  const host = document.createElement("div");
  const session = library.create({host, state: {scope: "all"}, editorialPreviewEnabled: false, trailsAvailable: true});
  respond(requests.requests[0], {
    completeness: "complete", total_matching_records: 3, known_matching_records: 3,
    sources: [], facets: {subjects: [], sources: [], evidence_classifications: []},
    pagination: {limit: 20, returned_count: 3, has_more: false, next_cursor: null},
    research_trails: {available: true, count: 14, preview_only: false},
    results: [
      {
        id: "ckl:genesis", source_id: "canonical_knowledge_library", source_label: "Canonical Knowledge Library",
        title: "Genesis", summary: "Reviewed CKL summary.", subject_labels: [],
        content_status: "complete", review_status: "approved",
        sources: [], references: [],
      },
      {
        id: "ckl:exodus", source_id: "canonical_knowledge_library", source_label: "Canonical Knowledge Library",
        title: "Exodus", summary: "CKL summary awaiting review.", subject_labels: [],
        content_status: "draft", review_status: "in_review",
        sources: [], references: [],
      },
      {
        id: "obs-reviewed", source_id: "naked_bible_podcast", source_label: "Naked Bible Podcast",
        title: "Reviewed observation", summary: "Reviewed Naked Bible summary.", subject_labels: [],
        content_status: "publication_eligible", review_status: "reviewed",
        sources: [], references: [],
      },
    ],
  });
  await flush();
  const text = nodeText(host.children[0]);
  assert.match(text, /Reviewed CKL scholarship/);
  assert.match(text, /CKL scholarship · in review/);
  assert.match(text, /Reviewed Naked Bible research/);
  session.dispose();
});


test("unified research library hides the trails navigation when unavailable and normalizes trail state", async () => {
  const library = require("../../bhf_web/static/unified-research-library.js");
  const normalized = library.normalizeState({scope: "trails", preview: true, reference: "Psalm 82:1"}, {book: "Psalm", chapter: 82});
  assert.equal(normalized.scope, "trails");
  assert.equal(normalized.preview, true);
  assert.equal(normalized.reference, "Psalm 82:1");
  assert.equal(normalized.book, "");
  assert.equal(normalized.chapter, null);

  const document = installDocument();
  const requests = deferredFetch();
  global.fetch = requests.fetch;
  const host = document.createElement("div");
  const session = library.create({
    host,
    state: {scope: "all"},
    editorialPreviewEnabled: false,
    trailsAvailable: false,
  });
  respond(requests.requests[0], {
    completeness: "complete", total_matching_records: 0, known_matching_records: 0,
    results: [], sources: [], facets: {subjects: [], sources: [], evidence_classifications: []},
    pagination: {limit: 20, returned_count: 0, has_more: false, next_cursor: null},
    research_trails: {available: false, count: 0, preview_only: false},
  });
  await flush();
  assert.doesNotMatch(nodeText(host.children[0]), /Research Trails/);
  session.dispose();
});

test("companion history preserves trail ID, step, preview, origin selection, reader position, and research state", () => {
  const pushes = [];
  global.window = {
    addEventListener() {},
    removeEventListener() {},
    location: {href: "http://example.test/"},
    history: {
      state: null,
      pushState(state) { this.state = state; pushes.push(state); },
      replaceState(state) { this.state = state; },
      back() {},
      forward() {},
    },
  };
  delete require.cache[require.resolve("../../bhf_web/static/companion-history.js")];
  require("../../bhf_web/static/companion-history.js");
  const history = window.BHFCompanionHistory.create({apply: async () => {}});
  const snapshot = {
    resource: "research_trail",
    mode: "passage",
    selection: {book: "Psalm", chapter: 82, startVerse: 1, endVerse: 1, selectedVerses: [1], translation: "ESV", reference: "Psalm 82:1"},
    reader: {tabId: "tab-1", verse: 1, verseOffset: 0.35},
    researchState: {scope: "trails", preview: true, query: "Psalm 82", reference: "Psalm 82:1"},
    trailReader: {
      trailId: "opus-trail-01-deuteronomy32-worldview",
      stepOrder: 3,
      preview: true,
      connectedPassage: "Psalms 82:1",
      originMode: "passage",
      originSelection: {book: "Psalm", chapter: 82, startVerse: 1, endVerse: 1, selectedVerses: [1], reference: "Psalm 82:1"},
      originReader: {tabId: "tab-1", verse: 1, verseOffset: 0.35},
      returnResearchState: {scope: "trails", preview: true, query: "Psalm 82"},
    },
  };
  assert.equal(history.push(snapshot), true);
  const current = history.current();
  assert.equal(current.resource, "research_trail");
  assert.equal(current.researchState.scope, "trails");
  assert.equal(current.trailReader.trailId, "opus-trail-01-deuteronomy32-worldview");
  assert.equal(current.trailReader.stepOrder, 3);
  assert.equal(current.trailReader.preview, true);
  assert.equal(current.trailReader.connectedPassage, "Psalms 82:1");
  assert.equal(current.trailReader.originSelection.reference, "Psalm 82:1");
  assert.deepEqual(current.trailReader.originReader, {tabId: "tab-1", verse: 1, verseOffset: 0.35});
  assert.equal(current.trailReader.returnResearchState.scope, "trails");
  assert.equal(current.reader.tabId, "tab-1");
  assert.equal(current.selection.translation, "ESV");

  const invalid = history.push({resource: "research_trail", trailReader: {stepOrder: 4}});
  assert.equal(invalid, true);
  assert.equal(history.current().trailReader, undefined);
});

test("companion and router wire the trail reader, history, passage return, and preview gating without a parallel navigation system", () => {
  assert.match(routerSource, /"research_trail"/);
  assert.match(routerSource, /function nakedBibleDetailBody\(detail, discoveryRelationship = null\)/);
  assert.match(routerSource, /renderObservationDetail: \(body, detail\) =>/);
  assert.match(routerSource, /onResearchTrailChange/);
  assert.match(routerSource, /openConnectedPassage/);
  assert.match(routerSource, /returnToOriginPassage/);
  assert.match(companionSource, /let currentTrailState = null;/);
  assert.match(companionSource, /onResearchTrailChange: \(state, behavior = \{\}\) =>/);
  assert.match(companionSource, /openConnectedPassage: async \(reference\) =>/);
  assert.match(companionSource, /returnToOriginPassage: async \(trailState\) =>/);
  assert.match(companionSource, /data-companion-trail-discovery/);
  assert.match(companionSource, /\/api\/research\/trails\?\$\{query\}/);
  assert.match(companionSource, /previewEnabled \? "preview" : "public"/);
  assert.match(companionSource, /trailReader: currentTrailState/);
  assert.match(companionSource, /trailReader: snapshot\.trailReader/);
  assert.match(historySource, /function normalizeTrailReader\(value\)/);
  assert.match(historySource, /"trails"/);
  assert.match(librarySource, /onOpenTrail\?\.\(trail, \{preview: state\.preview\}\)/);
  assert.match(serviceWorkerSource, /requestUrl\.pathname === "\/api\/research\/trails"/);
  assert.match(serviceWorkerSource, /requestUrl\.pathname\.startsWith\("\/api\/research\/trails\/"\)/);
  assert.match(serviceWorkerSource, /requestUrl\.pathname\.startsWith\("\/api\/research\/naked-bible\/observations\/"\)/);
  assert.match(serviceWorkerSource, /requestUrl\.pathname\.startsWith\("\/api\/research\/naked-bible\/collections\/"\)/);
  assert.match(serviceWorkerSource, /\/static\/research-trail-reader\.js\?v=20261224safari1/);
  assert.match(templateSource, /research-trail-reader\.js/);
  assert.match(templateSource, /runtime_config\.publicResearchTrailsAvailable or runtime_config\.editorialPreviewEnabled/);
  assert.match(templateSource, /data-companion-trail-discovery/);
  assert.match(companionSource, /requestSequence !== trailDiscoveryRequestSequence/);
  assert.match(companionSource, /previewEnabled \? "preview" : "public"/);
  assert.match(readerSource, /sequence !== detailSequence/);
  assert.match(readerSource, /sequence !== stepSequence/);
  assert.match(readerSource, /response\.status === 404/);
  assert.ok(readerSource.includes("A research trail is a research pathway, not a prescribed theological conclusion."));
});
