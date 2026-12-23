# PLAISIO Archaeology Database — Data Quality & Coverage Audit

**Audit date:** 2026-12-17  
**Audit mode:** Read-only investigation of the existing data. No code, schema, or database changes were made.

## 1. Database inventory

### Authoritative source

- **Database:** `.bhf/study.sqlite`
  - Tables: `archaeology_sites`, `archaeology_items`, `archaeology_scripture_links`, `archaeology_media`, `archaeology_ckl_links`.
  - `.bhf-data/study.sqlite` has the same archaeology counts.
- **Seeding code:** `bhf_agent/study_db.py`
  - Schema: `_apply_v7_schema()` near line 1327.
  - Base seed: `_seed_archaeology()` near line 2567.
  - Content upsert: `_upsert_archaeology_content()` near line 2652.
  - Seed blocks: `_ARCHAEOLOGY_SITES_SEED` line 3768, `_ARCHAEOLOGY_ITEMS_SEED` line 3942, `_ARCHAEOLOGY_SCRIPTURE_LINKS_SEED` line 4122.
- **Reviewed content modules:** `bhf_agent/archaeology_content.py`, `bhf_agent/archaeology_expansion.py`.
- **Retrieval boundary:** `bhf_agent/archaeology_resolver.py`, `bhf_agent/archaeology_service.py`.
- **Cross-domain validation:** `bhf_agent/archaeology_validation.py`.

### Not counted as authoritative archaeology records

- `bhf_web/static/data/archaeology/*.json`: 22 sites, 12 artifacts, 8 excavation reports, 6 museums. These are separate static reference data, not the SQLite archaeology evidence catalog.
- `framework/canonical_library/objects/archaeology/*.json`: 50 deprecated legacy CKL compatibility objects. `framework/canonical_library/objects/archaeology/DEPRECATED.md` says they are not an authoring source for archaeological evidence.

### Exact counts

Method: read-only SQL against `.bhf/study.sqlite`; records are `archaeology_items.id`; linked records are distinct `archaeology_scripture_links.item_id`.

| Measure | Count |
|---|---:|
| Archaeology sites | 47 |
| Archaeology item records | 75 |
| Scripture link rows | 94 |
| Records with at least one Scripture link | 71 (94.7%) |
| Records with no Scripture links | 4 (5.3%) |
| Records with invalid or incomplete Scripture links | 0 found |
| Media records | 75 (1 per item) |
| Cross-domain CKL links | 26 |
| Unique item IDs vs duplicates | 75 unique; 0 exact duplicates |

### Counting and duplicate methodology

- Duplicate item IDs: checked by primary key.
- Duplicate link rows: checked for identical `(item_id, book, chapter, verse_start, verse_end, relationship_type)` tuples and for overlapping references on the same item within the same chapter.
- Near-duplicate items: token-overlap comparison of names and `evidence_details` descriptions/discovery context.
- Media: grouped by `archaeology_item_id`; verified 1:1 coverage and no orphan media.

Result: **no confirmed exact duplicates.** Several conceptual overlaps remain candidates for review; see Section 7.

**Finding I-1 — Two seed layers feed one catalog.**  
Path: `bhf_agent/study_db.py`, `_seed_archaeology()` / `_upsert_archaeology_content()`; `bhf_agent/archaeology_content.py`; `bhf_agent/archaeology_expansion.py`.  
Evidence: 9 base seed sites plus 38 content-module sites produce the 47 stored sites. 17 base seed Scripture links plus 77 content-module links produce the 94 stored links.  
Severity: **Medium**.  
Recommended next action: document ownership of base-seed vs content-seed records, then consolidate overlapping ownership in a reviewed change. Do not delete rows as part of this audit.

**Finding I-2 — Stored item notes lag behind the content module.**  
Path: `bhf_agent/study_db.py`, `_upsert_archaeology_content()`; `bhf_agent/archaeology_content.py`.  
Evidence: DB `archaeology_items.notes` differ from current content metadata for `merneptah-stele`, `shoshenq-karnak-relief`, `arad-ostraca`, `temple-warning-inscription`, and `gallio-inscription`. The upsert updates `evidence_details` for existing items but not `notes` or other metadata fields.  
Severity: **Medium**.  
Recommended next action: review a metadata synchronization path for existing records rather than relying on insert-only behavior.

## 2. Scripture reference quality

### Validation method

- Compared all 94 stored `book` values with `bhf_agent.references.BOOKS` (66 canonical books).
- Normalized with `bhf_agent.bible.normalize_book_name`.
- Checked chapters and verse bounds against the bundled ASV dataset (`bhf_agent/data/asv_bible.json`): 66 books, 1,189 chapters (929 OT, 260 NT).
- Checked `1 <= verse_start <= verse_end <= max_verse(chapter)`.

### Result

