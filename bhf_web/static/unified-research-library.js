/* Search and browse the existing research adapters through one Study Companion view. */
(function (root) {
  "use strict";

  const SUBJECTS = [
    ["biblical_narrative", "Biblical Narrative"],
    ["archaeology_ancient_history", "Archaeology & Ancient History"],
    ["biblical_geography", "Biblical Geography"],
    ["divine_council_cosmic_geography", "Divine Council & Cosmic Geography"],
    ["themes_biblical_connections", "Themes & Biblical Connections"],
    ["people_events_relationships", "People, Events & Relationships"],
    ["language_text", "Language & Text"],
  ];

  function create(options = {}) {
    const host = options.host;
    if (!host) return null;
    let state = normalizeState(options.state, options.selection);
    let selection = options.selection || {};
    let requestSequence = 0;
    let controller = null;
    let payload = null;
    let disposed = false;

    const root = document.createElement("section");
    root.className = "unified-research-library";
    root.setAttribute("aria-label", "Unified research library");
    host.replaceChildren(root);

    function renderShell() {
      root.replaceChildren();
      const heading = document.createElement("header");
      heading.className = "unified-research-header";
      const title = document.createElement("h3");
      title.textContent = state.scope === "passage" ? `Research linked to ${selection.reference || state.reference || "this passage"}` : "Research library";
      heading.append(title);
      if (state.scope === "passage") {
        const back = button(`Return to ${selection.reference || "passage"}`, "unified-research-return");
        back.addEventListener("click", () => options.onReturnToPassage?.());
        heading.append(back);
      }
      root.append(heading);

      if (state.scope !== "passage") {
        const browse = document.createElement("nav");
        browse.className = "unified-research-collections";
        browse.setAttribute("aria-label", "Research collections");
        browse.append(
          browseButton("All research", () => updateState({scope: "all", collection: "", cursor: "", previousCursors: []})),
          browseButton("Archaeology collection", () => options.onOpenCollection?.("archaeology")),
          browseButton("Biblical Geography", () => options.onOpenCollection?.("maps")),
          browseButton("Tyndale Study Notes", () => options.onOpenCollection?.("commentary")),
          browseButton("Naked Bible episode catalogue", () => options.onOpenExternal?.("/research/naked-bible")),
        );
        if (options.editorialPreviewEnabled === true) {
          browse.append(
            browseButton("General Research · local preview", () => updateState({scope: "general_research", collection: "general_research", preview: true, cursor: "", previousCursors: []})),
            browseButton("Hermeneutical Principles · local preview", () => updateState({scope: "hermeneutical_principles", collection: "hermeneutical_principles", preview: true, cursor: "", previousCursors: []})),
          );
        }
        root.append(browse);
      }

      const form = document.createElement("form");
      form.className = "unified-research-filters";
      const query = inputField("Search research", "search", state.query || "");
      query.input.autocomplete = "off";
      query.input.setAttribute("aria-label", "Search titles, explanations, references, and sources");
      form.append(query.label);
      const reference = inputField("Scripture reference", "text", state.reference || "");
      reference.input.placeholder = "e.g. Psalm 82:1–8";
      form.append(reference.label);
      const subjects = selectField("Subject", "subject", SUBJECTS, state.subject || "", "All subjects");
      form.append(subjects.label);
      const sourceOptions = (payload?.facets?.sources || []).map((item) => [item.id, item.label]);
      const sources = selectField("Source", "source", sourceOptions, state.source || "", "All sources");
      form.append(sources.label);
      const evidenceOptions = (payload?.facets?.evidence_classifications || []).map((item) => [item.id, item.label]);
      const evidence = selectField("Evidence classification", "evidence_classification", evidenceOptions, state.evidence_classification || "", "All classifications");
      form.append(evidence.label);
      const submit = button("Search", "unified-research-submit");
      submit.type = "submit";
      form.append(submit);
      form.addEventListener("submit", (event) => {
        event.preventDefault();
        updateState({
          query: query.input.value.trim(),
          reference: reference.input.value.trim(),
          subject: subjects.select.value,
          source: sources.select.value,
          evidence_classification: evidence.select.value,
          cursor: "",
          previousCursors: [],
        });
      });
      [subjects.select, sources.select, evidence.select].forEach((select) => {
        select.addEventListener("change", () => {
          updateState({
            query: query.input.value.trim(),
            reference: reference.input.value.trim(),
            subject: subjects.select.value,
            source: sources.select.value,
            evidence_classification: evidence.select.value,
            cursor: "",
            previousCursors: [],
          });
        });
      });
      root.append(form);

      if (options.editorialPreviewEnabled === true && state.preview) {
        const disclosure = document.createElement("p");
        disclosure.className = "unified-research-preview-disclosure";
        disclosure.textContent = "Local editorial preview: these Naked Bible observations remain drafts and are not publication eligible.";
        root.append(disclosure);
      }
      const status = document.createElement("p");
      status.className = "unified-research-status";
      status.dataset.researchStatus = "";
      status.setAttribute("role", "status");
      status.setAttribute("aria-live", "polite");
      root.append(status);
      const sourcesStatus = document.createElement("div");
      sourcesStatus.className = "unified-research-source-status";
      sourcesStatus.dataset.researchSourceStatus = "";
      root.append(sourcesStatus);
      const results = document.createElement("ol");
      results.className = "unified-research-results";
      results.dataset.researchResults = "";
      root.append(results);
      const pagination = document.createElement("nav");
      pagination.className = "unified-research-pagination";
      pagination.setAttribute("aria-label", "Research result pages");
      pagination.dataset.researchPagination = "";
      root.append(pagination);
      const collectionLinks = document.createElement("div");
      collectionLinks.className = "unified-research-footer-links";
      if (state.scope !== "passage") {
        collectionLinks.append(
          browseButton("Open the Naked Bible Podcast episode catalogue", () => options.onOpenExternal?.("/research/naked-bible")),
          browseButton("Open Archaeology collection", () => options.onOpenCollection?.("archaeology")),
          browseButton("Open Biblical Geography", () => options.onOpenCollection?.("maps")),
          browseButton("Open Tyndale Study Notes", () => options.onOpenCollection?.("commentary")),
        );
      }
      root.append(collectionLinks);
      if (state.scope !== "passage") {
        const catalogueNote = document.createElement("p");
        catalogueNote.className = "unified-research-catalogue-note";
        catalogueNote.textContent = "Naked Bible episode catalogue entries do not imply a research observation; passage research includes only separately reviewed, publication-eligible observations.";
        root.append(catalogueNote);
      }
    }

    function updateState(changes, {push = true} = {}) {
      state = normalizeState({...state, ...changes}, selection);
      renderShell();
      options.onStateChange?.(cloneState(state), {push});
      void load();
    }

    function setState(next, {push = false} = {}) {
      state = normalizeState(next, selection);
      renderShell();
      options.onStateChange?.(cloneState(state), {push});
      void load();
    }

    function setSelection(nextSelection) {
      selection = nextSelection || {};
      if (state.scope !== "passage") return;
      state = normalizeState({...state, ...selectionToState(selection), cursor: "", previousCursors: []}, selection);
      renderShell();
      options.onStateChange?.(cloneState(state), {push: true});
      void load();
    }

    async function load() {
      if (disposed) return;
      const sequence = ++requestSequence;
      controller?.abort();
      controller = new AbortController();
      renderShell();
      setBusy(true, "Loading research from available sources…");
      try {
        const params = new URLSearchParams({scope: state.scope, limit: "20"});
        for (const key of ["book", "chapter", "verse_start", "verse_end", "reference", "query", "subject", "source", "evidence_classification", "collection", "cursor"]) {
          const value = key === "query" ? state.query : state[key];
          if (value !== undefined && value !== null && String(value) !== "") params.set(key === "query" ? "q" : key, String(value));
        }
        if (Array.isArray(state.selected_verses) && state.selected_verses.length) params.set("selected_verses", state.selected_verses.join(","));
        if (state.preview && options.editorialPreviewEnabled === true) params.set("preview", "true");
        const response = await fetch(`/api/research/library?${params}`, {
          headers: {Accept: "application/json"},
          cache: "no-store",
          credentials: "same-origin",
          signal: controller.signal,
        });
        if (!response.ok) throw new Error(response.status === 404 ? "This research collection is unavailable." : "Research could not be loaded.");
        const nextPayload = await response.json();
        if (sequence !== requestSequence || controller.signal.aborted || disposed) return;
        payload = nextPayload;
        renderPayload();
      } catch (error) {
        if (error?.name === "AbortError" || sequence !== requestSequence || disposed) return;
        const status = root.querySelector("[data-research-status]");
        if (status) {
          status.className = "unified-research-status is-error";
          status.setAttribute("role", "alert");
          status.textContent = error?.message || "Research could not be loaded.";
        }
        root.querySelector("[data-research-results]")?.replaceChildren();
      } finally {
        if (sequence === requestSequence && !disposed) setBusy(false);
      }
    }

    function renderPayload() {
      renderShell();
      const status = root.querySelector("[data-research-status]");
      const results = root.querySelector("[data-research-results]");
      const page = payload?.pagination || {};
      const known = Number(payload?.known_matching_records || 0);
      if (status) {
        status.className = `unified-research-status completeness-${payload?.completeness || "unknown"}`;
        status.removeAttribute("role");
        if (payload?.completeness === "complete") {
          status.textContent = `${payload.total_matching_records} matching research record${payload.total_matching_records === 1 ? "" : "s"}.`;
        } else {
          status.textContent = `${known} matching record${known === 1 ? "" : "s"} returned from available sources; a complete total could not be established.`;
        }
      }
      renderSourceStatus(payload?.sources || []);
      if (results) {
        const records = Array.isArray(payload?.results) ? payload.results : [];
        if (!records.length) {
          const empty = document.createElement("li");
          empty.className = "unified-research-empty";
          empty.textContent = "No records matched these filters. Missing results do not establish that no relevant historical or scholarly material exists.";
          results.replaceChildren(empty);
        } else {
          results.replaceChildren(...records.map(renderRecord));
        }
      }
      renderPagination(page);
    }

    function renderSourceStatus(sources) {
      const target = root.querySelector("[data-research-source-status]");
      if (!target) return;
      const warnings = sources.filter((source) => ["partial", "failed", "unavailable"].includes(source.status));
      target.replaceChildren();
      if (!warnings.length) return;
      const heading = document.createElement("h4");
      heading.textContent = "Source coverage";
      target.append(heading);
      const list = document.createElement("ul");
      warnings.forEach((source) => {
        const item = document.createElement("li");
        const state = source.status === "partial"
          ? "partial results; more records may exist"
          : source.status === "failed"
            ? "request failed; matching records may be missing"
            : "unavailable";
        item.textContent = `${source.label}: ${state}${source.reason ? ` (${source.reason})` : ""}`;
        list.append(item);
      });
      target.append(list);
    }

    function renderRecord(record) {
      const item = document.createElement("li");
      item.className = "unified-research-record";
      const article = document.createElement("article");
      const title = document.createElement("h4");
      title.textContent = record.title || "Research observation";
      article.append(title);
      const meta = document.createElement("p");
      meta.className = "unified-research-meta";
      const sourceAttribution = (record.sources || []).map((source) => [source.author, source.title, source.locator].filter(Boolean).join(" · "));
      meta.textContent = [record.source_label, ...sourceAttribution, record.evidence_classification?.replaceAll("_", " "), ...record.subject_labels].filter(Boolean).join(" · ");
      article.append(meta);
      if (record.summary) {
        const summary = document.createElement("p");
        summary.textContent = record.summary;
        article.append(summary);
      }
      if (record.references?.length) {
        const references = document.createElement("p");
        references.className = "unified-research-references";
        references.textContent = record.references.map((entry) => `${entry.reference}${entry.relationship ? ` · ${entry.relationship.replaceAll("_", " ")}` : ""}`).join("; ");
        article.append(references);
      } else if (record.relationship_basis === "no supported passage anchor recorded") {
        const general = document.createElement("p");
        general.className = "unified-research-general-scope";
        general.textContent = "General research · no supported passage anchor recorded";
        article.append(general);
      }
      if (record.draft_only) {
        const draft = document.createElement("p");
        draft.className = "unified-research-draft";
        draft.textContent = "Local draft · not publication eligible";
        article.append(draft);
      }
      const action = button("Open complete research detail", "unified-research-detail");
      action.addEventListener("click", () => options.onOpenDetail?.(record));
      article.append(action);
      item.append(article);
      return item;
    }

    function renderPagination(page) {
      const target = root.querySelector("[data-research-pagination]");
      if (!target) return;
      target.replaceChildren();
      if (state.previousCursors.length) {
        const previous = button("Previous", "unified-research-previous");
        previous.addEventListener("click", () => {
          const stack = [...state.previousCursors];
          const cursor = stack.pop() || "";
          updateState({cursor, previousCursors: stack});
        });
        target.append(previous);
      }
      const pageText = document.createElement("span");
      pageText.textContent = `Showing ${page.returned_count || 0} of ${payload?.completeness === "complete" ? payload.total_matching_records : `${payload?.known_matching_records || 0} known`} records`;
      target.append(pageText);
      if (page.has_more && page.next_cursor) {
        const next = button("Next", "unified-research-next");
        next.addEventListener("click", () => {
          updateState({cursor: page.next_cursor, previousCursors: [...state.previousCursors, state.cursor || ""]});
        });
        target.append(next);
      }
    }

    function setBusy(busy, message = "") {
      root.setAttribute("aria-busy", String(Boolean(busy)));
      if (busy) {
        const status = root.querySelector("[data-research-status]");
        const results = root.querySelector("[data-research-results]");
        if (status) status.textContent = message;
        if (results) results.replaceChildren();
      }
    }

    renderShell();
    void load();
    return Object.freeze({
      setState,
      setSelection,
      getState: () => cloneState(state),
      dispose() {
        disposed = true;
        requestSequence += 1;
        controller?.abort();
      },
    });
  }

  function normalizeState(value = {}, selection = {}) {
    const scope = ["passage", "all", "general_research", "hermeneutical_principles"].includes(value.scope)
      ? value.scope : "all";
    const result = {
      scope,
      book: String(value.book || selection.book || ""),
      chapter: Number(value.chapter || selection.chapter || 0) || null,
      verse_start: Number(value.verse_start || selection.startVerse || 0) || null,
      verse_end: Number(value.verse_end || selection.endVerse || 0) || null,
      selected_verses: Array.isArray(value.selected_verses)
        ? [...new Set(value.selected_verses.map(Number).filter((verse) => Number.isInteger(verse) && verse > 0))].sort((a, b) => a - b).slice(0, 200)
        : Array.isArray(selection.selectedVerses) ? [...new Set(selection.selectedVerses.map(Number).filter((verse) => Number.isInteger(verse) && verse > 0))].sort((a, b) => a - b).slice(0, 200) : [],
      reference: String(value.reference || (scope === "passage" ? selection.reference || "" : "")),
      query: String(value.query || "").slice(0, 200),
      subject: String(value.subject || ""),
      source: String(value.source || ""),
      evidence_classification: String(value.evidence_classification || ""),
      collection: String(value.collection || ""),
      preview: value.preview === true,
      cursor: String(value.cursor || "").slice(0, 200),
      previousCursors: Array.isArray(value.previousCursors) ? value.previousCursors.map((cursor) => String(cursor || "").slice(0, 200)).slice(-100) : [],
    };
    if (scope !== "passage") {
      result.book = "";
      result.chapter = null;
      result.verse_start = null;
      result.verse_end = null;
      result.selected_verses = [];
      result.reference = String(value.reference || "");
    }
    return result;
  }

  function selectionToState(selection) {
    return {
      book: selection?.book || "",
      chapter: selection?.chapter || null,
      verse_start: selection?.startVerse || null,
      verse_end: selection?.endVerse || null,
      selected_verses: selection?.selectedVerses || [],
      reference: selection?.reference || "",
    };
  }

  function cloneState(value) {
    return JSON.parse(JSON.stringify(value));
  }

  function inputField(labelText, type, value) {
    const label = document.createElement("label");
    label.className = "unified-research-field";
    const text = document.createElement("span");
    text.textContent = labelText;
    const input = document.createElement("input");
    input.type = type;
    input.value = value;
    label.append(text, input);
    return {label, input};
  }

  function selectField(labelText, name, entries, value, allLabel) {
    const label = document.createElement("label");
    label.className = "unified-research-field";
    const text = document.createElement("span");
    text.textContent = labelText;
    const select = document.createElement("select");
    select.name = name;
    const all = document.createElement("option");
    all.value = "";
    all.textContent = allLabel;
    select.append(all);
    const seen = new Set();
    entries.forEach(([id, labelText]) => {
      if (!id || seen.has(id)) return;
      seen.add(id);
      const option = document.createElement("option");
      option.value = id;
      option.textContent = labelText;
      select.append(option);
    });
    select.value = value;
    label.append(text, select);
    return {label, select};
  }

  function button(text, className) {
    const element = document.createElement("button");
    element.type = "button";
    element.className = className;
    element.textContent = text;
    return element;
  }

  function browseButton(text, onClick) {
    const element = button(text, "unified-research-collection-link");
    element.addEventListener("click", onClick);
    return element;
  }

  root.BHFUnifiedResearchLibrary = Object.freeze({create, normalizeState});
  if (typeof module === "object" && module.exports) module.exports = Object.freeze({create, normalizeState});
})(typeof globalThis !== "undefined" ? globalThis : this);
