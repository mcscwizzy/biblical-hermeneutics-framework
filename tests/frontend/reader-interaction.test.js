const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const { createGestureTracker } = require(
  path.resolve(__dirname, "../../bhf_web/static/reader-gesture.js"),
);

function createFakeClock() {
  let current = 1000;
  const timers = [];
  return {
    now: () => current,
    advance: (ms) => { current += ms; },
    schedule: (callback) => { timers.push(callback); },
    flush: () => {
      while (timers.length) {
        timers.shift()();
      }
    },
  };
}

function createTracker() {
  const clock = createFakeClock();
  const tracker = createGestureTracker({
    now: clock.now,
    schedule: clock.schedule,
  });
  return { tracker, clock };
}

function pointerEvent(overrides = {}) {
  return {
    pointerId: 1,
    pointerType: "touch",
    button: 0,
    clientX: 100,
    clientY: 100,
    isPrimary: true,
    ...overrides,
  };
}

function mouseClick(detail = 1) {
  return { detail };
}

async function loadStudySelection() {
  const previousWindow = global.window;
  global.window = {};
  const modulePath = path.resolve(
    __dirname,
    "../../bhf_web/static/reader-selection.js",
  );
  delete require.cache[modulePath];
  require(modulePath);
  const selection = global.window.BHFStudySelection;
  return {
    selection,
    restore: () => {
      if (previousWindow === undefined) delete global.window;
      else global.window = previousWindow;
    },
  };
}

test("normal taps select and deselect single verses without nonconsecutive loss", async () => {
  const { selection, restore } = await loadStudySelection();
  try {
    let selected = selection.toggleSelectedVerse([], 1);
    assert.deepEqual(selected, [1]);
    selected = selection.toggleSelectedVerse(selected, 1);
    assert.deepEqual(selected, []);

    selected = selection.toggleSelectedVerse([], 1);
    selected = selection.toggleSelectedVerse(selected, 8);
    selected = selection.toggleSelectedVerse(selected, 3);
    assert.deepEqual(selected, [1, 3, 8]);
    selected = selection.toggleSelectedVerse(selected, 3);
    assert.deepEqual(selected, [1, 8]);
    assert.deepEqual(selection.toggleSelectedVerse([1, 1, 2], 2), [1]);
  } finally {
    restore();
  }
});

test("continuous and nonconsecutive selections keep existing reference semantics", async () => {
  const { selection, restore } = await loadStudySelection();
  try {
    const single = selection.normalize({
      book: "John",
      chapter: 1,
      selectedVerses: [1],
      selectedText: "In the beginning",
    });
    assert.equal(single.level, "verse");
    assert.equal(single.reference, "John 1:1");
    assert.equal(single.hasPassageSelection, true);

    const continuous = selection.normalize({
      book: "Isaiah",
      chapter: 6,
      startVerse: 1,
      endVerse: 8,
      selectedText: "Holy, holy, holy",
    });
    assert.deepEqual(continuous.selectedVerses, [1, 2, 3, 4, 5, 6, 7, 8]);
    assert.equal(continuous.reference, "Isaiah 6:1-8");
    assert.equal(continuous.level, "passage");

    const nonconsecutive = selection.normalize({
      book: "Isaiah",
      chapter: 6,
      selectedVerses: [8, 1, 3, 1],
    });
    assert.deepEqual(nonconsecutive.selectedVerses, [1, 3, 8]);
    assert.equal(nonconsecutive.startVerse, 1);
    assert.equal(nonconsecutive.endVerse, 8);
    assert.equal(nonconsecutive.reference, "Isaiah 6:1,3,8");

    const chapter = selection.normalize({book: "Genesis", chapter: 12});
    assert.equal(chapter.level, "chapter");
    assert.equal(chapter.reference, "Genesis 12");
    assert.equal(chapter.hasPassageSelection, false);
  } finally {
    restore();
  }
});

