(() => {
  "use strict";

  const listFor = (parent, values, label) => {
    if (!Array.isArray(values) || !values.length) return;
    const heading = document.createElement("h4");
    heading.textContent = label;
    parent.append(heading);
    const list = document.createElement("ul");
    values.forEach((value) => {
      const item = document.createElement("li");
      if (typeof value === "string") item.textContent = value;
      else item.textContent = [value.work, value.relationship, value.title, value.linking_rationale, value.task]
        .filter(Boolean).join(" — ");
      list.append(item);
    });
    parent.append(list);
  };

  function renderObservation(observation) {
    const item = document.createElement("li");
    const details = document.createElement("details");
    details.className = "preview-card";
    const summary = document.createElement("summary");
    summary.textContent = observation.preview_title || observation.title || observation.id;
    const meta = document.createElement("p");
    meta.className = "preview-meta";
    meta.textContent = `Draft · ${observation.speaker} · Episode ${observation.episode?.episode_number ?? "special"} · ${observation.source_locator}`;
    const body = document.createElement("div");
    body.className = "preview-detail";
    const explanation = document.createElement("p");
    explanation.textContent = observation.original_explanation || "";
    const status = document.createElement("p");
    status.append(document.createTextNode(observation.verification_status?.label || "Draft · publication eligibility pending"));
    status.append(" ");
    const badge = document.createElement("span");
    badge.className = "preview-pill";
    badge.textContent = observation.evidence_classification?.replaceAll("_", " ") || "Research draft";
    status.append(badge);
    body.append(meta, explanation, status);

    if (observation.scripture_relationships?.length) {
      listFor(body, observation.scripture_relationships.map((relation) => `${relation.reference} · ${relation.relationship_type.replaceAll("_", " ")}`), "Scripture relationships");
    }
    listFor(body, observation.interpretive_qualifications, "Interpretive qualifications");
    listFor(body, observation.competing_interpretations, "Competing interpretations");
    listFor(body, observation.comparative_literature, "Comparative literature");
    listFor(body, observation.verification_status?.open_tasks, "Open verification tasks");

    const links = document.createElement("p");
    links.className = "preview-links";
    [[observation.official_source_url, "Official episode"], [observation.episode?.transcript_url, "Official transcript"]]
      .filter(([url]) => url)
      .forEach(([url, label]) => {
        const anchor = document.createElement("a");
        anchor.href = url;
        anchor.target = "_blank";
        anchor.rel = "noopener noreferrer";
        anchor.textContent = label;
        links.append(anchor);
      });
    if (links.childNodes.length) body.append(links);

    if (Array.isArray(observation.draft_research_trails) && observation.draft_research_trails.length) {
      const trailDetails = document.createElement("details");
      const trailSummary = document.createElement("summary");
      trailSummary.textContent = "Draft research trail context";
      trailDetails.append(trailSummary);
      observation.draft_research_trails.forEach((trail) => {
        const entry = document.createElement("p");
        entry.textContent = [trail.title, `step ${trail.step_order}`, trail.linking_rationale, ...(trail.caveats || [])]
          .filter(Boolean).join(" · ");
        trailDetails.append(entry);
      });
      body.append(trailDetails);
    }
    details.append(summary, body);
    item.append(details);
    return item;
  }

  document.querySelectorAll("[data-preview-collection]").forEach(async (section) => {
    const id = section.dataset.previewCollection;
    const list = section.querySelector(".preview-list");
    try {
      const response = await fetch(`/api/research/naked-bible/editorial-preview/collections/${encodeURIComponent(id)}`, {
        headers: {Accept: "application/json"},
        cache: "no-store",
        credentials: "same-origin",
      });
      if (!response.ok) throw new Error("Preview collection unavailable");
      const payload = await response.json();
      const observations = Array.isArray(payload.observations) ? payload.observations : [];
      list.replaceChildren(...observations.map(renderObservation));
      if (!observations.length) {
        const empty = document.createElement("li");
        empty.textContent = "No draft observations in this collection.";
        list.append(empty);
      }
    } catch (_error) {
      const unavailable = document.createElement("li");
      unavailable.textContent = "This local draft collection could not be loaded.";
      list.replaceChildren(unavailable);
    }
  });
})();
