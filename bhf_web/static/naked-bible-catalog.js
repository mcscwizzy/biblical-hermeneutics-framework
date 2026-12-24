(() => {
  const list = document.querySelector("#episodes");
  const search = document.querySelector("#search");
  const contributor = document.querySelector("#contributor");
  const count = document.querySelector("#count");
  let episodes = [];
  const text = (tag, value) => { const node = document.createElement(tag); node.textContent = value || ""; return node; };
  const safeExternalUrl = (value) => (/^https?:\/\//i.test(String(value || "")) ? String(value) : "");
  const statusLabel = (status) => {
    if (status === "reviewed_research_available") return "Reviewed research available";
    if (status === "public_beta_research_available") return "Public beta research available · AI-assisted and not formally reviewed scholarship";
    if (status === "community_review_research_available") return "Community review research available · AI-assisted and not formally reviewed scholarship";
    if (status === "community_beta_research_available") return "Community beta research available · AI-assisted and not formally reviewed scholarship";
    return "Catalogue only · no public research observations";
  };
  const render = () => {
    const term = search.value.trim().toLocaleLowerCase();
    const person = contributor.value;
    const rows = episodes.filter((item) => (!term || `${item.title} ${item.episode_number}`.toLocaleLowerCase().includes(term))
      && (!person || [...(item.contributors || []), ...(item.speakers || [])].includes(person)));
    count.textContent = `${rows.length} of ${episodes.length} episodes`;
    list.replaceChildren(...rows.map((episode) => {
      const row = document.createElement("li");
      row.append(text("h2", `Episode ${episode.episode_number}: ${episode.title.replace(/^Naked Bible\s*\d*\s*:?\s*/i, "")}`));
      const details = [episode.duration && `Duration ${episode.duration}`, episode.publication_date,
        [...new Set([...(episode.contributors || []), ...(episode.speakers || [])])].join(", ")].filter(Boolean);
      row.append(text("p", details.join(" · ") || "Publication and contributor details not yet verified"));
      const links = document.createElement("p");
      const episodeUrl = safeExternalUrl(episode.episode_url);
      if (episodeUrl) { const a = text("a", "Official episode"); a.href = episodeUrl; a.target = "_blank"; a.rel = "noopener noreferrer"; links.append(a); }
      const transcriptUrl = safeExternalUrl(episode.transcript_url);
      if (transcriptUrl) { const a = text("a", "Official transcript"); a.href = transcriptUrl; a.target = "_blank"; a.rel = "noopener noreferrer"; links.append(" · ", a); }
      row.append(links);
      row.append(text("p", statusLabel(episode.catalogue_status)));
      return row;
    }));
  };
  Promise.resolve().then(() => fetch("/api/research/naked-bible?limit=500")).then((response) => {
    if (!response.ok) throw new Error("Catalogue unavailable");
    return response.json();
  }).then((payload) => {
    episodes = payload.episodes || [];
    const people = [...new Set(episodes.flatMap((item) => [...(item.contributors || []), ...(item.speakers || [])]))].sort();
    contributor.append(...people.map((name) => { const option = document.createElement("option"); option.value = name; option.textContent = name; return option; }));
    render();
  }).catch(() => { count.textContent = "The episode catalogue could not be loaded."; });
  search.addEventListener("input", render);
  contributor.addEventListener("change", render);
  const returnLink = document.getElementById("return-scripture");
  if (returnLink) {
    returnLink.addEventListener("click", (event) => {
      if (history.length > 1) {
        event.preventDefault();
        history.back();
      }
    });
  }
})();
