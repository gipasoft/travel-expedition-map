from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from usa_ovest.models import ClassifiedPlacemark, Coordinate, Placemark
from usa_ovest.config import LabelOverride, TechnicalLabelDefinition
from usa_ovest.dataset import ResolvedHighlight, ResolvedStop, TripDataset
from usa_ovest.geodata import GeoFeature, NaturalEarthData
from usa_ovest.technical_map import render_technical_map, write_technical_map


def line(name: str) -> ClassifiedPlacemark:
    return ClassifiedPlacemark(
        Placemark(
            id="route-1",
            source_index=1,
            name=name,
            folder="Route",
            description=None,
            style_url=None,
            geometry_type="LineString",
            coordinates=(Coordinate(-118, 34), Coordinate(-117, 35)),
        ),
        "route",
        "geometry",
        None,
    )


def dataset() -> TripDataset:
    stops = tuple(
        ResolvedStop(index, f"Stop {index}", Coordinate(-118 + index / 10, 34), "config", None, None)
        for index in range(1, 17)
    )
    highlights = tuple(
        ResolvedHighlight(f"Highlight {index}", Coordinate(-119 + index / 10, 35), "config", None)
        for index in range(1, 10)
    )
    return TripDataset(
        document_name="Test",
        folders=(),
        placemarks=(line("Route 1"), line("Route 2"), line("Route 3")),
        stops=stops,
        highlights=highlights,
        timeline=(),
        warnings=(),
        technical_labels=(),
        label_overrides={},
    )


def collision_dataset() -> TripDataset:
    stops = tuple(
        [ResolvedStop(1, "San Francisco", Coordinate(-122.4194, 37.7749), "config", None, None)]
        + [
            ResolvedStop(index, f"Stop {index}", Coordinate(-121 + index / 20, 36), "config", None, None)
            for index in range(2, 17)
        ]
    )
    highlights = (
        ResolvedHighlight("Golden Gate Bridge", Coordinate(-122.4783, 37.8199), "config", None),
        ResolvedHighlight("Alcatraz", Coordinate(-122.4230, 37.8267), "config", None),
        ResolvedHighlight("Sphere Las Vegas", Coordinate(-115.1776, 36.1205), "config", None),
        ResolvedHighlight("Horseshoe Bend", Coordinate(-111.5104, 36.8792), "config", None),
        ResolvedHighlight("Antelope Canyon", Coordinate(-111.3743, 36.8619), "config", None),
        ResolvedHighlight("Half Dome", Coordinate(-119.5332, 37.7459), "config", None),
        ResolvedHighlight("Highlight 7", Coordinate(-118.9, 35.7), "config", None),
        ResolvedHighlight("Highlight 8", Coordinate(-118.7, 35.5), "config", None),
        ResolvedHighlight("Highlight 9", Coordinate(-118.5, 35.3), "config", None),
    )
    parks = (
        ClassifiedPlacemark(
            Placemark(
                id="pm-yosemite",
                source_index=10,
                name="Parco nazionale di Yosemite",
                folder="Parchi",
                description=None,
                style_url=None,
                geometry_type="Point",
                coordinates=(Coordinate(-119.5383, 37.8651),),
            ),
            "parco",
            "folder:Parchi",
            None,
        ),
    )
    return TripDataset(
        document_name="Test",
        folders=(),
        placemarks=(line("Route 1"), line("Route 2"), line("Route 3"), *parks),
        stops=stops,
        highlights=highlights,
        timeline=(),
        warnings=(),
        technical_labels=(
            TechnicalLabelDefinition(
                name="Yosemite National Park",
                kind="national_park",
                priority=95,
                fallback=Coordinate(-119.5383, 37.8651),
            ),
        ),
        label_overrides={
            "San Francisco": LabelOverride(dx=-120, dy=-5, anchor="end"),
            "Golden Gate Bridge": LabelOverride(dx=-125, dy=-45, anchor="end"),
            "Alcatraz": LabelOverride(dx=90, dy=25, anchor="start"),
            "Sphere Las Vegas": LabelOverride(dx=95, dy=-25, anchor="start"),
            "Horseshoe Bend": LabelOverride(dx=90, dy=-35, anchor="start"),
            "Antelope Canyon": LabelOverride(dx=100, dy=25, anchor="start"),
            "Half Dome": LabelOverride(dx=95, dy=35, anchor="start"),
            "Yosemite National Park": LabelOverride(dx=-120, dy=-30, anchor="end"),
        },
    )


def geodata() -> NaturalEarthData:
    state = GeoFeature(
        "states",
        "Polygon",
        ((Coordinate(-124, 32), Coordinate(-114, 32), Coordinate(-114, 42), Coordinate(-124, 42), Coordinate(-124, 32)),),
        {"NAME": "California"},
    )
    coast = GeoFeature("coastlines", "LineString", ((Coordinate(-124, 32), Coordinate(-124, 42)),), {})
    lake = GeoFeature(
        "lakes",
        "Polygon",
        ((Coordinate(-119, 36), Coordinate(-118, 36), Coordinate(-118, 37), Coordinate(-119, 37), Coordinate(-119, 36)),),
        {"NAME": "Test Lake"},
    )
    river = GeoFeature("rivers", "LineString", ((Coordinate(-120, 35), Coordinate(-119, 36)),), {"NAME": "Test River"})
    city = GeoFeature("places", "Point", ((Coordinate(-118.2437, 34.0522),),), {"NAME": "Los Angeles"})
    return NaturalEarthData(
        countries=(),
        states=(state,),
        coastlines=(coast,),
        lakes=(lake,),
        rivers=(river,),
        places=(city,),
    )


