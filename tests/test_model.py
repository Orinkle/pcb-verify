"""W1 数据模型不变量与异常类型自测（标准库 unittest）。"""

import unittest

from kernel.model import (
    Aperture,
    BuildResult,
    Pad,
    ParseError,
    POLARITY_CLEAR,
    POLARITY_DARK,
    Region,
    Track,
    UnsupportedFeature,
    Via,
)


class TestAperture(unittest.TestCase):
    def test_circle_diameter(self) -> None:
        circle = Aperture(13, "C", (0.6604,))
        self.assertEqual(circle.diameter, 0.6604)

    def test_non_circle_diameter_is_none(self) -> None:
        rect = Aperture(10, "R", (1.524, 1.524))
        self.assertIsNone(rect.diameter)


class TestTrackInvariants(unittest.TestCase):
    def test_width_must_be_positive(self) -> None:
        with self.assertRaises(ValueError):
            Track(start=(0.0, 0.0), end=(1.0, 0.0), width=0.0, layer="Top")
        with self.assertRaises(ValueError):
            Track(start=(0.0, 0.0), end=(1.0, 0.0), width=-0.1, layer="Top")

    def test_arc_needs_center_and_clockwise(self) -> None:
        with self.assertRaises(ValueError):
            Track(start=(0.0, 0.0), end=(1.0, 1.0), width=0.2,
                  layer="Top", is_arc=True)

    def test_line_must_not_carry_arc_fields(self) -> None:
        with self.assertRaises(ValueError):
            Track(start=(0.0, 0.0), end=(1.0, 1.0), width=0.2,
                  layer="Top", center=(0.0, 0.0), clockwise=True)

    def test_polarity_validation(self) -> None:
        with self.assertRaises(ValueError):
            Pad(x=0.0, y=0.0, aperture=Aperture(1, "C", (0.5,)),
                layer="Top", polarity="Bogus")


class TestRegionInvariant(unittest.TestCase):
    def test_needs_at_least_three_vertices(self) -> None:
        with self.assertRaises(ValueError):
            Region(vertices=[(0.0, 0.0), (1.0, 0.0)])

    def test_valid_region(self) -> None:
        region = Region(
            vertices=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 0.0)],
            polarity=POLARITY_CLEAR,
        )
        self.assertEqual(region.polarity, POLARITY_CLEAR)


class TestViaInvariant(unittest.TestCase):
    def test_diameter_must_be_positive(self) -> None:
        with self.assertRaises(ValueError):
            Via(x=0.0, y=0.0, diameter=0.0)


class TestPadDefaults(unittest.TestCase):
    def test_defaults(self) -> None:
        pad = Pad(x=1.0, y=2.0, aperture=Aperture(1, "C", (0.5,)),
                   layer="TopLayer")
        self.assertEqual(pad.polarity, POLARITY_DARK)
        self.assertIsNone(pad.designator)
        self.assertIsNone(pad.pin)


class TestBuildResultDefaults(unittest.TestCase):
    def test_empty(self) -> None:
        result = BuildResult()
        self.assertEqual(result.groups, [])
        self.assertEqual(result.pad_assignment, {})
        self.assertEqual(result.stats, {})


class TestExceptions(unittest.TestCase):
    def test_parse_error_carries_location(self) -> None:
        err = ParseError("boom", file="a.GTL", line=12)
        self.assertEqual(err.file, "a.GTL")
        self.assertEqual(err.line, 12)
        self.assertIn("a.GTL:12", str(err))

    def test_unsupported_feature_carries_detail(self) -> None:
        err = UnsupportedFeature("slot-drill", file="a.DRL", line=3,
                                  detail="G85")
        self.assertEqual(err.feature, "slot-drill")
        self.assertEqual(err.detail, "G85")
        self.assertIn("slot-drill", str(err))


if __name__ == "__main__":
    unittest.main()
