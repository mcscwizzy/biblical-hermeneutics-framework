/* Ordered, read-only reader for existing consolidated research trails. */
(function (root) {
  "use strict";

  function normalizeState(value = {}) {
    if (!value || typeof value !== "object") return null;
    const trailId = String(value.trailId || "").trim().slice(0, 160);
    if (!trailId) return null;
    const originSelection = normalizeSelection(value.originSelection);
    const originReader = normalizeReader(value.originReader);
    const result = {
      trailId,
      stepOrder: positiveInteger(value.stepOrder) || 1,
      preview: value.preview === true,
      connectedPassage: String(value.connectedPassage || "").trim().slice(0, 160),
    };
    if (originSelection) result.originSelection = originSelection;
    if (originReader) result.originReader = originReader;
    if (value.originMode === "explore") result.originMode = "explore";
    if (value.returnResearchState && typeof value.returnResearchState === "object") {
      result.returnResearchState = cloneState(value.returnResearchState);
    }
    return result;
  }

  function normalizeSelection(value) {
    if (!value || typeof value !== "object") return null;
    const book = String(value.book || "").trim().slice(0, 80);
    const chapter = positiveInteger(value.chapter);
    if (!book || !chapter) return null;
    const selectedVerses = Array.isArray(value.selectedVerses)
      ? [...new Set(value.selectedVerses.map(positiveInteger).filter(Boolean))].slice(0, 200)
      : [];
    return {
      book,
      chapter,
      startVerse: positiveInteger(value.startVerse) || null,
      endVerse: positiveInteger(value.endVerse) || null,
      selectedVerses,
      selectedText: String(value.selectedText || "").slice(0, 2400),
      translation: String(value.translation || "").slice(0, 40),
      selectedWord: value.selectedWord && typeof value.selectedWord === "object" ? value.selectedWord : null,
      reference: String(value.reference || "").slice(0, 160),
    };
  }

  function normalizeReader(value) {
    if (!value || typeof value !== "object") return null;
    const result = {};
    const tabId = String(value.tabId || "").trim().slice(0, 100);
    const verse = positiveInteger(value.verse);
    const offset = Number(value.verseOffset);
    if (tabId) result.tabId = tabId;
    if (verse) result.verse = verse;
    if (Number.isFinite(offset)) result.verseOffset = Math.min(0.9, Math.max(0.1, offset));
    return Object.keys(result).length ? result : null;
  }

  function cloneState(value) {
    return JSON.parse(JSON.stringify(value));
  }

  function positiveInteger(value) {
    const number = Number(value || 0);
    return Number.isInteger(number) && number > 0 ? number : 0;
  }

  function create(options = {}) {
    const host = options.host;
    if (!host) return null;
    let state = normalizeState(options.state || {});
    if (!state) return null;
    let disposed = false;
    let detail = null;
    let stepPayload = null;
    let detailSequence = 0;
    let stepSequence = 0;
    let detailController = null;
    let stepController = null;

    const section = document.createElement("section");
    section.className = "research-trail-reader";
    section.setAttribute("aria-label", "Research trail");
    section.setAttribute("aria-busy", "true");
    section.dataset.trailId = state.trailId;

    const header = document.createElement("header");
    header.className = "research-trail-header";
    const title = document.createElement("h3");
    title.className = "research-trail-title";
    title.dataset.trailTitle = "";
    title.textContent = "Research trail";
    const description = document.createElement("p");
    description.className = "research-trail-description";
    description.dataset.trailDescription = "";
    const meta = document.createElement("p");
    meta.className = "research-trail-meta";
    meta.dataset.trailMeta = "";
    const disclosure = document.createElement("p");
    disclosure.className = "research-trail-disclosure";
    disclosure.textContent = "A research trail is a research pathway, not a prescribed theological conclusion. Step order does not create a biblical relationship.";
    const headerActions = document.createElement("div");
    headerActions.className = "research-trail-actions";
    headerActions.dataset.trailActions = "";
    header.append(title, description, meta, disclosure, headerActions);

    const status = document.createElement("p");
    status.className = "research-trail-status";
    status.dataset.trailStatus = "";
    status.setAttribute("role", "status");
    status.setAttribute("aria-live", "polite");

    const extras = document.createElement("div");
    extras.className = "research-trail-extras";
    extras.dataset.trailExtras = "";

    const overview = document.createElement("nav");
    overview.className = "research-trail-overview";
    overview.setAttribute("aria-label", "Ordered trail steps");
    const overviewTitle = document.createElement("h4");
    overviewTitle.textContent = "Ordered steps";
    const overviewList = document.createElement("ol");
    overviewList.className = "research-trail-steps";
    overviewList.dataset.trailSteps = "";
    overview.append(overviewTitle, overviewList);

    const controls = document.createElement("nav");
    controls.className = "research-trail-controls";
    controls.setAttribute("aria-label", "Trail step navigation");
    const previous = document.createElement("button");
    previous.type = "button";
    previous.className = "research-trail-previous";
    previous.dataset.trailPrevious = "";
    previous.textContent = "Previous";
    const position = document.createElement("span");
    position.className = "research-trail-position";
    position.dataset.trailPosition = "";
    position.setAttribute("aria-live", "polite");
    const next = document.createElement("button");
    next.type = "button";
    next.className = "research-trail-next";
    next.dataset.trailNext = "";
    next.textContent = "Next";
    controls.append(previous, position, next);

    const connection = document.createElement("div");
    connection.className = "research-trail-connected";
    connection.dataset.trailConnected = "";
    connection.hidden = true;

    const stepRegion = document.createElement("section");
    stepRegion.className = "research-trail-step";
    stepRegion.dataset.trailStep = "";
    stepRegion.setAttribute("aria-label", "Current trail step");

    const footer = document.createElement("div");
    footer.className = "research-trail-footer-actions";
    footer.dataset.trailFooter = "";

    section.append(header, status, extras, overview, controls, connection, stepRegion, footer);
    host.replaceChildren(section);

    previous.addEventListener("click", () => {
      const neighbor = stepNeighbor(-1);
      if (neighbor) void loadStep(neighbor.order, {push: true});
    });
    next.addEventListener("click", () => {
      const neighbor = stepNeighbor(1);
      if (neighbor) void loadStep(neighbor.order, {push: true});
    });

    function detailParams() {
      return state.preview ? "?preview=true" : "";
    }

    function stepNeighbor(direction) {
      if (!detail || !Array.isArray(detail.steps)) return null;
      const index = detail.steps.findIndex((item) => Number(item.order) === Number(state.stepOrder));
      if (index < 0) return null;
      return detail.steps[index + direction] || null;
    }

    function emitState(behavior = {}) {
      options.onStateChange?.(cloneState(state), {push: behavior.push === true});
    }

    async function loadDetail() {
      if (disposed) return;
      const sequence = ++detailSequence;
      detailController?.abort();
      detailController = new AbortController();
      section.setAttribute("aria-busy", "true");
      status.textContent = "Loading research trail…";
      stepRegion.replaceChildren(loadingParagraph("Loading research trail…"));
      try {
        const response = await fetch(`/api/research/trails/${encodeURIComponent(state.trailId)}${detailParams()}`, {
          headers: {Accept: "application/json"},
          cache: "no-store",
          credentials: "same-origin",
          signal: detailController.signal,
        });
        if (!response.ok) {
          throw new Error(response.status === 404 ? "This research trail is not available." : "This research trail could not be loaded.");
        }
        const payload = await response.json();
        if (sequence !== detailSequence || disposed || payload?.trail_id !== state.trailId) return;
        detail = payload;
        renderHeader();
        renderExtras();
        renderConnected();
        renderOverview();
        renderControls();
        const requested = detail.steps.find((item) => Number(item.order) === Number(state.stepOrder))
          || detail.steps.find((item) => item.step_status === "available")
          || detail.steps[0];
        if (requested && Number(requested.order) !== Number(state.stepOrder)) {
          state = normalizeState({...state, stepOrder: requested.order}) || state;
          renderOverview();
          renderControls();
        }
        if (requested) await loadStep(requested.order, {push: false});
        else {
          status.textContent = "This research trail has no ordered steps.";
          section.setAttribute("aria-busy", "false");
        }
      } catch (error) {
        if (error?.name === "AbortError" || sequence !== detailSequence || disposed) return;
        status.textContent = error?.message || "This research trail could not be loaded.";
        status.classList.add("is-error");
        status.setAttribute("role", "alert");
        stepRegion.replaceChildren();
        section.setAttribute("aria-busy", "false");
      }
    }

    async function loadStep(order, {push = false} = {}) {
      if (disposed || !detail) return;
      const requested = detail.steps.find((item) => Number(item.order) === Number(order));
      if (!requested) return;
      const normalizedOrder = Number(requested.order);
      const changed = normalizedOrder !== Number(state.stepOrder);
      state = normalizeState({...state, stepOrder: normalizedOrder}) || state;
      renderOverview();
      renderControls();
      renderHeaderActions();
      renderFooter();
      if (changed && push) emitState({push: true});
      const sequence = ++stepSequence;
      stepController?.abort();
      stepController = new AbortController();
      stepRegion.setAttribute("aria-busy", "true");
      renderStepLoading(normalizedOrder);
      try {
        const response = await fetch(
          `/api/research/trails/${encodeURIComponent(state.trailId)}/steps/${encodeURIComponent(normalizedOrder)}${detailParams()}`,
          {
            headers: {Accept: "application/json"},
            cache: "no-store",
            credentials: "same-origin",
            signal: stepController.signal,
          },
        );
        if (!response.ok) {
          throw new Error(response.status === 404 ? "This trail step is not available." : "This trail step could not be loaded.");
        }
        const payload = await response.json();
        if (
          sequence !== stepSequence
          || disposed
          || payload?.trail_id !== state.trailId
          || Number(payload?.step?.order) !== Number(state.stepOrder)
        ) return;
        stepPayload = payload;
        renderStep();
        section.setAttribute("aria-busy", "false");
      } catch (error) {
        if (error?.name === "AbortError" || sequence !== stepSequence || disposed) return;
        stepRegion.setAttribute("aria-busy", "false");
        stepRegion.replaceChildren(errorParagraph(error?.message || "This trail step could not be loaded."));
      }
    }

    function renderHeader() {
      title.textContent = detail?.title || state.trailId;
      description.textContent = detail?.description || "";
      description.hidden = !detail?.description;
      const publicBeta = ["public_beta", "community_beta"].includes(detail?.status)
        || ["public_beta", "community_beta"].includes(detail?.publication_status);
      const communityBeta = detail?.status === "community_beta" || detail?.community_beta === true;
      const metaParts = [];
      if (detail?.connection_type) metaParts.push(detail.connection_type.replaceAll("_", " "));
      if (detail?.step_count) metaParts.push(`${detail.step_count} ordered step${detail.step_count === 1 ? "" : "s"}`);
      if (publicBeta && detail?.available_step_count !== undefined && detail?.available_step_count !== null) {
        metaParts.push(`${detail.available_step_count} of ${detail.step_count} available in ${communityBeta ? "community beta" : "public beta"}`);
      }
      if (detail?.status) metaParts.push(detail.status === "draft" ? "Draft · not publication eligible" : publicBeta ? `${communityBeta ? "Community beta" : "Public beta"} · AI-assisted · not formally reviewed scholarship` : detail.status);
      if (state.preview) metaParts.push("Local editorial preview");
      meta.textContent = metaParts.join(" · ");
      status.textContent = state.preview
        ? "Local editorial preview: these research trails remain drafts and are not publication eligible."
        : publicBeta
          ? detail?.beta_disclosure || `${communityBeta ? "Community beta" : "Public beta"} research trail: AI-assisted observations, not formally reviewed scholarship. A research trail is a research pathway, not a prescribed theological conclusion.`
          : "";
      status.classList.remove("is-error");
      status.removeAttribute("role");
      renderHeaderActions();
      renderFooter();
    }

    function renderExtras() {
      extras.replaceChildren();
      const caveats = Array.isArray(detail?.caveats) ? detail.caveats : [];
      if (caveats.length) {
        const block = document.createElement("details");
        block.className = "research-trail-caveats";
        const summary = document.createElement("summary");
        summary.textContent = `Interpretive caveats (${caveats.length})`;
        const list = document.createElement("ul");
        caveats.forEach((caveat) => {
          const item = document.createElement("li");
          item.textContent = String(caveat);
          list.append(item);
        });
        block.append(summary, list);
        extras.append(block);
      }
      const deferred = Array.isArray(detail?.deferred_steps) ? detail.deferred_steps : [];
      if (deferred.length) {
        const block = document.createElement("section");
        block.className = "research-trail-deferred";
        const heading = document.createElement("h5");
        heading.textContent = "Deferred steps not linked in this trail";
        const list = document.createElement("ul");
        deferred.forEach((entry) => {
          const item = document.createElement("li");
          item.textContent = [
            entry.order ? `Deferred step ${entry.order}` : "",
            entry.reference || "",
            entry.role || "",
            entry.reason || "",
            entry.placeholder ? "Placeholder · archived content cannot responsibly be exposed pending editorial review" : "",
          ].filter(Boolean).join(" — ");
          list.append(item);
        });
        block.append(heading, list);
        extras.append(block);
      }
    }

    function renderHeaderActions() {
      headerActions.replaceChildren();
      headerActions.append(returnToTrailButton());
      if (state.connectedPassage) {
        const note = document.createElement("span");
        note.className = "research-trail-connected-note";
        note.textContent = `Reader at ${state.connectedPassage}.`;
        headerActions.append(note);
      }
    }

    function renderFooter() {
      footer.replaceChildren();
      footer.append(returnToTrailButton());
      if (state.originSelection) {
        const original = button("Return to original passage", "research-trail-return-original");
        original.dataset.trailReturnOriginal = "";
        original.addEventListener("click", () => void returnToOriginalPassage());
        footer.append(original);
      }
      if (state.returnResearchState || state.originMode === "explore") {
        const research = button("Return to research trails", "research-trail-return-research");
        research.dataset.trailReturnResearch = "";
        research.addEventListener("click", () => {
          options.onReturnToResearch?.(cloneState(state));
        });
        footer.append(research);
      } else if (state.originSelection) {
        const passageResearch = button("Back to Dig Deeper", "research-trail-return-passage-research");
        passageResearch.dataset.trailReturnPassageResearch = "";
        passageResearch.addEventListener("click", () => {
          options.onReturnToPassage?.();
        });
        footer.append(passageResearch);
      }
    }

    function returnToTrailButton() {
      const element = button("Return to trail", "research-trail-return");
      element.dataset.trailReturn = "";
      element.addEventListener("click", () => returnToTrail());
      return element;
    }

    function returnToTrail() {
      const changed = Boolean(state.connectedPassage);
      state = normalizeState({...state, connectedPassage: ""}) || state;
      renderHeaderActions();
      renderConnected();
      if (changed) emitState({push: false});
      const heading = stepRegion.querySelector("[data-trail-step-heading]");
      if (heading && typeof heading.focus === "function") {
        heading.focus({preventScroll: true});
      }
      status.textContent = `Showing step ${state.stepOrder} of ${detail?.step_count || detail?.steps?.length || 1}.`;
    }

    async function returnToOriginalPassage() {
      if (!state.originSelection) return;
      try {
        const result = await options.onReturnToOriginalPassage?.(cloneState(state));
        if (result === false) {
          status.textContent = "The original passage could not be restored.";
          return;
        }
        state = normalizeState({...state, connectedPassage: ""}) || state;
        renderHeaderActions();
        renderConnected();
        emitState({push: false});
        status.textContent = `Returned to ${state.originSelection.reference || `${state.originSelection.book} ${state.originSelection.chapter}`}.`;
      } catch (_error) {
        status.textContent = "The original passage could not be restored.";
      }
    }

    function renderOverview() {
      overview.replaceChildren();
      overview.append(overviewTitle);
      const steps = Array.isArray(detail?.steps) ? detail.steps : [];
      const hadFocus = overviewList.contains(document.activeElement);
      const items = steps.map((step) => {
        const item = document.createElement("li");
        const isCurrent = Number(step.order) === Number(state.stepOrder);
        if (step.step_status === "available") {
          const choice = button(
            `${step.order}. ${step.observation_title || step.observation_id || "Research observation"}`,
            "research-trail-step-link",
          );
          choice.dataset.trailStepOrder = String(step.order);
          if (isCurrent) choice.setAttribute("aria-current", "step");
          choice.setAttribute(
            "aria-label",
            `Step ${step.order} of ${steps.length}: ${step.observation_title || step.observation_id || "Research observation"}`,
          );
          choice.addEventListener("click", () => void loadStep(step.order, {push: true}));
          item.append(choice);
        } else {
          const unavailable = document.createElement("span");
          unavailable.className = "research-trail-step-unavailable";
          unavailable.dataset.trailStepUnavailable = String(step.order);
          if (isCurrent) unavailable.setAttribute("aria-current", "step");
          unavailable.textContent = `${step.order}. Unavailable source observation (${step.observation_id || "unknown"})`;
          item.append(unavailable);
        }
        return item;
      });
      overviewList.replaceChildren(...items);
      overview.append(overviewList);
      if (hadFocus) {
        overviewList.querySelector('[aria-current="step"]')?.focus?.({preventScroll: true});
      }
    }

    function renderControls() {
      const steps = Array.isArray(detail?.steps) ? detail.steps : [];
      const index = steps.findIndex((item) => Number(item.order) === Number(state.stepOrder));
      previous.disabled = index <= 0;
      next.disabled = index < 0 || index >= steps.length - 1;
      const total = detail?.step_count || steps.length || 1;
      position.textContent = `${state.stepOrder} of ${total}`;
      position.dataset.trailPosition = position.textContent;
    }

    function renderConnected() {
      connection.replaceChildren();
      if (!state.connectedPassage) {
        connection.hidden = true;
        return;
      }
      connection.hidden = false;
      const text = document.createElement("p");
      text.textContent = `The reader opened ${state.connectedPassage}. Your place in this trail is preserved at step ${state.stepOrder}.`;
      const control = returnToTrailButton();
      connection.append(text, control);
    }

    function renderStepLoading(order) {
      const total = detail?.step_count || detail?.steps?.length || 1;
      stepRegion.replaceChildren(loadingParagraph(`Loading step ${order} of ${total}…`));
    }

    function renderStep() {
      const payload = stepPayload;
      if (!payload?.step) return;
      const step = payload.step;
      const observation = step.observation;
      const total = payload.step_count || detail?.step_count || 1;
      stepRegion.dataset.trailStepOrder = String(step.order);
      stepRegion.setAttribute("aria-busy", "false");
      stepRegion.setAttribute("aria-label", `Trail step ${step.order} of ${total}`);
      const heading = document.createElement("h4");
      heading.className = "research-trail-step-heading";
      heading.dataset.trailStepHeading = "";
      heading.tabIndex = -1;
      heading.textContent = `Step ${step.order} of ${total}`;
      const content = [heading];
      if (step.step_status !== "available" || !observation) {
        const unavailable = document.createElement("div");
        unavailable.className = "research-trail-unavailable";
        unavailable.setAttribute("role", "status");
        const unavailableHeading = document.createElement("h5");
        unavailableHeading.textContent = "This step is unavailable";
        const explanation = document.createElement("p");
        explanation.textContent = step.unavailable_reason === "source_observation_unavailable"
          ? `The original source observation ${step.observation_id || "(unknown ID)"} could not be resolved. This step remains visible so the trail does not silently drop it.`
          : `The original source observation ${step.observation_id || "(unknown ID)"} is not available in this projection. This step remains visible so the trail does not silently drop it.`;
        unavailable.append(unavailableHeading, explanation);
        if (step.linking_rationale) appendField(unavailable, "Recorded linking rationale", step.linking_rationale);
        if (step.relationship_type) appendField(unavailable, "Recorded relationship type", step.relationship_type.replaceAll("_", " "));
        content.push(unavailable);
      } else {
        const rationale = document.createElement("section");
        rationale.className = "research-trail-rationale";
        const rationaleHeading = document.createElement("h5");
        rationaleHeading.textContent = "Why this step is in the trail";
        const rationaleText = document.createElement("p");
        rationaleText.textContent = step.linking_rationale || "No linking rationale is recorded for this step.";
        rationale.append(rationaleHeading, rationaleText);
        const relationship = String(step.relationship_type || "").replaceAll("_", " ");
        if (relationship) appendField(rationale, "Recorded relationship type", relationship);
        const stepReviewLabel = step.review_label || observation.review_label || null;
        if (stepReviewLabel) appendField(rationale, "Review label", stepReviewLabel);
        if (step.placeholder || observation.placeholder) {
          appendField(rationale, "Placeholder", "This record is a placeholder because its archived content cannot responsibly be exposed pending editorial review.");
        }
        content.push(rationale);

        const scripture = document.createElement("section");
        scripture.className = "research-trail-scripture";
        const scriptureHeading = document.createElement("h5");
        scriptureHeading.textContent = "Scripture in this step";
        scripture.append(scriptureHeading);
        const relationships = Array.isArray(observation.scripture_relationships) ? observation.scripture_relationships : [];
        if (!relationships.length) {
          const none = document.createElement("p");
          none.textContent = "No Scripture relationship is recorded for this observation.";
          scripture.append(none);
        } else {
          const list = document.createElement("ul");
          relationships.forEach((relationshipEntry) => {
            const reference = String(relationshipEntry?.reference || "").trim();
            if (!reference) return;
            const item = document.createElement("li");
            const open = button(`Open ${reference}`, "research-trail-open-scripture");
            open.dataset.trailOpenScripture = reference;
            open.setAttribute("aria-label", `Open Scripture passage ${reference} in the reader`);
            open.addEventListener("click", () => void openScripture(reference));
            item.append(open);
            const relation = String(relationshipEntry?.relationship_type || "").replaceAll("_", " ");
            if (relation) {
              const meta = document.createElement("span");
              meta.className = "research-trail-relationship-type";
              meta.textContent = relation;
              item.append(" ", meta);
            }
            const associationStatus = String(relationshipEntry?.association_status || "").trim().toLowerCase();
            if (["confirmed", "proposed", "disputed"].includes(associationStatus)) {
              const statusMeta = document.createElement("span");
              statusMeta.className = "research-trail-relationship-status";
              statusMeta.textContent = relationshipEntry?.review_label || `${associationStatus} association`;
              item.append(" ", statusMeta);
            }
            list.append(item);
          });
          scripture.append(list);
        }
        content.push(scripture);

        const detailHost = document.createElement("div");
        detailHost.className = "research-trail-observation-detail";
        detailHost.dataset.trailObservationId = String(observation.id || step.observation_id || "");
        if (typeof options.renderObservationDetail === "function") {
          options.renderObservationDetail(detailHost, observation);
        } else {
          appendField(detailHost, "Observation", observation.original_explanation);
        }
        content.push(detailHost);
      }
      stepRegion.replaceChildren(...content);
    }

    async function openScripture(reference) {
      status.textContent = `Opening ${reference} in the reader…`;
      try {
        const result = await options.onOpenScripture?.(reference, cloneState(state));
        if (result && result.ok === false) {
          status.textContent = result.error || `${reference} could not be opened in the reader.`;
          return;
        }
        state = normalizeState({
          ...state,
          connectedPassage: result?.reference || reference,
        }) || state;
        renderHeaderActions();
        renderConnected();
        emitState({push: false});
        status.textContent = `Reader moved to ${state.connectedPassage}. Step ${state.stepOrder} is preserved in this trail.`;
      } catch (_error) {
        status.textContent = `${reference} could not be opened in the reader.`;
      }
    }

    function loadingParagraph(message) {
      const paragraph = document.createElement("p");
      paragraph.className = "research-trail-loading";
      paragraph.textContent = message;
      return paragraph;
    }

    function errorParagraph(message) {
      const paragraph = document.createElement("p");
      paragraph.className = "research-trail-error";
      paragraph.setAttribute("role", "alert");
      paragraph.textContent = message;
      return paragraph;
    }

    function appendField(parent, label, value) {
      if (!value) return;
      const field = document.createElement("p");
      const strong = document.createElement("strong");
      strong.textContent = `${label}: `;
      field.append(strong, document.createTextNode(String(value)));
      parent.append(field);
    }

    function button(text, className) {
      const element = document.createElement("button");
      element.type = "button";
      element.className = className;
      element.textContent = text;
      return element;
    }

    renderHeader();
    renderFooter();
    void loadDetail();

    return Object.freeze({
      getState: () => cloneState(state),
      dispose() {
        disposed = true;
        detailSequence += 1;
        stepSequence += 1;
        detailController?.abort();
        stepController?.abort();
      },
    });
  }

  root.BHFResearchTrailReader = Object.freeze({create, normalizeState});
  if (typeof module === "object" && module.exports) module.exports = Object.freeze({create, normalizeState});
})(typeof globalThis !== "undefined" ? globalThis : this);
