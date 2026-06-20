# Vintage Deluxe Poster — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Render the expedition poster as a self-contained vintage-styled SVG (paper texture, real landmark photos, decorative typography) and rasterize it to a high-resolution PNG and an A2 PDF via headless Edge/Chrome — keeping the existing correct route.

**Architecture:** Three additive layers on top of the existing `poster_map.py`/`geodata.py`/`projection.py` stack. (1) A `render_browser.py` module shells out to a headless browser to convert the SVG to PNG/PDF, with dependency-injected browser locator and process runner so it is unit-testable without launching Chrome. (2) An `assets_fetch.py` module downloads landmark photos (Wikimedia) and fonts, plus base64-embedding helpers. (3) A `poster_design.py` module of pure SVG-string component builders (paper filter, compass rose, pine glyph, photo medallion, font-face, photo strip, editorial extras) consumed by `render_poster_map`.

**Tech Stack:** Python 3.11 stdlib only (no pip deps). `unittest` for tests (run with `python -m unittest discover -s tests -v`). Headless Chrome/Edge invoked via `subprocess`. SVG + base64 data URIs.

## Global Constraints

- **No new Python `pip` dependencies.** stdlib only. Browser raster/PDF via `subprocess` against an already-installed Edge/Chrome.
- **Route must stay correct:** never modify projection (`EPSG:5070`) or the KMZ route geometry.
- **SVG must be self-contained:** fonts and photos embedded as base64 data URIs.
- **Existing 51 tests keep passing.** Each new task adds tests and leaves the suite green.
- **Tests must not launch a real browser or hit the network:** inject fakes (a `Runner` callable and a `downloader` callable), mirroring the existing `download_natural_earth(..., downloader=...)` pattern in `geodata.py`.
- Test runner: `python -m unittest discover -s tests -v` (NOT pytest).
- Poster page size: **A2 = 594 × 420 mm**. CSS-px equivalent at 96dpi: **2246 × 1588 px**.

---

## File Structure

- Create: `usa_ovest/render_browser.py` — browser locator + SVG→PNG/PDF.
- Create: `usa_ovest/assets_fetch.py` — photo/font download, manifest, base64 embedding.
- Create: `usa_ovest/poster_design.py` — reusable vintage SVG component builders.
- Create: `assets/photos/manifest.json` — landmark → URL/license/attribution.
- Create: `assets/photos/CREDITS.md` — attributions.
- Modify: `usa_ovest/poster_map.py` — consume `poster_design` helpers; embed assets.
- Modify: `usa_ovest/cli.py` — route poster raster/PDF through `render_browser`; add `--no-browser-render`.
- Create: `tests/test_render_browser.py`, `tests/test_assets_fetch.py`, `tests/test_poster_design.py`.
- Modify: `tests/test_poster_map.py` — assert new visual layers, no regression.

---

# PHASE 1 — Browser render pipeline

## Task 1: Browser locator

**Files:**
- Create: `usa_ovest/render_browser.py`
- Test: `tests/test_render_browser.py`

**Interfaces:**
- Produces: `find_browser(candidates: tuple[Path, ...] | None = None) -> Path | None` — returns the first existing executable from `candidates` (or a default Windows Edge/Chrome list), else `None`.

- [ ] **Step 1: Write the failing test**

```python
from __future__ import annotations

import unittest
from pathlib import Path

from usa_ovest.render_browser import find_browser


class FindBrowserTests(unittest.TestCase):
    def test_returns_first_existing_candidate(self) -> None:
        missing = Path("Z:/nope/msedge.exe")
        present = Path(__file__)  # any real file stands in for a browser exe
        self.assertEqual(find_browser((missing, present)), present)

    def test_returns_none_when_no_candidate_exists(self) -> None:
        self.assertIsNone(find_browser((Path("Z:/a.exe"), Path("Z:/b.exe"))))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_render_browser -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'usa_ovest.render_browser'`

- [ ] **Step 3: Write minimal implementation**

```python
from __future__ import annotations

import os
from pathlib import Path


def _default_candidates() -> tuple[Path, ...]:
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    return (
        Path(program_files) / "Google/Chrome/Application/chrome.exe",
        Path(program_files_x86) / "Google/Chrome/Application/chrome.exe",
        Path(program_files) / "Microsoft/Edge/Application/msedge.exe",
        Path(program_files_x86) / "Microsoft/Edge/Application/msedge.exe",
    )


def find_browser(candidates: tuple[Path, ...] | None = None) -> Path | None:
    for candidate in candidates if candidates is not None else _default_candidates():
        if candidate.exists():
            return candidate
    return None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests.test_render_browser -v`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add usa_ovest/render_browser.py tests/test_render_browser.py
git commit -m "feat: locate installed Edge/Chrome for poster rendering"
```

---

## Task 2: HTML wrappers + command builders

**Files:**
- Modify: `usa_ovest/render_browser.py`
- Test: `tests/test_render_browser.py`

**Interfaces:**
- Produces:
  - `POSTER_PX: tuple[int, int]` = `(2246, 1588)`.
  - `png_wrapper_html(svg_markup: str) -> str` — HTML inlining the SVG sized to `POSTER_PX`, `margin:0`.
  - `pdf_wrapper_html(svg_markup: str) -> str` — HTML inlining the SVG at native mm size with `@page { size: 594mm 420mm; margin: 0 }`.
  - `png_command(browser: Path, html: Path, out: Path, scale: int = 2) -> list[str]`.
  - `pdf_command(browser: Path, html: Path, out: Path) -> list[str]`.

- [ ] **Step 1: Write the failing test**

```python
from pathlib import Path

from usa_ovest.render_browser import (
    POSTER_PX,
    png_command,
    pdf_command,
    png_wrapper_html,
    pdf_wrapper_html,
)


class WrapperAndCommandTests(unittest.TestCase):
    def test_png_wrapper_inlines_svg_and_sets_pixel_size(self) -> None:
        html = png_wrapper_html("<svg id='poster'></svg>")
        self.assertIn("<svg id='poster'></svg>", html)
        self.assertIn(f"{POSTER_PX[0]}px", html)
        self.assertIn(f"{POSTER_PX[1]}px", html)
        self.assertIn("margin:0", html.replace(" ", ""))

    def test_pdf_wrapper_sets_a2_page(self) -> None:
        html = pdf_wrapper_html("<svg id='poster'></svg>")
        self.assertIn("<svg id='poster'></svg>", html)
        self.assertIn("size:594mm420mm", html.replace(" ", ""))

    def test_png_command_has_headless_screenshot_and_scale(self) -> None:
        cmd = png_command(Path("chrome.exe"), Path("w.html"), Path("o.png"), scale=2)
        self.assertEqual(cmd[0], "chrome.exe")
        self.assertIn("--headless=new", cmd)
        self.assertIn("--screenshot=o.png", cmd)
        self.assertIn("--force-device-scale-factor=2", cmd)
        self.assertIn(f"--window-size={POSTER_PX[0]},{POSTER_PX[1]}", cmd)
        self.assertTrue(cmd[-1].startswith("file://"))

    def test_pdf_command_prints_to_pdf(self) -> None:
        cmd = pdf_command(Path("chrome.exe"), Path("w.html"), Path("o.pdf"))
        self.assertIn("--print-to-pdf=o.pdf", cmd)
        self.assertIn("--no-pdf-header-footer", cmd)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_render_browser -v`
Expected: FAIL — `ImportError: cannot import name 'POSTER_PX'`

- [ ] **Step 3: Write minimal implementation**

Append to `usa_ovest/render_browser.py`:

```python
POSTER_PX: tuple[int, int] = (2246, 1588)


