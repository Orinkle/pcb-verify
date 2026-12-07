"""W1 Excellon 钻孔解析自测：基线夹具 + 合成用例（标准库 unittest）。"""

import unittest
from pathlib import Path

from kernel.drill import parse_drill, parse_drill_file
from kernel.model import ParseError, UnsupportedFeature

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURE_GERBER = REPO_ROOT / "fixtures" / "blink" / "out" / "gerber"


class TestBaselineDrill(unittest.TestCase):
    def test_pth_drill_hits(self) -> None:
        drill = parse_drill_file(str(FIXTURE_GERBER / "Drill_PTH_Through.DRL"))
        self.assertEqual(len(drill.hits), 2)
        self.assertEqual(drill.unit, "MM")
        self.assertAlmostEqual(drill.tools["T01"], 0.3048, places=4)
        first, second = drill.hits
        self.assertAlmostEqual(first.x, 3.81, places=3)
        self.assertAlmostEqual(first.y, 2.032, places=3)
        self.assertAlmostEqual(second.x, 8.10006, places=4)
        self.assertEqual(first.diameter, drill.tools["T01"])
        self.assertEqual(first.source_file, "Drill_PTH_Through.DRL")

    def test_via_drill_hits(self) -> None:
        drill = parse_drill_file(
            str(FIXTURE_GERBER / "Drill_PTH_Through_Via.DRL"))
        self.assertEqual(len(drill.hits), 2)


class TestSyntheticDrill(unittest.TestCase):
    def test_repeated_coordinates_kept(self) -> None:
        text = "\n".join([
            "M48",
            "METRIC,LZ,0000.00000",
            "T01C0.30480",
            "%",
            "T01",
            "X1.0Y2.0",
            "X1.0Y2.0",
            "M30",
        ])
        drill = parse_drill(text, source_name="syn.DRL")
        self.assertEqual(len(drill.hits), 2)  # 重复坐标不去重
        self.assertAlmostEqual(drill.hits[0].x, 1.0, places=4)
        self.assertAlmostEqual(drill.hits[0].y, 2.0, places=4)

    def test_inch_converted_to_mm(self) -> None:
        text = "\n".join([
            "M48",
            "INCH,TZ,00.000",
            "T01C0.1",
            "%",
            "T01",
            "X0.1Y0.2",
            "M30",
        ])
        drill = parse_drill(text, source_name="syn.DRL")
        self.assertEqual(drill.unit, "IN")
        self.assertAlmostEqual(drill.tools["T01"], 2.54, places=4)
        hit = drill.hits[0]
        self.assertAlmostEqual(hit.x, 2.54, places=4)
        self.assertAlmostEqual(hit.y, 5.08, places=4)

    def test_straight_g85_slot_parsed(self) -> None:
        text = "\n".join([
            "M48",
            "METRIC",
            "T01C0.3",
            "%",
            "T01",
            "X1.0Y0.0G85X2.0Y0.0",
            "M30",
        ])
        drill = parse_drill(text, source_name="syn.DRL")
        self.assertEqual(len(drill.slots), 1)
        self.assertEqual(len(drill.hits), 0)
        slot = drill.slots[0]
        self.assertAlmostEqual(slot.start[0], 1.0, places=4)
        self.assertAlmostEqual(slot.start[1], 0.0, places=4)
        self.assertAlmostEqual(slot.end[0], 2.0, places=4)
        self.assertAlmostEqual(slot.end[1], 0.0, places=4)
        self.assertAlmostEqual(slot.diameter, 0.3, places=4)
        self.assertEqual(slot.source_line, 6)

    def test_arc_g85_slot_unsupported(self) -> None:
        text = "\n".join([
            "M48",
            "METRIC",
            "T01C0.3",
            "%",
            "T01",
            "X1.0Y0.0G85G02X2.0Y0.0",
            "M30",
        ])
        with self.assertRaises(UnsupportedFeature) as ctx:
            parse_drill(text, source_name="syn.DRL")
        self.assertEqual(ctx.exception.feature, "slot-drill-arc")

    def test_malformed_g85_without_endpoint_raises_parse_error(self) -> None:
        text = "\n".join([
            "M48",
            "METRIC",
            "T01C0.3",
            "%",
            "T01",
            "G85X1.0Y0",
            "M30",
        ])
        with self.assertRaises(ParseError):
            parse_drill(text, source_name="syn.DRL")

    def test_hit_without_tool_definition_raises(self) -> None:
        text = "\n".join([
            "M48",
            "METRIC",
            "%",
            "T01",
            "X1.0Y2.0",
            "M30",
        ])
        with self.assertRaises(ParseError):
            parse_drill(text, source_name="syn.DRL")


    def test_npth_header_marks_hits_non_plated(self) -> None:
        text = "\n".join([
            ";TYPE=NON_PLATED",
            "M48", "METRIC", "T01C0.70002", "%", "T01",
            "X45.37012Y-44.08487",
            "M30",
        ])
        drill = parse_drill(text, source_name="Drill_NPTH_Through.DRL")
        self.assertFalse(drill.plated)
        self.assertEqual(len(drill.hits), 1)
        self.assertFalse(drill.hits[0].plated)

    def test_plated_hits_default_true(self) -> None:
        text = "\n".join([
            "M48", "METRIC", "T01C0.3", "%", "T01",
            "X1.0Y2.0",
            "M30",
        ])
        drill = parse_drill(text, source_name="syn.DRL")
        self.assertTrue(drill.plated)
        self.assertTrue(drill.hits[0].plated)


if __name__ == "__main__":
    unittest.main()
