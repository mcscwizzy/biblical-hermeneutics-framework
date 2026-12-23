# Archaeology Evidence

Archaeology is a first-class PLAISIO evidence domain, peer to CKL. It owns sites,
artifacts, inscriptions, excavations, dating, uncertainty, media, licensing,
attribution, provenance, and Scripture relationships. CKL owns curated biblical
and interpretive context. The domains use stable cross-domain IDs and do not
duplicate media or evidence prose.

PLAISIO archaeology has three boundaries:

1. SQLite archaeology records are deterministic evidence and relationship data.
2. Legacy CKL archaeology objects are compatibility-only references, not the
   authoritative evidence source.
3. The reader and map workspace present retrieved evidence; AI is optional explanation.

Structured CKL `evidence_items` can reference a record here with an
`external_references` entry such as `{"domain": "archaeology-item", "id":
"sennacherib-prism"}`. That link lets CKL explain why the evidence is relevant
to a passage and label its chronology, while this domain remains authoritative
for the item description, site, Scripture links, media, rights, and
attribution. The same artifact should not acquire a second copied image or an
independent catalog identity in CKL.

Archaeology should be described responsibly. A record may support historical
context, demonstrate the existence of a person/place/practice, or provide
comparative evidence. It should not be described as proving a theological
conclusion unless a specific claim and evidence genuinely warrant that wording.

## Storage and retrieval

### Database paths

The study database path depends on the execution environment:

- **Normal local execution:** the runtime data directory defaults to
  `.bhf-data` (relative to the process working directory). The study database
  is `.bhf-data/study.sqlite`.
- **Docker Compose:** `docker-compose.yml` sets `BHF_DATA_DIR=/app/.bhf-data`
  and `BHF_STUDY_DB_PATH=/app/.bhf-data/study.sqlite`, and mounts the host
  directory `./.bhf` at `/app/.bhf-data`. The container path
  `/app/.bhf-data/study.sqlite` is therefore the same database as the host
  path `./.bhf/study.sqlite`. The container entrypoint runs
  `initialize_database` on that container path before serving requests.
- **Explicit override:** `BHF_STUDY_DB_PATH`, when set, always takes
  precedence over the default path derived from `BHF_DATA_DIR`. The runtime
  and `initialize_database()` use that explicit path.

Use the database for the environment you are inspecting:

```bash
# Normal local execution
python3 tools/report_archaeology_coverage.py --database .bhf-data/study.sqlite
sqlite3 .bhf-data/study.sqlite

# Docker Compose: inspect the same database from the host,
# or run a command inside the container.
sqlite3 .bhf/study.sqlite
docker compose exec bhf-web python3 tools/report_archaeology_coverage.py \
  --database /app/.bhf-data/study.sqlite

# Explicit BHF_STUDY_DB_PATH override (use the overridden path everywhere)
BHF_STUDY_DB_PATH=/custom/study.sqlite python3 tools/report_archaeology_coverage.py \
  --database /custom/study.sqlite
```

Do not run a local check against `.bhf/study.sqlite` for normal local
development: that file is the host side of the Docker Compose mount. Do not
target `.bhf-data/study.sqlite` inside a Compose container: the container uses
`/app/.bhf-data/study.sqlite`.

### Seed ownership policy

Reviewed seed content in `bhf_agent/archaeology_content.py` (including the
expansion data merged into it) is the source of truth for seed-managed
archaeology records. For those records, fields present in the content source
are authoritative: migrations refresh them so stale local metadata is repaired.
Make manual corrections to seed-managed records in the content source, not in a
local SQLite database.

A local database edit to a seed-managed record can be replaced by a later
refresh. User-created records, custom Scripture links that are not in the
content source, and unrelated media are never deleted or rewritten by seed
upserts. A seed entry with missing source metadata does not erase existing
valid source metadata. Seed refreshes are deterministic and idempotent.

### Source type and license metadata

`source_type` describes what kind of source a record is (for example,
`Institutional source`, `Museum catalog`, `Scholarly publication`, or
`Peer-reviewed research`). `license` describes actual reuse permissions.
When reuse terms are unknown, the value is explicitly `Not recorded`; it does
not imply permission to redistribute or cache the source. Public web
accessibility is not redistribution permission. Media records keep their own
separate rights fields and policy. External evidence references may also carry
a `scope` note that states what a source actually verifies.

