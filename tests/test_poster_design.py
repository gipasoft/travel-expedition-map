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


if __name__ == "__main__":
    unittest.main()
