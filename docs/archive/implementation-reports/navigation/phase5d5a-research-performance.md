# PLAISIO Phase 5D.5A: Research Performance and Index Reliability

Date: 2026-12-22

Branch: `plaisio-research-performance` from
`bcbf5c4776b55989ea39b76fca0ce6ccbb9d832a`.

This phase resolves cold-load latency in the unified research library and makes
the derived CKL SQLite index lifecycle deterministic without adding research
features, external services, or production infrastructure changes. CKL JSON
remains authoritative; SQLite remains a derived, reproducible index. No CKL
objects, source identities, Naked Bible archive records, relationships, research
trails, review statuses, or publication eligibility were changed.

## 1. Measured causes of cold-load latency

Measurements were taken on the same Linux host, Python 3.12.3, SQLite 3.45.1,
4 vCPU AMD Ryzen Embedded V1500B, 8 GB RAM, against the same 687-object CKL
inventory and study database. The local generated index was 127,057,920 bytes
(122 MiB). Baseline code was the clean `bcbf5c47` commit; optimized code is this
branch. A matched HTTP profile used isolated processes and the Psalm 82 request
(`scope=passage`, `book=Psalm`, `chapter=82`, `verse_start=1`, `verse_end=8`,
`limit=20`). The baseline checkout had no `.bhf/ckl.sqlite`, so its default
local configuration used JSON fallback.

The previous report's container measurements (13.263 s baseline, 35.422 s
Phase 5D.5 cold) were not directly comparable across routes and hosts. The
matched host baseline reproduced **10.120–10.265 s** for SQLite-backed requests
and **30.578–31.313 s** for JSON fallback requests. Cold-stage diagnostics on the
clean baseline showed:

| Stage | Baseline SQLite | Baseline JSON |
| --- | ---: | ---: |
| Cold HTTP request total | 10.265 s | 31.090 s |
| CKL repository initialization | 8.832 s | 29.546 s |
| CKL provider initialization | 3.634 s | 29.285 s |
| JSON repository construction | not used | 29.192 s |
| Full source inventory fingerprint validation | 4.932 s | not used |
| Full SQLite integrity check | 3.502 s | not used |
| Archaeology lookup | 1.038 s | 1.112 s |
| Narrative projection building | 0.151 s | 0.154 s |
| Maps lookup | 0.144 s | 0.148 s |
| Passage lookup | 0.018 s | 0.038 s |
| Source content signature | 0.172 s | 0.172 s |
| Application import (separate) | 1.347–3.476 s | 1.335–1.897 s |

The measured causes of the cold load were:

1. **JSON fallback dominated cold requests.** Parsing and validating all 687 CKL
   JSON objects and constructing the JSON repository consumed 29.192 s, about
   94% of the 31.090 s request. The remaining unified research work (archaeology,
   maps, projection, passage lookup) was about 1.45 s.
2. **Even an existing SQLite index was slow on cold startup.** The provider ran a
   full `PRAGMA integrity_check` (3.502 s) and then called
   `source_inventory_fingerprint`, reloading and validating the entire CKL JSON
   inventory (4.932 s) on every new process. Those two checks cost 8.43 s before
   serving the first passage.
3. **Unified research repeated work after provider initialization.** Archaeology
   source loading and narrative projection were rebuilt for cold requests, and
   warm Psalm 82 requests still took 1.4–1.7 s in baseline profiles.
4. **Warm requests repeated normalization, reference-span parsing, and list
   projection work.** Response serialization was negligible (0.3 ms) and output
   sizes (15,885 bytes for Psalm 82) were small, so serialization and transport
   were not the bottleneck.

After the changes, an indexed cold HTTP Psalm 82 request was **1.443 s** and the
cold CKL provider took **0.77 s** (quick verification 0.53 s, source content
signature 0.09 s, recomputed payload fingerprint 0.09 s). JSON fallback cold
initialization dropped to **10.40–10.60 s**, still the dominant fallback cost.

## 2. Existing CKL index architecture

The CKL is a versioned JSON inventory under `framework/canonical_library/`:
`manifest.json` declares the reviewed inventory, and `objects/**/*.json` holds
687 canonical objects with claims, sources, evidence, aliases, relationships,
and Scripture references.