- **94/94 references resolve to valid books, chapters, and verses.**
- All 94 stored book names are already canonical `BOOKS` names.
- **0 invalid chapter or verse numbers.**
- **0 missing book/chapter/verse fields** (schema columns are non-null integers/text).
- **0 malformed or abbreviated stored book names.**
- **0 single link rows spanning multiple chapters.** Where a record covers multiple chapters, it uses separate rows per chapter; 18 records have links in more than one chapter.
- **0 duplicate link tuples** and **0 overlapping same-item/same-chapter references**.
- No reference uses chapter-only precision. Broad references are stored as explicit verse ranges, including `verse_start=1` through the final verse.

### Resolver agreement

Path: `bhf_agent/archaeology_resolver.py`, `_overlaps_reference()` and `resolve_archaeology_evidence()`.  
The resolver compares normalized book names and integer chapter/verse overlap. This agrees with the stored data: all stored books normalize identically, and all stored chapter/verse values are valid.

**Finding R-1 — Search filter does not use the resolver's alias normalization.**  
Path: `bhf_agent/archaeology_service.py`, `ArchaeologyService.search()`, `biblical_book` filter.  
Evidence: the filter compares `str(link.get("book")).casefold()` directly. Aliases or alternate spellings accepted by `normalize_book_name`, such as `Psalm` vs `Psalms`, will not match. Stored data itself is canonical and consistent.  
Severity: **Low**.  
Recommended next action: review whether the browse/search filter should use `normalize_book_name` for consistency with the resolver.

**Finding R-2 — Broad references are stored as full verse ranges and can look like verse-level coverage in simple counts.**  
Path: `bhf_agent/study_db.py` (`archaeology_scripture_links`); `bhf_agent/archaeology_resolver.py`; `tools/report_archaeology_coverage.py`.  
Evidence: 8 links cover 100% of a chapter and 11 links cover 50–99% of a chapter. A query that counts chapters or links without inspecting range width overstates precision.  
Severity: **Medium**.  
Recommended next action: report verse-level, partial, near-full, and full-chapter coverage separately in any coverage tooling. Do not change stored links without research review.

## 3. Broad-reference review

### Verification of prior findings

Using `(verse_end - verse_start + 1) / max_verse(chapter)` against the ASV dataset:

- **Full-chapter links: 8** — independently verified.
- **Near-full-chapter links: 11** if "near-full" means **at least 50% and less than 100% of the chapter** — independently verified.
- Under a stricter threshold of **at least 75% and less than 100%**, near-full links = **2**. The prior count depends on the definition; the 11 figure is reproducible with a 50% threshold.
- All 19 links below are from `.bhf/study.sqlite`, table `archaeology_scripture_links`. Record names are from `archaeology_items.name`.

| Record ID | Record name | Scripture reference | Scope | Assessment |
|---|---|---|---|---|
| `asl-caesarea-1` | Caesarea Maritima | Acts 10:1–48 | Full chapter | Caesarea is the named setting for the whole chapter. Broad but defensible as setting context; keep caution that archaeology is not proof of events. |
| `asl-caesarea-3` | Caesarea Maritima | Acts 24:1–27 | Full chapter | Caesarea is the named provincial setting. Broad but defensible. |
| `asl-ekron-inscription-samuel-1` | Ekron Royal Dedicatory Inscription | 1 Samuel 27:1–12 | Full chapter | **Review needed.** 1 Samuel 27 centers on David with Achish of Gath; Ekron is not named in the chapter. The note says the inscription does not identify biblical Achish. Broad link may exceed evidence. |
| `asl-hazor-2` | Hazor Excavations | Judges 4:1–24 | Full chapter | Hazor is named in the Deborah narrative, but not every verse concerns Hazor. Defensible as historical context; review whether a narrower range is better. |
| `asl-jericho-1` | Jericho (Tell es-Sultan) Excavations | Joshua 6:1–27 | Full chapter | Whole chapter is the Jericho narrative. Defensible as historical context with the existing debate caution; not proof. |
| `asl-sennacherib-3` | Sennacherib Prism (Taylor Prism) | Isaiah 36:1–22 | Full chapter | Whole chapter is the Assyrian campaign narrative. Defensible as historical context. |
| `asl-sennacherib-4` | Sennacherib Prism (Taylor Prism) | Isaiah 37:1–38 | Full chapter | Whole chapter concerns Hezekiah and Sennacherib. Defensible as historical context. |
| `asl-sennacherib-relief-2` | Sennacherib-Period Battle Relief | Isaiah 36:1–22 | Full chapter | Comparative imagery covering a whole chapter. The note says it is not an illustration of the passage. Review as context, not passage evidence. |
| `asl-mesha-1` | Mesha Stele | 2 Kings 3:4–27 | Near-full (24/27, 89%) | Chapter describes the Moabite rebellion. Defensible historical context. |
| `asl-shoshenq-2` | Shoshenq I Karnak Relief (Bubastite Portal) | 2 Chronicles 12:1–12 | Near-full (12/16, 75%) | Chapter describes the Shishak campaign. Defensible historical context. |
| `asl-philippi-acts-1` | Philippi Roman Forum | Acts 16:12–40 | Near-full (29/40, 72%) | Philippi is named in this section, but the chapter contains multiple scenes and locations. Review whether the range is broader than the direct place link supports. |
| `asl-sennacherib-5` | Sennacherib Prism (Taylor Prism) | 2 Chronicles 32:1–23 | Near-full (23/33, 70%) | Sennacherib campaign context across the chapter. Broad but defensible as historical context. |
| `asl-lachish-1` | Lachish Letters | 2 Kings 18:13–37 | Near-full (25/37, 68%) | Late-monarchic siege context. Broad but tied to the Assyrian campaign section. |
| `asl-sennacherib-1` | Sennacherib Prism (Taylor Prism) | 2 Kings 18:13–37 | Near-full (25/37, 68%) | Same campaign setting. Broad but defensible. |
| `asl-sennacherib-relief-1` | Sennacherib-Period Battle Relief | 2 Kings 18:13–37 | Near-full (25/37, 68%) | Comparative imagery over a wide campaign section. Review as context rather than direct passage evidence. |
| `asl-hazor-1` | Hazor Excavations | Joshua 11:1–15 | Near-full (15/23, 65%) | Hazor is named, but the range covers much of the northern campaign chapter. Review for narrower targeting. |
| `asl-avaris-exodus-1` | Avaris / Tell el-Dab'a Excavations | Exodus 1:1–14 | Near-full (14/22, 64%) | Comparative context explicitly not an Israelite identification. Broad range may overstate the link; consider context classification or narrower range. |
| `asl-corinth-acts-1` | Corinth Archaeological Site | Acts 18:1–17 | Near-full (17/28, 61%) | Corinth is the named urban setting. Broad but defensible. |
| `asl-galilee-boat-john-1` | First-Century Galilee Fishing Boat | John 21:1–14 | Near-full (14/25, 56%) | Cultural context; note says it is not a biblical vessel. Broad; review as context instead of direct passage evidence. |

