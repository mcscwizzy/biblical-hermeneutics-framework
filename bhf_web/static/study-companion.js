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
  let currentDetailId = "";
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
      onVerifiedRouteHandoff: () => {
        if (historyController?.current()?.resource !== "narrative_explorer") {
          historyController?.push(historySnapshot());
        }
        ensureResourceVisible("narrative_explorer", {label: "Explore the Narrative"}, {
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
        if (currentMode !== "passage") return;
        if (!currentResource) renderPassageDiscovery({status: "loading"});
        if (currentResource === "narrative_explorer"
          && resourceRouter?.getNarrativeView?.().kind === "understand_passage") {
          resourceRouter.refreshContextView?.({suppressFocus: true});
        }
      },
      onReady: (context) => {
        if (currentMode !== "passage") return;
        if (isPassageContextResourceActive()) {
          void resourceRouter?.open?.(currentResource, {mode: currentMode});
        } else if (currentResource === "narrative_explorer"
          && resourceRouter?.getNarrativeView?.().kind === "understand_passage") {
          resourceRouter.refreshContextView?.({suppressFocus: true});
        } else if (!currentResource) {
          renderRecommendations({resources: context?.resources || {}});
          renderPassageDiscovery({status: "ready", context});
        }
      },
      onError: (message) => {
        if (currentMode !== "passage") return;
        if (isPassageContextResourceActive()) {
          void resourceRouter?.open?.(currentResource, {mode: currentMode});
        } else if (currentResource === "narrative_explorer"
          && resourceRouter?.getNarrativeView?.().kind === "understand_passage") {
          resourceRouter.refreshContextView?.({suppressFocus: true, message});
        } else if (!currentResource) {
          renderAvailabilityError(message);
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
    resourceRouter?.cancelPendingRouteHandoff?.();
    const previousSelection = selection;
    const managedNarrativeSelection = resourceRouter?.isManagedReaderSelection?.(nextSelection, {
      source: change?.source || change?.detail?.source || "",
    }) === true;
    selection = nextSelection;
    saveStateController?.setSelection(selection);
    const contextChange = contextController?.setSelection?.(selection, {load: currentMode !== "explore"}) || {changed: false};
    if (!managedNarrativeSelection && !restoringHistorySelection) resourceRouter?.handleReaderSelectionChange?.(selection);
    renderPassageActionContext();
    if (currentMode === "explore") return;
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
      && !(currentResource === "narrative_explorer" && !managedNarrativeSelection)) {
      const snapshot = historySnapshot();
      if (!sameHistorySelection(historyController?.current?.()?.selection, snapshot.selection)) {
        historyController?.push(snapshot);
      }
    }
  }

  function renderSelectionContext() {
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
    const section = panel.querySelector("[data-companion-passage-discovery]");
    if (!section) return;
    section.hidden = currentMode !== "passage" || !selection?.book || !selection?.chapter;
    if (section.hidden) return;
    const list = section.querySelector("ul");
    const status = section.querySelector("[role='status']");
    const discovery = record.context?.passage_discovery;
    const policy = window.BHFReaderPresentationPolicy;
    const rows = [];
    const seen = new Set();
    const records = Array.isArray(discovery?.records) ? discovery.records : [];
    const isCuratedLink = (item) => item?.record_kind === "curated_relationship";
    const ordered = [...records.filter(item => !isCuratedLink(item)), ...records.filter(isCuratedLink)];
    for (const item of ordered) {
      const navigation = item?.navigation;
      const resource = {canonical_object: "canonical", archaeology_item: "archaeology"}[navigation?.kind];
      const anchors = item?.applicable_passage_anchors?.filter((anchor) =>
        anchor.scope === "verse" && anchor.reference && anchor.relationship
        && anchor.relationship !== "related_context") || [];
      if (!["canonical", "archaeology"].includes(resource) || !navigation.target_id || !anchors.length) continue;
      const tier = policy?.tierFor?.(item);
      const featured = resource === "canonical" && tier === "featured_discovery"
        && policy.featuredDiscoveryForId(item.id);
      const curated = resource === "canonical" && item.domain === "ckl"
        && isCuratedLink(item)
        && item.curation?.curation_status === "curated_for_explorer"
        && item.evidence_category && item.caution;
      const archaeology = item.domain === "archaeology" && resource === "archaeology"
        && tier === "available_on_demand" && item.evidence_category && item.caution;
      if (!featured && !curated && !archaeology) continue;
      const summary = featured?.notice || item.summary;
      if (!summary) continue;
      const key = resource + ":" + navigation.target_id;
      if (seen.has(key)) continue;
      seen.add(key);
      const row = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "companion-text-button";
      button.dataset.companionResource = resource;
      button.dataset.companionDetailId = navigation.target_id;
      button.textContent = item.title || anchors[0].reference;
      const meta = document.createElement("p");
      meta.className = "companion-summary-meta";
      const label = (value) => String(value || "").replace(/[-_]/g, " ");
      meta.textContent = [
        label(item.evidence_category || item.claim_type),
        ...anchors.map((anchor) => curated ? anchor.reference : anchor.reference + " · " + (
          archaeology ? resourceRouter?.archaeologyRelationshipLabel?.(anchor.relationship)
            || label(anchor.relationship) : label(anchor.relationship)
        )),
      ].filter(Boolean).join(" · ");
      const text = document.createElement("p");
      text.textContent = summary;
      const caution = document.createElement("p");
      caution.className = "companion-summary-meta";
      caution.textContent = featured?.uncertainty || item.caution;
      row.append(button, meta, text, caution);
      rows.push(row);
      if (rows.length === 3) break;
    }
    list.replaceChildren(...rows);
    if (record.status === "loading" || record.status === "idle") {
      status.textContent = "Looking for research linked to this passage…";
    } else if (record.status === "error" || !discovery || discovery.status === "unavailable") {
      status.textContent = "Passage discoveries are unavailable right now.";
    } else if (discovery.status === "partial") {
      status.textContent = "Some research sources are unavailable for this passage.";
    } else {
      status.textContent = rows.length ? "" : "BHF has no discoveries to show for this selection.";
    }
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
    renderPassageDiscovery();
    if (exploreCatalogue) exploreCatalogue.hidden = false;
    const engine = window.BHFStudyRecommendations;
    const ids = ["archaeology", "people", "themes", "timeline", "commentary", "canonical"];
    const resources = ids.map((id) => ({id, ...engine.resources[id]})).filter((item) => item.label);
    panel.querySelector("[data-companion-recommended]")?.replaceChildren(...resources.slice(0, 4).map(resourceCard));
    panel.querySelector("[data-companion-deeper]")?.replaceChildren(...resources.slice(4).map(resourceCard));
    setText("[data-companion-recommendation-reason]", "Browse BHF’s local research collections independently of a selected passage.");
    setText("[data-companion-resource-count]", `${resources.length} research collections`);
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
    const button = document.createElement("button");
    button.type = "button";
    button.className = "companion-resource-card";
    button.dataset.companionResource = resource.id;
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
    delete shell.dataset.companionResource;
    currentMode = options.mode || currentMode || "passage";
    if (exploreCatalogue) exploreCatalogue.hidden = currentMode !== "explore";
    shell.classList.remove("is-resource-detail");
    overview.hidden = false;
    panel.querySelector("[data-companion-back]").hidden = true;
    if (currentMode === "explore") {
      setText("[data-companion-reference]", "Explore BHF");
      setText("[data-companion-selected-text]", "Browse people, places, themes, maps, archaeology, commentary, and canonical knowledge.");
      renderExploreOverview();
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
      ? {label: options.label || "Explore the Narrative"}
      : requestedResourceId === "places_locations"
        ? {label: options.label || "Places & Locations"}
      : engine?.resources?.[requestedResourceId]
      || engine?.resources?.[resourceId]
      || {label: options.label || "Study Resource"};
    if (!(resourceId === "narrative_explorer" && currentResource === resourceId)) {
      ensureResourceVisible(resourceId, resource, {state: options.state});
    }
    currentDetailId = ["canonical", "archaeology"].includes(resourceId) ? options.detailId || "" : "";
    const previous = historyController?.current?.();
    if (options.history !== false && (previous?.resource !== resourceId
      || (previous?.detailId || "") !== currentDetailId)) {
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
      openResource(resource.dataset.companionResource, {
        trigger: resource,
        label: resource.dataset.companionResourceLabel,
        detailId: resource.dataset.companionDetailId,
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
    if (!shell || !event.detail?.tabId || !["ask", "lexicon", "context", "commentary", "notes", "highlights", "saved", "maps"].includes(event.detail.tabId)) return;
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

  async function applyHistoryState(snapshot) {
    currentMode = snapshot.mode;
    if (snapshot.selection && !(snapshot.resource === "narrative_explorer" && snapshot.trail)) {
      await restoreHistorySelection(snapshot.selection);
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
      });
      return;
    }
    showOverview({
      history: false,
      mode: snapshot.mode,
      state: snapshot.state,
      reload: false,
    });
  }

  function historySnapshot() {
    return {
      state: currentState,
      mode: currentMode,
      resource: currentResource,
      ...(currentResource && currentDetailId ? {detailId: currentDetailId} : {}),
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
    return JSON.stringify([String(value.book), Number(value.chapter), start, end, verses]);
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
      await navigate(
        target.book,
        Number(target.chapter),
        target.startVerse || null,
        target.endVerse || target.startVerse || null,
        {
          translation: target.translation || "",
          selectedVerses: verses,
          selectedText: target.selectedText || "",
          selectedWord: target.selectedWord || null,
        },
      );
      return true;
    } catch (_error) {
      return false;
    } finally {
      restoringHistorySelection = false;
    }
  }

  function handleContextInvalidated(event) {
    const invalidated = contextController?.invalidate?.(event.detail?.key, {load: currentMode === "passage"});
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
    const resolved = resource || window.BHFStudyRecommendations?.resources?.[resourceId] || {label: "Study Resource"};
    setText("[data-companion-reference]", resolved.label || "Study Resource");
    setText("[data-companion-selected-text]", currentMode === "explore"
      ? "Explore BHF collections"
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
