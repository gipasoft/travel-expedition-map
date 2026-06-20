from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from usa_ovest.classification import classify_placemarks
from usa_ovest.config import ConfigError, LabelOverride, TripConfig, load_config
from usa_ovest.models import Coordinate, Placemark


def point(
    name: str,
    *,
    folder: str | None = None,
    longitude: float = -118.0,
    latitude: float = 34.0,
    source_index: int = 1,
) -> Placemark:
    return Placemark(
        id=f"pm-{source_index:03d}",
        source_index=source_index,
        name=name,
        folder=folder,
        description=None,
        style_url=None,
        geometry_type="Point",
        coordinates=(Coordinate(longitude, latitude),),
    )


def line(name: str = "Route") -> Placemark:
    return Placemark(
        id="pm-099",
        source_index=99,
        name=name,
        folder="Route",
        description=None,
        style_url=None,
        geometry_type="LineString",
        coordinates=(Coordinate(-118, 34), Coordinate(-117, 35)),
    )


def config() -> TripConfig:
    return TripConfig(
        expected_counts={},
        folder_categories={"Hotel": "pernottamento", "Parchi": "parco"},
        name_categories={"Los Angeles": "citta", "Tioga Road": "scenic_drive"},
        keyword_categories={"trail": "trekking"},
        stops=(),
        highlights=(),
        timeline=(),
        technical_labels=(),
        label_overrides={},
    )


class ClassificationTests(unittest.TestCase):
    def test_load_config_rejects_unknown_categories(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "trip.json"
            path.write_text(
                '{"folder_categories":{"Hotel":"unknown"},"name_categories":{},'
                '"keyword_categories":{},"stops":[],"highlights":[],"timeline":[]}',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ConfigError, "unknown category"):
                load_config(path)

    def test_load_config_parses_technical_labels_and_label_overrides(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "trip.json"
            path.write_text(
                """
                {
                  "folder_categories": {},
                  "name_categories": {},
                  "keyword_categories": {},
                  "stops": [],
                  "highlights": [],
                  "timeline": [],
                  "technical_labels": [
                    {
                      "name": "Yosemite National Park",
                      "kind": "national_park",
                      "priority": 95,
                      "fallback": [-119.5383, 37.8651]
                    }
                  ],
                  "label_overrides": {
                    "Yosemite National Park": {"dx": -80, "dy": -30, "anchor": "end"}
                  }
                }
                """,
                encoding="utf-8",
            )
            loaded = load_config(path)
        self.assertEqual(loaded.technical_labels[0].name, "Yosemite National Park")
        self.assertEqual(loaded.technical_labels[0].kind, "national_park")
        self.assertEqual(loaded.technical_labels[0].priority, 95)
        self.assertEqual(
            loaded.label_overrides["Yosemite National Park"],
            LabelOverride(dx=-80, dy=-30, anchor="end"),
        )

    def test_folder_category_precedes_name_rule(self) -> None:
        result = classify_placemarks((point("Los Angeles", folder="Hotel"),), config())
        self.assertEqual(result[0].category, "pernottamento")
        self.assertEqual(result[0].classification_source, "folder:Hotel")

    def test_name_matching_ignores_case_and_accents(self) -> None:
        result = classify_placemarks((point("LOS ANGELES"),), config())
        self.assertEqual(result[0].category, "citta")
        self.assertEqual(result[0].classification_source, "name:Los Angeles")

    def test_keyword_rule_precedes_explicit_viewpoint_fallback(self) -> None:
        result = classify_placemarks((point("Bright Angel Trail"),), config())
        self.assertEqual(result[0].category, "trekking")
        self.assertEqual(result[0].classification_source, "keyword:trail")

    def test_unmatched_point_is_explicit_viewpoint_fallback(self) -> None:
        result = classify_placemarks((point("Unknown overlook"),), config())
        self.assertEqual(result[0].category, "viewpoint")
        self.assertEqual(result[0].classification_source, "fallback:viewpoint")

    def test_lines_are_routes_and_not_point_categories(self) -> None:
        result = classify_placemarks((line(),), config())
        self.assertEqual(result[0].category, "route")
        self.assertIsNone(result[0].duplicate_group)

    def test_nearby_points_share_a_deterministic_duplicate_group(self) -> None:
        items = (
            point("A", longitude=-118.0, latitude=34.0, source_index=1),
            point("B", longitude=-118.0001, latitude=34.0001, source_index=2),
            point("C", longitude=-117.0, latitude=35.0, source_index=3),
        )
        result = classify_placemarks(items, config(), duplicate_radius_m=75)
        self.assertEqual(result[0].duplicate_group, "dup-001")
        self.assertEqual(result[1].duplicate_group, "dup-001")
        self.assertEqual(result[2].duplicate_group, "dup-002")


if __name__ == "__main__":
    unittest.main()