def png_wrapper_html(svg_markup: str) -> str:
    width, height = POSTER_PX
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<style>html,body{margin:0;padding:0;background:transparent}"
        f"svg{{width:{width}px;height:{height}px;display:block}}</style></head>"
        f"<body>{svg_markup}</body></html>"
    )


def pdf_wrapper_html(svg_markup: str) -> str:
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<style>@page{size:594mm 420mm;margin:0}"
        "html,body{margin:0;padding:0}"
        "svg{width:594mm;height:420mm;display:block}</style></head>"
        f"<body>{svg_markup}</body></html>"
    )


def _file_uri(path: Path) -> str:
    return path.resolve().as_uri()


def png_command(browser: Path, html: Path, out: Path, scale: int = 2) -> list[str]:
    width, height = POSTER_PX
    return [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--default-background-color=00000000",
        f"--force-device-scale-factor={scale}",
        f"--window-size={width},{height}",
        f"--screenshot={out}",
        _file_uri(html),
    ]


def pdf_command(browser: Path, html: Path, out: Path) -> list[str]:
    return [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={out}",
        _file_uri(html),
    ]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests.test_render_browser -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add usa_ovest/render_browser.py tests/test_render_browser.py
git commit -m "feat: build HTML wrappers and browser commands for poster render"
```

---

## Task 3: Orchestrated SVG→PNG/PDF with injected runner

**Files:**
- Modify: `usa_ovest/render_browser.py`
- Test: `tests/test_render_browser.py`

**Interfaces:**
- Consumes: `find_browser`, `png_command`, `pdf_command`, `png_wrapper_html`, `pdf_wrapper_html`.
- Produces:
  - `Runner = Callable[[list[str]], None]`.
  - `render_svg_to_png(svg_path: Path, png_path: Path, *, browser: Path, runner: Runner, scale: int = 2) -> Path`.
  - `render_svg_to_pdf(svg_path: Path, pdf_path: Path, *, browser: Path, runner: Runner) -> Path`.
  - Both write a temp wrapper HTML next to the output, invoke `runner(cmd)`, return the output path.

- [ ] **Step 1: Write the failing test**

```python
from usa_ovest.render_browser import render_svg_to_png, render_svg_to_pdf
from tempfile import TemporaryDirectory


class RenderOrchestrationTests(unittest.TestCase):
    def test_render_png_invokes_runner_with_screenshot_target(self) -> None:
        calls: list[list[str]] = []
        with TemporaryDirectory() as tmp:
            svg = Path(tmp) / "poster.svg"
            svg.write_text("<svg id='poster'></svg>", encoding="utf-8")
            out = Path(tmp) / "poster.png"
            result = render_svg_to_png(
                svg, out, browser=Path("chrome.exe"), runner=calls.append
            )
            self.assertEqual(result, out)
            self.assertEqual(len(calls), 1)
            self.assertIn(f"--screenshot={out}", calls[0])

    def test_render_pdf_invokes_runner_with_pdf_target(self) -> None:
        calls: list[list[str]] = []
        with TemporaryDirectory() as tmp:
            svg = Path(tmp) / "poster.svg"
            svg.write_text("<svg id='poster'></svg>", encoding="utf-8")
            out = Path(tmp) / "poster.pdf"
            render_svg_to_pdf(svg, out, browser=Path("chrome.exe"), runner=calls.append)
            self.assertIn(f"--print-to-pdf={out}", calls[0])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_render_browser -v`
Expected: FAIL — `ImportError: cannot import name 'render_svg_to_png'`

- [ ] **Step 3: Write minimal implementation**

Append to `usa_ovest/render_browser.py` (add `import subprocess` and `from typing import Callable` at top):

```python
Runner = Callable[[list[str]], None]


def _run_subprocess(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, capture_output=True)


def render_svg_to_png(
    svg_path: Path,
    png_path: Path,
    *,
    browser: Path,
    runner: Runner = _run_subprocess,
    scale: int = 2,
) -> Path:
    svg_markup = Path(svg_path).read_text(encoding="utf-8")
    html_path = Path(png_path).with_suffix(".png.html")
    html_path.write_text(png_wrapper_html(svg_markup), encoding="utf-8")
    try:
        runner(png_command(browser, html_path, Path(png_path), scale))
    finally:
        html_path.unlink(missing_ok=True)
    return Path(png_path)


def render_svg_to_pdf(
    svg_path: Path,
    pdf_path: Path,
    *,
    browser: Path,
    runner: Runner = _run_subprocess,
) -> Path:
    svg_markup = Path(svg_path).read_text(encoding="utf-8")
    html_path = Path(pdf_path).with_suffix(".pdf.html")
    html_path.write_text(pdf_wrapper_html(svg_markup), encoding="utf-8")
    try:
        runner(pdf_command(browser, html_path, Path(pdf_path)))
    finally:
        html_path.unlink(missing_ok=True)
    return Path(pdf_path)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests.test_render_browser -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add usa_ovest/render_browser.py tests/test_render_browser.py
git commit -m "feat: orchestrate SVG to PNG/PDF via injected browser runner"
```

---

## Task 4: Wire browser render into the CLI with fallback

**Files:**
- Modify: `usa_ovest/poster_map.py` (add `write_poster_browser`)
- Modify: `usa_ovest/cli.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: `render_svg_to_png`, `render_svg_to_pdf`, `find_browser`, existing `render_poster_map`.
- Produces in `poster_map.py`:
  `write_poster_browser(dataset, geodata, output_dir, *, browser, runner=None) -> tuple[Path, Path, Path]`
  — writes `map-poster.svg` (always), then PNG+PDF via browser; returns `(svg, png, pdf)`.
- CLI: when `--poster-map` is set and a browser is found and `--no-browser-render` is absent, use `write_poster_browser`; otherwise fall back to the existing `write_poster_map`.

- [ ] **Step 1: Write the failing test**

