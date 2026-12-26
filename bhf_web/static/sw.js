const CACHE_VERSION = "v80";
const SHELL_CACHE = `bhf-shell-${CACHE_VERSION}`;
const STATIC_CACHE = `bhf-static-${CACHE_VERSION}`;
// Shell-only release. Keep the existing offline API and pack responses.
const API_CACHE = "bhf-api-v65";
const ALL_CACHES = [SHELL_CACHE, STATIC_CACHE, API_CACHE];
const MAX_MAP_API_CACHE_BYTES = 512 * 1024;
const MAX_MAP_API_CACHE_ENTRIES = 32;
const MAX_MAP_API_CACHE_TOTAL_BYTES = 8 * 1024 * 1024;

const SHELL_ASSETS = [
  "/",
  "/offline",
  "/manifest.webmanifest",
  "/api/offline/manifest",
];

const STATIC_ASSETS = [
  // Versioned shell assets. Keep these aligned with templates/index.html,
  // templates/offline.html, the CSS @import list, and the web manifest.
  "/static/style.css?v=20261225reader2",
  "/static/styles/theme.css?v=20261219brand1",
  "/static/styles/layout.css?v=20261219brand1",
  "/static/styles/workspace.css?v=20261219brand1",
  "/static/styles/maps.css?v=20260813b",
  "/static/styles/utilities.css?v=20261221nav1",
  "/static/styles/companion.css?v=20261224phase6f1",
  "/static/styles/discoveries.css?v=20261219brand1",
  "/static/styles/reader.css?v=20261225reader2",
  "/static/offline/db.js?v=20261219brand1",
  "/static/study-vault.js?v=20261219brand1",
  "/static/api/backend-routing.js?v=20260822a",
  "/static/api/http.js?v=20260821a",
  "/static/htmx-status.js?v=20260820a",
  "/static/htmx-study-panels.js?v=20261219personalstudy1",
  "/static/htmx-search.js?v=20261225reader2",
  "/static/reader-selection.js?v=20261219passagenav1",
  "/static/reader-gesture.js?v=20261225reader1",
  "/static/reader-appearance.js?v=20261225reader2",
  "/static/reader-navigation.js?v=20261219passagenav1",
  "/static/theme-init.js?v=phase6d1",
  "/static/runtime-config.js?v=phase6d1",
  "/static/htmx-lite.js?v=20261225reader2",
  "/static/study-recommendations.js?v=20261007a",
  "/static/companion-context.js?v=20261218discoveryfix1",
  "/static/companion-context-controller.js?v=20261219research2",
  "/static/saved-passage-state.js?v=20260811d",
  "/static/companion-history.js?v=20261224safari1",
  "/static/companion-viewport.js?v=20260811c",
  "/static/companion-sheet.js?v=20260811c",
  "/static/narrative-presentation-policy.js?v=20261225researchcat1",
  "/static/narrative-explorer.js?v=20261225researchcat1",
  "/static/unified-research-library.js?v=20261224phase6f1",
  "/static/research-trail-reader.js?v=20261224safari1",
  "/static/resource-router.js?v=20261225researchcat1",
  "/static/companion-discoveries.js?v=20261224phase6f1",
  "/static/companion-locations.js?v=20261026a",
  "/static/companion-places-locations.js?v=20261221nav1",
  "/static/study-companion.js?v=20261224phase6f1",
  "/static/commentary.js?v=20261030a",
  "/static/pwa.js?v=20260806a",
  "/static/maps/MapPanel.js?v=20261225reader2",
  "/static/naked-bible-catalog.js?v=20261223nb2",
  "/static/icons/icon.svg?v=20261219brand1",
  "/static/icons/icon-192.png?v=20261219brand1",
  "/static/icons/icon-512.png?v=20261219brand1",
  "/static/icons/maskable.png?v=20261219brand1",
  "/static/icons/apple-touch-icon.png?v=20261219brand1",

  // Unversioned app assets for offline packs, direct requests, and fallbacks.
  "/static/style.css",
  "/static/theme-init.js",
  "/static/runtime-config.js",
  "/static/styles/theme.css",
  "/static/styles/layout.css",
  "/static/styles/maps.css",
  "/static/styles/utilities.css",
  "/static/styles/workspace.css",
  "/static/styles/companion.css",
  "/static/styles/discoveries.css",
  "/static/styles/reader.css",
  "/static/api/http.js",
  "/static/api/backend-routing.js",
  "/static/offline/db.js",
  "/static/study-vault.js",
  "/static/htmx-lite.js",
  "/static/htmx-study-panels.js",
  "/static/htmx-search.js",
  "/static/htmx-status.js",
  "/static/reader-selection.js",
  "/static/reader-gesture.js",
  "/static/reader-appearance.js",
  "/static/reader-navigation.js",
  "/static/study-recommendations.js",
  "/static/companion-context.js",
  "/static/companion-context-controller.js",
  "/static/saved-passage-state.js",
  "/static/companion-history.js",
  "/static/companion-viewport.js",
  "/static/companion-sheet.js",
  "/static/narrative-explorer.js",
  "/static/narrative-presentation-policy.js",
  "/static/unified-research-library.js",
  "/static/research-trail-reader.js",
  "/static/resource-router.js",
  "/static/companion-discoveries.js",
  "/static/companion-locations.js",
  "/static/companion-places-locations.js",
  "/static/study-companion.js",
  "/static/commentary.js",
  "/static/pwa.js",
  "/static/naked-bible-catalog.js",
  "/static/vendor/leaflet/leaflet.css",
  "/static/vendor/leaflet/leaflet.js",
  "/static/vendor/leaflet/leaflet.js.map",
  "/static/vendor/leaflet/images/layers-2x.png",
  "/static/vendor/leaflet/images/layers.png",
  "/static/vendor/leaflet/images/marker-icon-2x.png",
  "/static/vendor/leaflet/images/marker-icon.png",
  "/static/vendor/leaflet/images/marker-shadow.png",
  "/static/maps/BibleMap.js",
  "/static/maps/JourneyMapData.js",
  "/static/maps/MapMarkerPopup.js",
  "/static/maps/MapPanel.js",
  "/static/maps/MapFocusAcknowledgment.js",
  "/static/maps/MapPanelContent.js",
  "/static/maps/MapPanelSearch.js",
  "/static/maps/MapPanelStateHelpers.js",
  "/static/maps/MapPanelText.js",
  "/static/maps/MapPopups.js",
  "/static/maps/MapStyles.js",
  "/static/maps/mapService.js?v=20261225reader2",
  "/static/maps/mapService.js",
  "/static/icons/icon.svg",
  "/static/icons/maskable.svg",
  "/static/icons/apple-touch-icon.svg",
  "/static/icons/icon-192.png",
  "/static/icons/icon-512.png",
  "/static/icons/apple-touch-icon.png",
  "/static/icons/maskable.png",
  "/static/data/archaeology/archaeologySites.json",
  "/static/data/archaeology/artifacts.json",
  "/static/data/archaeology/excavationReports.json",
  "/static/data/archaeology/museums.json",
  "/static/data/journeys/abraham.json",
  "/static/data/journeys/david-fleeing-saul.json",
  "/static/data/journeys/elijah-elisha.json",
  "/static/data/journeys/exile-return.json",
  "/static/data/journeys/exodus.json",
  "/static/data/journeys/jesus-final-week.json",
  "/static/data/journeys/jesus-galilean-ministry.json",
  "/static/data/journeys/joshua-conquest.json",
  "/static/data/journeys/paul-first-missionary.json",
  "/static/data/journeys/paul-rome-voyage.json",
  "/static/data/journeys/paul-second-missionary.json",
  "/static/data/journeys/paul-third-missionary.json",
  "/static/data/mapLayers/ancientCities.json",
  "/static/data/mapLayers/biblicalRegions.json",
  "/static/data/mapLayers/kingdoms.json",
  "/static/data/mapLayers/mountains.json",
  "/static/data/mapLayers/rivers.json",
  "/static/data/mapLayers/tradeRoutes.json",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    Promise.all([
      caches.open(SHELL_CACHE).then((cache) => cacheAssets(cache, SHELL_ASSETS)),
      caches.open(STATIC_CACHE).then((cache) => cacheAssets(cache, STATIC_ASSETS)),
    ]).catch(() => undefined)
  );
  self.skipWaiting();
});

