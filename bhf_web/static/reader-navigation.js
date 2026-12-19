/* Framework-free Scripture passage reference parsing and recent-passage helpers. */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.BHFReaderNavigation = Object.freeze(api);
  }
})(typeof window !== "undefined" ? window : globalThis, function () {
  "use strict";

  const RECENT_PASSAGES_LIMIT = 6;
  const RECENT_PASSAGES_STORAGE_KEY = "bhf-recent-passages";

  const CANONICAL_BOOKS = [
    "Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy", "Joshua",
    "Judges", "Ruth", "1 Samuel", "2 Samuel", "1 Kings", "2 Kings",
    "1 Chronicles", "2 Chronicles", "Ezra", "Nehemiah", "Esther", "Job",
    "Psalms", "Proverbs", "Ecclesiastes", "Song of Songs", "Isaiah",
    "Jeremiah", "Lamentations", "Ezekiel", "Daniel", "Hosea", "Joel",
    "Amos", "Obadiah", "Jonah", "Micah", "Nahum", "Habakkuk", "Zephaniah",
    "Haggai", "Zechariah", "Malachi", "Matthew", "Mark", "Luke", "John",
    "Acts", "Romans", "1 Corinthians", "2 Corinthians", "Galatians",
    "Ephesians", "Philippians", "Colossians", "1 Thessalonians",
    "2 Thessalonians", "1 Timothy", "2 Timothy", "Titus", "Philemon",
    "Hebrews", "James", "1 Peter", "2 Peter", "1 John", "2 John", "3 John",
    "Jude", "Revelation",
  ];

  const BOOK_ALIAS_GROUPS = {
    Genesis: ["gen", "ge", "gn"],
    Exodus: ["ex", "exo", "exod"],
    Leviticus: ["lev", "le", "lv"],
    Numbers: ["num", "nu", "nm", "nb"],
    Deuteronomy: ["deut", "dt", "de", "deu"],
    Joshua: ["josh", "jos", "jsh"],
    Judges: ["judg", "jdg", "jg", "jdgs"],
    Ruth: ["rth", "ru"],
    "1 Samuel": ["1sam", "1sa", "1sm"],
    "2 Samuel": ["2sam", "2sa", "2sm"],
    "1 Kings": ["1kgs", "1ki", "1k"],
    "2 Kings": ["2kgs", "2ki", "2k"],
    "1 Chronicles": ["1chr", "1ch", "1chron", "1chronicles"],
    "2 Chronicles": ["2chr", "2ch", "2chron", "2chronicles"],
    Ezra: ["ezr"],
    Nehemiah: ["neh", "ne"],
    Esther: ["est", "esth"],
    Job: ["jb"],
    Psalms: ["psalm", "psalms", "ps", "psa", "pslm", "pss"],
    Proverbs: ["prov", "pr", "pro", "prv"],
    Ecclesiastes: ["eccl", "ecc", "ec", "eccles", "qohelet"],
    "Song of Songs": ["song", "songs", "sos", "songofsolomon", "songofsongs", "canticles", "cant"],
    Isaiah: ["isa", "is", "isiah"],
    Jeremiah: ["jer", "jr", "jerem"],
    Lamentations: ["lam", "la"],
    Ezekiel: ["ezek", "eze", "ezk"],
    Daniel: ["dan", "dn", "da"],
    Hosea: ["hos", "ho"],
    Joel: ["joe", "jl"],
    Amos: ["amo", "am"],
    Obadiah: ["obad", "ob", "oba"],
    Jonah: ["jon", "jnh"],
    Micah: ["mic", "mi", "mc"],
    Nahum: ["nah", "na", "nam"],
    Habakkuk: ["hab", "hb"],
    Zephaniah: ["zeph", "zep", "zp"],
    Haggai: ["hag", "hg"],
    Zechariah: ["zech", "zec", "zc"],
    Malachi: ["mal", "ml"],
    Matthew: ["matt", "mt", "mat", "matthew"],
    Mark: ["mk", "mar", "mrk"],
    Luke: ["lk", "lu", "luk"],
    John: ["jn", "jhn", "joh", "john"],
    Acts: ["ac", "act", "acts"],
    Romans: ["rom", "ro", "rm", "romans"],
    "1 Corinthians": ["1cor", "1co", "1corinthians"],
    "2 Corinthians": ["2cor", "2co", "2corinthians"],
    Galatians: ["gal", "ga"],
    Ephesians: ["eph", "ephes"],
    Philippians: ["phil", "php", "philip", "philippians"],
    Colossians: ["col", "coloss"],
    "1 Thessalonians": ["1thess", "1th", "1thes", "1ts"],
    "2 Thessalonians": ["2thess", "2th", "2thes", "2ts"],
    "1 Timothy": ["1tim", "1ti", "1tm"],
    "2 Timothy": ["2tim", "2ti", "2tm"],
    Titus: ["tit", "ti"],
    Philemon: ["phlm", "phm", "philem"],
    Hebrews: ["heb", "hebr"],
    James: ["jas", "jam", "jm"],
    "1 Peter": ["1pet", "1pe", "1pt", "1peter"],
    "2 Peter": ["2pet", "2pe", "2pt", "2peter"],
    "1 John": ["1jn", "1jhn", "1joh", "1john"],
    "2 John": ["2jn", "2jhn", "2joh", "2john"],
    "3 John": ["3jn", "3jhn", "3joh", "3john"],
    Jude: ["jud", "jude", "jd"],
    Revelation: ["rev", "re", "rv", "revelations", "apocalypse"],
  };

  function bookAliasKey(value) {
    let text = String(value || "")
      .toLowerCase()
      .replace(/[\u2010-\u2015\u2212]/g, " ")
      .replace(/&/g, " and ")
      .replace(/[^a-z0-9]+/g, " ")
      .trim();
    if (!text) {
      return "";
    }
    const ordinalMap = {
      first: "1",
      second: "2",
      third: "3",
      i: "1",
      ii: "2",
      iii: "3",
    };
    const tokens = text.split(/\s+/);
    if (tokens.length && ordinalMap[tokens[0]]) {
      tokens[0] = ordinalMap[tokens[0]];
    }
    return tokens.join("");
  }

  const BOOK_ALIAS_LOOKUP = (() => {
    const lookup = {};
    for (const canonical of CANONICAL_BOOKS) {
      lookup[bookAliasKey(canonical)] = canonical;
    }
    for (const [canonical, aliases] of Object.entries(BOOK_ALIAS_GROUPS)) {
      for (const alias of aliases) {
        const key = bookAliasKey(alias);
        if (key) {
          lookup[key] = canonical;
        }
      }
    }
    return lookup;
  })();

  function normalizeReferenceInput(value) {
    return String(value || "")
      .replace(/[\u2010-\u2015\u2212]/g, "-")
      .replace(/\s+/g, " ")
      .trim();
  }

  function resolveBookName(value) {
    const key = bookAliasKey(value);
    return key ? BOOK_ALIAS_LOOKUP[key] || null : null;
  }

  function formatPassageReference(book, chapter, verseStart, verseEnd) {
    const base = `${book} ${Number(chapter)}`;
    const start = Number(verseStart || 0);
    if (!Number.isInteger(start) || start < 1) {
      return base;
    }
    const end = Number(verseEnd || 0);
    if (Number.isInteger(end) && end > start) {
      return `${base}:${start}-${end}`;
    }
    return `${base}:${start}`;
  }

  function failure(reason, error) {
    return {ok: false, reason, error};
  }

  function looksLikePassageReference(value) {
    const text = normalizeReferenceInput(value);
    if (!text) {
      return false;
    }
    const match = text.match(
      /^((?:[1-3]\s*)?[\p{L}][\p{L} .'’&-]*)\s+\d+(?:\s*[:,\-;]\s*\d+)*\s*$/u,
    );
    if (!match) {
      return false;
    }
    const bookPart = match[1].trim();
    if (resolveBookName(bookPart)) {
      return true;
    }
    // Unknown book names only count as references when the query has explicit
    // chapter/verse punctuation. This keeps ordinary keyword searches that
    // end in a number, such as "commandments 10", as text searches.
    return /[:;,\-]/.test(text.slice(bookPart.length));
  }

  function parsePassageReference(reference, options = {}) {
    const raw = normalizeReferenceInput(reference);
    if (!raw) {
      return failure("empty", "Enter a Scripture reference, like John 3:16.");
    }

    // Cross-chapter ranges are rejected explicitly rather than truncated.
    if (/^.+?\s+\d+\s*:\s*\d+\s*-\s*\d+\s*:\s*\d+$/.test(raw)) {
      return failure(
        "cross_chapter_range",
        "Cross-chapter ranges are not supported. Enter one chapter at a time, like John 3:16 or John 4:1.",
      );
    }

    // Chapter ranges such as "Genesis 1-3" are also rejected, not truncated.
    if (/^.+?\s+\d+\s*-\s*\d+$/.test(raw)) {
      return failure(
        "chapter_range",
        "Chapter ranges are not supported. Enter one chapter at a time, like Genesis 1 or Genesis 2.",
      );
    }

    const match = raw.match(/^(.+?)\s+(\d+)(?:\s*:\s*(\d+)(?:\s*-\s*(\d+))?)?$/);
    if (!match) {
      if (looksLikePassageReference(raw)) {
        return failure(
          "invalid_format",
          "Use a format like John 3:16 or Isaiah 6:1-8.",
        );
      }
      return failure("not_reference", "That is not a Scripture reference.");
    }

    const bookPart = match[1].trim();
    const chapter = Number(match[2]);
    const book = resolveBookName(bookPart);
    if (!book) {
      return failure(
        "unknown_book",
        `I could not find the book “${bookPart}”. Check the spelling, for example John or 1 Corinthians.`,
      );
    }
    if (!Number.isInteger(chapter) || chapter < 1) {
      return failure("invalid_chapter", "Chapter numbers must be positive whole numbers.");
    }

    const books = Array.isArray(options.books) ? options.books : null;
    if (books) {
      const entry = books.find(
        (candidate) => String(candidate?.name || "").toLowerCase() === book.toLowerCase(),
      );
      if (!entry) {
        return failure(
          "unavailable_book",
          `${book} is not available in the installed translation.`,
        );
      }
      const chapterCount = Number(entry.chapters || 0);
      if (chapterCount && chapter > chapterCount) {
        return failure(
          "chapter_out_of_range",
          `${book} has ${chapterCount} chapter${chapterCount === 1 ? "" : "s"}. Choose 1 to ${chapterCount}.`,
        );
      }
    }

    const verseStart = match[3] ? Number(match[3]) : null;
    const verseEnd = match[4] ? Number(match[4]) : null;
    if (verseStart !== null && (!Number.isInteger(verseStart) || verseStart < 1)) {
      return failure("invalid_verse", "Verse numbers must be positive whole numbers.");
    }
    if (verseEnd !== null && (!Number.isInteger(verseEnd) || verseEnd < 1)) {
      return failure("invalid_verse", "Verse numbers must be positive whole numbers.");
    }
    if (verseEnd !== null && verseEnd < verseStart) {
      return failure(
        "invalid_range",
        `The verse range must end after verse ${verseStart}.`,
      );
    }

    return {
      ok: true,
      book,
      chapter,
      verseStart,
      verseEnd,
      reference: formatPassageReference(book, chapter, verseStart, verseEnd),
    };
  }

  function normalizeRecentPassage(value) {
    const source = value && typeof value === "object" ? value : {};
    const book = String(source.book || "").trim();
    const chapter = Number(source.chapter || 0);
    if (!book || !Number.isInteger(chapter) || chapter < 1) {
      return null;
    }
    let start = Number(source.verseStart ?? source.startVerse ?? 0);
    let end = Number(source.verseEnd ?? source.endVerse ?? 0);
    const selected = Array.isArray(source.selectedVerses)
      ? Array.from(new Set(source.selectedVerses
          .map(Number)
          .filter((verse) => Number.isInteger(verse) && verse > 0)))
          .sort((left, right) => left - right)
      : [];
    if (selected.length) {
      const contiguous = selected.every(
        (verse, index) => index === 0 || verse === selected[index - 1] + 1,
      );
      if (!contiguous) {
        // Recent passages reopen through a single reference, so sparse verse
        // sets are excluded instead of being widened into continuous ranges.
        return null;
      }
      start = selected[0];
      end = selected[selected.length - 1];
    }
    const verseStart = Number.isInteger(start) && start > 0 ? start : null;
    const verseEnd = Number.isInteger(end) && end > 0 && end >= (verseStart || end)
      ? end
      : verseStart;
    return {
      book,
      chapter,
      verseStart,
      verseEnd: verseStart && verseEnd ? verseEnd : null,
      reference: String(source.reference || "").trim()
        || formatPassageReference(book, chapter, verseStart, verseEnd),
      updatedAt: String(source.updatedAt || ""),
    };
  }

  function recentPassageKey(entry) {
    const start = entry.verseStart || 0;
    const end = entry.verseEnd || start;
    return `${String(entry.book).toLowerCase()}|${entry.chapter}|${start}|${end}`;
  }

  function normalizeRecentPassages(value, limit = RECENT_PASSAGES_LIMIT) {
    const source = Array.isArray(value)
      ? value
      : Array.isArray(value?.passages)
        ? value.passages
        : [];
    const seen = new Set();
    const passages = [];
    for (const item of source) {
      const entry = normalizeRecentPassage(item);
      if (!entry) continue;
      const key = recentPassageKey(entry);
      if (seen.has(key)) continue;
      seen.add(key);
      passages.push(entry);
      if (passages.length >= limit) break;
    }
    return passages;
  }

  function recordRecentPassage(list, entry, limit = RECENT_PASSAGES_LIMIT, now = () => new Date().toISOString()) {
    const normalized = normalizeRecentPassage(entry);
    if (!normalized) {
      return normalizeRecentPassages(list, limit);
    }
    const key = recentPassageKey(normalized);
    const existing = normalizeRecentPassages(list, limit);
    const updated = {
      ...normalized,
      updatedAt: normalized.updatedAt || now(),
    };
    return [updated, ...existing.filter((item) => recentPassageKey(item) !== key)]
      .slice(0, limit);
  }

  return {
    CANONICAL_BOOKS,
    RECENT_PASSAGES_LIMIT,
    RECENT_PASSAGES_STORAGE_KEY,
    bookAliasKey,
    formatPassageReference,
    looksLikePassageReference,
    normalizeRecentPassage,
    normalizeRecentPassages,
    parsePassageReference,
    recordRecentPassage,
    recentPassageKey,
    resolveBookName,
  };
});
