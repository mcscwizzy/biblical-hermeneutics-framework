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


test("Study Companion groups passage actions, Study Notes, and Dig Deeper in that order", () => {
  const overview = sectionWithAttribute(template, "data-companion-overview");
  const actions = overview.indexOf("companion-passage-actions");
  const studyNotes = overview.indexOf("companion-study-notes");
  const tyndaleSlot = overview.indexOf("data-companion-tyndale-card-slot");
  const deeper = overview.indexOf("companion-dig-deeper");

  assert.ok(actions >= 0 && actions < studyNotes);
  assert.ok(studyNotes < tyndaleSlot && tyndaleSlot < deeper);
  assert.match(overview, /data-companion-tyndale-card-slot[^>]*aria-label="Tyndale Study Notes"/);
  for (const action of ["Note", "Highlight", "Save Passage", "Compare Translations"]) assert.ok(overview.includes(action));
  assert.doesNotMatch(overview, /data-ask-bhf|companion-ask-card/);
  assert.equal([...overview.matchAll(/data-testid="companion-narrative-explorer"/g)].length, 1);
  assert.match(overview, /data-testid="companion-narrative-explorer"[^>]*aria-label="Open Dig Deeper for the selected passage"/);
});


test("resource detail host is a sibling of the hidden overview", () => {
  const overview = sectionWithAttribute(template, "data-companion-overview");
  const resourceHost = sectionWithAttribute(template, "data-companion-resource-host");
  assert.doesNotMatch(overview, /data-companion-resource-host/);
  assert.ok(template.indexOf(overview) < template.indexOf(resourceHost));
  assert.match(template, /data-companion-overview[\s\S]*?<\/section>\s*<section class="companion-resource-host"/);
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


test("Dig Deeper presents six Narrative Explorer subjects and Explore exposes library subjects", () => {
  const overview = sectionWithAttribute(template, "data-companion-overview");
  const deeper = sectionWithAttribute(template, "data-companion-dig-deeper");
  const subjects = /<nav\b[^>]*aria-label="Dig Deeper subjects"[^>]*>[\s\S]*?<\/nav>/.exec(deeper)?.[0] || "";
  assert.ok(subjects, "expected the Dig Deeper subject navigation");
  const subjectIds = [...subjects.matchAll(/data-companion-category="([^"]+)"/g)].map((match) => match[1]);
  assert.deepEqual(subjectIds, [
    "biblical_narrative", "archaeology_ancient_history", "biblical_geography",
    "divine_council_cosmic_geography", "themes_biblical_connections", "people_events_relationships",
  ]);
  assert.match(deeper, /Archaeology &amp; Ancient History/);
  assert.match(deeper, /Biblical Geography/);
  assert.match(deeper, /Divine Council &amp; Cosmic Geography/);
  assert.match(deeper, /Themes &amp; Biblical Connections/);
  assert.match(deeper, /People, Events &amp; Relationships/);
  assert.doesNotMatch(deeper, /Tyndale Companion|Explore the Narrative|Places &amp; Locations/);
  assert.match(deeper, /\{% if runtime_config\.narrativeExplorerEnabled %\}[\s\S]*?data-testid="companion-narrative-explorer"[\s\S]*?\{% endif %\}/);
  assert.match(overview, /data-companion-explore-catalogue[^>]*hidden/);
  const companionScript = fs.readFileSync(path.resolve(__dirname, "../../bhf_web/static/study-companion.js"), "utf8");
  const researchLibrary = fs.readFileSync(path.resolve(__dirname, "../../bhf_web/static/unified-research-library.js"), "utf8");
  const resourceRouter = fs.readFileSync(path.resolve(__dirname, "../../bhf_web/static/resource-router.js"), "utf8");
  for (const label of ["Archaeology & Ancient History", "Biblical Geography", "Tyndale Study Notes", "Naked Bible Podcast episode catalogue"]) {
    assert.ok(`${companionScript}\n${researchLibrary}`.includes(label));
  }
  assert.match(companionScript, /\["language_text", "Language & Text"/);
  assert.match(researchLibrary, /episode catalogue entries do not imply a research observation/);
  assert.match(researchLibrary, /request failed; matching records may be missing/);
  assert.match(resourceRouter, /librariesHeading\.textContent = "Collections and tools"/);
  assert.match(companionScript, /General Research & Hermeneutical Principles/);
});


test("primary navigation exposes exactly four destinations in DOM and focus order", () => {
  const dock = /<nav\b[^>]*data-app-dock[^>]*>[\s\S]*?<\/nav>/.exec(template)?.[0] || "";
  assert.ok(dock, "expected the primary navigation dock");
  const groups = [...dock.matchAll(/<section class="app-dock-group" aria-label="([^"]+)"/g)].map((match) => match[1]);
  const items = [...dock.matchAll(/data-app-section="([^"]+)"/g)].map((match) => match[1]);
  assert.deepEqual(groups, ["Bible", "My Study", "Explore", "More"]);
  assert.deepEqual(items, ["bible", "notes", "explore"]);
  assert.equal([...dock.matchAll(/data-reader-controls-trigger/g)].length, 1);
  assert.doesNotMatch(dock, /data-app-section="(?:studies|archaeology)"/);
  assert.doesNotMatch(companionStyles, /\.app-dock[^\n]*nth-child/);
  for (const item of ["app-dock-bible", "app-dock-notes", "app-dock-explore", "reader-controls-trigger"]) {
    assert.match(dock, new RegExp(`data-testid="${item}"`));
  }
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