```python
# in tests/test_cli.py — add near the other CLI tests
from unittest import mock

def test_poster_map_uses_browser_when_available(self) -> None:
    # main(...) is invoked with --poster-map; patch find_browser to a fake path
    # and patch the render functions to avoid launching a browser.
    with mock.patch("usa_ovest.cli.find_browser", return_value=Path("chrome.exe")), \
         mock.patch("usa_ovest.poster_map.render_svg_to_png") as png, \
         mock.patch("usa_ovest.poster_map.render_svg_to_pdf") as pdf:
        png.side_effect = lambda svg, out, **kw: Path(out)
        pdf.side_effect = lambda svg, out, **kw: Path(out)
        exit_code = self._run_main_with_poster()  # helper builds argv incl. --poster-map
    self.assertEqual(exit_code, 0)
    self.assertTrue(png.called)
    self.assertTrue(pdf.called)
```

Add a helper `_run_main_with_poster` in the test class that builds a temp KMZ (via `tests.helpers.write_kmz(..., sample_body())`), a minimal config, a fake geodata cache, and calls `usa_ovest.cli.main([...])` with `--poster-map --no-browser-render` toggled per test. Patch `usa_ovest.cli.download_natural_earth`/`load_natural_earth` to return an empty `NaturalEarthData()` so no network is used.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_cli -v`
Expected: FAIL — `AttributeError: <module 'usa_ovest.cli'> has no attribute 'find_browser'`

- [ ] **Step 3: Write minimal implementation**

In `usa_ovest/poster_map.py` add imports and function:

```python
from .render_browser import Runner, render_svg_to_pdf, render_svg_to_png


def write_poster_browser(
    dataset: TripDataset,
    geodata: NaturalEarthData,
    output_dir: Path | str,
    *,
    browser: Path,
    runner: Runner | None = None,
) -> tuple[Path, Path, Path]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    svg_path = output / "map-poster.svg"
    png_path = output / "map-poster.png"
    pdf_path = output / "map-poster.pdf"
    svg_path.write_text(render_poster_map(dataset, geodata), encoding="utf-8")
    kwargs = {} if runner is None else {"runner": runner}
    render_svg_to_png(svg_path, png_path, browser=browser, **kwargs)
    render_svg_to_pdf(svg_path, pdf_path, browser=browser, **kwargs)
    return svg_path, png_path, pdf_path
```

In `usa_ovest/cli.py`:
- Add `from .render_browser import find_browser` and `from .poster_map import write_poster_browser` (alongside existing `write_poster_map`).
- Add the flag in `_parser()`:

```python
    parser.add_argument(
        "--no-browser-render",
        action="store_true",
        help="Force the legacy in-Python poster PNG/PDF writer instead of headless browser",
    )
```

- Replace the poster branch in `main()`:

```python
            if arguments.poster_map:
                browser = None if arguments.no_browser_render else find_browser()
                if browser is not None:
                    poster_paths = write_poster_browser(
                        dataset, geodata, map_output, browser=browser
                    )
                else:
                    poster_paths = write_poster_map(dataset, geodata, map_output)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests.test_cli -v`
Expected: PASS

- [ ] **Step 5: Run full suite**

Run: `python -m unittest discover -s tests -v`
Expected: all PASS (no regressions)

- [ ] **Step 6: Commit**

```bash
git add usa_ovest/poster_map.py usa_ovest/cli.py tests/test_cli.py
git commit -m "feat: render poster PNG/PDF via headless browser with legacy fallback"
```

---

# PHASE 2 — Assets (photos + fonts + embedding)

## Task 5: Photo manifest + loader + integrity test

**Files:**
- Create: `assets/photos/manifest.json`
- Create: `usa_ovest/assets_fetch.py`
- Test: `tests/test_assets_fetch.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class PhotoEntry: key: str; landmark: str; url: str; license: str; attribution: str; filename: str`
  - `load_photo_manifest(path: Path | str) -> tuple[PhotoEntry, ...]`.

`assets/photos/manifest.json` is a JSON list of objects with keys `key, landmark, url, license, attribution, filename`. Populate with the landmark set from the spec, each pointing at a Wikimedia Commons direct file URL (prefer Public Domain / CC0; CC-BY allowed with attribution). Example entry:

```json
[
  {
    "key": "half_dome",
    "landmark": "Half Dome, Yosemite",
    "url": "https://upload.wikimedia.org/wikipedia/commons/...Half_Dome.jpg",
    "license": "CC0",
    "attribution": "Photographer, Wikimedia Commons, CC0",
    "filename": "half_dome.jpg"
  }
]
```

- [ ] **Step 1: Write the failing test**

```python
from __future__ import annotations

import unittest
from pathlib import Path

from usa_ovest.assets_fetch import load_photo_manifest

MANIFEST = Path(__file__).resolve().parent.parent / "assets/photos/manifest.json"


class PhotoManifestTests(unittest.TestCase):
    def test_manifest_entries_are_complete(self) -> None:
        entries = load_photo_manifest(MANIFEST)
        self.assertGreaterEqual(len(entries), 12)
        keys = [e.key for e in entries]
        self.assertEqual(len(keys), len(set(keys)), "keys must be unique")
        for entry in entries:
            self.assertTrue(entry.url.startswith("https://"), entry.key)
            self.assertTrue(entry.license, entry.key)
            self.assertTrue(entry.attribution, entry.key)
            self.assertTrue(entry.filename.endswith((".jpg", ".jpeg", ".png")), entry.key)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_assets_fetch -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'usa_ovest.assets_fetch'`

- [ ] **Step 3: Write minimal implementation**

Create `assets/photos/manifest.json` with ≥12 curated entries (landmarks from the spec). Then `usa_ovest/assets_fetch.py`:

```python
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PhotoEntry:
    key: str
    landmark: str
    url: str
    license: str
    attribution: str
    filename: str


def load_photo_manifest(path: Path | str) -> tuple[PhotoEntry, ...]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return tuple(PhotoEntry(**record) for record in data)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests.test_assets_fetch -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add assets/photos/manifest.json usa_ovest/assets_fetch.py tests/test_assets_fetch.py
git commit -m "feat: photo manifest with licenses and loader"
```

---

## Task 6: Photo download with injected downloader (cache/skip)

**Files:**
- Modify: `usa_ovest/assets_fetch.py`
- Test: `tests/test_assets_fetch.py`

**Interfaces:**
- Consumes: `PhotoEntry`.
- Produces:
  - `Downloader = Callable[[str, Path], None]` (matches `geodata.Downloader`).
  - `download_photos(entries, cache_dir, downloader=_default_downloader) -> dict[str, Path]`
    — for each entry, if `cache_dir/filename` is missing, call `downloader(url, dest)`; return `{key: dest}`.

- [ ] **Step 1: Write the failing test**

```python
from tempfile import TemporaryDirectory
from usa_ovest.assets_fetch import PhotoEntry, download_photos


