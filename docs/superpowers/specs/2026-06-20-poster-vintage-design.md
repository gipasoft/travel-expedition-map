# Poster "USA Western Parks" — Vintage Deluxe Design

**Date:** 2026-06-20
**Status:** Approved design, pending spec review
**Branch:** phase-1

## Goal

Raise the graphic quality of the generated expedition poster to approach the
look of a hand-illustrated vintage travel poster (reference: a ChatGPT-generated
image the user liked), **while keeping the route geographically correct** (the
reference image had the wrong route; this project has the right one).

Target fidelity: ~80–85% of the reference's vintage feel. The remaining ~15%
(AI-painted terrain brushwork) is explicitly out of scope for v1.

## Non-negotiable constraints

- **Correct route**: keep the existing KMZ-derived route and EPSG:5070 Albers
  projection. No geographic regressions.
- **No new Python `pip` dependencies.** Rendering to raster/PDF uses the
  Edge/Chrome browser already installed on the machine (headless), invoked via
  `subprocess`. Confirmed available: Chrome 149, Edge 149.
- **Self-contained SVG**: fonts and photos are embedded (base64) so the SVG
  renders identically offline, anywhere.
- Existing 51 tests keep passing; new features get their own tests.

## Deliverables

From `python -m usa_ovest ... --poster-map`:

- `map-poster.svg` — self-contained deluxe SVG (fonts + photos embedded).
- `map-poster.png` — high-resolution raster (~2× device scale, ~300dpi-class).
- `map-poster.pdf` — A2 (594×420 mm) print-ready PDF.

The existing hand-rolled PNG/PDF writers remain as a **fallback** when no
browser is found, but the browser render is the primary output.

## What we start from (already built, keep it)

- `poster_map.py` already emits a clean editorial SVG: parchment background,
  serif typography, correct route, numbered stops, park markers, anti-overlap
  labels, sidebar, timeline, plus hand-rolled PNG/PDF.
- `geodata.py` (Natural Earth: states, coastline, lakes, rivers, places),
  `projection.py` (EPSG:5070). Geodata cache present under
  `data/cache/natural-earth/`.

The redesign **adds visual layers on top**; it does not rewrite the geo/route
logic.

## Visual design (the layers)

Listed back-to-front (SVG paint order):

1. **Aged paper** — parchment fill + subtle grain (SVG `feTurbulence`
   filter), soft vignette, decorative double-line frame.
2. **Stylized terrain tint** — regional color washes (desert tan, Sierra
   green, plateau ochre) to add depth. v1 = stylized tints keyed to
   state/region polygons, NOT a real DEM hillshade. (Real hillshade is a
   possible later enhancement.)
3. **Geography restyle** — states/coastline/lakes/rivers in the vintage
   palette (muted ink lines, teal water).
4. **Route** — vintage red (`#a9402e`) with a light casing/shadow; rounded
   joins (already present, restyled).
5. **Stops & parks** — gold numbered medallions (existing) + park markers as
   small pine-tree glyphs instead of plain triangles.
6. **Photo medallions** — circular clipped real photos with a decorative ring
   and a thin connector line to the map location, for the iconic landmarks.
7. **Decorations** — compass rose, scattered tree/mountain motifs, a quote
   ribbon, a mini USA locator map with the 4 visited states highlighted,
   icon-based legend.
8. **Typography** — display serif for the title (Cinzel, OFL), serif body
   (EB Garamond, OFL), both embedded as base64 `@font-face`.
9. **Bottom photo strip** — "I momenti imperdibili": a row of key landmark
   photos with captions.
10. **Sidebar "Il viaggio in sintesi"** — existing stats (22 giorni, ~5000 km,
    4 stati, 21 pernottamenti, 8 parchi) restyled with icons.

## Palette (consistent with existing CSS)

- Paper `#efe5cf`, ink `#2d2720`, route red `#a9402e`, park green `#56865a`,
  stop gold `#f0c84b`, water teal `#8db2bf`, plus desert tan / Sierra green
  region tints.

## Assets

### Photos (`assets/photos/`)
- ~12–15 landmark photos sourced from **Wikimedia Commons** (prefer
  Public Domain / CC0; record attribution for CC-BY/CC-BY-SA).
- A manifest (`assets/photos/manifest.json`) maps `landmark → source URL →
  license → attribution`.
- A small fetch helper downloads them into `assets/photos/` (skips if present,
  like the geodata cache pattern).
- `assets/photos/CREDITS.md` lists attributions.
- Landmark set (initial): Yosemite (Half Dome / Yosemite Falls), Golden Gate
  Bridge, Grand Canyon South Rim, Antelope Canyon, Bryce Canyon, Zion,
  Monument Valley, Bixby Bridge, Horseshoe Bend, Sequoia (giant sequoias),
  Las Vegas (Sphere/strip), Death Valley (Zabriskie Point).

### Fonts (`assets/fonts/`)
- Cinzel (display) + EB Garamond (body), OFL-licensed, stored as woff2 and
  embedded base64 in the SVG. License files retained.

### Embedding
- Photos and fonts are base64-embedded into the SVG so it is self-contained.
  Originals stay in `assets/` (committed or cached). Photos shown in fixed-size
  circles/strip; no Python-side resizing needed (the browser scales the
  `<image>`/clip at render time).

## Code structure

- `poster_map.py` — extended with the new visual layers. If it grows too large,
  factor decorative/asset helpers into a new `poster_design.py` (compass rose,
  medallion, tree/mountain glyphs, frame/texture filters, font/photo embedding).
- `assets_fetch.py` (new) — download + manifest handling for photos/fonts.
- `render_browser.py` (new) — locate Edge/Chrome; produce PNG (HTML wrapper,
  `--screenshot`, window size = poster px × device-scale-factor) and PDF
  (HTML wrapper with `@page { size: 594mm 420mm; margin: 0 }`,
  `--print-to-pdf --no-pdf-header-footer`). Pure `subprocess`, temp files
  cleaned up. Graceful fallback to existing hand-rolled writers if no browser.
- `cli.py` — `--poster-map` routes raster/PDF through `render_browser` when a
  browser is available; keep `--map-output`, `--geodata-cache`. Optional
  `--no-browser-render` to force the legacy path.

## Testing

- Asset manifest integrity (every landmark has URL + license + attribution).
- `assets_fetch`: cache/skip behavior with an injected fake downloader (mirrors
  the geodata test pattern).
- SVG content assertions: presence of paper-texture filter, compass rose,
  photo-medallion groups with clip paths, embedded `@font-face`, bottom photo
  strip, mini USA locator, restyled park/tree markers — and **no regression**
  in route/stops/labels.
- `render_browser`: browser-locator logic and HTML-wrapper / command
  construction tested with an injected fake runner (no real Chrome launch in
  unit tests). A real-browser render is an opt-in integration check.

## Phasing (for the implementation plan)

1. **Render pipeline** — `render_browser.py` + CLI wiring + tests. Produces
   high-res PNG/PDF from the *current* SVG. Immediate visible win.
2. **Assets** — `assets_fetch.py`, photo/font sourcing, manifest, credits,
   embedding helpers + tests.
3. **Visual redesign** — paper/texture/frame, terrain tints, decorations
   (compass, motifs, mini map, quote), typography, photo medallions, bottom
   strip, sidebar icons + tests.

Each phase keeps the suite green and yields a viewable poster.

## Out of scope (v1)

- AI-painted / DEM-based realistic terrain relief.
- Interactive/web map.
- Localization beyond the current IT/EN mix already in the poster.