**Finding B-1 — Overbroad relationships needing review.**  
Path: `bhf_agent/study_db.py` / `bhf_agent/archaeology_content.py` (Scripture link definitions); `.bhf/study.sqlite`, `archaeology_scripture_links`.  
Evidence: `asl-ekron-inscription-samuel-1` links a full chapter where Ekron is absent and the record note disclaims Achish identification. Comparative records (`asl-sennacherib-relief-1`, `asl-sennacherib-relief-2`, `asl-avaris-exodus-1`, `asl-galilee-boat-john-1`) cover broad ranges while their notes say they are not direct witnesses.  
Severity: **High** for the Ekron full-chapter link; **Medium** for the comparative-context broad links.  
Recommended next action: research review to narrow ranges or reclassify relationship type, preserving the strict recorded-link matching rule.

## 4. Biblical coverage

### Methodology

- Chapter universe: ASV dataset, 66 books, 1,189 chapters (OT 929, NT 260). OT/NT classification from `bhf_agent.references.BOOKS`.
- "Any linked chapter": union of `(book, chapter)` over all 94 link rows.
- "Multiple linked records": distinct `item_id` count per chapter > 1.
- "Exact single-verse link": at least one link where `verse_start == verse_end`.
- Broad links are shown separately and are not counted as verse-level coverage.

### Overall coverage

| Measure | OT | NT | Total | Percent of total |
|---|---:|---:|---:|---:|
| Books with at least one linked record | 15 / 39 | 7 / 27 | 22 / 66 | 33.3% |
| Books with zero linked records | 24 / 39 | 20 / 27 | 44 / 66 | 66.7% |
| Chapters with any link | 39 / 929 | 20 / 260 | 59 / 1,189 | 5.0% |
| Chapters with at least one exact single-verse link | 7 / 929 | 3 / 260 | 10 / 1,189 | 0.8% |
| Chapters with a full-chapter link | 5 / 929 | 2 / 260 | 7 / 1,189 | 0.6% |
| Chapters with multiple linked records | 13 / 929 | 6 / 260 | 19 / 1,189 | 1.6% |
| Chapters with only one linked record | 26 / 929 | 14 / 260 | 40 / 1,189 | 3.4% |
| Chapters with no linked records | 890 / 929 | 240 / 260 | 1,130 / 1,189 | 95.0% |

