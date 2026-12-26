const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ROOT = path.resolve(__dirname, "../..");
const read = (relativePath) => fs.readFileSync(path.join(ROOT, relativePath), "utf8");

const workerSource = read("bhf_web/static/sw.js");
const indexSource = read("bhf_web/templates/index.html");
const archaeologySource = read("bhf_web/templates/archaeology.html");
const previewSource = read("bhf_web/templates/naked_bible_editorial_preview.html");
const htmxSource = read("bhf_web/static/htmx-lite.js");
const catalogSource = read("bhf_web/static/naked-bible-catalog.js");
const runtimeConfigSource = read("bhf_web/static/runtime-config.js");
const themeInitSource = read("bhf_web/static/theme-init.js");

const CURRENT_CACHE_VERSION = workerSource.match(/const CACHE_VERSION = "([^"]+)"/)?.[1];
const CURRENT_STATIC_CACHE = `bhf-static-${CURRENT_CACHE_VERSION}`;
const CURRENT_SHELL_CACHE = `bhf-shell-${CURRENT_CACHE_VERSION}`;

function navigationRequest(url) {
  const request = new Request(url);
  Object.defineProperty(request, "mode", { value: "navigate" });
  return request;
}

function createWorker({ fetchResponse, cachePut } = {}) {
  const listeners = new Map();
  const cacheResponses = new Map();
  const cachePutCalls = [];
  const networkRequests = [];
  const makeCache = (name) => ({
    add: async () => undefined,
    put: async (request, response) => {
      cachePutCalls.push(request.url);
      if (cachePut) await cachePut(request, response);
      cacheResponses.set(`${name}:${request.url}`, response.clone());
    },
    keys: async () => [],
    match: async (request) => cacheResponses.get(`${name}:${request.url || String(request)}`)?.clone(),
    delete: async () => true,
  });
  const caches = {
    open: async (name) => makeCache(name),
    match: async (request) => {
      const url = request?.url || new URL(String(request), "https://reader.example").href;
      for (const [key, response] of cacheResponses.entries()) {
        if (key.endsWith(`:${url}`)) return response.clone();
      }
      return undefined;
    },
    keys: async () => [],
    delete: async () => true,
  };
  const self = {
    location: { origin: "https://reader.example" },
    clients: { claim: async () => undefined },
    addEventListener: (name, callback) => listeners.set(name, callback),
    skipWaiting: () => undefined,
  };
  const sandbox = {
    self,
    caches,
    URL,
    Request,
    Response,
    Headers,
    Promise,
    fetch: async (request, options = {}) => {
      networkRequests.push({ url: request.url || String(request), options });
      return fetchResponse ? fetchResponse(request, options) : new Response("network asset", { status: 200 });
    },
  };
  vm.runInNewContext(workerSource, sandbox, { filename: "sw.js" });
  return { listeners, cachePutCalls, networkRequests };
}

async function dispatchFetch(worker, url, requestInit = {}, responseInit = {}) {
  let responsePromise = null;
  worker.listeners.get("fetch")({
    request: new Request(url, requestInit),
    respondWith: (promise) => { responsePromise = promise; },
    waitUntil: () => undefined,
  });
  const response = responsePromise ? await responsePromise : null;
  return { response, responseInit };
}

test("service worker never caches private, maintainer, diagnostic, or editorial preview paths", async () => {
  const privatePaths = [
    "/curation",
    "/api/curation/export",
    "/canonical/editor?object_id=arad-ostraca",
    "/api/debug/runtime-storage",
    "/api/lexicon/diagnostics",
    "/api/commentary/diagnostics",
    "/api/map-studies",
    "/api/map-studies/private-id",
    "/api/map-notes",
    "/api/research/naked-bible/editorial-preview/passages?book=Jude&chapter=1",
    "/api/research/trails",
  ];
  for (const privatePath of privatePaths) {
    const worker = createWorker();
    const { response } = await dispatchFetch(worker, `https://reader.example${privatePath}`);
    assert.equal(response.status, 200);
    assert.equal(worker.networkRequests.length, 1);
    assert.equal(worker.networkRequests[0].options.cache, "no-store");
    assert.deepEqual(worker.cachePutCalls, []);
  }
});

