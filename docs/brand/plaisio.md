# PLAISIO visual identity

**Scripture in context.** Read. Explore. Reflect.

PLAISIO is the Scripture study app built on the Biblical Hermeneutics Framework
(BHF). The name comes from πλαίσιο, Greek for framework or context.

The mark pairs an open leaf with a thin frame. The leaf refers to the printed
page and the frame represents the context around a passage. The silhouette
stays legible at favicon size. The standard icon uses rounded corners, and
the maskable icon fills its canvas and keeps the mark inside the central safe
area. The icon set includes the SVG mark and favicon, 192 px and 512 px standard
PNG icons, a 512 px maskable PNG, and a 180 px Apple touch icon.
[Icon assets](../../bhf_web/static/icons/)

## Color and type

| Role | Light | Dark |
| --- | --- | --- |
| Page | Parchment `#F5F1E7` | Night `#19211D` |
| Scripture and main text | Ink `#28312B` | Parchment `#F5F1E7` |
| Primary actions and active navigation | Olive `#626C4A` | Antique Gold `#C1A679` |
| Decorative accents | Bronze `#9B8056` | Antique Gold `#C1A679` |

The semantic tokens cover raised and muted surfaces, borders, secondary text,
focus, hover, disabled actions, and selection. Bronze is used for accents and
borders. Error, warning, success, map, and highlight colors retain their own
meaning. Georgia with system serif fallbacks is used for Scripture and the
wordmark, and the existing system sans stack serves controls and note editing.
The reader retains the Phase 1 reading measure, line spacing, verse hierarchy,
and touch targets. [Theme tokens](../../bhf_web/static/styles/theme.css)

Measured foreground and background contrast ratios are 11.90:1 for Ink on
Parchment, 4.95:1 for Parchment on Olive, and 7.05:1 for Night on Antique Gold.
Muted verse numbers on selected text measure 5.22:1 in light and 5.56:1 in
dark. Focus rings against card surfaces measure 7.58:1 and 8.86:1,
respectively.

## Application compatibility

The new manifest explicitly identifies the same app as the implicit ID from the
original root start URL. The start URL, service-worker URL and scope, and origin
stay the same. The versioned shell and static caches load the new visuals while
versioned API caches retain downloaded responses across shell releases. BHF
package names, IndexedDB and local storage keys, API routes, vault formats, and
deployment configuration continue to serve the application.

Service-worker activation removes old shell and static caches while retaining
all versioned BHF API caches. This preserves offline API data for direct upgrades
from older supported installations.

The Chromium upgrade check loaded the old worker and manifest, saved a fixture
note, deployed the new shell to the same local origin, and reloaded offline.
The previous note, theme setting, IndexedDB database, and cached API response
were available after activation. Chromium reported zero installability errors.

## Browser review

Chromium rendered the reader at 320, 390, 768, and 1440 CSS pixels in both
themes. The viewport checks covered loaded Scripture, brand assets, active
navigation, and horizontal overflow. Local captures use the KJV reader with
Narrative Explorer enabled.

- [Desktop before and after at 1440 px](desktop-comparison.webp)
- [Mobile before and after at 390 px](mobile-comparison.webp)
- [Highlight, HEAR editor, and Narrative Explorer on mobile](mobile-study.webp)

Native launcher and iOS home-screen update behavior still need device coverage.
