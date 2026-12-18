(() => {
  const $ = (selector) => document.querySelector(selector);
  const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[character]));
  const isSafeUrl = (value) => /^https?:\/\//i.test(String(value || ""));
  const request = async (url) => {
    if (window.BHFApi?.requestJson) {
      return window.BHFApi.requestJson(
        url,
        {headers: {Accept: "application/json"}},
        "Could not load archaeology.",
      );
    }
    throw new Error("BHF backend is not configured for this deployment.");
  };
  const render = (results, totalCount) => {
    const container = $("[data-archaeology-results]");
    if (!container) return;
    if (!results.length) {
      container.innerHTML = Number(totalCount) === 0
        ? '<p class="empty" role="status">No reviewed archaeology records are available in the local database.</p>'
        : '<p class="empty" role="status">No reviewed archaeology records match these filters.</p>';
      return;
    }
    container.innerHTML = results.map((item) => {
      const media = item.primary_media || {};
      const image = media.thumbnail_url || media.image_url;
      return `<button class="archaeology-card" data-archaeology-id="${escapeHtml(item.id)}">${image ? `<img src="${escapeHtml(image)}" alt="" loading="lazy">` : '<div class="archaeology-card-image archaeology-card-image--empty">No reviewed image</div>'}<span class="canonical-browser-kicker">${escapeHtml(item.item_type)}</span><strong>${escapeHtml(item.title)}</strong><small>${escapeHtml(item.period)}${item.site_name ? ` · ${escapeHtml(item.site_name)}` : ""}</small></button>`;
    }).join("");
    container.querySelectorAll("[data-archaeology-id]").forEach((button) => button.addEventListener("click", () => showDetail(button.dataset.archaeologyId)));
  };
  const showDetail = async (id) => {
    const dialog = $("[data-archaeology-detail]"); const body = $("[data-archaeology-detail-body]");
    if (!dialog || !body) return;
    body.innerHTML = '<p class="empty">Loading archaeology evidence…</p>'; dialog.showModal();
    try {
      const item = await request(`/api/archaeology/items/${encodeURIComponent(id)}`);
      const details = item.evidence_details || {}; const media = (item.media || [])[0] || {}; const image = media.image_url || media.thumbnail_url;
      const passages = (item.related_passages || item.scripture_links || []).map((link) => `${link.book} ${link.chapter}:${link.verse_start}${link.verse_end !== link.verse_start ? `-${link.verse_end}` : ""}`).join(", ") || "No Scripture relationship is recorded for this record.";
      const related = (item.related_ckl || []).map((link) => `<a href="/?canonical=${encodeURIComponent(link.ckl_object_id)}">${escapeHtml(link.ckl_object_id)}</a>`).join(", ") || "None recorded";
      const source = item.source || {};
      const sourceLabel = escapeHtml(source.label || source.id || "No source record is recorded for this item.");
      const sourceContent = isSafeUrl(source.url)
        ? `<a href="${escapeHtml(source.url)}" target="_blank" rel="noopener noreferrer">${sourceLabel}</a>`
        : sourceLabel;
      const sourceMeta = [
        source.source_type,
        source.license ? `License: ${source.license}` : "License: Not recorded",
        !isSafeUrl(source.url) ? "No external source URL is recorded for this record." : "",
      ].filter(Boolean).join(" · ");
      const external = (Array.isArray(details.external_references) ? details.external_references : [])
        .filter((entry) => entry && typeof entry === "object" && isSafeUrl(entry.url));
      const externalHtml = external.length
        ? external.map((entry) => {
          const meta = [
            entry.source_type,
            entry.license ? `License: ${entry.license}` : "License: Not recorded",
            entry.scope,
            entry.record_id,
          ].filter(Boolean).join(" · ");
          return `<a href="${escapeHtml(entry.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(entry.label || entry.url)}</a>${meta ? ` <small>${escapeHtml(meta)}</small>` : ""}`;
        }).join("<br>")
        : "No separate external evidence sources are recorded.";
      body.innerHTML = `${image ? `<img class="archaeology-detail-image" src="${escapeHtml(image)}" alt="${escapeHtml(media.caption || item.name)}">` : ""}<p class="canonical-browser-kicker">Archaeology evidence</p><h2>${escapeHtml(item.name)}</h2><p>${escapeHtml(details.description || item.why_it_matters)}</p><dl class="archaeology-detail-grid"><dt>What it is</dt><dd>${escapeHtml(item.item_type)}</dd><dt>Period / date</dt><dd>${escapeHtml(details.date_display || item.period)}</dd><dt>Current location</dt><dd>${escapeHtml(details.current_location || "Not recorded")}</dd><dt>Discovery</dt><dd>${escapeHtml(details.discovery_context || "Not recorded")}</dd><dt>Physical evidence</dt><dd>${escapeHtml(details.physical_description || "Not recorded")}</dd><dt>Evidence summary</dt><dd>${escapeHtml(details.evidence_summary || "Not recorded")}</dd><dt>Dating basis</dt><dd>${escapeHtml(details.dating_basis || "Not recorded")}</dd><dt>Biblical relevance</dt><dd>${escapeHtml(details.biblical_relevance || item.why_it_matters)}</dd><dt>Scholarly context</dt><dd>${escapeHtml(details.scholarly_context || "Not recorded")}</dd><dt>Archaeological caution</dt><dd>${escapeHtml(details.interpretive_caution || item.bhf_caution || "None recorded")}</dd><dt>Related Scripture</dt><dd>${escapeHtml(passages)}</dd><dt>Related CKL knowledge</dt><dd>${related}</dd><dt>Evidence source</dt><dd>${sourceContent}${sourceMeta ? ` <small>${escapeHtml(sourceMeta)}</small>` : ""}</dd><dt>External evidence sources</dt><dd>${externalHtml}</dd><dt>Image attribution</dt><dd>${escapeHtml(media.attribution_text || media.institution || "No image selected")}</dd><dt>Image license</dt><dd>${escapeHtml(media.license_id || "Not recorded")}</dd></dl>${item.site_id ? `<a class="secondary" href="/api/archaeology/sites/${encodeURIComponent(item.site_id)}">View site data / map coordinates</a>` : ""}`;
    } catch (error) { body.innerHTML = `<p class="empty" role="alert">${escapeHtml(error.message || "Could not load archaeology evidence.")}</p>`; }
  };
  const load = async () => {
    const form = $("[data-archaeology-search]");
    const summary = $("[data-archaeology-summary]");
    const container = $("[data-archaeology-results]");
    if (!form) return;
    const params = new URLSearchParams(new FormData(form));
    for (const [key, value] of [...params]) if (!String(value).trim()) params.delete(key);
    if (summary) summary.textContent = "Loading archaeology records…";
    container?.setAttribute("aria-busy", "true");
    try {
      const data = await request(`/api/archaeology?${params}`);
      const results = Array.isArray(data.results) ? data.results : [];
      const found = Number.isFinite(Number(data.count)) ? Number(data.count) : results.length;
      const total = Number.isFinite(Number(data.total_count)) ? Number(data.total_count) : found;
      if (summary) summary.textContent = `${found} archaeology record${found === 1 ? "" : "s"} found.`;
      render(results, total);
    } catch (error) {
      if (summary) summary.textContent = "Archaeology research retrieval failed.";
      if (container) {
        container.innerHTML = `<p class="empty" role="alert">${escapeHtml(error.message || "Could not load archaeology.")}</p>`;
      }
    } finally {
      container?.removeAttribute("aria-busy");
    }
  };
  const syncThemeButton = () => { const button = $("[data-archaeology-theme]"); const isDark = document.documentElement.dataset.theme === "dark"; if (button) { button.textContent = isDark ? "Light mode" : "Dark mode"; button.setAttribute("aria-pressed", String(isDark)); } };
  document.addEventListener("DOMContentLoaded", () => {
    const form = $("[data-archaeology-search]");
    form?.addEventListener("submit", (event) => { event.preventDefault(); load(); });
    $("[data-archaeology-clear]")?.addEventListener("click", () => { form?.reset(); load(); });
    $("[data-archaeology-close]")?.addEventListener("click", () => $("[data-archaeology-detail]")?.close());
    $("[data-archaeology-theme]")?.addEventListener("click", () => { const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark"; document.documentElement.dataset.theme = theme; try { localStorage.setItem("bhf-theme", theme); } catch (_error) {} syncThemeButton(); });
    syncThemeButton();
    load();
  });
})();