test("service worker bypasses HTTP caching for private navigations without reusing a navigate Request", async () => {
  const worker = createWorker();
  worker.listeners.get("fetch")({
    request: navigationRequest("https://reader.example/curation"),
    respondWith: () => undefined,
    waitUntil: () => undefined,
  });
  assert.equal(worker.networkRequests.length, 1);
  assert.equal(worker.networkRequests[0].url, "https://reader.example/curation");
  assert.equal(worker.networkRequests[0].options.cache, "no-store");
  assert.equal(worker.networkRequests[0].options.credentials, "same-origin");
});

test("service worker refuses to cache responses marked no-store or private", async () => {
  const worker = createWorker({
    fetchResponse: async () => new Response("private payload", {
      status: 200,
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store, private" },
    }),
  });
  let responsePromise = null;
  worker.listeners.get("fetch")({
    request: navigationRequest("https://reader.example/api/maps/catalog"),
    respondWith: (promise) => { responsePromise = promise; },
    waitUntil: () => undefined,
  });
  const response = await responsePromise;
  assert.equal(await response.text(), "private payload");
  assert.deepEqual(worker.cachePutCalls, []);

  const apiWorker = createWorker({
    fetchResponse: async () => new Response(JSON.stringify({ ok: true }), {
      status: 200,
      headers: { "Content-Type": "application/json", "Cache-Control": "private, max-age=60" },
    }),
  });
  let apiPromise = null;
  apiWorker.listeners.get("fetch")({
    request: new Request("https://reader.example/api/bible/search?q=Jerusalem"),
    respondWith: (promise) => { apiPromise = promise; },
    waitUntil: () => undefined,
  });
  const apiResponse = await apiPromise;
  assert.equal(apiResponse.status, 200);
  assert.deepEqual(apiWorker.cachePutCalls, []);
});

test("service worker still caches ordinary public shell responses", async () => {
  const worker = createWorker({
    fetchResponse: async () => new Response("public catalog", {
      status: 200,
      headers: { "Content-Type": "application/json", "Cache-Control": "public, max-age=60" },
    }),
  });
  let responsePromise = null;
  worker.listeners.get("fetch")({
    request: new Request("https://reader.example/api/bible/search?q=Jerusalem"),
    respondWith: (promise) => { responsePromise = promise; },
    waitUntil: () => undefined,
  });
  const response = await responsePromise;
  assert.equal(await response.text(), "public catalog");
  assert.equal(worker.cachePutCalls.length > 0, true);
  assert.equal(worker.cachePutCalls.some((url) => url.endsWith("/api/bible/search?q=Jerusalem")), true);
});

test("service worker precache contains the hardened shell modules and no private map study API cache entry", async () => {
  const worker = createWorker();
  let installPromise = null;
  worker.listeners.get("install")({ waitUntil: (promise) => { installPromise = promise; } });
  await installPromise;

  assert.equal(CURRENT_CACHE_VERSION, "v80");
  assert.ok(CURRENT_SHELL_CACHE.length > 0);
  assert.ok(CURRENT_STATIC_CACHE.length > 0);
  assert.match(workerSource, /"\/static\/theme-init\.js"/);
  assert.match(workerSource, /"\/static\/runtime-config\.js"/);
  assert.match(workerSource, /"\/static\/theme-init\.js\?v=phase6d1"/);
  assert.match(workerSource, /"\/static\/runtime-config\.js\?v=phase6d1"/);
  const cacheableStart = workerSource.indexOf("function isCacheableApiRequest");
  const cacheableEnd = workerSource.indexOf("function isAiOnlyApiRequest", cacheableStart);
  const cacheableBody = workerSource.slice(cacheableStart, cacheableEnd);
  assert.doesNotMatch(cacheableBody, /\/api\/map-studies/);
  assert.doesNotMatch(cacheableBody, /\/api\/map-notes/);
});