self.addEventListener("message", (event) => {
  if (event.data?.type === "SKIP_WAITING") {
    self.skipWaiting();
  }
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys.map((key) => {
          // API response caches hold downloaded translations and research
          // responses. Keep them across shell releases so older supported
          // installs can upgrade directly without losing offline data.
          const isApiCache = /^bhf-api-v\d+$/.test(key);
          if (!ALL_CACHES.includes(key) && !isApiCache) {
            return caches.delete(key);
          }
          return undefined;
        })
      )
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const requestUrl = new URL(event.request.url);
  if (isLiveBackendJobRequest(requestUrl)) {
    event.respondWith(fetch(event.request));
    return;
  }

  if (event.request.method !== "GET") {
    return;
  }

  if (requestUrl.origin !== self.location.origin) {
    return;
  }

  // OAuth returns a temporary authorization code in the callback URL. Never
  // let a service-worker cache or offline fallback retain that navigation.
  if (isAuthCallbackUrl(requestUrl)) {
    event.respondWith(fetch(event.request));
    return;
  }

  // Editorial preview data and its local-only page must never enter offline caches.
  // Maintainer tools, diagnostics, and private research paths are also excluded.
  if (requestUrl.pathname === "/research/naked-bible/editorial-preview"
    || requestUrl.pathname.startsWith("/api/research/naked-bible/editorial-preview/")
    || requestUrl.pathname.startsWith("/api/research/naked-bible/observations/")
    || requestUrl.pathname.startsWith("/api/research/naked-bible/collections/")
    || requestUrl.pathname === "/api/research/trails"
    || requestUrl.pathname.startsWith("/api/research/trails/")
    || requestUrl.pathname === "/api/research/library"
    || requestUrl.pathname === "/curation"
    || requestUrl.pathname === "/canonical/editor"
    || requestUrl.pathname.startsWith("/canonical/editor/")
    || requestUrl.pathname.startsWith("/api/curation")
    || requestUrl.pathname.startsWith("/api/debug/")
    || requestUrl.pathname === "/api/lexicon/diagnostics"
    || requestUrl.pathname === "/api/commentary/diagnostics"
    || requestUrl.pathname.startsWith("/api/map-studies")
    || requestUrl.pathname.startsWith("/api/map-notes")) {
    event.respondWith(
      event.request.mode === "navigate"
        ? fetch(event.request.url, {cache: "no-store", credentials: "same-origin"})
        : fetch(event.request, {cache: "no-store"}),
    );
    return;
  }

  if (requestUrl.pathname.startsWith("/api/")) {
    if (isCacheableApiRequest(requestUrl)) {
      const preferNetwork = isRefreshRequest(event.request)
        || requestUrl.pathname === "/api/study/companion-context"
        || requestUrl.pathname === "/api/study/companion-locations"
        || requestUrl.pathname.startsWith("/api/maps/");
      let cacheWritePromise = Promise.resolve();
      const trackCacheWrite = (promise) => {
        cacheWritePromise = Promise.resolve(promise).catch(() => undefined);
      };
      const responsePromise = preferNetwork
        ? networkFirstApi(event.request, trackCacheWrite)
        : cacheFirstApi(event.request, trackCacheWrite);
      // Keep the worker alive until a successful network response has been
      // copied into Cache Storage. Returning the response alone can let Firefox
      // terminate the worker while the cloned body is still being consumed.
      event.waitUntil(responsePromise.then(() => cacheWritePromise, () => cacheWritePromise));
      event.respondWith(responsePromise);
    }
    return;
  }

  if (requestUrl.pathname === "/sw.js") {
    return;
  }

  if (event.request.mode === "navigate") {
    event.respondWith(networkFirstNavigation(event.request));
    return;
  }

  event.respondWith(networkFirstAsset(event.request));
});

