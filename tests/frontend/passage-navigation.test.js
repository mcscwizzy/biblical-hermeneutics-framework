const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const navigation = require(
  path.resolve(__dirname, "../../bhf_web/static/reader-navigation.js"),
);

const BOOK_CHAPTERS = {
  18: 150,
  38: 4,
  42: 21,
  61: 5,
  62: 1,
  63: 1,
  64: 1,
  65: 22,
};
const BOOKS = navigation.CANONICAL_BOOKS.map((name, index) => ({
  name,
  chapters: BOOK_CHAPTERS[index] ?? 50,
}));

test("direct passage references parse common, abbreviated, and numbered formats", () => {
  const cases = [
    ["John 3:16", "John", 3, 16, null, "John 3:16"],
    ["Jn 3:16", "John", 3, 16, null, "John 3:16"],
    ["Isaiah 6:1–8", "Isaiah", 6, 1, 8, "Isaiah 6:1-8"],
    ["Isa 6", "Isaiah", 6, null, null, "Isaiah 6"],
    ["1 Cor 13:4–7", "1 Corinthians", 13, 4, 7, "1 Corinthians 13:4-7"],
    ["2 Samuel 7:12-16", "2 Samuel", 7, 12, 16, "2 Samuel 7:12-16"],
    ["1 Samuel 28", "1 Samuel", 28, null, null, "1 Samuel 28"],
    ["Psalm 23", "Psalms", 23, null, null, "Psalms 23"],
    ["Revelation 1", "Revelation", 1, null, null, "Revelation 1"],
    ["3 John 1:2", "3 John", 1, 2, null, "3 John 1:2"],
    ["Ps 119:105", "Psalms", 119, 105, null, "Psalms 119:105"],
    ["Song of Songs 2:1", "Song of Songs", 2, 1, null, "Song of Songs 2:1"],
    ["I Corinthians 13", "1 Corinthians", 13, null, null, "1 Corinthians 13"],
  ];
  for (const [query, book, chapter, verseStart, verseEnd, reference] of cases) {
    const parsed = navigation.parsePassageReference(query, {books: BOOKS});
    assert.equal(parsed.ok, true, `${query}: ${parsed.error}`);
    assert.equal(parsed.book, book, query);
    assert.equal(parsed.chapter, chapter, query);
    assert.equal(parsed.verseStart, verseStart, query);
    assert.equal(parsed.verseEnd, verseEnd, query);
    assert.equal(parsed.reference, reference, query);
  }
});

test("invalid and unsupported references return helpful errors without truncating ranges", () => {
  const cases = [
    ["", "empty"],
    ["Jhon 3:16", "unknown_book"],
    ["NoSuchBook 1:1", "unknown_book"],
    ["John 99:1", "chapter_out_of_range"],
    ["Jude 2:1", "chapter_out_of_range"],
    ["John 3:16-4:2", "cross_chapter_range"],
    ["Isaiah 6-8", "chapter_range"],
    ["John 3:20-16", "invalid_range"],
    ["John 3:16-4", "invalid_range"],
    ["love one another", "not_reference"],
  ];
  for (const [query, reason] of cases) {
    const parsed = navigation.parsePassageReference(query, {books: BOOKS});
    assert.equal(parsed.ok, false, query);
    assert.equal(parsed.reason, reason, `${query}: ${parsed.error}`);
    assert.ok(parsed.error && parsed.error.length > 8, query);
  }
});

test("passage references are distinguished from ordinary Scripture search queries", () => {
  for (const reference of [
    "John 3:16",
    "Jn 3:16",
    "Isaiah 6:1–8",
    "Isa 6",
    "1 Cor 13:4–7",
    "Psalm 23",
    "Revelation 1",
    "Jhon 3:16",
    "John 3:16,18",
  ]) {
    assert.equal(navigation.looksLikePassageReference(reference), true, reference);
  }
  for (const query of [
    "beginning",
    "love one another",
    "living sacrifice",
    "In the beginning was the Word",
    "Psalm",
    "John",
    "commandments 10",
    "love 1",
    "faith 2",
    "Psalm 23 shepherd",
  ]) {
    assert.equal(navigation.looksLikePassageReference(query), false, query);
  }
});

