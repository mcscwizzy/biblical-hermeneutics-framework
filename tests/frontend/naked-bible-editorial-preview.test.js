const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.resolve(__dirname, "../..");
const read = (relative) => fs.readFileSync(path.join(root, relative), "utf8");

test("Study Companion requests local preview drafts separately with no-store", () => {
  const source = read("bhf_web/static/study-companion.js");
  assert.match(source, /runtime\.editorialPreviewEnabled !== true/);
  assert.match(source, /editorial-preview\/passages\?/);
  assert.match(source, /cache: "no-store"/);
  assert.match(source, /not publication eligible/);
});

test("draft detail uses the existing Naked Bible detail view and public fallback", () => {
  const source = read("bhf_web/static/resource-router.js");
  assert.match(source, /editorial-preview\/observations/);
  assert.match(source, /api\/research\/naked-bible\/observations/);
  assert.match(source, /Draft research trail context/);
});

test("service worker bypasses local preview pages and data", () => {
  const source = read("bhf_web/static/sw.js");
  assert.match(source, /Editorial preview data and its local-only page must never enter offline caches/);
  assert.match(source, /requestUrl\.pathname === "\/research\/naked-bible\/editorial-preview"/);
  assert.match(source, /requestUrl\.pathname\.startsWith\("\/api\/research\/naked-bible\/editorial-preview\/"\)/);
  assert.match(source, /fetch\(event\.request, \{cache: "no-store"\}\)/);
});
