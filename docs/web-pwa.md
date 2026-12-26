# Using the PLAISIO website and PWA

The same FastAPI application serves the hosted PLAISIO website, a self-hosted
website, and the installable Progressive Web App (PWA). The PWA is not a
separate native application; it is the PLAISIO website installed with a
standalone window, service worker, browser caches, and IndexedDB storage.

Narrative Explorer is the primary passage-evidence exploration experience.
Generated BHF Commentary was retired in NE7R3 and its old generated routes
return HTTP 410; the separate Tyndale Open Study Notes reader remains active.

## Open the website

The public beta website is <https://plaisio-bible.vercel.app/>. For a local
install, open your self-hosted address such as <http://localhost:8080>.

Hostnames in tests, Git history, screenshots, or personal reverse-proxy
examples are not public addresses. Use the public beta address above or your
own deployment.

## Read and study

The main workspace contains the Bible reader and a study panel.

1. Choose a translation, book, and chapter.
2. Read the chapter or select a verse range.
3. Use deterministic study tools to inspect evidence, save work, or continue
   exploring.

The **Explore** section has two areas. **Research for the current passage**
shows chapter-wide research when no verse is selected and prioritizes research
linked to the selected verse or verses. **Explore research collections**
provides the Research Library, subject categories, the Naked Bible podcast
catalogue, Research Trails, and other collections. Selection changes update the
passage area for the current book, chapter, and verses, so earlier research is
not shown for a new passage. The same passage discovery is available in the
Passage study view, so users do not need to understand the difference between
Passage and Explore mode.

ASV and KJV are bundled. The translation manager can install approved sources
or import a lawfully obtained XML translation into the current browser for
device-only use. See [Translations](translations.md) for formats and licensing.

Selecting text or opening a verse action menu provides study actions such as:

- Full, historical, cultural, and literary context.
- Cross references and related Old Testament themes.
- New Testament fulfillment analysis.
- Translation comparison, timeline, maps, and word study.
- Notes, highlights, and saved studies.

Word study uses generated source-language dictionaries and verse-token data
when present. If deterministic lexical data is unavailable, PLAISIO should say
so instead of substituting a confident definition from model memory.

## Navigation on desktop and mobile

The labeled application dock groups actions by purpose: **Bible** (the
Scripture reader), **My Study** (Notes, New note, and saved studies), **Explore**
(research library, passage research, maps, archaeology, and collections), and
**More** (workspace restore and settings).
On larger screens the reader and study workspace remain side by side. On phones
and compact tablets the dock switches between full-screen reader and workspace
views while preserving the current passage and selection. On phones the reader
uses a compact two-row toolbar with passage, translation, search,
reading-appearance, and tabs controls. Scrolling down hides the sticky header
and toolbar; scrolling up, returning to the top, opening a control, or
interacting with the toolbar reveals them. A viewport change keeps the toolbar
visible until the next scroll gesture. Reading appearance preferences stay in
the current browser.

Explore includes passage research in both the Explore and Passage study views.
It also includes maps and journey views. Some map tiles or outbound reference
links can still need a network connection even when the map data pack is
installed.

## Install the PWA

PWA installation requires HTTPS, except browsers treat `localhost` and
`127.0.0.1` as secure development origins. The public beta site uses HTTPS.
Installation flow and offline behavior are unchanged from hosted PLAISIO to a
self-hosted deployment.

### Chrome or Edge on desktop

1. Open PLAISIO and wait for the page to finish loading.
2. Use the install icon in the address bar or the browser menu's app-install
   action.
3. Confirm that PLAISIO opens in a standalone window.

### Android

1. Open PLAISIO in Chrome.
2. Use **Install app** in PLAISIO settings or **Install app / Add to Home screen**
   from the browser menu.
3. Launch PLAISIO from the new home-screen icon.

### iPhone or iPad

1. Open PLAISIO in Safari.
2. Tap **Share**.
3. Choose **Add to Home Screen** and confirm.

iOS uses this manual share flow rather than the Chromium install prompt.

### Uninstall the PWA

Use the operating system or browser's normal app-uninstall action. Uninstalling
the icon may leave site data behind. To remove cached packs and local records,
also clear PLAISIO's storage in the browser's site settings. Export your offline
data first if you want to preserve notes, highlights, or saved studies.

## What works offline

After one successful online load, the service worker caches the application
shell and static assets. PLAISIO also warms installed translation data and
supports installable data packs.

| Capability | Offline behavior |
|---|---|
| App shell and bundled assets | Cached by the service worker. |
| ASV/KJV and installed translations | Readable after their data has been warmed. |
| Local Bible search | Runs against cached translation data. |
| Canonical Context | Available after the study pack is installed. |
| Maps and journeys | Core data is available after the maps pack is installed; external tiles/links may not be. |
| Notes, highlights, saved studies | Stored for the browser profile in IndexedDB and available offline. |
| Imported translations | Device-only and available from that browser profile. |
| Translation downloads and licensed-provider content | Require a network/provider. |