async function networkFirstNavigation(request) {
  try {
    const response = await fetch(request);
    if (responseAllowsCache(response)) {
      const cache = await caches.open(SHELL_CACHE);
      cache.put(request, response.clone());
    }
    return response;
  } catch (_error) {
    const cached = await caches.match(request);
    if (cached) {
      return cached;
    }
    return caches.match("/offline");
  }
}

async function networkFirstAsset(request) {
  try {
    const response = await fetch(request);
    if (responseAllowsCache(response)) {
      const cache = await caches.open(STATIC_CACHE);
      cache.put(request, response.clone());
    }
    return response;
  } catch (_error) {
    const cached = await caches.match(request);
    if (cached) {
      return cached;
    }
    return caches.match("/offline");
  }
}

async function networkFirstApi(request, trackCacheWrite = () => {}) {
  try {
    const response = await fetch(request);
    if (response.status === 200 && responseAllowsCache(response)) {
      const url = new URL(request.url);
      const isMapResponse = url.pathname.startsWith("/api/maps/");
      const isMapsOfflinePack = url.pathname === "/api/offline/packs/maps";
      if (
        (isMapResponse || isMapsOfflinePack)
        && !isBoundedJsonMapResponse(response)
      ) {
        return response;
      }
      // The page can start consuming the response as soon as it is returned.
      // Tee eligible map bodies before awaiting Cache Storage so Firefox never
      // races page consumption against the cache clone.
      const responseForCache = (isMapResponse || isMapsOfflinePack)
        ? response.clone()
        : response;
      const cache = await caches.open(API_CACHE);
      trackCacheWrite(cacheApiResponse(cache, request, responseForCache));
    }
    return response;
  } catch (_error) {
    const cached = await caches.match(request);
    if (cached) {
      return withOfflineHeaders(cached);
    }
    return jsonResponse(
      {
        error: "This data is not available offline yet.",
        offline: true,
        cache_status: "miss",
      },
      503
    );
  }
}

