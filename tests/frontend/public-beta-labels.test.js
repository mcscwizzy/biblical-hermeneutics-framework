const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const catalogSource = fs.readFileSync(
  path.resolve(__dirname, "../../bhf_web/static/naked-bible-catalog.js"),
  "utf8",
);

test("catalogue labels distinguish reviewed research, AI-assisted beta, and catalogue-only episodes", () => {
  assert.match(catalogSource, /reviewed_research_available"\) return "Reviewed research available"/);
  assert.match(
    catalogSource,
    /public_beta_research_available"\) return "Public beta research available · AI-assisted and not formally reviewed scholarship"/,
  );
  assert.match(catalogSource, /return "Catalogue only · no public research observations"/);
});