The `study` and `maps` packs are installed by default after a successful online
load. The larger `sources` pack is optional and must be installed explicitly
from the offline controls. The Maps service also keeps a small browser-local
cache (16 entries and 2 MiB maximum) under `bhf.map-service:v2:` keys. On load
it removes legacy unbounded `bhf.map-service:` entries and keeps working when
browser storage is blocked or unavailable.

Community beta research from the Naked Bible Podcast is bundled with the
application and included in the deployment. The service worker does not use
HTTP caching for research library, trail, or public observation detail routes,
so those responses stay current when the device is online.

Research summary cards use concise labels: **Public beta**, **Community
review**, **AI-assisted**, and **Not formally reviewed**. They do not repeat
generic disclosure paragraphs. A summary card shows **Limit** only when the
record has a substantive qualification, uncertainty, caution, or disputed
relationship. Each full record still shows the complete disclosure, transcript
reuse statement, source attribution, verification status, competing
interpretations, evidence limits, and provenance.

Each shell release refreshes cache keys for bundled research scripts and styles
with the service worker cache version. Existing Safari and installed-PWA
profiles therefore request the current research interface instead of reusing
stale versions, while upgrades remove only old shell/static caches and preserve
`bhf-api-v*` responses and IndexedDB personal study data (notes, highlights,
saved studies, imported translations, and offline packs). The current shell
cache is `bhf-shell-v79` and `bhf-static-v79`. Refreshed reader assets use
`20261225reader2` cache keys for `style.css`, `reader.css`, `htmx-search.js`,
`htmx-lite.js`, `reader-appearance.js`, `MapPanel.js`, and `mapService.js`, with
`reader-gesture.js` at `20261225reader1`. The Playwright WebKit suite
(`tests/webkit/`) covers Dig Deeper research, the research library, detail
navigation, an existing PWA upgrade on an iPhone-sized viewport, and the Phase
6F Explore passage research flow.

## Manage offline storage

The settings sheet provides:

- **Install app** — opens the browser install prompt when supported, or shows
  the platform-specific browser steps for manual installation.
- **App update** — clears rebuildable/API cache data, preserves personal local
  records and device-imported translations, and asks the service worker to
  check for a new shell. The button reports when an update is available.
- **Offline readiness** — summarizes the service worker, translations, packs,
  local records, and queued mutations.
- **Refresh offline data** — re-downloads rebuildable installed data without
  clearing user-created records.
- **Clear offline cache** — removes rebuildable cache entries while preserving
  notes, highlights, saved work, queued map mutations, and device-imported
  translations.
- **Export offline data** — downloads a JSON snapshot of browser-local records
  and pack metadata.
- **Import offline data** — merges a prior snapshot into the current browser
  profile without clearing existing records.
- **Encrypted study vault** — downloads or restores an end-to-end encrypted
  portable copy of notes, highlights, saved studies, and map studies. Restores
  merge newer records and retain an explicit conflict copy if needed.
- **Share notes and studies** — sends a readable copy to Apple Notes, Google
  Keep, or another installed sharing target. This is an export, not two-way
  sync.
- **Cloud study sync** — synchronizes the encrypted vault with configured
  OneDrive or iCloud/CloudKit accounts. A deployment must enable a provider
  before its connection control becomes available.

Exported snapshots intentionally exclude provider credentials.

## Updates and stale content

When a new PLAISIO release changes the service worker, the PWA installs the new
shell and removes old versioned caches. **App update** also clears rebuildable
API/offline data so backend changes are fetched again, while preserving local
records and device-imported translations. Use **Refresh offline data** afterward
when the shell or installed data packs need to be rebuilt.

## Privacy and data boundaries

- PWA storage belongs to the current browser profile and origin until the user
  explicitly creates a Study Vault or connects a configured cloud provider.
- Cloud providers receive the encrypted Study Vault, not the passphrase or PLAISIO
  AI credentials. Apple Notes and Google Keep receive only the readable copy a
  person explicitly shares.
- Device-imported translations and offline records are not included in Git or
  a Docker image.
- Server-side `.bhf-data/study.sqlite` data and browser IndexedDB are separate
  storage layers. Export browser data before clearing site storage.
- Map-note mutations may queue for replay when connectivity returns. Notes,
  highlights, and saved studies are treated as device-local PWA records.
- Optional agent conversation memory is a separate server setting and is off
  by default.

## Report a problem

Use [GitHub Issues](https://github.com/mcscwizzy/plaisio/issues)
to report an application bug, an incorrect Scripture association, a source
attribution concern, or a research inaccuracy. Do not include private notes,
highlights, vault passphrases, or personal study records in an issue.

## Troubleshooting

**No install option appears:** confirm the page is on HTTPS or localhost, reload
after the service worker registers, and check whether the browser supports PWA
installation.

**The app opens offline but a study area is empty:** reconnect, open settings,
install or refresh the relevant study, maps, sources, or translation data.

**A PWA update looks stuck:** use **App update**. It clears rebuildable/API
cache data, checks for a new shell, and reloads the app. Reload all PLAISIO windows
if one still shows the old shell. Refresh the data packs afterward if needed.

For provider configuration, encryption details, and recovery guidance, see
[Study Vault Sync](study-vault-sync.md).