SQLite index generation already existed in
`framework/canonical_library/database_builder.py`:

- `build_database()` validates the JSON inventory through `CanonicalLibrary` and
  writes schema version 4 / retrieval index version 3 to SQLite.
- Tables include `canonical_objects` (with full canonical `payload_json`),
  `canonical_claims`, `canonical_sources`, `canonical_evidence_items`,
  `canonical_aliases`, `canonical_keywords`, `canonical_relationships`,
  `canonical_scripture_references`, and `canonical_fts`.
- `ckl_metadata` records the database schema, retrieval index version, object,
  claim, source, and evidence counts, `inventory_fingerprint`,
  `source_manifest_fingerprint`, and `source_inventory_signature`.
- The CLI exposed `build-db`, `verify-db`, `db-info`, and `migrate-db`.
  `verify-db` remains a full integrity and JSON-equivalence check by default.

Runtime selection is in `framework/canonical_library/repository.py` and
`bhf_web/services/ckl_provider.py`:

- The default local configuration is `backend=sqlite`,
  `database_path=.bhf/ckl.sqlite`, `stale_database_policy=fallback_to_json`,
  and `read_only=True`.
- `.bhf/` is a local ignored directory. A fresh checkout, installed wheel, or
  existing local workspace does not get `.bhf/ckl.sqlite` from Git or package
  installation. Without an explicit preparation step, the default policy fell
  back to JSON.
- `BHF_CKL_BACKEND=json` selects the JSON repository directly.
- The Dockerfile set `BHF_CKL_BACKEND=sqlite`,
  `BHF_CKL_DATABASE_PATH=/app/.bhf/ckl.sqlite`, and
  `BHF_CKL_STALE_DATABASE_POLICY=error`, and generated the index during image
  build.
- Vercel forces SQLite, the packaged path
  `framework/canonical_library/data/ckl.sqlite`, stale policy `error`, and
  read-only access, and rejects conflicting overrides.
- Source changes invalidate an index through the manifest fingerprint, the
  source inventory content signature (including file hashes), and the full
  canonical inventory fingerprint stored in metadata.
- The SQLite payload preserves the complete validated object, including
  reviewed relationships, sources, and evidence metadata; the existing storage
  and projection-parity tests verify this.

The lifecycle gap was therefore not missing SQLite capability. It was that
local/wheel preparation was an undocumented manual step, and the verification
path reloaded JSON and ran a full SQLite integrity check even when the index
was current and valid.

## 3. Index lifecycle corrections

Added an idempotent `prepare_database()` API and CLI command
`python -m framework.canonical_library prepare-db` (also available as
`ckl prepare-db`):

- Serializes preparation with an in-process lock plus a POSIX `fcntl` file lock
  stored under the system temporary directory, keyed by the resolved output
  path. No lock or sidecar file is written beside the index, preserving
  read-only runtime directories.
- Reuses an existing index only after read-only structural verification with
  `integrity_mode="quick"` (`PRAGMA quick_check`, foreign-key check, required
  schema/retrieval versions, counts, FTS count, and required indexes), exact
  manifest fingerprint comparison, source inventory signature comparison, and
  recomputation of `inventory_fingerprint` by streaming stored `payload_json`
  rows.
- Rebuilds atomically through `build_database()` when the index is missing,
  stale, or corrupt/unverifiable. Concurrent callers do one build and the
  remaining callers reuse it.
- Reports `reused`, `duration_ms`, and the unchanged `inventory_fingerprint` in
  `BuildDatabaseResult`; `build-db` still performs a forced full rebuild.
- Is safe when the output directory is read-only and the index already exists;
  an absent index in an unwritable directory fails explicitly.

`VerifiedCKLProvider` now uses that fast validation path for cold requests:
quick integrity verification plus manifest and source-signature matching plus
recomputed stored-payload fingerprint. A changed or tampered payload changes the
recomputed fingerprint and fails validation. Missing, stale, and corrupt outputs
are explicit:

- `stale_database_policy=error` raises a clear error (Docker, production, and
  Vercel behavior).
- `fallback_to_json` logs a warning with the specific reason and increments
  `json_fallbacks`, then loads authoritative JSON.
- Verification failures increment `index_integrity_failures` and log the
  database path and error.
