from __future__ import annotations

import contextlib
import io
import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from tests.helpers import sample_body, write_kmz, write_shapefile_zip
from usa_ovest.cli import main


def write_cli_config(path: Path) -> Path:
    stops = [
        {
            "name": f"Stop {index}",
            "source_names": [],
            "fallback": [-118 + index / 100, 34],
        }
        for index in range(1, 17)
    ]
    highlights = [
        {
            "name": f"Highlight {index}",
            "source_names": [],
            "fallback": [-119 + index / 100, 35],
        }
        for index in range(1, 10)
    ]
    config = {
        "expected_counts": {"folders": 2, "placemarks": 2, "points": 1, "line_strings": 1},
        "folder_categories": {"Hotel": "pernottamento"},
        "name_categories": {},
        "keyword_categories": {},
        "stops": stops,
        "highlights": highlights,
        "timeline": [],
    }
    path.write_text(json.dumps(config), encoding="utf-8")
    return path


def write_geodata_cache(path: Path) -> Path:
    path.mkdir()
    write_shapefile_zip(
        path,
        "ne_50m_admin_0_countries",
        [({"NAME": "United States of America", "ADM0_A3": "USA", "REGION": "North America"}, [[(-125, 31), (-108, 31), (-108, 43), (-125, 43), (-125, 31)]])],
    )
    write_shapefile_zip(
        path,
        "ne_50m_admin_1_states_provinces",
        [({"NAME": "California", "ADM0_A3": "USA", "REGION": "West"}, [[(-124, 32), (-114, 32), (-114, 42), (-124, 42), (-124, 32)]])],
    )
    write_shapefile_zip(
        path,
        "ne_50m_coastline",
        [({"NAME": "Pacific", "ADM0_A3": "USA", "REGION": "West"}, [[(-124, 32), (-124, 42)]])],
        shape_type=3,
    )
    write_shapefile_zip(
        path,
        "ne_50m_lakes",
        [({"NAME": "Lake", "ADM0_A3": "USA", "REGION": "West"}, [[(-119, 36), (-118, 36), (-118, 37), (-119, 37), (-119, 36)]])],
    )
    write_shapefile_zip(
        path,
        "ne_50m_rivers_lake_centerlines",
        [({"NAME": "River", "ADM0_A3": "USA", "REGION": "West"}, [[(-120, 35), (-119, 36)]])],
        shape_type=3,
    )
    write_shapefile_zip(
        path,
        "ne_50m_populated_places",
        [({"NAME": "Los Angeles", "ADM0_A3": "USA", "REGION": "West"}, [[(-118.2437, 34.0522)]])],
        shape_type=1,
    )
    return path


