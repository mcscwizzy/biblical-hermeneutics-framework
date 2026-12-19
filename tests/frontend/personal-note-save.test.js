const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const source = fs.readFileSync("bhf_web/static/htmx-study-panels.js", "utf8");

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return {promise, resolve, reject};
}

function fixture() {
  const saves = [];
  const status = {textContent: ""};
  const body = {value: "Original writing", focus() {}};
  const ids = {value: "source-a"};
  const id = {value: ""};
  const hear = {dataset: {}, addEventListener(_name, callback) { this.click = callback; }};
  const editor = {
    hidden: false,
    elements: {id, body, canonical_object_ids: ids},
    querySelector(selector) { return selector === "[data-insert-hear-template]" ? hear : null; },
    reset() { body.value = ""; ids.value = ""; id.value = ""; },
  };
  const document = {
    addEventListener() {},
    querySelector(selector) {
      if (selector === "#note-editor") return editor;
      if (selector === "#note-editor [name='body']") return body;
      if (selector === "[data-note-save-status]") return status;
      if (selector === "#note-reference") return {textContent: ""};
      return null;
    },
    querySelectorAll() { return []; },
  };
  const window = {
    setTimeout() { return 1; },
    clearTimeout() {},
    BHFStudyCompanion: {showPersonalResource() {}},
  };
  const context = {
    document,
    window,
    console,
    Promise,
    CustomEvent: class {},
    requestJson(_url, options) {
      const request = deferred();
      saves.push({...request, payload: JSON.parse(options.body), options});
      return request.promise;
    },
    canonicalObjectIdsFromInput(value) { return value.split(",").map((part) => part.trim()).filter(Boolean); },
    setNoteSaveStatus,
    activateAppSection() {},
    activateWorkspaceTab() {},
    getCanonicalObjectIdsFromAnswerPanel() { return []; },
    activeLiveAnswerPanel: null,
    canonicalObjectIdsToString(value) { return value.join(", "); },
    formatReference(book, chapter, start, end) { return book ? `${book} ${chapter}:${start}-${end}` : "Standalone note"; },
    refreshNoteReferenceActions() {},
  };
  function setNoteSaveStatus(message) { status.textContent = message; }
  vm.runInNewContext(source, context, {filename: "htmx-study-panels.js"});
  context.noteContext = {
    id: "note-1", book: "Isaiah", chapter: 6, start_verse: 1, end_verse: 8,
    selected_text: "Selected verses", canonical_object_ids: ["source-a"],
  };
  context.noteEditorSession = 1;
  context.currentChapter = null;
  context.currentSelection = null;
  context.notesView = "passage";
  context.notePendingOpen = undefined;
  context.noteDraftDirty = true;
  return {context, saves, status, body, ids, id, editor, hear};
}

async function settle() {
  await new Promise((resolve) => setImmediate(resolve));
}

test("new body edits during a pending save remain dirty and save next", async () => {
  const f = fixture();
  const first = f.context.persistCurrentNote();
  f.body.value = "Newer writing";
  f.context.markNoteDraftChanged();
  f.saves[0].resolve({id: "note-1", body: "Original writing", canonical_object_ids: ["source-a"]});
  await first;
  await settle();
  assert.equal(f.context.noteDraftDirty, true);
  f.context.persistCurrentNote();
  assert.equal(f.saves.length, 2);
  assert.equal(f.saves[1].payload.body, "Newer writing");
  f.saves[1].resolve({id: "note-1"});
  await settle();
});

test("older save response cannot restore stale passage or canonical links", async () => {
  const f = fixture();
  const first = f.context.persistCurrentNote();
  f.context.noteContext.book = "John";
  f.context.noteContext.chapter = 3;
  f.context.noteContext.start_verse = 16;
  f.context.noteContext.end_verse = 16;
  f.context.noteContext.canonical_object_ids = ["source-b"];
  f.ids.value = "source-b";
  f.context.markNoteDraftChanged();
  f.saves[0].resolve({id: "note-1", book: "Isaiah", chapter: 6, canonical_object_ids: ["source-a"]});
  await first;
  await settle();
  assert.equal(f.context.noteContext.book, "John");
  assert.deepEqual(Array.from(f.context.noteContext.canonical_object_ids), ["source-b"]);
  f.context.persistCurrentNote();
  assert.equal(f.saves[1].payload.book, "John");
  f.saves[1].resolve({id: "note-1"});
  await settle();
});

test("close during failed save preserves draft and waits for explicit retry", async () => {
  const f = fixture();
  const first = f.context.persistCurrentNote({close: true});
  f.saves[0].reject(new Error("Offline"));
  await first;
  await settle();
  assert.equal(f.editor.hidden, false);
  assert.equal(f.body.value, "Original writing");
  assert.match(f.status.textContent, /Retry save/);
  assert.equal(f.saves.length, 1);
  const retry = f.context.persistCurrentNote({close: true});
  assert.equal(f.saves.length, 2);
  f.saves[1].resolve({id: "note-1"});
  await retry;
  await settle();
  assert.equal(f.editor.hidden, true);
});

test("a note switch waits for the pending save before opening the next note", async () => {
  const f = fixture();
  const first = f.context.persistCurrentNote();
  f.context.openNoteEditor({id: "note-2", book: "John", chapter: 1, start_verse: 1, end_verse: 1, body: "Second"});
  assert.equal(f.context.noteContext.id, "note-1");
  f.saves[0].resolve({id: "note-1"});
  await first;
  await settle();
  assert.equal(f.context.noteContext.id, "note-2");
  assert.equal(f.body.value, "Second");
});

test("HEAR prompts append to existing writing only once", () => {
  const f = fixture();
  f.context.openNoteEditor({id: "note-1", book: "Isaiah", chapter: 6, start_verse: 1, end_verse: 8, body: "Keep this paragraph."});
  f.hear.click();
  const afterFirst = f.body.value;
  f.hear.click();
  assert.match(afterFirst, /^Keep this paragraph\./);
  assert.equal((f.body.value.match(/Highlight — What passage stands out\?/g) || []).length, 1);
});

test("filtered note count survives chapter reload", async () => {
  const f = fixture();
  const count = {textContent: ""};
  const list = {innerHTML: "", replaceChildren() {}, appendChild() {}};
  const query = {value: "john 3"};
  const notes = [{id: "a", book: "John", chapter: 3, start_verse: 16, end_verse: 16, body: "Light"}];
  f.context.document.querySelector = (selector) => {
    if (selector === "#notes-list") return list;
    if (selector === "#notes-count") return count;
    if (selector === "[data-notes-search]") return query;
    return null;
  };
  f.context.document.createElement = () => ({dataset: {}, classList: {add() {}}, appendChild() {}, addEventListener() {}});
  f.context.currentSelection = {startVerse: 1, endVerse: 20};
  f.context.currentChapter = {book: "John", chapter: 3};
  f.context.currentNotes = notes;
  f.context.requestJson = async () => ({notes});
  f.context.applyVerseStateIndicatorsToReader = () => {};
  await f.context.loadNotes("John", 3);
  assert.equal(count.textContent, "1");
});
