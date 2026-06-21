from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from usa_ovest.assets_fetch import (
    PhotoEntry,
    build_photo_data_uris,
    download_photos,
    image_data_uri,
    font_face_css,
    load_photo_manifest,
)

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
