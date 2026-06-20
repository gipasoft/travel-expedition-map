from __future__ import annotations

import unittest

from usa_ovest.models import Coordinate
from usa_ovest.projection import project_coordinate, project_parts


class ProjectionTests(unittest.TestCase):
    def test_epsg_5070_false_origin_projects_to_zero(self) -> None:
        projected = project_coordinate(Coordinate(-96.0, 23.0))
        self.assertAlmostEqual(projected.x, 0.0, places=6)
        self.assertAlmostEqual(projected.y, 0.0, places=6)

    def test_reprojects_western_coordinates_to_meter_space(self) -> None:
        projected = project_coordinate(Coordinate(-118.2437, 34.0522))
        self.assertLess(projected.x, -1_500_000)
        self.assertGreater(projected.y, 1_000_000)
        self.assertEqual(projected.source, Coordinate(-118.2437, 34.0522))

    def test_project_parts_preserves_part_structure(self) -> None:
        parts = ((Coordinate(-118, 34), Coordinate(-117, 35)),)
        projected = project_parts(parts)
        self.assertEqual(len(projected), 1)
        self.assertEqual(len(projected[0]), 2)
        self.assertNotEqual(projected[0][0].x, parts[0][0].longitude)


if __name__ == "__main__":
    unittest.main()