class TechnicalMapTests(unittest.TestCase):
    def test_render_technical_svg_contains_basemap_routes_stops_and_highlights(self) -> None:
        svg = render_technical_map(dataset(), geodata())
        self.assertIn("<svg", svg)
        self.assertIn('id="state-boundaries"', svg)
        self.assertIn('id="kmz-routes"', svg)
        self.assertEqual(svg.count('class="kmz-route"'), 3)
        self.assertEqual(svg.count('class="stop"'), 16)
        self.assertEqual(svg.count('class="highlight"'), 9)
        self.assertIn('class="lake"', svg)
        self.assertIn('class="river"', svg)
        state_paths = re.findall(r'<path class="state"[^>]+>', svg)
        self.assertTrue(state_paths)
        self.assertTrue(all('fill="none"' in path for path in state_paths))
        self.assertIn(">16<", svg)
        self.assertIn('data-city="Los Angeles"', svg)
        self.assertIn("Highlight 9", svg)

    def test_label_layout_prioritizes_parks_avoids_collisions_and_draws_leaders(self) -> None:
        svg = render_technical_map(collision_dataset(), geodata())
        self.assertIn("Yosemite National Park", svg)
        self.assertIn('class="national-park-label"', svg)
        self.assertIn('class="city"', svg)
        self.assertIn('class="highlight-label"', svg)
        self.assertIn('class="stop-label"', svg)
        self.assertIn('class="label-leader"', svg)
        yosemite = re.search(
            r'<text class="national-park-label"[^>]+data-label="Yosemite National Park"[^>]+data-priority="95"',
            svg,
        )
        half_dome = re.search(
            r'<text class="highlight-label"[^>]+data-label="Half Dome"[^>]+data-priority="40"',
            svg,
        )
        self.assertIsNotNone(yosemite)
        self.assertIsNotNone(half_dome)
        boxes = [
            tuple(float(value) for value in match)
            for match in re.findall(
                r'data-box="([0-9.\-]+),([0-9.\-]+),([0-9.\-]+),([0-9.\-]+)"',
                svg,
            )
        ]
        for index, left in enumerate(boxes):
            self.assertGreaterEqual(left[0], 0)
            self.assertGreaterEqual(left[1], 0)
            self.assertLessEqual(left[2], 1400)
            self.assertLessEqual(left[3], 950)
            for right in boxes[index + 1 :]:
                overlaps = (
                    left[0] < right[2]
                    and left[2] > right[0]
                    and left[1] < right[3]
                    and left[3] > right[1]
                )
                self.assertFalse(overlaps, f"label boxes overlap: {left} vs {right}")

    def test_minor_revision_simplifies_city_layer_and_limits_leader_lines(self) -> None:
        svg = render_technical_map(collision_dataset(), geodata())
        self.assertNotIn('class="city-label"', svg)
        self.assertEqual(svg.count('data-label="San Francisco"'), 1)
        self.assertEqual(svg.count('data-label="Las Vegas"'), 0)
        self.assertLessEqual(svg.count('class="label-leader"'), 12)

    def test_san_francisco_cluster_uses_manual_label_slots(self) -> None:
        svg = render_technical_map(collision_dataset(), geodata())
        cluster = {}
        for name in ("San Francisco", "Golden Gate Bridge", "Alcatraz"):
            match = re.search(
                rf'<text class="[^"]+" x="([0-9.\-]+)" y="([0-9.\-]+)"[^>]+data-label="{name}"',
                svg,
            )
            self.assertIsNotNone(match, name)
            cluster[name] = (float(match.group(1)), float(match.group(2)))
        self.assertLess(cluster["Golden Gate Bridge"][1], cluster["San Francisco"][1])
        self.assertLess(cluster["San Francisco"][1], cluster["Alcatraz"][1])

    def test_write_technical_map_creates_svg_pdf_png(self) -> None:
        with TemporaryDirectory() as directory:
            paths = write_technical_map(dataset(), geodata(), Path(directory))
            signatures = {
                path.name: path.read_bytes()[:8]
                for path in paths
            }
        self.assertEqual([path.name for path in paths], ["map-technical.svg", "map-technical.pdf", "map-technical.png"])
        self.assertTrue(signatures["map-technical.svg"].startswith(b"<?xml"))
        self.assertTrue(signatures["map-technical.pdf"].startswith(b"%PDF"))
        self.assertEqual(signatures["map-technical.png"], b"\x89PNG\r\n\x1a\n")


if __name__ == "__main__":
    unittest.main()