async function cacheApiResponse(cache, request, response) {
  if (!responseAllowsCache(response)) {
    return;
  }
  const url = new URL(request.url);
  const isMapResponse = url.pathname.startsWith("/api/maps/");
  const isMapsOfflinePack = url.pathname === "/api/offline/packs/maps";
  if ((isMapResponse || isMapsOfflinePack) && !isBoundedJsonMapResponse(response)) {
    return;
  }

  let responseToCache = response;
  if (isMapResponse) {
    const existing = await cache.match(request);
    const offlinePack = existing?.headers.get("X-BHF-Offline-Pack");
    if (offlinePack) {
      const headers = new Headers(response.headers);
      headers.set("X-BHF-Offline-Pack", offlinePack);
      responseToCache = new Response(response.body, {
        status: response.status,
        statusText: response.statusText,
        headers,
      });
    }
  } else if (!isMapsOfflinePack) {
    // Non-map API responses still share their body with the page response.
    responseToCache = response.clone();
  }
  await cache.put(request, responseToCache);
  if (!isMapResponse) {
    return;
  }

  const mapRequests = (await cache.keys()).filter((cachedRequest) => {
    try {
      return new URL(cachedRequest.url).pathname.startsWith("/api/maps/");
    } catch {
      return false;
    }
  });
  const cachedMapEntries = [];
  let totalBytes = 0;
  for (const cachedRequest of mapRequests) {
    const cachedResponse = await cache.match(cachedRequest);
    const rawLength = cachedResponse?.headers.get("Content-Length") || "";
    const byteLength = /^\d+$/.test(rawLength)
      ? Number(rawLength)
      : MAX_MAP_API_CACHE_TOTAL_BYTES + 1;
    cachedMapEntries.push({
      request: cachedRequest,
      byteLength,
      offlinePack: Boolean(cachedResponse?.headers.get("X-BHF-Offline-Pack")),
    });
    totalBytes += byteLength;
  }
  while (
    cachedMapEntries.length > MAX_MAP_API_CACHE_ENTRIES
    || totalBytes > MAX_MAP_API_CACHE_TOTAL_BYTES
  ) {
    if (!cachedMapEntries.length) break;
    const dynamicIndex = cachedMapEntries.findIndex((entry) => !entry.offlinePack);
    const evictIndex = dynamicIndex >= 0 ? dynamicIndex : 0;
    const [evicted] = cachedMapEntries.splice(evictIndex, 1);
    await cache.delete(evicted.request);
    totalBytes -= evicted.byteLength;
  }
}