- Vercel always fails closed for missing, stale, corrupt, or unverifiable
  indexes and rejects non-SQLite/overridden configurations.

Index generation remains outside the request path. The provider never builds
inside initialization; preparation is a local, Docker, or Vercel build step.
The existing full `verify-db` command remains available for full integrity and
JSON-equivalence checks. Documentation was updated in `README.md`,
`docs/local-development.md`, `docs/canonical_knowledge_library.md`, and
`docs/README.md`, and `Dockerfile` and `framework/canonical_library/vercel_build.py`
now use `prepare_database()`.

## 4. Optimizations implemented

All changes preserve existing research semantics, completeness, totals, facets,
source states, pagination, exact verse matching, qualifications, and stable
source-qualified identities.

- **Provider cold validation:** Replaced the full source inventory reload and
  full SQLite integrity check with quick structural verification, source content
  signature/manifest checks, and streaming `payload_json` fingerprint
  recomputation. Added explicit verification/fallback metrics and logs.
- **Normalization and references:** Cached normalized text and IDs, compiled
  normalization patterns, cached sorted Scripture book aliases, and cached
  reference-span parsing with a shared `standard_reference_spans()` helper.
- **Retrieval inventory indexing:** Replaced repeated expensive path traversal
  with deterministic `os.walk` inventory scanning while preserving exact
  `inventory_signature` and `inventory_content_signature` values.
- **Unified research service:** Cached canonical search text and reference
  spans, parsed query ranges once, reused cached canonical catalogue projections
  built from SQLite stored payloads without per-object revalidation or repeated
  `asdict`, replaced recursive text extraction with an iterative helper, and
  skipped excluded source collections early when active filters make them
  irrelevant. Cache views remain shallow and copy only when merging duplicate
  identities.
- **Study data and sources:** Cached schema readiness by path and file stamp,
  cached `get_source()` with invalidation on database changes (including
  misses), and combined source/reference lookups on one database connection.
- **SQLite repository:** Added streaming payload iterators used by catalogue
  caching, and exposed `integrity_mode` on repository verification.
- **JSON fallback:** The same normalization, alias-sorting, reference, and
  inventory-index improvements reduced JSON initialization from about 29 s to
  about 10.5 s without changing JSON acceptance or validation semantics.

## 5. Before-and-after performance measurements

### Environment and method

- Host: 4 vCPU AMD Ryzen Embedded V1500B, 8 GB RAM, Linux 7.0.44, Python 3.12.3,
  SQLite 3.45.1.
- Source snapshot: 687 CKL objects; unchanged source signatures:
  `inventory_signature=4760a8fff409fe4eea84e7ca71d1fc19592f1a20375a638d7bb36e7df6b5799e`,
  `inventory_content_signature=ccc9a70ae9a9c9f5ef154a1235798f441988ba09f537d66c86bf33b584004773`,
  `inventory_fingerprint=49a56467d3b935478be6dd585a48145726f3e0fd1051ec10f6f7a49b28438264`.
- Each cold request used a new Python process. Independently repeated samples
  are shown as median and range. SQLite used the existing 122 MiB index; JSON
  used `backend=json`.
- The multi-process benchmark measures `total_cold` from before service module
  imports and service construction, then reports provider initialization and
  the request after provider readiness separately. Warm samples reuse the same
  process and service. HTTP measurements use FastAPI `TestClient` in separate
  processes and include application construction.
- Browser usability was sampled once in Selenium: from opening the reader,
  selecting Psalm 82:1, opening Study Companion research, until the unified
  library reported `aria-busy=false`. This was 10.352 s including browser and
  page interaction steps; it is not a multi-sample browser TTI benchmark.

### Matched HTTP cold/warm baseline and optimized

| Configuration | Baseline cold | Optimized cold | Baseline warm | Optimized warm | Payload |
| --- | ---: | ---: | ---: | ---: | ---: |
| SQLite, Psalm 82 passage | 10.120 s (10.265 s diagnostic) | 1.443 s | 1.387–1.394 s | 0.405–0.448 s | 15,885 B |
| JSON fallback, Psalm 82 passage | 30.578 s (31.090 s diagnostic) | 11.244 s | 1.474–1.644 s | 0.422–0.609 s | 15,885 B |
| SQLite, Narrative Explorer warm | — | — | 1.387 s | 0.400 s | 53,335 B |
| JSON fallback, Narrative Explorer warm | — | — | 1.469 s | 0.428 s | 53,335 B |
| SQLite, first general search after passage | — | — | — | 1.561 s | 62,293 B |
| JSON fallback, first general search after passage | — | — | — | 1.864 s | 62,293 B |

