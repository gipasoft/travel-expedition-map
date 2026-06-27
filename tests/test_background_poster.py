from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.test_poster_map import poster_dataset
from usa_ovest.background_poster import (
    DEFAULT_BACKGROUND,
    render_background_poster,
    write_background_poster,
)


class BackgroundPosterTests(unittest.TestCase):
    def test_render_embeds_background_and_real_route(self) -> None:
        svg = render_background_poster(poster_dataset())
        self.assertIn('id="background-route-poster"', svg)
        self.assertIn("mappa-senza-percorso.png", svg)
        self.assertIn("data:image/png;base64,", svg)
        self.assertIn('class="background-route-casing"', svg)
        self.assertIn('class="background-route-line"', svg)
        self.assertEqual(svg.count('class="background-stop"'), 16)
        self.assertIn('data-stop-index="1"', svg)
        self.assertIn('data-stop-index="16"', svg)

    def test_default_background_asset_exists(self) -> None:
        self.assertTrue(DEFAULT_BACKGROUND.exists())

    def test_write_background_poster_creates_svg_pdf_png(self) -> None:
        with TemporaryDirectory() as directory:
            paths = write_background_poster(poster_dataset(), Path(directory))
            signatures = {path.name: path.read_bytes()[:8] for path in paths}
            png_size = (Path(directory) / "map-background-poster.png").stat().st_size
        self.assertEqual(
            [path.name for path in paths],
            ["map-background-poster.svg", "map-background-poster.pdf", "map-background-poster.png"],
        )
        self.assertTrue(signatures["map-background-poster.svg"].startswith(b"<?xml"))
        self.assertTrue(signatures["map-background-poster.pdf"].startswith(b"%PDF"))
        self.assertEqual(signatures["map-background-poster.png"], b"\x89PNG\r\n\x1a\n")
        self.assertGreater(png_size, 1_000_000)


if __name__ == "__main__":
    unittest.main()
