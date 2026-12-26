const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const rootDir = path.resolve(__dirname, "../..");
const gesture = require(path.join(rootDir, "bhf_web/static/reader-gesture.js"));
const appearance = require(path.join(rootDir, "bhf_web/static/reader-appearance.js"));
const navigation = require(path.join(rootDir, "bhf_web/static/reader-navigation.js"));

const template = fs.readFileSync(path.join(rootDir, "bhf_web/templates/index.html"), "utf8");
const readerCss = fs.readFileSync(path.join(rootDir, "bhf_web/static/styles/reader.css"), "utf8");
const styleCss = fs.readFileSync(path.join(rootDir, "bhf_web/static/style.css"), "utf8");
const htmxSource = fs.readFileSync(path.join(rootDir, "bhf_web/static/htmx-lite.js"), "utf8");
const workerSource = fs.readFileSync(path.join(rootDir, "bhf_web/static/sw.js"), "utf8");
const appearanceSource = fs.readFileSync(path.join(rootDir, "bhf_web/static/reader-appearance.js"), "utf8");

function createStorage(initial = {}) {
  const values = new Map(Object.entries(initial));
  return {
    getItem(key) {
      return values.has(key) ? values.get(key) : null;
    },
    setItem(key, value) {
      values.set(key, String(value));
    },
    removeItem(key) {
      values.delete(key);
    },
    has(key) {
      return values.has(key);
    },
    values,
  };
}

function createRootElement() {
  const properties = new Map();
  return {
    dataset: {},
    properties,
    style: {
      setProperty(name, value) {
        properties.set(name, value);
      },
      getPropertyValue(name) {
        return properties.get(name) || "";
      },
    },
  };
}

test("scroll direction detection uses a small threshold and tolerates tiny jitter", () => {
  assert.equal(gesture.DEFAULT_SCROLL_THRESHOLD_PX, 8);
  assert.equal(gesture.detectScrollDirection(100, 120), "down");
  assert.equal(gesture.detectScrollDirection(120, 100), "up");
  assert.equal(gesture.detectScrollDirection(100, 108), "down");
  assert.equal(gesture.detectScrollDirection(100, 92), "up");
  assert.equal(gesture.detectScrollDirection(100, 107), "none");
  assert.equal(gesture.detectScrollDirection(100, 93), "none");
  assert.equal(gesture.detectScrollDirection(100, 100), "none");
  assert.equal(gesture.detectScrollDirection(Number.NaN, 100), "none");
});

test("scroll toolbar controller hides on down, reveals on up or top, and stays visible while locked", () => {
  const controller = gesture.createScrollToolbarController();
  assert.equal(controller.isHidden(), false);
  assert.equal(controller.update(40), true);
  assert.equal(controller.isHidden(), true);
  assert.equal(controller.update(45), true);
  assert.equal(controller.update(36), true);
  assert.equal(controller.update(30), false);
  assert.equal(controller.isHidden(), false);
  assert.equal(controller.update(10), false);

  assert.equal(controller.update(300, {locked: true}), false);
  assert.equal(controller.isHidden(), false);
  assert.equal(controller.update(312, {locked: false}), true);
  assert.equal(controller.isHidden(), true);

  assert.equal(controller.update(100, {locked: true}), false);
  assert.equal(controller.update(5, {locked: false}), false);
  assert.equal(controller.update(40), true);
  controller.reset();
  assert.equal(controller.isHidden(), false);
  assert.equal(controller.update(20), true);
});

test("scroll toolbar controller reset can re-anchor to the current scroll position", () => {
  const controller = gesture.createScrollToolbarController();
  assert.equal(controller.update(240), true);
  controller.reset(240);
  assert.equal(controller.isHidden(), false);
  assert.equal(controller.getAnchor(), 240);
  assert.equal(controller.update(244), false);
  assert.equal(controller.update(280), true);
});