- Linked items: **45 OT-linked** and **26 NT-linked**, 0 in both, 71 total. These match the figures in `docs/archaeology.md`.
- Link rows: **64 OT links** and **30 NT links**.
- Link scope across 94 rows: **8 full-chapter**, **11 near-full (50–99%)**, **14 exact single-verse**, **61 other partial ranges**. With the stricter at-least-75% near-full threshold, the split is 8 full, 2 near-full, 14 verse-specific, 70 partial.
- Coverage is concentrated in a few books. Strongest areas: **2 Kings** (19 links, 17 items, 9/25 chapters), **Acts** (10 links, 8 items, 7/28 chapters), **Isaiah** (8 links, 7 items, 3/66 chapters), **1 Kings** (6 links, 5/22 chapters), **John** (6 links, 5/21 chapters), **Revelation** (6 links, 2/22 chapters), and **2 Chronicles** (6 links, 3/36 chapters).
- Weakest areas: 44 of 66 books have no linked record. Entire major sectors are absent, including **Psalms, Proverbs, Job, Leviticus, Deuteronomy, Romans except 16:23, and all Pauline letters other than Romans**, plus 20 NT books with no linked record.

### Per-book coverage

**Books with at least one linked record:**

| Book | Links | Distinct linked items | Chapters covered / total |
|---|---:|---:|---:|
| Genesis | 3 | 3 | 2 / 50 |
| Exodus | 3 | 3 | 1 / 40 |
| Numbers | 1 | 1 | 1 / 36 |
| Joshua | 3 | 3 | 3 / 24 |
| Judges | 3 | 3 | 3 / 21 |
| 1 Samuel | 4 | 4 | 3 / 31 |
| 2 Samuel | 1 | 1 | 1 / 24 |
| 1 Kings | 6 | 6 | 5 / 22 |
| 2 Kings | 19 | 17 | 9 / 25 |
| 2 Chronicles | 6 | 6 | 3 / 36 |
| Ezra | 2 | 2 | 1 / 10 |
| Isaiah | 8 | 7 | 3 / 66 |
| Jeremiah | 3 | 3 | 2 / 52 |
| Ezekiel | 1 | 1 | 1 / 48 |
| Daniel | 1 | 1 | 1 / 12 |
| Matthew | 2 | 2 | 2 / 28 |
| Mark | 4 | 4 | 2 / 16 |
| Luke | 1 | 1 | 1 / 24 |
| John | 6 | 6 | 5 / 21 |
| Acts | 10 | 8 | 7 / 28 |
| Romans | 1 | 1 | 1 / 16 |
| Revelation | 6 | 6 | 2 / 22 |

**Books with zero linked records:**

- **OT (24):** 1 Chronicles, Amos, Deuteronomy, Ecclesiastes, Esther, Habakkuk, Haggai, Hosea, Job, Joel, Jonah, Lamentations, Leviticus, Malachi, Micah, Nahum, Nehemiah, Obadiah, Proverbs, Psalms, Ruth, Song of Songs, Zechariah, Zephaniah.
- **NT (20):** 1 Corinthians, 1 John, 1 Peter, 1 Thessalonians, 1 Timothy, 2 Corinthians, 2 John, 2 Peter, 2 Thessalonians, 2 Timothy, 3 John, Colossians, Ephesians, Galatians, Hebrews, James, Jude, Philemon, Philippians, Titus.

### Previously reported gap passages

I checked exact recorded links, plain-text mentions in item metadata, and resolver output.

| Passage | Explicit recorded link? | Records naming the passage in metadata? | Related resources without explicit relationship? | Assessment |
|---|---|---|---|---|
| Genesis 1 | No | No | Only broadly different Genesis material exists (e.g., Mari contexts Genesis 12–24; Shechem Genesis 12/33; Beni Hasan Genesis 46). None is tied to Genesis 1. | **4. Insufficient / no relevant resource currently represented for Genesis 1.** Do not create a link from thematic similarity. |
| Exodus 20 | No | No | No Sinai/Decalogue record in the catalog; no item names Exodus 20. | **3. No relevant resource currently represented.** |
| Psalm 23 | No | No | No Psalms-linked record at all; no shepherding-specific record found. | **3. No relevant resource currently represented.** |
| Isaiah 53 | No | No | Catalog contains Isaiah 22 and 36–37 links, but no record tied to Isaiah 53 or the Servant poem. | **3. No relevant resource currently represented.** |
| John 3:16–17 | No | No | General Second Temple context records exist (`jerusalem-mikvaot`, `jewish-stone-vessels`) but are linked to other passages, not John 3. | **2. Related general context exists without an explicit relationship.** No evidence specific to John 3:16–17. |
| Acts 2 | No | No | General Jerusalem/Second Temple context records exist (`temple-warning-inscription`, `jerusalem-mikvaot`, `jewish-stone-vessels`), but they are linked to other passages such as Acts 21 or John 2/11. | **2. Related general context exists without an explicit relationship.** No record for the Pentecost setting/event. |
| Romans 1 | No | No | No Rome site record or Romans 1 resource. The only Romans link is `asl-erastus-romans-1` at Romans 16:23. | **3. No relevant resource currently represented.** |
| Revelation 1 | No | No | General Roman Asia records (`ephesus`, `smyrna`, `pergamum`, etc.) are linked to Revelation 2–3; no Patmos or Revelation 1 record. | **2. Related general context exists without an explicit relationship.** |