test("a normal tap and a keyboard activation are not suppressed", () => {
  const { tracker, clock } = createTracker();
  tracker.pointerDown(pointerEvent());
  tracker.pointerUp(pointerEvent());
  assert.equal(tracker.shouldSuppress(mouseClick(1)), false);
  clock.flush();

  assert.equal(tracker.shouldSuppress(mouseClick(0)), false);
  tracker.pointerDown(pointerEvent({pointerType: "mouse"}));
  tracker.pointerMove(pointerEvent({pointerType: "mouse", clientX: 160}));
  assert.equal(tracker.shouldSuppress(mouseClick(0)), false);
  clock.flush();
});

test("a scroll drag suppresses its ending click and a new tap works", () => {
  const { tracker, clock } = createTracker();
  tracker.pointerDown(pointerEvent({clientX: 100, clientY: 200}));
  tracker.pointerMove(pointerEvent({clientX: 100, clientY: 226}));
  tracker.pointerUp(pointerEvent({clientX: 100, clientY: 226}));
  assert.equal(tracker.shouldSuppress(mouseClick(1)), true);
  clock.flush();
  assert.equal(tracker.snapshot(), null);

  tracker.pointerDown(pointerEvent({pointerId: 2, clientX: 100, clientY: 200}));
  tracker.pointerUp(pointerEvent({pointerId: 2, clientX: 100, clientY: 200}));
  assert.equal(tracker.shouldSuppress(mouseClick(1)), false);
  clock.flush();
});

test("small movement inside the tolerance remains a tap", () => {
  const { tracker, clock } = createTracker();
  tracker.pointerDown(pointerEvent({clientX: 100, clientY: 100}));
  tracker.pointerMove(pointerEvent({clientX: 106, clientY: 104}));
  tracker.pointerUp(pointerEvent({clientX: 106, clientY: 104}));
  assert.equal(tracker.shouldSuppress(mouseClick(1)), false);
  clock.flush();
});

test("a long press is suppressed but short deliberate text selection drag is handled separately", () => {
  const { tracker, clock } = createTracker();
  tracker.pointerDown(pointerEvent());
  clock.advance(700);
  tracker.pointerUp(pointerEvent());
  assert.equal(tracker.shouldSuppress(mouseClick(1)), true);
  clock.flush();

  tracker.pointerDown(pointerEvent({pointerId: 2}));
  clock.advance(450);
  tracker.pointerUp(pointerEvent({pointerId: 2}));
  assert.equal(tracker.shouldSuppress(mouseClick(1)), false);
  clock.flush();

  tracker.pointerDown(pointerEvent({pointerId: 3, clientX: 20, clientY: 20}));
  tracker.pointerMove(pointerEvent({pointerId: 3, clientX: 80, clientY: 20}));
  tracker.pointerUp(pointerEvent({pointerId: 3, clientX: 80, clientY: 20}));
  assert.equal(tracker.shouldSuppress(mouseClick(1)), true);
  clock.flush();
});

test("pointer cancellation suppresses the click and does not poison later taps", () => {
  const { tracker, clock } = createTracker();
  tracker.pointerDown(pointerEvent({pointerId: 4}));
  tracker.pointerCancel(pointerEvent({pointerId: 4}));
  assert.equal(tracker.snapshot()?.cancelled, true);
  assert.equal(tracker.shouldSuppress(mouseClick(1)), true);
  clock.flush();
  assert.equal(tracker.snapshot(), null);

  tracker.pointerDown(pointerEvent({pointerId: 5}));
  tracker.pointerUp(pointerEvent({pointerId: 5}));
  assert.equal(tracker.shouldSuppress(mouseClick(1)), false);
  clock.flush();
});

