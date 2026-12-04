"""W2 geometry 自测：距离 / 相交 / 点在多边形 / 圆弧离散 / 光圈外形 / 网格索引。"""

import math
import unittest

from kernel import geometry
from kernel.model import Aperture, UnsupportedFeature


class TestDistanceSegment(unittest.TestCase):
    def test_perpendicular_distance(self) -> None:
        d = geometry.distance_point_segment((1.0, 1.0), (0.0, 0.0), (2.0, 0.0))
        self.assertAlmostEqual(d, 1.0, places=6)

    def test_endpoint_distance(self) -> None:
        d = geometry.distance_point_segment((3.0, 0.0), (0.0, 0.0), (2.0, 0.0))
        self.assertAlmostEqual(d, 1.0, places=6)

    def test_zero_length_segment(self) -> None:
        d = geometry.distance_point_segment((1.0, 1.0), (0.0, 0.0), (0.0, 0.0))
        self.assertAlmostEqual(d, math.hypot(1, 1), places=6)


class TestSegmentsContact(unittest.TestCase):
    def test_crossing(self) -> None:
        self.assertTrue(geometry.segments_contact(
            (0, -1), (0, 1), (-1, 0), (1, 0)))

    def test_endpoint_touch(self) -> None:
        self.assertTrue(geometry.segments_contact(
            (0, 0), (1, 0), (1, 0), (1, 1), tol=0.02))

    def test_disjoint(self) -> None:
        self.assertFalse(geometry.segments_contact(
            (0, 0), (1, 0), (3, 3), (4, 3), tol=0.02))


class TestPointInPolygon(unittest.TestCase):
    SQUARE = [(0, 0), (2, 0), (2, 2), (0, 2), (0, 0)]

    def test_inside(self) -> None:
        self.assertTrue(geometry.point_in_polygon((1, 1), self.SQUARE))

    def test_outside(self) -> None:
        self.assertFalse(geometry.point_in_polygon((3, 1), self.SQUARE))

    def test_on_edge(self) -> None:
        self.assertTrue(geometry.point_in_polygon((1, 0), self.SQUARE))


class TestArcPolyline(unittest.TestCase):
    def test_quarter_arc_endpoints_and_radius(self) -> None:
        # 圆心原点，半径 1，从 (1,0) 逆时针到 (0,1)。
        pts = geometry.arc_polyline((1, 0), (0, 1), (0, 0), clockwise=False)
        self.assertAlmostEqual(pts[0][0], 1.0, places=6)
        self.assertAlmostEqual(pts[-1][1], 1.0, places=6)
        self.assertGreaterEqual(len(pts), 3)
        for x, y in pts:
            self.assertAlmostEqual(math.hypot(x, y), 1.0, places=5)

    def test_clockwise_arc(self) -> None:
        pts = geometry.arc_polyline((1, 0), (0, -1), (0, 0), clockwise=True)
        self.assertAlmostEqual(pts[-1][0], 0.0, places=6)
        self.assertAlmostEqual(pts[-1][1], -1.0, places=6)

    def test_radius_mismatch_raises(self) -> None:
        with self.assertRaises(ValueError):
            geometry.arc_polyline((1, 0), (0, 2), (0, 0), clockwise=False)


class TestAperturePolygons(unittest.TestCase):
    def test_circle(self) -> None:
        ap = Aperture(code=10, kind="C", params=(0.6,))
        polys = geometry.aperture_polygons(ap, 1.0, 2.0)
        self.assertEqual(len(polys[0]), geometry.CIRCLE_SEGMENTS)
        for x, y in polys[0]:
            self.assertAlmostEqual(math.hypot(x - 1.0, y - 2.0), 0.3, places=5)

    def test_rect(self) -> None:
        ap = Aperture(code=10, kind="R", params=(1.0, 2.0))
        poly = geometry.aperture_polygons(ap, 0, 0)[0]
        self.assertEqual(len(poly), 4)
        self.assertIn((0.5, 1.0), poly)

    def test_obround_and_polygon(self) -> None:
        ob = Aperture(code=10, kind="O", params=(1.0, 2.0))
        self.assertEqual(len(geometry.aperture_polygons(ob, 0, 0)[0]), 12)
        pg = Aperture(code=10, kind="P", params=(1.0, 6, 0.0))
        self.assertEqual(len(geometry.aperture_polygons(pg, 0, 0)[0]), 6)

    def test_macro_primitive_circle_and_line(self) -> None:
        body = "1,1,$1,$2,$3*2,1,$1,$2,$3,$4,$5,0"
        ap = Aperture(code=10, kind="MACRO", params=(0.2, 0.5, 0.5, -0.5, -0.5),
                      macro_name="Test", macro_body=body)
        polys = geometry.aperture_polygons(ap, 0, 0)
        self.assertGreaterEqual(len(polys), 2)

    def test_macro_unsupported_primitive_raises(self) -> None:
        body = "22,1,$1"
        ap = Aperture(code=10, kind="MACRO", params=(0.2,),
                      macro_name="Bad", macro_body=body)
        with self.assertRaises(UnsupportedFeature):
            geometry.aperture_polygons(ap, 0, 0)


class TestSpatialGrid(unittest.TestCase):
    def test_insert_and_query(self) -> None:
        grid = geometry.SpatialGrid(cell_size=1.0)
        grid.insert_point("a", (0.1, 0.1))
        grid.insert_point("b", (5.0, 5.0))
        near = grid.query_point((0.2, 0.2), 0.5)
        self.assertIn("a", near)
        self.assertNotIn("b", near)

    def test_segment_query(self) -> None:
        grid = geometry.SpatialGrid(cell_size=1.0)
        grid.insert_segment("s1", (0, 0), (2, 0))
        hit = grid.query_segment((1, 0.1), (1, 0.1), 0.2)
        self.assertIn("s1", hit)


if __name__ == "__main__":
    unittest.main()
