/* Render validated discovery cards and route their grounded exploration actions. */
(function (root, factory) {
  "use strict";

  const discoveries = factory();
  if (typeof module === "object" && module.exports) module.exports = discoveries;
  root.BHFCompanionDiscoveries = discoveries;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  function render(panel, context = {}, options = {}) {
    const cards = options.visible !== false && Array.isArray(context.presentation_packet?.cards)
      ? context.presentation_packet.cards
      : [];
    const walkCards = cards.filter((card) => card?.type === "walk_the_land");
    renderSection(panel, "[data-companion-land-section]", "[data-companion-land]", walkCards, "walk_the_land", 1, context, options);
  }

  function renderSection(panel, sectionSelector, listSelector, cards, type, maximum, context, options) {
    const section = panel?.querySelector(sectionSelector);
    const list = panel?.querySelector(listSelector);
    if (!section || !list) return;
    const visibleCards = cards.filter((card) => card?.type === type).slice(0, maximum);
    section.hidden = visibleCards.length === 0 && options?.showEmpty !== true;
    const document = list.ownerDocument || globalThis.document;
    if (visibleCards.length) {
      list.replaceChildren(...visibleCards.map((card) => discoveryCard(card, context, document, options)));
    } else if (options?.showEmpty === true && type === "walk_the_land") {
      const empty = document.createElement("p");
      empty.className = "companion-geography-empty";
      empty.dataset.geographyEmpty = "";
      empty.textContent = `No source-grounded journeys are available for ${context.reference || "this passage"}.`;
      list.replaceChildren(empty);
    } else {
      list.replaceChildren();
    }
  }

  function discoveryCard(card, context, document, options) {
    const article = document.createElement("article");
    article.className = "companion-discovery-card";
    if (card.type === "walk_the_land") article.classList.add("companion-land-card");
    const headline = document.createElement("h4");
    headline.textContent = card.headline || "A detail worth noticing";
    const body = document.createElement("p");
    body.textContent = card.body || "";
    const meta = document.createElement("p");
    meta.className = "companion-discovery-meta";
    meta.textContent = `${titleCase(card.confidence || "low")} confidence · ${titleCase(card.interpretation_level || "fact")}`;
    const qualifications = Array.isArray(card.interpretive_qualifications)
      ? card.interpretive_qualifications.filter((value) => typeof value === "string" && value.trim())
      : [];
    const qualification = qualifications.length
      ? textParagraph(`Interpretive qualifications: ${qualifications.join(" ")}`, "companion-discovery-qualification", document)
      : null;
    const details = document.createElement("details");
    details.className = "companion-discovery-details";
    const summary = document.createElement("summary");
    summary.textContent = "Dig In";
    const evidence = evidenceForCard(card, context);
    const explanation = shouldShowExplanation(card.dig_in_summary, [
      card.headline,
      card.body,
      ...evidence.map((item) => item.claim),
    ])
      ? textParagraph(card.dig_in_summary, "companion-discovery-explanation", document)
      : null;
    const evidenceList = document.createElement("details");
    evidenceList.className = "companion-discovery-evidence";
    const evidenceHeading = document.createElement("summary");
    evidenceHeading.textContent = "Supporting sources";
    evidenceList.append(evidenceHeading);
    evidenceList.append(
      ...evidence
        .map((item) => evidenceDetail(item, document)),
    );
    const actions = document.createElement("div");
    actions.className = "companion-discovery-actions";
    const usefulActions = Array.isArray(card.dig_deeper_actions)
      ? card.dig_deeper_actions.filter((action) => action?.type !== "show_evidence")
      : [];
    const connectionChoices = findVerifiedConnections(
      card,
      context,
      options?.verifiedProjection,
      {narrativeExplorerEnabled: options?.narrativeExplorerEnabled === true},
    );
    usefulActions.push(...connectionChoices.map((route) => ({
      type: "explore_connection",
      target_id: route.id,
      route_identity: route.handoff_record_identity,
      passage_reference: context.reference,
      label: connectionChoices.length === 1
        ? "Explore this connection"
        : `Explore this connection: ${route.destination_passage} · ${titleCase(route.relationship_category)}`,
    })));
    if (usefulActions.length) {
      const actionsHeading = document.createElement("h5");
      actionsHeading.textContent = "Actions";
      actions.append(actionsHeading, ...usefulActions.map((action) => actionButton(action, document)));
    }
    details.append(summary);
    if (explanation) details.append(explanation);
    if (evidence.length) details.append(evidenceList);
    if (usefulActions.length) details.append(actions);
    article.append(headline, body, meta);
    if (qualification) article.append(qualification);
    article.append(details);
    return article;
  }

  function textParagraph(text, className, document) {
    const body = document.createElement("p");
    body.className = className;
    body.textContent = text;
    return body;
  }

  function shouldShowExplanation(summary, visibleText) {
    const normalized = normalizeText(summary);
    if (!normalized || isBoilerplate(normalized)) return false;
    const summaryWords = normalized.split(" ");
    for (const candidate of visibleText) {
      const candidateNormalized = normalizeText(candidate);
      if (!candidateNormalized) continue;
      if (normalized === candidateNormalized) return false;
      const candidateWords = candidateNormalized.split(" ");
      const shorter = Math.min(summaryWords.length, candidateWords.length);
      const longer = Math.max(summaryWords.length, candidateWords.length);
      const shared = new Set(summaryWords.filter((word) => candidateWords.includes(word))).size;
      const addedWords = Math.abs(summaryWords.length - candidateWords.length);
      if (addedWords <= 3 && shorter / longer >= 0.62 && shared / shorter >= 0.84) return false;
    }
    return true;
  }

  function normalizeText(value) {
    return String(value || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim().replace(/\s+/g, " ");
  }

  function isBoilerplate(value) {
    return /^(this|these) (detail|details|fact|facts|context|evidence) (matters|is important|is significant)( here)?$/.test(value)
      || /^(it is|this is) (important|significant) (because|for) (the passage|the text|the reader)$/.test(value);
  }

  function evidenceForCard(card, context) {
    const wanted = new Set(Array.isArray(card.evidence_ids) ? card.evidence_ids : []);
    if (Array.isArray(context?.presentation_evidence)) {
      return context.presentation_evidence
        .filter((item) => wanted.has(item.id))
        .map((item) => ({
          ...item,
          sourceLabels: (item.sources || []).map((source) => source?.title),
        }));
    }
    const bundle = context?.evidence_bundle;
    const sources = new Map(
      (Array.isArray(bundle?.provenance?.sources) ? bundle.provenance.sources : [])
        .map((source) => [source.id, source]),
    );
    return (Array.isArray(bundle?.evidence_items) ? bundle.evidence_items : [])
      .filter((item) => wanted.has(item.id))
      .map((item) => ({
        ...item,
        sourceLabels: (item.source_ids || []).map((id) => sources.get(id)?.title),
      }));
  }

  function evidenceDetail(item, document) {
    const detail = document.createElement("div");
    detail.className = "companion-evidence-detail";
    const claim = document.createElement("p");
    claim.textContent = item.claim || "";
    const provenance = document.createElement("small");
    const labels = Array.isArray(item.sourceLabels)
      ? [...new Set(item.sourceLabels.filter(Boolean))]
      : [];
    provenance.textContent = `${titleCase(item.category || "context")} · ${titleCase(item.confidence || "low")} confidence${labels.length ? ` · Sources: ${labels.join(", ")}` : ""}`;
    detail.append(claim, provenance);
    return detail;
  }

  function actionButton(action, document) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "secondary companion-discovery-action";
    button.setAttribute("aria-label", action.label || "Explore");
    button.dataset.presentationAction = action.type || "";
    if (action.target_id) button.dataset.presentationTarget = action.target_id;
    if (action.reference) button.dataset.presentationReference = action.reference;
    if (action.type === "explore_connection") {
      button.dataset.presentationRouteId = action.target_id || "";
      button.dataset.presentationPassageReference = action.passage_reference || "";
      button.dataset.presentationObjectId = action.route_identity?.object_id || "";
      button.dataset.presentationRecordKind = action.route_identity?.record_kind || "";
      button.dataset.presentationRecordId = action.route_identity?.record_id || "";
    }
    button.textContent = action.label || "Explore";
    return button;
  }

  function titleCase(value) {
    return String(value || "").replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
  }

  async function dispatchAction(button, options = {}) {
    const action = button?.dataset?.presentationAction || "";
    const target = button?.dataset?.presentationTarget || "";
    const openResource = options.openResource;
    if (typeof openResource !== "function") return false;

    if (action === "open_map" && target) {
      await openResource("maps", {
        trigger: button,
        mapFocus: {kind: "place", targetId: target, acknowledgeFocus: true},
      });
    } else if (action === "show_route" && target) {
      await openResource("maps", {
        trigger: button,
        mapFocus: {kind: "route", targetId: target, acknowledgeFocus: true},
      });
    } else if (action === "archaeology") {
      await openResource("archaeology", {trigger: button});
      if (target) await options.openArchaeologyDetail?.(target);
    } else if (action === "explore_language") {
      await openResource("word_study", {trigger: button});
    } else if (action === "explore_history") {
      await openResource("historical_context", {trigger: button});
    } else if (action === "related_passages") {
      await openResource("cross_references", {trigger: button});
    } else if (action === "explore_connection") {
      const identity = {
        object_id: button.dataset.presentationObjectId || "",
        record_kind: button.dataset.presentationRecordKind || "",
        record_id: button.dataset.presentationRecordId || "",
      };
      if (!options.narrativeExplorerEnabled || !isCompleteRecordIdentity(identity) || !button.dataset.presentationRouteId) {
        await openResource("cross_references", {trigger: button});
        return true;
      }
      let opened = false;
      try {
        opened = await openResource("narrative_explorer", {
          trigger: button,
          routeHandoff: {
            routeId: button.dataset.presentationRouteId,
            identity,
            passageReference: button.dataset.presentationPassageReference || "",
          },
        });
      } catch (_error) {
        opened = false;
      }
      if (opened !== true) await openResource("cross_references", {trigger: button});
    } else if (
      action === "explore_place"
      && target
      && options.mapPlaceIds?.has?.(target)
    ) {
      await openResource("maps", {
        trigger: button,
        mapFocus: {kind: "place", targetId: target, acknowledgeFocus: true},
      });
    } else if (
      ["explore_person", "explore_place", "explore_event", "explore_custom"].includes(action)
      && target
    ) {
      await openResource("canonical", {trigger: button});
      await options.openCanonicalDetail?.(target);
    } else {
      return false;
    }
    return true;
  }

  function findVerifiedConnections(card, context, projection, options = {}) {
    if (options.narrativeExplorerEnabled !== true) return [];
    const related = projection?.related_passages;
    const contextReference = normalizeReference(context?.reference);
    const projectionReference = normalizeReference(projection?.passage?.reference);
    if (
      !related
      || related.state !== "available"
      || related.query_status !== "complete"
      || !contextReference
      || !projectionReference
      || contextReference !== projectionReference
    ) return [];

    const citedIds = new Set(Array.isArray(card?.evidence_ids) ? card.evidence_ids : []);
    const identitiesByEvidence = new Map();
    (Array.isArray(context?.presentation_evidence) ? context.presentation_evidence : []).forEach((item) => {
      if (!citedIds.has(item?.id)) return;
      const identity = normalizeRecordIdentity(item?.ckl_record_identity);
      if (!identity) return;
      const key = recordIdentityKey(identity);
      const keys = identitiesByEvidence.get(item.id) || new Set();
      keys.add(key);
      identitiesByEvidence.set(item.id, keys);
    });
    const identities = new Map();
    identitiesByEvidence.forEach((keys, evidenceId) => {
      if (keys.size !== 1) return;
      const key = [...keys][0];
      const identity = (context.presentation_evidence || []).find((item) => {
        if (item?.id !== evidenceId) return false;
        const normalized = normalizeRecordIdentity(item?.ckl_record_identity);
        return normalized && recordIdentityKey(normalized) === key;
      })?.ckl_record_identity;
      const normalized = normalizeRecordIdentity(identity);
      if (normalized) identities.set(key, normalized);
    });
    if (!identities.size) return [];

    const matches = new Map();
    const ambiguousIds = new Set();
    const routeGroups = [
      [related.authored_relationships, "authored_ckl_relationship"],
      [related.evidence_backed_bridges, null],
    ];
    routeGroups.forEach(([routes, expectedProvenance]) => {
      (Array.isArray(routes) ? routes : []).forEach((route) => {
        if (!isConfirmedRoute(route, expectedProvenance)
          || (!passageRangesOverlap(contextReference, route.source_passage)
            && !passageRangesOverlap(contextReference, route.destination_passage))) return;
        const provenance = expectedProvenance || String(route.provenance || "");
        const routeIdentities = provenance === "authored_ckl_relationship"
          ? (Array.isArray(route.supporting_record_ids) ? route.supporting_record_ids : [])
            .map(parseStableRecordIdentity)
            .filter(Boolean)
          : (Array.isArray(route.supporting_records) ? route.supporting_records : [])
            .map((record) => normalizeRecordIdentity(record))
            .filter(Boolean);
        const identity = routeIdentities.find((candidate) => identities.has(recordIdentityKey(candidate)));
        if (!identity) return;
        if (matches.has(route.id)) {
          ambiguousIds.add(route.id);
          return;
        }
        matches.set(route.id, {...route, handoff_record_identity: identity});
      });
    });
    ambiguousIds.forEach((id) => matches.delete(id));
    return [...matches.values()].sort((left, right) => left.id.localeCompare(right.id));
  }

  function isConfirmedRoute(route, expectedProvenance) {
    if (!route || typeof route !== "object"
      || [route.id, route.source_passage, route.destination_passage, route.relationship_category, route.explanation]
        .some((value) => typeof value !== "string" || !value)
      || typeof route.uncertainty !== "string"
      || !route.uncertainty) return false;
    if (expectedProvenance) return route.provenance === expectedProvenance;
    return ["ckl_documented_claim", "ckl_documented_evidence", "ckl_documented_interpretive_note"]
      .includes(route.provenance);
  }

  function normalizeRecordIdentity(identity) {
    if (!identity || typeof identity !== "object") return null;
    const {object_id: objectId, record_kind: recordKind, record_id: recordId} = identity;
    if ([objectId, recordKind, recordId].some((value) => typeof value !== "string" || !value || value.trim() !== value)) return null;
    if (!["claim", "evidence"].includes(recordKind)) return null;
    return {object_id: objectId, record_kind: recordKind, record_id: recordId};
  }

  function isCompleteRecordIdentity(identity) {
    return normalizeRecordIdentity(identity) !== null;
  }

  function parseStableRecordIdentity(value) {
    if (typeof value !== "string" || !value.startsWith("ckl:")) return null;
    const hashIndex = value.indexOf("#", 4);
    if (hashIndex <= 4) return null;
    const objectId = value.slice(4, hashIndex);
    const remainder = value.slice(hashIndex + 1);
    const colonIndex = remainder.indexOf(":");
    if (colonIndex <= 0) return null;
    return normalizeRecordIdentity({
      object_id: objectId,
      record_kind: remainder.slice(0, colonIndex),
      record_id: remainder.slice(colonIndex + 1),
    });
  }

  function recordIdentityKey(identity) {
    return JSON.stringify([identity.object_id, identity.record_kind, identity.record_id]);
  }

  function normalizeReference(value) {
    return String(value || "").trim().toLowerCase()
      .replace(/[\u2010-\u2015\u2212]/g, "-")
      .replace(/\s+/g, " ");
  }

  function passageRangesOverlap(leftReference, rightReference) {
    const left = parsePassageRange(leftReference);
    const right = parsePassageRange(rightReference);
    if (!left || !right) return normalizeReference(leftReference) === normalizeReference(rightReference);
    return left.book === right.book
      && left.chapter === right.chapter
      && left.startVerse <= right.endVerse
      && right.startVerse <= left.endVerse;
  }

  function parsePassageRange(value) {
    const normalized = normalizeReference(value);
    const chapterRange = normalized.match(/^(.+?)\s+(\d+)\s*-\s*(\d+)$/);
    if (chapterRange) {
      const book = normalizeBookIdentifier(chapterRange[1]);
      const chapter = Number(chapterRange[2]);
      const endChapter = Number(chapterRange[3]);
      if (book && chapter && endChapter >= chapter) {
        return {book, chapter, endChapter, startVerse: 1, endVerse: Number.MAX_SAFE_INTEGER, hasVerseRange: false};
      }
    }
    const crossChapterRange = normalized.match(/^(.+?)\s+(\d+):(\d+)\s*-\s*(\d+):(\d+)$/);
    if (crossChapterRange) {
      const book = normalizeBookIdentifier(crossChapterRange[1]);
      const chapter = Number(crossChapterRange[2]);
      const startVerse = Number(crossChapterRange[3]);
      const endChapter = Number(crossChapterRange[4]);
      const endVerse = Number(crossChapterRange[5]);
      if (book && chapter && startVerse && endChapter >= chapter && endVerse) {
        return {book, chapter, endChapter, startVerse, endVerse, hasVerseRange: true};
      }
    }
    const match = normalized.match(/^(.+?)\s+(\d+)(?::(\d+)(?:-(\d+))?)?$/);
    if (!match) return null;
    const book = normalizeBookIdentifier(match[1]);
    const chapter = Number(match[2]);
    const startVerse = match[3] ? Number(match[3]) : 1;
    const endVerse = match[4] ? Number(match[4]) : match[3] ? startVerse : Number.MAX_SAFE_INTEGER;
    if (!book || !chapter || !startVerse || !endVerse || endVerse < startVerse) return null;
    return {book, chapter, startVerse, endVerse};
  }

  function rankPassageDiscoveries(records, selection, policy) {
    const candidates = [];
    const selectedVerses = normalizedSelectedVerses(selection);
    (Array.isArray(records) ? records : []).forEach((item) => {
      const navigation = item?.navigation;
      const resource = {
        canonical_object: "canonical",
        archaeology_item: "archaeology",
        naked_bible_observation: "naked_bible",
      }[navigation?.kind];
      if (!["canonical", "archaeology", "naked_bible"].includes(resource) || !navigation.target_id) return;
      const anchors = (Array.isArray(item.applicable_passage_anchors) ? item.applicable_passage_anchors : [])
        .filter((anchor) => anchor?.reference && anchor.relationship !== "related_context")
        .filter((anchor) => anchorMatchesSelection(anchor, selection, selectedVerses));
      if (!anchors.length) return;

      const tier = policy?.tierFor?.(item);
      const featured = resource === "canonical" && tier === "featured_discovery"
        ? policy?.featuredDiscoveryForId?.(item.id)
        : null;
      const curated = resource === "canonical" && item.domain === "ckl"
        && item.record_kind === "curated_relationship"
        && item.curation?.curation_status === "curated_for_explorer"
        && item.evidence_category && (item.caution || item.curation?.uncertainty);
      const archaeology = item.domain === "archaeology" && resource === "archaeology"
        && tier === "available_on_demand" && item.evidence_category && item.caution;
      const reviewedNakedBible = item.review_status === "reviewed" && item.content_status === "publication_eligible";
      const betaStatuses = ["public_beta", "community_review", "community_beta"];
      const publicBetaNakedBible = item.review_status === "draft" && betaStatuses.includes(item.content_status)
        && betaStatuses.includes(item.publication_status) && Boolean(item.beta_disclosure);
      const nakedBible = item.domain === "naked_bible" && resource === "naked_bible"
        && item.record_kind === "research_observation" && item.evidence_category
        && (reviewedNakedBible || publicBetaNakedBible);
      if (!featured && !curated && !archaeology && !nakedBible) return;

      const summary = featured?.notice || item.summary;
      if (!summary) return;
      const anchor = [...anchors].sort((left, right) =>
        relationshipScopeScore(right) - relationshipScopeScore(left)
          || stableTextCompare(left.reference, right.reference)
          || stableTextCompare(left.relationship, right.relationship),
      )[0];
      const key = `${resource}:${navigation.target_id}`;
      candidates.push({
        item,
        resource,
        targetId: navigation.target_id,
        key,
        anchor,
        summary,
        caution: featured?.uncertainty || item.caution || item.curation?.uncertainty || "",
        score: relationshipScopeScore(anchor) * 100 + reviewedRelationshipScore(item)
          + evidenceQualityScore(item),
      });
    });

    candidates.sort((left, right) => right.score - left.score
      || stableTextCompare(left.item.title, right.item.title)
      || stableTextCompare(left.item.evidence_category, right.item.evidence_category)
      || stableTextCompare(left.item.id, right.item.id));
    const destinations = new Set();
    return candidates.filter((candidate) => {
      if (destinations.has(candidate.key)) return false;
      destinations.add(candidate.key);
      return true;
    }).slice(0, 3);
  }

  function filterPassageDiscoveryRecords(records, selection) {
    const selectedVerses = normalizedSelectedVerses(selection);
    if (!selectedVerses.length) return Array.isArray(records) ? records : [];
    return (Array.isArray(records) ? records : []).map((item) => ({
      ...item,
      applicable_passage_anchors: (Array.isArray(item?.applicable_passage_anchors)
        ? item.applicable_passage_anchors
        : []).filter((anchor) => anchorMatchesSelection(anchor, selection, selectedVerses)),
    })).filter((item) => item.applicable_passage_anchors.length > 0);
  }

  function anchorMatchesSelection(anchor, selection, selectedVerses) {
    if (!selectedVerses.length) return true;
    const selectedBook = normalizeBookIdentifier(selection?.book);
    const anchorBookMatch = normalizeReference(anchor.reference).match(/^(.+?)\s+\d/);
    const anchorBook = normalizeBookIdentifier(anchorBookMatch?.[1]);
    if (!selectedBook || (anchorBook && anchorBook !== selectedBook)) return false;
    const range = parsePassageRange(anchor.reference);
    if (!range) return true;
    const selectedChapter = Number(selection?.chapter || 0);
    if (selectedBook !== range.book) return false;
    if (selectedChapter && (range.chapter > selectedChapter || (range.endChapter || range.chapter) < selectedChapter)) return false;
    const scope = relationshipScope(anchor);
    if (scope === "full_chapter") return true;
    if (scope === "broader_range") {
      if (!range.hasVerseRange || selectedChapter > range.chapter && selectedChapter < range.endChapter) return true;
      if (selectedChapter === range.chapter) return selectedVerses.some((verse) => verse >= range.startVerse);
      if (selectedChapter === range.endChapter) return selectedVerses.some((verse) => verse <= range.endVerse);
      return true;
    }
    return selectedVerses.some((verse) => verse >= range.startVerse && verse <= range.endVerse);
  }

  function normalizedSelectedVerses(selection) {
    return [...new Set((Array.isArray(selection?.selectedVerses) ? selection.selectedVerses : [])
      .map(Number).filter((verse) => Number.isInteger(verse) && verse > 0))]
      .sort((left, right) => left - right);
  }

  function normalizeBookIdentifier(value) {
    const book = normalizeReference(value).replace(/[^\p{L}\p{N}]/gu, "");
    return ({
      psalms: "psalm",
      songofsolomon: "songofsongs",
      canticles: "songofsongs",
    })[book] || book;
  }

  function relationshipScope(anchor) {
    const recorded = String(anchor?.relationship_scope || "").toLowerCase();
    if (["verse_specific", "partial_chapter", "full_chapter", "broader_range"].includes(recorded)) return recorded;
    const range = parsePassageRange(anchor?.reference);
    if (!range) return "broader_range";
    if (range.endChapter && range.endChapter !== range.chapter) return "broader_range";
    if (range.startVerse === 1 && range.endVerse === Number.MAX_SAFE_INTEGER) {
      return range.endChapter ? "broader_range" : "full_chapter";
    }
    return range.startVerse === range.endVerse ? "verse_specific" : "partial_chapter";
  }

  function relationshipScopeScore(anchor) {
    return ({verse_specific: 3, partial_chapter: 2, full_chapter: 1, broader_range: 0})[
      relationshipScope(anchor)
    ] ?? 0;
  }

  function reviewedRelationshipScore(item) {
    const curation = item?.curation || {};
    let score = curation.curation_status === "curated_for_explorer" ? 20 : 0;
    const review = String(item?.review_status || "").toLowerCase();
    if (["reviewed", "approved", "published"].includes(review)) score += 8;
    if (item?.human_review_required === false) score += 2;
    return score;
  }

  function evidenceQualityScore(item) {
    const confidence = String(item?.confidence || item?.certainty || "").toLowerCase();
    const certainty = String(item?.certainty || "").toLowerCase();
    const sources = Array.isArray(item?.sources) ? item.sources.length : 0;
    let score = ({high: 8, strong: 8, medium: 4, moderate: 4, low: 1})[confidence] || 0;
    if (["textually_explicit", "well_supported", "highly_certain"].includes(certainty)) score += 5;
    return score + Math.min(sources, 5);
  }

  function discoveryScopeLabel(anchor) {
    return ({
      verse_specific: "Verse-specific relationship",
      partial_chapter: "Partial-chapter relationship",
      full_chapter: "Chapter-wide relationship",
      broader_range: "Broader contextual relationship",
    })[relationshipScope(anchor)] || "Recorded Scripture relationship";
  }

  function discoverySelectionScopeNote(selection) {
    const book = String(selection?.book || "").trim();
    const chapter = Number(selection?.chapter || 0);
    if (!book || !chapter) return "";
    const verses = normalizedSelectedVerses(selection);
    if (!verses.length) {
      return `Showing chapter-wide research for ${book} ${chapter}. Select a verse to narrow results.`;
    }
    const contiguous = verses.every((verse, index) => index === 0 || verse === verses[index - 1] + 1);
    if (!contiguous) {
      return `Showing research linked to selected verses ${verses.join(", ")} in ${book} ${chapter}.`;
    }
    if (verses.length === 1) {
      return `Prioritizing research linked to ${book} ${chapter}:${verses[0]}.`;
    }
    return `Prioritizing research linked to ${book} ${chapter}:${verses[0]}-${verses[verses.length - 1]}.`;
  }

  function discoveryEvidenceLabel(item, anchor = null) {
    const kind = String(item?.evidence_category || item?.claim_type || "").toLowerCase().replaceAll("-", "_");
    const labels = {
      textual_observation: "Textual observation",
      interpretive_association: "Interpretive connection",
      direct_textual_relationship: "Direct textual relationship",
      historical_context: "Historical context",
      possible_association: "Possible association",
      archaeological_context: "Archaeological context",
      inscription: "Inscription",
      manuscript: "Manuscript evidence",
      literary: "Literary observation",
      thematic_relationship: "Shared theme",
      shared_literary_motif: "Shared literary pattern",
      narrative_parallel: "Parallel narrative",
      explicit_textual_reference: "Explicit reference to another passage",
      direct_quotation: "Direct quotation",
      later_canonical_reception: "Later use of Scripture",
      proposed_intertextual_echo: "Proposed echo of another passage",
      uncategorized: "Descriptive association",
    };
    if (item?.domain === "archaeology") {
      const relationship = String(anchor?.relationship || item?.relationship || "");
      return ({
        direct: "Direct relationship",
        direct_context: "Direct passage context",
        textual_witness: "Textual witness",
        historical_context: "Historical context",
        historical_setting: "Historical setting",
        cultural_context: "Cultural context",
        comparative_context: "Comparative context",
        possible_association: "Possible association",
        disputed_association: "Disputed association",
        context: "Context",
        related_context: "Related context",
      })[relationship] || "Archaeology record";
    }
    return labels[kind] || (kind ? titleCase(kind) : "Research observation");
  }

  function discoveryRelationshipQualifier(anchor) {
    const relationship = String(anchor?.relationship || "");
    const recorded = ({
      comparative: "Comparative context is not evidence for the passage.",
      comparative_context: "Comparative context is not evidence for the passage.",
      possible_association: "The identification is uncertain.",
      disputed_association: "The association is disputed.",
    })[relationship];
    if (recorded) return recorded;
    const associationStatus = String(anchor?.association_status || "").trim().toLowerCase();
    if (associationStatus === "disputed") {
      return "This Scripture relationship is disputed and not confirmed in the transcript.";
    }
    if (associationStatus === "proposed") {
      return "This Scripture relationship is proposed and not confirmed.";
    }
    return "";
  }

  function discoveryRelationshipLabel(anchor) {
    const relationship = String(anchor?.relationship || "").trim().toLowerCase().replace(/-/g, "_");
    const labels = {
      direct: "Direct link",
      direct_textual_relationship: "Direct textual link",
      textual: "Textual link",
      textual_observation: "Textual observation",
      textual_witness: "Textual witness",
      historical_context: "Historical context",
      historical_setting: "Historical setting",
      cultural_context: "Cultural context",
      comparative: "Comparative context",
      comparative_context: "Comparative context",
      possible_association: "Possible association",
      disputed_association: "Disputed association",
      interpretive_association: "Interpretive connection",
      literary_theological_connection: "Literary-theological connection",
      thematic_relationship: "Shared theme",
      literary_parallel: "Literary parallel",
      later_canonical_reception: "Later use of Scripture",
      context: "Context",
      related_context: "Related context",
    };
    const baseLabel = labels[relationship] || (relationship ? titleCase(relationship) : "Linked to this passage");
    const associationStatus = String(anchor?.association_status || "").trim().toLowerCase();
    if (associationStatus === "disputed") return "Disputed association · not formally reviewed";
    if (associationStatus === "proposed") return `Proposed association · ${baseLabel}`;
    if (associationStatus === "confirmed") return `Confirmed association (automated transcript check) · ${baseLabel}`;
    return baseLabel;
  }

  function discoveryDisputeNote(item) {
    const dispute = String(item?.dispute_status || "").toLowerCase().replace(/-/g, "_");
    if (dispute === "textual_variant") {
      return "Different ancient witnesses preserve different wording.";
    }
    if (dispute === "identification_uncertainty") return "Identification remains uncertain.";
    if (dispute === "major_scholarly_disagreement") return "Scholars disagree on major points about this evidence.";
    if (dispute === "minor_scholarly_disagreement") return "Scholars differ on some details.";
    if (dispute === "interpretive_uncertainty") return "This point is recorded as an interpretive uncertainty.";
    if (dispute === "disputed") return "This point is recorded as disputed.";
    if (dispute === "uncertain") return "This point is recorded as uncertain.";
    if (!dispute && String(item?.certainty || "").toLowerCase() === "disputed") {
      return "This point is recorded as disputed.";
    }
    return "";
  }

  function isGenericDisclosure(value) {
    const normalized = String(value || "").toLowerCase();
    if (!normalized.trim()) return false;
    const markers = [
      "transcript reuse permission is not verified",
      "not formally reviewed scholarship",
      "ai-assisted observation drafted from the episode",
      "interpretive qualifications, competing interpretations, and official source links are retained",
    ];
    if (markers.filter((marker) => normalized.includes(marker)).length >= 2) return true;
    if (normalized.includes("transcript reuse permission is not verified")) return true;
    return /^(public beta|community review|community beta)\s*·\s*ai-assisted\s*·\s*not formally reviewed(?: scholarship)?\.?$/.test(normalized);
  }

  function discoveryUncertaintyNotes(item, anchor, caution = "") {
    const notes = [];
    const add = (value) => {
      const text = String(value || "").trim();
      if (!text || isGenericDisclosure(text)) return;
      const normalized = text.toLowerCase();
      if (notes.some((existing) => existing.toLowerCase() === normalized)) return;
      notes.push(text);
    };
    add(discoveryRelationshipQualifier(anchor));
    add(caution);
    add(item?.curation?.uncertainty);
    add(discoveryDisputeNote(item));
    if (item?.placeholder) add("This record is a placeholder because its archived content cannot responsibly be exposed pending editorial review.");
    return notes.join(" ");
  }

  function discoveryTitle(item, anchor, summary) {
    const recorded = typeof item?.title === "string" ? item.title.trim() : "";
    if (recorded) return recorded;
    const observation = typeof summary === "string" ? summary.trim() : "";
    if (observation) {
      const firstSentence = observation.split(/(?<=[.!?])\s/)[0].trim();
      const limit = 90;
      return firstSentence.length > limit
        ? `${firstSentence.slice(0, limit - 1).trimEnd()}…`
        : firstSentence;
    }
    return String(anchor?.reference || "Research observation");
  }

  function titleCase(value) {
    return String(value || "").replaceAll("_", " ").replaceAll("-", " ")
      .replace(/\b\w/g, (letter) => letter.toUpperCase());
  }

  function stableTextCompare(left, right) {
    const first = String(left || "").toLowerCase();
    const second = String(right || "").toLowerCase();
    return first < second ? -1 : first > second ? 1 : 0;
  }

  return Object.freeze({
    dispatchAction,
    discoveryEvidenceLabel,
    discoveryRelationshipLabel,
    discoveryRelationshipQualifier,
    discoveryScopeLabel,
    discoverySelectionScopeNote,
    discoveryTitle,
    discoveryUncertaintyNotes,
    filterPassageDiscoveryRecords,
    findVerifiedConnections,
    rankPassageDiscoveries,
    render,
  });
});