Existing `archaeology_sites`, `archaeology_items`, and
`archaeology_scripture_links` records remain the canonical deterministic
index. `archaeology_media` stores zero or more media records for one existing
item or site. Passage resolution prioritizes Scripture-link overlap, then
carefully matched canonical names, and returns at most eight cards.

The Study Companion keeps **Archaeology for this Passage** separate from
**Browse All Archaeology**. Passage cards show only resolver results with a
recorded Scripture-link overlap and expose the matching link's relationship
type and notes; name-in-text candidates without a recorded link do not become
passage evidence. The full catalog remains available from its own browse view.

The same two retrieval modes exist for People, Themes, Timeline, and Canonical
Knowledge: passage mode uses passage context, while Explore mode browses
the larger canonical catalog. Their current views show passage-related counts
or empty states, but their labels do not make the browse-versus-passage split
as explicit. This archaeology fix does not change those collections.

The existing map service remains the map implementation. Archaeology cards use
the existing map workspace and stable item/site IDs.

## Evidence versus interpretation

Evidence records describe what an artifact, site, inscription, or excavation
record is, its date/period, location, source, confidence, and cautions. Each
enriched item also carries structured `evidence_details`: what is physically
present, discovery context, dating basis, evidence summary, passage relevance,
scholarly context, current location, an interpretive caution, and reviewed
external provenance references where applicable. Blank fields remain blank
rather than being filled with generated prose. CKL objects may
explain relevance and scholarly context, but detailed media catalog data does
not belong in universal CKL prose.

User-facing confidence should remain qualified: strong evidence, probable,
possible, or disputed. The `bhf_caution` field is shown with the card rather
than hidden from the reader.

## Media rights policy

Internet accessibility is not redistribution permission. Every media record
has a rights state:

- `public_domain`, `cc0`, `cc_by`, `cc_by_sa`, or `other_redistributable` may
  be bundled only when `can_redistribute` and `can_cache` are both true.
- `remote_display_only` and `link_only` remain outbound metadata only.
- `unknown` fails closed: it cannot be bundled, cached, or copied locally.

CC BY and CC BY-SA records require attribution metadata. Attribution survives
API serialization, online cards, and permitted offline packs. Missing or
invalid licenses must fail validation rather than silently permit copying.

The UI never proxies arbitrary third-party images. It renders only media that
has explicit redistribution/cache permission; otherwise it provides source
and rights metadata or an outbound source link.

## Importing records

Imports are explicit and manifest-driven. Application startup does not crawl
provider APIs. The provider interface lives in
`bhf_agent/archaeology_import.py`. `WikimediaCommonsProvider` uses the
MediaWiki API for candidate searches and exact reviewed-file metadata; it does
not scrape rendered HTML or select the first search result automatically.

The initial reviewed file manifest is
`data_sources/archaeology/wikimedia-manifest.json`. It maps one stable Commons
`File:` identifier to one BHF item ID. It currently covers Tel Dan, Mesha,
Siloam, the Black Obelisk, Cyrus Cylinder, the Pools of Siloam and Bethesda,
Lachish, Caesarea, Jericho, Capernaum, and Qumran.

```bash
python tools/import_archaeology.py \
  --provider wikimedia \
  --manifest data_sources/archaeology/wikimedia-manifest.json \
  --database .bhf-data/study.sqlite
```

The importer fetches canonical source and image URLs, thumbnails when Commons
provides them, creator/credit, license name and URL, external file ID, and
dimensions. It normalizes only public domain, CC0, CC BY, CC BY-SA, and a
reviewed explicit attribution-only Commons license as reusable. Unknown and
non-free metadata remain non-cacheable and non-redistributable.

`data_sources/archaeology/full-coverage-wikimedia-manifest.json` is the
separately reviewed completion batch for the former text-first records. It
maps one exact Commons file to every remaining archaeology item. A few entries
are deliberately labelled as site or visual context rather than as a direct
photograph of a specific deposit or disputed identification; the caption keeps
that distinction visible.