test("reading appearance preferences validate, persist, apply CSS custom properties, and reset", () => {
  const storage = createStorage();
  const rootElement = createRootElement();
  const saved = appearance.savePreferences(
    {font: "modern-sans", fontSize: 20, lineHeight: 1.9},
    storage,
  );
  assert.deepEqual(saved, {font: "modern-sans", fontSize: 20, lineHeight: 1.9});
  assert.equal(storage.getItem("bhf-reader-appearance"), JSON.stringify(saved));
  assert.deepEqual(appearance.readPreferences(storage), saved);

  const applied = appearance.applyPreferences(saved, rootElement);
  assert.deepEqual(applied, saved);
  assert.equal(rootElement.style.getPropertyValue("--reader-font-family"), appearance.FONT_FAMILIES["modern-sans"]);
  assert.equal(rootElement.style.getPropertyValue("--reader-font-size"), "20px");
  assert.equal(rootElement.style.getPropertyValue("--reader-line-height"), "1.9");
  assert.equal(rootElement.dataset.readerFont, "modern-sans");
  assert.equal(rootElement.dataset.readerFontSize, "20");
  assert.equal(rootElement.dataset.readerLineHeight, "1.9");
  assert.equal(
    appearance.preferenceSummary(saved),
    "Modern Sans Serif · 20 px · 1.9 spacing",
  );

  const defaults = appearance.resetPreferences(storage, rootElement);
  assert.deepEqual(defaults, {font: "classic-serif", fontSize: 18, lineHeight: 1.8});
  assert.equal(storage.has("bhf-reader-appearance"), false);
  assert.equal(
    rootElement.style.getPropertyValue("--reader-font-family"),
    appearance.FONT_FAMILIES["classic-serif"],
  );
  assert.equal(rootElement.style.getPropertyValue("--reader-font-size"), "18px");
  assert.equal(rootElement.style.getPropertyValue("--reader-line-height"), "1.8");
});

test("invalid stored appearance preferences fall back safely", () => {
  const defaults = {font: "classic-serif", fontSize: 18, lineHeight: 1.8};
  assert.deepEqual(appearance.parsePreferences("not json"), defaults);
  assert.deepEqual(appearance.parsePreferences(""), defaults);
  assert.deepEqual(appearance.parsePreferences("[]"), defaults);
  assert.deepEqual(appearance.parsePreferences("null"), defaults);
  assert.deepEqual(
    appearance.readPreferences(createStorage({ "bhf-reader-appearance": "{bad" })),
    defaults,
  );
  assert.deepEqual(
    appearance.readPreferences(createStorage({
      "bhf-reader-appearance": JSON.stringify({
        font: "comic-sans",
        fontSize: 999,
        lineHeight: 0.2,
      }),
    })),
    defaults,
  );
  assert.deepEqual(
    appearance.normalizePreferences({
      font: "modern-sans",
      fontSize: 99,
      lineHeight: 2,
    }),
    {font: "modern-sans", fontSize: 18, lineHeight: 2},
  );
  assert.deepEqual(
    appearance.normalizePreferences({font: "system", fontSize: "21", lineHeight: "1.85"}),
    {font: "system", fontSize: 21, lineHeight: 1.85},
  );
  assert.deepEqual(
    appearance.normalizePreferences({font: "system", fontSize: 18.5, lineHeight: 1.83}),
    {font: "system", fontSize: 18, lineHeight: 1.8},
  );
  assert.deepEqual(
    appearance.readPreferences({
      getItem() {
        throw new Error("blocked");
      },
    }),
    defaults,
  );
});

