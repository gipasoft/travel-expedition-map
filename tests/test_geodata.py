from __future__ import annotations

import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from tests.helpers import write_shapefile_zip
from usa_ovest.geodata import (
    NaturalEarthSource,
    _read_dbf,
    _is_target_state,
    download_natural_earth,
    load_natural_earth,
    read_shapefile_zip,
    GeoFeature,
)
from usa_ovest.models import Coordinate


class GeodataTests(unittest.TestCase):
    def test_dbf_numeric_overflow_marker_is_treated_as_missing(self) -> None:
        header = bytearray(32)
        header[0] = 0x03
        header[4:8] = (1).to_bytes(4, "little")
        header[8:10] = (65).to_bytes(2, "little")
        header[10:12] = (11).to_bytes(2, "little")
        descriptor = bytearray(32)
        descriptor[:9] = b"SCALERANK"
        descriptor[11] = ord("N")
        descriptor[16] = 10
        data = bytes(header) + bytes(descriptor) + b"\r " + b"**********" + b"\x1a"
        self.assertEqual(_read_dbf(data), [{"SCALERANK": None}])

    def test_dbf_character_null_padding_is_stripped(self) -> None:
        header = bytearray(32)
        header[0] = 0x03
        header[4:8] = (1).to_bytes(4, "little")
        header[8:10] = (65).to_bytes(2, "little")
        header[10:12] = (11).to_bytes(2, "little")
        descriptor = bytearray(32)
        descriptor[:4] = b"name"
        descriptor[11] = ord("C")
        descriptor[16] = 10
        data = bytes(header) + bytes(descriptor) + b"\r " + b"Utah\x00\x00\x00\x00\x00\x00" + b"\x1a"
        self.assertEqual(_read_dbf(data), [{"name": "Utah"}])

    def test_target_state_filter_accepts_lowercase_real_schema_fields(self) -> None:
        feature = GeoFeature(
            "states",
            "Polygon",
            ((Coordinate(-114, 37), Coordinate(-109, 37), Coordinate(-109, 42), Coordinate(-114, 42), Coordinate(-114, 37)),),
            {"name": "Utah", "iso_a2": "US"},
        )
        self.assertTrue(_is_target_state(feature))

    def test_reads_natural_earth_zip_attributes_and_polygon_parts(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = write_shapefile_zip(
                root,
                "ne_50m_admin_1_states_provinces",
                [
                    (
                        {"NAME": "California", "ADM0_A3": "USA", "REGION": "West"},
                        [[(-124.4, 32.5), (-114.1, 32.5), (-114.1, 42.0), (-124.4, 42.0), (-124.4, 32.5)]],
                    )
                ],
            )
            features = read_shapefile_zip(archive, "states")
        self.assertEqual(len(features), 1)
        self.assertEqual(features[0].layer, "states")
        self.assertEqual(features[0].properties["NAME"], "California")
        self.assertEqual(features[0].geometry_type, "Polygon")
        self.assertEqual(features[0].parts[0][0].longitude, -124.4)

    def test_skips_null_shapes_without_losing_dbf_alignment(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = write_shapefile_zip(
                root,
                "ne_50m_rivers_lake_centerlines",
                [
                    ({"NAME": "Null River", "ADM0_A3": "USA", "REGION": "West"}, []),
                    ({"NAME": "Real River", "ADM0_A3": "USA", "REGION": "West"}, [[(-120, 35), (-119, 36)]]),
                ],
                shape_type=3,
            )
            features = read_shapefile_zip(archive, "rivers")
        self.assertEqual(len(features), 1)
        self.assertEqual(features[0].properties["NAME"], "Real River")

    def test_download_natural_earth_uses_cache(self) -> None:
        calls: list[str] = []

        def fake_downloader(url: str, destination: Path) -> None:
            calls.append(url)
            write_shapefile_zip(
                destination.parent,
                destination.stem,
                [({"NAME": "Utah", "ADM0_A3": "USA", "REGION": "West"}, [[(-114, 37), (-109, 37), (-109, 42), (-114, 42), (-114, 37)]])],
            ).replace(destination)

        source = NaturalEarthSource(
            name="states",
            url="https://example.test/ne_50m_admin_1_states_provinces.zip",
            filename="ne_50m_admin_1_states_provinces.zip",
        )
        with TemporaryDirectory() as directory:
            cache = Path(directory)
            first = download_natural_earth(cache, (source,), downloader=fake_downloader)
            second = download_natural_earth(cache, (source,), downloader=fake_downloader)
        self.assertEqual(first, second)
        self.assertEqual(calls, [source.url])

    def test_load_natural_earth_filters_western_states_and_places(self) -> None:
        with TemporaryDirectory() as directory:
            cache = Path(directory)
            write_shapefile_zip(
                cache,
                "states",
                [
                    ({"NAME": "California", "ADM0_A3": "USA", "REGION": "West"}, [[(-124, 32), (-114, 32), (-114, 42), (-124, 42), (-124, 32)]]),
                    ({"NAME": "Florida", "ADM0_A3": "USA", "REGION": "South"}, [[(-87, 25), (-80, 25), (-80, 31), (-87, 31), (-87, 25)]]),
                ],
            )
            write_shapefile_zip(
                cache,
                "places",
                [
                    ({"NAME": "Los Angeles", "ADM0_A3": "USA", "REGION": "CA"}, [[(-118.24, 34.05)]]),
                    ({"NAME": "Miami", "ADM0_A3": "USA", "REGION": "FL"}, [[(-80.19, 25.76)]]),
                ],
                shape_type=1,
            )
            data = load_natural_earth(
                {
                    "states": cache / "states.zip",
                    "places": cache / "places.zip",
                }
            )
        self.assertEqual([item.properties["NAME"] for item in data.states], ["California"])
        self.assertEqual([item.properties["NAME"] for item in data.places], ["Los Angeles"])

    def test_load_natural_earth_clips_long_physical_lines_to_western_bounds(self) -> None:
        with TemporaryDirectory() as directory:
            cache = Path(directory)
            write_shapefile_zip(
                cache,
                "coastlines",
                [
                    (
                        {"NAME": "Long coastline", "ADM0_A3": "USA", "REGION": "West"},
                        [[(-170, 55), (-124, 42), (-122, 38), (-80, 25)]],
                    )
                ],
                shape_type=3,
            )
            data = load_natural_earth({"coastlines": cache / "coastlines.zip"})
        self.assertEqual(len(data.coastlines), 1)
        coordinates = [coordinate for part in data.coastlines[0].parts for coordinate in part]
        self.assertEqual([(coordinate.longitude, coordinate.latitude) for coordinate in coordinates], [(-124, 42), (-122, 38)])


if __name__ == "__main__":
    unittest.main()