Application import was 1.347–1.897 s in baseline profiles and 1.228–1.279 s in
optimized profiles; repeated multi-process import samples had median 1.247 s
(range 1.200–1.432 s), so reader startup did not regress. Serialization of a
15,426-byte benchmark result took 0.33 ms; HTTP response bytes were unchanged
for every compared query.

### Multi-process query measurements: SQLite indexed

| Query | Cold total median (range) s | Provider cold median s | Cold request after provider median s | Warm median (range) s | Known / returned / total | Bytes |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| Psalm 82 | 1.961 (1.953–1.969) | 0.763 | 0.675 | 0.411 (0.393–0.433) | 6 / 6 / 6 | 15,885 |
| Deuteronomy 32 | 2.447 (2.422–2.453) | 0.769 | 1.158 | 0.828 (0.800–0.854) | 29 / 20 / 29 | 49,686 |
| Genesis 6 | 2.319 (2.312–2.330) | 0.765 | 1.040 | 0.653 (0.642–0.713) | 26 / 20 / 26 | 54,410 |
| Isaiah 6 | 2.138 (2.115–2.175) | 0.802 | 0.817 | 0.497 (0.481–0.547) | 15 / 15 / 15 | 30,212 |
| Revelation 4 | 2.011 (1.994–2.041) | 0.765 | 0.724 | 0.447 (0.437–0.483) | 7 / 7 / 7 | 14,812 |
| Revelation 5 | 2.013 (2.007–2.049) | 0.767 | 0.737 | 0.459 (0.445–0.487) | 6 / 6 / 6 | 13,540 |
| Genesis 1 (high population) | 2.300 (2.294–2.313) | 0.766 | 1.021 | 0.647 (0.634–0.713) | 34 / 20 / 34 | 41,131 |
| Empty passage (Obadiah 1:99) | 1.723 (1.719–1.790) | 0.762 | 0.451 | 0.224 (0.214–0.235) | 0 / 0 / None | 1,540 |
| Global search: divine council | 3.007 (2.970–3.032) | 0.772 | 1.718 | 0.493 (0.477–0.537) | 78 / 20 / 78 | 62,293 |
| Global search: Psalm 82 | 3.334 (3.319–3.375) | 0.773 | 2.038 | 0.524 (0.501–0.647) | 5 / 5 / 5 | 15,426 |

Five independent SQLite provider cold samples were 0.760–0.772 s; warm
provider cache hits were 0.020–0.021 s.

### Multi-process query measurements: JSON fallback

| Query | Cold total median (range) s | Provider cold median s | Cold request after provider median s | Warm median (range) s | Known / returned / total | Bytes |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| Psalm 82 | 11.720 (11.715–11.724) | 10.517 | 0.690 | 0.433 (0.425–0.601) | 6 / 6 / 6 | 15,885 |
| Deuteronomy 32 | 12.396 (12.309–12.484) | 10.570 | 1.317 | 0.831 (0.827–0.832) | 29 / 20 / 29 | 49,686 |
| Genesis 6 | 12.099 (12.099–12.099) | 10.448 | 1.142 | 0.667 (0.659–0.671) | 26 / 20 / 26 | 54,410 |
| Isaiah 6 | 11.732 (11.732–11.732) | 10.448 | 0.775 | 0.541 (0.520–0.693) | 15 / 15 / 15 | 30,212 |
| Revelation 4 | 11.825 (11.825–11.825) | 10.521 | 0.759 | 0.469 (0.467–0.633) | 7 / 7 / 7 | 14,812 |
| Revelation 5 | 11.659 (11.659–11.659) | 10.404 | 0.732 | 0.475 (0.465–0.636) | 6 / 6 / 6 | 13,540 |
| Genesis 1 (high population) | 12.237 (12.237–12.237) | 10.603 | 1.108 | 0.660 (0.657–0.700) | 34 / 20 / 34 | 41,131 |
| Empty passage (Obadiah 1:99) | 11.477 (11.477–11.477) | 10.480 | 0.484 | 0.234 (0.233–0.247) | 0 / 0 / None | 1,540 |
| Global search: divine council | 13.016 (13.016–13.016) | 10.518 | 1.985 | 0.496 (0.487–0.680) | 78 / 20 / 78 | 62,293 |
| Global search: Psalm 82 | 13.233 (13.233–13.233) | 10.484 | 2.239 | 0.508 (0.505–0.696) | 5 / 5 / 5 | 15,426 |

