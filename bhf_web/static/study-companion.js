/* One passage-first companion presented as a mobile sheet or desktop dock. */
(function () {
  "use strict";

  const STATES = new Set(["closed", "peek", "study", "full"]);
  const RESOURCE_ACTIONS = new Set([
    "historical_context", "cultural_context", "literary_context", "original_audience",
    "covenant_context", "word_study", "cross_references", "people", "places",
    "themes", "archaeology", "timeline",
  ]);
  const PASSAGE_CONTEXT_RESOURCES = new Set([
    "archaeology", "canonical", "cross_references", "cultural_context",
    "historical_context", "literary_context", "original_audience", "people",
    "places", "places_locations", "themes", "timeline", "understand_passage",
    "covenant_context",
  ]);
  const runtime = window.BHFRuntimeConfig || {};
  const breakpoint = Number(runtime.breakpoints?.tablet || 900);
  let panel;
  let shell;
  let overview;
  let exploreCatalogue;
  let actionStrip;
  let currentState = "closed";
  let currentMode = "passage";
  let currentResource = null;
  let currentResearchState = null;
  let currentDetailId = "";
  let currentDetailSource = "";
  let currentTrailState = null;
  let currentDiscoveryRelationship = null;
  let selection = null;
  let contextController = null;
  let sheetController = null;
  let resourceRouter = null;
  let saveStateController = null;
  let historyController = null;
  let viewportController = null;
  let lastTrigger = null;
  let lastResourceTrigger = null;
  let lastCompact = null;
  let resizeFrame = null;
  let discoveryProjectionSequence = 0;
  let discoveryProjectionController = null;
  let discoveryProjectionPendingKey = "";
  let discoveryProjectionPendingContext = null;
  let discoveryProjectionPendingTarget = null;
  let discoveryProjectionCacheKey = "";
  let discoveryProjectionCache = null;
  let editorialPreviewController = null;
  let editorialPreviewRequestSequence = 0;
  let editorialPreviewPendingKey = "";
  let editorialPreviewLoadedKey = "";
  let trailDiscoveryController = null;
  let trailDiscoveryRequestSequence = 0;
  let trailDiscoveryPendingKey = "";
  let trailDiscoveryLoadedKey = "";
  let restoringHistorySelection = false;

  function compactViewport() {
    return window.matchMedia(`(max-width: ${breakpoint}px)`).matches;
  }

  function init() {
    panel = document.querySelector("[data-study-companion]");
    shell = panel?.querySelector(".study-companion");
    overview = panel?.querySelector("[data-companion-overview]");
    exploreCatalogue = panel?.querySelector("[data-companion-explore-catalogue]");
    actionStrip = document.querySelector("[data-passage-action-strip]");
    if (!panel || !shell || !overview) return;

    panel.querySelectorAll("[data-companion-state-control]").forEach((button) => {
      button.addEventListener("click", () => {
        const requestedState = button.dataset.companionStateControl;
        const nextState = requestedState === "full" && currentState === "full"
          ? "study"
          : requestedState;
        setState(nextState, {source: "control"});
      });
    });
    panel.querySelector("[data-companion-back]")?.addEventListener("click", navigateBackFromResource);
    panel.querySelectorAll("[data-companion-action]").forEach((button) => {
      button.addEventListener("click", () => performPersonalAction(button.dataset.companionAction));
    });
    panel.querySelector("[data-companion-discovery-retry]")?.addEventListener("click", () => {
      contextController?.invalidate?.(undefined, {load: true, refresh: true});
    });
    panel.addEventListener("click", handleCompanionClick);
    actionStrip?.addEventListener("click", handlePassageAction);
    document.querySelector("[data-app-dock]")?.addEventListener("click", handlePrimaryNavigation);
    document.addEventListener("bhf:workspace-tab-changed", handleWorkspaceTabChanged);
    document.addEventListener("bhf:companion-context-invalidated", handleContextInvalidated);
    window.addEventListener("resize", handleViewportChange);
    document.addEventListener("keydown", handleEscape);

    sheetController = window.BHFCompanionSheet?.create?.({
      panel,
      compactViewport,
      getState: () => currentState,
      setState,
    });
    resourceRouter = window.BHFResourceRouter?.create?.({
      panel,
      shell,
      getSelection: () => selection,
      getContext: () => contextController?.getRecord?.().context || null,
      getContextRecord: () => contextController?.getRecord?.(),
      onNarrativeTrailChange: (trail, behavior = {}) => {
        const snapshot = {...historySnapshot(), trail};
        if (behavior.push) historyController?.push(snapshot);
        else historyController?.replace(snapshot);
      },
      onNarrativeViewChange: (view, behavior = {}) => {
        const snapshot = {...historySnapshot(), narrativeView: view};
        if (behavior.push) historyController?.push(snapshot);
        else historyController?.replace(snapshot);
      },
      onContextTopicChange: (topicId, behavior = {}) => {
        const snapshot = {...historySnapshot(), contextTopicId: topicId};
        if (behavior.push) historyController?.push(snapshot);
        else historyController?.replace(snapshot);
      },
      onResearchStateChange: (state, behavior = {}) => {
        currentResearchState = state;
        const snapshot = {...historySnapshot(), researchState: state};
        if (behavior.push) historyController?.push(snapshot);
        else historyController?.replace(snapshot);
      },
      onResearchTrailChange: (state, behavior = {}) => {
        currentTrailState = normalizeTrailState(state) || currentTrailState;
        const snapshot = historySnapshot();
        if (behavior.push) historyController?.push(snapshot);
        else historyController?.replace(snapshot);
      },
      openConnectedPassage: async (reference) => {
        const navigate = window.BHFReader?.navigateFromReference;
        if (typeof navigate !== "function") {
          return {ok: false, error: "Bible reader navigation is unavailable."};
        }
        const result = await navigate(reference, {translation: selection?.translation || ""});
        if (result?.ok) return {ok: true, reference: result.reference || reference};
        return {ok: false, error: result?.error || `Could not open ${reference}.`};
      },
      returnToOriginPassage: async (trailState) => {
        const origin = trailState?.originSelection;
        if (!origin?.book || !origin?.chapter) return false;
        const originReader = trailState?.originReader;
        if (originReader?.tabId) {
          await window.BHFReader?.selectTab?.(originReader.tabId);
        }
        const navigate = window.BHFReader?.navigateToPassage;
        if (typeof navigate !== "function") return false;
        const verses = Array.isArray(origin.selectedVerses) ? origin.selectedVerses : [];
        const navigated = await navigate(
          origin.book,
          Number(origin.chapter),
          origin.startVerse || null,
          origin.endVerse || origin.startVerse || null,
          {
            preserveNavigation: true,
            translation: origin.translation || "",
            selectedVerses: verses,
            selectedText: origin.selectedText || "",
            selectedWord: origin.selectedWord || null,
          },
        );
        if (navigated === false) return false;
        window.BHFReader?.restoreReadingPosition?.(originReader || {});
        return true;
      },
      onVerifiedRouteHandoff: () => {
        if (historyController?.current()?.resource !== "narrative_explorer") {
          historyController?.push(historySnapshot());
        }
        ensureResourceVisible("narrative_explorer", {label: "Biblical Narrative"}, {
          focus: false,
          preserveResourceRouter: true,
        });
      },
      onPlacesLocationsRendered: renderPlacesLocationsDiscoveries,
      backNarrativeTrail: () => historyController?.backFromResource(() => false),
      backNarrativeView: () => historyController?.backFromResource(() => false),
      forwardNarrativeTrail: () => historyController?.forward?.(),
      getReadableTranslations: () => window.BHFStudyActions?.loadReadableTranslations?.(),
      loadChapterData: (book, chapter, translation, requestOptions) =>
        window.BHFReader?.loadChapterData?.(book, chapter, translation, requestOptions),
      openTranslationManager: (trigger) =>
        window.BHFStudyActions?.openTranslationManager?.(trigger),
      openResource: (resourceId, options) => openResource(resourceId, options),
      returnToPassage: () => historyController?.backFromResource(() => {
        showOverview({history: false, mode: "passage"});
      }),
      openLegacy: openLegacyResource,
    });

    contextController = window.BHFCompanionContextController?.create?.({
      onLoading: () => {
        if (currentMode !== "passage" && currentMode !== "explore") return;
        if (!currentResource) renderPassageDiscovery({status: "loading"});
        if (currentResource === "narrative_explorer"
          && resourceRouter?.getNarrativeView?.().kind === "understand_passage") {
          resourceRouter.refreshContextView?.({suppressFocus: true});
        }
      },
      onReady: (context) => {
        if (currentMode !== "passage" && currentMode !== "explore") return;
        if (isPassageContextResourceActive()) {
          void resourceRouter?.open?.(currentResource, {mode: currentMode});
        } else if (currentResource === "narrative_explorer"
          && resourceRouter?.getNarrativeView?.().kind === "understand_passage") {
          resourceRouter.refreshContextView?.({suppressFocus: true});
        } else if (!currentResource) {
          if (currentMode === "explore") {
            renderPassageDiscovery({status: "ready", context});
          } else {
            renderRecommendations({resources: context?.resources || {}});
            renderPassageDiscovery({status: "ready", context});
          }
        }
      },
      onError: (message) => {
        if (currentMode !== "passage" && currentMode !== "explore") return;
        if (isPassageContextResourceActive()) {
          void resourceRouter?.open?.(currentResource, {mode: currentMode});
        } else if (currentResource === "narrative_explorer"
          && resourceRouter?.getNarrativeView?.().kind === "understand_passage") {
          resourceRouter.refreshContextView?.({suppressFocus: true, message});
        } else if (!currentResource) {
          if (currentMode === "passage") renderAvailabilityError(message);
          renderPassageDiscovery({status: "error"});
        }
      },
    });

    saveStateController = window.BHFSavedPassageState?.create?.({
      loadStudies: (currentSelection, options) => {
        const loadStudies = window.BHFStudyActions?.getSavedStudies;
        if (typeof loadStudies !== "function") {
          return Promise.reject(new Error("Saved studies are unavailable."));
        }
        return loadStudies(currentSelection, options);
      },
      onChange: renderSaveState,
    });
    historyController = window.BHFCompanionHistory?.create?.({apply: applyHistoryState});
    viewportController = window.BHFCompanionViewport?.create?.({
      panel,
      compactViewport,
      ensureVisible: () => {
        if (currentState === "closed" || currentState === "peek") {
          setState("study", {focus: false, history: false, source: "keyboard"});
          historyController?.replace(historySnapshot());
        }
      },
    });

    lastCompact = compactViewport();
    setState(lastCompact ? currentState : "study", {focus: false, history: false});
    historyController?.initialize(historySnapshot());
    if (window.BHFStudySelection?.subscribe) {
      window.BHFStudySelection.subscribe(handleSelectionChange);
    }
    window.BHFStudyCompanion = Object.freeze({
      setState,
      showOverview,
      openResource,
      ensureResourceVisible,
      showPersonalResource,
      getState: () => ({state: currentState, mode: currentMode, resource: currentResource}),
      getContext: () => contextController?.getRecord?.().context || null,
      getContextRecord: () => contextController?.getRecord?.(),
    });
  }

  function setState(nextState, options = {}) {
    const previousState = currentState;
    let normalized = STATES.has(nextState) ? nextState : "study";
    if (!compactViewport() && normalized === "closed") normalized = "study";
    if (normalized === "closed") {
      cancelDiscoveryProjection();
      resourceRouter?.cancelPendingRouteHandoff?.();
    }
    if (normalized === "closed" && currentResource === "narrative_explorer") {
      resourceRouter?.close?.();
      currentResource = null;
      currentMode = "passage";
      delete shell.dataset.companionResource;
      shell.classList.remove("is-resource-detail");
      overview.hidden = false;
      const back = panel.querySelector("[data-companion-back]");
      if (back) back.hidden = true;
      renderSelectionContext();
    }
    currentState = normalized;
    panel.dataset.companionState = normalized;
    panel.setAttribute("aria-expanded", String(normalized !== "closed"));
    document.body.classList.toggle("companion-sheet-open", compactViewport() && normalized !== "closed" && normalized !== "peek");
    document.body.classList.toggle("companion-sheet-peek", compactViewport() && normalized === "peek");
    document.body.classList.toggle("companion-sheet-full", normalized === "full");
    const peek = panel.querySelector("[data-companion-state-control='study'].companion-peek");
    if (peek) peek.hidden = normalized !== "peek";
    panel.querySelectorAll("[data-companion-state-control]").forEach((control) => {
      control.removeAttribute("aria-pressed");
      control.setAttribute("aria-controls", panel.id);
      if (control.dataset.companionStateControl === "full") {
        const expanded = normalized === "full";
        const label = expanded
          ? "Collapse Study Companion"
          : "Expand Study Companion";
        control.setAttribute("aria-expanded", String(expanded));
        control.setAttribute("aria-label", label);
        control.setAttribute("title", label);
      } else if (control.dataset.companionStateControl === "study") {
        control.setAttribute("aria-expanded", String(normalized === "study" || normalized === "full"));
      } else {
        control.removeAttribute("aria-expanded");
      }
    });
    panel.inert = normalized === "closed";
    updateReaderAccessibility(normalized);
    if (options.focus !== false && (normalized === "study" || normalized === "full")) {
      window.requestAnimationFrame(() => {
        const target = currentResource
          ? panel.querySelector("[data-companion-back]")
          : panel.querySelector("[data-companion-reference]");
        if (target) {
          if (target.matches("button, a[href], input, select, textarea, [tabindex]:not([tabindex='-1'])")) {
            target.removeAttribute("tabindex");
          } else {
            target.setAttribute("tabindex", "-1");
          }
          target.focus({preventScroll: true});
        }
      });
    }
    if (normalized === "closed" && lastTrigger?.isConnected) lastTrigger.focus({preventScroll: true});
    const transientSource = ["drag", "drag-cancel", "selection", "breakpoint", "keyboard"].includes(options.source);
    if (historyController && options.history !== false && !transientSource && !currentResource && previousState !== normalized) {
      const expanding = stateIndex(normalized) > stateIndex(previousState);
      if (expanding) historyController.push(historySnapshot());
      else historyController.replace(historySnapshot());
    } else if (historyController && options.source === "drag" && previousState !== normalized) {
      historyController.replace(historySnapshot());
    } else if (historyController && currentResource && options.source === "control" && previousState !== normalized) {
      historyController.replace(historySnapshot());
    }
  }

  function handleSelectionChange(nextSelection, change = {}) {
    cancelDiscoveryProjection();
    cancelTrailDiscovery();
    trailDiscoveryLoadedKey = "";
    editorialPreviewRequestSequence += 1;
    editorialPreviewController?.abort();
    editorialPreviewController = null;
    editorialPreviewPendingKey = "";
    editorialPreviewLoadedKey = "";
    resourceRouter?.cancelPendingRouteHandoff?.();
    const previousSelection = selection;
    const managedNarrativeSelection = resourceRouter?.isManagedReaderSelection?.(nextSelection, {
      source: change?.source || change?.detail?.source || "",
    }) === true;
    selection = nextSelection;
    saveStateController?.setSelection(selection);
    const contextChange = contextController?.setSelection?.(selection, {load: true}) || {changed: false};
    if (!managedNarrativeSelection && !restoringHistorySelection) resourceRouter?.handleReaderSelectionChange?.(selection);
    renderPassageActionContext();
    if (currentMode === "explore") {
      if (!currentResource) renderExploreOverview();
      return;
    }
    currentMode = "passage";
    if (exploreCatalogue) exploreCatalogue.hidden = true;
    if (currentResource) renderResourceHeader(currentResource);
    else renderSelectionContext();
    if (selection?.hasPassageSelection && compactViewport() && currentState === "closed") {
      setState("peek", {focus: false, history: false, source: "selection"});
      historyController?.replace(historySnapshot());
    }
    if (selection?.book && selection?.chapter) {
      if (contextChange.changed && !restoringHistorySelection) currentDetailId = "";
      if (contextChange.changed && isPassageContextResourceActive() && !managedNarrativeSelection) {
        void resourceRouter?.open?.(currentResource, {mode: currentMode});
      }
    } else {
      renderRecommendations({resources: {}});
      renderEntities([]);
    }
    if (!restoringHistorySelection
      && change?.source !== "subscribe"
      && selection?.book && selection?.chapter
      && selectionHistoryKey(previousSelection) !== selectionHistoryKey(selection)
      && currentResource !== "narrative_explorer") {
      const snapshot = historySnapshot();
      if (!sameHistorySelection(historyController?.current?.()?.selection, snapshot.selection)) {
        historyController?.push(snapshot);
      }
    }
  }

  function renderSelectionContext() {
    panel?.classList.remove("is-explore-mode");
    renderPassageDiscovery(contextController?.getRecord?.());
    if (!selection) return;
    if (exploreCatalogue && currentMode !== "explore") exploreCatalogue.hidden = true;
    const reference = selection.reference || "Chapter Companion";
    setText("[data-companion-reference]", reference);
    setText("[data-companion-peek-reference]", reference);
    const selectedText = selection.selectedText || (selection.chapter ? `Resources for ${reference}` : "");
    setText("[data-companion-selected-text]", selectedText);
    renderPassageActionContext();
    renderSuggestions();
  }

  function renderPassageDiscovery(record = {}) {
    void renderEditorialPreview();
    void renderTrailDiscovery();
    const section = panel.querySelector("[data-companion-passage-discovery]");
    if (!section) return;
    section.hidden = !selection?.book || !selection?.chapter;
    if (section.hidden) return;
    const discoveryHeading = section.querySelector("h4");
    if (discoveryHeading) {
      discoveryHeading.textContent = currentMode === "explore"
        ? "Research for the current passage"
        : "Research linked to this passage";
    }
    const list = section.querySelector("ul");
    const status = section.querySelector("[role='status']");
    const scopeNote = section.querySelector("[data-companion-discovery-scope-note]");
    const guidance = section.querySelector("[data-companion-discovery-guidance]");
    const emptyActions = section.querySelector("[data-companion-discovery-empty-actions]");
    const retryButton = section.querySelector("[data-companion-discovery-retry]");
    const viewAll = section.querySelector("[data-companion-view-all-research]");
    const discovery = record.context?.passage_discovery;
    const policy = window.BHFReaderPresentationPolicy;
    const records = Array.isArray(discovery?.records) ? discovery.records : [];
    const ranked = window.BHFCompanionDiscoveries?.rankPassageDiscoveries?.(records, selection, policy) || [];
    if (scopeNote) {
      const note = window.BHFCompanionDiscoveries?.discoverySelectionScopeNote?.(selection)
        || window.BHFNarrativeExplorer?.selectionScopeNote?.(
          selection,
          record.context?.reference || discoveryResearchReference(selection),
        ) || "";
      scopeNote.textContent = note;
      scopeNote.hidden = !note;
    }
    const rows = ranked.map(({item, resource, targetId, anchor, summary, caution}) => {
      const row = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "companion-discovery-entry";
      button.dataset.companionResource = resource;
      button.dataset.companionDetailId = targetId;
      const curation = item.curation && typeof item.curation === "object" ? item.curation : {};
      const curatedRelationship = item.record_kind === "curated_relationship";
      const sourceReferences = Array.isArray(curation.supporting_ckl_sources)
        ? curation.supporting_ckl_sources
        : [];
      const supportingSources = curatedRelationship
        ? (Array.isArray(item.supporting_ckl_sources) ? item.supporting_ckl_sources : [])
        : (Array.isArray(item.sources) ? item.sources : []);
      const sources = supportingSources.map(discoverySourceLabel).filter(Boolean);
      const sourceResolutionStatus = curatedRelationship
        ? sourceReferences.length
          ? sources.length ? "resolved" : "unavailable"
          : "not_recorded"
        : "";
      const overviewLabel = window.BHFCompanionDiscoveries?.discoveryEvidenceLabel?.(item, anchor)
        || "Research observation";
      const evidenceLabel = resource === "archaeology"
        ? discoveryEvidenceTypeLabel(item)
        : overviewLabel;
      const relationshipLabel = window.BHFCompanionDiscoveries?.discoveryRelationshipLabel?.(anchor)
        || "Linked to this passage";
      const interpretiveLimit = window.BHFCompanionDiscoveries?.discoveryUncertaintyNotes
        ? window.BHFCompanionDiscoveries.discoveryUncertaintyNotes(item, anchor, caution || curation.uncertainty)
        : [window.BHFCompanionDiscoveries?.discoveryRelationshipQualifier?.(anchor), caution || curation.uncertainty]
          .filter(Boolean).join(" ");
      button.dataset.companionDiscoveryRelationship = JSON.stringify({
        passageReference: selection?.reference || record.context?.reference || "",
        anchorReference: anchor.reference,
        relationship: anchor.relationship || item.original_relationship_type || "",
        relationshipScope: anchor.relationship_scope || "",
        summary,
        evidenceCategory: item.evidence_category || item.claim_type || "",
        evidenceLabel,
        relationshipLabel,
        textualObservation: curation.textual_observation || "",
        confidence: item.confidence || "",
        certainty: item.certainty || "",
        interpretationState: item.interpretation_state || "",
        why: curation.why || "",
        uncertainty: interpretiveLimit,
        selectionScopeNote: relationshipSelectionNote(anchor, selection),
        sources: curatedRelationship
          ? [...new Set(sources)]
          : [...new Set(sources)].slice(0, 8),
        sourceResolutionStatus,
      });
      const titleText = window.BHFCompanionDiscoveries?.discoveryTitle?.(item, anchor, summary)
        || item.title || anchor.reference;
      const title = document.createElement("strong");
      title.textContent = titleText;
      const meta = document.createElement("p");
      meta.className = "companion-summary-meta";
      const scopeLabel = window.BHFCompanionDiscoveries?.discoveryScopeLabel?.(anchor) || "Scripture relationship";
      const review = String(item.review_status || "").toLowerCase();
      const contentStatus = String(item.content_status || "").toLowerCase();
      const communityReview = item.community_review === true || contentStatus === "community_review" || item.publication_status === "community_review";
      const publicBeta = contentStatus === "public_beta" || contentStatus === "community_beta" || item.public_beta === true;
      const reviewLabel = item.domain === "ckl"
        ? (["approved", "reviewed"].includes(review)
          ? "Reviewed CKL scholarship"
          : review === "in_review" ? "CKL scholarship · in review" : "CKL scholarship · unreviewed")
        : communityReview
          ? "Community review · AI-assisted · not formally reviewed"
          : publicBeta
            ? "Public beta · AI-assisted · not formally reviewed"
            : "";
      const metaParts = [...new Set([
        reviewLabel,
        evidenceLabel, relationshipLabel, scopeLabel,
      ].filter(Boolean))];
      meta.textContent = `${metaParts.join(" · ")} · ${anchor.reference}`;
      const text = document.createElement("p");
      text.textContent = summary;
      const copy = document.createElement("span");
      copy.className = "companion-discovery-copy";
      copy.append(title, meta, text);
      if (interpretiveLimit) {
        const limit = document.createElement("p");
        limit.className = "companion-discovery-uncertainty";
        limit.textContent = `Limit: ${interpretiveLimit}`;
        copy.append(limit);
      }
      const chevron = document.createElement("span");
      chevron.className = "companion-discovery-chevron";
      chevron.setAttribute("aria-hidden", "true");
      chevron.textContent = "→";
      button.append(copy, chevron);
      button.setAttribute("aria-label", `Open ${titleText}: ${evidenceLabel}, ${scopeLabel}`);
      row.append(button);
      return row;
    });
    list.replaceChildren(...rows);
    const reference = selection?.reference || record.context?.reference || "this passage";
    if (viewAll) viewAll.textContent = `View all research linked to ${reference}`;
    const offline = record.context?.offline === true || window.navigator?.onLine === false;
    const loading = record.status === "loading" || record.status === "idle";
    const failed = record.status === "error";
    const unavailable = !failed && (!discovery || discovery.status === "unavailable");
    const partial = !failed && !unavailable && discovery?.status === "partial";
    const hasLinkedRecords = records.length > 0;
    const additionalResearchNote = window.BHFRuntimeConfig?.narrativeExplorerEnabled === true
      ? "Additional research may be available under Biblical Narrative."
      : "Additional research may be available in the research library.";
    if (loading) {
      status.textContent = "Looking for research linked to this passage…";
    } else if (failed) {
      status.textContent = offline
        ? `Research is not available on this device for ${reference}. Connect to load research.`
        : "Research is unavailable right now because it could not be loaded.";
    } else if (unavailable) {
      status.textContent = offline
        ? `Research for ${reference} is not available on this device right now.`
        : `Research for ${reference} is unavailable right now.`;
    } else if (partial) {
      status.textContent = offline
        ? "Research available on this device has partial coverage for this passage. Results may be incomplete."
        : "Some research sources are unavailable for this passage. Results may be incomplete.";
    } else if (!rows.length) {
      if (hasLinkedRecords) {
        status.textContent = offline
          ? `No featured discoveries are available for this selection in the research available on this device. ${additionalResearchNote}`
          : `No featured discoveries are available for this selection. ${additionalResearchNote}`;
      } else {
        status.textContent = offline
          ? `No research for ${reference} is available on this device yet.`
          : `No research is linked to ${reference} yet.`;
      }
    } else if (offline) {
      status.textContent = "Showing research available on this device.";
    } else {
      status.textContent = "";
    }
    const showCollections = !loading && (failed || unavailable || !rows.length);
    if (guidance) {
      guidance.textContent = showCollections
        ? `The research collections are general; they are not filtered to ${reference}.`
        : "";
      guidance.hidden = !showCollections;
    }
    const hasGeneralResearchAction = window.BHFRuntimeConfig?.narrativeExplorerEnabled === true && !offline;
    if (emptyActions) emptyActions.hidden = !showCollections || !(hasGeneralResearchAction || failed || unavailable);
    if (retryButton) retryButton.hidden = !(failed || unavailable);
  }

  async function renderEditorialPreview() {
    const section = panel?.querySelector("[data-companion-editorial-preview]");
    if (!section) return;
    section.hidden = !selection?.book || !selection?.chapter;
    if (section.hidden) {
      editorialPreviewRequestSequence += 1;
      editorialPreviewController?.abort();
      editorialPreviewController = null;
      editorialPreviewPendingKey = "";
      return;
    }
    if (runtime.editorialPreviewEnabled !== true) return;
    const query = new URLSearchParams({book: selection.book, chapter: String(selection.chapter)});
    if (selection.startVerse) query.set("verse_start", String(selection.startVerse));
    if (selection.endVerse) query.set("verse_end", String(selection.endVerse));
    const verseKey = [...new Set((selection.selectedVerses || []).map(Number).filter((value) => value > 0))].sort((a, b) => a - b).join(",");
    if (verseKey) query.set("selected_verses", verseKey);
    const key = `${selection.book}|${selection.chapter}|${selection.startVerse || ""}|${selection.endVerse || ""}|${verseKey}`;
    if (key === editorialPreviewLoadedKey || key === editorialPreviewPendingKey) return;
    const requestSequence = ++editorialPreviewRequestSequence;
    editorialPreviewController?.abort();
    const requestController = new AbortController();
    editorialPreviewController = requestController;
    editorialPreviewPendingKey = key;
    const list = section.querySelector("ul");
    const status = section.querySelector("[data-editorial-preview-status]");
    const browse = section.querySelector("[data-editorial-preview-browse]");
    if (!list || !status) return;
    list.replaceChildren();
    if (browse) {
      browse.hidden = true;
      browse.textContent = "";
    }
    status.textContent = "Loading local draft research…";
    try {
      const response = await fetch(`/api/research/naked-bible/editorial-preview/passages?${query}`, {
        headers: {Accept: "application/json"},
        cache: "no-store",
        credentials: "same-origin",
        signal: requestController.signal,
      });
      if (!response.ok) throw new Error("Local editorial preview unavailable");
      const payload = await response.json();
      if (requestSequence !== editorialPreviewRequestSequence
        || requestController.signal.aborted
        || editorialPreviewPendingKey !== key) return;
      const observations = Array.isArray(payload.observations) ? payload.observations : [];
      list.replaceChildren();
      status.textContent = observations.length
        ? `${observations.length} Naked Bible Podcast draft observation${observations.length === 1 ? "" : "s"} linked to this passage · local preview only`
        : "No local draft observations are linked to this selection.";
      if (browse && observations.length) {
        browse.hidden = false;
        browse.dataset.companionResource = "naked_bible_preview";
        browse.dataset.companionResourceLabel = "Naked Bible draft observations";
        browse.textContent = `Browse all ${observations.length} draft observation${observations.length === 1 ? "" : "s"} linked to this passage`;
      }
      editorialPreviewLoadedKey = key;
    } catch (error) {
      if (error?.name === "AbortError" || requestSequence !== editorialPreviewRequestSequence
        || editorialPreviewPendingKey !== key) return;
      list.replaceChildren();
      if (browse) browse.hidden = true;
      status.textContent = "Local editorial preview is unavailable right now.";
    } finally {
      if (requestSequence === editorialPreviewRequestSequence && editorialPreviewPendingKey === key) {
        editorialPreviewPendingKey = "";
        editorialPreviewController = null;
      }
    }
  }

  async function renderTrailDiscovery() {
    const section = panel?.querySelector("[data-companion-trail-discovery]");
    if (!section) return;
    const visible = Boolean(selection?.book && selection?.chapter);
    if (!visible) {
      cancelTrailDiscovery();
      trailDiscoveryLoadedKey = "";
      section.hidden = true;
      section.querySelector("[data-companion-trail-choices]")?.replaceChildren();
      return;
    }
    const previewEnabled = runtime.editorialPreviewEnabled === true;
    const query = new URLSearchParams({
      book: selection.book,
      chapter: String(selection.chapter),
      limit: "3",
    });
    if (selection.startVerse) query.set("verse_start", String(selection.startVerse));
    if (selection.endVerse) query.set("verse_end", String(selection.endVerse));
    const verseKey = [...new Set((selection.selectedVerses || []).map(Number)
      .filter((value) => Number.isInteger(value) && value > 0))].sort((a, b) => a - b).join(",");
    if (verseKey) query.set("selected_verses", verseKey);
    if (previewEnabled) query.set("preview", "true");
    const key = [
      selection.book, selection.chapter, selection.startVerse || "", selection.endVerse || "",
      verseKey, previewEnabled ? "preview" : "public",
    ].join("|");
    if (key === trailDiscoveryLoadedKey || key === trailDiscoveryPendingKey) return;
    cancelTrailDiscovery();
    const requestSequence = ++trailDiscoveryRequestSequence;
    const requestController = new AbortController();
    trailDiscoveryController = requestController;
    trailDiscoveryPendingKey = key;
    const list = section.querySelector("[data-companion-trail-choices]");
    const status = section.querySelector("[data-companion-trail-discovery-status]");
    const viewAll = section.querySelector("[data-companion-trail-view-all]");
    if (!list || !status) return;
    list.replaceChildren();
    if (viewAll) {
      viewAll.hidden = true;
      delete viewAll.dataset.companionResource;
      delete viewAll.dataset.companionResearchTrails;
    }
    section.hidden = true;
    status.textContent = "";
    try {
      const response = await fetch(`/api/research/trails?${query}`, {
        headers: {Accept: "application/json"},
        cache: "no-store",
        credentials: "same-origin",
        signal: requestController.signal,
      });
      if (!response.ok) throw new Error("Research trails unavailable");
      const payload = await response.json();
      if (requestSequence !== trailDiscoveryRequestSequence
        || requestController.signal.aborted
        || trailDiscoveryPendingKey !== key) return;
      const trails = Array.isArray(payload.trails)
        ? payload.trails.filter((trail) => Number(trail.available_step_count ?? trail.step_count ?? 0) > 0)
        : [];
      trailDiscoveryLoadedKey = key;
      if (!trails.length) {
        section.hidden = true;
        list.replaceChildren();
        return;
      }
      const total = Number(payload.total ?? trails.length);
      section.hidden = false;
      const publicBetaTrails = trails.some((trail) => ["public_beta", "community_beta"].includes(trail.status));
      status.textContent = previewEnabled
        ? `This passage appears in ${total} draft research trail${total === 1 ? "" : "s"} · local preview.`
        : `This passage appears in ${total} community beta research trail${total === 1 ? "" : "s"}${publicBetaTrails ? " · AI-assisted and not formally reviewed scholarship" : ""}.`;
      const choices = trails.slice(0, 3).map((trail) => {
        const choice = document.createElement("button");
        choice.type = "button";
        choice.className = "companion-trail-choice";
        choice.dataset.companionResource = "research_trail";
        choice.dataset.companionResourceLabel = "Research trail";
        choice.dataset.companionTrailId = String(trail.trail_id || "");
        choice.dataset.companionTrailStep = "1";
        choice.dataset.companionTrailPreview = previewEnabled ? "true" : "false";
        choice.setAttribute("aria-label", `Follow research trail: ${trail.title || trail.trail_id}`);
        const title = document.createElement("strong");
        title.textContent = trail.title || trail.trail_id || "Research trail";
        const meta = document.createElement("span");
        const available = Number(trail.available_step_count ?? trail.step_count ?? 0);
        const steps = Number(trail.step_count ?? available);
        const trailStatus = ["public_beta", "community_beta"].includes(trail.status)
          ? `${trail.status === "community_beta" ? "community beta" : "public beta"} · AI-assisted · not formally reviewed scholarship`
          : trail.review_status || trail.status || "draft";
        meta.textContent = `${available} of ${steps} ordered step${steps === 1 ? "" : "s"} available · ${trailStatus}`;
        choice.append(title, meta);
        return choice;
      });
      list.replaceChildren(...choices);
      if (viewAll) {
        if (total > trails.length) {
          viewAll.hidden = false;
          viewAll.textContent = `View all ${total} matching research trails`;
          viewAll.dataset.companionResource = "browse_research";
          viewAll.dataset.companionResourceLabel = "Research library";
          viewAll.dataset.companionResourceMode = currentMode;
          viewAll.dataset.companionResearchTrails = "true";
          viewAll.dataset.companionTrailPreview = previewEnabled ? "true" : "false";
        } else {
          viewAll.hidden = true;
          delete viewAll.dataset.companionResource;
        }
      }
    } catch (error) {
      if (error?.name === "AbortError" || requestSequence !== trailDiscoveryRequestSequence
        || trailDiscoveryPendingKey !== key) return;
      trailDiscoveryLoadedKey = "";
      section.hidden = true;
      list.replaceChildren();
    } finally {
      if (requestSequence === trailDiscoveryRequestSequence && trailDiscoveryPendingKey === key) {
        trailDiscoveryPendingKey = "";
        trailDiscoveryController = null;
      }
    }
  }

  function cancelTrailDiscovery() {
    trailDiscoveryRequestSequence += 1;
    trailDiscoveryController?.abort();
    trailDiscoveryController = null;
    trailDiscoveryPendingKey = "";
  }

  function discoverySourceLabel(source) {
    if (!source || typeof source !== "object") return String(source || "");
    const title = source.title || source.bibliographic_details?.title || source.id || "";
    const author = source.author || "";
    const year = source.year ? String(source.year) : "";
    const locator = source.locator || "";
    const attribution = [author, year].filter(Boolean).join(", ");
    return `${title}${attribution ? ` (${attribution})` : ""}${locator ? ` · ${locator}` : ""}`;
  }

  function discoveryEvidenceTypeLabel(item) {
    return String(item?.evidence_category || "Archaeology record")
      .replaceAll("_", " ")
      .replace(/\b\w/g, (letter) => letter.toUpperCase());
  }

  function renderPassageActionContext() {
    setText("[data-passage-action-reference]", selection?.reference || "");
    if (actionStrip) actionStrip.hidden = selection?.hasPassageSelection !== true;
  }

  function renderLoadingState() {
    const recommended = panel.querySelector("[data-companion-recommended]");
    if (recommended) {
      const status = document.createElement("p");
      status.className = "visually-hidden";
      status.setAttribute("role", "status");
      status.textContent = `Loading study resources for ${selection?.reference || "this passage"}…`;
      recommended.replaceChildren(status, skeleton(), skeleton(), skeleton(), skeleton());
    }
    const deeper = panel.querySelector("[data-companion-deeper]");
    if (deeper) deeper.replaceChildren(skeleton("row"), skeleton("row"));
  }

  function renderRecommendations(availability = {}) {
    panel?.querySelectorAll("[data-companion-availability-error]").forEach((item) => item.remove());
    const engine = window.BHFStudyRecommendations;
    const ranking = engine.rank(selection, availability);
    const geographyResources = new Set(["maps", "places"]);
    const recommendedResources = ranking.recommended.filter((resource) => !geographyResources.has(resource.id));
    const deeperResources = ranking.deeper.filter((resource) => !geographyResources.has(resource.id));
    const remainingResources = ranking.all.filter((resource) => !geographyResources.has(resource.id));
    const recommended = panel.querySelector("[data-companion-recommended]");
    const deeper = panel.querySelector("[data-companion-deeper]");
    const reason = panel.querySelector("[data-companion-recommendation-reason]");
    if (reason) reason.textContent = ranking.reason;
    if (recommended) {
      recommended.replaceChildren(...recommendedResources.map((resource) => resourceCard(resource)));
      if (!recommendedResources.length) recommended.append(emptyAvailability("No verified resources are available for this selection."));
    }
    if (deeper) deeper.replaceChildren(...deeperResources.map((resource) => resourceRow(resource)));
    setText("[data-companion-resource-count]", `${remainingResources.length} study resources available`);
  }

  function renderAvailabilityError(message) {
    const overview = panel.querySelector("[data-companion-overview]");
    if (!overview) return;
    const existing = overview.querySelector("[data-companion-availability-error]");
    existing?.remove();
    const alert = emptyAvailability(message, true);
    alert.dataset.companionAvailabilityError = "";
    overview.prepend(alert);
    setText("[data-companion-recommendation-reason]", "Local resources remain usable even when availability cannot be refreshed.");
    setText("[data-companion-resource-count]", "Resource availability unknown");
  }

  function emptyAvailability(message, error = false) {
    const item = document.createElement("p");
    item.className = error ? "companion-availability-error" : "companion-availability-empty";
    if (error) item.setAttribute("role", "alert");
    item.textContent = message;
    return item;
  }

  function renderExploreOverview() {
    panel?.classList.add("is-explore-mode");
    if (selection?.book && selection?.chapter) {
      const reference = selection.reference || `${selection.book} ${selection.chapter}`;
      setText("[data-companion-reference]", `Explore · ${reference}`);
      setText("[data-companion-selected-text]", `Research for ${reference} and research collections.`);
    }
    renderPassageDiscovery();
    if (exploreCatalogue) exploreCatalogue.hidden = false;
    const subjects = [
      ["biblical_narrative", "Biblical Narrative", "Explore narrative observations and recorded literary relationships."],
      ["archaeology_ancient_history", "Archaeology & Ancient History", "Explore material evidence and historical context."],
      ["biblical_geography", "Biblical Geography", "Explore places, routes, and recorded geographical relationships."],
      ["divine_council_cosmic_geography", "Divine Council & Cosmic Geography", "Explore recorded readings of divine assembly and sacred space."],
      ["themes_biblical_connections", "Themes & Biblical Connections", "Explore themes and documented relationships between texts."],
      ["people_events_relationships", "People, Events & Relationships", "Explore people, events, groups, and institutions."],
      ["language_text", "Language & Text", "Explore language observations, translation questions, and textual evidence."],
    ].map(([categoryId, label, description]) => ({
      id: "browse_research", researchSubject: categoryId, label, description, icon: "◇",
    }));
    const editorialTrails = runtime.editorialPreviewEnabled === true;
    const publicTrails = runtime.publicResearchTrailsAvailable === true;
    const collections = [
      {id: "browse_research", mode: "explore", label: "Research Library", description: "Search and filter records across available research sources.", icon: "⌕"},
      ...(editorialTrails || publicTrails ? [{
        id: "browse_research",
        mode: "explore",
        label: editorialTrails ? "Research Trails · local preview" : "Research Trails · community beta",
        description: editorialTrails
          ? "Browse draft research trails in the local editorial preview."
          : "Browse community beta research trails. AI-assisted observations, not formally reviewed scholarship; all recorded steps are shown with public beta or community review labels.",
        researchState: {scope: "trails", preview: editorialTrails},
        icon: "❖",
      }] : []),
      {id: "archaeology", mode: "explore", label: "Browse the Archaeology collection", description: "Open the complete archaeology catalog and its record details.", icon: "▥"},
      {id: "maps", mode: "explore", label: "Open Biblical Geography", description: "Browse places, maps, and journeys.", icon: "⌖"},
      {id: "commentary", mode: "explore", label: "Tyndale Study Notes", description: "Open the independently attributed passage commentary service.", icon: "▤"},
      {href: "/research/naked-bible", label: "Naked Bible Podcast episode catalogue", description: "Browse episode records. Catalogue entries do not imply a research observation.", icon: "◉"},
      ...(runtime.editorialPreviewEnabled === true ? [{
        href: "/research/naked-bible/editorial-preview",
        label: "General Research & Hermeneutical Principles · local preview",
        description: "Local editorial preview · unpublished research.",
        icon: "◇",
      }] : []),
    ];
    panel.querySelector("[data-companion-recommended]")?.replaceChildren(...subjects.map(resourceRow));
    panel.querySelector("[data-companion-deeper]")?.replaceChildren(...collections.map(resourceRow));
    setText("[data-companion-resource-count]", `${subjects.length} subjects · ${collections.length} source collections and tools`);
    panel.querySelector("[data-companion-entities-section]")?.setAttribute("hidden", "");
  }

  function renderPlacesLocationsDiscoveries(context = {}, target, requestedSelection = selection) {
    const visible = currentMode === "passage"
      && currentResource === "places_locations"
      && Boolean(target);
    const narrativeExplorerEnabled = window.BHFRuntimeConfig?.narrativeExplorerEnabled === true;
    const identitySignature = citedRecordIdentitySignature(context);
    const selectionKey = narrativeProjectionRequestKey(requestedSelection);
    const contextReference = normalizeDiscoveryReference(context.reference);
    const selectionReference = normalizeDiscoveryReference(requestedSelection?.reference);
    const renderWalkLand = (verifiedProjection = null) => {
      window.BHFCompanionDiscoveries?.render?.(target, context, {
        visible: visible === true,
        showEmpty: true,
        narrativeExplorerEnabled,
        ...(verifiedProjection ? {verifiedProjection} : {}),
      });
    };
    if (
      !visible
      || !narrativeExplorerEnabled
      || !identitySignature
      || !selectionKey
      || !contextReference
      || contextReference !== selectionReference
      || typeof window.BHFNarrativeExplorer?.load !== "function"
    ) {
      cancelDiscoveryProjection();
      renderWalkLand();
      return;
    }

    const cacheKey = `${selectionKey}\u0000${identitySignature}`;
    if (discoveryProjectionCache && discoveryProjectionCacheKey === cacheKey) {
      renderWalkLand(discoveryProjectionCache);
      return;
    }
    if (discoveryProjectionPendingKey === cacheKey) {
      discoveryProjectionPendingContext = context;
      discoveryProjectionPendingTarget = target;
      renderWalkLand();
      return;
    }

    cancelDiscoveryProjection();
    const requestSequence = ++discoveryProjectionSequence;
    const requestController = new AbortController();
    discoveryProjectionController = requestController;
    discoveryProjectionPendingKey = cacheKey;
    discoveryProjectionPendingContext = context;
    discoveryProjectionPendingTarget = target;
    renderWalkLand();
    Promise.resolve()
      .then(() => window.BHFNarrativeExplorer.load(requestedSelection, {signal: requestController.signal}))
      .then((projection) => {
        if (
          requestSequence !== discoveryProjectionSequence
          || requestController.signal.aborted
          || narrativeProjectionRequestKey(selection) !== selectionKey
          || currentResource !== "places_locations"
          || currentMode !== "passage"
        ) return;
        const latestContext = discoveryProjectionPendingContext || context;
        const latestTarget = discoveryProjectionPendingTarget || target;
        discoveryProjectionController = null;
        discoveryProjectionPendingKey = "";
        discoveryProjectionPendingContext = null;
        discoveryProjectionPendingTarget = null;
        discoveryProjectionCacheKey = cacheKey;
        discoveryProjectionCache = projection;
        if (latestTarget.isConnected === false) return;
        if (latestContext === context && latestTarget === target) renderWalkLand(projection);
        else window.BHFCompanionDiscoveries?.render?.(latestTarget, latestContext, {
          visible: true,
          showEmpty: true,
          narrativeExplorerEnabled: true,
          verifiedProjection: projection,
        });
      })
      .catch((_error) => {
        if (requestSequence !== discoveryProjectionSequence || requestController.signal.aborted) return;
        discoveryProjectionController = null;
        discoveryProjectionPendingKey = "";
        discoveryProjectionPendingContext = null;
        discoveryProjectionPendingTarget = null;
        discoveryProjectionCacheKey = "";
        discoveryProjectionCache = null;
        // The initial render retains the original evidence and generic actions.
      });
  }

  function cancelDiscoveryProjection() {
    discoveryProjectionSequence += 1;
    discoveryProjectionController?.abort();
    discoveryProjectionController = null;
    discoveryProjectionPendingKey = "";
    discoveryProjectionPendingContext = null;
    discoveryProjectionPendingTarget = null;
    discoveryProjectionCacheKey = "";
    discoveryProjectionCache = null;
  }

  function narrativeProjectionRequestKey(value) {
    try {
      return window.BHFNarrativeExplorer?.urlFor?.(value) || "";
    } catch (_error) {
      return "";
    }
  }

  function normalizeDiscoveryReference(value) {
    return String(value || "").trim().toLowerCase()
      .replace(/[\u2010-\u2015\u2212]/g, "-")
      .replace(/\s+/g, " ");
  }

  function citedRecordIdentitySignature(context) {
    const evidenceIds = new Set();
    (Array.isArray(context?.presentation_packet?.cards) ? context.presentation_packet.cards : [])
      .filter((card) => card?.type === "walk_the_land")
      .forEach((card) => (Array.isArray(card.evidence_ids) ? card.evidence_ids : [])
        .forEach((id) => evidenceIds.add(id)));
    const identities = (Array.isArray(context?.presentation_evidence) ? context.presentation_evidence : [])
      .filter((item) => evidenceIds.has(item?.id))
      .map((item) => {
        const identity = item?.ckl_record_identity;
        if (!identity || typeof identity !== "object") return "";
        const values = [identity.object_id, identity.record_kind, identity.record_id];
        if (values.some((value) => typeof value !== "string" || !value || value.trim() !== value)) return "";
        if (!["claim", "evidence"].includes(identity.record_kind)) return "";
        return JSON.stringify([item.id, ...values]);
      })
      .filter(Boolean);
    return [...new Set(identities)].sort().join("|");
  }

  function renderEntities(entities) {
    const section = panel.querySelector("[data-companion-entities-section]");
    const list = panel.querySelector("[data-companion-entities]");
    if (!section || !list || currentMode !== "passage") return;
    const useful = entities.slice(0, 6);
    section.hidden = useful.length === 0;
    list.replaceChildren(...useful.map((entity) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "companion-entity-chip";
      button.dataset.companionEntity = entity.id || entity.title || entity.name;
      const label = document.createElement("strong");
      label.textContent = entity.title || entity.name || entity.id;
      const type = document.createElement("span");
      type.textContent = String(entity.type || "Context").replaceAll("_", " ");
      button.append(label, type);
      return button;
    }));
  }

  function renderSuggestions(questions = null) {
    const target = panel.querySelector("[data-companion-suggestions]");
    const engine = window.BHFStudyRecommendations;
    if (!target || !engine) return;
    const suggestedQuestions = questions || engine.suggestedQuestions(selection);
    target.replaceChildren(...suggestedQuestions.map((question) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "companion-suggestion";
      button.dataset.companionQuestion = question;
      button.textContent = question;
      return button;
    }));
  }

  function resourceCard(resource) {
    const isLink = Boolean(resource.href);
    const button = document.createElement(isLink ? "a" : "button");
    if (isLink) button.href = resource.href;
    else button.type = "button";
    button.className = "companion-resource-card";
    if (!isLink) {
      button.dataset.companionResource = resource.id;
      button.dataset.companionResourceLabel = resource.label;
      if (resource.mode) button.dataset.companionResourceMode = resource.mode;
      if (resource.categoryId) button.dataset.companionCategory = resource.categoryId;
      if (resource.researchSubject) button.dataset.companionResearchSubject = resource.researchSubject;
      if (resource.researchState && typeof resource.researchState === "object") {
        button.dataset.companionResearchState = JSON.stringify(resource.researchState);
      }
    }
    const icon = document.createElement("span");
    icon.className = "companion-resource-icon";
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = resource.icon || "◇";
    const content = document.createElement("span");
    const label = document.createElement("strong");
    label.textContent = resource.label;
    const description = document.createElement("small");
    description.textContent = resource.count > 0
      ? `${resource.description || "Open this resource"} · ${resource.count}`
      : resource.description || "Open this resource";
    content.append(label, description);
    const arrow = document.createElement("span");
    arrow.setAttribute("aria-hidden", "true");
    arrow.textContent = "→";
    button.append(icon, content, arrow);
    return button;
  }

  function resourceRow(resource) {
    const row = resourceCard(resource);
    row.classList.replace("companion-resource-card", "companion-resource-row");
    return row;
  }

  function skeleton(kind = "card") {
    const item = document.createElement("div");
    item.className = `companion-skeleton companion-skeleton-${kind}`;
    item.setAttribute("aria-hidden", "true");
    return item;
  }

  function showOverview(options = {}) {
    if (currentResource && options.history !== false) {
      historyController?.backFromResource(() => showOverview({...options, history: false}));
      return;
    }
    const previousResourceTrigger = lastResourceTrigger;
    cancelDiscoveryProjection();
    resourceRouter?.close?.();
    currentResource = null;
    currentDetailId = "";
    currentDetailSource = "";
    currentTrailState = null;
    currentDiscoveryRelationship = null;
    delete shell.dataset.companionResource;
    currentMode = options.mode || currentMode || "passage";
    if (exploreCatalogue) exploreCatalogue.hidden = currentMode !== "explore";
    shell.classList.remove("is-resource-detail");
    overview.hidden = false;
    panel.querySelector("[data-companion-back]").hidden = true;
    if (currentMode === "explore") {
      renderExploreOverview();
      if ((options.reload !== false || !contextController?.matchesSelection?.())
        && selection?.book && selection?.chapter) {
        contextController?.schedule?.();
      }
    } else {
      renderSelectionContext();
      if (options.reload !== false || !contextController?.matchesSelection?.()) contextController?.schedule?.();
    }
    setState(options.state || "study", {
      focus: options.focus,
      history: options.history,
      source: options.source || "navigation",
    });
    if (options.focus !== false) {
      window.requestAnimationFrame(() => {
        const triggerIsVisible = previousResourceTrigger?.isConnected
          && !previousResourceTrigger.closest("[hidden], [inert]")
          && previousResourceTrigger.getClientRects().length > 0;
        const target = triggerIsVisible
          ? previousResourceTrigger
          : currentState === "peek"
            ? panel.querySelector('[data-companion-state-control="study"]')
            : panel.querySelector("[data-companion-reference]");
        if (!target) return;
        if (!target.matches("button, a[href], input, select, textarea, [tabindex]:not([tabindex='-1'])")) {
          target.setAttribute("tabindex", "-1");
        }
        target.focus({preventScroll: true});
      });
    }
  }

  async function openResource(resourceId, options = {}) {
    const requestedResourceId = resourceId;
    if (resourceId === "compare_translations") resourceId = "translation_comparison";
    cancelDiscoveryProjection();
    if (options.trigger) lastResourceTrigger = options.trigger;
    if (options.mode) currentMode = options.mode;
    if (resourceId === "maps") {
      const acknowledgment = await openLegacyResource(resourceId, options);
      return options.mapFocus?.acknowledgeFocus === true ? acknowledgment : undefined;
    }
    if (resourceId === "browse_research") {
      const initial = options.researchState
        || (currentResource === "browse_research" && currentResearchState)
        || (currentMode === "passage"
          ? {scope: "passage", preview: runtime.editorialPreviewEnabled === true}
          : {scope: "all", preview: runtime.editorialPreviewEnabled === true});
      currentResearchState = window.BHFUnifiedResearchLibrary?.normalizeState?.(initial, selection) || initial;
      currentTrailState = null;
    }
    if (resourceId === "research_trail") {
      const previousTrail = currentResource === "research_trail" && currentTrailState
        ? currentTrailState
        : null;
      const incoming = options.trailReader && typeof options.trailReader === "object"
        ? options.trailReader
        : {};
      const trailId = String(incoming.trailId || options.trailId || previousTrail?.trailId || "").trim();
      if (!trailId) return false;
      const sameTrail = previousTrail?.trailId === trailId;
      const originSelection = incoming.originSelection
        || (sameTrail ? previousTrail.originSelection : null)
        || currentTrailOriginSelection();
      const originReader = incoming.originReader
        || (sameTrail ? previousTrail.originReader : null)
        || window.BHFReader?.getNavigationState?.()
        || null;
      const originMode = incoming.originMode
        || (sameTrail ? previousTrail.originMode : "")
        || (currentMode === "explore" ? "explore" : "passage");
      const returnResearchState = incoming.returnResearchState
        || (sameTrail ? previousTrail.returnResearchState : null)
        || (currentResource === "browse_research" && currentResearchState
          ? JSON.parse(JSON.stringify(currentResearchState))
          : null);
      currentTrailState = normalizeTrailState({
        ...(sameTrail ? previousTrail : {}),
        ...incoming,
        trailId,
        stepOrder: Number(incoming.stepOrder || options.stepOrder || (sameTrail ? previousTrail.stepOrder : 1)) || 1,
        preview: incoming.preview !== undefined
          ? incoming.preview === true
          : options.preview !== undefined
            ? options.preview === true
            : sameTrail ? previousTrail.preview === true : runtime.editorialPreviewEnabled === true,
        ...(originSelection ? {originSelection} : {}),
        ...(originReader ? {originReader} : {}),
        ...(returnResearchState ? {returnResearchState} : {}),
        originMode,
      });
    } else if (resourceId !== "research_trail") {
      currentTrailState = null;
    }
    if (options.routeHandoff) {
      if (resourceId !== "narrative_explorer") return false;
      return await resourceRouter?.open?.("narrative_explorer", {
        mode: currentMode,
        trigger: options.trigger,
        routeHandoff: options.routeHandoff,
      }) === true;
    }
    const engine = window.BHFStudyRecommendations;
    const resource = requestedResourceId === "narrative_explorer"
      ? {label: options.label || "Biblical Narrative"}
      : requestedResourceId === "places_locations"
        ? {label: options.label || "Biblical Geography"}
      : requestedResourceId === "research_trail"
        ? {label: options.label || "Research trail"}
      : engine?.resources?.[requestedResourceId]
      || engine?.resources?.[resourceId]
      || {label: options.label || "Study Resource"};
    if (!(resourceId === "narrative_explorer" && currentResource === resourceId)) {
      ensureResourceVisible(resourceId, resource, {state: options.state});
    }
    currentDetailId = ["canonical", "archaeology", "naked_bible"].includes(resourceId) ? options.detailId || "" : "";
    currentDetailSource = resourceId === "naked_bible"
      && options.detailSource === "editorial_preview"
      && runtime.editorialPreviewEnabled === true
      ? "editorial_preview"
      : "";
    currentDiscoveryRelationship = currentDetailId && options.discoveryRelationship
      && typeof options.discoveryRelationship === "object"
      ? options.discoveryRelationship
      : null;
    const previous = historyController?.current?.();
    const trailStateChanged = resourceId === "research_trail"
      && (previous?.resource !== "research_trail"
        || trailStateSignature(previous?.trailReader) !== trailStateSignature(currentTrailState));
    if (options.history !== false && (previous?.resource !== resourceId
      || (previous?.detailId || "") !== currentDetailId
      || (previous?.detailSource || "") !== currentDetailSource
      || discoveryRelationshipSignature(previous?.discoveryRelationship)
        !== discoveryRelationshipSignature(currentDiscoveryRelationship)
      || trailStateChanged)) {
      historyController?.push(historySnapshot());
    }

    const opened = await resourceRouter?.open?.(resourceId, {
      mode: currentMode,
      trail: options.trail,
      ...(options.narrativeView || options.view
        ? {view: options.narrativeView || options.view}
        : {}),
      ...(options.contextTopicId ? {contextTopicId: options.contextTopicId} : {}),
      trigger: options.trigger,
      ...(currentDetailId ? {detailId: currentDetailId} : {}),
      ...(currentDetailSource ? {detailSource: currentDetailSource} : {}),
      ...(currentDiscoveryRelationship ? {discoveryRelationship: currentDiscoveryRelationship} : {}),
      ...(resourceId === "browse_research" && currentResearchState ? {researchState: currentResearchState} : {}),
      ...(resourceId === "research_trail" && currentTrailState ? {trailReader: currentTrailState} : {}),
    });
    if (opened) {
      if ((options.narrativeView || options.view) && historyController) {
        historyController.replace(historySnapshot());
      }
      return true;
    }
    openLegacyResource(resourceId, options);
    return false;
  }

  async function openLegacyResource(resourceId, options = {}) {
    const actions = window.BHFStudyActions;
    if (resourceId === "commentary") {
      actions?.openWorkspaceTab?.("commentary");
    } else if (resourceId === "canonical") {
      actions?.openWorkspaceTab?.("context");
    } else if (resourceId === "maps") {
      // Maps is one of the legacy workspace panes nested inside the companion.
      // Mark it as the active resource and keep the companion visible so the
      // pane is not hidden (or left inside an inert, closed mobile sheet).
      ensureResourceVisible(
        resourceId,
        window.BHFStudyRecommendations?.resources?.maps,
        {focus: false},
      );
      if (options.history !== false && historyController?.current()?.resource !== resourceId) {
        historyController?.push(historySnapshot());
      }
      const selectedContext = window.BHFStudySelection?.getState?.();
      const baseMapContext = currentMode === "explore"
        ? {mode: "browse"}
        : selectedContext;
      const mapFocus = options.mapFocus || {};
      const requestsAcknowledgment = mapFocus.acknowledgeFocus === true;
      const mapContext = {
        ...(baseMapContext || {}),
        ...(mapFocus.kind === "route" && mapFocus.targetId
          ? {focusRouteId: mapFocus.targetId}
          : {}),
        ...(mapFocus.kind === "place" && mapFocus.targetId
          ? {focusPlaceId: mapFocus.targetId}
          : {}),
        ...(requestsAcknowledgment
          ? {
            acknowledgeFocus: true,
            focusKind: mapFocus.kind,
            focusTargetId: mapFocus.targetId,
          }
          : {}),
      };
      const passageOrBrowseContext = mapContext?.book && mapContext?.chapter
        ? mapContext
        : {...mapContext, mode: "browse"};
      if (typeof window.BHFMaps?.openMapPanel === "function") {
        const acknowledgment = await window.BHFMaps.openMapPanel(passageOrBrowseContext);
        if (!requestsAcknowledgment) return undefined;
        return acknowledgment?.status
          ? acknowledgment
          : mapFocusAcknowledgment(mapFocus, "unavailable", "map_panel_did_not_acknowledge_focus");
      }
      // The MapPanel module can still be loading on a fresh page. The shared
      // action bridge queues the context until it becomes available.
      try {
        await actions?.perform?.("open_map_panel", passageOrBrowseContext);
      } catch (_error) {
        if (requestsAcknowledgment) {
          return mapFocusAcknowledgment(mapFocus, "failed", "map_panel_open_failed");
        }
      }
      return requestsAcknowledgment
        ? mapFocusAcknowledgment(mapFocus, "unavailable", "map_panel_not_ready")
        : undefined;
    } else if (RESOURCE_ACTIONS.has(resourceId)) {
      await actions?.perform?.(resourceId);
    }
  }

  function mapFocusAcknowledgment(mapFocus, status, reason) {
    return {
      status,
      requestedKind: String(mapFocus?.kind || ""),
      requestedId: String(mapFocus?.targetId || ""),
      selectedKind: null,
      selectedId: null,
      reason,
    };
  }

  function ensureResourceVisible(resourceId, resource = null, options = {}) {
    const engine = window.BHFStudyRecommendations;
    const resolved = resource || engine?.resources?.[resourceId] || {label: "Study Resource"};
    currentResource = resourceId;
    currentDetailId = "";
    currentDetailSource = "";
    currentDiscoveryRelationship = null;
    if (!options.preserveResourceRouter) resourceRouter?.close?.();
    shell.dataset.companionResource = resourceId;
    shell.classList.add("is-resource-detail");
    overview.hidden = true;
    const back = panel.querySelector("[data-companion-back]");
    if (back) {
      back.hidden = false;
      back.setAttribute("aria-label", `Back to ${selection?.reference || "passage"} overview`);
    }
    renderResourceHeader(resourceId, resolved);
    setState(options.state || (compactViewport() ? "full" : "study"), {
      focus: options.focus,
      history: false,
    });
  }

  function showPersonalResource(resourceId, label) {
    const shouldPush = historyController?.current?.()?.resource !== resourceId;
    ensureResourceVisible(resourceId, {label: label || "My Study"});
    if (shouldPush) historyController?.push(historySnapshot());
  }

  function handleCompanionClick(event) {
    const presentationAction = event.target.closest("[data-presentation-action]");
    if (presentationAction) {
      handlePresentationAction(presentationAction);
      return;
    }
    const resource = event.target.closest("[data-companion-resource]");
    if (resource && resource !== shell) {
      const categoryId = resource.dataset.companionCategory || "";
      let discoveryRelationship = null;
      if (resource.dataset.companionDiscoveryRelationship) {
        try { discoveryRelationship = JSON.parse(resource.dataset.companionDiscoveryRelationship); } catch (_error) { /* ignore invalid optional detail */ }
      }
      let researchState = null;
      if (resource.dataset.companionResearchState) {
        try { researchState = JSON.parse(resource.dataset.companionResearchState); } catch (_error) { researchState = null; }
      }
      if (resource.dataset.companionResearchSubject) {
        researchState = {scope: "all", subject: resource.dataset.companionResearchSubject};
      }
      if (resource.dataset.companionResearchTrails === "true") {
        const reference = selection?.reference || "";
        researchState = {
          scope: "trails",
          preview: resource.dataset.companionTrailPreview === "true",
          reference,
        };
      }
      const trailId = resource.dataset.companionTrailId || "";
      openResource(resource.dataset.companionResource, {
        trigger: resource,
        label: resource.dataset.companionResourceLabel,
        mode: resource.dataset.companionResourceMode,
        detailId: resource.dataset.companionDetailId,
        detailSource: resource.dataset.companionDetailSource,
        ...(researchState ? {researchState} : {}),
        ...(trailId ? {
          trailId,
          stepOrder: Number(resource.dataset.companionTrailStep || 1) || 1,
          preview: resource.dataset.companionTrailPreview === "true",
        } : {}),
        ...(discoveryRelationship ? {discoveryRelationship} : {}),
        ...(categoryId ? {narrativeView: {kind: "category", categoryId}} : {}),
      });
      return;
    }
    const route = event.target.closest("[data-companion-route]");
    if (route) {
      openResource(route.dataset.companionRoute, {trigger: route});
      return;
    }
    const entity = event.target.closest("[data-companion-entity]");
    if (entity) {
      openResource("canonical", {trigger: entity})
        .then(() => resourceRouter?.openCanonicalDetail?.(entity.dataset.companionEntity));
    }
  }

  function handlePresentationAction(button) {
    void window.BHFCompanionDiscoveries?.dispatchAction?.(button, {
      openResource,
      narrativeExplorerEnabled: window.BHFRuntimeConfig?.narrativeExplorerEnabled === true,
      openArchaeologyDetail: (target) => resourceRouter?.openArchaeologyDetail?.(target),
      openCanonicalDetail: (target) => resourceRouter?.openCanonicalDetail?.(target),
      mapPlaceIds: currentMapPlaceIds(),
    });
  }

  function currentMapPlaceIds() {
    const context = contextController?.getRecord?.().context;
    return new Set(context?.evidence_bundle?.geography?.map_location_refs || []);
  }

  async function performPersonalAction(action) {
    if (action === "note") {
      await window.BHFStudyActions?.perform?.("note");
      showPersonalResource("note", "Note");
    } else if (action === "highlight") {
      await window.BHFStudyActions?.perform?.("highlight");
    } else if (action === "save") {
      const button = panel.querySelector('[data-companion-action="save"]');
      if (
        button?.dataset.saved === "true"
        || button?.disabled
        || selection?.hasPassageSelection !== true
      ) return;
      const requestedPassageKey = window.BHFSavedPassageState?.passageKey?.(selection);
      renderSaveState({status: "saving", saving: true, selection});
      try {
        await window.BHFStudyActions?.savePassage?.();
      } catch (_error) {
        if (window.BHFSavedPassageState?.passageKey?.(selection) === requestedPassageKey) {
          renderSaveState({status: "unavailable", unavailable: true, selection});
        }
      }
    }
  }

  function handlePassageAction(event) {
    const button = event.target.closest("[data-passage-action]");
    if (!button) return;
    lastTrigger = button;
    const action = button.dataset.passageAction;
    if (action === "explore") showOverview({mode: "passage", source: "navigation"});
    else if (action === "note") performPersonalAction("note");
    else if (action === "highlight") window.BHFStudyActions?.perform?.("highlight");
  }

  function handlePrimaryNavigation(event) {
    const button = event.target.closest("[data-app-section]");
    if (!button) return;
    lastTrigger = button;
    const section = button.dataset.appSection;
    if (section === "bible") {
      currentMode = "passage";
      showOverview({focus: false, reload: false, state: compactViewport() ? "closed" : "study", history: false});
      historyController?.replace(historySnapshot());
    } else if (section === "explore") {
      showOverview({mode: "explore", history: false});
      historyController?.replace(historySnapshot());
    } else if (section === "notes") {
      currentResource = "my-study";
      currentDetailId = "";
      currentDetailSource = "";
      shell.dataset.companionResource = "my-study";
      shell.classList.add("is-resource-detail");
      overview.hidden = true;
      panel.querySelector("[data-companion-back]").hidden = false;
      setText("[data-companion-reference]", "My Study");
      setText("[data-companion-selected-text]", "Notes, highlights, and saved studies on this device");
      setState(compactViewport() ? "full" : "study", {history: false});
      if (historyController?.current?.()?.resource !== "my-study") {
        historyController?.push(historySnapshot());
      }
    }
  }

  function handleWorkspaceTabChanged(event) {
    if (!shell || !event.detail?.tabId || !["ask", "lexicon", "context", "commentary", "notes", "highlights", "saved", "recent", "maps"].includes(event.detail.tabId)) return;
    if (!currentResource) return;
    panel.querySelector("[data-companion-resource-host]")?.setAttribute("hidden", "");
    shell.classList.remove("is-native-resource");
    shell.classList.add("is-resource-detail");
    overview.hidden = true;
  }

  function handleViewportChange() {
    window.cancelAnimationFrame(resizeFrame);
    resizeFrame = window.requestAnimationFrame(applyViewportTransition);
  }

  function handleEscape(event) {
    if (event.key !== "Escape") return;
    if (currentResource) navigateBackFromResource();
    else if (!compactViewport()) return;
    else if (currentState === "full") setState("study");
    else if (currentState === "study") setState(selection?.hasPassageSelection ? "peek" : "closed");
  }

  function applyViewportTransition() {
    sheetController?.cancel?.();
    viewportController?.update?.();
    const isCompact = compactViewport();
    if (lastCompact === null) {
      lastCompact = isCompact;
      return;
    }
    if (isCompact === lastCompact) return;
    lastCompact = isCompact;
    if (!isCompact) {
      setState("study", {focus: false, history: false, source: "breakpoint"});
    } else if (currentResource) {
      setState("full", {focus: false, history: false, source: "breakpoint"});
    } else if (currentMode === "explore") {
      setState("study", {focus: false, history: false, source: "breakpoint"});
    } else {
      setState(selection?.hasPassageSelection ? "peek" : "closed", {
        focus: false,
        history: false,
        source: "breakpoint",
      });
    }
    historyController?.replace(historySnapshot());
  }

  function navigateBackFromResource() {
    historyController?.backFromResource(() => showOverview({history: false}));
  }

  async function applyHistoryState(snapshot, applyOptions = {}) {
    currentMode = snapshot.mode;
    if (snapshot.reader?.tabId) {
      await window.BHFReader?.selectTab?.(snapshot.reader.tabId);
      if (applyOptions.isCurrent?.() === false) return;
    }
    if (snapshot.selection && !(snapshot.resource === "narrative_explorer" && snapshot.trail)) {
      await restoreHistorySelection(snapshot.selection);
      if (applyOptions.isCurrent?.() === false) return;
    }
    if (snapshot.resource) {
      await openResource(snapshot.resource, {
        history: false,
        mode: snapshot.mode,
        state: snapshot.state,
        trail: snapshot.trail,
        narrativeView: snapshot.narrativeView,
        contextTopicId: snapshot.contextTopicId,
        detailId: snapshot.detailId,
        detailSource: snapshot.detailSource,
        discoveryRelationship: snapshot.discoveryRelationship,
        researchState: snapshot.researchState,
        trailReader: snapshot.trailReader,
      });
      if (applyOptions.isCurrent?.() === false) return;
      window.BHFReader?.restoreReadingPosition?.(snapshot.reader || {});
      return;
    }
    if (applyOptions.isCurrent?.() === false) return;
    showOverview({
      history: false,
      mode: snapshot.mode,
      state: snapshot.state,
      reload: false,
    });
    window.BHFReader?.restoreReadingPosition?.(snapshot.reader || {});
  }

  function historySnapshot() {
    return {
      state: currentState,
      mode: currentMode,
      resource: currentResource,
      ...(currentResource && currentDetailId ? {detailId: currentDetailId} : {}),
      ...(currentResource && currentDetailId && currentDetailSource ? {detailSource: currentDetailSource} : {}),
      ...(currentResource && currentDetailId && currentDiscoveryRelationship
        ? {discoveryRelationship: currentDiscoveryRelationship}
        : {}),
      ...(currentResource === "research_trail" && currentTrailState
        ? {trailReader: currentTrailState}
        : {}),
      ...((currentResource === "browse_research" || currentResource === "research_trail") && currentResearchState
        ? {researchState: currentResearchState}
        : {}),
      selection: selection ? {
        book: selection.book,
        chapter: selection.chapter,
        startVerse: selection.startVerse || null,
        endVerse: selection.endVerse || null,
        selectedVerses: Array.isArray(selection.selectedVerses) ? selection.selectedVerses : [],
        selectedText: selection.selectedText || "",
        translation: selection.translation || "",
        selectedWord: selection.selectedWord || null,
        reference: selection.reference || "",
      } : null,
      reader: window.BHFReader?.getNavigationState?.() || null,
      trail: currentResource === "narrative_explorer" ? resourceRouter?.getNarrativeTrail?.() || null : null,
      ...(currentResource === "narrative_explorer"
        ? {narrativeView: resourceRouter?.getNarrativeView?.() || {kind: "overview"}}
        : {}),
      ...(currentResource === "understand_passage"
        ? {contextTopicId: resourceRouter?.getContextTopicId?.() || "historical_context"}
        : {}),
    };
  }

  function selectionHistoryKey(value) {
    if (!value || !value.book || !value.chapter) return "";
    const verses = Array.isArray(value.selectedVerses)
      ? [...new Set(value.selectedVerses.map(Number).filter((verse) => Number.isInteger(verse) && verse > 0))].sort((a, b) => a - b)
      : [];
    const start = Number(value.startVerse || value.verseStart || verses[0] || 0) || 0;
    const end = Number(value.endVerse || value.verseEnd || verses[verses.length - 1] || start) || 0;
    return JSON.stringify([
      String(value.book), Number(value.chapter), start, end, verses,
      String(value.translation || "").trim().toLowerCase(),
      String(value.selectedText || value.text || ""),
      value.selectedWord && typeof value.selectedWord === "object" ? value.selectedWord : null,
    ]);
  }

  function discoveryRelationshipSignature(value) {
    if (!value || typeof value !== "object") return "";
    return JSON.stringify([
      value.passageReference || "",
      value.anchorReference || "",
      value.relationship || "",
      value.relationshipScope || "",
    ]);
  }

  function currentTrailOriginSelection() {
    if (!selection?.book || !selection?.chapter) return null;
    return {
      book: selection.book,
      chapter: selection.chapter,
      startVerse: selection.startVerse || null,
      endVerse: selection.endVerse || null,
      selectedVerses: Array.isArray(selection.selectedVerses) ? selection.selectedVerses : [],
      selectedText: selection.selectedText || "",
      translation: selection.translation || "",
      selectedWord: selection.selectedWord || null,
      reference: selection.reference || "",
    };
  }

  function normalizeTrailState(value) {
    if (!value || typeof value !== "object") return null;
    const trailId = String(value.trailId || "").trim();
    if (!trailId) return null;
    const result = {
      trailId,
      stepOrder: Number(value.stepOrder) > 0 ? Number(value.stepOrder) : 1,
      preview: value.preview === true,
      connectedPassage: String(value.connectedPassage || ""),
      originMode: value.originMode === "explore" ? "explore" : "passage",
    };
    if (value.originSelection && typeof value.originSelection === "object") result.originSelection = value.originSelection;
    if (value.originReader && typeof value.originReader === "object") result.originReader = value.originReader;
    if (value.returnResearchState && typeof value.returnResearchState === "object") {
      result.returnResearchState = value.returnResearchState;
    }
    return result;
  }

  function trailStateSignature(value) {
    return value ? JSON.stringify(value) : "";
  }

  function relationshipSelectionNote(anchor, selected) {
    const verses = Array.isArray(selected?.selectedVerses)
      ? [...new Set(selected.selectedVerses.map(Number).filter((verse) => Number.isInteger(verse) && verse > 0))]
        .sort((left, right) => left - right)
      : [];
    if (!verses.length || !anchor?.reference) return "";
    const isSparse = verses.some((verse, index) => index > 0 && verse > verses[index - 1] + 1);
    const reference = String(anchor.reference);
    if (anchor.relationship_scope === "full_chapter" || anchor.scope === "chapter") {
      return `This record is linked to ${reference} as a whole; your selected verses are ${verses.join(", ")}.`;
    }
    if (anchor.relationship_scope === "broader_range") {
      return `The recorded Scripture link covers ${reference}; your selected verses are ${verses.join(", ")}.`;
    }
    const range = reference.match(/:\s*(\d+)\s*[-–]\s*(\d+)\s*$/);
    const start = Number(range?.[1] || reference.match(/:\s*(\d+)\s*$/)?.[1] || 0);
    const end = Number(range?.[2] || start);
    const includesGap = isSparse && verses.some((verse, index) => index > 0
      && verses[index - 1] < end && verse > start && verse > verses[index - 1] + 1);
    const extendsBeyondSelection = range && (start < verses[0] || end > verses[verses.length - 1]);
    if (!includesGap && !extendsBeyondSelection) return "";
    return `The recorded Scripture link covers ${reference}; your selected verses are ${verses.join(", ")}.`;
  }

  function discoveryResearchReference(selected) {
    const book = String(selected?.book || "").trim();
    const chapter = Number(selected?.chapter || 0);
    if (!book || !chapter) return selected?.reference || "";
    const verses = Array.isArray(selected.selectedVerses)
      ? [...new Set(selected.selectedVerses.map(Number).filter((verse) => Number.isInteger(verse) && verse > 0))]
        .sort((left, right) => left - right)
      : [];
    const start = Number(selected.startVerse || verses[0] || 0);
    const end = Number(selected.endVerse || verses[verses.length - 1] || start);
    if (!start) return `${book} ${chapter}`;
    return `${book} ${chapter}:${start}${end > start ? `-${end}` : ""}`;
  }

  function sameHistorySelection(left, right) {
    return selectionHistoryKey(left) === selectionHistoryKey(right);
  }

  async function restoreHistorySelection(target) {
    if (!target || !target.book || !target.chapter) return false;
    if (selectionHistoryKey(selection) === selectionHistoryKey(target)) return true;
    const navigate = window.BHFReader?.navigateToPassage;
    if (typeof navigate !== "function") return false;
    const verses = Array.isArray(target.selectedVerses) ? target.selectedVerses : [];
    restoringHistorySelection = true;
    try {
      const navigated = await navigate(
        target.book,
        Number(target.chapter),
        target.startVerse || null,
        target.endVerse || target.startVerse || null,
        {
          preserveNavigation: true,
          translation: target.translation || "",
          selectedVerses: verses,
          selectedText: target.selectedText || "",
          selectedWord: target.selectedWord || null,
        },
      );
      return navigated !== false;
    } catch (_error) {
      return false;
    } finally {
      restoringHistorySelection = false;
    }
  }

  function handleContextInvalidated(event) {
    const invalidated = contextController?.invalidate?.(event.detail?.key, {load: currentMode === "passage" || currentMode === "explore"});
    if (invalidated && isPassageContextResourceActive()) {
      void resourceRouter?.open?.(currentResource, {mode: currentMode});
    } else if (invalidated && currentResource === "narrative_explorer"
      && resourceRouter?.getNarrativeView?.().kind === "understand_passage") {
      resourceRouter.refreshContextView?.({suppressFocus: true});
    }
  }

  function isPassageContextResourceActive() {
    // Only passage resources backed by the context response need a refresh.
    // Reopening an independent resource (for example translation comparison)
    // can replace its live DOM when the initial context request finishes.
    return Boolean(!currentDetailId && PASSAGE_CONTEXT_RESOURCES.has(currentResource) && currentMode === "passage");
  }

  function renderResourceHeader(resourceId, resource = null) {
    const resolved = resource
      || (resourceId === "research_trail" ? {label: "Research trail"} : null)
      || window.BHFStudyRecommendations?.resources?.[resourceId]
      || {label: "Study Resource"};
    setText("[data-companion-reference]", resolved.label || "Study Resource");
    setText("[data-companion-selected-text]", resourceId === "research_trail"
      ? "Ordered research pathway"
      : currentMode === "explore"
        ? "Explore collections"
        : selection?.reference || "Study Companion");
  }

  function renderSaveState(state = {}) {
    const button = panel?.querySelector('[data-companion-action="save"]');
    if (!button) return;
    const reference = state.selection?.reference || selection?.reference || "this passage";
    const hasPassageSelection = state.selection?.hasPassageSelection === true;
    const status = state.status || (state.saved
      ? "saved"
      : state.loading
        ? "loading"
        : state.unavailable
          ? "unavailable"
          : "not-saved");
    const saved = status === "saved";
    const loading = status === "loading";
    const saving = status === "saving" || state.saving === true;
    const unavailable = status === "unavailable";
    button.dataset.saved = saved ? "true" : status === "not-saved" ? "false" : "unknown";
    button.dataset.saveState = status;
    button.disabled = !hasPassageSelection || loading || saving || saved || unavailable;
    button.setAttribute("aria-disabled", String(button.disabled));
    button.setAttribute("aria-busy", String(loading || saving));
    button.setAttribute("aria-label", !hasPassageSelection
      ? "Save Passage unavailable; select a verse or passage"
      : saved
        ? `${reference} is saved`
        : loading
          ? `Checking whether ${reference} is saved`
          : saving
            ? `Saving ${reference}`
            : unavailable
              ? `Save Passage unavailable for ${reference}; saved status could not be confirmed`
              : `Save ${reference}`);
    button.textContent = saved
      ? "✓ Passage Saved"
      : saving
        ? "Saving…"
        : "☆ Save Passage";
  }

  function updateReaderAccessibility(state) {
    const reader = document.querySelector(".reader-column");
    if (!reader) return;
    const inaccessible = compactViewport() && state === "full";
    reader.inert = inaccessible;
    if (inaccessible) {
      reader.dataset.companionInert = "true";
      reader.setAttribute("aria-hidden", "true");
    } else if (reader.dataset.companionInert === "true") {
      delete reader.dataset.companionInert;
      reader.removeAttribute("aria-hidden");
    }
  }

  function stateIndex(state) {
    return ["closed", "peek", "study", "full"].indexOf(state);
  }

  function setText(selector, value) {
    const target = panel?.querySelector(selector) || document.querySelector(selector);
    if (target) target.textContent = String(value || "");
  }

  document.addEventListener("DOMContentLoaded", init);
})();