test("multi-touch suppresses taps until a fresh single-pointer tap starts", () => {
  const { tracker, clock } = createTracker();
  tracker.pointerDown(pointerEvent({pointerId: 1, isPrimary: true}));
  tracker.pointerDown(pointerEvent({pointerId: 2, isPrimary: false, clientX: 130}));
  tracker.pointerUp(pointerEvent({pointerId: 2, clientX: 130}));
  tracker.pointerUp(pointerEvent({pointerId: 1}));
  assert.equal(tracker.shouldSuppress(mouseClick(1)), true);
  clock.flush();

  tracker.pointerDown(pointerEvent({pointerId: 3, isPrimary: true}));
  tracker.pointerUp(pointerEvent({pointerId: 3, isPrimary: true}));
  assert.equal(tracker.shouldSuppress(mouseClick(1)), false);
  clock.flush();
});

test("an abandoned press is cleared after pointerup and right clicks are ignored", () => {
  const { tracker, clock } = createTracker();
  tracker.pointerDown(pointerEvent({pointerType: "mouse", button: 0}));
  tracker.pointerUp(pointerEvent({pointerType: "mouse", button: 0}));
  clock.flush();
  assert.equal(tracker.snapshot(), null);
  assert.equal(tracker.shouldSuppress(mouseClick(1)), false);

  tracker.pointerDown(pointerEvent({pointerType: "mouse", button: 2}));
  assert.equal(tracker.snapshot(), null);
  tracker.pointerDown(pointerEvent({pointerType: "mouse", button: 0}));
  tracker.pointerMove(pointerEvent({pointerId: 99, clientX: 400}));
  tracker.pointerUp(pointerEvent({pointerType: "mouse", button: 0}));
  assert.equal(tracker.shouldSuppress(mouseClick(1)), false);
  clock.flush();
});

test("reader script wires gesture tracking, tap guards, and toggle helper without stale flags", () => {
  const script = fs.readFileSync(
    path.resolve(__dirname, "../../bhf_web/static/htmx-lite.js"),
    "utf8",
  );
  assert.match(script, /window\.BHFReaderGesture\?\.createGestureTracker/);
  assert.doesNotMatch(script, /readerTapGesture/);
  assert.match(script, /addEventListener\("pointerdown", handleReaderPointerDown/);
  assert.match(script, /window\.addEventListener\("pointermove", handleReaderPointerMove/);
  assert.match(script, /window\.addEventListener\("pointerup", handleReaderPointerUp/);
  assert.match(script, /window\.addEventListener\("pointercancel", handleReaderPointerCancel/);
  assert.match(script, /window\.addEventListener\("blur", resetReaderTapGesture/);
  const tapGuardOccurrences = (script.match(/if \(isAccidentalReaderTap\(event\)\)/g) || []).length;
  assert.ok(tapGuardOccurrences >= 3, "tap guard must cover selection, delegated taps, and reader mode");
  assert.match(script, /toggleSelectedVerse/);
  assert.match(script, /nearestAvailableVerseNumber\(availableVerses, tab\.verse\)/);
});

test("highlight precedence, focus rings, and touch target rules stay explicit", () => {
  const readerCss = fs.readFileSync(
    path.resolve(__dirname, "../../bhf_web/static/styles/reader.css"),
    "utf8",
  );
  const workspaceCss = fs.readFileSync(
    path.resolve(__dirname, "../../bhf_web/static/styles/workspace.css"),
    "utf8",
  );
  assert.match(
    readerCss,
    /\.verse\.selected:not\(\.highlight-yellow\):not\(\.highlight-green\):not\(\.highlight-blue\):not\(\.highlight-pink\)/,
  );
  assert.match(workspaceCss, /\.verse\.selected\.highlight-yellow,[\s\S]*?outline: 2px solid var\(--focus-ring\)/);
  assert.match(readerCss, /\.verse-number:focus-visible[\s\S]*?outline: 3px solid var\(--accent\)/);
  assert.match(readerCss, /\.reader-toolbar select:focus-visible/);
  assert.match(readerCss, /\.verse-number::before[\s\S]*?inset: -14px -10px/);
  assert.match(readerCss, /@media \(max-width: 900px\)[\s\S]*?min-height: 44px/);
  assert.match(readerCss, /\.verse\.selected:not\(\.highlight-yellow\)/);
});