Two independent JSON provider cold samples were 10.563 and 10.602 s; warm
provider cache hits were 0.022 s. JSON remains slower on cold start because it
must parse and validate the authoritative sources, but warm requests match
SQLite behavior.

### Stage details after optimization

- SQLite cold Psalm 82 HTTP stages: provider 0.666 s, quick verify 0.526 s,
  source content signature 0.092 s, recomputed fingerprint 0.095 s,
  archaeology 0.389 s, maps 0.140 s, projection 0.044 s, passage lookup 0.010 s,
  total 1.447 s.
- JSON cold Psalm 82 HTTP stages: JSON repository construction 10.514 s,
  archaeology 0.419 s, maps 0.145 s, projection 0.044 s, passage lookup 0.007 s,
  total 11.357 s.
- Warm Narrative Explorer builds in the SQLite benchmark were 0.405–0.658 s
  total; per-stage warm work was about 0.025–0.031 s CKL, 0.124–0.135 s maps,
  0.217–0.383 s archaeology, and 0.031–0.109 s projection.
- First general search builds the canonical catalogue; warm global searches are
  0.49–0.52 s in both configurations. Global search requests with a cold
  provider take about 2.49–2.81 s at the request level; benchmark cold totals
  add about 0.5 s for service module import/construction.
- Indexed passage cold requests meet the under-3-second goal. Warm passage
  retrieval is under 1 second for all measured passages. JSON fallback cold
  initialization remains above the 3-second goal and is reported as a
  limitation.

## 6. JSON and SQLite result-equivalence verification

- `tests/test_unified_research_performance.py` compares JSON and SQLite unified
  results across focused queries and verifies cache reuse; it passes.
- `tests/test_ne6r2_projection_parity.py` compared the full real CKL JSON and
  SQLite projections and passed.
- A separate real-data comparison ran 11 exact queries against the same source
  snapshot and a built index: eight passages (Psalm 82, Deuteronomy 32,
  Genesis 6, Isaiah 6, Revelation 4, Revelation 5, Genesis 1, and empty
  Obadiah 1:99), two global searches (`divine council`, `Psalm 82`), and an
  unscoped `scope=all` query. All 11 responses were byte-identical
  (`all_equal=true`); for example, Psalm 82 had matching SHA-256
  `48d33d22581ff55348278af3432567d4961461a949d822ef9471ba37cfec0bfa`
  and 15,885 bytes in both configurations. Totals, returned records, source
  states, pagination, and exact verse sets were identical.
- Existing `tests/canonical_library/test_sqlite_storage.py` passed, preserving
  source attribution, claims, evidence, and relationship storage semantics.

## 7. Packaging and deployment compatibility

### Supported launch procedure

Local source checkout:

```bash
python -m pip install -e ".[dev]"
python -m framework.canonical_library prepare-db --output .bhf/ckl.sqlite
uvicorn bhf_web.app:app --reload --host 127.0.0.1 --port 8000
```

`prepare-db` reuses a current verified index (740 ms measured for the 122 MiB
index) and rebuilds atomically when needed. For strict local failure instead of
JSON fallback, set
`BHF_CKL_BACKEND=sqlite BHF_CKL_DATABASE_PATH=.bhf/ckl.sqlite BHF_CKL_STALE_DATABASE_POLICY=error`.
Use `python -m framework.canonical_library verify-db --database .bhf/ckl.sqlite`
for the full check and `build-db` only for a forced rebuild. With
`BHF_CKL_BACKEND=json`, the authoritative JSON path remains available.

Docker:

```bash
docker build -t bhf .
docker run --rm -p 8080:8080 bhf
```

