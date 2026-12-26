/* Native companion summaries and resource-first collection browsers. */
(function () {
  "use strict";

  const NATIVE_RESOURCES = new Set([
    // `commentary` is the persisted Tyndale resource ID and remains compatible.
    "commentary", "translation_comparison", "canonical", "archaeology", "people", "places", "places_locations",
    "narrative_explorer",
    "themes", "timeline", "cross_references", "historical_context",
    "cultural_context", "original_audience", "literary_context", "covenant_context",
    "understand_passage", "browse_research", "research_trail", "naked_bible", "naked_bible_preview",
  ]);
  const CONTEXT_TOPICS = [
    {id: "historical_context", title: "Historical Context"},
    {id: "original_audience", title: "Original Audience"},
    {id: "literary_context", title: "Literary Context"},
    {id: "cultural_context", title: "Cultural Context"},
    {id: "covenant_context", title: "Covenant Context"},
  ];
  const CANONICAL_TYPES = {
    people: "person",
    places: "place",
    themes: "theme",
    timeline: "event",
  };

  function create(options) {
    const panel = options?.panel;
    const shell = options?.shell;
    const host = panel?.querySelector("[data-companion-resource-host]");
    if (!panel || !shell || !host) return null;
    let sequence = 0;
    let controller = null;
    let nativeBackView = null;
    let nativeBackFocusSelector = "";
    let nativeBackFocusTarget = null;
    let activeResourceId = "";
    let activePassageKey = "";
    let activePlacesLocationsView = null;
    let researchLibrarySession = null;
    let researchTrailSession = null;
    const explorer = window.BHFNarrativeExplorer;
    const subjectLoader = explorer?.createSubjectLoader?.();
    let narrativeTrail = null;
    let narrativeView = {kind: "overview"};
    let narrativeReturnFocusId = "";
    let narrativeFocusSuppressedPassageKey = "";
    let activeContextTopicId = "historical_context";
    let narrativeProjection = null;
    let narrativeSelection = null;
    let pendingNarrativeFocusId = "";
    let selectedNarrativeRouteId = "";
    let routeHandoffSequence = 0;
    let routeHandoffPending = false;
    let managedReaderSelectionKey = "";
    let managedReaderSelectionSequence = 0;
    const narrativeSession = explorer?.createSession?.({
      enabled: window.BHFRuntimeConfig?.narrativeExplorerEnabled === true,
      onLoading(selection) {
        if (activeResourceId === "narrative_explorer" && !routeHandoffPending) {
          if (narrativeView.kind === "understand_passage") renderUnderstandPassageView({suppressFocus: true});
          else if (narrativeView.kind === "research_sources") renderResearchSourcesView({suppressFocus: true});
          else renderLoading(host, `Loading narrative evidence for ${selection.reference || "this passage"}…`);
        }
      },
      onReady: renderNarrativeProjection,
      onError(state, _error, selection) {
        if (activeResourceId !== "narrative_explorer" || routeHandoffPending) return;
        const failure = explorer.renderFailure(state, selection, {
          ...narrativeRenderOptions(),
          onRetry: () => void narrativeSession?.retry?.(),
        });
        host.replaceChildren(failure);
        host.setAttribute("aria-busy", "false");
      },
    });

    host.addEventListener("click", handleClick);
    host.addEventListener("keydown", handleKeydown);

    async function open(resourceId, routeOptions = {}) {
      if (!NATIVE_RESOURCES.has(resourceId)) return false;
      cancelPlacesLocationsView();
      if (resourceId === "understand_passage") {
        activeContextTopicId = normalizeContextTopicId(routeOptions.contextTopicId)
          || (activeResourceId === resourceId ? activeContextTopicId : "historical_context");
      }
      if (routeOptions.routeHandoff) {
        if (resourceId !== "narrative_explorer") return false;
        cancelManagedReaderSelection();
        return openVerifiedRouteHandoff(options.getSelection?.() || {}, routeOptions.routeHandoff);
      }
      const isNarrativeExplorer = resourceId === "narrative_explorer";
      if (resourceId !== "browse_research") {
        researchLibrarySession?.dispose?.();
        researchLibrarySession = null;
      }
      if (resourceId !== "research_trail") {
        researchTrailSession?.dispose?.();
        researchTrailSession = null;
      }
      const hasRequestedView = isNarrativeExplorer && Object.prototype.hasOwnProperty.call(routeOptions, "view");
      const requestedView = hasRequestedView
        ? normalizeNarrativeView(routeOptions.view)
        : activeResourceId === resourceId
          ? narrativeView
          : {kind: "overview"};
      const viewChanged = isNarrativeExplorer && !sameNarrativeView(narrativeView, requestedView);
      if (resourceId === "narrative_explorer"
        && activeResourceId === resourceId
        && viewChanged
        && requestedView.kind === "overview") {
        if (narrativeView.kind === "understand_passage") narrativeReturnFocusId = "understand-passage";
        else if (narrativeView.kind === "research_sources") narrativeReturnFocusId = "browse-sources";
      }
      const requestedTrail = isNarrativeExplorer ? routeOptions.trail || null : null;
      const selection = isNarrativeExplorer && requestedTrail
        ? explorer.trailCurrentSelection(requestedTrail) || options.getSelection?.() || {}
        : options.getSelection?.() || {};
      if (resourceId === "narrative_explorer"
        && activeResourceId === "narrative_explorer"
        && isManagedReaderSelection(options.getSelection?.() || {})
        && !viewChanged
        && !requestedTrail) return true;
      cancelManagedReaderSelection();
      cancelPendingRouteHandoff();
      if (isNarrativeExplorer) narrativeView = requestedView;
      if (isNarrativeExplorer) selectedNarrativeRouteId = "";
      if (isNarrativeExplorer && window.BHFRuntimeConfig?.narrativeExplorerEnabled !== true) return false;
      let passageKey = "";
      const wasActiveNarrative = activeResourceId === "narrative_explorer";
      if (isNarrativeExplorer) {
        if (!explorer || !narrativeSession) return false;
        try {
          passageKey = explorer.urlFor(selection);
        } catch (error) {
          renderError(host, error?.message || "Select a passage before opening Narrative Explorer.");
          return true;
        }
        if (activeResourceId === resourceId && requestedTrail) {
          narrativeTrail = requestedTrail;
          pendingNarrativeFocusId = explorer.trailReturnFocusId(narrativeTrail);
          const currentSelectionKey = (() => {
            try { return explorer.urlFor(explorer.trailCurrentSelection(narrativeTrail) || {}); } catch (_error) { return ""; }
          })();
          if (currentSelectionKey === activePassageKey && narrativeProjection) {
            const focusId = pendingNarrativeFocusId;
            pendingNarrativeFocusId = "";
            renderActiveNarrativeTrail({focusId});
            return true;
          }
          passageKey = currentSelectionKey || passageKey;
        }
        if (activeResourceId === resourceId && activePassageKey === passageKey && !routeOptions.force) {
          if (viewChanged && narrativeProjection) renderActiveNarrativeTrail();
          return true;
        }
        selectedNarrativeRouteId = "";
      }
      sequence += 1;
      const requestSequence = sequence;
      controller?.abort();
      controller = new AbortController();
      narrativeSession?.close?.();
      activeResourceId = resourceId;
      activePassageKey = isNarrativeExplorer ? passageKey : "";
      if (isNarrativeExplorer) {
        narrativeTrail = requestedTrail || explorer.createTrail(selection);
        narrativeSelection = selection;
        pendingNarrativeFocusId = requestedTrail ? explorer.trailReturnFocusId(narrativeTrail) : "";
        if (!requestedTrail) narrativeProjection = null;
        options.onNarrativeTrailChange?.(narrativeTrail, {push: wasActiveNarrative});
      } else {
        narrativeTrail = null;
        narrativeProjection = null;
        narrativeSelection = null;
        selectedNarrativeRouteId = "";
      }
      nativeBackView = null;
      nativeBackFocusSelector = "";
      nativeBackFocusTarget = null;
      shell.classList.add("is-native-resource");
      host.hidden = false;
      if (!isNarrativeExplorer) {
        renderLoading(
          host,
          resourceId === "places_locations"
            ? `Loading Biblical Geography for ${selection.reference || "this passage"}…`
            : "Loading resource…",
        );
      }
      try {
        if (isNarrativeExplorer) {
          if (requestedTrail) {
            let selectedKey = "";
            try { selectedKey = explorer.urlFor(options.getSelection?.() || {}); } catch (_error) { selectedKey = ""; }
            if (selectedKey && selectedKey !== passageKey && !(await navigateReaderToSelection(selection))) return false;
          }
          await narrativeSession.open(selection, {force: routeOptions.force === true});
        } else if (routeOptions.detailId && resourceId === "canonical") {
          await openCanonicalDetail(routeOptions.detailId, null, {
            rememberBack: false,
            discoveryRelationship: routeOptions.discoveryRelationship,
          });
        } else if (routeOptions.detailId && resourceId === "archaeology") {
          await openArchaeologyDetail(routeOptions.detailId, null, {
            rememberBack: false,
            discoveryRelationship: routeOptions.discoveryRelationship,
          });
        } else if (routeOptions.detailId && resourceId === "naked_bible") {
          await openNakedBibleDetail(
            routeOptions.detailId,
            routeOptions.discoveryRelationship,
            routeOptions.detailSource,
          );
        } else if (resourceId === "naked_bible_preview") {
          await renderNakedBiblePassagePreview(selection, requestSequence, controller.signal);
        } else if (resourceId === "browse_research") {
          renderUnifiedResearchLibrary(routeOptions, requestSequence);
        } else if (resourceId === "research_trail") {
          renderResearchTrail(routeOptions, requestSequence);
        } else if (routeOptions.mode === "explore") {
          await renderExplore(resourceId, requestSequence, controller.signal);
        } else {
          await renderPassage(resourceId, requestSequence, controller.signal);
        }
      } catch (error) {
        if (error?.name !== "AbortError" && requestSequence === sequence) {
          renderError(host, error?.message || "This resource could not be loaded.");
        }
      }
      return true;
    }

    function getNarrativeTrail() {
      return narrativeTrail;
    }

    function getNarrativeView() {
      return narrativeView;
    }

    function handleReaderSelectionChange(selection) {
      if (activeResourceId === "browse_research" && researchLibrarySession) {
        researchLibrarySession.setSelection(selection || {});
        return true;
      }
      if (activeResourceId !== "narrative_explorer" || !explorer || !narrativeSession) return false;
      let nextKey = "";
      try { nextKey = explorer.urlFor(selection || {}); } catch (_error) { return false; }
      if (!nextKey || nextKey === activePassageKey) {
        narrativeSelection = selection || narrativeSelection;
        return false;
      }

      narrativeSelection = selection;
      activePassageKey = nextKey;
      narrativeFocusSuppressedPassageKey = nextKey;
      narrativeTrail = explorer.createTrail(selection);
      narrativeProjection = null;
      pendingNarrativeFocusId = "";
      selectedNarrativeRouteId = "";
      options.onNarrativeTrailChange?.(narrativeTrail, {push: true});
      if (narrativeView.kind === "understand_passage") renderUnderstandPassageView({suppressFocus: true});
      else if (narrativeView.kind === "research_sources") renderResearchSourcesView({suppressFocus: true});
      else renderLoading(host, `Loading narrative evidence for ${selection.reference || "this passage"}…`);
      void narrativeSession.open(selection);
      return true;
    }

    function normalizeNarrativeView(value) {
      if (value?.kind === "overview") return {kind: "overview"};
      if (value?.kind === "research_sources") return {kind: "research_sources"};
      if (value?.kind === "understand_passage") {
        return {kind: "understand_passage", topicId: normalizeContextTopicId(value.topicId) || "historical_context"};
      }
      const categoryId = typeof value?.categoryId === "string" ? value.categoryId : "";
      if (value?.kind === "category" && explorer?.SECTIONS?.some((section) => section.id === categoryId)) {
        return {kind: "category", categoryId};
      }
      return {kind: "overview"};
    }

    function sameNarrativeView(left, right) {
      return left?.kind === right?.kind
        && left?.categoryId === right?.categoryId
        && left?.topicId === right?.topicId;
    }

    async function openVerifiedRouteHandoff(selection, handoff) {
      if (window.BHFRuntimeConfig?.narrativeExplorerEnabled !== true
        || !explorer || !narrativeSession
        || typeof explorer.findVerifiedPassageRoute !== "function") return false;
      const routeId = String(handoff?.routeId || "").trim();
      const passageReference = String(handoff?.passageReference || "").trim();
      let passageKey = "";
      try { passageKey = explorer.urlFor(selection); } catch (_error) { return false; }
      if (!routeId || !passageReference
        || normalizePassageReference(selection?.reference) !== normalizePassageReference(passageReference)) return false;

      cancelPendingRouteHandoff();
      const requestSequence = routeHandoffSequence;
      routeHandoffPending = true;
      narrativeSession.close();
      let result;
      try {
        result = await narrativeSession.open(selection, {force: true});
      } catch (_error) {
        if (requestSequence === routeHandoffSequence) routeHandoffPending = false;
        return false;
      }
      if (requestSequence !== routeHandoffSequence) return false;
      routeHandoffPending = false;
      if (result?.status !== "ready") return false;

      const currentSelection = options.getSelection?.() || {};
      let currentPassageKey = "";
      try { currentPassageKey = explorer.urlFor(currentSelection); } catch (_error) { return false; }
      if (currentPassageKey !== passageKey
        || normalizePassageReference(currentSelection.reference) !== normalizePassageReference(passageReference)) return false;
      const projection = result.projection;
      const route = explorer.findVerifiedPassageRoute(projection, routeId, handoff?.identity, passageReference);
      if (!route) return false;

      options.onVerifiedRouteHandoff?.(selection, route);
      sequence += 1;
      controller?.abort();
      controller = null;
      researchLibrarySession?.dispose?.();
      researchLibrarySession = null;
      activeResourceId = "narrative_explorer";
      activePassageKey = passageKey;
      narrativeView = {kind: "category", categoryId: "themes_biblical_connections"};
      narrativeSelection = selection;
      narrativeProjection = projection;
      narrativeTrail = explorer.createTrail(selection);
      pendingNarrativeFocusId = "";
      selectedNarrativeRouteId = route.id;
      nativeBackView = null;
      nativeBackFocusSelector = "";
      nativeBackFocusTarget = null;
      shell.classList.add("is-native-resource");
      host.hidden = false;
      renderActiveNarrativeTrail({focusRouteId: route.id});
      options.onNarrativeViewChange?.({kind: "overview"}, {push: true});
      options.onNarrativeTrailChange?.(narrativeTrail, {push: true});
      return true;
    }

    function cancelPendingRouteHandoff() {
      routeHandoffSequence += 1;
      if (routeHandoffPending) narrativeSession?.close?.();
      routeHandoffPending = false;
    }

    function isManagedReaderSelection(selection, change = {}) {
      if (!managedReaderSelectionKey) return false;
      const selectionKey = managedReaderSelectionKeyFor(selection);
      if (selectionKey === managedReaderSelectionKey) {
        managedReaderSelectionKey = "";
        return true;
      }
      if (change.source === "reader-chapter" && isUnselectedSameChapter(selectionKey, managedReaderSelectionKey)) {
        return true;
      }
      managedReaderSelectionKey = "";
      managedReaderSelectionSequence += 1;
      return false;
    }

    function cancelManagedReaderSelection() {
      managedReaderSelectionKey = "";
      managedReaderSelectionSequence += 1;
    }

    function restoreNarrativeTrail(trail) {
      if (!trail || activeResourceId !== "narrative_explorer") return false;
      return open("narrative_explorer", {trail, mode: "passage"});
    }

    function close() {
      cancelPlacesLocationsView();
      cancelManagedReaderSelection();
      cancelPendingRouteHandoff();
      sequence += 1;
      controller?.abort();
      controller = null;
      narrativeSession?.close?.();
      researchLibrarySession?.dispose?.();
      researchLibrarySession = null;
      researchTrailSession?.dispose?.();
      researchTrailSession = null;
      activeResourceId = "";
      activePassageKey = "";
      host.hidden = true;
      host.replaceChildren();
      host.removeAttribute("aria-busy");
      shell.classList.remove("is-native-resource");
      nativeBackView = null;
      nativeBackFocusSelector = "";
      nativeBackFocusTarget = null;
      narrativeTrail = null;
      narrativeView = {kind: "overview"};
      narrativeProjection = null;
      narrativeSelection = null;
      pendingNarrativeFocusId = "";
      selectedNarrativeRouteId = "";
    }

    function showLegacy(resourceId) {
      if (activeResourceId === "narrative_explorer") close();
      host.hidden = true;
      shell.classList.remove("is-native-resource");
      options.openLegacy?.(resourceId);
    }

    function renderNarrativeProjection(projection) {
      if (activeResourceId !== "narrative_explorer" || routeHandoffPending) return;
      const startedAt = performanceNow();
      narrativeProjection = projection;
      if (!narrativeTrail) narrativeTrail = explorer.createTrail(narrativeSelection || projection?.passage || {});
      const expectedPassage = explorer.activeTrailStep(narrativeTrail)?.reference;
      const projectionMatchesActivePassage = !expectedPassage
        || normalizePassageReference(projectionPassageReference(projection)) === normalizePassageReference(expectedPassage);
      const focusId = projectionMatchesActivePassage ? pendingNarrativeFocusId : "";
      if (projectionMatchesActivePassage) pendingNarrativeFocusId = "";
      renderActiveNarrativeTrail({focusId});
      dispatchNarrativeMetric({
        phase: "render",
        passage: projection?.passage?.reference || "",
        initial_overview_render_ms: Math.max(0, performanceNow() - startedAt),
        dom_node_growth: countNodes(host.firstElementChild),
        network_requests: 0,
      });
    }

    function narrativeRenderOptions(extra = {}) {
      return {
        ...extra,
        view: narrativeView,
        trail: narrativeTrail,
        knownBooks: readerBookOptions(),
        onNavigate: navigateNarrativeItem,
        onInspect: inspectNarrativeItem,
        onFollowConnection: followNarrativeSubject,
        onFollowEvidence: followNarrativeEvidence,
        onFollowSubject: followNarrativeSubject,
        resolveEvidenceTarget: (targetId) => (Array.isArray(narrativeProjection?.items) ? narrativeProjection.items : [])
          .find((candidate) => candidate?.id === targetId && candidate?.record_kind === "evidence") || null,
        onOpenPassage: followNarrativePassage,
        onOpenUnderstandPassage: openUnderstandPassage,
        onOpenResearchSources: openResearchSources,
        onBack: () => options.backNarrativeTrail?.(),
        onReturnToOrigin: returnToNarrativeOrigin,
        onOpenCategory: openNarrativeCategory,
        onBackToOverview: backToNarrativeOverview,
        onSelectTrailStep: selectNarrativeTrailStep,
        onForward: () => options.forwardNarrativeTrail?.(),
      };
    }

    async function selectNarrativeTrailStep(index, trigger) {
      if (!narrativeTrail || !explorer) return;
      const nodes = Array.isArray(narrativeTrail.nodes) ? narrativeTrail.nodes : [];
      const activeIndex = Number(narrativeTrail.activeIndex || 0);
      if (!Number.isInteger(index) || index < 0 || index >= activeIndex || index >= nodes.length) return;
      narrativeTrail = {...narrativeTrail, activeIndex: index};
      notifyNarrativeTrailChanged();
      const targetSelection = explorer.trailCurrentSelection(narrativeTrail);
      pendingNarrativeFocusId = explorer.trailReturnFocusId(narrativeTrail) || trigger?.dataset?.narrativeFocusId || "";
      try {
        const targetKey = explorer.urlFor(targetSelection);
        if (targetKey !== activePassageKey) {
          cancelNarrativeDetailRequest();
          activePassageKey = targetKey;
          if (!(await navigateReaderToSelection(targetSelection)) || activeResourceId !== "narrative_explorer") return;
          await narrativeSession.open(targetSelection);
          return;
        }
        renderActiveNarrativeTrail();
      } catch (error) {
        showTrailNotice(error?.message || "That trail step could not be opened.");
      }
    }

    function openNarrativeCategory(categoryId) {
      const view = normalizeNarrativeView({kind: "category", categoryId});
      if (view.kind !== "category" || sameNarrativeView(view, narrativeView)) return;
      narrativeView = view;
      options.onNarrativeViewChange?.(view, {push: true});
      renderActiveNarrativeTrail();
    }

    function normalizeContextTopicId(value) {
      const topicId = String(value || "");
      return CONTEXT_TOPICS.some((topic) => topic.id === topicId) ? topicId : "";
    }

    function matchingContextRecord(selection = options.getSelection?.() || {}) {
      const key = window.BHFCompanionContext?.requestKey?.(selection) || "";
      const record = options.getContextRecord?.() || {};
      return key && record.status === "ready" && record.key === key && record.context
        ? record
        : null;
    }

    function initialContextTopic(context) {
      const byContext = context?.summaries?.narration?.by_context || {};
      const topic = CONTEXT_TOPICS.find((item) => (
        byContext[item.id]?.has_content === true
        || context?.resources?.[item.id]?.state === "available"
        || context?.resources?.[item.id]?.available === true
      ));
      return topic?.id || "historical_context";
    }

    function openUnderstandPassage(trigger) {
      const context = matchingContextRecord()?.context;
      const view = {
        kind: "understand_passage",
        topicId: initialContextTopic(context),
      };
      if (sameNarrativeView(view, narrativeView)) {
        if (activeResourceId === "narrative_explorer" && !host.querySelector?.("[data-understand-passage]")) {
          renderActiveNarrativeTrail();
        }
        return;
      }
      narrativeFocusSuppressedPassageKey = "";
      narrativeReturnFocusId = "understand-passage";
      narrativeView = view;
      options.onNarrativeViewChange?.(view, {push: true, trigger});
      renderActiveNarrativeTrail();
    }

    function openResearchSources(trigger) {
      const view = {kind: "research_sources"};
      if (sameNarrativeView(view, narrativeView)) return;
      narrativeFocusSuppressedPassageKey = "";
      narrativeReturnFocusId = "browse-sources";
      narrativeView = view;
      options.onNarrativeViewChange?.(view, {push: true, trigger});
      renderActiveNarrativeTrail();
    }

    function selectNarrativeContextTopic(topicId, trigger) {
      if (narrativeView.kind !== "understand_passage") return;
      const view = {
        kind: "understand_passage",
        topicId: normalizeContextTopicId(topicId) || "historical_context",
      };
      if (sameNarrativeView(view, narrativeView)) return;
      narrativeView = view;
      options.onNarrativeViewChange?.(view, {push: false, trigger});
      renderUnderstandPassageView({focusTopicId: view.topicId});
    }

    function setDirectContextTopic(topicId, trigger) {
      const nextTopic = normalizeContextTopicId(topicId) || "historical_context";
      if (nextTopic === activeContextTopicId) return;
      activeContextTopicId = nextTopic;
      options.onContextTopicChange?.(nextTopic, {push: false, trigger});
      const selection = options.getSelection?.() || {};
      const record = matchingContextRecord(selection);
      if (record?.context) {
        renderUnderstandPassage(record.context, selection, activeContextTopicId, {
          onTopicChange: setDirectContextTopic,
          onBrowseResearch: () => options.openResource?.("browse_research", {
            label: "Research library",
          }),
          standalone: true,
          focusTopicId: activeContextTopicId,
        });
      }
    }

    function renderUnderstandPassageView(behavior = {}) {
      if (activeResourceId !== "narrative_explorer" || narrativeView.kind !== "understand_passage") return;
      const selection = options.getSelection?.() || narrativeSelection || {};
      const contextRecord = matchingContextRecord(selection);
      if (!contextRecord) {
        const record = options.getContextRecord?.() || {};
        if (record.status === "error" && record.key === (window.BHFCompanionContext?.requestKey?.(selection) || "")) {
          renderContextUnavailable(host, record.error, window.navigator?.onLine === false, selection);
        } else {
          renderLoading(host, `Loading contextual summaries for ${selection.reference || "this passage"}…`);
        }
      } else {
        host.replaceChildren(renderUnderstandPassage(
          contextRecord.context,
          selection,
          narrativeView.topicId,
          {
            onTopicChange: selectNarrativeContextTopic,
            onBrowseResearch: openResearchSources,
            onBackToTopics: backToNarrativeOverview,
            onReturnToPassage: returnToContextPassage,
            focusTopicId: behavior.focusTopicId || "",
          },
        ));
        host.setAttribute("aria-busy", "false");
      }
      if (behavior.focusId) focusNarrativeView(behavior.focusId);
      else if (behavior.focusTopicId) {
        window.requestAnimationFrame?.(() => {
          const target = host.querySelector?.(`[data-context-topic-id="${behavior.focusTopicId}"]`);
          target?.focus?.({preventScroll: true});
        });
      } else if (!behavior.suppressFocus && narrativeFocusSuppressedPassageKey !== activePassageKey) {
        focusNarrativeView();
      }
    }

    function renderResearchSourcesView(behavior = {}) {
      if (activeResourceId !== "narrative_explorer" || narrativeView.kind !== "research_sources") return;
      host.replaceChildren(renderResearchSources(true, {
        onBack: backToNarrativeOverview,
        onReturnToPassage: returnToContextPassage,
      }));
      host.setAttribute("aria-busy", "false");
      if (!behavior.suppressFocus && narrativeFocusSuppressedPassageKey !== activePassageKey) focusNarrativeView();
    }

    function backToNarrativeOverview() {
      if (!["category", "understand_passage", "research_sources"].includes(narrativeView.kind)) return;
      if (narrativeView.kind === "understand_passage") narrativeReturnFocusId = "understand-passage";
      else if (narrativeView.kind === "research_sources") narrativeReturnFocusId = "browse-sources";
      if (options.backNarrativeView?.()) return;
      narrativeView = {kind: "overview"};
      options.onNarrativeViewChange?.(narrativeView, {push: false});
      renderActiveNarrativeTrail();
    }

    async function returnToContextPassage() {
      const selection = options.getSelection?.() || narrativeSelection || {};
      let key = "";
      try { key = explorer.urlFor(selection); } catch (_error) { return; }
      narrativeTrail = explorer.createTrail(selection);
      narrativeSelection = selection;
      narrativeView = {kind: "overview"};
      narrativeReturnFocusId = "understand-passage";
      selectedNarrativeRouteId = "";
      options.onNarrativeTrailChange?.(narrativeTrail, {push: false});
      options.onNarrativeViewChange?.(narrativeView, {push: false});
      if (activePassageKey === key && narrativeProjection
        && normalizePassageReference(projectionPassageReference(narrativeProjection)) === normalizePassageReference(selection.reference)) {
        renderActiveNarrativeTrail({focusId: narrativeReturnFocusId});
        return;
      }
      activePassageKey = key;
      pendingNarrativeFocusId = "";
      await narrativeSession.open(selection);
    }

    function renderActiveNarrativeTrail(behavior = {}) {
      if (activeResourceId !== "narrative_explorer" || !narrativeTrail) return;
      const step = explorer.activeTrailStep(narrativeTrail);
      if (step?.kind !== "subject") cancelNarrativeDetailRequest();
      if (!step || step.kind === "passage") {
        if (narrativeView.kind === "understand_passage") {
          renderUnderstandPassageView({
            ...behavior,
            suppressFocus: behavior.suppressFocus || narrativeFocusSuppressedPassageKey === activePassageKey,
          });
          return;
        }
        if (narrativeView.kind === "research_sources") {
          renderResearchSourcesView({
            suppressFocus: behavior.suppressFocus || narrativeFocusSuppressedPassageKey === activePassageKey,
          });
          return;
        }
        const currentPassage = projectionPassageReference(narrativeProjection);
        if (!narrativeProjection || (step?.reference && normalizePassageReference(currentPassage) !== normalizePassageReference(step.reference))) {
          renderLoading(host, `Loading narrative evidence for ${step?.reference || "the selected passage"}…`);
          return;
        }
        const nextNode = narrativeTrail.nodes?.[Number(narrativeTrail.activeIndex || 0) + 1];
        const view = explorer.renderOverview(narrativeProjection, narrativeRenderOptions({
          focusItemId: nextNode?.kind === "evidence" ? nextNode.id : "",
          selectedRouteId: selectedNarrativeRouteId,
        }));
        host.replaceChildren(view);
        host.setAttribute("aria-busy", "false");
        const focusId = behavior.focusId || narrativeReturnFocusId;
        narrativeReturnFocusId = "";
        focusNarrativeView(focusId, behavior.focusRouteId);
        return;
      }
      if (step.kind === "evidence") {
        const item = (Array.isArray(narrativeProjection?.items) ? narrativeProjection.items : []).find((candidate) => candidate.id === step.id);
        const parentId = String(item?.parent_object_id || item?.object_id || "");
        const localId = String(item?.evidence_id || item?.local_id || "");
        const exactEvidenceItem = item?.record_kind === "evidence"
          && Boolean(item.id === `ckl:${parentId}#evidence:${localId}`)
          && String(item.local_id || "") === localId
          && String(item.evidence_id || "") === localId
          && Array.isArray(item.applicable_passage_anchors)
          && item.applicable_passage_anchors.length > 0;
        const exactItem = Boolean(item)
          && item.id === step.id
          && (item.record_kind !== "evidence" || exactEvidenceItem)
          && (!step.parentObjectId || step.parentObjectId === parentId);
        const relationship = step.relationship;
        const exactRelationshipTarget = relationship?.basisKind !== "ckl_related_evidence"
          || (exactEvidenceItem
            && relationship.targetId === step.id
            && relationship.parentObjectId === parentId
            && relationship.targetEvidenceId === localId);
        if (!exactItem || !exactRelationshipTarget) {
          host.replaceChildren(explorer.renderEvidenceUnavailable(
            "the destination does not match an independently eligible evidence item by exact parent-qualified ID",
            step.id,
            narrativeTrail,
            narrativeRenderOptions(),
          ));
          host.setAttribute("aria-busy", "false");
          focusNarrativeView(behavior.focusId);
          return;
        }
        const connections = (Array.isArray(narrativeProjection?.connections) ? narrativeProjection.connections : [])
          .filter((edge) => edge?.source_id === item.id || edge?.target_id === item.id);
        const view = explorer.renderEvidenceDetail(item, connections, narrativeTrail, narrativeRenderOptions());
        host.replaceChildren(view);
        host.setAttribute("aria-busy", "false");
        focusNarrativeView(behavior.focusId);
        return;
      }
      if (step.kind === "subject") void loadNarrativeSubject(step, behavior);
    }

    async function loadNarrativeSubject(step, behavior = {}) {
      const requestSequence = ++sequence;
      controller?.abort();
      controller = new AbortController();
      renderLoading(host, "Loading connected CKL subject…");
      host.setAttribute("aria-busy", "true");
      try {
        const subject = await subjectLoader.get(step.targetId, controller.signal);
        if (requestSequence !== sequence || activeResourceId !== "narrative_explorer") return;
        if (!explorer.subjectMatchesId(step.targetId, subject)) {
          throw new Error("The CKL detail response did not match the recorded target identity.");
        }
        const subjectWithCurations = explorer.applyProjectionCurationsToSubject(subject, narrativeProjection);
        const view = explorer.renderSubjectDetail(subjectWithCurations, narrativeTrail, narrativeRenderOptions());
        host.replaceChildren(view);
        host.setAttribute("aria-busy", "false");
        focusNarrativeView(behavior.focusId);
      } catch (error) {
        if (error?.name === "AbortError" || requestSequence !== sequence || activeResourceId !== "narrative_explorer") return;
        const message = window.navigator?.onLine === false || error instanceof TypeError
          ? `No saved detail is available offline (${error?.message || "network unavailable"}).`
          : error?.message || "The CKL detail request did not complete.";
        host.replaceChildren(explorer.renderSubjectFailure(message, step.targetId, narrativeTrail, narrativeRenderOptions()));
        host.setAttribute("aria-busy", "false");
        focusNarrativeView(behavior.focusId);
      }
    }

    function cancelNarrativeDetailRequest() {
      sequence += 1;
      controller?.abort();
      controller = null;
    }

    function inspectNarrativeItem(item, trigger) {
      try {
        narrativeTrail = explorer.addEvidenceStep(narrativeTrail, item, trigger?.dataset?.narrativeFocusId || "");
        notifyNarrativeTrailChanged();
        renderActiveNarrativeTrail();
      } catch (error) {
        showTrailNotice(error?.message || "This evidence item cannot be opened.");
      }
    }

    function followNarrativeSubject(subject, relationship, trigger) {
      const result = explorer.followSubject(
        narrativeTrail,
        subject,
        relationship,
        trigger?.dataset?.narrativeFocusId || "",
      );
      if (result.error) {
        showTrailNotice(trailErrorMessage(result.error));
        return;
      }
      narrativeTrail = result.state;
      notifyNarrativeTrailChanged();
      renderActiveNarrativeTrail();
    }

    function followNarrativeEvidence(item, relationship, trigger) {
      const result = explorer.followEvidence(
        narrativeTrail,
        item,
        relationship,
        trigger?.dataset?.narrativeFocusId || "",
      );
      if (result.error) {
        showTrailNotice(trailErrorMessage(result.error));
        return;
      }
      narrativeTrail = result.state;
      notifyNarrativeTrailChanged();
      renderActiveNarrativeTrail();
    }

    async function followNarrativePassage(destination, relationship, trigger) {
      const previousSelection = explorer.trailCurrentSelection(narrativeTrail) || {};
      const selection = {
        book: destination.book,
        chapter: destination.chapter,
        startVerse: destination.startVerse,
        endVerse: destination.endVerse,
        selectedVerses: destination.startVerse
          ? Array.from({length: (destination.endVerse || destination.startVerse) - destination.startVerse + 1}, (_value, index) => destination.startVerse + index)
          : [],
        selectedText: "",
        translation: previousSelection.translation || "",
        reference: destination.reference,
      };
      const result = explorer.followPassage(
        narrativeTrail,
        {reference: destination.reference, selection},
        relationship,
        trigger?.dataset?.narrativeFocusId || "",
      );
      if (result.error) {
        showTrailNotice(trailErrorMessage(result.error));
        return;
      }
      narrativeTrail = result.state;
      const nextSelection = explorer.trailCurrentSelection(narrativeTrail);
      const routeId = String(relationship?.id || "").trim();
      try {
        cancelNarrativeDetailRequest();
        activePassageKey = explorer.urlFor(nextSelection);
        selectedNarrativeRouteId = routeId;
        if (!(await navigateReaderToSelection(nextSelection)) || activeResourceId !== "narrative_explorer") return;
        notifyNarrativeTrailChanged();
        const projectionResult = await narrativeSession.open(nextSelection);
        let currentSelectionKey = "";
        try { currentSelectionKey = explorer.urlFor(options.getSelection?.() || {}); } catch (_error) { currentSelectionKey = ""; }
        if (routeId
          && projectionResult?.status === "ready"
          && activeResourceId === "narrative_explorer"
          && activePassageKey === explorer.urlFor(nextSelection)
          && currentSelectionKey === activePassageKey) {
          renderActiveNarrativeTrail({focusRouteId: routeId});
        }
      } catch (error) {
        showTrailNotice(error?.message || "The linked passage could not be opened in the reader.");
      }
    }

    async function returnToNarrativeOrigin() {
      if (narrativeView.kind !== "overview") {
        narrativeView = {kind: "overview"};
        options.onNarrativeViewChange?.(narrativeView, {push: false});
      }
      narrativeTrail = explorer.returnToOrigin(narrativeTrail);
      const origin = explorer.trailCurrentSelection(narrativeTrail);
      pendingNarrativeFocusId = explorer.trailReturnFocusId(narrativeTrail);
      try {
        cancelNarrativeDetailRequest();
        activePassageKey = explorer.urlFor(origin);
        if (!(await navigateReaderToSelection(origin)) || activeResourceId !== "narrative_explorer") {
          pendingNarrativeFocusId = "";
          return;
        }
        notifyNarrativeTrailChanged();
        const requestedFocusId = pendingNarrativeFocusId;
        await narrativeSession.open(origin);
        if (activeResourceId !== "narrative_explorer") return;
        // The requested projection may resolve after open() returns. Keep its
        // focus target pending until that matching passage is rendered.
        if (pendingNarrativeFocusId !== requestedFocusId) return;
        const currentPassage = projectionPassageReference(narrativeProjection);
        if (normalizePassageReference(currentPassage) === normalizePassageReference(origin.reference)) {
          pendingNarrativeFocusId = "";
          renderActiveNarrativeTrail({focusId: requestedFocusId});
        } else {
          renderActiveNarrativeTrail();
        }
      } catch (error) {
        pendingNarrativeFocusId = "";
        showTrailNotice(error?.message || "The original passage could not be restored.");
      }
    }

    async function navigateReaderToSelection(selection) {
      const navigate = window.BHFReader?.navigateToPassage;
      if (typeof navigate !== "function") throw new Error("BHF reader navigation is unavailable.");
      let expectedSelectionKey = "";
      try { expectedSelectionKey = explorer.urlFor(selection || {}); } catch (_error) { return false; }
      const expectedManagedSelectionKey = managedReaderSelectionKeyFor(selection);
      if (!expectedManagedSelectionKey) return false;
      const requestSequence = ++managedReaderSelectionSequence;
      managedReaderSelectionKey = expectedManagedSelectionKey;
      const verses = Array.isArray(selection.selectedVerses) ? selection.selectedVerses : [];
      try {
        await navigate(
          selection.book,
          selection.chapter,
          selection.startVerse || null,
          selection.endVerse || selection.startVerse || null,
          {
            translation: selection.translation,
            selectedVerses: verses,
            selectedText: selection.selectedText,
            selectedWord: selection.selectedWord,
          },
        );
      } finally {
        if (managedReaderSelectionSequence !== requestSequence) return false;
      }
      let actualSelectionKey = "";
      try { actualSelectionKey = explorer.urlFor(options.getSelection?.() || {}); } catch (_error) { return false; }
      return managedReaderSelectionSequence === requestSequence && actualSelectionKey === expectedSelectionKey;
    }

    function managedReaderSelectionKeyFor(selection) {
      const book = String(selection?.book || "").trim();
      const chapter = Number(selection?.chapter || 0);
      if (!book || !Number.isInteger(chapter) || chapter < 1) return "";
      const selectedVerses = Array.isArray(selection?.selectedVerses)
        ? [...new Set(selection.selectedVerses.map(Number).filter((verse) => Number.isInteger(verse) && verse > 0))].sort((a, b) => a - b)
        : [];
      const startVerse = Number(selection?.startVerse || selection?.verse_start || selectedVerses[0] || 0) || 0;
      const endVerse = Number(selection?.endVerse || selection?.verse_end || selectedVerses[selectedVerses.length - 1] || startVerse) || 0;
      return JSON.stringify([book, chapter, startVerse, endVerse, selectedVerses]);
    }

    function isUnselectedSameChapter(selectionKey, expectedKey) {
      if (!selectionKey || !expectedKey) return false;
      try {
        const [book, chapter, startVerse, endVerse, selectedVerses] = JSON.parse(selectionKey);
        const [expectedBook, expectedChapter] = JSON.parse(expectedKey);
        return book === expectedBook
          && chapter === expectedChapter
          && startVerse === 0
          && endVerse === 0
          && Array.isArray(selectedVerses)
          && selectedVerses.length === 0;
      } catch (_error) {
        return false;
      }
    }

    function notifyNarrativeTrailChanged() {
      options.onNarrativeTrailChange?.(narrativeTrail, {push: true});
    }

    function focusNarrativeView(focusId = "", routeFocusId = "") {
      window.requestAnimationFrame?.(() => {
        if (routeFocusId) {
          const routeHeadings = Array.from(host.querySelectorAll?.("[data-narrative-route-focus-id]") || []);
          const routeHeading = routeHeadings.find((element) => element.dataset.narrativeRouteFocusId === routeFocusId);
          if (routeHeading) {
            routeHeading.scrollIntoView?.({block: "center", behavior: "smooth"});
            routeHeading.focus?.({preventScroll: true});
            return;
          }
        }
        const controls = Array.from(host.querySelectorAll?.("[data-narrative-focus-id]") || []);
        const launchingControl = controls.find((element) => element.dataset.narrativeFocusId === focusId);
        const target = launchingControl || host.querySelector?.("[data-narrative-primary]");
        target?.focus?.({preventScroll: true});
      });
    }

    function showTrailNotice(message) {
      const notice = document.createElement("p");
      notice.className = "narrative-explorer-caution";
      notice.setAttribute("role", "status");
      notice.textContent = message;
      const current = host.querySelector?.("[data-narrative-explorer], [aria-label='Evidence detail'], [aria-label='Connected CKL subject']");
      current?.prepend(notice);
    }

    function trailErrorMessage(error) {
      return ({
        cycle: "This destination already appears in the current trail; the cycle was stopped.",
        depth_limit: `The maximum of ${explorer.MAX_RELATIONSHIP_HOPS} relationship hops has been reached.`,
        missing_target: "The authored relationship does not identify a CKL target ID.",
        invalid_target: "The exact parent-qualified evidence destination is not valid in the current projection.",
        invalid_relationship: "This evidence edge does not match the current directed relationship in the passage projection.",
        invalid_reference: "The linked Scripture reference is not available in the reader's canonical book list.",
      })[error] || "This recorded relationship could not be followed.";
    }

    function readerBookOptions() {
      return Array.from(document.querySelector("[data-reader-book]")?.options || []).map((option) => ({
        value: option.value || option.label,
        chapters: Number(option.dataset?.chapters || 0),
      }));
    }

    function projectionPassageReference(projection) {
      return String(projection?.passage?.reference || "");
    }

    function normalizePassageReference(value) {
      return String(value || "").trim().toLowerCase().replace(/\s+/g, " ");
    }

    async function navigateNarrativeItem(item, action, trigger) {
      const destination = item?.navigation;
      const targetId = String(destination?.target_id || "").trim();
      if (!destination || !targetId) return false;
      if (destination.kind === "canonical_object") {
        await openCanonicalDetail(targetId);
        return true;
      }
      if (destination.kind === "archaeology_item") {
        await openArchaeologyDetail(targetId);
        return true;
      }
      if (destination.kind === "naked_bible_observation") {
        await openNakedBibleDetail(targetId);
        return true;
      }
      const physicalKinds = new Set([
        "physical_place", "physical_region", "political_territory", "route", "archaeological_site",
      ]);
      if (
        destination.selection_required === true
        && ["map_place", "map_route", "map_record", "map_manuscript"].includes(destination.kind)
        && physicalKinds.has(item.geography_kind)
      ) {
        await options.openResource?.("maps", {
          trigger,
          mapFocus: action?.mapFocusAllowed === true
            ? {
              kind: destination.kind === "map_route" ? "route" : "place",
              targetId,
              acknowledgeFocus: true,
            }
            : undefined,
        });
        return true;
      }
      return false;
    }

    async function renderPassage(resourceId, requestSequence, signal) {
      const selection = options.getSelection?.() || {};
      const selectionKey = window.BHFCompanionContext?.requestKey?.(selection) || "";
      const contextRecord = options.getContextRecord?.() || {
        key: selectionKey,
        status: "ready",
        context: options.getContext?.() || null,
      };
      if (resourceId === "commentary") {
        const parameters = new URLSearchParams();
        if (selection.startVerse) parameters.set("start_verse", String(selection.startVerse));
        if (selection.endVerse) parameters.set("end_verse", String(selection.endVerse));
        const suffix = parameters.toString() ? `?${parameters}` : "";
        const data = await requestJson(
          `/api/commentary/${encodeURIComponent(selection.book)}/${selection.chapter}${suffix}`,
          signal,
        );
        if (requestSequence !== sequence) return;
        renderCommentary(data);
        return;
      }
      if (resourceId === "translation_comparison") {
        await renderTranslationComparison(selection, requestSequence, signal);
        return;
      }
      if (resourceId === "archaeology") {
        await renderArchaeologyForPassage(selection, requestSequence, signal);
        return;
      }
      if (resourceId === "browse_research") {
        host.replaceChildren(renderResearchSources(false));
        host.setAttribute("aria-busy", "false");
        return;
      }
      if (contextRecord.status === "error" && contextRecord.key === selectionKey) {
        if (resourceId === "understand_passage") {
          renderContextUnavailable(host, contextRecord.error, window.navigator?.onLine === false, selection);
        } else {
          renderError(host, contextRecord.error || "Passage resources could not be loaded.");
        }
        return;
      }
      if (!contextRecord.context || contextRecord.status !== "ready" || contextRecord.key !== selectionKey) {
        renderLoading(host, resourceId === "understand_passage"
          ? `Loading contextual summaries for ${selection.reference || "this passage"}…`
          : `Loading ${selection.reference || "passage"} resources…`);
        return;
      }
      const context = contextRecord.context;
      if (resourceId === "places_locations") {
        renderPlacesLocations(context, selection, requestSequence);
      } else if (resourceId === "understand_passage") {
        host.replaceChildren(renderUnderstandPassage(context, selection, activeContextTopicId, {
          onTopicChange: setDirectContextTopic,
          onBrowseResearch: () => options.openResource?.("browse_research", {
            label: "Research library",
            trigger: host,
          }),
          onReturnToPassage: () => options.returnToPassage?.(),
          standalone: true,
        }));
        host.setAttribute("aria-busy", "false");
      } else if (["historical_context", "cultural_context", "original_audience", "literary_context", "covenant_context", "archaeology"].includes(resourceId)) {
        const narration = context.summaries?.narration?.by_context?.[resourceId];
        if (resourceId === "archaeology" && !narration) {
          renderArchaeology(context.summaries?.archaeology || [], true);
        } else {
          renderNarration(narration, resourceId, context.summaries?.archaeology || []);
        }
      } else if (["people", "places", "themes"].includes(resourceId)) {
        renderCanonicalCards(context.entities?.[resourceId] || [], resourceId, true);
      } else if (resourceId === "canonical") {
        renderCanonicalCards(context.summaries?.canonical || [], "canonical knowledge", true);
      } else if (resourceId === "timeline") {
        renderCanonicalCards(context.summaries?.timeline || [], "timeline", true);
      } else if (resourceId === "cross_references") {
        renderCrossReferences(context.summaries?.cross_references || []);
      }
    }

    async function renderExplore(resourceId, requestSequence, signal) {
      if (resourceId === "browse_research") {
        renderUnifiedResearchLibrary({}, requestSequence);
        return;
      }
      if (resourceId === "understand_passage") {
        renderError(host, "Open a Bible passage to view contextual research summaries.");
        return;
      }
      if (resourceId === "places_locations") {
        const selection = options.getSelection?.() || {};
        const key = window.BHFCompanionContext?.requestKey?.(selection) || "";
        const record = options.getContextRecord?.() || {};
        if (record.status === "ready" && record.key === key && record.context) {
          renderPlacesLocations(record.context, selection, requestSequence);
        } else {
          renderError(host, "Open a Bible passage to view its Biblical Geography.");
        }
        return;
      }
      if (resourceId === "archaeology") {
        const data = await requestJson("/api/archaeology?limit=12&include_media=false", signal);
        if (requestSequence !== sequence) return;
        renderArchaeologyCatalog(
          data.results || [],
          options.getSelection?.() || {},
          data.total_count ?? data.count,
        );
        return;
      }
      if (resourceId === "commentary") {
        const data = await requestJson("/api/commentary/diagnostics", signal);
        if (requestSequence !== sequence) return;
        renderCommentaryCollection(data);
        return;
      }
      const type = CANONICAL_TYPES[resourceId];
      const parameters = new URLSearchParams({limit: "12", include_placeholders: "false"});
      if (type) parameters.set("type", type);
      const data = await requestJson(`/api/canonical/search?${parameters}`, signal);
      if (requestSequence !== sequence) return;
      renderCanonicalCards(data.results || [], resourceId === "canonical" ? "canonical knowledge" : resourceId, false);
    }

    function renderUnifiedResearchLibrary(routeOptions, requestSequence) {
      researchLibrarySession?.dispose?.();
      researchLibrarySession = null;
      const library = window.BHFUnifiedResearchLibrary;
      if (!library?.create) {
        renderError(host, "The research library view could not be loaded.");
        return;
      }
      researchLibrarySession = library.create({
        host,
        selection: options.getSelection?.() || {},
        state: routeOptions?.researchState || {},
        editorialPreviewEnabled: window.BHFRuntimeConfig?.editorialPreviewEnabled === true,
        onStateChange: (state, behavior = {}) => options.onResearchStateChange?.(state, behavior),
        onReturnToPassage: () => options.returnToPassage?.(),
        onOpenExternal: (href) => { window.location.href = href; },
        onOpenCollection: (resourceId) => options.openResource?.(resourceId, {
          mode: "explore",
          label: resourceId === "maps" ? "Biblical Geography" : resourceId === "commentary" ? "Tyndale Study Notes" : "Archaeology",
        }),
        onOpenTrail: (trail, behavior = {}) => {
          const trailId = String(trail?.trail_id || "").trim();
          if (!trailId) return;
          const preview = behavior.preview === true && window.BHFRuntimeConfig?.editorialPreviewEnabled === true;
          options.openResource?.("research_trail", {
            trailId,
            stepOrder: 1,
            preview,
            label: "Research trail",
            trailReader: {
              trailId,
              stepOrder: 1,
              preview,
              originMode: window.BHFStudyCompanion?.getState?.().mode === "explore" ? "explore" : "passage",
            },
          });
        },
        onOpenDetail: (record) => {
          const targetId = String(record?.navigation?.target_id || "").trim();
          if (!targetId) return;
          if (record.source_id === "canonical_knowledge_library") {
            options.openResource?.("canonical", {detailId: targetId, label: "Canonical research detail"});
          } else if (record.source_id === "archaeology") {
            options.openResource?.("archaeology", {detailId: targetId, label: "Archaeology detail"});
          } else if (record.source_id === "naked_bible_podcast") {
            options.openResource?.("naked_bible", {
              detailId: targetId,
              detailSource: record.draft_only ? "editorial_preview" : "public",
              label: "Naked Bible Podcast observation",
            });
          } else if (record.source_id === "biblical_geography") {
            options.openResource?.("maps", {
              mode: "explore",
              mapFocus: {
                kind: record.navigation?.kind === "map_route" ? "route" : "place",
                targetId,
                acknowledgeFocus: true,
              },
            });
          }
        },
      });
      if (requestSequence !== sequence) {
        researchLibrarySession.dispose();
        researchLibrarySession = null;
      }
    }

    function renderResearchTrail(routeOptions, requestSequence) {
      researchTrailSession?.dispose?.();
      researchTrailSession = null;
      const reader = window.BHFResearchTrailReader;
      if (!reader?.create) {
        renderError(host, "The research trail view could not be loaded.");
        return;
      }
      const trailState = routeOptions?.trailReader || {
        trailId: routeOptions?.trailId || "",
        stepOrder: routeOptions?.stepOrder || 1,
        preview: routeOptions?.preview === true,
      };
      host.scrollTop = 0;
      researchTrailSession = reader.create({
        host,
        state: trailState,
        onStateChange: (next, behavior = {}) => options.onResearchTrailChange?.(next, behavior),
        onOpenScripture: (reference) => options.openConnectedPassage?.(reference),
        onReturnToOriginalPassage: (state) => options.returnToOriginPassage?.(state),
        onReturnToResearch: (state) => {
          options.openResource?.("browse_research", {
            mode: state.originMode === "explore" ? "explore" : "passage",
            researchState: state.returnResearchState || {scope: "trails", preview: state.preview === true},
            label: "Research library",
          });
        },
        onReturnToPassage: () => options.returnToPassage?.(),
        renderObservationDetail: (body, detail) => {
          body.replaceChildren(nakedBibleDetailBody(detail));
        },
      });
      host.setAttribute("aria-busy", "false");
      if (requestSequence !== sequence) {
        researchTrailSession?.dispose?.();
        researchTrailSession = null;
      }
    }

    function renderPlacesLocations(context, selection, requestSequence) {
      const view = window.BHFCompanionPlacesLocations?.render?.(context, {
        document,
        selection,
        locationRenderer: window.BHFCompanionLocations,
        locationOptions: {
          offline: context.offline === true,
          loadPage: async (page) => requestJson(
            window.BHFCompanionLocations.urlFor(page, page.cursor, page.limit),
            page.signal,
          ),
          openMap: (placeId, trigger) => options.openResource?.("maps", {
            trigger,
            mapFocus: {kind: "place", targetId: placeId, acknowledgeFocus: true},
          }),
          openCkl: async (objectId, trigger) => {
            await options.openResource?.("canonical", {trigger});
            return openCanonicalDetail(objectId);
          },
        },
        renderWalkTheLand: (target, value) => window.BHFCompanionDiscoveries?.render?.(
          target,
          value,
          {visible: true, showEmpty: true, narrativeExplorerEnabled: window.BHFRuntimeConfig?.narrativeExplorerEnabled === true},
        ),
      });
      if (requestSequence !== sequence) return;
      if (!view) {
        renderError(host, "Biblical Geography could not be displayed.");
        return;
      }
      cancelPlacesLocationsView();
      activePlacesLocationsView = view;
      commit(view);
      options.onPlacesLocationsRendered?.(context, view, selection);
    }

    function cancelPlacesLocationsView() {
      if (!activePlacesLocationsView) return;
      window.BHFCompanionLocations?.cancel?.(activePlacesLocationsView);
      activePlacesLocationsView = null;
    }

    function renderCommentary(data) {
      const entries = Array.isArray(data.entries) ? data.entries : [];
      const body = resourceBody("Tyndale Study Notes", entries.length
        ? `${entries.length} passage note${entries.length === 1 ? "" : "s"}`
        : "No notes cover this passage.");
      entries.forEach((entry) => {
        const card = summaryCard(entry.title || "Study note", entry.body || "");
        card.classList.add("companion-commentary-entry");
        body.append(card);
      });
      body.append(actionButton("Open full commentary →", "commentary"));
      commit(body);
    }

    function renderCommentaryCollection(data) {
      const available = Boolean(data.available);
      const body = resourceBody(
        "Tyndale Study Notes",
        available
          ? "The local commentary collection is installed. Select a chapter in the Bible to read its notes."
          : "The commentary collection is not installed on this device.",
      );
      (data.sources || []).forEach((source) => body.append(summaryCard(source.name || source.id, source.attribution || source.copyright || "")));
      commit(body);
    }

    async function renderTranslationComparison(selection, requestSequence, signal) {
      const entries = await options.getReadableTranslations?.();
      if (requestSequence !== sequence) return;
      const available = new Map();
      (Array.isArray(entries) ? entries : []).forEach((entry) => {
        const id = String(entry?.id || "").trim().toLowerCase();
        if (id && entry.installed === true && !available.has(id)) {
          available.set(id, entry);
        }
      });

      const requestedSourceId = String(
        selection?.translation || selection?.sourceTranslation || "",
      ).trim().toLowerCase();
      const sourceEntry = available.get(requestedSourceId)
        || available.values().next().value;
      const translations = sourceEntry
        ? [sourceEntry, ...Array.from(available.entries())
          .filter(([id]) => id !== String(sourceEntry.id).toLowerCase())
          .map(([, entry]) => entry)]
        : [];
      const selectedVerses = Array.isArray(selection?.selectedVerses)
        ? selection.selectedVerses.map(Number).filter((verse) => Number.isInteger(verse) && verse > 0)
        : [];
      const hasVerseSelection = selectedVerses.length > 0;
      const reference = String(selection?.reference || "").trim()
        || `${selection?.book || ""} ${Number(selection?.chapter || 0)}`.trim();
      if (!selection?.book || !Number(selection.chapter)) {
        renderError(host, "Choose a Scripture passage before comparing translations.");
        return;
      }

      const body = resourceBody(
        "Compare translations",
        "Parallel Bible text from translations installed on this device.",
      );
      body.classList.add("translation-comparison");
      const passageHeading = document.createElement("p");
      passageHeading.className = "translation-comparison-reference";
      passageHeading.dataset.comparisonReference = "true";
      passageHeading.setAttribute("role", "heading");
      passageHeading.setAttribute("aria-level", "4");
      passageHeading.textContent = reference;
      body.append(passageHeading);

      if (translations.length === 1) {
        const emptyState = document.createElement("p");
        emptyState.className = "companion-availability-empty translation-comparison-empty";
        emptyState.textContent = "Install or import another translation to compare this passage.";
        const manage = document.createElement("button");
        manage.type = "button";
        manage.className = "secondary";
        manage.dataset.openTranslationManagement = "true";
        manage.textContent = "Manage translations";
        body.append(emptyState, manage);
      }

      if (!translations.length) {
        const emptyState = document.createElement("p");
        emptyState.className = "companion-availability-empty";
        emptyState.textContent = "No installed translations are available to compare.";
        const manage = document.createElement("button");
        manage.type = "button";
        manage.className = "secondary";
        manage.dataset.openTranslationManagement = "true";
        manage.textContent = "Manage translations";
        body.append(emptyState, manage);
      }

      for (const entry of translations) {
        if (requestSequence !== sequence) return;
        const id = String(entry.id || "").toLowerCase();
        const section = document.createElement("section");
        section.className = "translation-comparison-section";
        section.dataset.comparisonTranslation = id;
        section.dataset.comparisonTranslationContainer = "true";
        const heading = document.createElement("h4");
        heading.textContent = `${entry.abbreviation || id.toUpperCase()} · ${entry.name || id.toUpperCase()}`;
        section.append(heading);
        try {
          const chapter = await options.loadChapterData?.(
            selection.book,
            Number(selection.chapter),
            id,
            {signal},
          );
          if (requestSequence !== sequence) return;
          const verses = (Array.isArray(chapter?.verses) ? chapter.verses : [])
            .filter((verse) => !hasVerseSelection || selectedVerses.includes(Number(verse.verse)));
          if (!verses.length) {
            const unavailable = document.createElement("p");
            unavailable.className = "companion-detail-status";
            unavailable.setAttribute("role", "status");
            unavailable.textContent = "This passage is unavailable in this translation.";
            section.append(unavailable);
          }
          verses.forEach((verse) => {
            const line = document.createElement("p");
            line.className = "translation-comparison-verse";
            line.dataset.comparisonVerse = String(verse.verse);
            const number = document.createElement("span");
            number.className = "translation-comparison-verse-number";
            number.setAttribute("aria-label", `Verse ${Number(verse.verse)}`);
            number.textContent = String(verse.verse);
            const text = document.createElement("span");
            text.className = "translation-comparison-verse-text";
            text.textContent = String(verse.text || "");
            line.append(number, text);
            section.append(line);
          });
        } catch (error) {
          if (error?.name === "AbortError") throw error;
          const unavailable = document.createElement("p");
          unavailable.className = "companion-detail-status";
          unavailable.setAttribute("role", "status");
          unavailable.textContent = "This translation is unavailable offline or could not be loaded.";
          section.append(unavailable);
        }
        body.append(section);
      }
      if (requestSequence === sequence) commit(body);
    }

    async function renderArchaeologyForPassage(selection, requestSequence, signal) {
      if (!selection?.book || !selection?.chapter || selection.hasPassageSelection !== true) {
        const body = resourceBody("Archaeology for this Passage", "Select a Bible passage to see recorded archaeology relationships.");
        body.append(archaeologyNavigation("passage", selection));
        if (requestSequence === sequence) commit(body);
        return;
      }
      const parameters = new URLSearchParams({book: selection.book, chapter: String(selection.chapter)});
      if (selection.startVerse) parameters.set("verse_start", String(selection.startVerse));
      if (selection.endVerse) parameters.set("verse_end", String(selection.endVerse));
      const data = await requestJson(`/api/archaeology/for-passage?${parameters}`, signal);
      if (requestSequence !== sequence) return;
      renderArchaeologyPassage(data, selection);
    }

    function renderArchaeologyCatalog(items, selection, totalCount = items.length) {
      const total = Math.max(Number(totalCount) || 0, items.length);
      const body = resourceBody("Archaeology & Ancient History", `${total} record${total === 1 ? "" : "s"} available in the full catalog.`);
      body.append(archaeologyNavigation("catalog", selection));
      if (!items.length) {
        const empty = document.createElement("p");
        empty.className = "companion-detail-status";
        empty.setAttribute("role", "status");
        empty.textContent = total === 0
          ? "No reviewed archaeology records are available in the local database."
          : "No reviewed archaeology records match this catalog request.";
        body.append(empty);
      }
      items.slice(0, 12).forEach((item) => {
        const subtitle = [item.item_type, item.period, item.confidence].filter(Boolean).join(" · ");
        body.append(archaeologySummaryCard(item, item.summary || item.why_it_matters || subtitle, subtitle));
      });
      const link = document.createElement("a");
      link.className = "companion-detail-action";
      link.href = "/archaeology";
      link.textContent = "Browse Archaeology & Ancient History →";
      body.append(link);
      commit(body);
    }

    const ARCHAEOLOGY_RELATIONSHIP_LABELS = {
      direct: "Direct relationship",
      direct_context: "Direct passage context",
      textual_witness: "Textual witness",
      historical_context: "Historical context",
      historical_setting: "Historical setting",
      cultural_context: "Cultural context",
      comparative_context: "Comparative historical context",
      possible_association: "Possible association",
      disputed_association: "Disputed association",
      context: "Context",
      related_context: "Related historical and cultural context",
    };

    const ARCHAEOLOGY_RELATIONSHIP_DEFINITIONS = {
      direct: "The record has a direct recorded relationship to the passage.",
      direct_context: "The record identifies the place, object, or setting named in the passage.",
      textual_witness: "The record preserves or relates to wording in the passage.",
      historical_context: "The record supplies historical background for the passage.",
      historical_setting: "The record supplies the historical setting around the passage.",
      cultural_context: "The record supplies cultural background for the passage.",
      comparative_context: "The record supplies comparative context. It is not evidence for the passage.",
      possible_association: "The record may be associated with the passage, but the identification is uncertain.",
      disputed_association: "The association between the record and the passage is disputed.",
      context: "The record supplies background context for the passage.",
      related_context: "The record is not linked to this passage. It shares a site or period with a linked record.",
    };

    function archaeologyRelationshipLabel(value) {
      const key = String(value || "").trim();
      if (ARCHAEOLOGY_RELATIONSHIP_LABELS[key]) return ARCHAEOLOGY_RELATIONSHIP_LABELS[key];
      return key ? key.replaceAll("_", " ").replace(/^./, (letter) => letter.toUpperCase()) : "Relationship not recorded";
    }

    function archaeologyRelationshipDefinition(value, fallback = "") {
      const key = String(value || "").trim();
      return fallback || ARCHAEOLOGY_RELATIONSHIP_DEFINITIONS[key] || "The relationship type is recorded in the archaeology link.";
    }

    function renderArchaeologyPassage(result, selection) {
      const reference = result?.reference || selection.reference || "this passage";
      const allItems = Array.isArray(result?.archaeological_items) ? result.archaeological_items : [];
      const items = allItems.filter((item) => Array.isArray(item?.matched_scripture_links)
        && item.matched_scripture_links.length > 0
        && item.evidence_scope !== "related_context");
      const contextItems = (Array.isArray(result?.related_context_items) ? result.related_context_items : [])
        .filter((item) => item?.evidence_scope === "related_context"
          && (item.matched_scripture_links || []).length === 0);
      const body = resourceBody("Archaeology for this Passage", `Current passage: ${reference}`);
      body.append(archaeologyNavigation("passage", selection));
      if (!items.length) {
        const empty = document.createElement("p");
        empty.className = "companion-detail-status";
        empty.setAttribute("role", "status");
        empty.dataset.archaeologyEmptyReason = result?.empty_reason || "no_linked_records";
        empty.textContent = result?.empty_reason === "catalog_empty"
          ? "No reviewed archaeology records are available in the local database."
          : `No archaeology is linked to ${reference} in the recorded Scripture relationships.`;
        body.append(empty);
      }
      items.slice(0, 12).forEach((item) => body.append(archaeologyPassageCard(item)));

      const contextSection = document.createElement("section");
      contextSection.className = "companion-archaeology-context";
      contextSection.dataset.archaeologyContext = "true";
      const contextHeading = document.createElement("h4");
      contextHeading.textContent = "Related historical and cultural context";
      const contextNote = document.createElement("p");
      contextNote.className = "companion-detail-status";
      contextNote.textContent = "These reviewed records are not linked to this passage in the recorded Scripture relationships.";
      contextSection.append(contextHeading, contextNote);
      if (!contextItems.length) {
        const contextEmpty = document.createElement("p");
        contextEmpty.className = "companion-detail-status";
        contextEmpty.setAttribute("role", "status");
        const reason = result?.context_empty_reason || (items.length ? "no_related_context_records" : "no_linked_record_anchor");
        contextEmpty.dataset.archaeologyContextEmpty = reason;
        contextEmpty.textContent = reason === "catalog_empty"
          ? "No reviewed archaeology records are available in the local database."
          : reason === "no_linked_record_anchor"
            ? "No related context record is selected because no archaeology record is linked to this passage."
            : "No additional reviewed context records share a site or period with a linked record.";
        contextSection.append(contextEmpty);
      }
      contextItems.slice(0, 12).forEach((item) => contextSection.append(archaeologyPassageCard(item, {context: true})));
      body.append(contextSection);
      commit(body);
    }

    function archaeologyNavigation(mode, selection) {
      const nav = document.createElement("nav");
      nav.className = "companion-archaeology-navigation";
      nav.setAttribute("aria-label", "Archaeology view");
      const forPassage = document.createElement("button");
      forPassage.type = "button";
      forPassage.className = "secondary";
      forPassage.textContent = "Archaeology for this Passage";
      forPassage.setAttribute("aria-current", String(mode === "passage"));
      forPassage.disabled = selection?.hasPassageSelection !== true;
      forPassage.addEventListener("click", () => void open("archaeology", {mode: "passage"}));
      const catalog = document.createElement("button");
      catalog.type = "button";
      catalog.className = "secondary";
      catalog.textContent = "Archaeology & Ancient History";
      catalog.setAttribute("aria-current", String(mode === "catalog"));
      catalog.addEventListener("click", () => void open("archaeology", {mode: "explore"}));
      nav.append(forPassage, catalog);
      if (selection?.hasPassageSelection !== true) {
        const note = document.createElement("p");
        note.className = "companion-detail-status";
        note.textContent = "Select a Bible passage to view archaeology for that passage.";
        nav.append(note);
      }
      return nav;
    }

    function archaeologyPassageCard(item, options = {}) {
      const isContext = options.context === true || item.evidence_scope === "related_context";
      const card = document.createElement("article");
      card.className = "companion-summary-card companion-archaeology-passage-card";
      card.dataset.archaeologyScope = isContext ? "related_context" : "passage_linked";
      const heading = document.createElement("h4");
      heading.textContent = String(item.title || item.id || "Archaeology record");
      card.append(heading);
      const metadata = [item.item_type, item.period, item.confidence].filter(Boolean).join(" · ");
      if (metadata) {
        const line = document.createElement("p");
        line.className = "companion-summary-meta";
        line.textContent = metadata;
        card.append(line);
      }
      if (isContext) {
        appendArchaeologyField(card, "Scope", "Related historical and cultural context — not linked to this passage");
        const basis = Array.isArray(item.context_basis) ? item.context_basis.filter(Boolean) : [];
        appendArchaeologyField(card, "Context basis", basis.length
          ? basis.join("; ")
          : "Shares a site or period with a linked record");
      } else {
        appendArchaeologyField(card, "Recorded Scripture relationship", (item.matched_scripture_links || []).map((link) => {
          const range = link.verse_start === link.verse_end
            ? `${link.verse_start}`
            : `${link.verse_start}-${link.verse_end}`;
          const reference = `${link.book} ${link.chapter}:${range}`;
          const label = archaeologyRelationshipLabel(link.relationship_type);
          return `${reference} · ${label}${link.notes ? ` — ${link.notes}` : ""}`;
        }).join("; "));
        const relationshipType = item.biblical_relationship || (item.matched_scripture_links || [])[0]?.relationship_type;
        appendArchaeologyField(
          card,
          "Relationship meaning",
          archaeologyRelationshipDefinition(relationshipType, item.relationship_definition || ""),
        );
        if (item.evidence_role_label) {
          appendArchaeologyField(card, "Evidence role", item.evidence_role_label);
        }
      }
      appendArchaeologyField(
        card,
        isContext ? "Biblical relevance recorded for this record" : "Biblical relevance",
        item.biblical_relevance || item.description || "Not recorded",
      );
      const source = item.source || {};
      const sourceRights = [
        source.source_type,
        source.license ? `License: ${source.license}` : "License: Not recorded",
      ].filter(Boolean).join(" · ");
      const sourceLabel = [source.label || source.id, sourceRights].filter(Boolean).join(" · ");
      appendArchaeologyField(card, "Source record", sourceLabel || source.url || "Not recorded");
      if (source.url && /^https?:\/\//i.test(source.url)) {
        const link = document.createElement("a");
        link.href = source.url;
        link.textContent = source.url;
        link.rel = "noreferrer";
        card.append(link);
      }
      const evidenceSources = Array.isArray(item.evidence_sources) ? item.evidence_sources : [];
      appendArchaeologyField(card, "External evidence sources", evidenceSources.length
        ? evidenceSources.map((entry) => [
          entry.label,
          entry.source_type,
          entry.url,
          entry.license ? `License: ${entry.license}` : "License: Not recorded",
          entry.scope,
          entry.record_id,
        ].filter(Boolean).join(" · ")).join("; ")
        : "No separate external evidence source is recorded.");
      const uncertainty = [item.dispute_status, item.interpretive_caution || item.scholarly_context]
        .filter(Boolean).join(" · ") || "No interpretive caution is recorded.";
      appendArchaeologyField(card, "Uncertainty", uncertainty);
      return card;
    }

    function appendArchaeologyField(card, label, value) {
      const section = document.createElement("section");
      const heading = document.createElement("strong");
      heading.textContent = label;
      const content = document.createElement("p");
      content.textContent = String(value || "Not recorded");
      section.append(heading, content);
      card.append(section);
    }

    function renderNarration(narration, resourceId, supplemental = []) {
      const labels = {
        historical_context: "Historical Context",
        cultural_context: "Cultural Context",
        original_audience: "Original Audience",
        literary_context: "Literary Context",
        covenant_context: "Covenant Context",
        archaeology: "Archaeological Context",
      };
      const body = resourceBody(
        labels[resourceId] || narration?.title || "Context",
        narration?.source_count
          ? `Evidence · ${narration.source_count} source${narration.source_count === 1 ? "" : "s"}`
          : "Deterministic context from the selected CKL evidence",
      );
      appendNarrationContent(body, narration, resourceId, supplemental);
      commit(body);
    }

    function appendNarrationContent(body, narration, resourceId, supplemental = [], supportLabel = "Evidence") {
      if (!narration || !narration.has_content) {
        body.append(summaryCard("No narrated evidence", "The selected CKL records do not support a compact narration for this context."));
        return;
      }
      if (narration.lead?.text) {
        const lead = summaryCard("In brief", narration.lead.text);
        lead.classList.add("companion-narration-lead");
        appendEvidenceDisclosure(lead, narration.lead, supportLabel);
        body.append(lead);
      }
      (narration.sections || []).forEach((section) => {
        const container = document.createElement("section");
        const heading = document.createElement("h4");
        heading.textContent = section.heading || "Context";
        container.append(heading);
        const sentences = (section.sentences || []).filter((sentence) => sentence?.text);
        if (section.type === "caution") {
          sentences.forEach((sentence) => {
            const paragraph = document.createElement("p");
            paragraph.textContent = sentence.text;
            container.append(paragraph);
          });
        } else if (sentences.length) {
          const paragraph = document.createElement("p");
          paragraph.textContent = sentences.map((sentence) => sentence.text).join(" ");
          container.append(paragraph);
        }
        appendSectionEvidenceDisclosure(container, sentences, supportLabel);
        body.append(container);
      });
      if (resourceId === "archaeology" && supplemental.length) {
        const related = document.createElement("section");
        const heading = document.createElement("h4");
        heading.textContent = "Related archaeology records";
        related.append(heading);
        supplemental.slice(0, 2).forEach((item) => {
          related.append(archaeologySummaryCard(item, item.summary || item.why_it_matters || ""));
        });
        body.append(related);
      }
    }

    function renderUnderstandPassage(context, selection, topicId, callbacks = {}) {
      const selectedTopicId = normalizeContextTopicId(topicId) || "historical_context";
      const topic = CONTEXT_TOPICS.find((item) => item.id === selectedTopicId) || CONTEXT_TOPICS[0];
      const root = document.createElement("section");
      root.className = "companion-understand-passage";
      root.dataset.understandPassage = "";

      const heading = document.createElement("h3");
      heading.textContent = "Understand the Passage";
      heading.tabIndex = -1;
      heading.dataset.narrativePrimary = "true";
      const reference = document.createElement("p");
      reference.className = "companion-detail-intro";
      reference.textContent = selection?.reference ? `Current passage: ${selection.reference}` : "Contextual summaries for the selected passage.";
      const provenance = document.createElement("p");
      provenance.className = "companion-context-provenance";
      provenance.textContent = "Explore context for the selected passage.";
      root.append(heading, reference, provenance);

      const topicNav = document.createElement("nav");
      topicNav.className = "companion-context-topics";
      topicNav.setAttribute("aria-label", "Context topics");
      CONTEXT_TOPICS.forEach((entry) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "companion-context-topic";
        button.dataset.contextTopicId = entry.id;
        button.setAttribute("aria-pressed", String(entry.id === selectedTopicId));
        button.textContent = entry.title;
        button.addEventListener("click", (event) => callbacks.onTopicChange?.(entry.id, event.currentTarget || button));
        topicNav.append(button);
      });
      root.append(topicNav);

      const topicPanel = document.createElement("section");
      topicPanel.className = "companion-context-topic-panel";
      topicPanel.dataset.contextTopicPanel = selectedTopicId;
      topicPanel.setAttribute("aria-labelledby", `companion-context-topic-heading-${selectedTopicId}`);
      const topicHeading = document.createElement("h4");
      topicHeading.id = `companion-context-topic-heading-${selectedTopicId}`;
      topicHeading.textContent = topic.title;
      topicPanel.append(topicHeading);

      const narration = context?.summaries?.narration?.by_context?.[selectedTopicId];
      const resource = context?.resources?.[selectedTopicId] || {};
      const state = ["available", "unavailable", "unknown"].includes(resource.state)
        ? resource.state
        : resource.available === true
          ? "available"
          : resource.available === false
            ? "unavailable"
            : "unknown";
      const isOffline = context?.offline === true || window.navigator?.onLine === false;
      const status = document.createElement("p");
      status.className = "companion-context-topic-status";
      status.setAttribute("role", "status");
      if (narration?.has_content === true) {
        if (isOffline) status.textContent = "Showing the loaded contextual summary; it could not be refreshed while offline.";
        else if (state === "unknown") status.textContent = "Summary text is available, but retrieval status for this topic is unknown.";
        appendNarrationContent(topicPanel, narration, selectedTopicId, [], "Recorded support");
      } else if (state === "unavailable") {
        status.textContent = "Completed lookup: no linked contextual evidence was returned for this topic.";
      } else if (isOffline) {
        status.textContent = "This topic could not be checked while offline.";
      } else if (state === "available") {
        status.textContent = "Contextual evidence is available, but no summary text is recorded for this topic.";
      } else {
        status.textContent = "Availability is unknown because the source lookup did not complete.";
      }
      if (status.textContent) topicPanel.append(status);
      root.append(topicPanel);

      const actions = document.createElement("nav");
      actions.className = "companion-context-actions";
      actions.setAttribute("aria-label", "Context research navigation");
      if (callbacks.onBackToTopics) {
        const back = document.createElement("button");
        back.type = "button";
        back.className = "secondary companion-context-back";
        back.textContent = "Back to topics";
        back.addEventListener("click", callbacks.onBackToTopics);
        actions.append(back);
      }
      if (callbacks.onReturnToPassage) {
        const returnButton = document.createElement("button");
        returnButton.type = "button";
        returnButton.className = "secondary companion-context-return";
        returnButton.textContent = `Return to ${String(selection?.reference || "").trim() || "passage"}`;
        returnButton.addEventListener("click", callbacks.onReturnToPassage);
        actions.append(returnButton);
      }
      root.append(actions);

      if (callbacks.focusTopicId) {
        window.requestAnimationFrame?.(() => {
          const active = root.querySelector?.(`[data-context-topic-id="${callbacks.focusTopicId}"]`);
          active?.focus?.({preventScroll: true});
        });
      }
      return root;
    }

    function renderContextUnavailable(target, message, offline = false, selection = {}) {
      const body = resourceBody("Understand the Passage", "Contextual summaries for the selected passage.");
      if (selection.reference) {
        const reference = document.createElement("p");
        reference.className = "companion-detail-intro";
        reference.textContent = `Current passage: ${selection.reference}`;
        body.append(reference);
      }
      const status = document.createElement("p");
      status.className = "companion-context-topic-status";
      status.setAttribute("role", "status");
      status.textContent = offline
        ? "Contextual summaries are unavailable offline. No current response could be loaded."
        : `Contextual summaries could not be loaded${message ? `: ${message}` : "."}`;
      body.append(status);
      target.replaceChildren(body);
      target.setAttribute("aria-busy", "false");
    }

    function renderResearchSources(inExplorer, callbacks = {}) {
      const body = document.createElement("div");
      body.className = "companion-research-sources-view";
      const heading = document.createElement("h3");
      heading.textContent = "Research library";
      heading.tabIndex = -1;
      if (inExplorer) heading.dataset.narrativePrimary = "true";
      const intro = document.createElement("p");
      intro.className = "companion-detail-intro";
      intro.textContent = "Open existing research libraries and passage tools. Word Study remains in the reader Lexicon workflow; Compare Translations remains in the passage action row.";
      body.append(heading, intro);

      if (inExplorer) {
        const controls = document.createElement("nav");
        controls.className = "narrative-explorer-category-controls";
        controls.setAttribute("aria-label", "Research source navigation");
        const back = document.createElement("button");
        back.type = "button";
        back.className = "secondary";
        back.textContent = "Back to topics";
        back.addEventListener("click", callbacks.onBack);
        const returnButton = document.createElement("button");
        returnButton.type = "button";
        returnButton.className = "secondary";
        returnButton.textContent = "Return to Passage";
        returnButton.addEventListener("click", callbacks.onReturnToPassage);
        controls.append(back, returnButton);
        body.append(controls);
      }

      const libraries = document.createElement("section");
      libraries.className = "companion-research-source-group";
      const librariesHeading = document.createElement("h4");
      librariesHeading.textContent = "Collections and tools";
      libraries.append(librariesHeading);
      libraries.append(researchResourceButton("Open canonical research records", "canonical", "explore"));
      libraries.append(researchResourceButton("Open Biblical Geography & Maps", "maps", "explore"));
      const archaeology = document.createElement("a");
      archaeology.className = "companion-text-button companion-research-source-link";
      archaeology.href = "/archaeology";
      archaeology.textContent = "Archaeology & Ancient History";
      libraries.append(archaeology);
      const nakedBible = document.createElement("a");
      nakedBible.className = "companion-text-button companion-research-source-link";
      nakedBible.href = "/research/naked-bible";
      nakedBible.textContent = "Naked Bible Podcast catalogue";
      libraries.append(nakedBible);
      body.append(libraries);

      const passage = document.createElement("section");
      passage.className = "companion-research-source-group";
      const passageHeading = document.createElement("h4");
      passageHeading.textContent = "Passage tools";
      passage.append(passageHeading);
      passage.append(researchResourceButton("Open Cross References", "cross_references"));
      passage.append(researchResourceButton("Open Timeline", "timeline"));
      passage.append(researchResourceButton("Archaeology for this Passage", "archaeology"));
      passage.append(researchResourceButton("Open Biblical Geography", "places_locations"));
      body.append(passage);
      return body;
    }

    function researchResourceButton(label, resourceId, mode = "") {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "companion-text-button companion-research-source-link";
      button.dataset.companionResource = resourceId;
      button.dataset.companionResourceLabel = label.replace(/^Open /, "");
      if (mode) button.dataset.companionResourceMode = mode;
      button.textContent = label;
      return button;
    }

    function appendEvidenceDisclosure(host, sentence, disclosureLabel = "Evidence") {
      const lines = evidenceLines(sentence);
      if (!lines.length) return;
      const details = document.createElement("details");
      details.className = "companion-evidence-disclosure";
      const summary = document.createElement("summary");
      summary.textContent = "Supporting sources";
      details.append(summary);
      const list = document.createElement("ul");
      lines.forEach((value) => {
        const item = document.createElement("li");
        item.textContent = value;
        list.append(item);
      });
      details.append(list);
      host.append(details);
    }

    function appendSectionEvidenceDisclosure(host, sentences, disclosureLabel = "Evidence") {
      if (!sentences.length || !sentences.some((sentence) => evidenceLines(sentence).length)) return;
      const details = document.createElement("details");
      details.className = "companion-evidence-disclosure companion-section-evidence";
      const summary = document.createElement("summary");
      summary.textContent = "Supporting sources";
      details.append(summary);
      const sentenceList = document.createElement("ol");
      sentences.forEach((sentence, index) => {
        const entry = document.createElement("li");
        const label = document.createElement("strong");
        label.textContent = `Sentence ${index + 1}`;
        entry.append(label);
        const lines = document.createElement("ul");
        evidenceLines(sentence).forEach((value) => {
          const item = document.createElement("li");
          item.textContent = value;
          lines.append(item);
        });
        entry.append(lines);
        sentenceList.append(entry);
      });
      details.append(sentenceList);
      host.append(details);
    }

    function evidenceLines(sentence) {
      const sources = Array.isArray(sentence?.source_details) ? sentence.source_details : [];
      return [
        sentence?.certainty ? `Certainty: ${humanizeMetadata(sentence.certainty)}` : "",
        sentence?.uncertainty ? `Uncertainty: ${sentence.uncertainty}` : "",
        ...sources.filter((source) => source?.title).map((source) => `Source: ${source.title}${source.locator ? ` · ${source.locator}` : ""}`),
      ].filter(Boolean);
    }

    function humanizeMetadata(value) {
      return String(value || "").replaceAll("_", " ").replaceAll("-", " ");
    }

    function renderCanonicalCards(items, label, contextual) {
      const body = resourceBody(
        titleCase(label),
        items.length
          ? `${items.length} ${contextual ? "passage-related" : "browsable"} result${items.length === 1 ? "" : "s"}`
          : `No ${label} records are available${contextual ? " for this passage" : ""}.`,
      );
      items.slice(0, 12).forEach((item) => {
        const title = item.title || item.name || item.id;
        const governanceNotice = item.content_status === "draft"
          && item.review_status === "in_review"
          && item.human_review_required === true
          ? "Draft evidence — awaiting human review"
          : "";
        const card = summaryCard(title, item.summary || "", item.type || item.relationship || "");
        if (governanceNotice) {
          const notice = document.createElement("p");
          notice.className = "companion-summary-meta companion-summary-governance";
          notice.textContent = governanceNotice;
          card.append(notice);
        }
        if (item.id || item.title) {
          card.dataset.canonicalId = item.id || item.title;
          card.tabIndex = 0;
          card.setAttribute("role", "button");
          card.setAttribute(
            "aria-label",
            `View ${title} details${governanceNotice ? `. ${governanceNotice}` : ""}`,
          );
        }
        body.append(card);
      });
      body.append(actionButton("Open Canonical Knowledge →", "canonical"));
      commit(body);
    }

    function renderCrossReferences(items) {
      const body = resourceBody("Cross References", `${items.length} related Scripture reference${items.length === 1 ? "" : "s"}`);
      const list = document.createElement("ul");
      list.className = "companion-reference-list";
      items.forEach((item) => {
        const entry = document.createElement("li");
        entry.textContent = String(item);
        list.append(entry);
      });
      body.append(list);
      commit(body);
    }

    function appendGroup(body, label, items) {
      if (!items.length) return;
      const heading = document.createElement("h3");
      heading.textContent = label;
      body.append(heading);
      items.forEach((item) => body.append(summaryCard(
        item.title || item.name || item.id,
        item.summary || item.description || "",
        item.confidence || item.period || "",
      )));
    }

    function resourceBody(title, description) {
      const body = document.createElement("div");
      body.className = "companion-detail-body";
      const heading = document.createElement("h3");
      heading.textContent = title;
      const intro = document.createElement("p");
      intro.className = "companion-detail-intro";
      intro.textContent = description;
      body.append(heading, intro);
      return body;
    }

    function summaryCard(title, summary, meta = "") {
      const card = document.createElement("article");
      card.className = "companion-summary-card";
      const heading = document.createElement("h4");
      heading.textContent = title || "Resource";
      card.append(heading);
      if (meta) {
        const metadata = document.createElement("p");
        metadata.className = "companion-summary-meta";
        metadata.textContent = meta;
        card.append(metadata);
      }
      if (summary) {
        const text = document.createElement("p");
        text.textContent = summary;
        card.append(text);
      }
      return card;
    }

    function archaeologySummaryCard(item, summary, meta = "") {
      const card = summaryCard(item.title || item.name || item.id, summary, meta);
      if (item.id) {
        card.dataset.archaeologyId = item.id;
        card.tabIndex = 0;
        card.setAttribute("role", "button");
        card.setAttribute("aria-label", `View evidence details for ${item.title || item.name || item.id}`);
      }
      return card;
    }

    function actionButton(label, resourceId) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "companion-detail-action";
      button.dataset.openLegacyResource = resourceId;
      button.textContent = label;
      return button;
    }

    function handleClick(event) {
      const generalRecord = event.target.closest("[data-discovery-general-record]");
      if (generalRecord) {
        const target = host.querySelector("[data-discovery-general-record-heading]");
        target?.scrollIntoView?.({block: "start"});
        target?.focus?.({preventScroll: true});
        return;
      }
      const translationManagement = event.target.closest("[data-open-translation-management]");
      if (translationManagement) {
        void options.openTranslationManager?.(translationManagement);
        return;
      }
      const legacy = event.target.closest("[data-open-legacy-resource]");
      if (legacy) {
        showLegacy(legacy.dataset.openLegacyResource);
        return;
      }
      const canonical = event.target.closest("[data-canonical-query]");
      const canonicalCard = event.target.closest("[data-canonical-id]");
      const archaeologyCard = event.target.closest("[data-archaeology-id]");
      if (archaeologyCard) {
        void openArchaeologyDetail(archaeologyCard.dataset.archaeologyId, archaeologyCard);
        return;
      }
      if (canonicalCard) {
        void openCanonicalDetail(canonicalCard.dataset.canonicalId, canonicalCard);
        return;
      }
      const nativeBack = event.target.closest("[data-native-resource-back]");
      if (nativeBack) {
        restoreNativeBackView();
        return;
      }
      if (canonical) {
        showLegacy("canonical");
        window.BHFStudyActions?.openCanonicalQuery?.(canonical.dataset.canonicalQuery);
      }
    }

    function handleKeydown(event) {
      if (event.key !== "Enter" && event.key !== " ") return;
      const interactiveCard = event.target.closest("[data-archaeology-id], [data-canonical-id], [data-canonical-query]");
      if (!interactiveCard) return;
      event.preventDefault();
      interactiveCard.click();
    }

    async function openCanonicalDetail(objectId, trigger = null, options = {}) {
      const {rememberBack = true, discoveryRelationship = null} = options;
      const normalized = String(objectId || "").trim();
      if (!normalized) return;
      if (rememberBack) saveNativeBackView("[data-canonical-id]", trigger);
      sequence += 1;
      const requestSequence = sequence;
      controller?.abort();
      controller = new AbortController();
      renderLoading(host, "Loading entity details…");
      try {
        const detail = await requestJson(`/api/canonical/objects/${encodeURIComponent(normalized)}`, controller.signal);
        if (requestSequence !== sequence) return;
        if (String(detail?.id || "").trim() !== normalized) {
          throw new Error("The canonical object returned does not match the selected canonical record.");
        }
        renderCanonicalDetail(detail, discoveryRelationship);
      } catch (error) {
        if (error?.name !== "AbortError" && requestSequence === sequence) {
          if (discoveryRelationship) renderDiscoveryFailure(error?.message || "This entity could not be loaded.", discoveryRelationship);
          else renderError(host, error?.message || "This entity could not be loaded.");
        }
      }
    }

    async function openArchaeologyDetail(itemId, trigger = null, options = {}) {
      const {rememberBack = true, discoveryRelationship = null} = options;
      const normalized = String(itemId || "").trim();
      if (!normalized) return;
      if (rememberBack) saveNativeBackView("[data-archaeology-id]", trigger);
      sequence += 1;
      const requestSequence = sequence;
      controller?.abort();
      controller = new AbortController();
      renderLoading(host, "Loading archaeological evidence…");
      try {
        const detail = await requestJson(`/api/archaeology/items/${encodeURIComponent(normalized)}`, controller.signal);
        if (requestSequence !== sequence) return;
        renderArchaeologyDetail(detail, discoveryRelationship);
      } catch (error) {
        if (error?.name !== "AbortError" && requestSequence === sequence) {
          if (discoveryRelationship) renderDiscoveryFailure(error?.message || "This archaeology record could not be loaded.", discoveryRelationship);
          else renderError(host, error?.message || "This archaeology record could not be loaded.");
        }
      }
    }

    function nakedBibleDetailBody(detail, discoveryRelationship = null) {
      const title = detail.episode?.title || "Naked Bible Podcast observation";
      const betaStatuses = ["public_beta", "community_review", "community_beta"];
      const communityReview = detail.community_review === true || detail.publication_status === "community_review" || detail.content_status === "community_review";
      const communityBeta = detail.publication_status === "community_beta" || detail.content_status === "community_beta" || detail.release === "community_beta";
      const publicBeta = betaStatuses.includes(detail.publication_status) || betaStatuses.includes(detail.content_status);
      const subtitle = detail.editorial_preview
        ? "Local editorial draft · publication eligibility pending"
        : communityReview
          ? "Community review research · AI-assisted · not formally reviewed scholarship"
          : publicBeta
            ? `${communityBeta ? "Community beta" : "Public beta"} research · AI-assisted · not formally reviewed scholarship`
            : "Reviewed research observation";
      const body = resourceBody(title, subtitle);
      appendDiscoveryRelationship(body, discoveryRelationship);
      if (discoveryRelationship) appendFullRecordHeading(body);
      if (detail.review_label) appendDiscoveryField(body, "Review label", detail.review_label);
      if (detail.placeholder) appendDiscoveryField(body, "Placeholder", "This record is a placeholder because its archived content cannot responsibly be exposed pending editorial review. Attribution and official episode links are retained.");
      if (publicBeta) appendDiscoveryField(body, communityReview ? "Community review disclosure" : "Public beta disclosure", detail.beta_disclosure || "Community beta research: AI-assisted observation drafted from the episode and not formally reviewed scholarship. Transcript reuse permission is not verified.");
      if (communityReview && Array.isArray(detail.community_review_reasons) && detail.community_review_reasons.length) {
        appendDiscoveryField(body, "Community review reasons", detail.community_review_reasons.join(" · "));
      }
      appendDiscoveryField(body, "Observation", detail.original_explanation);
      appendDiscoveryField(body, "Episode", [
        detail.episode?.episode_number ? `Episode ${detail.episode.episode_number}` : "",
        detail.episode?.publication_date || "",
      ].filter(Boolean).join(" · "));
      appendDiscoveryField(body, "Speaker", detail.speaker);
      appendDiscoveryField(body, "Source locator", detail.source_locator);
      appendDiscoveryField(body, "Evidence classification", detail.evidence_classification?.replaceAll("_", " "));
      if (detail.editorial_preview || publicBeta) appendDiscoveryField(body, "Verification status", detail.verification_status?.label);
      (detail.interpretive_qualifications || []).forEach((note, index) => appendDiscoveryField(body, index ? "Additional qualification" : "Interpretive qualification", note));
      (detail.competing_interpretations || []).forEach((note, index) => appendDiscoveryField(body, index ? "Additional interpretation" : "Competing interpretation", note));
      (detail.scripture_relationships || []).forEach((relationship, index) => appendDiscoveryField(body, index ? "Additional Scripture relationship" : "Scripture relationship", [relationship.reference, relationship.relationship_type?.replaceAll("_", " ") || "related context", relationship.association_status, relationship.review_label].filter(Boolean).join(" · ")));
      (detail.comparative_literature || []).forEach((source, index) => appendDiscoveryField(body, index ? "Additional comparative literature" : "Comparative literature", `${source.work}: ${source.relationship}`));
      (detail.verification_status?.open_tasks || []).forEach((task) => {
        appendDiscoveryField(body, `Open verification task${task.queue_id ? ` · ${task.queue_id}` : ""}`, task.task || String(task));
      });
      if (Array.isArray(detail.draft_research_trails) && detail.draft_research_trails.length) {
        const trails = document.createElement("details");
        const summary = document.createElement("summary");
        summary.textContent = "Draft research trail context";
        trails.append(summary);
        detail.draft_research_trails.forEach((trail) => {
          const note = document.createElement("p");
          note.textContent = [trail.title, `Step ${trail.step_order}`, trail.linking_rationale, ...(trail.caveats || [])].filter(Boolean).join(" · ");
          trails.append(note);
        });
        body.append(trails);
      }
      const source = document.createElement("a");
      source.href = detail.official_source_url;
      source.target = "_blank";
      source.rel = "noopener noreferrer";
      source.textContent = "Open official episode ↗";
      body.append(source);
      if (detail.episode?.transcript_url) {
        const transcript = document.createElement("a");
        transcript.href = detail.episode.transcript_url;
        transcript.target = "_blank";
        transcript.rel = "noopener noreferrer";
        transcript.textContent = "Open official transcript ↗";
        body.append(transcript);
      }
      return body;
    }

    async function openNakedBibleDetail(observationId, discoveryRelationship = null, detailSource = "") {
      const normalized = String(observationId || "").trim();
      if (!normalized) return;
      sequence += 1;
      const requestSequence = sequence;
      controller?.abort();
      controller = new AbortController();
      renderLoading(host, "Loading episode research…");
      try {
        const previewRequested = detailSource === "editorial_preview"
          && window.BHFRuntimeConfig?.editorialPreviewEnabled === true;
        const endpoint = previewRequested
          ? `/api/research/naked-bible/editorial-preview/observations/${encodeURIComponent(normalized)}`
          : `/api/research/naked-bible/observations/${encodeURIComponent(normalized)}`;
        const detail = await requestJson(endpoint, controller.signal);
        if (requestSequence !== sequence) return;
        commit(nakedBibleDetailBody(detail, discoveryRelationship));
      } catch (error) {
        if (error?.name !== "AbortError" && requestSequence === sequence) {
          if (discoveryRelationship) renderDiscoveryFailure(error?.message || "This episode observation could not be loaded.", discoveryRelationship);
          else renderError(host, error?.message || "This episode observation could not be loaded.");
        }
      }
    }

    async function renderNakedBiblePassagePreview(selection, requestSequence, signal) {
      if (window.BHFRuntimeConfig?.editorialPreviewEnabled !== true) {
        renderError(host, "Local editorial preview is not enabled in this environment.");
        return;
      }
      if (!selection?.book || !selection?.chapter) {
        renderError(host, "Open a Bible passage to view linked Naked Bible drafts.");
        return;
      }
      const query = new URLSearchParams({book: selection.book, chapter: String(selection.chapter)});
      if (selection.startVerse) query.set("verse_start", String(selection.startVerse));
      if (selection.endVerse) query.set("verse_end", String(selection.endVerse));
      const selectedVerses = [...new Set((selection.selectedVerses || []).map(Number)
        .filter((verse) => Number.isInteger(verse) && verse > 0))].sort((left, right) => left - right);
      if (selectedVerses.length) query.set("selected_verses", selectedVerses.join(","));
      const payload = await requestJson(
        `/api/research/naked-bible/editorial-preview/passages?${query}`,
        signal,
      );
      if (requestSequence !== sequence || signal.aborted || activeResourceId !== "naked_bible_preview") return;
      const observations = Array.isArray(payload.observations) ? payload.observations : [];
      const body = resourceBody(
        `Naked Bible Podcast drafts linked to ${selection.reference || "this passage"}`,
        "Local editorial preview · unpublished observations are not publication eligible",
      );
      const status = document.createElement("p");
      status.className = "companion-summary-meta";
      status.setAttribute("role", "status");
      status.textContent = `${observations.length} matching draft observation${observations.length === 1 ? "" : "s"} returned for ${selection.reference || "this passage"}.`;
      body.append(status);

      const groups = new Map();
      observations.forEach((observation) => {
        const subject = String(observation.research_domain || "").trim() || "Research domain not recorded";
        if (!groups.has(subject)) groups.set(subject, []);
        groups.get(subject).push(observation);
      });
      [...groups.entries()].sort(([left], [right]) => left.localeCompare(right)).forEach(([subject, records]) => {
        const section = document.createElement("section");
        section.className = "companion-naked-bible-subject";
        const heading = document.createElement("h4");
        heading.textContent = subject;
        const list = document.createElement("ul");
        records.forEach((observation) => {
          const item = document.createElement("li");
          const button = document.createElement("button");
          button.type = "button";
          button.className = "companion-discovery-entry";
          button.dataset.companionResource = "naked_bible";
          button.dataset.companionResourceLabel = "Naked Bible Podcast observation";
          button.dataset.companionDetailId = observation.id;
          button.dataset.companionDetailSource = "editorial_preview";
          const copy = document.createElement("span");
          copy.className = "companion-discovery-copy";
          const title = document.createElement("strong");
          title.textContent = observation.preview_title || observation.id;
          const meta = document.createElement("p");
          meta.className = "companion-summary-meta";
          const episode = observation.episode?.episode_number;
          const anchorLabels = (observation.applicable_passage_anchors || [])
            .map((anchor) => `${anchor.reference} · ${String(anchor.relationship || "related").replaceAll("_", " ")}`);
          meta.textContent = [
            "Draft",
            `Episode ${episode ?? "special"}`,
            observation.speaker,
            observation.source_locator,
            ...anchorLabels,
          ].filter(Boolean).join(" · ");
          const summary = document.createElement("p");
          summary.textContent = observation.preview_summary || observation.original_explanation || "Draft research observation.";
          copy.append(title, meta, summary);
          const qualifications = (observation.interpretive_qualifications || []).slice(0, 2);
          if (qualifications.length) {
            const qualification = document.createElement("p");
            qualification.className = "companion-discovery-uncertainty";
            qualification.textContent = `Qualification: ${qualifications.join(" ")}`;
            copy.append(qualification);
          }
          button.append(copy);
          button.setAttribute("aria-label", `Open draft observation from episode ${episode ?? "special"}: ${title.textContent}`);
          item.append(button);
          list.append(item);
        });
        section.append(heading, list);
        body.append(section);
      });
      commit(body);
    }

    function renderCanonicalDetail(detail, discoveryRelationship = null) {
      const body = resourceBody(detail.title || detail.name || detail.id, detail.summary || "Canonical knowledge detail");
      body.dataset.canonicalObjectId = String(detail.id || "");
      appendDiscoveryRelationship(body, discoveryRelationship);
      if (discoveryRelationship) appendFullRecordHeading(body);
      const detailReviewStatus = String(detail.review_status || "").toLowerCase();
      const detailReviewLabel = ["approved", "reviewed"].includes(detailReviewStatus)
        ? "Reviewed CKL scholarship"
        : detailReviewStatus === "in_review"
          ? "CKL scholarship · in review"
          : detailReviewStatus === "unreviewed"
            ? "CKL scholarship · unreviewed"
            : detail.review_status ? `CKL scholarship · ${humanizeMetadata(detailReviewStatus)}` : "";
      if (detailReviewLabel) {
        const review = document.createElement("p");
        review.className = "companion-summary-meta companion-summary-review-state";
        review.textContent = detailReviewLabel;
        body.append(review);
      }
      if (
        detail.content_status === "draft"
        && detail.review_status === "in_review"
        && detail.human_review_required === true
      ) {
        const notice = document.createElement("p");
        notice.className = "companion-summary-meta companion-summary-governance";
        notice.textContent = "Draft evidence — awaiting human review";
        body.append(notice);
      }
      const sections = [
        ["Historical context", detail.historical_context],
        ["Canonical context", detail.canonical_context || detail.canonical_role],
        ["Literary context", detail.literary_context],
        ["Covenantal significance", detail.covenantal_significance],
      ];
      sections.filter(([, value]) => value).slice(0, 3).forEach(([label, value]) => {
        const section = document.createElement("section");
        const heading = document.createElement("h4");
        heading.textContent = label;
        const text = document.createElement("p");
        text.textContent = value;
        section.append(heading, text);
        body.append(section);
      });
      const references = (detail.scripture_references || []).slice(0, 6)
        .map((item) => typeof item === "string" ? item : item.reference)
        .filter(Boolean);
      if (references.length) appendGroup(body, "Scripture", references.map((reference) => ({title: reference})));
      appendCanonicalSources(body, detail);
      appendCanonicalEvidence(body, detail);
      appendCanonicalClaims(body, detail);
      if (nativeBackView) {
        const back = actionButton("← Back to results", "");
        delete back.dataset.openLegacyResource;
        back.dataset.nativeResourceBack = "";
        body.append(back);
      }
      body.append(actionButton("Open Canonical Knowledge →", "canonical"));
      commit(body);
    }

    function appendCanonicalSources(body, detail) {
      const hasSourceDetails = Array.isArray(detail?.sources);
      const sources = Array.isArray(detail?.sources)
        ? detail.sources.filter((source) => source && typeof source === "object" && !Array.isArray(source))
        : [];
      const evidenceItems = Array.isArray(detail?.evidence_items)
        ? detail.evidence_items.filter((item) => item && typeof item === "object" && !Array.isArray(item))
        : [];
      const evidenceById = new Map(evidenceItems.map((item) => [String(item.id || "").trim(), item]));
      const section = sources.length ? document.createElement("details") : document.createElement("section");
      section.className = "companion-canonical-sources companion-canonical-disclosure";
      section.dataset.canonicalSourcesFor = String(detail?.id || "");

      if (sources.length) {
        const summary = document.createElement("summary");
        summary.textContent = `Sources and attribution · ${sources.length} record${sources.length === 1 ? "" : "s"}`;
        const note = document.createElement("p");
        note.className = "companion-canonical-source-note";
        note.textContent = "Source records are listed for this object. Open evidence items below to see their recorded source links.";
        section.append(summary, note);
      } else {
        const heading = document.createElement("h4");
        heading.textContent = "Sources and attribution";
        const empty = document.createElement("p");
        empty.className = "companion-canonical-empty";
        empty.textContent = hasSourceDetails
          ? "No source records are recorded for this object."
          : "Source details are unavailable for this object.";
        section.append(heading, empty);
      }

      if (sources.length) {
        const list = document.createElement("div");
        list.className = "companion-canonical-source-list";
        sources.forEach((source) => {
          const sourceId = String(source.id || "").trim();
          const sourceDetail = document.createElement("details");
          sourceDetail.className = "companion-canonical-source companion-canonical-disclosure";
          if (sourceId) sourceDetail.dataset.sourceId = sourceId;
          const sourceSummary = document.createElement("summary");
          sourceSummary.textContent = String(source.title || sourceId || "Source record");
          sourceDetail.append(sourceSummary);

          const content = document.createElement("div");
          content.className = "companion-canonical-source-content";
          appendCanonicalField(content, "Author", source.author);
          appendCanonicalField(content, "Publisher", source.publisher);
          appendCanonicalField(content, "Year", source.year);
          appendCanonicalField(content, "Locator", source.locator);
          appendCanonicalField(content, "Source type", source.source_type);
          appendCanonicalField(content, "Source ID", sourceId);
          appendCanonicalUrl(content, source.url);
          appendCanonicalField(content, "Notes", source.notes);

          const supportedIds = Array.isArray(source.supports)
            ? source.supports.map((value) => String(value || "").trim()).filter(Boolean)
            : [];
          if (supportedIds.length) {
            const supports = document.createElement("section");
            supports.className = "companion-canonical-source-supports";
            const heading = document.createElement("h5");
            heading.textContent = "Recorded support links";
            const links = document.createElement("ul");
            supportedIds.forEach((supportedId) => {
              const item = evidenceById.get(supportedId);
              const entry = document.createElement("li");
              entry.textContent = item
                ? `${String(item.title || item.id || supportedId)} · ${supportedId}`
                : supportedId;
              links.append(entry);
            });
            supports.append(heading, links);
            content.append(supports);
          }

          sourceDetail.append(content);
          list.append(sourceDetail);
        });
        section.append(list);
      }

      body.append(section);
    }

    function appendCanonicalEvidence(body, detail) {
      const evidenceItems = Array.isArray(detail?.evidence_items)
        ? detail.evidence_items.filter((item) => item && typeof item === "object" && !Array.isArray(item))
        : [];
      if (!evidenceItems.length) return;

      const sources = Array.isArray(detail?.sources)
        ? detail.sources.filter((source) => source && typeof source === "object" && !Array.isArray(source))
        : [];
      const sourceById = new Map(sources.map((source) => [String(source.id || "").trim(), source]));
      const section = document.createElement("details");
      section.className = "companion-canonical-evidence companion-canonical-disclosure";
      section.dataset.canonicalEvidenceFor = String(detail?.id || "");
      const summary = document.createElement("summary");
      summary.textContent = `Evidence items and recorded source links · ${evidenceItems.length}`;
      section.append(summary);

      const list = document.createElement("div");
      list.className = "companion-canonical-evidence-list";
      evidenceItems.forEach((evidence) => {
        const evidenceId = String(evidence.id || "").trim();
        const item = document.createElement("details");
        item.className = "companion-canonical-evidence-item companion-canonical-disclosure";
        if (evidenceId) item.dataset.evidenceId = evidenceId;
        const itemSummary = document.createElement("summary");
        itemSummary.textContent = String(evidence.title || evidenceId || "Evidence record");
        item.append(itemSummary);

        const content = document.createElement("div");
        content.className = "companion-canonical-evidence-content";
        appendCanonicalField(content, "Description", evidence.description);
        appendCanonicalField(content, "Evidence type", evidence.evidence_type);
        appendCanonicalField(content, "Certainty", evidence.certainty);
        appendCanonicalField(content, "Dispute status", evidence.dispute_status);

        const explanationFields = [
          ["What the text or source describes", evidence.primary_observation],
          ["What a scholar proposes", evidence.scholarly_interpretation],
          ["Why it matters here", evidence.passage_relevance],
          ["Why this claim is made", evidence.rationale],
          [evidence.confidence ? `Confidence: ${evidence.confidence}` : "Why this confidence level", evidence.confidence_rationale],
        ].filter(([, value]) => typeof value === "string" && value.trim());
        if (explanationFields.length) {
          const explanation = document.createElement("section");
          explanation.className = "companion-canonical-evidence-explanation";
          const heading = document.createElement("h5");
          heading.textContent = "Understanding this observation";
          explanation.append(heading);
          explanationFields.forEach(([label, value]) => appendCanonicalField(explanation, label, value));
          content.append(explanation);
        }

        const sourceIds = Array.isArray(evidence.source_ids)
          ? evidence.source_ids.map((value) => String(value || "").trim()).filter(Boolean)
          : [];
        const sourceLinks = document.createElement("section");
        sourceLinks.className = "companion-canonical-evidence-sources";
        const sourceHeading = document.createElement("h5");
        sourceHeading.textContent = "Recorded source links for this item";
        sourceLinks.append(sourceHeading);
        if (sourceIds.length) {
          const sourceList = document.createElement("ul");
          sourceIds.forEach((sourceId) => {
            const source = sourceById.get(sourceId);
            const entry = document.createElement("li");
            entry.textContent = source
              ? `${String(source.title || source.id || sourceId)} · ${sourceId}`
              : sourceId;
            sourceList.append(entry);
          });
          sourceLinks.append(sourceList);
        } else {
          const empty = document.createElement("p");
          empty.textContent = "No source links are recorded for this evidence item.";
          sourceLinks.append(empty);
        }
        content.append(sourceLinks);

        const claimIds = Array.isArray(evidence.claim_ids)
          ? evidence.claim_ids.map((value) => String(value || "").trim()).filter(Boolean)
          : [];
        if (claimIds.length) {
          const claims = document.createElement("section");
          claims.className = "companion-canonical-evidence-claims";
          const claimHeading = document.createElement("h5");
          claimHeading.textContent = "Recorded claim links";
          const claimList = document.createElement("ul");
          claimIds.forEach((claimId) => {
            const entry = document.createElement("li");
            entry.textContent = claimId;
            claimList.append(entry);
          });
          claims.append(claimHeading, claimList);
          content.append(claims);
        }

        item.append(content);
        list.append(item);
      });
      section.append(list);
      body.append(section);
    }

    function appendCanonicalClaims(body, detail) {
      const claims = Array.isArray(detail?.claims)
        ? detail.claims.filter((claim) => claim && typeof claim === "object" && !Array.isArray(claim))
        : [];
      if (!claims.length) return;
      const sources = Array.isArray(detail?.sources)
        ? detail.sources.filter((source) => source && typeof source === "object" && !Array.isArray(source))
        : [];
      const sourceById = new Map(sources.map((source) => [String(source.id || "").trim(), source]));
      const section = document.createElement("details");
      section.className = "companion-canonical-claims";
      const sectionSummary = document.createElement("summary");
      sectionSummary.textContent = `Claim explanations · ${claims.length}`;
      section.append(sectionSummary);

      const list = document.createElement("div");
      list.className = "companion-canonical-claim-list";
      claims.forEach((claim) => {
        const claimId = String(claim.id || "").trim();
        const claimText = String(claim.claim || claim.title || "Recorded claim").trim();
        const item = document.createElement("details");
        item.className = "companion-canonical-claim companion-canonical-disclosure";
        if (claimId) item.dataset.claimId = claimId;
        const summary = document.createElement("summary");
        summary.textContent = conciseCanonicalText(claimText);
        item.append(summary);

        const content = document.createElement("div");
        content.className = "companion-canonical-claim-content";
        appendCanonicalField(content, "Claim", claimText);
        const explanation = document.createElement("section");
        explanation.className = "companion-canonical-claim-explanation";
        const explanationHeading = document.createElement("h5");
        explanationHeading.textContent = "Understanding this observation";
        explanation.append(explanationHeading);
        appendCanonicalField(explanation, "Why this claim is made", claim.rationale);
        appendCanonicalField(explanation, "Why it matters here", claim.passage_relevance);
        appendCanonicalField(
          explanation,
          claim.confidence ? `Confidence: ${claim.confidence}` : "Why this confidence level",
          claim.confidence_rationale,
        );
        appendCanonicalField(explanation, "What remains uncertain", claim.uncertainty);
        if (explanation.children.length > 1) content.append(explanation);
        appendCanonicalField(content, "Certainty", canonicalReaderLabel(claim.certainty));
        appendCanonicalField(content, "Scholarly disagreement", canonicalReaderLabel(claim.dispute_status));

        const references = Array.isArray(claim.scripture_references) ? claim.scripture_references : [];
        const referenceTexts = references.map((reference) => typeof reference === "string"
          ? reference
          : String(reference?.reference || "").trim()).filter(Boolean);
        if (referenceTexts.length) {
          const support = document.createElement("section");
          support.className = "companion-canonical-claim-support";
          const supportHeading = document.createElement("h5");
          supportHeading.textContent = "Supporting Scripture passages";
          support.append(supportHeading);
          referenceTexts.forEach((reference) => appendCanonicalField(support, "Passage", reference));
          content.append(support);
        }

        const sourceIds = Array.isArray(claim.source_ids)
          ? claim.source_ids.map((value) => String(value || "").trim()).filter(Boolean)
          : [];
        if (sourceIds.length) {
          const cited = document.createElement("section");
          cited.className = "companion-canonical-claim-sources";
          const citedHeading = document.createElement("h5");
          citedHeading.textContent = "Cited sources";
          cited.append(citedHeading);
          sourceIds.forEach((sourceId) => {
            const source = sourceById.get(sourceId);
            appendCanonicalField(cited, "Source", source?.title || "Source details are not available for this record.");
          });
          content.append(cited);
        }

        item.append(content);
        list.append(item);
      });
      section.append(list);
      body.append(section);
    }

    function conciseCanonicalText(value, maxLength = 180) {
      const text = String(value || "").trim();
      if (!text) return "";
      const end = text.search(/[.!?](?=\s|$)/);
      const sentence = end >= 0 ? text.slice(0, end + 1).trim() : text;
      if (sentence.length <= maxLength) return sentence;
      const limit = maxLength - 1;
      const boundary = sentence.slice(0, limit).lastIndexOf(" ");
      const stop = boundary >= Math.floor(limit * 0.6) ? boundary : limit;
      return `${sentence.slice(0, stop).trimEnd()}…`;
    }

    function canonicalReaderLabel(value) {
      const text = String(value || "").trim().replace(/[_-]+/g, " ");
      return text ? text[0].toUpperCase() + text.slice(1) : "";
    }

    function appendCanonicalField(container, label, value) {
      if (
        value === null
        || value === undefined
        || typeof value === "object"
        || String(value).trim() === ""
      ) return;
      const field = document.createElement("p");
      field.className = "companion-canonical-field";
      const name = document.createElement("strong");
      name.textContent = `${label}: `;
      const text = document.createElement("span");
      text.textContent = String(value);
      field.append(name, text);
      container.append(field);
    }

    function appendCanonicalUrl(container, value) {
      const url = typeof value === "string" ? value.trim() : "";
      if (!url) return;
      const field = document.createElement("p");
      field.className = "companion-canonical-field";
      const name = document.createElement("strong");
      name.textContent = "URL: ";
      if (/^https?:\/\//i.test(url)) {
        const link = document.createElement("a");
        link.href = url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = url;
        field.append(name, link);
      } else {
        const text = document.createElement("span");
        text.textContent = url;
        field.append(name, text);
      }
      container.append(field);
    }

    function renderArchaeologyDetail(detail, discoveryRelationship = null) {
      const evidence = detail?.evidence_details && typeof detail.evidence_details === "object"
        ? detail.evidence_details
        : {};
      const body = resourceBody(
        detail.name || detail.title || detail.id,
        detail.why_it_matters || evidence.biblical_relevance || "Curated archaeological evidence",
      );
      appendDiscoveryRelationship(body, discoveryRelationship);
      if (discoveryRelationship) appendFullRecordHeading(body);
      const metadata = [detail.item_type, evidence.date_display || detail.period, detail.confidence]
        .filter(Boolean)
        .join(" · ");
      if (metadata) {
        const label = document.createElement("p");
        label.className = "companion-summary-meta";
        label.textContent = metadata;
        body.append(label);
      }
      appendDetailSections(body, [
        ["What you’re looking at", evidence.description],
        ["Physical evidence", evidence.physical_description],
        ["Evidence summary", evidence.evidence_summary],
        ["Discovery", evidence.discovery_context],
        ["Dating basis", evidence.dating_basis],
        ["Current location", evidence.current_location],
        ["Recorded biblical relevance", evidence.biblical_relevance || detail.why_it_matters],
        ["Scholarly context", evidence.scholarly_context],
        ["Dispute status", formatArchaeologyStatus(evidence.dispute_status)],
        ["Archaeological caution", evidence.interpretive_caution || detail.bhf_caution],
      ]);
      const passages = (detail.scripture_links || [])
        .map(formatArchaeologyPassage)
        .filter(Boolean);
      if (passages.length) appendGroup(body, "Related Scripture", passages.map((title) => ({title})));
      else {
        const none = document.createElement("p");
        none.className = "companion-detail-status";
        none.textContent = "No Scripture relationship is recorded for this record.";
        body.append(none);
      }
      appendArchaeologySource(body, detail.source);
      appendArchaeologyExternalSources(body, evidence.external_references);
      if (nativeBackView) {
        const back = actionButton("← Back to evidence", "");
        delete back.dataset.openLegacyResource;
        back.dataset.nativeResourceBack = "";
        body.append(back);
      }
      body.append(actionButton("Browse Archaeology & Ancient History →", "archaeology"));
      commit(body);
    }

    function appendDetailSections(body, sections) {
      sections.filter(([, value]) => value).forEach(([label, value]) => {
        const section = document.createElement("section");
        const heading = document.createElement("h4");
        const text = document.createElement("p");
        heading.textContent = label;
        text.textContent = value;
        section.append(heading, text);
        body.append(section);
      });
    }

    function appendDiscoveryRelationship(body, relationship, options = {}) {
      if (!relationship || typeof relationship !== "object") return;
      const section = document.createElement("section");
      section.className = "companion-discovery-relationship";
      section.setAttribute("aria-labelledby", "companion-discovery-relationship-heading");
      const heading = document.createElement("h3");
      heading.id = "companion-discovery-relationship-heading";
      heading.tabIndex = -1;
      heading.dataset.discoveryRelationshipFocus = "";
      heading.textContent = `Why this appears for ${relationship.passageReference || "your passage"}`;
      section.append(heading);

      const scope = relationshipScopeDescription(relationship);
      appendDiscoveryField(section, "Recorded Scripture relationship", [
        scope,
        relationship.anchorReference,
        relationship.relationship ? relationshipLabel(relationship.relationship) : "",
      ].filter(Boolean).join(" · "));
      if (relationship.textualObservation) {
        appendDiscoveryField(section, "Textual observation", relationship.textualObservation);
      }
      if (relationship.summary && relationship.summary !== relationship.textualObservation) {
        appendDiscoveryField(section, "What the record describes", relationship.summary);
      }
      appendDiscoveryField(section, "Why it matters here", relationship.why);
      if (relationship.selectionScopeNote) {
        appendDiscoveryField(section, "Selection scope", relationship.selectionScopeNote);
      }
      appendDiscoveryField(section, "Evidence classification", relationship.evidenceLabel || "Research observation");
      const confidence = relationship.confidence || relationship.certainty || relationship.interpretationState;
      if (confidence) appendDiscoveryField(section, "Evidence note", relationshipLabel(confidence));
      appendDiscoveryField(section, "Interpretive limit", relationship.uncertainty);
      const sources = Array.isArray(relationship.sources) ? relationship.sources.filter(Boolean) : [];
      appendDiscoveryField(section, "Supporting sources", sources.length
        ? sources.join(" · ")
        : relationship.sourceResolutionStatus === "unavailable"
          ? "The curated relationship’s CKL source records could not be resolved."
          : relationship.sourceResolutionStatus === "not_recorded"
            ? "No supporting CKL sources are recorded for this curated relationship."
        : options.sourceUnavailable
          ? "The full research record could not be loaded, so its additional source details are unavailable."
          : "Full source details are available in the research record below.");

      if (!options.sourceUnavailable) {
        const general = document.createElement("button");
        general.type = "button";
        general.className = "secondary companion-discovery-general-link";
        general.dataset.discoveryGeneralRecord = "";
        general.textContent = "Open the full research record";
        section.append(general);
      }
      body.append(section);
    }

    function renderDiscoveryFailure(message, relationship) {
      const body = document.createElement("div");
      body.className = "companion-detail-body";
      const heading = document.createElement("h3");
      heading.textContent = "Research record unavailable";
      const alert = document.createElement("p");
      alert.className = "companion-availability-error";
      alert.setAttribute("role", "alert");
      alert.textContent = String(message || "The full research record could not be loaded.");
      body.append(heading, alert);
      appendDiscoveryRelationship(body, relationship, {sourceUnavailable: true});
      commit(body);
    }

    function appendDiscoveryField(parent, label, value) {
      if (!value) return;
      const field = document.createElement("section");
      const heading = document.createElement("h4");
      heading.textContent = label;
      const content = document.createElement("p");
      content.textContent = String(value);
      field.append(heading, content);
      parent.append(field);
    }

    function appendFullRecordHeading(body) {
      const heading = document.createElement("h3");
      heading.className = "companion-general-record-heading";
      heading.tabIndex = -1;
      heading.dataset.discoveryGeneralRecordHeading = "";
      heading.textContent = "Full research record";
      body.append(heading);
    }

    function relationshipScopeDescription(relationship) {
      return ({
        verse_specific: "Verse-specific relationship",
        partial_chapter: "Partial-chapter relationship",
        full_chapter: "Full-chapter relationship",
        broader_range: "Wider chapter range",
      })[String(relationship.relationshipScope || "").toLowerCase()] || "Recorded relationship";
    }

    function relationshipLabel(value) {
      const labels = {
        direct: "Direct textual relationship",
        direct_textual_relationship: "Direct textual relationship",
        historical_context: "Historical context",
        historical_setting: "Historical setting",
        cultural_context: "Cultural context",
        comparative_context: "Comparative context",
        possible_association: "Possible association",
        disputed_association: "Disputed association",
        interpretive_association: "Interpretive connection",
        comparative: "Comparison",
        related_context: "Related context",
        textual_observation: "Textual observation",
        textually_explicit: "Text explicitly records this",
        well_supported: "Well supported",
        disputed: "Interpretation is disputed",
        fact: "Reported fact",
        interpretation: "Interpretation",
        high: "High confidence",
        medium: "Medium confidence",
        low: "Low confidence",
      };
      const normalized = String(value || "").toLowerCase().replaceAll("-", "_").replaceAll(" ", "_");
      return labels[normalized] || String(value || "").replaceAll("_", " ").replaceAll("-", " ");
    }

    function formatArchaeologyPassage(link) {
      if (typeof link === "string") return link;
      if (!link || !link.book || !link.chapter) return "";
      const start = Number(link.verse_start || 0);
      const end = Number(link.verse_end || start);
      const verses = start ? `:${start}${end > start ? `–${end}` : ""}` : "";
      return `${link.book} ${link.chapter}${verses}`;
    }

    function formatArchaeologyStatus(value) {
      const text = String(value || "").trim();
      if (!text) return "";
      return text.replaceAll("_", " ").replace(/^./, (letter) => letter.toUpperCase());
    }

    function appendArchaeologySource(body, source) {
      const section = document.createElement("section");
      const heading = document.createElement("h4");
      heading.textContent = "Evidence source";
      section.append(heading);
      if (source?.url && /^https?:\/\//i.test(source.url)) {
        const link = document.createElement("a");
        link.href = source.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = source.label || "View source ↗";
        section.append(link);
      } else if (source?.label || source?.id) {
        const text = document.createElement("p");
        text.textContent = source.label || source.id;
        section.append(text);
      } else {
        const text = document.createElement("p");
        text.textContent = "No source record is recorded for this archaeology item.";
        section.append(text);
      }
      if (!source?.url) {
        const note = document.createElement("p");
        note.className = "companion-summary-meta";
        note.textContent = "No external source URL is recorded for this record.";
        section.append(note);
      }
      if (source?.license) {
        const license = document.createElement("p");
        license.className = "companion-summary-meta";
        license.textContent = source.license;
        section.append(license);
      }
      body.append(section);
    }

    function appendArchaeologyExternalSources(body, value) {
      const references = Array.isArray(value)
        ? value.filter((entry) => entry && typeof entry === "object" && /^https?:\/\//i.test(String(entry.url || "")))
        : [];
      if (!references.length) return;
      const section = document.createElement("section");
      const heading = document.createElement("h4");
      heading.textContent = "External evidence sources";
      section.append(heading);
      references.forEach((entry) => {
        const line = document.createElement("p");
        const link = document.createElement("a");
        link.href = entry.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = entry.label || entry.url;
        line.append(link);
        const details = [entry.license, entry.record_id].filter(Boolean).join(" · ");
        if (details) {
          const meta = document.createElement("span");
          meta.className = "companion-summary-meta";
          meta.textContent = ` · ${details}`;
          line.append(meta);
        }
        section.append(line);
      });
      body.append(section);
    }

    function saveNativeBackView(focusSelector, focusTarget = null) {
      if (nativeBackView) return;
      const fragment = document.createDocumentFragment();
      while (host.firstChild) fragment.append(host.firstChild);
      nativeBackView = fragment;
      nativeBackFocusSelector = focusSelector;
      nativeBackFocusTarget = focusTarget || document.activeElement?.closest?.(focusSelector) || null;
    }

    function restoreNativeBackView() {
      if (!nativeBackView) return;
      sequence += 1;
      controller?.abort();
      host.replaceChildren(nativeBackView);
      host.setAttribute("aria-busy", "false");
      nativeBackView = null;
      (nativeBackFocusTarget || host.querySelector(nativeBackFocusSelector))?.focus({preventScroll: true});
      nativeBackFocusSelector = "";
      nativeBackFocusTarget = null;
    }

    function commit(content) {
      host.replaceChildren(content);
      host.setAttribute("aria-busy", "false");
      const relationshipFocus = host.querySelector("[data-discovery-relationship-focus]");
      if (relationshipFocus) {
        window.requestAnimationFrame?.(() => {
          if (!relationshipFocus.isConnected) return;
          relationshipFocus.focus?.({preventScroll: true});
          relationshipFocus.scrollIntoView?.({block: "start"});
        });
      }
    }

    return Object.freeze({
      open,
      close,
      showLegacy,
      getNarrativeTrail,
      getNarrativeView,
      getResearchState: () => researchLibrarySession?.getState?.() || null,
      getContextTopicId: () => activeContextTopicId,
      refreshContextView: (behavior = {}) => {
        if (activeResourceId === "narrative_explorer" && narrativeView.kind === "understand_passage") {
          renderUnderstandPassageView(behavior);
          return true;
        }
        if (activeResourceId === "understand_passage") {
          const selection = options.getSelection?.() || {};
          const record = matchingContextRecord(selection);
          if (record?.context) {
            renderUnderstandPassage(record.context, selection, activeContextTopicId, {
              onTopicChange: setDirectContextTopic,
              onBrowseResearch: () => options.openResource?.("browse_research", {
                label: "Research library",
              }),
              onReturnToPassage: () => options.returnToPassage?.(),
              standalone: true,
            });
            return true;
          }
          const current = options.getContextRecord?.() || {};
          if (current.status === "error") {
            renderContextUnavailable(host, current.error, window.navigator?.onLine === false, selection);
          }
          return true;
        }
        return false;
      },
      restoreNarrativeTrail,
      openCanonicalDetail,
      openArchaeologyDetail,
      archaeologyRelationshipLabel,
      cancelPendingRouteHandoff,
      isManagedReaderSelection,
      handleReaderSelectionChange,
    });
  }

  async function requestJson(url, signal) {
    if (window.BHFApi?.requestJson) {
      return window.BHFApi.requestJson(url, {signal, headers: {Accept: "application/json"}}, "Resource could not be loaded.");
    }
    let resolvedUrl = url;
    if (window.BHFBackendRouting?.resolveUrl) {
      resolvedUrl = window.BHFBackendRouting.resolveUrl(
        url,
        window.BHFRuntimeConfig || {},
      );
    } else if (String(window.BHFRuntimeConfig?.backendMode || "same-origin") === "remote") {
      throw new Error("BHF backend is not configured for this deployment.");
    }
    const response = await fetch(resolvedUrl, {signal, headers: {Accept: "application/json"}});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
    return data;
  }

  function performanceNow() {
    return window.performance?.now?.() ?? Date.now();
  }

  function countNodes(element) {
    if (typeof element?.querySelectorAll === "function") return element.querySelectorAll("*").length + 1;
    return 1 + Array.from(element?.children || []).reduce((total, child) => total + countNodes(child), 0);
  }

  function dispatchNarrativeMetric(detail) {
    if (typeof document?.dispatchEvent !== "function" || typeof CustomEvent !== "function") return;
    document.dispatchEvent(new CustomEvent("bhf:narrative-explorer-metrics", {detail}));
  }

  function renderLoading(host, message = "Loading resource…") {
    const status = document.createElement("p");
    status.className = "companion-detail-status";
    status.setAttribute("role", "status");
    status.textContent = message;
    host.replaceChildren(status);
    host.setAttribute("aria-busy", "true");
  }

  function renderError(host, message) {
    const status = document.createElement("div");
    status.className = "companion-detail-error";
    status.setAttribute("role", "alert");
    const title = document.createElement("h3");
    title.textContent = "Resource unavailable";
    const text = document.createElement("p");
    text.textContent = message;
    status.append(title, text);
    host.replaceChildren(status);
    host.setAttribute("aria-busy", "false");
  }

  function titleCase(value) {
    return String(value || "Resource")
      .replaceAll("_", " ")
      .replace(/\b\w/g, (letter) => letter.toUpperCase());
  }

  window.BHFResourceRouter = Object.freeze({create});
})();
