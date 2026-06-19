from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.helpers import sample_body, write_empty_zip, write_kmz
from usa_ovest.kmz_parser import KmzParseError, parse_kmz


class KmzParserTests(unittest.TestCase):
    def test_preserves_document_order_folder_and_metadata(self) -> None:
        with TemporaryDirectory() as directory:
            kmz = write_kmz(Path(directory), sample_body())

            parsed = parse_kmz(kmz)

        self.assertEqual(parsed.document_name, "Test trip")
        self.assertEqual(parsed.folders, ("Hotel", "Route"))
        self.assertEqual([item.id for item in parsed.placemarks], ["pm-001", "pm-002"])
        point, line = parsed.placemarks
        self.assertEqual(point.folder, "Hotel")
        self.assertEqual(point.description, "One night")
        self.assertEqual(point.style_url, "#hotel")
        self.assertEqual(point.geometry_type, "Point")
        self.assertEqual(point.coordinates[0].longitude, -118.25)
        self.assertEqual(point.coordinates[0].altitude, 12.0)
        self.assertEqual(line.folder, "Route")
        self.assertEqual(line.geometry_type, "LineString")
        self.assertEqual(len(line.coordinates), 2)

    def test_accepts_a_nonstandard_single_kml_entry(self) -> None:
        with TemporaryDirectory() as directory:
            kmz = write_kmz(Path(directory), sample_body(), "map/content.kml")
            parsed = parse_kmz(kmz)
        self.assertEqual(len(parsed.placemarks), 2)

    def test_rejects_an_archive_without_kml(self) -> None:
        with TemporaryDirectory() as directory:
            kmz = write_empty_zip(Path(directory))
            with self.assertRaisesRegex(KmzParseError, "KML"):
                parse_kmz(kmz)

    def test_rejects_invalid_coordinate_ranges(self) -> None:
        body = "<Placemark><name>Bad</name><Point><coordinates>-181,34</coordinates></Point></Placemark>"
        with TemporaryDirectory() as directory:
            kmz = write_kmz(Path(directory), body)
            with self.assertRaisesRegex(KmzParseError, "longitude"):
                parse_kmz(kmz)

    def test_rejects_unsupported_geometry(self) -> None:
        body = "<Placemark><name>Area</name><Polygon><outerBoundaryIs /></Polygon></Placemark>"
        with TemporaryDirectory() as directory:
            kmz = write_kmz(Path(directory), body)
            with self.assertRaisesRegex(KmzParseError, "unsupported geometry"):
                parse_kmz(kmz)


if __name__ == "__main__":
    unittest.main()