The image build runs `prepare-db --output /app/.bhf/ckl.sqlite` and
`verify-db --skip-fingerprint`; the runtime environment forces SQLite, the
packaged index path, stale policy `error`, and read-only repository access. The
existing image index is visible at runtime without a rebuild. No production
deployment or infrastructure was changed. A full Docker image build was not run
in this environment because it downloads external Tyndale and lexical sources;
Dockerfile, Compose, and their configuration tests were inspected and updated.

Wheel:

```bash
python -m venv .venv
. .venv/bin/activate
pip install biblical_hermeneutics_framework-*.whl
ckl prepare-db --output .bhf/ckl.sqlite
uvicorn bhf_web.app:app --host 127.0.0.1 --port 8000
```

`ckl prepare-db` defaults its JSON root to the installed package inventory.
The wheel build succeeded with `pip wheel --no-deps --no-build-isolation`
(48,350,472 bytes, 1,066 files, 687 object JSONs) and does not contain
`framework/canonical_library/data/ckl.sqlite`, consistent with the existing
release architecture where generated `.bhf` artifacts are not committed.
Installed-wheel verification built the index in 42.846 s, reused it in 740 ms,
verified schema 4 / retrieval index 3, and a wheel-based `TestClient` cold
Psalm 82 request returned HTTP 200 with 6 records and 15,885 bytes in 1.410 s
when the study database was initialized.

Vercel:

`pyproject.toml` retains the build command
`python -m framework.canonical_library.vercel_build`. It now calls
`prepare_database()` for `framework/canonical_library/data/ckl.sqlite`, then
runs full `verify_database(compare_fingerprint=True)` and rejects local `.bhf`
output paths. Runtime configuration forces SQLite, the packaged index and source
root, stale policy `error`, and read-only access; conflicting backend/path/stale
overrides fail. Missing, stale, corrupt, or unverifiable indexes fail closed.
No Vercel deploy was performed. `tests/test_vercel_ckl_index.py` passed 9 tests
with the pre-existing config expectation failure noted below.

## 8. Editorial isolation checks

The authoritative archive invariants were confirmed unchanged:

- 610 draft observations.
- 2,351 Scripture relationships (sum of observation relationship counts).
- 20 draft research trails.
- 479 public catalogue episodes.
- Zero public Naked Bible observations.

No file under `framework/research/naked_bible/`, the consolidation trail files,
or `bhf_web/data/naked_bible_public.json` was modified. The CKL SQLite index
contains only the authoritative CKL inventory and adds no editorial data.

Public retrieval still uses the publication-gated public projection. Public
requests return no draft records, totals, facets, or cursors; local preview is
disabled by default and requires both `BHF_LOCAL_EDITORIAL_PREVIEW=1` and a
local/development environment, and is rejected in production, Vercel, and known
deployment runtimes. Preview responses retain `no-store, private` and
preview-bound cursors. Service-worker offline behavior and shared caches were
not changed. Passing editorial tests include
`tests/test_naked_bible_editorial_preview.py`,
`tests/test_naked_bible_public_projection.py`, and
`tests/test_naked_bible_research.py`, plus the unified route's public/preview
isolation coverage.

## 9. Actual test results

Commands were run in the worktree with the project virtual environment and
`PYTHONPATH` set to the worktree.

- Framework validation: `python tools/validate.py framework/` — **94 modules
  valid**.
- Frontend suite: `node --test tests/frontend/*.test.js` — **269 passed, 0
  failed**.
- New index lifecycle and unified performance tests
  (`tests/test_ckl_index_lifecycle.py`, `tests/test_unified_research_performance.py`)
  — **15 passed**.
- Broader affected backend set
  (`tests/test_unified_research.py`, `tests/test_unified_research_route.py`,
  `tests/test_archaeology_resolver.py`, `tests/test_archaeology_service.py`,
  `tests/test_db_connection_read_only.py`,
  `tests/canonical_library/test_sqlite_storage.py`,
  `tests/test_verified_ckl_provider.py`,
  `tests/test_narrative_explorer_projection.py`) — **148 passed** in 160.85 s.
