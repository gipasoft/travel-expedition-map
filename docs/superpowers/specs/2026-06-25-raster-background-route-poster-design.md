# Raster Background Route Poster Design

**Date:** 2026-06-25
**Status:** Approved for implementation

## Goal

Use the supplied vintage map image `Mappa senza percorso.png` as the poster
background and overlay the project's real KMZ-derived route and 16 numbered
stops on top of it.

## Scope

This is an additive output mode. The existing generated vector poster remains
available unchanged, while the new mode creates a background-based poster that
keeps the exact visual style of the supplied map.

## Input Asset

The base image is copied into the repository as
`assets/basemap/mappa-senza-percorso.png`. The renderer embeds it into the SVG
as a base64 data URI so the SVG is self-contained.

## Output

The new mode writes:

- `map-background-poster.svg`
- `map-background-poster.pdf`
- `map-background-poster.png`

The output canvas uses the source image aspect ratio. The route overlay is
drawn in SVG coordinates over the background image.

## Route Placement

The route is projected onto the stylized image with a calibrated affine
transform. Calibration uses known geographic control points visible on the
background map:

- Los Angeles
- San Francisco
- Las Vegas
- Page
- Zion / Bryce area
- Grand Canyon

Because the background map is illustrated rather than geographically exact, the
goal is visual alignment with the printed labels and icons, not survey-grade
cartographic precision.

## Visual Overlay

The overlay contains:

- a vintage red route stroke with a light casing;
- 16 numbered stop medallions from the normalized dataset;
- optional compact labels for the main stops where they do not fight the
  existing artwork.

The overlay avoids replacing or redrawing the supplied map's title, photos,
sidebar, or decorative elements.

## CLI

Add `--background-poster` to generate this output. It can be used on its own or
alongside `--technical-map` and `--poster-map`.

## Testing

Tests cover:

- the background asset is embedded in the generated SVG;
- route paths and all 16 numbered stops are rendered;
- the CLI writes the three expected background poster files;
- existing poster and technical map tests continue to pass.
