from __future__ import annotations

import unittest

from usa_ovest.poster_design import compass_rose, paper_defs, paper_overlay, pine_tree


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


if __name__ == "__main__":
    unittest.main()
