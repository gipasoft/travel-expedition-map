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
