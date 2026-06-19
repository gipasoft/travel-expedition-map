from __future__ import annotations

import contextlib
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.helpers import sample_body, write_kmz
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


if __name__ == "__main__":
    unittest.main()