class CliTests(unittest.TestCase):
    def test_cli_generates_reports(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            kmz = write_kmz(root, sample_body())
            config = write_cli_config(root / "config.json")
            output = root / "output"
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                result = main(["--kmz", str(kmz), "--config", str(config), "--output", str(output)])
            generated = sorted(path.name for path in output.iterdir())
        self.assertEqual(result, 0)
        self.assertEqual(len(generated), 7)
        self.assertIn("Generated 7 files", stdout.getvalue())

    def test_verify_only_prints_invariants_without_writing_reports(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            kmz = write_kmz(root, sample_body())
            config = write_cli_config(root / "config.json")
            output = root / "output"
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                result = main(
                    [
                        "--kmz",
                        str(kmz),
                        "--config",
                        str(config),
                        "--output",
                        str(output),
                        "--verify-only",
                    ]
                )
        self.assertEqual(result, 0)
        self.assertFalse(output.exists())
        self.assertIn("2 placemarks, 1 points, 1 routes, 16 stops, 9 highlights", stdout.getvalue())

    def test_cli_generates_phase_two_technical_map_from_cached_geodata(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            kmz = write_kmz(root, sample_body())
            config = write_cli_config(root / "config.json")
            output = root / "output" / "data"
            map_output = root / "output"
            cache = write_geodata_cache(root / "natural-earth")
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                result = main(
                    [
                        "--kmz",
                        str(kmz),
                        "--config",
                        str(config),
                        "--output",
                        str(output),
                        "--technical-map",
                        "--geodata-cache",
                        str(cache),
                        "--map-output",
                        str(map_output),
                    ]
                )
            generated = sorted(path.name for path in map_output.iterdir() if path.is_file())
        self.assertEqual(result, 0)
        self.assertEqual(generated, ["map-technical.pdf", "map-technical.png", "map-technical.svg"])
        self.assertIn("Generated 3 technical map files", stdout.getvalue())

    def test_cli_generates_phase_three_poster_map_from_cached_geodata(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            kmz = write_kmz(root, sample_body())
            config = write_cli_config(root / "config.json")
            output = root / "output" / "data"
            map_output = root / "output"
            cache = write_geodata_cache(root / "natural-earth")
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout), \
                 mock.patch("usa_ovest.cli.find_browser", return_value=None):
                result = main(
                    [
                        "--kmz",
                        str(kmz),
                        "--config",
                        str(config),
                        "--output",
                        str(output),
                        "--poster-map",
                        "--geodata-cache",
                        str(cache),
                        "--map-output",
                        str(map_output),
                    ]
                )
            generated = sorted(path.name for path in map_output.iterdir() if path.is_file())
        self.assertEqual(result, 0)
        self.assertEqual(generated, ["map-poster.pdf", "map-poster.png", "map-poster.svg"])
        self.assertIn("Generated 3 poster map files", stdout.getvalue())

    def test_cli_generates_background_poster(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            kmz = write_kmz(root, sample_body())
            config = write_cli_config(root / "config.json")
            output = root / "output" / "data"
            map_output = root / "output"
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                result = main(
                    [
                        "--kmz",
                        str(kmz),
                        "--config",
                        str(config),
                        "--output",
                        str(output),
                        "--background-poster",
                        "--map-output",
                        str(map_output),
                    ]
                )
            generated = sorted(path.name for path in map_output.iterdir() if path.is_file())
        self.assertEqual(result, 0)
        self.assertEqual(
            generated,
            ["map-background-poster.pdf", "map-background-poster.png", "map-background-poster.svg"],
        )
        self.assertIn("Generated 3 background poster files", stdout.getvalue())

    def _run_main_with_poster(self, tmp: Path, extra_args: list[str] | None = None) -> int:
        """Run main() with --poster-map, patching geodata so no network is used."""
        from usa_ovest.geodata import NaturalEarthData

        kmz = write_kmz(tmp, sample_body())
        config = write_cli_config(tmp / "config.json")
        output = tmp / "output" / "data"
        map_output = tmp / "output"
        argv = [
            "--kmz", str(kmz),
            "--config", str(config),
            "--output", str(output),
            "--map-output", str(map_output),
            "--poster-map",
        ]
        if extra_args:
            argv.extend(extra_args)
        empty_geodata = NaturalEarthData(
            countries=(), states=(), coastlines=(), lakes=(), rivers=(), places=()
        )
        with mock.patch("usa_ovest.cli.download_natural_earth"), \
             mock.patch("usa_ovest.cli.load_natural_earth", return_value=empty_geodata):
            return main(argv)

    def test_poster_map_uses_browser_when_available(self) -> None:
        """When a browser is found and --no-browser-render is absent, browser render functions are called."""
        with TemporaryDirectory() as directory:
            tmp = Path(directory)
            with mock.patch("usa_ovest.cli.find_browser", return_value=Path("chrome.exe")), \
                 mock.patch("usa_ovest.poster_map.render_svg_to_png") as png_mock, \
                 mock.patch("usa_ovest.poster_map.render_svg_to_pdf") as pdf_mock:
                png_mock.side_effect = lambda svg, out, **kw: Path(out)
                pdf_mock.side_effect = lambda svg, out, **kw: Path(out)
                exit_code = self._run_main_with_poster(tmp)
        self.assertEqual(exit_code, 0)
        self.assertTrue(png_mock.called)
        self.assertTrue(pdf_mock.called)

    def test_poster_map_falls_back_when_no_browser_render_flag_set(self) -> None:
        """With --no-browser-render, write_poster_map is used and browser render functions are not called."""
        with TemporaryDirectory() as directory:
            tmp = Path(directory)
            with mock.patch("usa_ovest.cli.find_browser", return_value=Path("chrome.exe")), \
                 mock.patch("usa_ovest.poster_map.render_svg_to_png") as png_mock, \
                 mock.patch("usa_ovest.poster_map.render_svg_to_pdf") as pdf_mock, \
                 mock.patch("usa_ovest.cli.write_poster_map") as write_mock:
                write_mock.return_value = (Path("map-poster.svg"), Path("map-poster.pdf"), Path("map-poster.png"))
                exit_code = self._run_main_with_poster(tmp, extra_args=["--no-browser-render"])
        self.assertEqual(exit_code, 0)
        self.assertFalse(png_mock.called)
        self.assertFalse(pdf_mock.called)
        self.assertTrue(write_mock.called)

    def test_poster_map_falls_back_when_browser_render_fails(self) -> None:
        """If Chrome/Edge is present but crashes, the CLI still writes legacy poster outputs."""
        with TemporaryDirectory() as directory:
            tmp = Path(directory)
            with mock.patch("usa_ovest.cli.find_browser", return_value=Path("chrome.exe")), \
                 mock.patch("usa_ovest.cli.write_poster_browser") as browser_mock, \
                 mock.patch("usa_ovest.cli.write_poster_map") as write_mock:
                browser_mock.side_effect = subprocess.CalledProcessError(1, ["chrome.exe"])
                write_mock.return_value = (
                    Path("map-poster.svg"),
                    Path("map-poster.pdf"),
                    Path("map-poster.png"),
                )
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr):
                    exit_code = self._run_main_with_poster(tmp)
        self.assertEqual(exit_code, 0)
        self.assertTrue(browser_mock.called)
        self.assertTrue(write_mock.called)
        self.assertIn("browser render failed", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
