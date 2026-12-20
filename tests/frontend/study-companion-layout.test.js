const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const template = fs.readFileSync(
  path.resolve(__dirname, "../../bhf_web/templates/index.html"),
  "utf8",
);
const commentary = fs.readFileSync(
  path.resolve(__dirname, "../../bhf_web/static/commentary.js"),
  "utf8",
);
const companionStyles = fs.readFileSync(
  path.resolve(__dirname, "../../bhf_web/static/styles/companion.css"),
  "utf8",
);


function sectionWithAttribute(source, attribute) {
  const opening = new RegExp(`<section\\b[^>]*${attribute}[^>]*>`, "i").exec(source);
  assert.ok(opening, `expected a section with ${attribute}`);
  const start = opening.index;
  const tags = /<\/?section\b[^>]*>/gi;
  tags.lastIndex = start;
  let depth = 0;
  let match;
  while ((match = tags.exec(source))) {
    if (/^<\//.test(match[0])) depth -= 1;
    else depth += 1;
    if (depth === 0) return source.slice(start, tags.lastIndex);
  }
  assert.fail(`expected a closing section for ${attribute}`);
}


test("Study Companion puts personal actions before its reserved Tyndale slot", () => {
  const overview = sectionWithAttribute(template, "data-companion-overview");
  const actions = overview.indexOf("companion-overview-actions");
  const tyndaleSlot = overview.indexOf("data-companion-tyndale-card-slot");
  const deeper = overview.indexOf("data-companion-dig-deeper");

  assert.ok(actions >= 0 && actions < tyndaleSlot);
  assert.ok(tyndaleSlot < deeper);
  assert.match(overview, /data-companion-tyndale-card-slot[^>]*aria-label="Tyndale passage notes"/);
  assert.doesNotMatch(overview, /data-ask-bhf|companion-ask-card/);
  assert.equal([...overview.matchAll(/data-testid="companion-narrative-explorer"/g)].length, 1);
  assert.doesNotMatch(overview.slice(actions, tyndaleSlot), /data-testid="companion-narrative-explorer"/);
  assert.match(overview, /data-testid="companion-narrative-explorer"[^>]*aria-label="Start here: Explore the narrative for the selected passage"/);
});


test("the Tyndale card exposes a named heading, live status, and full workspace action", () => {
  assert.match(commentary, /title\.textContent = "Tyndale Study Notes"/);
  assert.match(commentary, /card\.setAttribute\("aria-labelledby", "companion-tyndale-title"\)/);
  assert.match(commentary, /status\.setAttribute\("role", "status"\)/);
  assert.match(commentary, /status\.setAttribute\("aria-live", "polite"\)/);
  assert.match(commentary, /button\.textContent = "Open full Tyndale workspace"/);
  assert.match(commentary, /openWorkspaceTab\?\.\("commentary"\)/);
});


test("Tyndale card styles wrap note text and keep native disclosures free of nested scrolling", () => {
  const cardRule = /\.companion-tyndale-card\s*\{([^}]*)\}/.exec(companionStyles);
  assert.ok(cardRule, "expected a first-class Tyndale card rule");
  assert.match(cardRule[1], /min-width:\s*0/);
  assert.match(cardRule[1], /overflow-wrap:\s*anywhere/);
  assert.doesNotMatch(cardRule[1], /overflow-y\s*:/);
  assert.match(companionStyles, /\.tyndale-note-details\s+summary[\s\S]*?min-height:\s*44px/);
  assert.match(companionStyles, /@media\s*\(max-width:\s*680px\)[\s\S]*?\.companion-tyndale-card/);
});


test("passage overview keeps only the two primary research entries and hides the Explore BHF catalog", () => {
  const overview = sectionWithAttribute(template, "data-companion-overview");
  const deeper = sectionWithAttribute(template, "data-companion-dig-deeper");
  const primaryStart = deeper.indexOf('data-companion-primary-research');
  const catalogueStart = deeper.indexOf('data-companion-explore-catalogue');
  const primary = deeper.slice(primaryStart, catalogueStart);
  const narrative = deeper.indexOf('data-testid="companion-narrative-explorer"');
  const places = deeper.indexOf('data-companion-resource="places_locations"');

  assert.ok(narrative >= 0 && narrative < places);
  assert.equal([...primary.matchAll(/class="companion-narrative-card(?:\s|")/g)].length, 2);
  assert.equal([...deeper.matchAll(/data-companion-resource="places_locations"/g)].length, 1);
  assert.match(deeper, /<strong>Places &amp; Locations<\/strong>/);
  assert.match(deeper, /Explore biblical places, geography, maps, and journeys connected to this passage\./);
  assert.doesNotMatch(deeper, /Did You Know\?|data-companion-locations-section|data-companion-discoveries-section|data-companion-land-section|data-companion-entities-section|People &amp; Places/);
  assert.match(deeper, /\{% if runtime_config\.narrativeExplorerEnabled %\}[\s\S]*?data-testid="companion-narrative-explorer"[\s\S]*?\{% endif %\}/);
  assert.doesNotMatch(primary, /data-companion-recommended|data-companion-deeper|Research tools|Advanced research workspaces/i);
  assert.doesNotMatch(deeper, /data-companion-category|companion-category-grid|Explore by category|Biblical Geography/);
  assert.match(overview, /data-companion-explore-catalogue[^>]*hidden/);
  assert.match(overview, /data-companion-recommended/);
  assert.match(overview, /data-companion-deeper/);
  assert.match(overview, /data-companion-research-fallback/);
  assert.doesNotMatch(overview, /data-companion-resource="word_study"/);
});


test("sparse discovery controls actually hide when the hidden attribute is set", () => {
  assert.match(template, /class="companion-overview-actions" data-companion-discovery-empty-actions hidden/);
  assert.match(companionStyles, /\.companion-overview-actions\[hidden\][\s\S]*?display:\s*none/);
  assert.match(companionStyles, /\.companion-overview-actions\s+\[hidden\][\s\S]*?display:\s*none/);
});


test("research collection cards keep spacing and wrap long text", () => {
  const gridRule = /\.companion-resource-grid\s*\{([^}]*)\}/.exec(companionStyles);
  assert.ok(gridRule, "expected a research resource grid rule");
  assert.match(gridRule[1], /gap:\s*12px/);
  const cardRule = /\.companion-resource-card,\s*\.companion-resource-row\s*\{([^}]*)\}/.exec(companionStyles);
  assert.ok(cardRule, "expected a shared research card rule");
  assert.match(cardRule[1], /min-width:\s*0/);
  assert.match(cardRule[1], /overflow-wrap:\s*anywhere/);
  assert.match(companionStyles, /\.companion-resource-card:focus-visible[\s\S]*?outline:\s*3px solid/);
});