The reviewed completion batch is now included in the built-in seed data and
is applied automatically to both new and existing local study databases. Use
the explicit import command only to refresh provider metadata after a review:

```bash
python tools/import_archaeology.py \
  --provider wikimedia \
  --manifest data_sources/archaeology/full-coverage-wikimedia-manifest.json \
  --database .bhf-data/study.sqlite
```

When adding an image: choose the exact file during review, record it in the
manifest, run the import against a clean database, inspect the rendered card
and attribution, and keep the evidence source separate from the image source.
The fixture provider remains available for isolated importer tests.
`MetOpenAccessProvider` is also available for exact reviewed object IDs. It
imports only records whose API payload says `isPublicDomain: true` and includes
a primary image; its initial manifest is
`data_sources/archaeology/met-manifest.json`.

Open Context's Iraq Heritage Program is represented as reviewed local
provenance metadata in
`data_sources/archaeology/opencontext-provenance-manifest.json`. The public
project JSON-LD record is CC BY 4.0 and is rendered as an outbound data-source
link for relevant Nimrud records. No live Open Context provider runs at startup
or study time: individual subject JSON endpoints were browser-challenge
protected during evaluation, so a runtime fetch would not be dependable or
compatible with deterministic retrieval.

The cross-period corpus review is recorded in
`data_sources/archaeology/corpus-expansion-manifest.json`. It adds the
Merneptah Stele, Shoshenq I's Karnak relief, the Arad ostraca, the Temple
Warning inscription, and the Gallio inscription. Each record preserves a
reviewed institutional or academic source URL and a specific interpretive
caution. Each now also has one exact reviewed reusable Commons image, with
its media ID, file page, and license recorded in the same manifest.

`data_sources/archaeology/babylon-context-manifest.json` records the separate
source review for the text-first Babylon / Ishtar Gate context record. It is
linked narrowly to Daniel 1. Its associated 1932 Library of Congress Commons
photograph is separately rights-reviewed and is a visual aid only.

## Offline behavior

The optional `archaeology` offline pack contains text metadata, structured
evidence details, Scripture relationships, coordinates, source information,
and only explicitly redistributable/cacheable media. Unknown, remote-only,
and link-only media are excluded. The current pack exports reviewed media
metadata and URLs; a later downloader can choose bounded thumbnails without
changing the rights boundary. The pack is not required for the PWA core.

## Adding a record or media

Reuse existing site/item IDs. Add Scripture links only when the relationship
is specific enough to avoid generic collisions. For media, provide a stable
ID, exactly one item/site relationship, source URL, rights state, license
metadata, and attribution where required. Validate the record before review;
do not add an image merely because it is visible on a public website.

## Implementation status

Infrastructure is complete, and the curated corpus has 75 substantive records
across Bronze Age comparative context, the kingdoms, Assyrian and Babylonian
periods, Persian Yehud, Second Temple Judaism, and the Roman worlds of the
Gospels, Acts, and Revelation. Each record now has one rights-reviewed,
reusable image (100% item coverage), including appropriate site-context images
where no direct image of a particular deposit is available. The caption and
source record make those limits visible; a visual aid is never evidence beyond
what it actually depicts.

Current Scripture-link coverage includes 45 OT-linked and 26 NT-linked
records. Important clusters include 2 Kings 18 / Isaiah 36, Jerusalem's late
Judah destruction, John’s Second Temple settings, Acts 18–19, and every city
in Revelation 2–3. The corpus is an ongoing curated expansion, not a complete
catalogue.

Run the developer report to see the current count, periods, OT/NT balance,
media coverage, source domains, links, and known gaps:

```bash
python3 tools/report_archaeology_coverage.py --database .bhf-data/study.sqlite
```

The report is a planning aid for the next review batch. New records need a
specific institutional or academic archaeological source and structured
evidence/caution fields. New media must be reviewed separately against an
exact provider file or object ID, imported through a manifest, and remain
rights-safe for offline use. The Babylon/Ishtar Gate image remains a 1932
public-domain Library of Congress photograph of the gate at Babylon, rather
than a later museum reconstruction.
