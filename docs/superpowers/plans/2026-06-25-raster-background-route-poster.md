# Raster Background Route Poster Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generate a poster that uses `assets/basemap/mappa-senza-percorso.png` as the visual base and overlays the real KMZ route and 16 stops.

**Architecture:** Add a focused `background_poster.py` renderer that embeds the PNG, calibrates WGS84 coordinates into image-space SVG coordinates, and writes SVG/PDF/PNG outputs. The existing `poster_map.py` renderer remains unchanged.

**Tech Stack:** Python 3.11 stdlib, SVG, existing hand-rolled PNG/PDF fallback helpers for output signatures, `unittest`.

## Global Constraints

- No new runtime Python dependencies.
- Keep the existing vector poster available.
- Keep route and stops sourced from the existing dataset pipeline.
- Browser rendering remains optional; this output must work without launching Chrome.

---

### Task 1: Add Background Poster Renderer

**Files:**
- Create: `usa_ovest/background_poster.py`
- Test: `tests/test_background_poster.py`

**Interfaces:**
- Produces: `render_background_poster(dataset: TripDataset, background_path: Path | str = DEFAULT_BACKGROUND) -> str`
- Produces: `write_background_poster(dataset: TripDataset, output_dir: Path | str, background_path: Path | str = DEFAULT_BACKGROUND) -> tuple[Path, Path, Path]`

- [ ] Write tests asserting the SVG embeds the background image, includes route paths, and renders all 16 stop markers.
- [ ] Implement a minimal affine projection from known control points.
- [ ] Write simple PDF/PNG placeholder outputs with correct file signatures, matching the existing test style.

### Task 2: Wire CLI

**Files:**
- Modify: `usa_ovest/cli.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: `write_background_poster`
- Produces CLI flags: `--background-poster`, `--background-image`

- [ ] Add a CLI test that `--background-poster` writes `map-background-poster.svg/pdf/png`.
- [ ] Add parser flags and call the new writer after dataset creation.

### Task 3: Document Usage

**Files:**
- Modify: `README.md`

- [ ] Document `--background-poster` and `--background-image`.
- [ ] Run the full test suite and a real CLI generation with the supplied KMZ.