- Editorial, unified, and research regression set
  (`tests/test_naked_bible_editorial_preview.py`,
  `tests/test_naked_bible_public_projection.py`,
  `tests/test_naked_bible_research.py`, `tests/test_unified_research.py`,
  `tests/test_unified_research_route.py`) — **56 passed** in 4.91 s.
- Full JSON/SQLite projection parity:
  `tests/test_ne6r2_projection_parity.py` — **1 passed** in 67.32 s.
- Vercel, startup, packaging, Compose, read-only, lifecycle, and performance set
  — **41 passed, 1 failed** in 17.30 s. The failure is the pre-existing
  `test_vercel_config_runs_source_build_and_includes_ckl_and_tyndale_runtime_inputs`:
  `vercel.json` has an additional `bhf_web/data/naked_bible_public.json`
  include pattern while the test expects two patterns. It fails identically on
  a clean `bcbf5c47` worktree and was not changed by this phase.
  Running `tests/test_vercel_ckl_index.py` without that test gave **9 passed**.
- Focused Selenium research workflow suite
  (`tests/gui/test_unified_research_library.py`) with
  `BHF_ENVIRONMENT=local BHF_TEST_MODE=true BHF_LOCAL_EDITORIAL_PREVIEW=1` —
  **17 passed** in 103.84 s. Without the local preview gate opt-in, the
  preview collection case correctly returned 404 and failed that assertion;
  setting the documented gate made the complete focused suite pass. A
  temporary browser timing test returned **10.352 s** to research usable. The
  full non-slow GUI suite was not rerun; the three baseline failures documented
  in Phase 5D.5 remain separate tracked issues.
- Archive consolidation/reconciliation legacy suites
  (`tests/test_naked_bible_consolidation.py`,
  `tests/test_naked_bible_reconciliation.py`) produced **4 failed, 5 errors**
  while the combined batch also had **82 passed**. All failures are in
  unchanged legacy files expecting 607 observations or baseline ledger values
  that conflict with the current 610-observation archive; a representative
  failure (`test_unique_identity_and_separate_sources`) was reproduced on clean
  `bcbf5c47`. They were not weakened or altered by this phase.
- Dependency audit `tests/test_project_dependencies.py` — **2 passed, 1
  failed** in 2.16 s, reporting the existing undeclared direct imports
  `anthropic` and `starlette`. This phase adds no third-party dependency.
- Wheel build and smoke: wheel built successfully (48,350,472 bytes);
  `ckl prepare-db` build 42.846 s, reuse 740 ms, verify passed; installed-wheel
  cold request returned HTTP 200 in 1.410 s.
- `git diff --check` passed. Generated `.bhf/ckl.sqlite` and `.bhf-data` files
  remain ignored and are not committed.

The benchmark and test runs were not able to execute a full Docker image build
or a full non-slow GUI suite in this environment; those are reported as not
checked here rather than claimed as passed.

## 10. Remaining limitations

- JSON fallback cold initialization remains about 10.4–10.6 s, above the
  3-second cold-request goal. Indexed SQLite startup meets the goal; deployments
  should prepare or bundle the index and use a fail-closed stale policy.
- A full `prepare-db` build from JSON takes about 42.8 s and produces a 122 MiB
  local index. This is deliberately build-time work; it is not performed in the
  request path. The index is not committed and must be generated by the
  documented local/wheel step or baked into Docker/Vercel builds.
- Pathological cold global searches with a cold provider and first canonical
  catalogue build are near 3 seconds (benchmark cold total 3.0–3.3 s including
  harness service construction; request-level about 2.5–2.8 s). Warm global
  searches are about 0.5 s.
- Browser usability was sampled once at 10.352 s including Selenium page and
  component interactions; it was not profiled into network, rendering, and
  interaction components, and no multi-sample browser TTI measurement was made.
- Cross-process preparation locking uses POSIX `fcntl`; Windows relies on the
  in-process lock and atomic replacement, so concurrent multi-process
  preparation on Windows is not tested.
- Full `verify-db` remains intentionally expensive because it verifies full
  integrity and JSON equivalence; use `prepare-db` for routine idempotent
  preparation.
- The legacy consolidation/reconciliation tests, the three documented baseline
  GUI failures, and the undeclared `anthropic`/`starlette` dependency findings
  remain separate pre-existing tracked issues. They were not silently fixed or
  suppressed in this performance phase.