Resolver verification: `resolve_archaeology_evidence()` returned `match_count=0`, `context_match_count=0`, `empty_reason="no_linked_records"`, and `context_empty_reason="no_linked_record_anchor"` for all eight passages. Related context is only produced when a linked anchor record exists.

**Finding C-1 — Coverage is highly uneven and broad links dominate some chapters.**  
Path: `.bhf/study.sqlite`, `archaeology_scripture_links`; `tools/report_archaeology_coverage.py`; `bhf_agent/archaeology_resolver.py`.  
Evidence: 59/1,189 chapters touched, but only 10 chapters have any exact single-verse link; 2 Kings alone has 19 of 94 links.  
Severity: **Medium** for reporting/interpretation; **High** if coverage is presented as complete Bible coverage.  
Recommended next action: report verse-specific, partial, and full-chapter coverage separately; do not describe 5% chapter touch as verse-level coverage.

## 5. Unlinked records

**Finding U-1 — Four records have no Scripture relationships.**

| Record ID | Name | Site | Has metadata? | External source URL? | Scripture links? | Context presentation |
|---|---|---|---|---|---|---|
| `dead-sea-scrolls` | Dead Sea Scrolls | `qumran` | Yes, all evidence-detail fields present | No; `source_name="BHF curated local seed"`, `source_url=""` | None | Can be presented as Second Temple textual/cultural context. Its `biblical_relevance` does not claim a direct passage link. |
| `qumran-caves` | Qumran Caves | `qumran` | Yes | Yes: `https://www.deadseascrolls.org.il/` | None | Can be presented as historical/geographical context. |
| `ebla-archives` | Ebla Palace G Archives | `ebla` | Yes; `discovery_year` missing | Yes: Sapienza University URL | None | Can be presented as broad comparative ancient Near Eastern context, not biblical proof. |
| `ugarit-ras-shamra` | Ugarit / Ras Shamra Archaeological Site | `ugarit` | Yes; `discovery_year` missing | Yes: Louvre URL | None | Can be presented as comparative historical/cultural context. The separate `ugaritic-baal-cycle` record is linked to 1 Kings 18:20–40. |

All four have one media record, full structured `evidence_details`, `interpretive_caution`, and `dispute_status`. They are not empty records; they lack an explicit reviewed Scripture relationship.

**Other significant unlinked records:** only these four records are unlinked in `archaeology_items`. The Qumran collection is partly represented by `qumran-settlement` (linked to Mark 1:4–5). The Ugarit collection is partly represented by `ugaritic-baal-cycle` (linked to 1 Kings 18:20–40). Ebla has only the unlinked archive record.

**Assessment:** These four are reasonable candidates for **historical/cultural context presentation without an explicit passage link**. Do not create links merely because a passage is thematically similar. Existing `biblical_relevance` prose explains context, but it is not a substitute for a reviewed relationship.

## 6. Provenance and research quality

### Metadata completeness across 75 items

All 75 items have non-empty `description`, `discovery_context`, `physical_description`, `evidence_summary`, `biblical_relevance`, `interpretive_caution`, `date_display`, `dating_basis`, `scholarly_context`, `dispute_status`, and `source_name`.

| Metadata field | Missing count | Missing percent |
|---|---:|---:|
| `discovery_year` | 59 / 75 | 78.7% |
| `current_location` | 6 / 75 | 8.0% |
| `external_references` | 72 / 75 | 96.0% |
| `source_url` | 11 / 75 | 14.7% |

`dispute_status` distribution: 47 `interpretation_disputed`, 18 `not_disputed`, 5 `identification_disputed`, 4 `chronology_disputed`, 1 `provenance_disputed`.

`external_references` exist only for three Nimrud-related records: `ashurnasirpal-inscription-tablet`, `black-obelisk`, and `nimrud-palace-relief` (Open Context Iraq Heritage Program, CC BY 4.0).

### Provenance classification

Classification rule used:

- **Strong:** has non-empty `source_url`, `discovery_year`, and `current_location`; all 75 already have dating basis and interpretive caution. This is a strict metadata-completeness test, not a statement that the interpretation is correct.
- **Partial:** has `source_url` or an external reference, but is missing at least one key provenance field. Many `source_url` values are generic institutional homepages or collection landing pages rather than an object-level publication.
- **Weak:** no `source_url` and no `external_references`; claims rely on "BHF curated local seed".
- **Unclear:** no usable metadata. None found.

Counts: **Strong 7**, **Partial 58**, **Weak 10**, **Unclear 0**.

**Strong (7):** `ketef-hinnom-scrolls`, `broad-wall-jerusalem`, `qumran-caves`, `merneptah-stele`, `temple-warning-inscription`, `gallio-inscription`, `babylon-ishtar-gate-context`.

**Weak (10):** `cyrus-cylinder`, `dead-sea-scrolls`, `hezekiahs-tunnel-item`, `lachish-letters`, `mesha-stele`, `pilate-stone`, `pool-of-bethesda`, `pool-of-siloam`, `siloam-inscription`, `tel-dan-stele`.