test("research shell assets use refreshed cache keys so stale Safari and PWA caches cannot keep old research UI", () => {
  for (const asset of [
    "/static/style.css?v=20261225reader2",
    "/static/styles/companion.css?v=20261224phase6f1",
    "/static/htmx-search.js?v=20261225reader2",
    "/static/companion-history.js?v=20261224safari1",
    "/static/narrative-explorer.js?v=20261225researchcat1",
    "/static/unified-research-library.js?v=20261224phase6f1",
    "/static/research-trail-reader.js?v=20261224safari1",
    "/static/resource-router.js?v=20261225researchcat1",
    "/static/companion-discoveries.js?v=20261224phase6f1",
    "/static/study-companion.js?v=20261224phase6f1",
  ]) {
    assert.equal(workerSource.includes(`"${asset}"`), true, `service worker is missing ${asset}`);
  }
  for (const stale of [
    "/static/styles/companion.css?v=phase5d6",
    "/static/resource-router.js?v=phase5d6",
    "/static/research-trail-reader.js?v=phase5d6",
    "/static/study-companion.js?v=phase5d6",
    "/static/unified-research-library.js?v=phase5d6",
    "/static/companion-discoveries.js?v=20261219research2",
  ]) {
    assert.equal(workerSource.includes(stale), false, `service worker still precaches stale ${stale}`);
  }
  assert.equal(
    read("bhf_web/static/style.css").includes("./styles/companion.css?v=20261224phase6f1"),
    true,
    "style.css is missing the refreshed companion stylesheet key",
  );
  const shellVersions = {
    "/style.css": "20261225reader2",
    "/htmx-search.js": "20261225reader2",
    "/companion-history.js": "20261224safari1",
    "/narrative-explorer.js": "20261225researchcat1",
    "/unified-research-library.js": "20261224phase6f1",
    "/research-trail-reader.js": "20261224safari1",
    "/resource-router.js": "20261225researchcat1",
    "/companion-discoveries.js": "20261224phase6f1",
    "/study-companion.js": "20261224phase6f1",
  };
  for (const [asset, version] of Object.entries(shellVersions)) {
    const expected = `static_asset('${asset}') }}?v=${version}`;
    assert.equal(indexSource.includes(expected), true, `shell is missing ${asset} cache key`);
  }
});

