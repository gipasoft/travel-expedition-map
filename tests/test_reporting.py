from __future__ import annotations

import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.test_dataset import complete_config, parsed_with, source_point
from usa_ovest.classification import classify_placemarks
from usa_ovest.dataset import build_dataset
from usa_ovest.models import Coordinate, Placemark
from usa_ovest.reporting import write_reports


def sample_dataset():
    route = Placemark(
        id="pm-002",
        source_index=2,
        name="Route",
        folder="Directions",
        description=None,
        style_url="#route",
        geometry_type="LineString",
        coordinates=(Coordinate(-118.25, 34.05), Coordinate(-117.25, 35.05)),
    )
    parsed = parsed_with(source_point("Los Angeles"), route)
    config = complete_config()
    return build_dataset(parsed, classify_placemarks(parsed.placemarks, config), config)


class ReportingTests(unittest.TestCase):
    def test_writes_the_phase_one_output_contract(self) -> None:
        with TemporaryDirectory() as directory:
            paths = write_reports(sample_dataset(), Path(directory))
            names = {path.name for path in paths}
        self.assertEqual(
            names,
            {
                "dataset.json",
                "points.csv",
                "routes.geojson",
                "stops.csv",
                "highlights.csv",
                "summary.json",
                "report.md",
            },
        )

    def test_summary_and_geojson_expose_source_counts(self) -> None:
        with TemporaryDirectory() as directory:
            output = Path(directory)
            write_reports(sample_dataset(), output)
            summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
            routes = json.loads((output / "routes.geojson").read_text(encoding="utf-8"))
        self.assertEqual(summary["counts"]["placemarks"], 2)
        self.assertEqual(summary["counts"]["points"], 1)
        self.assertEqual(summary["counts"]["line_strings"], 1)
        self.assertEqual(summary["counts"]["stops"], 16)
        self.assertEqual(summary["counts"]["highlights"], 9)
        self.assertEqual(routes["type"], "FeatureCollection")
        self.assertEqual(routes["features"][0]["geometry"]["type"], "LineString")

    def test_points_csv_keeps_classification_and_duplicate_audit_fields(self) -> None:
        with TemporaryDirectory() as directory:
            output = Path(directory)
            write_reports(sample_dataset(), output)
            with (output / "points.csv").open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["category"], "citta")
        self.assertEqual(rows[0]["classification_source"], "name:Los Angeles")
        self.assertEqual(rows[0]["duplicate_group"], "dup-001")


if __name__ == "__main__":
    unittest.main()
