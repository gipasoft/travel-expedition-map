from __future__ import annotations

import unittest
from dataclasses import replace

from usa_ovest.classification import classify_placemarks
from usa_ovest.config import LocationDefinition, TimelineEntry, TripConfig
from usa_ovest.dataset import DatasetError, build_dataset
from usa_ovest.models import Coordinate, ParsedKml, Placemark


def source_point(name: str, source_index: int = 1) -> Placemark:
    return Placemark(
        id=f"pm-{source_index:03d}",
        source_index=source_index,
        name=name,
        folder=None,
        description=None,
        style_url=None,
        geometry_type="Point",
        coordinates=(Coordinate(-118.25, 34.05),),
    )


def complete_config() -> TripConfig:
    stops = tuple(
        LocationDefinition(
            name="Los Angeles" if index in {1, 16} else f"Stop {index}",
            source_names=("Los Angeles",) if index in {1, 16} else (f"Source {index}",),
            fallback=None if index in {1, 16} else Coordinate(-118 + index / 100, 34),
        )
        for index in range(1, 17)
    )
    highlights = tuple(
        LocationDefinition(
            name=f"Highlight {index}",
            source_names=(f"Highlight source {index}",),
            fallback=Coordinate(-119 + index / 100, 35),
        )
        for index in range(1, 10)
    )
    return TripConfig(
        expected_counts={},
        folder_categories={},
        name_categories={"Los Angeles": "citta"},
        keyword_categories={},
        stops=stops,
        highlights=highlights,
        timeline=(
            TimelineEntry("2026-10-07", "Los Angeles"),
            TimelineEntry("2026-10-27", "Los Angeles"),
        ),
    )


def parsed_with(*placemarks: Placemark) -> ParsedKml:
    return ParsedKml("Trip", (), tuple(placemarks))


class DatasetTests(unittest.TestCase):
    def test_stop_prefers_a_matching_kmz_point(self) -> None:
        parsed = parsed_with(source_point("Los Angeles"))
        classified = classify_placemarks(parsed.placemarks, complete_config())

        dataset = build_dataset(parsed, classified, complete_config())

        self.assertEqual(dataset.stops[0].coordinate_source, "kmz")
        self.assertEqual(dataset.stops[0].source_placemark_id, "pm-001")
        self.assertEqual(dataset.stops[0].date, "2026-10-07")
        self.assertEqual(dataset.stops[-1].date, "2026-10-27")

    def test_missing_stop_uses_documented_config_coordinate(self) -> None:
        parsed = parsed_with(source_point("Los Angeles"))
        config = complete_config()
        classified = classify_placemarks(parsed.placemarks, config)

        dataset = build_dataset(parsed, classified, config)

        fallback_stop = dataset.stops[1]
        self.assertEqual(fallback_stop.name, "Stop 2")
        self.assertEqual(fallback_stop.coordinate_source, "config")
        self.assertIsNone(fallback_stop.source_placemark_id)

    def test_missing_location_without_fallback_is_an_error(self) -> None:
        parsed = parsed_with(source_point("Los Angeles"))
        config = complete_config()
        broken_stops = list(config.stops)
        broken_stops[1] = replace(broken_stops[1], fallback=None)
        broken = replace(config, stops=tuple(broken_stops))
        classified = classify_placemarks(parsed.placemarks, broken)

        with self.assertRaisesRegex(DatasetError, "Stop 2"):
            build_dataset(parsed, classified, broken)

    def test_expected_source_counts_are_enforced(self) -> None:
        parsed = parsed_with(source_point("Los Angeles"))
        config = replace(complete_config(), expected_counts={"placemarks": 57})
        classified = classify_placemarks(parsed.placemarks, config)

        with self.assertRaisesRegex(DatasetError, "placemarks.*expected 57.*found 1"):
            build_dataset(parsed, classified, config)


if __name__ == "__main__":
    unittest.main()