**Partial (58):** all other records, including `black-obelisk` (no `source_url`, but has an Open Context external reference) and all records lacking `discovery_year` or `current_location`.

**Finding P-1 — Weak provenance blocks on important artifacts/sites.**  
Path: `.bhf/study.sqlite`, `archaeology_items.source_name/source_url`; `bhf_agent/study_db.py` base seed blocks.  
Evidence: the 10 records above have `source_name="BHF curated local seed"` and empty `source_url`. Some are important artifacts (`cyrus-cylinder`, `mesha-stele`, `pilate-stone`, `tel-dan-stele`, `siloam-inscription`) and sites/features (`dead-sea-scrolls`, `hezekiahs-tunnel-item`, `pool-of-bethesda`, `pool-of-siloam`, `lachish-letters`).  
Severity: **High**.  
Recommended next action: add reviewed institutional or scholarly sources for these records. Do not fill them from memory or unsourced prose.

**Finding P-2 — Most records lack an explicit discovery year and external scholarly reference.**  
Path: `.bhf/study.sqlite`, `archaeology_items.evidence_details`.  
Evidence: `discovery_year` is empty for 59/75 items; `external_references` is empty for 72/75 items. Only three Nimrud records have external references. Many `source_url` values are generic institutional homepages or collection landing pages.  
Severity: **Medium**.  
Recommended next action: review provenance metadata in priority order for records with broad Scripture links and records marked `not_disputed`. Record uncertainty where dates or discovery details are unknown.

**Finding P-3 — Interpretation-versus-fact risk remains for some `not_disputed` and broad-link records.**  
Path: `.bhf/study.sqlite`, `archaeology_items.evidence_details.dispute_status` and `archaeology_scripture_links.relationship_type`; `bhf_agent/archaeology_resolver.py`.  
Evidence: 18 records are marked `not_disputed`; 57 carry a disputed/interpretive status. All 75 have `interpretive_caution`, which is good. However, some records use `direct_context` or broad full-chapter links while their own text describes comparative or general context. Example: `asl-ekron-inscription-samuel-1` is a full-chapter link to 1 Samuel 27 while its note disclaims identification of Achish.  
Severity: **Medium**.  
Recommended next action: review wording and relationship labels for these records. Keep the existing `interpretive_caution` visible in all views.

## 7. Duplicate and inconsistent records

### Confirmed duplicates

None found:

- 75 unique item IDs.
- 0 duplicate link tuples.
- 0 overlapping same-item references in the same chapter.
- 0 orphan media records; 75 media records cover 75 items one-to-one.
- No exact duplicate names or descriptions under token-overlap review.

### Possible duplicate or overlapping records needing review

These are not confirmed duplicates. They are distinct records whose wording or evidence scope overlaps enough that a reader could double-count them.

| Record IDs | Path / site | Why review is needed |
|---|---|---|
| `dead-sea-scrolls`, `qumran-caves`, `qumran-settlement` | `.bhf/study.sqlite`; site `qumran` | Three records on one Qumran site. They describe different entities: manuscript corpus, caves, and settlement. Their summaries and media close together may appear redundant. |
| `sennacherib-prism`, `sennacherib-battle-relief` | site `nineveh` | Two distinct Assyrian objects both linked to 2 Kings 18:13–37 and Isaiah 36. Distinct object types, but overlapping campaign context. Review whether both should carry full/near-full broad links. |
| `lachish-letters`, `lachish-destruction-level`, `lachish-reliefs`, `lachish-siege-ramp` | site `lachish` | Four distinct Lachish evidence records all tied to the 701 BCE campaign and 2 Kings 18 / Isaiah 36. Not duplicates, but they inflate chapter and item coverage for one event cluster. |
| `hezekiahs-tunnel-item`, `siloam-inscription`, `pool-of-siloam`, `broad-wall-jerusalem`, `silwan-tombs` | Jerusalem / tunnel / pool sites | Distinct water, burial, and defensive features. Some share sites or nearby links and need clear titles/captions so readers do not merge them. |
| `ekron-excavations`, `ekron-dedicatory-inscription`, `philistine-bichrome-pottery` | site `ekron` | Distinct site, inscription, and pottery records. Overlapping Philistine context; review naming and links for clarity. |
| Site rows `siloam-pool`, `bethesda-pool`, `hezekiahs-tunnel` vs `jerusalem-archaeology` | `archaeology_sites` | Sub-features of Jerusalem are separate site rows. Not duplicates, but map and coverage views may treat one geographic area as several sites. Review site hierarchy/notes. |

