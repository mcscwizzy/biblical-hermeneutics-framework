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
    let trailsAvailable = Boolean(options.trailsAvailable);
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
      title.textContent = state.scope === "passage"
        ? `Research linked to ${selection.reference || state.reference || "this passage"}`
        : state.scope === "trails" ? "Research Trails" : "Research library";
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
          browseButton("Community Review", () => updateState({scope: "community_review", collection: "community_review", cursor: "", previousCursors: []})),
          browseButton("Archaeology collection", () => options.onOpenCollection?.("archaeology")),
          browseButton("Biblical Geography", () => options.onOpenCollection?.("maps")),
          browseButton("Tyndale Study Notes", () => options.onOpenCollection?.("commentary")),
          browseButton("Naked Bible episode catalogue", () => options.onOpenExternal?.("/research/naked-bible")),
        );
        if (trailsAvailable || state.scope === "trails") {
          const trailPreview = options.editorialPreviewEnabled === true;
          browse.append(
            browseButton(
              trailPreview ? "Research Trails · local preview" : "Research Trails",
              () => updateState({
                scope: "trails",
                preview: trailPreview,
                subject: "",
                source: "",
                evidence_classification: "",
                collection: "",
                cursor: "",
                previousCursors: [],
              }),
            ),
          );
        }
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
      const trailScope = state.scope === "trails";
      const query = inputField(trailScope ? "Search research trails" : "Search research", "search", state.query || "");
      query.input.autocomplete = "off";
      query.input.setAttribute("aria-label", trailScope
        ? "Search trail titles, descriptions, and recorded metadata"
        : "Search titles, explanations, references, and sources");
      form.append(query.label);
      const reference = inputField("Scripture reference", "text", state.reference || "");
      reference.input.placeholder = trailScope ? "e.g. Psalm 82:1–8" : "e.g. Psalm 82:1–8";
      reference.input.setAttribute("aria-label", trailScope
        ? "Filter trails by recorded Scripture anchors"
        : "Filter research by recorded Scripture reference");
      form.append(reference.label);
      let subjects = null;
      let sourceField = null;
      let evidenceField = null;
      if (!trailScope) {
        subjects = selectField("Subject", "subject", SUBJECTS, state.subject || "", "All subjects");
        form.append(subjects.label);
        const sourceOptions = (payload?.facets?.sources || []).map((item) => [item.id, item.label]);
        sourceField = selectField("Source", "source", sourceOptions, state.source || "", "All sources");
        form.append(sourceField.label);
        const evidenceOptions = (payload?.facets?.evidence_classifications || []).map((item) => [item.id, item.label]);
        evidenceField = selectField("Evidence classification", "evidence_classification", evidenceOptions, state.evidence_classification || "", "All classifications");
        form.append(evidenceField.label);
      }
      const submit = button(trailScope ? "Search trails" : "Search", "unified-research-submit");
      submit.type = "submit";
      form.append(submit);
      const collect = () => ({
        query: query.input.value.trim(),
        reference: reference.input.value.trim(),
        subject: subjects ? subjects.select.value : state.subject || "",
        source: sourceField ? sourceField.select.value : state.source || "",
        evidence_classification: evidenceField ? evidenceField.select.value : state.evidence_classification || "",
        cursor: "",
        previousCursors: [],
      });
      form.addEventListener("submit", (event) => {
        event.preventDefault();
        updateState(collect());
      });
      [subjects?.select, sourceField?.select, evidenceField?.select].filter(Boolean).forEach((select) => {
        select.addEventListener("change", () => updateState(collect()));
      });
      root.append(form);

      if (options.editorialPreviewEnabled === true && state.preview) {
        const disclosure = document.createElement("p");
        disclosure.className = "unified-research-preview-disclosure";
        disclosure.textContent = state.scope === "trails"
          ? "Local editorial preview: these research trails remain drafts and are not publication eligible."
          : "Local editorial preview: these Naked Bible observations remain drafts and are not publication eligible.";
        root.append(disclosure);
      } else if (state.scope === "trails") {
        const disclosure = document.createElement("p");
        disclosure.className = "unified-research-preview-disclosure";
        disclosure.textContent = "Community beta research: AI-assisted observations, not formally reviewed scholarship. Public beta research trails: AI-assisted observations, not formally reviewed scholarship. All recorded trail steps are shown with public beta or community review labels. Transcript reuse permission is not verified.";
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
      if (state.scope !== "passage" && state.scope !== "trails") {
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
        catalogueNote.textContent = "Naked Bible episode catalogue entries do not imply a research observation; passage research includes separately reviewed, publication-eligible observations and clearly labeled AI-assisted community beta research from the public beta and community review collections (not formally reviewed scholarship). Catalogue-only episodes have no public research observations.";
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
      const trailScope = state.scope === "trails";
      setBusy(true, trailScope ? "Loading research trails…" : "Loading research from available sources…");
      try {
        const params = new URLSearchParams(trailScope ? {limit: "50"} : {scope: state.scope, limit: "20"});
        if (trailScope) {
          if (state.query) params.set("q", state.query);
          if (state.reference) params.set("reference", state.reference);
        } else {
          for (const key of ["book", "chapter", "verse_start", "verse_end", "reference", "query", "subject", "source", "evidence_classification", "collection", "cursor"]) {
            const value = key === "query" ? state.query : state[key];
            if (value !== undefined && value !== null && String(value) !== "") params.set(key === "query" ? "q" : key, String(value));
          }
          if (Array.isArray(state.selected_verses) && state.selected_verses.length) params.set("selected_verses", state.selected_verses.join(","));
        }
        if (state.preview && options.editorialPreviewEnabled === true) params.set("preview", "true");
        const response = await fetch(`${trailScope ? "/api/research/trails" : "/api/research/library"}?${params}`, {
          headers: {Accept: "application/json"},
          cache: "no-store",
          credentials: "same-origin",
          signal: controller.signal,
        });
        if (!response.ok) throw new Error(response.status === 404 ? "This research collection is unavailable." : "Research could not be loaded.");
        const nextPayload = await response.json();
        if (sequence !== requestSequence || controller.signal.aborted || disposed) return;
        payload = nextPayload;
        if (trailScope) {
          trailsAvailable = nextPayload.available === true;
          renderTrailPayload();
        } else {
          if (payload?.research_trails && typeof payload.research_trails.available === "boolean") {
            trailsAvailable = payload.research_trails.available;
          }
          renderPayload();
        }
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

    function renderTrailPayload() {
      renderShell();
      const status = root.querySelector("[data-research-status]");
      const results = root.querySelector("[data-research-results]");
      const trails = Array.isArray(payload?.trails) ? payload.trails : [];
      const total = Number(payload?.total || trails.length || 0);
      if (status) {
        status.className = "unified-research-status completeness-complete";
        status.removeAttribute("role");
        status.textContent = trails.length
          ? `${total} matching research trail${total === 1 ? "" : "s"}${payload?.has_more ? ` · showing first ${trails.length}` : ""}.`
          : "No research trails matched these filters. Public research trails appear only when eligible trail records exist.";
      }
      root.querySelector("[data-research-source-status]")?.replaceChildren();
      if (results) {
        if (!trails.length) {
          const empty = document.createElement("li");
          empty.className = "unified-research-empty";
          empty.textContent = "No research trails are available here.";
          results.replaceChildren(empty);
        } else {
          results.replaceChildren(...trails.map(renderTrailRecord));
        }
      }
      root.querySelector("[data-research-pagination]")?.replaceChildren();
    }

    function renderTrailRecord(trail) {
      const item = document.createElement("li");
      item.className = "unified-research-record unified-research-trail-record";
      const article = document.createElement("article");
      const title = document.createElement("h4");
      title.textContent = trail.title || trail.trail_id || "Research trail";
      article.append(title);
      const meta = document.createElement("p");
      meta.className = "unified-research-meta";
      const status = trail.review_status || trail.status || "draft";
      const publicBeta = ["public_beta", "community_beta"].includes(trail.status) || ["public_beta", "community_beta"].includes(trail.publication_status);
      const communityBetaTrail = trail.status === "community_beta" || trail.publication_status === "community_beta";
      meta.textContent = [
        publicBeta ? `${communityBetaTrail ? "Community beta" : "Public beta"} · AI-assisted · not formally reviewed scholarship` : status === "draft" ? "Draft" : status,
        trail.draft_only ? "Local editorial preview · not publication eligible" : "",
        trail.connection_type ? trail.connection_type.replaceAll("_", " ") : "",
      ].filter(Boolean).join(" · ");
      article.append(meta);
      if (trail.description) {
        const description = document.createElement("p");
        description.textContent = trail.description;
        article.append(description);
      }
      const references = Array.isArray(trail.scripture_references) ? trail.scripture_references : [];
      if (references.length) {
        const refs = document.createElement("p");
        refs.className = "unified-research-references";
        refs.textContent = references.join("; ");
        article.append(refs);
      }
      const counts = document.createElement("p");
      counts.className = "unified-research-trail-steps-count";
      const available = Number(trail.available_step_count ?? trail.step_count ?? 0);
      const totalSteps = Number(trail.step_count ?? available);
      counts.textContent = `${available} of ${totalSteps} ordered step${totalSteps === 1 ? "" : "s"} available${trail.unavailable_step_count ? ` · ${trail.unavailable_step_count} unavailable` : ""}`;
      article.append(counts);
      if (trail.draft_only) {
        const draft = document.createElement("p");
        draft.className = "unified-research-draft";
        draft.textContent = "Local draft · not publication eligible";
        article.append(draft);
      } else if (publicBeta) {
        const beta = document.createElement("p");
        beta.className = "unified-research-draft";
        beta.textContent = trail.beta_disclosure || "Community beta research trail: all recorded steps are shown with review labels. AI-assisted research and not formally reviewed scholarship.";
        article.append(beta);
      }
      const action = button("Open research trail", "unified-research-detail");
      action.addEventListener("click", () => options.onOpenTrail?.(trail, {preview: state.preview}));
      article.append(action);
      item.append(article);
      return item;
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

    function associationStatusLabel(reference) {
      const label = String(reference?.review_label || "").trim();
      if (label) return label;
      const status = String(reference?.association_status || "").trim().toLowerCase();
      if (status === "confirmed") return "Confirmed in transcript (automated check) · not formally reviewed";
      if (status === "proposed") return "Proposed or interpretive association · not formally reviewed";
      if (status === "disputed") return "Disputed association · not found in transcript · not formally reviewed";
      return "";
    }

    function reviewStateLabel(record) {
      const review = String(record.review_status || "").toLowerCase().replaceAll("_", " ");
      if (record.source_id === "canonical_knowledge_library") {
        if (["approved", "reviewed"].includes(review)) return "Reviewed CKL scholarship";
        if (review === "in review") return "CKL scholarship · in review";
        if (review === "unreviewed") return "CKL scholarship · unreviewed";
        return review ? `CKL scholarship · review status: ${review}` : "CKL scholarship · review status not recorded";
      }
      if (record.community_review || record.content_status === "community_review" || record.publication_status === "community_review") {
        return "AI-assisted community review · not formally reviewed scholarship";
      }
      if (record.public_beta || ["public_beta", "community_beta"].includes(record.content_status)) {
        return "AI-assisted public beta · not formally reviewed scholarship";
      }
      if (record.source_id === "naked_bible_podcast") {
        if (review === "reviewed") return "Reviewed Naked Bible research";
        return review ? `Naked Bible research · ${review}` : "";
      }
      return "";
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
      meta.textContent = [reviewStateLabel(record), record.source_label, ...sourceAttribution, record.evidence_classification?.replaceAll("_", " "), ...record.subject_labels].filter(Boolean).join(" · ");
      article.append(meta);
      if (record.summary) {
        const summary = document.createElement("p");
        summary.textContent = record.summary;
        article.append(summary);
      }
      const qualifications = Array.isArray(record.qualifications) ? record.qualifications : [];
      if (qualifications.length) {
        const note = document.createElement("p");
        note.className = "unified-research-qualifications";
        note.textContent = `Interpretive qualifications: ${qualifications.join(" ")}`;
        article.append(note);
      }
      const metadata = record.source_metadata || {};
      const competing = Array.isArray(metadata.competing_interpretations) ? metadata.competing_interpretations : [];
      if (competing.length) {
        const note = document.createElement("p");
        note.className = "unified-research-qualifications";
        note.textContent = `Competing interpretations: ${competing.join(" ")}`;
        article.append(note);
      }
      const literature = Array.isArray(metadata.comparative_literature) ? metadata.comparative_literature : [];
      if (literature.length) {
        const note = document.createElement("p");
        note.className = "unified-research-qualifications";
        note.textContent = `Comparative literature: ${literature.map((source) => [source?.work, source?.relationship].filter(Boolean).join(" — ")).filter(Boolean).join("; ")}`;
        article.append(note);
      }
      if (record.references?.length) {
        const references = document.createElement("p");
        references.className = "unified-research-references";
        references.textContent = record.references.map((entry) => [
          entry.reference,
          entry.relationship ? entry.relationship.replaceAll("_", " ") : "",
          associationStatusLabel(entry),
        ].filter(Boolean).join(" · ")).join("; ");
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
      } else if (record.community_review || record.content_status === "community_review" || record.public_beta || record.content_status === "public_beta") {
        const beta = document.createElement("p");
        beta.className = "unified-research-draft";
        const label = record.community_review || record.content_status === "community_review" ? "Community review research" : "Public beta research";
        beta.textContent = `${label} · AI-assisted · not formally reviewed scholarship. ${record.beta_disclosure || "Transcript reuse permission is not verified."}`;
        if (record.placeholder) article.append(Object.assign(document.createElement("p"), {className: "unified-research-draft", textContent: "Placeholder record: archived content cannot responsibly be exposed pending editorial review."}));
        article.append(beta);
      }
      const sourceLink = (record.sources || []).find((source) => source?.url);
      if (sourceLink) {
        const link = document.createElement("a");
        link.href = sourceLink.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = "Open official source ↗";
        article.append(link);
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
    const scope = ["passage", "all", "trails", "general_research", "hermeneutical_principles", "community_review"].includes(value.scope)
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