class DownloadPhotosTests(unittest.TestCase):
    def _entry(self, key: str) -> PhotoEntry:
        return PhotoEntry(key, key, f"https://x/{key}.jpg", "CC0", "x", f"{key}.jpg")

    def test_downloads_missing_and_skips_present(self) -> None:
        calls: list[str] = []

        def fake(url: str, dest: Path) -> None:
            calls.append(url)
            dest.write_bytes(b"\xff\xd8\xff")  # tiny fake jpeg

        with TemporaryDirectory() as tmp:
            entries = (self._entry("a"), self._entry("b"))
            paths = download_photos(entries, tmp, downloader=fake)
            self.assertEqual(set(paths), {"a", "b"})
            self.assertEqual(len(calls), 2)
            # second run hits cache: no new downloads
            download_photos(entries, tmp, downloader=fake)
            self.assertEqual(len(calls), 2)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_assets_fetch -v`
Expected: FAIL — `ImportError: cannot import name 'download_photos'`

- [ ] **Step 3: Write minimal implementation**

Append to `usa_ovest/assets_fetch.py` (add `from typing import Callable`, `from urllib.request import urlretrieve`):

```python
Downloader = Callable[[str, Path], None]


def _default_downloader(url: str, destination: Path) -> None:
    urlretrieve(url, destination)


