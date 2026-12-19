/* One debounced caller-facing API for compact Study Companion availability. */
(function () {
  "use strict";

  const memoryCache = new Map();
  const MAX_CACHE_ENTRIES = 40;
  const DEFAULT_TTL_MS = 5 * 60 * 1000;
  const RESOURCE_CHANGE_EVENTS = [
    "bhf:study-resources-changed",
    "bhf:translation-installed",
    "bhf:translation-removed",
    "bhf:canonical-changed",
    "bhf:archaeology-changed",
    "bhf:commentary-changed",
    "bhf:offline-pack-changed",
  ];

  function requestKey(selection) {
    return [
      String(selection?.book || "").trim(),
      Number(selection?.chapter || 0),
      Number(selection?.startVerse || 0),
      Number(selection?.endVerse || 0),
      [...new Set((Array.isArray(selection?.selectedVerses) ? selection.selectedVerses : [])
        .map(Number).filter((verse) => Number.isInteger(verse) && verse > 0))].sort((a, b) => a - b).join(","),
      String(selection?.translation || "").trim().toLowerCase(),
    ].join("|");
  }

  function urlFor(selection) {
    const parameters = new URLSearchParams({
      book: String(selection.book),
      chapter: String(selection.chapter),
    });
    if (selection.startVerse) parameters.set("verse_start", String(selection.startVerse));
    if (selection.endVerse) parameters.set("verse_end", String(selection.endVerse));
    const selectedVerses = [...new Set((Array.isArray(selection.selectedVerses) ? selection.selectedVerses : [])
      .map(Number).filter((verse) => Number.isInteger(verse) && verse > 0))].sort((a, b) => a - b);
    if (selectedVerses.length) parameters.set("selected_verses", selectedVerses.join(","));
    if (selection.translation) parameters.set("translation", String(selection.translation));
    return `/api/study/companion-context?${parameters.toString()}`;
  }

  async function load(selection, options = {}) {
    if (!selection?.book || !selection?.chapter) {
      throw new Error("A book and chapter are required for Study Companion context.");
    }
    const key = requestKey(selection);
    const cached = memoryCache.get(key);
    const ttl = Number.isFinite(Number(options.ttl))
      ? Math.max(0, Number(options.ttl))
      : DEFAULT_TTL_MS;
    if (!options.refresh && cached && Date.now() - cached.cachedAt < ttl) {
      return cached.value;
    }
    const url = urlFor(selection);
    document.dispatchEvent(new CustomEvent("bhf:companion-context-request", {
      detail: {url, key},
    }));
    const requestOptions = {
      headers: {Accept: "application/json"},
      signal: options.signal,
    };
    let data;
    try {
      data = window.BHFApi?.requestJson
        ? await window.BHFApi.requestJson(url, requestOptions, "Study Companion context is unavailable.")
        : await requestWithFetch(url, requestOptions);
    } catch (error) {
      if (options.signal?.aborted) throw error;
      data = await legacyOfflineFallback(selection);
      if (!data) throw error;
    }
    if (options.signal?.aborted) throw new DOMException("Aborted", "AbortError");
    const normalized = normalize(data);
    remember(key, normalized);
    return normalized;
  }

  async function legacyOfflineFallback(selection) {
    const selectedVerses = Array.isArray(selection?.selectedVerses)
      ? selection.selectedVerses.map(Number).filter((verse) => Number.isInteger(verse) && verse > 0)
      : [];
    const offlineDb = window.BHFOfflineDB;
    const filterRecords = window.BHFCompanionDiscoveries?.filterPassageDiscoveryRecords;
    if (!selectedVerses.length || typeof offlineDb?.readApiResponse !== "function"
      || typeof filterRecords !== "function") return null;
    try {
      // Older releases cached the continuous passage request without the
      // selected_verses parameter. Read that local entry only after the
      // current request fails; do not issue a second network request.
      const cached = await offlineDb.readApiResponse(urlFor({...selection, selectedVerses: []}));
      if (!cached || typeof cached !== "object") return null;
      const discovery = cached.passage_discovery;
      if (!discovery || typeof discovery !== "object") return null;
      return {
        ...cached,
        offline: true,
        cache_scope_fallback: "continuous_range",
        passage_discovery: {
          ...discovery,
          records: filterRecords(discovery.records, selection),
        },
      };
    } catch (_error) {
      return null;
    }
  }

  async function requestWithFetch(url, options) {
    let resolvedUrl = url;
    if (window.BHFBackendRouting?.resolveUrl) {
      resolvedUrl = window.BHFBackendRouting.resolveUrl(
        url,
        window.BHFRuntimeConfig || {},
      );
    } else if (String(window.BHFRuntimeConfig?.backendMode || "same-origin") === "remote") {
      throw new Error("BHF backend is not configured for this deployment.");
    }
    const response = await fetch(resolvedUrl, options);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
    return data;
  }

  function normalize(data) {
    const source = data && typeof data === "object" ? data : {};
    const resources = {};
    Object.entries(source.resources || {}).forEach(([id, value]) => {
      const entry = value && typeof value === "object" ? value : {};
      const state = ["available", "unavailable", "unknown"].includes(entry.state)
        ? entry.state
        : entry.available === true
          ? "available"
          : entry.available === false
            ? "unavailable"
            : "unknown";
      resources[id] = {
        ...entry,
        state,
        available: state === "available" && entry.available !== false,
        count: Math.max(0, Number(entry.count || 0)),
      };
    });
    return {
      ...source,
      offline: source.offline === true || navigator.onLine === false,
      resources,
      entities: {
        people: array(source.entities?.people),
        places: array(source.entities?.places),
        themes: array(source.entities?.themes),
        groups: array(source.entities?.groups),
        events: array(source.entities?.events),
      },
      summaries: source.summaries && typeof source.summaries === "object" ? source.summaries : {},
    };
  }

  function array(value) {
    return Array.isArray(value) ? value : [];
  }

  function remember(key, value) {
    if (!memoryCache.has(key) && memoryCache.size >= MAX_CACHE_ENTRIES) {
      memoryCache.delete(memoryCache.keys().next().value);
    }
    memoryCache.set(key, {value, cachedAt: Date.now()});
  }

  function invalidate(target, options = {}) {
    let removed = 0;
    if (!target) {
      removed = memoryCache.size;
      memoryCache.clear();
    } else {
      const key = typeof target === "string" ? target : requestKey(target);
      removed = memoryCache.delete(key) ? 1 : 0;
    }
    if (options.announce !== false) {
      document.dispatchEvent(new CustomEvent("bhf:companion-context-invalidated", {
        detail: {key: target ? (typeof target === "string" ? target : requestKey(target)) : null, removed},
      }));
    }
    return removed;
  }

  RESOURCE_CHANGE_EVENTS.forEach((eventName) => {
    document.addEventListener(eventName, () => invalidate());
  });

  window.BHFCompanionContext = Object.freeze({
    load,
    urlFor,
    requestKey,
    invalidate,
    clear: () => invalidate(null, {announce: false}),
  });
})();
