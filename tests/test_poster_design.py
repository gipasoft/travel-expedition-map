from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from usa_ovest.poster_design import compass_rose, paper_defs, paper_overlay, pine_tree, font_style_block, photo_medallion, photo_strip, quote_ribbon, terrain_tints, mini_usa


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


class GlyphTests(unittest.TestCase):
    def test_compass_rose_has_group_and_cardinals(self) -> None:
        rose = compass_rose(100, 100, 18)
        self.assertIn('class="compass-rose"', rose)
        self.assertIn(">N<", rose)

    def test_pine_tree_is_a_group(self) -> None:
        tree = pine_tree(50, 60, 1.0)
        self.assertIn('class="poster-pine"', tree)
        self.assertIn("<path", tree)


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


class MedallionTests(unittest.TestCase):
    def test_medallion_has_clip_image_and_caption(self) -> None:
        m = photo_medallion(80, 80, 16, "data:image/png;base64,AAA", "Half Dome",
                            target=(120, 140))
        self.assertIn('class="photo-medallion"', m)
        self.assertIn("clipPath", m)
        self.assertIn('href="data:image/png;base64,AAA"', m)
        self.assertIn("Half Dome", m)
        self.assertIn("<line", m)  # connector to target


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

    def test_mini_usa_empty_states_is_lenient(self) -> None:
        result = mini_usa((), 0, 0, 40)
        self.assertIn('class="mini-usa"', result)


if __name__ == "__main__":
    unittest.main()