**Finding D-1 — Naming and grouping conventions vary across related records.**  
Path: `.bhf/study.sqlite`, `archaeology_sites.name`, `archaeology_items.name`, `archaeology_items.site_id`.  
Evidence: related features at one place use separate site IDs and mixed naming styles, such as `Pool of Bethesda` / `bethesda-pool`, `Pool of Siloam` / `siloam-pool`, `Tel Dan` / `tel-dan`, and grouped Lachish records.  
Severity: **Low to Medium**.  
Recommended next action: review site grouping and display names. Do not merge records without research review.

**Finding D-2 — Date and confidence vocabularies are inconsistent.**  
Path: `.bhf/study.sqlite`, `archaeology_items.period`, `evidence_details.date_display`, `archaeology_items.confidence`; `bhf_web/static/data/archaeology/validateArchaeology.js`.  
Evidence:
- Date strings mix `BC` and `BCE`, and `AD` and `CE` (for example `9th century BC` and `1st century AD` vs `1st century CE`).
- Some date displays are phrases rather than date ranges, such as `Hellenistic foundations; major Roman phases`.
- Database `confidence` values are `strong` (61) or `likely` (14), while the static reference validator in `validateArchaeology.js` uses labels such as `Established`, `Well Supported`, and `Reasonably Supported`.
- `periods` often contains the broad bucket `Broad / uncertain period` even when `period` is specific.

Severity: **Low**.  
Recommended next action: define shared normalization rules for dates and confidence labels in a reviewed maintenance task. Do not change values silently.

**Finding D-3 — Media rights metadata has two non-redistributable exceptions.**  
Path: `.bhf/study.sqlite`, `archaeology_media`.  
Evidence: `wm-ekron-excavations` and `wm-jerusalem-mikveh` have `rights_status="other_redistributable"` but `can_redistribute=0` and `can_cache=0`, with attribution present. This fails closed and is safe, but differs from the other 73 records.  
Severity: **Low**.  
Recommended next action: review whether these two should remain link-only or be re-imported with a redistributable license. Preserve the fail-closed behavior.

## 8. Architecture implications: passage evidence vs historical context

### What the data and resolver already distinguish

Path: `bhf_agent/archaeology_resolver.py`.

`resolve_archaeology_evidence()` returns two separate lists:

- `archaeological_items`: records with an explicit recorded Scripture link whose book/chapter/verse range overlaps the selected passage. This is the strict matching behavior introduced in PR #91.
- `related_context_items`: reviewed records that are not linked to the passage but share a `site_id` or `periods` value with a linked record.

Each card includes `evidence_scope`:

- `passage_linked` for the first list.
- `related_context` for the second list.

The related-context card also includes `context_basis` explaining the shared site or period.

This is a good foundation. It preserves strict recorded-link matching and does not use name-in-text matching or generic keyword matching.

### Current limitations

**Finding A-1 — Passage-linked evidence includes comparative and background links.**  
Path: `bhf_agent/archaeology_resolver.py`, `_RELATIONSHIP_RANKS`, `_evidence_card()`; `.bhf/study.sqlite`, `archaeology_scripture_links.relationship_type`.  
Evidence: all records with an overlapping recorded link enter `archaeological_items` with `evidence_scope="passage_linked"`. Link types include `historical_context` (35), `historical_setting` (21), `direct_context` (20), `cultural_context` (7), `comparative_context` (5), `disputed_association` (3), `possible_association` (2), and `textual_witness` (1). Many notes explicitly say the record is not direct evidence. So the list called passage evidence contains both direct evidence and contextual evidence.  
Severity: **Medium**.  
Recommended next action: keep the strict overlap rule, but define an explicit evidence role so readers can see which overlapping links are direct evidence and which are context.

**Finding A-2 — Related historical context cannot appear without a linked anchor.**  
Path: `bhf_agent/archaeology_resolver.py`, `_related_context_cards()`; `resolve_archaeology_evidence()` empty-state logic.  
Evidence: if `passage_items` is empty, `_related_context_cards()` returns `[]` with `CONTEXT_REASON_NO_LINKED_ANCHOR`. For all eight audited gap passages, the resolver returns no context cards even though the catalog contains general contextual records. Related context also considers only shared site or shared period. Periods often contain the broad value `Broad / uncertain period`, which can create weak matches when an anchor exists.  
Severity: **High** for the stated goal of showing context for uncovered passages.  
Recommended next action: review a separate, explicit context relationship mechanism rather than relying only on site/period overlap plus an existing passage link.

**Finding A-3 — Existing metadata is partly sufficient, but not sufficient on its own.**  
Path: `.bhf/study.sqlite`, `archaeology_items.site_id`, `periods`, `evidence_details`, `biblical_relevance`, `bhf_caution`; `archaeology_scripture_links.relationship_type`.  
Evidence: all items have site, period, dating basis, caution, and structured evidence details. This is enough for basic context cards. It is not enough to say which unlinked records are reviewed context for a specific passage, because there is no explicit reviewed context-relation field or table. The `biblical_relevance` text sometimes names a passage, but it is prose, not a structured reviewed relationship.  
Severity: **Medium**.  
Recommended next action: preserve prose as explanation, not as a matching input.

