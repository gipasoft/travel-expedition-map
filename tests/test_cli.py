from __future__ import annotations

import contextlib
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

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
            with contextlib.redirect_stdout(stdout):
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


if __name__ == "__main__":
    unittest.main()
