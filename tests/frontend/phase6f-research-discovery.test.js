const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const discoveries = require("../../bhf_web/static/companion-discoveries.js");


function anchor(overrides = {}) {
  return {
    reference: "John 10:34",
    relationship: "primary_passage",
    relationship_scope: "verse_specific",
    ...overrides,
  };
}


test("Phase 6F summary uncertainty drops generic review boilerplate and keeps substantive limits", () => {
  const betaOnly = {
    review_label: "Public beta · AI-assisted · not formally reviewed",
    beta_disclosure: "Public beta research: AI-assisted observation drafted from the episode and not formally reviewed scholarship. Transcript reuse permission is not verified. Interpretive qualifications, competing interpretations, and official source links are retained.",
    curation: {uncertainty: "Public beta · AI-assisted · not formally reviewed"},
  };
  assert.equal(
    discoveries.discoveryUncertaintyNotes(betaOnly, anchor({relationship: "primary_passage"})),
    "",
  );

  assert.equal(
    discoveries.discoveryUncertaintyNotes(
      {},
      anchor({relationship: "primary_passage"}),
      "The link to John 10:34 is proposed and disputed.",
    ),
    "The link to John 10:34 is proposed and disputed.",
  );
  assert.equal(
    discoveries.discoveryUncertaintyNotes(
      {curation: {uncertainty: "This reading is authored as a proposal."}},
      anchor({relationship: "interpretive_association"}),
    ),
    "This reading is authored as a proposal.",
  );
  assert.equal(
    discoveries.discoveryUncertaintyNotes(
      {dispute_status: "major_scholarly_disagreement"},
      anchor({relationship: "interpretive_association"}),
    ),
    "Scholars disagree on major points about this evidence.",
  );
  assert.equal(
    discoveries.discoveryUncertaintyNotes(
      {placeholder: true},
      anchor({relationship: "primary_passage"}),
    ),
    "This record is a placeholder because its archived content cannot responsibly be exposed pending editorial review.",
  );
  assert.match(
    discoveries.discoveryUncertaintyNotes(
      {caution: "Comparative context is not evidence for the passage."},
      anchor({relationship: "comparative_context"}),
    ),
    /Comparative context is not evidence for the passage\./,
  );
  assert.equal(
    discoveries.discoveryUncertaintyNotes({}, anchor({association_status: "disputed"})),
    "This Scripture relationship is disputed and not confirmed in the transcript.",
  );
  assert.equal(
    discoveries.discoveryUncertaintyNotes({}, anchor({association_status: "proposed"})),
    "This Scripture relationship is proposed and not confirmed.",
  );
});


test("Phase 6F scope labels and selection notes distinguish chapter, verse, and noncontiguous contexts", () => {
  assert.equal(
    discoveries.discoveryScopeLabel(anchor({reference: "John 10", relationship_scope: "full_chapter"})),
    "Chapter-wide relationship",
  );
  assert.equal(
    discoveries.discoveryScopeLabel(anchor({reference: "John 10-12", relationship_scope: "broader_range"})),
    "Broader contextual relationship",
  );
  assert.equal(
    discoveries.discoveryScopeLabel(anchor({reference: "John 10:22-39", relationship_scope: "partial_chapter"})),
    "Partial-chapter relationship",
  );
  assert.equal(discoveries.discoveryScopeLabel(anchor()), "Verse-specific relationship");

  assert.equal(
    discoveries.discoverySelectionScopeNote({book: "John", chapter: 10}),
    "Showing chapter-wide research for John 10. Select a verse to narrow results.",
  );
  assert.equal(
    discoveries.discoverySelectionScopeNote({book: "John", chapter: 10, selectedVerses: [34]}),
    "Prioritizing research linked to John 10:34.",
  );
  assert.equal(
    discoveries.discoverySelectionScopeNote({book: "John", chapter: 10, selectedVerses: [34, 35]}),
    "Prioritizing research linked to John 10:34-35.",
  );
  assert.equal(
    discoveries.discoverySelectionScopeNote({book: "John", chapter: 10, selectedVerses: [34, 11]}),
    "Showing research linked to selected verses 11, 34 in John 10.",
  );
});