### Smallest architectural change recommended

Do not change `_overlaps_reference()` or weaken PR #91 strict matching. Keep the current API lists and resolver behavior.

The smallest change that supports the distinction is:

1. Add an optional `evidence_role` field on `archaeology_scripture_links` (or derive it from a fixed mapping of existing `relationship_type` values). Values could be `passage_evidence` vs `linked_context`. Keep the existing overlap rule unchanged.
2. Add a reviewed, optional context relation for B (for example a separate table or link type) that lets a passage reference an item as historical context without making it passage evidence. Keep it out of `archaeological_items`; expose it only in `related_context_items` with a clear basis.
3. Keep the browse catalog unchanged. Do not create links from thematic similarity.

This is a recommendation only. It is not implemented.

## 9. Prioritized recommendations

| Priority | Finding | Path / records | Action |
|---|---|---|---|
| 1 | Weak provenance | `.bhf/study.sqlite`; 10 records with no `source_url`: `cyrus-cylinder`, `dead-sea-scrolls`, `hezekiahs-tunnel-item`, `lachish-letters`, `mesha-stele`, `pilate-stone`, `pool-of-bethesda`, `pool-of-siloam`, `siloam-inscription`, `tel-dan-stele` | Add reviewed primary or scholarly source URLs. Keep unsourced status visible until reviewed. |
| 2 | Overbroad relationship | `asl-ekron-inscription-samuel-1` (1 Samuel 27:1–12); also review `asl-sennacherib-relief-1`, `asl-sennacherib-relief-2`, `asl-avaris-exodus-1`, `asl-galilee-boat-john-1`, `asl-philippi-acts-1` | Research review: narrow ranges or reclassify as context. Do not silently edit. |
| 3 | Context cannot surface without a linked anchor | `bhf_agent/archaeology_resolver.py`; gap passages in Section 4 | Implement the smallest explicit context-relation mechanism after review. Keep strict passage matching. |
| 4 | Seed metadata drift | `bhf_agent/study_db.py`, `_upsert_archaeology_content()`; 5 records listed in Finding I-2 | Review metadata synchronization for existing items and consolidate seed ownership. |
| 5 | Coverage reporting can overstate precision | `tools/report_archaeology_coverage.py`; `.bhf/study.sqlite`, `archaeology_scripture_links` | Report full-chapter, near-full, partial, and exact single-verse coverage separately. |
| 6 | Search alias inconsistency | `bhf_agent/archaeology_service.py`, `ArchaeologyService.search()` | Review using `normalize_book_name` for the `biblical_book` filter. |
| 7 | Date/confidence vocabulary and conceptual overlaps | `.bhf/study.sqlite`; `archaeology_items`, `archaeology_sites`; `validateArchaeology.js` | Review naming, date format, confidence labels, and site grouping. Keep records separate until reviewed. |

## 10. Concise final answers

1. **How trustworthy is the current archaeology dataset?**  
   The structure is trustworthy: all 94 Scripture references are valid, all 75 records have structured evidence details and cautions, and media rights fail closed. Provenance is uneven. Only 7/75 meet the strict completeness rule for `source_url` + `discovery_year` + `current_location`; 10/75 have no source URL. Treat the dataset as a useful curated starting catalog, not as a fully sourced scholarly reference set.

2. **How much of the Bible currently has explicit archaeological coverage?**  
   By record: 71/75 records have at least one link (45 OT-linked, 26 NT-linked; 64 OT links and 30 NT links). By Bible structure: 22/66 books (33.3%) and 59/1,189 chapters (5.0%) have any linked record. Only 10 chapters have an exact single-verse link. Broad full-chapter and near-full links must not be counted as verse-level coverage.

3. **What are the most serious data-quality problems?**  
   Weak provenance for 10 records and missing `discovery_year` for 59 records; generic source URLs and almost no external references; overbroad links, especially the full-chapter Ekron inscription link to 1 Samuel 27; conceptual overlap in Qumran, Lachish, and Sennacherib clusters; and related context that cannot appear for uncovered passages because the resolver requires a linked anchor.

4. **Which problems should be addressed first?**  
   First add reviewed sources for the 10 weak-provenance records. Second review broad relationships with the highest risk of overstating evidence, starting with `asl-ekron-inscription-samuel-1`. Third formalize the passage-evidence vs historical-context distinction without weakening strict Scripture matching.

5. **What should remain intentionally unlinked?**  
   Keep `dead-sea-scrolls`, `qumran-caves`, `ebla-archives`, and `ugarit-ras-shamra` unlinked unless a specific reviewed relationship is justified. They are broad corpora or sites with comparative value. Present them as historical or cultural context, not as proof for a passage. Likewise, comparative records such as Avaris, Mari, Ebla, Beni Hasan, Ugaritic Baal materials, and the Galilee boat should stay clearly labeled as context, not direct evidence.
