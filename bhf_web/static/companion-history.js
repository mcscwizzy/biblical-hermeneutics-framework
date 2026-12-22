/* Meaningful browser history for Study Companion states and resources. */
(function () {
  "use strict";

  const STATE_KEY = "bhfStudyCompanion";
  const NARRATIVE_VIEW_CATEGORY_IDS = new Set([
    "biblical_narrative",
    "archaeology_ancient_history",
    "biblical_geography",
    "divine_council_cosmic_geography",
    "themes_biblical_connections",
    "people_events_relationships",
  ]);
  const CONTEXT_TOPIC_IDS = new Set([
    "historical_context",
    "original_audience",
    "literary_context",
    "cultural_context",
    "covenant_context",
  ]);

  function create(options = {}) {
    let applying = false;
    let applySequence = 0;

    window.addEventListener("popstate", handlePopState);

    function initialize(snapshot) {
      replace(snapshot);
    }

    function push(snapshot) {
      if (applying) return;
      const normalized = normalize(snapshot);
      if (!normalized || snapshotSignature(normalized) === snapshotSignature(current())) return false;
      window.history.pushState(mergedState(normalized), "", window.location.href);
      return true;
    }

    function replace(snapshot) {
      if (applying) return;
      window.history.replaceState(mergedState(snapshot), "", window.location.href);
    }

    function current() {
      return normalize(window.history.state?.[STATE_KEY]);
    }

    function isCurrentResource() {
      return Boolean(current()?.resource);
    }

    function backFromResource(fallback) {
      if (!isCurrentResource()) {
        fallback?.();
        return false;
      }
      window.history.back();
      return true;
    }

    function forward() {
      if (typeof window.history.forward !== "function") return false;
      window.history.forward();
      return true;
    }

    function handlePopState(event) {
      const snapshot = normalize(event.state?.[STATE_KEY]);
      if (!snapshot) return;
      const requestSequence = ++applySequence;
      applying = true;
      const isCurrent = () => requestSequence === applySequence;
      Promise.resolve(options.apply?.(snapshot, {isCurrent})).finally(() => {
        if (isCurrent()) applying = false;
      });
    }

    function mergedState(snapshot) {
      return {...(window.history.state || {}), [STATE_KEY]: normalize(snapshot)};
    }

    function destroy() {
      window.removeEventListener("popstate", handlePopState);
    }

    return Object.freeze({initialize, push, replace, current, isCurrentResource, backFromResource, forward, destroy});
  }

  function normalize(value) {
    if (!value || typeof value !== "object") return null;
    const resource = value.resource ? String(value.resource) : null;
    const snapshot = {
      state: ["closed", "peek", "study", "full"].includes(value.state) ? value.state : "study",
      mode: value.mode === "explore" ? "explore" : "passage",
      resource,
      selection: normalizeSelection(value.selection),
      reader: normalizeReaderState(value.reader),
      trail: normalizeTrail(value.trail),
      narrativeView: normalizeNarrativeView(value.narrativeView),
    };
    if (resource === "understand_passage") {
      snapshot.contextTopicId = CONTEXT_TOPIC_IDS.has(value.contextTopicId)
        ? value.contextTopicId
        : "historical_context";
    }
    if (resource === "browse_research" || resource === "research_trail") {
      snapshot.researchState = normalizeResearchState(value.researchState);
    }
    if (resource === "research_trail") {
      const trailReader = normalizeTrailReader(value.trailReader);
      if (trailReader) snapshot.trailReader = trailReader;
    }
    if (["canonical", "archaeology", "naked_bible"].includes(resource) && typeof value.detailId === "string") {
      const detailId = historyText(value.detailId, 240);
      if (detailId) snapshot.detailId = detailId;
      const discoveryRelationship = normalizeDiscoveryRelationship(value.discoveryRelationship);
      if (discoveryRelationship) snapshot.discoveryRelationship = discoveryRelationship;
      if (resource === "naked_bible" && value.detailSource === "editorial_preview") {
        snapshot.detailSource = "editorial_preview";
      }
    }
    return snapshot;
  }

  function normalizeReaderState(value) {
    if (!value || typeof value !== "object") return null;
    const tabId = historyText(value.tabId, 100);
    const verse = positiveInteger(value.verse);
    const offset = Number(value.verseOffset);
    const result = {};
    if (tabId) result.tabId = tabId;
    if (verse) result.verse = verse;
    if (Number.isFinite(offset)) result.verseOffset = Math.min(0.9, Math.max(0.1, offset));
    return Object.keys(result).length ? result : null;
  }

  function snapshotSignature(value) {
    return value ? JSON.stringify(normalize(value)) : "";
  }

  function normalizeDiscoveryRelationship(value) {
    if (!value || typeof value !== "object") return null;
    const result = {};
    [
      ["passageReference", 160], ["anchorReference", 160], ["relationship", 120],
      ["relationshipScope", 40], ["summary", 1200], ["evidenceCategory", 120],
      ["evidenceLabel", 120], ["textualObservation", 1200], ["confidence", 80], ["certainty", 80],
      ["interpretationState", 80], ["why", 800], ["uncertainty", 1000],
      ["selectionScopeNote", 400],
    ].forEach(([key, limit]) => {
      const text = historyText(value[key], limit);
      if (text) result[key] = text;
    });
    if (Array.isArray(value.sources)) {
      const sources = value.sources.map((source) => historyText(source, 240)).filter(Boolean).slice(0, 8);
      if (sources.length) result.sources = sources;
    }
    if (["resolved", "unavailable", "not_recorded"].includes(value.sourceResolutionStatus)) {
      result.sourceResolutionStatus = value.sourceResolutionStatus;
    }
    return Object.keys(result).length ? result : null;
  }

  function normalizeNarrativeView(value) {
    if (value?.kind === "overview") return {kind: "overview"};
    if (value?.kind === "research_sources") return {kind: "research_sources"};
    if (value?.kind === "understand_passage") {
      return {
        kind: "understand_passage",
        topicId: CONTEXT_TOPIC_IDS.has(value.topicId) ? value.topicId : "historical_context",
      };
    }
    const categoryId = typeof value?.categoryId === "string" ? value.categoryId : "";
    if (value?.kind === "category" && NARRATIVE_VIEW_CATEGORY_IDS.has(categoryId)) {
      return {kind: "category", categoryId};
    }
    return {kind: "overview"};
  }

  function normalizeTrail(value) {
    if (!value || typeof value !== "object" || !Array.isArray(value.nodes) || !value.nodes.length) return null;
    const sourceNodes = value.nodes.length > 12
      ? [value.nodes[0], ...value.nodes.slice(-11)]
      : value.nodes;
    const nodes = sourceNodes.map(normalizeTrailNode).filter(Boolean);
    if (!nodes.length) return null;
    return {
      originSelection: normalizeSelection(value.originSelection),
      nodes,
      activeIndex: Math.min(Math.max(Number(value.activeIndex) || 0, 0), nodes.length - 1),
    };
  }

  function normalizeTrailNode(value) {
    if (!value || typeof value !== "object" || !["passage", "evidence", "subject"].includes(value.kind)) return null;
    const node = {
      kind: value.kind,
      id: historyText(value.id, 240),
      label: historyText(value.label, 240),
      selection: normalizeSelection(value.selection),
      relationshipHops: Math.min(Math.max(Number(value.relationshipHops) || 0, 0), 3),
      focusControlId: historyText(value.focusControlId, 260),
    };
    ["reference", "targetId", "subjectId", "parentObjectId"].forEach((key) => {
      const text = historyText(value[key], 240);
      if (text) node[key] = text;
    });
    const relationship = normalizeRelationship(value.relationship);
    if (relationship) node.relationship = relationship;
    return node;
  }

  function normalizeSelection(value) {
    if (!value || typeof value !== "object") return null;
    const book = historyText(value.book, 80);
    const chapter = positiveInteger(value.chapter);
    if (!book || !chapter) return null;
    const selectedVerses = Array.isArray(value.selectedVerses)
      ? [...new Set(value.selectedVerses.map(positiveInteger).filter(Boolean))].slice(0, 200)
      : [];
    const selection = {
      book,
      chapter,
      startVerse: positiveInteger(value.startVerse) || null,
      endVerse: positiveInteger(value.endVerse) || null,
      selectedVerses,
      selectedText: historyText(value.selectedText, 2400),
      translation: historyText(value.translation, 40),
      reference: historyText(value.reference, 160),
    };
    if (value.selectedWord && typeof value.selectedWord === "object") {
      selection.selectedWord = Object.fromEntries(Object.entries(value.selectedWord)
        .slice(0, 8)
        .map(([key, entry]) => [historyText(key, 40), historyText(entry, 160)])
        .filter(([key, entry]) => key && entry));
    } else {
      selection.selectedWord = null;
    }
    return selection;
  }

  function normalizeTrailReader(value) {
    if (!value || typeof value !== "object") return null;
    const trailId = historyText(value.trailId, 160);
    if (!trailId) return null;
    const result = {
      trailId,
      stepOrder: positiveInteger(value.stepOrder) || 1,
      preview: value.preview === true,
      connectedPassage: historyText(value.connectedPassage, 160),
    };
    const originSelection = normalizeSelection(value.originSelection);
    if (originSelection) result.originSelection = originSelection;
    const originReader = normalizeReaderState(value.originReader);
    if (originReader) result.originReader = originReader;
    if (value.originMode === "explore") result.originMode = "explore";
    if (value.returnResearchState && typeof value.returnResearchState === "object") {
      result.returnResearchState = normalizeResearchState(value.returnResearchState);
    }
    return result;
  }

  function normalizeResearchState(value) {
    if (!value || typeof value !== "object") return {scope: "all"};
    const scopes = new Set(["all", "passage", "trails", "general_research", "hermeneutical_principles"]);
    const scope = scopes.has(value.scope) ? value.scope : "all";
    return {
      scope,
      book: historyText(value.book, 80),
      chapter: positiveInteger(value.chapter) || null,
      verse_start: positiveInteger(value.verse_start) || null,
      verse_end: positiveInteger(value.verse_end) || null,
      selected_verses: Array.isArray(value.selected_verses)
        ? [...new Set(value.selected_verses.map(positiveInteger).filter(Boolean))].slice(0, 200)
        : [],
      reference: historyText(value.reference, 160),
      query: historyText(value.query, 200),
      subject: historyText(value.subject, 80),
      source: historyText(value.source, 80),
      evidence_classification: historyText(value.evidence_classification, 100),
      collection: historyText(value.collection, 80),
      preview: value.preview === true,
      cursor: historyText(value.cursor, 240),
      previousCursors: Array.isArray(value.previousCursors)
        ? value.previousCursors.map((cursor) => historyText(cursor, 240)).slice(-30)
        : [],
    };
  }

  function normalizeRelationship(value) {
    if (!value || typeof value !== "object") return null;
    const result = {};
    [
      "id", "sourceId", "targetId", "connectionType", "originalRelationshipType", "direction",
      "provenance", "sourcePassage", "destinationPassage", "relationshipCategory", "evidenceLayer",
      "explanation", "uncertainty", "humanScholarlyApproval",
      "relationshipMode", "temporalLayer", "basisKind", "parentObjectId", "localRecordId",
      "targetEvidenceId", "targetResolutionStatus", "notes", "weight", "anchor",
    ]
      .forEach((key) => {
        const text = historyText(value[key], 500);
        if (text) result[key] = text;
      });
    ["supportingRecordIds", "supportingSourceIds"].forEach((key) => {
      if (!Array.isArray(value[key])) return;
      const identifiers = value[key].map((identifier) => historyText(identifier, 240)).filter(Boolean).slice(0, 12);
      if (identifiers.length) result[key] = identifiers;
    });
    return Object.keys(result).length ? result : null;
  }

  function positiveInteger(value) {
    const number = Number(value || 0);
    return Number.isInteger(number) && number > 0 ? number : 0;
  }

  function historyText(value, limit) {
    return (typeof value === "string" || typeof value === "number")
      ? String(value).slice(0, limit)
      : "";
  }

  window.BHFCompanionHistory = Object.freeze({create});
})();
