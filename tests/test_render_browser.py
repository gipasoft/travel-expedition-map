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