test("recent passages exclude nonconsecutive verse sets instead of widening ranges", () => {
  let list = navigation.recordRecentPassage(
    [],
    {book: "John", chapter: 3, verseStart: 16, verseEnd: 18, selectedVerses: [16, 18]},
    6,
    () => "t1",
  );
  assert.deepEqual(list, []);

  list = navigation.recordRecentPassage(
    list,
    {book: "John", chapter: 3, verseStart: 16, verseEnd: 18, selectedVerses: [16, 17, 18]},
    6,
    () => "t2",
  );
  assert.equal(list.length, 1);
  assert.equal(list[0].reference, "John 3:16-18");

  const normalized = navigation.normalizeRecentPassages([
    {
      book: "John",
      chapter: 3,
      verseStart: 16,
      verseEnd: 18,
      selectedVerses: [16, 18],
      reference: "John 3:16-18",
    },
  ]);
  assert.deepEqual(normalized, []);
});

test("recent passages deduplicate, move to the front, and stay bounded", () => {
  let nowValue = 1000;
  const now = () => `t${nowValue++}`;
  let list = [];
  list = navigation.recordRecentPassage(list, {book: "John", chapter: 3, verseStart: 16}, 4, now);
  list = navigation.recordRecentPassage(list, {book: "Psalms", chapter: 23}, 4, now);
  list = navigation.recordRecentPassage(list, {book: "John", chapter: 3, verseStart: 16}, 4, now);
  assert.deepEqual(list.map((entry) => entry.reference), ["John 3:16", "Psalms 23"]);
  assert.equal(list[0].updatedAt, "t1002");

  for (let chapter = 1; chapter <= 6; chapter += 1) {
    list = navigation.recordRecentPassage(list, {book: "Genesis", chapter}, 4, now);
  }
  assert.equal(list.length, 4);
  assert.deepEqual(list.map((entry) => entry.reference), [
    "Genesis 6",
    "Genesis 5",
    "Genesis 4",
    "Genesis 3",
  ]);

  const normalized = navigation.normalizeRecentPassages(
    [
      {book: "John", chapter: 3, verseStart: 16},
      {book: "John", chapter: 3, verseStart: 16},
      {book: "", chapter: 1},
      {book: "Psalms", chapter: 23},
    ],
    4,
  );
  assert.deepEqual(normalized.map((entry) => entry.reference), ["John 3:16", "Psalms 23"]);
});

test("reader navigation wiring, recent row, testament groups, and cache version stay aligned", () => {
  const script = fs.readFileSync(
    path.resolve(__dirname, "../../bhf_web/static/htmx-lite.js"),
    "utf8",
  );
  const searchScript = fs.readFileSync(
    path.resolve(__dirname, "../../bhf_web/static/htmx-search.js"),
    "utf8",
  );
  const template = fs.readFileSync(
    path.resolve(__dirname, "../../bhf_web/templates/index.html"),
    "utf8",
  );
  const worker = fs.readFileSync(
    path.resolve(__dirname, "../../bhf_web/static/sw.js"),
    "utf8",
  );
  assert.match(script, /function parsePassageReference\(/);
  assert.match(script, /async function openPassageReference\(/);
  assert.match(script, /async function navigateFromReference\(/);
  assert.match(script, /recordRecentPassage/);
  assert.match(script, /bhf-recent-passages/);
  assert.match(script, /restoreSavedReaderLocation/);
  assert.match(script, /verseOffset/);
  assert.match(script, /function normalizeReaderVerseOffset\(/);
  assert.match(script, /readerNavigationToken/);
  const navigateFromReferenceSource = script.slice(
    script.indexOf("async function navigateFromReference("),
    script.indexOf("async function openPassageReference("),
  );
  assert.ok(navigateFromReferenceSource);
  assert.doesNotMatch(navigateFromReferenceSource, /openNewReaderTab\(/);
  assert.match(searchScript, /looksLikePassageReference/);
  assert.match(searchScript, /navigateFromReference/);
  assert.match(template, /reader-navigation\.js/);
  assert.match(template, /data-recent-passages/);
  assert.match(template, /optgroup label="Old Testament"/);
  assert.match(template, /optgroup label="New Testament"/);
  assert.match(template, /data-prev-chapter/);
  assert.match(template, /data-next-chapter/);
  assert.match(template, /v=20261219passagenav1/);
  assert.match(worker, /CACHE_VERSION = "v77"/);
  assert.match(worker, /\/static\/study-companion\.js\?v=20261224phase6f1/);
  assert.match(worker, /\/static\/styles\/utilities\.css\?v=20261221nav1/);
  assert.doesNotMatch(worker, /phase5d5/);
  assert.match(fs.readFileSync(path.resolve(__dirname, "../../bhf_web/static/style.css"), "utf8"), /styles\/utilities\.css\?v=20261221nav1/);
  assert.match(worker, /reader-navigation\.js\?v=20261219passagenav1/);
});