def download_photos(
    entries: tuple[PhotoEntry, ...],
    cache_dir: Path | str,
    downloader: Downloader = _default_downloader,
) -> dict[str, Path]:
    cache = Path(cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for entry in entries:
        destination = cache / entry.filename
        if not destination.exists():
            downloader(entry.url, destination)
        paths[entry.key] = destination
    return paths
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests.test_assets_fetch -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add usa_ovest/assets_fetch.py tests/test_assets_fetch.py
git commit -m "feat: cache-aware photo downloader with injectable transport"
```

---

## Task 7: Base64 embedding helpers (image + font-face)

**Files:**
- Modify: `usa_ovest/assets_fetch.py`
- Test: `tests/test_assets_fetch.py`

**Interfaces:**
- Produces:
  - `image_data_uri(path: Path | str) -> str` — `data:image/<ext>;base64,<...>`.
  - `font_face_css(family: str, path: Path | str, *, weight: str = "400", style: str = "normal") -> str` — a `@font-face` rule embedding a woff2 as base64.

- [ ] **Step 1: Write the failing test**

```python
from usa_ovest.assets_fetch import image_data_uri, font_face_css


class EmbeddingTests(unittest.TestCase):
    def test_image_data_uri_is_base64_png(self) -> None:
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "x.png"
            p.write_bytes(b"\x89PNG\r\n\x1a\n")
            uri = image_data_uri(p)
            self.assertTrue(uri.startswith("data:image/png;base64,"))

    def test_font_face_embeds_woff2(self) -> None:
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "Cinzel.woff2"
            p.write_bytes(b"wOF2fake")
            css = font_face_css("Cinzel", p, weight="700")
            self.assertIn("@font-face", css)
            self.assertIn("font-family:'Cinzel'", css.replace(" ", ""))
            self.assertIn("font-weight:700", css.replace(" ", ""))
            self.assertIn("data:font/woff2;base64,", css)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_assets_fetch -v`
Expected: FAIL — `ImportError: cannot import name 'image_data_uri'`

- [ ] **Step 3: Write minimal implementation**

Append to `usa_ovest/assets_fetch.py` (add `import base64`):

```python
_IMAGE_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def image_data_uri(path: Path | str) -> str:
    path = Path(path)
    mime = _IMAGE_MIME.get(path.suffix.lower(), "image/jpeg")
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def font_face_css(
    family: str,
    path: Path | str,
    *,
    weight: str = "400",
    style: str = "normal",
) -> str:
    encoded = base64.b64encode(Path(path).read_bytes()).decode("ascii")
    return (
        "@font-face{"
        f"font-family:'{family}';font-style:{style};font-weight:{weight};"
        f"src:url(data:font/woff2;base64,{encoded}) format('woff2');"
        "}"
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests.test_assets_fetch -v`
Expected: PASS

- [ ] **Step 5: Add fonts + CREDITS, then commit**

Download Cinzel (700) and EB Garamond (400) woff2 into `assets/fonts/` (OFL), keep their `OFL.txt`. Write `assets/photos/CREDITS.md` listing every manifest attribution.

```bash
git add usa_ovest/assets_fetch.py tests/test_assets_fetch.py assets/fonts assets/photos/CREDITS.md
git commit -m "feat: base64 embedding for images and fonts; add fonts and credits"
```

---

# PHASE 3 — Vintage visual redesign

> Phase-3 tests assert that `render_poster_map(...)` output contains the new
> markup. Use the existing `poster_dataset()` / `geodata()` fixtures from
> `tests/test_poster_map.py` and `tests/test_technical_map.py`.

## Task 8: Paper texture, frame, vignette defs

**Files:**
- Create: `usa_ovest/poster_design.py`
- Modify: `usa_ovest/poster_map.py` (inject `paper_defs()` into the SVG `<defs>`/early body)
- Test: `tests/test_poster_design.py`, `tests/test_poster_map.py`

**Interfaces:**
- Produces: `paper_defs() -> str` returning an SVG `<defs>` fragment with a
  `feTurbulence`-based grain filter (id `paper-grain`) and a radial vignette
  gradient (id `paper-vignette`), plus `paper_overlay() -> str` returning the
  `<rect>`s that apply them over the full 594×420 canvas.

- [ ] **Step 1: Write the failing test**

```python
from __future__ import annotations

import unittest

from usa_ovest.poster_design import paper_defs, paper_overlay


class PaperTests(unittest.TestCase):
    def test_paper_defs_define_grain_and_vignette(self) -> None:
        defs = paper_defs()
        self.assertIn("feTurbulence", defs)
        self.assertIn('id="paper-grain"', defs)
        self.assertIn('id="paper-vignette"', defs)

    def test_paper_overlay_covers_canvas(self) -> None:
        overlay = paper_overlay()
        self.assertIn('width="594"', overlay)
        self.assertIn('height="420"', overlay)
        self.assertIn("url(#paper-grain)", overlay)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_poster_design -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'usa_ovest.poster_design'`

- [ ] **Step 3: Write minimal implementation**

Create `usa_ovest/poster_design.py`:

```python
from __future__ import annotations


def paper_defs() -> str:
    return (
        "<defs>"
        '<filter id="paper-grain" x="0" y="0" width="100%" height="100%">'
        '<feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" '
        'stitchTiles="stitch" result="noise"/>'
        '<feColorMatrix in="noise" type="saturate" values="0"/>'
        '<feComponentTransfer><feFuncA type="linear" slope="0.06"/></feComponentTransfer>'
        '<feComposite operator="over" in2="SourceGraphic"/>'
        "</filter>"
        '<radialGradient id="paper-vignette" cx="50%" cy="48%" r="72%">'
        '<stop offset="60%" stop-color="#000000" stop-opacity="0"/>'
        '<stop offset="100%" stop-color="#3a2c18" stop-opacity="0.18"/>'
        "</radialGradient>"
        "</defs>"
    )


def paper_overlay() -> str:
    return (
        '<rect x="0" y="0" width="594" height="420" filter="url(#paper-grain)" '
        'fill="#efe5cf"/>'
        '<rect x="0" y="0" width="594" height="420" fill="url(#paper-vignette)"/>'
        '<rect x="10" y="10" width="574" height="400" fill="none" '
        'stroke="#5a4934" stroke-width="0.8"/>'
        '<rect x="13" y="13" width="568" height="394" fill="none" '
        'stroke="#5a4934" stroke-width="0.4"/>'
    )
```

In `usa_ovest/poster_map.py`, inside `render_poster_map`, insert `paper_defs()` right after the opening `<svg ...>` line and `paper_overlay()` right after the existing `poster-background` rect (import `from .poster_design import paper_defs, paper_overlay`).

- [ ] **Step 4: Add a poster_map regression assertion**

In `tests/test_poster_map.py` add:

```python
def test_poster_has_paper_texture_and_frame(self) -> None:
    svg = render_poster_map(poster_dataset(), geodata())
    self.assertIn("feTurbulence", svg)
    self.assertIn("url(#paper-vignette)", svg)
```

- [ ] **Step 5: Run tests**

Run: `python -m unittest tests.test_poster_design tests.test_poster_map -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add usa_ovest/poster_design.py usa_ovest/poster_map.py tests/test_poster_design.py tests/test_poster_map.py
git commit -m "feat: aged paper texture, vignette and decorative frame"
```

---

## Task 9: Compass rose + pine-tree park glyph

**Files:**
- Modify: `usa_ovest/poster_design.py`
- Modify: `usa_ovest/poster_map.py` (use `compass_rose` once; use `pine_tree` for park markers)
- Test: `tests/test_poster_design.py`, `tests/test_poster_map.py`

**Interfaces:**
- Produces:
  - `compass_rose(cx: float, cy: float, r: float) -> str` — SVG `<g class="compass-rose">` with N/E/S/W star points and a ring.
  - `pine_tree(cx: float, cy: float, scale: float = 1.0) -> str` — SVG `<g class="poster-pine">`.

- [ ] **Step 1: Write the failing test**

```python
from usa_ovest.poster_design import compass_rose, pine_tree


class GlyphTests(unittest.TestCase):
    def test_compass_rose_has_group_and_cardinals(self) -> None:
        rose = compass_rose(100, 100, 18)
        self.assertIn('class="compass-rose"', rose)
        self.assertIn(">N<", rose)

    def test_pine_tree_is_a_group(self) -> None:
        tree = pine_tree(50, 60, 1.0)
        self.assertIn('class="poster-pine"', tree)
        self.assertIn("<path", tree)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_poster_design -v`
Expected: FAIL — `ImportError: cannot import name 'compass_rose'`

- [ ] **Step 3: Write minimal implementation**

Append to `usa_ovest/poster_design.py`:

```python
def compass_rose(cx: float, cy: float, r: float) -> str:
    inner = r * 0.32
    points = []
    for angle_deg, char, dx, dy in ((0, "N", 0, -r - 3), (90, "E", r + 3, 0),
                                    (180, "S", 0, r + 6), (270, "W", -r - 3, 0)):
        points.append(f'<text class="compass-letter" x="{cx + dx:.1f}" '
                      f'y="{cy + dy:.1f}" text-anchor="middle">{char}</text>')
    star = (
        f'M {cx:.1f} {cy - r:.1f} L {cx + inner:.1f} {cy - inner:.1f} '
        f'L {cx + r:.1f} {cy:.1f} L {cx + inner:.1f} {cy + inner:.1f} '
        f'L {cx:.1f} {cy + r:.1f} L {cx - inner:.1f} {cy + inner:.1f} '
        f'L {cx - r:.1f} {cy:.1f} L {cx - inner:.1f} {cy - inner:.1f} Z'
    )
    return (
        '<g class="compass-rose">'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r + 4:.1f}" fill="none" '
        'stroke="#7c6b54" stroke-width="0.5"/>'
        f'<path d="{star}" fill="#9c6b3b" stroke="#5a4934" stroke-width="0.4"/>'
        + "".join(points) +
        "</g>"
    )


def pine_tree(cx: float, cy: float, scale: float = 1.0) -> str:
    s = scale
    trunk = (f'<rect x="{cx - 0.6 * s:.1f}" y="{cy:.1f}" width="{1.2 * s:.1f}" '
             f'height="{1.8 * s:.1f}" fill="#5a3a22"/>')
    foliage = (f'M {cx:.1f} {cy - 6 * s:.1f} L {cx + 3 * s:.1f} {cy:.1f} '
               f'L {cx - 3 * s:.1f} {cy:.1f} Z')
    return (
        '<g class="poster-pine">'
        + trunk +
        f'<path d="{foliage}" fill="#56865a" stroke="#2d5636" stroke-width="0.4"/>'
        "</g>"
    )
```

In `poster_map.py`:
- import `compass_rose, pine_tree`.
- Add a compass rose once, e.g. after `*_state_labels(viewport)`:
  `compass_rose(MAP_WIDTH - 30, 34, 12),`
- In `_park_markers`, replace each triangle `<path class="poster-national-park" ...>` with `pine_tree(x, y, 1.1)`.
- Add CSS in the `<style>` block: `.compass-letter{font-family:Georgia,serif;font-size:4px;fill:#5a4934}`.

- [ ] **Step 4: Add poster_map regression assertion**

```python
def test_poster_has_compass_and_pine_parks(self) -> None:
    svg = render_poster_map(poster_dataset(), geodata())
    self.assertIn('class="compass-rose"', svg)
    self.assertIn('class="poster-pine"', svg)
```

- [ ] **Step 5: Run tests**

Run: `python -m unittest tests.test_poster_design tests.test_poster_map -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add usa_ovest/poster_design.py usa_ovest/poster_map.py tests/test_poster_design.py tests/test_poster_map.py
git commit -m "feat: compass rose and pine-tree park markers"
```

---

## Task 10: Embedded fonts + display title typography

**Files:**
- Modify: `usa_ovest/poster_map.py` (embed `@font-face`, restyle title)
- Modify: `usa_ovest/poster_design.py` (`font_style_block`)
- Test: `tests/test_poster_map.py`

**Interfaces:**
- Consumes: `assets_fetch.font_face_css`.
- Produces: `font_style_block(fonts_dir: Path | str) -> str` — returns a `<style>`-ready string concatenating `@font-face` rules for Cinzel(700) and EB Garamond(400), using files in `fonts_dir`; returns `""` if the directory/files are absent (so tests without fonts still pass).

- [ ] **Step 1: Write the failing test**

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from usa_ovest.poster_design import font_style_block


class FontBlockTests(unittest.TestCase):
    def test_emits_font_faces_when_present(self) -> None:
        with TemporaryDirectory() as tmp:
            (Path(tmp) / "Cinzel-Bold.woff2").write_bytes(b"wOF2a")
            (Path(tmp) / "EBGaramond-Regular.woff2").write_bytes(b"wOF2b")
            block = font_style_block(tmp)
            self.assertEqual(block.count("@font-face"), 2)
            self.assertIn("Cinzel", block)

    def test_empty_when_missing(self) -> None:
        with TemporaryDirectory() as tmp:
            self.assertEqual(font_style_block(tmp), "")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_poster_design -v`
Expected: FAIL — `ImportError: cannot import name 'font_style_block'`

- [ ] **Step 3: Write minimal implementation**

Append to `usa_ovest/poster_design.py` (import `from pathlib import Path`, `from .assets_fetch import font_face_css`):

```python
def font_style_block(fonts_dir: Path | str) -> str:
    fonts_dir = Path(fonts_dir)
    specs = (
        ("Cinzel", "Cinzel-Bold.woff2", "700"),
        ("EB Garamond", "EBGaramond-Regular.woff2", "400"),
    )
    rules = [
        font_face_css(family, fonts_dir / filename, weight=weight)
        for family, filename, weight in specs
        if (fonts_dir / filename).exists()
    ]
    return "".join(rules)
```

In `poster_map.py`:
- Add a module constant `FONTS_DIR = Path(__file__).resolve().parent.parent / "assets/fonts"`.
- In `render_poster_map`, prepend `font_style_block(FONTS_DIR)` inside the first `<style>` element.
- Change `.sidebar-title` and add a `.poster-title` class to use `font-family:'Cinzel',Georgia,serif`. Update the title text elements in `_sidebar()` (the `USA WESTERN PARKS` / `EXPEDITION 2026` lines) to `class="poster-title"`.

- [ ] **Step 4: Add poster_map regression assertion**

```python
def test_poster_title_uses_display_font_class(self) -> None:
    svg = render_poster_map(poster_dataset(), geodata())
    self.assertIn('class="poster-title"', svg)
```

- [ ] **Step 5: Run tests**

Run: `python -m unittest tests.test_poster_design tests.test_poster_map -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add usa_ovest/poster_design.py usa_ovest/poster_map.py tests/test_poster_design.py tests/test_poster_map.py
git commit -m "feat: embed Cinzel/EB Garamond fonts and restyle poster title"
```

---

## Task 11: Photo medallions linked to map locations

**Files:**
- Modify: `usa_ovest/poster_design.py`
- Modify: `usa_ovest/poster_map.py`
- Test: `tests/test_poster_design.py`, `tests/test_poster_map.py`

**Interfaces:**
- Produces: `photo_medallion(cx, cy, r, data_uri, label, target=None) -> str` — a `<g class="photo-medallion">` with a `<clipPath>` circle, the `<image>`, a decorative ring, a caption, and an optional thin connector line to `target=(x,y)`.
- `poster_map.py` gains `_photo_medallions(dataset, viewport, photos)` where `photos: dict[str, str]` maps landmark key → data URI; medallions render only for keys present (so tests pass with an empty dict).

- [ ] **Step 1: Write the failing test**

```python
from usa_ovest.poster_design import photo_medallion


class MedallionTests(unittest.TestCase):
    def test_medallion_has_clip_image_and_caption(self) -> None:
        m = photo_medallion(80, 80, 16, "data:image/png;base64,AAA", "Half Dome",
                            target=(120, 140))
        self.assertIn('class="photo-medallion"', m)
        self.assertIn("clipPath", m)
        self.assertIn('href="data:image/png;base64,AAA"', m)
        self.assertIn("Half Dome", m)
        self.assertIn("<line", m)  # connector to target
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_poster_design -v`
Expected: FAIL — `ImportError: cannot import name 'photo_medallion'`

- [ ] **Step 3: Write minimal implementation**

Append to `usa_ovest/poster_design.py` (use a module counter for unique clip ids):

```python
import html as _html
from itertools import count as _count

_CLIP_IDS = _count(1)


def photo_medallion(
    cx: float,
    cy: float,
    r: float,
    data_uri: str,
    label: str,
    target: tuple[float, float] | None = None,
) -> str:
    clip_id = f"medallion-clip-{next(_CLIP_IDS)}"
    connector = ""
    if target is not None:
        connector = (
            f'<line class="medallion-leader" x1="{cx:.1f}" y1="{cy:.1f}" '
            f'x2="{target[0]:.1f}" y2="{target[1]:.1f}"/>'
        )
    return (
        '<g class="photo-medallion">'
        + connector +
        f'<clipPath id="{clip_id}"><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}"/></clipPath>'
        f'<image href="{data_uri}" x="{cx - r:.1f}" y="{cy - r:.1f}" '
        f'width="{r * 2:.1f}" height="{r * 2:.1f}" preserveAspectRatio="xMidYMid slice" '
        f'clip-path="url(#{clip_id})"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="none" '
        'stroke="#5a4934" stroke-width="1.1"/>'
        f'<text class="medallion-label" x="{cx:.1f}" y="{cy + r + 4:.1f}" '
        f'text-anchor="middle">{_html.escape(label)}</text>'
        "</g>"
    )
```

In `poster_map.py`:
- Add CSS: `.medallion-leader{stroke:#5a4934;stroke-width:0.4;stroke-dasharray:1.5 1.2}.medallion-label{font-family:'EB Garamond',Georgia,serif;font-size:4px;fill:#3a2c18}`.
- Add `_photo_medallions(dataset, viewport, photos)` that maps a fixed set of iconic landmark keys to screen anchors around the map margins, drawing `photo_medallion(...)` only when `photos.get(key)` exists. Wire `render_poster_map` to accept an optional `photos: dict[str, str] | None = None` argument (default `None` → `{}`), and include the medallion group in the output.

- [ ] **Step 4: Add poster_map regression assertion**

```python
def test_render_accepts_photos_and_emits_medallions(self) -> None:
    photos = {"half_dome": "data:image/png;base64,AAA"}
    svg = render_poster_map(poster_dataset(), geodata(), photos=photos)
    self.assertIn('class="photo-medallion"', svg)
    self.assertIn("data:image/png;base64,AAA", svg)

def test_render_without_photos_has_no_medallions(self) -> None:
    svg = render_poster_map(poster_dataset(), geodata())
    self.assertNotIn('class="photo-medallion"', svg)
```

- [ ] **Step 5: Run tests**

Run: `python -m unittest tests.test_poster_design tests.test_poster_map -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add usa_ovest/poster_design.py usa_ovest/poster_map.py tests/test_poster_design.py tests/test_poster_map.py
git commit -m "feat: circular photo medallions linked to map locations"
```

---

## Task 12: Bottom photo strip ("I momenti imperdibili")

**Files:**
- Modify: `usa_ovest/poster_design.py`
- Modify: `usa_ovest/poster_map.py` (reserve a bottom band; render strip)
- Test: `tests/test_poster_design.py`, `tests/test_poster_map.py`

**Interfaces:**
- Produces: `photo_strip(entries: list[tuple[str, str]], x: float, y: float, width: float, height: float) -> str` where each entry is `(data_uri, caption)`; lays out N equal cells with rounded photos and captions; returns `""` for an empty list.

- [ ] **Step 1: Write the failing test**

```python
from usa_ovest.poster_design import photo_strip


class PhotoStripTests(unittest.TestCase):
    def test_strip_lays_out_each_entry(self) -> None:
        strip = photo_strip(
            [("data:image/png;base64,A", "Yosemite"),
             ("data:image/png;base64,B", "Bryce")],
            x=20, y=380, width=420, height=34,
        )
        self.assertIn('class="photo-strip"', strip)
        self.assertEqual(strip.count("<image"), 2)
        self.assertIn("Yosemite", strip)

    def test_empty_strip_is_blank(self) -> None:
        self.assertEqual(photo_strip([], 0, 0, 100, 30), "")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_poster_design -v`
Expected: FAIL — `ImportError: cannot import name 'photo_strip'`

- [ ] **Step 3: Write minimal implementation**

Append to `usa_ovest/poster_design.py`:

```python
def photo_strip(
    entries: list[tuple[str, str]],
    x: float,
    y: float,
    width: float,
    height: float,
) -> str:
    if not entries:
        return ""
    gap = 3.0
    count = len(entries)
    cell = (width - gap * (count - 1)) / count
    cells = []
    for index, (data_uri, caption) in enumerate(entries):
        cx = x + index * (cell + gap)
        clip_id = f"strip-clip-{next(_CLIP_IDS)}"
        cells.append(
            f'<clipPath id="{clip_id}"><rect x="{cx:.1f}" y="{y:.1f}" '
            f'width="{cell:.1f}" height="{height - 5:.1f}" rx="1.5"/></clipPath>'
            f'<image href="{data_uri}" x="{cx:.1f}" y="{y:.1f}" width="{cell:.1f}" '
            f'height="{height - 5:.1f}" preserveAspectRatio="xMidYMid slice" '
            f'clip-path="url(#{clip_id})"/>'
            f'<rect x="{cx:.1f}" y="{y:.1f}" width="{cell:.1f}" height="{height - 5:.1f}" '
            'rx="1.5" fill="none" stroke="#5a4934" stroke-width="0.5"/>'
            f'<text class="strip-caption" x="{cx + cell / 2:.1f}" y="{y + height:.1f}" '
            f'text-anchor="middle">{_html.escape(caption)}</text>'
        )
    return '<g class="photo-strip">' + "".join(cells) + "</g>"
```

In `poster_map.py`: add CSS `.strip-caption{font-family:'EB Garamond',Georgia,serif;font-size:3.2px;fill:#3a2c18}`. In `render_poster_map`, when `photos` is non-empty, build up to 6 `(data_uri, caption)` entries from a fixed iconic order and render `photo_strip(...)` in a reserved bottom band of the map area. Ensure the route/labels are not occluded (place the strip in the lower margin).

- [ ] **Step 4: Add poster_map regression assertion**

```python
def test_photo_strip_present_with_photos(self) -> None:
    photos = {k: "data:image/png;base64,A" for k in
              ("half_dome", "bryce", "grand_canyon")}
    svg = render_poster_map(poster_dataset(), geodata(), photos=photos)
    self.assertIn('class="photo-strip"', svg)
```

- [ ] **Step 5: Run tests**

Run: `python -m unittest tests.test_poster_design tests.test_poster_map -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add usa_ovest/poster_design.py usa_ovest/poster_map.py tests/test_poster_design.py tests/test_poster_map.py
git commit -m "feat: bottom highlights photo strip"
```

---

## Task 13: Terrain region tints + editorial extras (quote ribbon, mini USA)

**Files:**
- Modify: `usa_ovest/poster_design.py`
- Modify: `usa_ovest/poster_map.py`
- Test: `tests/test_poster_design.py`, `tests/test_poster_map.py`

**Interfaces:**
- Produces:
  - `quote_ribbon(x, y, width, text, attribution) -> str` — a `<g class="quote-ribbon">`.
  - `mini_usa(states_features, x, y, scale) -> str` — a tiny USA outline with target states tinted; accepts the already-loaded `geodata.states` tuple and draws their projected outlines scaled into a small box. Returns `<g class="mini-usa">`.
- Terrain tint: a `terrain_tints()` helper returning soft full-bleed gradient `<rect>`s (desert warm in the SE, cool green toward the Sierra) layered under the geography, id-namespaced to avoid clashes.

- [ ] **Step 1: Write the failing test**

```python
from usa_ovest.poster_design import quote_ribbon, terrain_tints


class EditorialExtrasTests(unittest.TestCase):
    def test_quote_ribbon_contains_text_and_attribution(self) -> None:
        ribbon = quote_ribbon(20, 360, 200, "Not all those who wander are lost.",
                              "J.R.R. Tolkien")
        self.assertIn('class="quote-ribbon"', ribbon)
        self.assertIn("wander", ribbon)
        self.assertIn("Tolkien", ribbon)

    def test_terrain_tints_define_gradients(self) -> None:
        tints = terrain_tints()
        self.assertIn("linearGradient", tints)
        self.assertIn('class="terrain-tints"', tints)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_poster_design -v`
Expected: FAIL — `ImportError: cannot import name 'quote_ribbon'`

- [ ] **Step 3: Write minimal implementation**

Append to `usa_ovest/poster_design.py`:

```python
def terrain_tints() -> str:
    return (
        '<g class="terrain-tints">'
        '<defs>'
        '<linearGradient id="terrain-warm" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#e9dcbf" stop-opacity="0"/>'
        '<stop offset="100%" stop-color="#d8b483" stop-opacity="0.35"/>'
        '</linearGradient>'
        '<linearGradient id="terrain-cool" x1="1" y1="0" x2="0" y2="1">'
        '<stop offset="0%" stop-color="#cdd6b6" stop-opacity="0"/>'
        '<stop offset="100%" stop-color="#9fb389" stop-opacity="0.30"/>'
        '</linearGradient>'
        '</defs>'
        '<rect x="0" y="0" width="452" height="404" fill="url(#terrain-warm)"/>'
        '<rect x="0" y="0" width="452" height="404" fill="url(#terrain-cool)"/>'
        '</g>'
    )


def quote_ribbon(x: float, y: float, width: float, text: str, attribution: str) -> str:
    return (
        '<g class="quote-ribbon">'
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="16" rx="2" '
        'fill="#7b4e2d" opacity="0.92"/>'
        f'<text class="quote-text" x="{x + width / 2:.1f}" y="{y + 7:.1f}" '
        f'text-anchor="middle">{_html.escape(text)}</text>'
        f'<text class="quote-attr" x="{x + width / 2:.1f}" y="{y + 13:.1f}" '
        f'text-anchor="middle">{_html.escape(attribution)}</text>'
        "</g>"
    )
```

Add `mini_usa(states_features, x, y, scale)` that projects each state's parts via `usa_ovest.projection.project_parts`, scales them into the box, and fills with a tint; keep it lenient (returns `<g class="mini-usa">` even when empty). In `poster_map.py`: add the CSS for `.quote-text`/`.quote-attr`, insert `terrain_tints()` just before the geography layers (translated into the map group), and place `quote_ribbon(...)` + `mini_usa(geodata.states, ...)` in the sidebar's lower area.

- [ ] **Step 4: Add poster_map regression assertion**

```python
def test_poster_has_terrain_and_quote(self) -> None:
    svg = render_poster_map(poster_dataset(), geodata())
    self.assertIn('class="terrain-tints"', svg)
    self.assertIn('class="quote-ribbon"', svg)
```

- [ ] **Step 5: Run tests**

Run: `python -m unittest tests.test_poster_design tests.test_poster_map -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add usa_ovest/poster_design.py usa_ovest/poster_map.py tests/test_poster_design.py tests/test_poster_map.py
git commit -m "feat: terrain tints, quote ribbon and mini USA locator"
```

---

## Task 14: End-to-end wiring — CLI fetches photos and renders the deluxe poster

**Files:**
- Modify: `usa_ovest/poster_map.py` (`write_poster_browser`/`render_poster_map` receive photos)
- Modify: `usa_ovest/cli.py` (load manifest, download photos, build data URIs, pass to poster)
- Test: `tests/test_cli.py`
- Manual verification step (real browser + real assets)

**Interfaces:**
- Consumes: `assets_fetch.load_photo_manifest`, `download_photos`, `image_data_uri`; `render_poster_map(..., photos=...)`.
- Produces: `build_photo_data_uris(manifest_path, cache_dir, downloader=None) -> dict[str, str]` in `assets_fetch.py` (key → data URI; skips entries whose download/read fails so a missing photo never breaks the poster).
- `write_poster_browser` / `write_poster_map` / `render_poster_map` accept `photos: dict[str, str] | None`.

- [ ] **Step 1: Write the failing test**

```python
from usa_ovest.assets_fetch import build_photo_data_uris  # new

class BuildDataUrisTests(unittest.TestCase):
    def test_builds_uris_and_skips_failures(self) -> None:
        with TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "manifest.json"
            manifest.write_text(
                '[{"key":"ok","landmark":"L","url":"https://x/ok.png",'
                '"license":"CC0","attribution":"a","filename":"ok.png"},'
                '{"key":"bad","landmark":"L","url":"https://x/bad.png",'
                '"license":"CC0","attribution":"a","filename":"bad.png"}]',
                encoding="utf-8")

            def fake(url: str, dest: Path) -> None:
                if "ok" in url:
                    dest.write_bytes(b"\x89PNG\r\n\x1a\n")
                else:
                    raise OSError("network down")

            uris = build_photo_data_uris(manifest, tmp, downloader=fake)
            self.assertIn("ok", uris)
            self.assertNotIn("bad", uris)
            self.assertTrue(uris["ok"].startswith("data:image/png;base64,"))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_cli tests.test_assets_fetch -v`
Expected: FAIL — `ImportError: cannot import name 'build_photo_data_uris'`

- [ ] **Step 3: Write minimal implementation**

Append to `usa_ovest/assets_fetch.py`:

```python
def build_photo_data_uris(
    manifest_path: Path | str,
    cache_dir: Path | str,
    downloader: Downloader = _default_downloader,
) -> dict[str, str]:
    entries = load_photo_manifest(manifest_path)
    cache = Path(cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    uris: dict[str, str] = {}
    for entry in entries:
        destination = cache / entry.filename
        try:
            if not destination.exists():
                downloader(entry.url, destination)
            uris[entry.key] = image_data_uri(destination)
        except OSError:
            continue
    return uris
```

In `poster_map.py`: thread an optional `photos` parameter through `render_poster_map`, `write_poster_map`, and `write_poster_browser` (default `None`).
In `cli.py`: add `--photos-cache` (default `Path("assets/photos")`) and a manifest path constant; in the poster branch, build `photos = build_photo_data_uris(MANIFEST_PATH, arguments.photos_cache)` and pass `photos=photos` to the chosen writer. Guard with try/except so a photo failure logs a warning but still produces the poster.

- [ ] **Step 4: Run tests**

Run: `python -m unittest discover -s tests -v`
Expected: all PASS

- [ ] **Step 5: Manual end-to-end verification (real browser + assets)**

```bash
python -m usa_ovest \
  --kmz "/c/Users/giorg/Downloads/USA Ovest - Ottobre 2026.kmz" \
  --config config/trip.json --output output/data \
  --poster-map --map-output output
```

Open `output/map-poster.png` and `output/map-poster.pdf`. Confirm: paper texture, compass rose, pine parks, photo medallions with connectors, bottom photo strip, embedded display font in the title, terrain tints, quote ribbon, correct route. Verify the PDF page is A2.

- [ ] **Step 6: Commit**

```bash
git add usa_ovest/assets_fetch.py usa_ovest/poster_map.py usa_ovest/cli.py tests/test_cli.py tests/test_assets_fetch.py
git commit -m "feat: fetch landmark photos and render the deluxe poster end-to-end"
```

---

## Task 15: Update README

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Document the new flags and outputs**

Add a "Poster map" section: the `--poster-map`, `--map-output`, `--no-browser-render`, `--photos-cache` flags; that PNG/PDF are produced via headless Edge/Chrome (no pip deps); that photos come from `assets/photos/manifest.json` with credits in `assets/photos/CREDITS.md`; note the A2 PDF size and the browser requirement.

- [ ] **Step 2: Run full suite once more**

Run: `python -m unittest discover -s tests -v`
Expected: all PASS

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: document poster map generation and browser rendering"
```

---

## Self-Review notes (author)

- **Spec coverage:** paper/frame (T8), terrain tints (T13), geography restyle (folded into existing styling + T8/T13), route (existing, untouched), stops/parks pine glyph (T9), photo medallions (T11), compass/motifs/mini-USA/quote/legend (T9, T13), typography (T10), bottom strip (T12), sidebar stats (existing, restyled in T10/T13), assets photos+fonts+manifest+credits (T5–T7), browser PNG/PDF + fallback + CLI (T1–T4, T14), README (T15). All spec sections mapped.
- **No-network/no-browser in tests:** all enforced via injected `downloader`/`runner` and `mock.patch`; real browser only in the manual step (T14.5).
- **Type consistency:** `Runner`, `Downloader`, `PhotoEntry`, `photos: dict[str, str]`, and the `render_poster_map(..., photos=None)` signature are used identically across tasks.
- **Phasing:** Phase 1 alone already upgrades PNG/PDF quality from the current SVG; Phases 2–3 add the vintage look. Each task ends green and committable.