function isBoundedJsonMapResponse(response) {
  if (response.status !== 200) {
    return false;
  }
  const contentType = response.headers.get("Content-Type") || "";
  const rawLength = response.headers.get("Content-Length");
  const contentEncoding = (response.headers.get("Content-Encoding") || "identity").toLowerCase();
  if (!contentType.toLowerCase().includes("application/json") || contentEncoding !== "identity") {
    return false;
  }
  if (!rawLength || !/^\d+$/.test(rawLength)) {
    return false;
  }
  const byteLength = Number(rawLength);
  return Number.isSafeInteger(byteLength) && byteLength <= MAX_MAP_API_CACHE_BYTES;
}

async function cacheFirstApi(request, trackCacheWrite = () => {}) {
  const cached = await caches.match(request);
  if (cached) {
    return cached;
  }
  return networkFirstApi(request, trackCacheWrite);
}

function isRefreshRequest(request) {
  return request.headers.get("X-BHF-Refresh") === "true";
}

function responseAllowsCache(response) {
  if (!response || !response.ok) {
    return false;
  }
  const cacheControl = (response.headers.get("Cache-Control") || "").toLowerCase();
  return !cacheControl.includes("no-store") && !cacheControl.includes("private");
}

function isAuthCallbackUrl(url) {
  return url.pathname === "/oauth/callback"
    || url.searchParams.has("code")
    || url.searchParams.has("state")
    || url.searchParams.has("error")
    || url.searchParams.has("error_description");
}

function isLiveBackendJobRequest(url) {
  return false;
}

function isCacheableApiRequest(url) {
  if (isAiOnlyApiRequest(url)) {
    return false;
  }
  return [
    "/api/offline/manifest",
    "/api/offline/packs/",
    "/api/translations",
    "/api/translations/installed",
    "/api/translations/catalog",
    "/api/settings/reader",
    "/api/bible/books",
    "/api/bible/search",
    "/api/bible/",
    "/api/canonical/search",
    "/api/canonical/entities-for-passage",
    "/api/study/companion-context",
    "/api/study/companion-locations",
    "/api/canonical/objects/",
    "/api/maps/",
    "/api/sources",
    "/api/commentary/",
  ].some((path) => url.pathname === path || url.pathname.startsWith(path));
}

function isAiOnlyApiRequest(url) {
  return url.pathname === "/api/debug/ckl-search";
}

async function cacheAssets(cache, assets) {
  await Promise.all(
    assets.map(async (asset) => {
      try {
        await cache.add(asset);
      } catch (_error) {
        // Keep the service worker installable if one optional asset is missing.
      }
    })
  );
}

async function withOfflineHeaders(response) {
  const headers = new Headers(response.headers);
  headers.set("X-BHF-Offline", "true");
  return new Response(await response.blob(), {
    status: response.status,
    statusText: response.statusText,
    headers,
  });
}

function jsonResponse(payload, status) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: {
      "Content-Type": "application/json",
      "X-BHF-Offline": "true",
    },
  });
}