test("Phase 6F ranking excludes anchors outside the selected verses and orders verse links first", () => {
  const policy = {
    tierFor(item) { return item.domain === "archaeology" ? "available_on_demand" : "withheld_from_reader_promotion"; },
    featuredDiscoveryForId() { return null; },
  };
  const record = (id, reference, scope) => ({
    id,
    domain: "archaeology",
    record_kind: "archaeology_item",
    title: id,
    summary: `Observation ${id}`,
    evidence_category: "inscription",
    caution: "The identification remains uncertain.",
    navigation: {kind: "archaeology_item", target_id: id},
    applicable_passage_anchors: [{reference, relationship: "historical_context", relationship_scope: scope}],
  });
  const records = [
    record("verse-11", "John 10:11", "verse_specific"),
    record("range-22-39", "John 10:22-39", "partial_chapter"),
    record("chapter-10", "John 10", "full_chapter"),
    record("verse-34", "John 10:34", "verse_specific"),
  ];
  assert.deepEqual(
    discoveries.rankPassageDiscoveries(records, {
      book: "John", chapter: 10, selectedVerses: [34], reference: "John 10:34",
    }, policy).map((entry) => entry.item.id),
    ["verse-34", "range-22-39", "chapter-10"],
  );
  assert.deepEqual(
    discoveries.rankPassageDiscoveries(records, {
      book: "John", chapter: 10, selectedVerses: [11, 34], reference: "John 10:11,34",
    }, policy).map((entry) => entry.item.id),
    ["verse-11", "verse-34", "range-22-39"],
  );
  assert.deepEqual(
    discoveries.rankPassageDiscoveries(records, {
      book: "John", chapter: 10,
    }, policy).map((entry) => entry.item.id),
    ["verse-11", "verse-34", "range-22-39"],
  );
});


test("Phase 6F stale asynchronous companion context responses never replace the latest selection", async () => {
  const requests = [];
  const ready = [];
  const errors = [];
  const window = {
    setTimeout,
    clearTimeout,
    BHFCompanionContext: {
      requestKey: (selection) => `${selection.book}:${selection.chapter}:${(selection.selectedVerses || []).join(",")}`,
      load: (selection, {signal}) => new Promise((resolve, reject) => requests.push({selection, signal, resolve, reject})),
    },
  };
  vm.runInNewContext(
    fs.readFileSync("bhf_web/static/companion-context-controller.js", "utf8"),
    {window, AbortController},
  );
  const controller = window.BHFCompanionContextController.create({
    delay: 0,
    onReady: (context) => ready.push(context),
    onError: (message) => errors.push(message),
  });
  controller.setSelection({book: "John", chapter: 10, reference: "John 10"});
  await new Promise((resolve) => setTimeout(resolve, 1));
  controller.setSelection({book: "John", chapter: 10, selectedVerses: [34], reference: "John 10:34"});
  await new Promise((resolve) => setTimeout(resolve, 1));
  controller.setSelection({book: "John", chapter: 10, selectedVerses: [11, 34], reference: "John 10:11,34"});
  await new Promise((resolve) => setTimeout(resolve, 1));
  assert.equal(requests.length, 3);
  assert.equal(requests[0].signal.aborted, true);
  assert.equal(requests[1].signal.aborted, true);
  requests[2].resolve({reference: "John 10:11,34", passage_discovery: {status: "complete", records: [{id: "latest"}]}});
  requests[0].resolve({reference: "John 10", passage_discovery: {status: "complete", records: [{id: "stale-chapter"}]}});
  requests[1].resolve({reference: "John 10:34", passage_discovery: {status: "complete", records: [{id: "stale-verse"}]}});
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(ready.length, 1);
  assert.equal(ready[0].reference, "John 10:11,34");
  assert.deepEqual(ready[0].passage_discovery.records.map((record) => record.id), ["latest"]);
  assert.equal(controller.getRecord().context.reference, "John 10:11,34");
  assert.deepEqual(errors, []);
});