test("Scripture typography uses appearance custom properties without external font dependencies", () => {
  assert.match(readerCss, /--reader-font-family:/);
  assert.match(readerCss, /--reader-font-size:/);
  assert.match(readerCss, /--reader-line-height:/);
  const chapterTextRule = readerCss.match(/\.chapter-text\s*\{[^}]*\}/)?.[0] || "";
  assert.match(chapterTextRule, /font-family:\s*var\(--reader-font-family/);
  assert.match(chapterTextRule, /font-size:\s*var\(--reader-font-size/);
  assert.match(chapterTextRule, /line-height:\s*var\(--reader-line-height/);
  assert.match(readerCss, /\.reader-appearance-preview-text\s*\{[^}]*font-family:\s*var\(--reader-font-family/);
  assert.match(readerCss, /body\.reader-mode \.chapter-text\s*\{[^}]*font-size:\s*var\(--reader-font-size/);
  assert.doesNotMatch(readerCss, /fonts\.googleapis|fonts\.gstatic|@font-face[^}]*https?:/i);
  assert.doesNotMatch(appearanceSource, /https?:\/\//);
  for (const stack of Object.values(appearance.FONT_FAMILIES)) {
    assert.match(stack, /serif|sans-serif/);
  }
});

test("mobile reader template keeps existing behavior hooks and adds compact controls", () => {
  for (const marker of [
    'data-reader-book',
    'data-testid="book-select"',
    'data-reader-chapter',
    'data-testid="chapter-input"',
    'data-prev-chapter',
    'data-next-chapter',
    'data-reader-translation',
    'data-testid="translation-select"',
    'data-reader-translation-import',
    'data-testid="translation-import-button"',
    'data-testid="library-import-bible"',
    'data-reader-passage-selector',
    'data-reader-search-toggle',
    'data-reader-search-panel',
    'data-testid="bible-search-input"',
    'data-testid="bible-search-button"',
    'data-testid="bible-search-clear"',
    'data-reader-appearance-toggle',
    'data-reader-appearance-open',
    'data-testid="mobile-reader-appearance"',
    'data-reader-tabs-toggle',
    'data-reader-tabs-panel',
    'data-reader-tab-list',
    'data-recent-passages',
    'data-reader-appearance-dialog',
    'value="classic-serif"',
    'value="traditional-serif"',
    'value="modern-sans"',
    'value="system"',
    'data-reader-appearance-font-size',
    'data-reader-appearance-line-height',
    'data-reader-appearance-preview',
    'data-reader-appearance-reset',
    'data-reader-appearance-done',
  ]) {
    assert.equal(template.includes(marker), true, `template missing ${marker}`);
  }
  const passageStart = template.indexOf("data-reader-passage-selector");
  const passageEnd = template.indexOf("data-reader-translation", passageStart);
  const passageMarkup = template.slice(passageStart, passageEnd);
  assert.match(passageMarkup, /data-testid="book-select"/);
  assert.match(passageMarkup, /data-testid="chapter-input"/);
  assert.match(passageMarkup, /data-prev-chapter/);
  assert.match(passageMarkup, /data-next-chapter/);
  assert.ok(template.indexOf('data-testid="book-select"') < template.indexOf('data-testid="chapter-input"'));
});

test("mobile toolbar, interaction locks, and appearance wiring reuse existing reader logic", () => {
  for (const token of [
    "function initializeReaderMobileChrome",
    "function initializeReaderAppearance",
    "function updateReaderMobileChrome",
    "function readerMobileChromeLocked",
    "function captureVisibleReaderAppearanceAnchor",
    "function restoreReaderAppearanceAnchor",
    "createScrollToolbarController",
    "window.addEventListener(\"scroll\", updateReaderMobileChrome, {passive: true})",
    "readerMobileChromeLocked",
    "#reader-search-results",
    "translation-selector-open",
    "data-reader-controls-sheet",
    "data-reader-appearance-dialog",
    "activeElement",
    "querySelectorAll(\"[data-reader-translation-import]\")",
    "bookSelect.addEventListener(\"change\"",
    "chapterSelect.addEventListener(\"change\"",
    "translationSelect.addEventListener(\"change\"",
    "BHFReaderAppearance",
    "localStorage",
  ]) {
    assert.equal(htmxSource.includes(token), true, `controller missing ${token}`);
  }
  assert.match(readerCss, /@media \(max-width: 680px\)/);
  assert.match(readerCss, /\.reader-page > \.header\s*\{[^}]*position:\s*sticky/);
  assert.match(readerCss, /height:\s*calc\(24px \+ env\(safe-area-inset-top\)\)/);
  assert.match(readerCss, /\.reader-toolbar\s*\{[^}]*position:\s*sticky/);
  assert.match(readerCss, /top:\s*calc\(24px \+ env\(safe-area-inset-top\)\)/);
  assert.match(readerCss, /--reader-mobile-chrome-height,\s*118px/);
  assert.match(readerCss, /body\.reader-mobile-chrome-hidden \.reader-page > \.header/);
  assert.match(readerCss, /body\.reader-mobile-chrome-hidden \.reader-toolbar/);
  assert.match(readerCss, /prefers-reduced-motion: reduce/);
  assert.match(readerCss, /\.reader-page > \.header,\s*\.reader-toolbar\s*\{\s*transition:\s*none;/);
  assert.match(readerCss, /env\(safe-area-inset-bottom\)/);
  assert.match(readerCss, /min-height:\s*44px/);
});

test("passage navigation and translation switching remain intact alongside compact controls", () => {
  const parsed = navigation.parsePassageReference("John 3:16", {
    books: navigation.CANONICAL_BOOKS.map((name) => ({name, chapters: name === "John" ? 21 : 50})),
  });
  assert.equal(parsed.ok, true);
  assert.equal(parsed.book, "John");
  assert.equal(parsed.chapter, 3);
  assert.equal(parsed.verseStart, 16);
  assert.equal(parsed.reference, "John 3:16");
  assert.match(htmxSource, /async function loadReaderChapter\(/);
  assert.match(htmxSource, /function goToNextChapter\(/);
  assert.match(htmxSource, /function goToPreviousChapter\(/);
  assert.match(htmxSource, /renderReaderTabs\(/);
  assert.match(htmxSource, /persistReaderDefaultTranslation/);
  assert.match(htmxSource, /syncTranslationSelectOptions\(/);
  assert.match(htmxSource, /data-reader-tab-select/);
  assert.match(htmxSource, /data-reader-translation/);
});

test("updated reader assets and offline cache keys stay aligned", () => {
  const shellStyleVersion = template.match(/static_asset\('\/style\.css'\) \}\}\?v=([^"']+)/)?.[1];
  assert.equal(shellStyleVersion, "20261225reader2");
  assert.match(template, /static_asset\('\/reader-appearance\.js'\) \}\}\?v=20261225reader2/);
  assert.match(template, /static_asset\('\/reader-gesture\.js'\) \}\}\?v=20261225reader1/);
  assert.match(template, /static_asset\('\/htmx-lite\.js'\) \}\}\?v=20261225reader2/);
  assert.match(styleCss, /styles\/reader\.css\?v=20261225reader2/);
  assert.match(workerSource, /const CACHE_VERSION = "v80"/);
  for (const asset of [
    "/static/style.css?v=20261225reader2",
    "/static/styles/reader.css?v=20261225reader2",
    "/static/reader-gesture.js?v=20261225reader1",
    "/static/reader-appearance.js?v=20261225reader2",
    "/static/reader-appearance.js",
    "/static/htmx-lite.js?v=20261225reader2",
  ]) {
    assert.equal(workerSource.includes(`"${asset}"`), true, `service worker missing ${asset}`);
  }
});

test("appearance preferences stay in memory when persistent storage is unavailable", () => {
  const defaults = {font: "classic-serif", fontSize: 18, lineHeight: 1.8};
  const blocked = {
    getItem() { throw new Error("blocked"); },
    setItem() { throw new Error("blocked"); },
    removeItem() { throw new Error("blocked"); },
  };
  const saved = appearance.savePreferences(
    {font: "system", fontSize: 22, lineHeight: 2},
    blocked,
  );
  assert.deepEqual(saved, {font: "system", fontSize: 22, lineHeight: 2});
  assert.deepEqual(appearance.readPreferences(blocked), saved);
  assert.deepEqual(appearance.readPreferences(), saved);

  const noop = {
    getItem() { return null; },
    setItem() {},
    removeItem() {},
  };
  const updated = appearance.savePreferences(
    {font: "modern-sans", fontSize: 19, lineHeight: 1.7},
    noop,
  );
  assert.deepEqual(appearance.readPreferences(noop), updated);

  const applied = appearance.applyPreferences(
    appearance.readPreferences(blocked),
    createRootElement(),
  );
  assert.deepEqual(applied, updated);
  const reset = appearance.resetPreferences(blocked, createRootElement());
  assert.deepEqual(reset, defaults);
  assert.deepEqual(appearance.readPreferences(blocked), defaults);
  assert.equal(appearanceSource.includes("root.localStorage"), false);
  assert.match(appearanceSource, /resolveStorage/);
  assert.match(appearanceSource, /memoryPreferences/);
});

test("mobile refinements keep multi-pane headings, translation management, direct-reference collapse, guarded locks, and focus restore", () => {
  assert.match(readerCss, /\.chapter-reader:not\(\.has-multiple-reader-panes\) \.reader-chapter-header\s*\{[^}]*display:\s*none/);
  assert.match(readerCss, /\.chapter-reader:not\(\.has-multiple-reader-panes\) \.reader-translation-badge\s*\{[^}]*display:\s*none/);
  assert.match(readerCss, /\.chapter-reader\.has-multiple-reader-panes \.reader-chapter-header\s*\{[^}]*display:\s*flex/);
  assert.match(readerCss, /\.chapter-reader\.has-multiple-reader-panes \.reader-translation-badge\s*\{[^}]*display:\s*inline-flex/);
  assert.equal(template.includes('data-reader-translation-manage'), true);
  assert.equal(template.includes('data-testid="reader-translation-manage-toggle"'), true);
  assert.equal(template.includes('data-testid="library-manage-translations"'), true);
  assert.match(htmxSource, /querySelectorAll\("\[data-reader-translation-manage\]"\)/);
  assert.match(htmxSource, /await openTranslationSelector\(translationManageButton\)/);
  assert.match(htmxSource, /return api\.readPreferences\(\);/);
  assert.match(htmxSource, /api\.savePreferences\(preferences\);/);
  assert.match(htmxSource, /api\.resetPreferences\(undefined, document\.documentElement\)/);
  const searchSource = fs.readFileSync(path.join(rootDir, "bhf_web/static/htmx-search.js"), "utf8");
  assert.match(searchSource, /new CustomEvent\("bhf:reader-direct-reference-navigated"/);
  assert.match(htmxSource, /addEventListener\("bhf:reader-direct-reference-navigated"/);
  assert.match(htmxSource, /closeReaderSearchPanel\(\{restoreFocus: true\}\)/);
  assert.match(htmxSource, /addEventListener\("touchstart"/);
  assert.match(htmxSource, /addEventListener\("touchend"/);
  assert.match(htmxSource, /addEventListener\("pointerup"/);
  assert.match(htmxSource, /readerMobileKeyboardModality/);
  assert.match(htmxSource, /readerSearchPanelReturnFocus/);
  assert.match(htmxSource, /readerLibraryPanelReturnFocus/);
  assert.match(searchSource, /new CustomEvent\("bhf:reader-direct-reference-navigated"/);
});
