const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.resolve(__dirname, "../..");
const read = (relative) => fs.readFileSync(path.join(root, relative), "utf8");

test("Study Companion requests local preview drafts separately with no-store", () => {
  const source = read("bhf_web/static/study-companion.js");
  const template = read("bhf_web/templates/index.html");
  assert.match(source, /runtime\.editorialPreviewEnabled !== true/);
  assert.match(source, /editorial-preview\/passages\?/);
  assert.match(source, /cache: "no-store"/);
  assert.match(template, /Draft observations are not publication eligible/);
});

test("draft details use the local endpoint only when the explicit preview gate and source are present", () => {
  const source = read("bhf_web/static/resource-router.js");
  assert.match(source, /detailSource === "editorial_preview"[\s\S]*?editorialPreviewEnabled === true/);
  assert.match(source, /editorial-preview\/observations/);
  assert.match(source, /api\/research\/naked-bible\/observations/);
  assert.match(source, /const endpoint = previewRequested[\s\S]*?\? `\/api\/research\/naked-bible\/editorial-preview\/observations/);
  assert.match(source, /appendDiscoveryField\(body, "Episode"/);
  assert.match(source, /Draft research trail context/);
});

test("passage preview uses the complete uncapped local result collection and exact metadata domains", () => {
  const router = read("bhf_web/static/resource-router.js");
  const start = router.indexOf("async function renderNakedBiblePassagePreview");
  const preview = router.slice(start, router.indexOf("function renderCanonicalDetail", start));
  assert.match(preview, /editorial-preview\/passages\?/);
  assert.match(preview, /payload\.observations/);
  assert.doesNotMatch(preview, /observations\.slice\(0,\s*\d+\)/);
  assert.match(preview, /observation\.research_domain/);
  assert.match(preview, /Research domain not recorded/);
  assert.match(preview, /dataset\.companionDetailSource = "editorial_preview"/);
});

test("service worker bypasses local preview pages and data", () => {
  const source = read("bhf_web/static/sw.js");
  assert.match(source, /Editorial preview data and its local-only page must never enter offline caches/);
  assert.match(source, /requestUrl\.pathname === "\/research\/naked-bible\/editorial-preview"/);
  assert.match(source, /requestUrl\.pathname\.startsWith\("\/api\/research\/naked-bible\/editorial-preview\/"\)/);
  assert.match(source, /fetch\(event\.request, \{cache: "no-store"\}\)/);
});