test("templates do not rely on inline executable scripts or inline event handlers", () => {
  for (const [name, source] of [
    ["index.html", indexSource],
    ["archaeology.html", archaeologySource],
    ["naked_bible_editorial_preview.html", previewSource],
  ]) {
    const withoutComments = source
      .replace(/\{#[\s\S]*?#\}/g, "")
      .replace(/<!--[\s\S]*?-->/g, "");
    const scriptTags = [...withoutComments.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)];
    for (const [, attributes] of scriptTags) {
      const hasExternalSource = /\bsrc\s*=/.test(attributes);
      const isJsonData = /\btype\s*=\s*["']application\/json["']/.test(attributes);
      assert.equal(hasExternalSource || isJsonData, true, `${name} has an executable inline script: ${attributes}`);
    }
    assert.doesNotMatch(withoutComments, /<[^>]*\son(?:click|error|load|change|input|submit|keydown|keyup|focus|blur|mouseover|mouseout|scroll|resize)\s*=/i, name);
  }

  assert.match(indexSource, /static_asset\('\/theme-init\.js'\)/);
  assert.match(indexSource, /static_asset\('\/runtime-config\.js'\)/);
  assert.match(indexSource, /id="BHFRuntimeConfig" type="application\/json"/);
  assert.doesNotMatch(indexSource, /window\.BHFRuntimeConfig\s*=\s*\{\{/);
  assert.match(archaeologySource, /static_asset\('\/runtime-config\.js'\)/);
  assert.match(previewSource, /\/static\/theme-init\.js\?v=phase6d1/);
  assert.match(themeInitSource, /dataset\.theme/);
  assert.match(runtimeConfigSource, /JSON\.parse\(node\.textContent/);
  assert.match(runtimeConfigSource, /window\.BHFRuntimeConfig = payload\.config \|\| \{\}/);
});

test("runtime config loader parses the JSON data block and fails closed on invalid content", () => {
  const sandbox = {
    window: {},
    document: {
      getElementById: () => ({
        textContent: JSON.stringify({ config: { backendMode: "remote", apiBaseUrl: "https://backend.example.com" }, testMode: true }),
      }),
    },
  };
  vm.runInNewContext(runtimeConfigSource, sandbox);
  assert.deepEqual(JSON.parse(JSON.stringify(sandbox.window.BHFRuntimeConfig)), {
    backendMode: "remote",
    apiBaseUrl: "https://backend.example.com",
  });
  assert.equal(sandbox.window.BHFTestMode, true);

  const brokenSandbox = {
    window: { BHFRuntimeConfig: { stale: true } },
    document: { getElementById: () => ({ textContent: "{not-json" }) },
  };
  vm.runInNewContext(runtimeConfigSource, brokenSandbox);
  assert.deepEqual(JSON.parse(JSON.stringify(brokenSandbox.window.BHFRuntimeConfig)), {});
  assert.equal(brokenSandbox.window.BHFTestMode, false);
});

test("archaeology images do not use inline error handlers", () => {
  assert.doesNotMatch(htmxSource, /\sonerror\s*=/i);
  assert.match(htmxSource, /data-archaeology-media-image/);
  assert.match(htmxSource, /addEventListener\("error", markFailed, \{once: true\}\)/);
});

test("catalogue rendering treats episode text as text and rejects unsafe link schemes", async () => {
  class FakeNode {
    constructor(tagName) {
      this.tagName = String(tagName || "div").toUpperCase();
      this.children = [];
      this.attributes = {};
      this.value = "";
      this._text = "";
      this.listeners = {};
      this.parentElement = null;
    }
    get textContent() {
      return this._text + this.children.map((child) => (typeof child === "string" ? child : child.textContent)).join("");
    }
    set textContent(value) {
      this._text = String(value ?? "");
      this.children = [];
    }
    set href(value) {
      this.attributes.href = String(value);
    }
    get href() {
      return this.attributes.href || "";
    }
    set target(value) {
      this.attributes.target = String(value);
    }
    set rel(value) {
      this.attributes.rel = String(value);
    }
    setAttribute(name, value) {
      this.attributes[name] = String(value);
    }
    addEventListener(name, callback) {
      (this.listeners[name] ||= []).push(callback);
    }
    append(...nodes) {
      for (const node of nodes) {
        if (typeof node === "string") this.children.push(node);
        else if (node) {
          node.parentElement = this;
          this.children.push(node);
        }
      }
    }
    replaceChildren(...nodes) {
      this._text = "";
      this.children = [];
      this.append(...nodes);
    }
  }

  const elements = {
    "#episodes": new FakeNode("ol"),
    "#search": new FakeNode("input"),
    "#contributor": new FakeNode("select"),
    "#count": new FakeNode("p"),
    "return-scripture": new FakeNode("a"),
  };
  const document = {
    querySelector: (selector) => elements[selector],
    getElementById: (id) => elements[id],
    createElement: (tag) => new FakeNode(tag),
  };
  const fetch = async () => ({
    ok: true,
    async json() {
      return {
        episodes: [{
          episode_number: 1,
          title: "Naked Bible 1: <img src=x onerror=alert(1)>",
          episode_url: "javascript:alert(1)",
          transcript_url: "https://example.com/transcript",
          catalogue_status: "catalogue_only",
        }],
      };
    },
  });
  vm.runInNewContext(catalogSource, { document, fetch, Promise, Set, console });
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));

  const rows = elements["#episodes"].children;
  assert.equal(rows.length, 1);
  const rowText = rows[0].textContent;
  assert.match(rowText, /<img src=x onerror=alert\(1\)>/);
  const links = [];
  const visit = (node) => {
    if (!node || typeof node !== "object") return;
    if (node.tagName === "A") links.push(node);
    node.children.forEach(visit);
  };
  visit(rows[0]);
  assert.equal(links.some((link) => link.href.startsWith("javascript:")), false);
  assert.equal(links.some((link) => link.href === "https://example.com/transcript"), true);
});
