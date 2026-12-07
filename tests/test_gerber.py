"""W1 Gerber 解析自测：基线夹具 + 合成用例（标准库 unittest）。"""

import unittest
from pathlib import Path

from kernel.gerber import parse_gerber, parse_gerber_file
from kernel.model import (
    ParseError,
    POLARITY_CLEAR,
    UnsupportedFeature,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURE_GERBER = REPO_ROOT / "fixtures" / "blink" / "out" / "gerber"

_GERBER_SUFFIXES = {
    ".GTL", ".GBL", ".GKO", ".GTS", ".GBS", ".GTO", ".GBO", ".GTP", ".GDD",
}


def _parse(text: str) -> object:
    return parse_gerber(text, source_name="synthetic.GTL")


class TestBaselineParse(unittest.TestCase):
    def test_all_baseline_layers_parse(self) -> None:
        for path in sorted(FIXTURE_GERBER.iterdir()):
            if path.suffix.upper() in _GERBER_SUFFIXES:
                layer = parse_gerber_file(str(path))  # 不抛异常即通过
                self.assertGreaterEqual(len(layer.pads) + len(layer.tracks)
                                        + len(layer.regions), 0)

    def test_top_layer_counts_match_prototype(self) -> None:
        # 原型 Gerber 类：L1 pads=6 vias=2 tracks=8。
        # 解析层不区分焊盘 / 过孔闪片，D03 合计 8；tracks 8。
        top = parse_gerber_file(str(FIXTURE_GERBER / "Gerber_TopLayer.GTL"))
        self.assertEqual(len(top.pads), 8)
        self.assertEqual(len(top.tracks), 8)
        self.assertEqual(len(top.regions), 0)

    def test_bottom_layer_counts_match_prototype(self) -> None:
        # 原型：L2 pads=0 vias=2 tracks=1。
        bottom = parse_gerber_file(str(FIXTURE_GERBER / "Gerber_BottomLayer.GBL"))
        self.assertEqual(len(bottom.pads), 2)
        self.assertEqual(len(bottom.tracks), 1)

    def test_paste_mask_regions_and_pads(self) -> None:
        paste = parse_gerber_file(str(FIXTURE_GERBER / "Gerber_TopPasteMaskLayer.GTP"))
        self.assertEqual(len(paste.regions), 2)
        self.assertEqual(len(paste.pads), 4)

    def test_solder_mask_macro_pads(self) -> None:
        mask = parse_gerber_file(str(FIXTURE_GERBER / "Gerber_TopSolderMaskLayer.GTS"))
        self.assertEqual(len(mask.pads), 6)
        self.assertTrue(all(p.aperture.kind == "MACRO" for p in mask.pads))

    def test_coordinates_are_mm_with_source_trace(self) -> None:
        top = parse_gerber_file(str(FIXTURE_GERBER / "Gerber_TopLayer.GTL"))
        pad = top.pads[0]
        self.assertAlmostEqual(pad.x, 1.27, places=3)
        self.assertAlmostEqual(pad.y, 3.81, places=3)
        self.assertEqual(pad.source_file, "Gerber_TopLayer.GTL")
        self.assertIsNotNone(pad.source_line)


class TestRegion(unittest.TestCase):
    def test_g36_g37_closed_outline(self) -> None:
        text = "\n".join([
            "%FSLAX45Y45*%",
            "%MOMM*%",
            "%ADD10C,0.254*%",
            "G36*",
            "D02X0Y0*",
            "D01X100000Y0*",
            "D01X100000Y100000*",
            "D01X0Y100000*",
            "G37*",
            "M02*",
        ])
        layer = _parse(text)
        self.assertEqual(len(layer.regions), 1)
        region = layer.regions[0]
        self.assertEqual(len(region.vertices), 5)  # 首尾闭合
        self.assertEqual(region.vertices[0], region.vertices[-1])
        self.assertAlmostEqual(region.vertices[1][0], 1.0, places=3)

    def test_lpc_cutout_polarity(self) -> None:
        text = "\n".join([
            "%FSLAX45Y45*%",
            "%MOMM*%",
            "%ADD10C,0.254*%",
            "%LPC*%",
            "G36*",
            "D02X0Y0*",
            "D01X100000Y0*",
            "D01X100000Y100000*",
            "D01X0Y100000*",
            "G37*",
            "M02*",
        ])
        layer = _parse(text)
        self.assertEqual(layer.regions[0].polarity, POLARITY_CLEAR)


class TestNegativeLayer(unittest.TestCase):
    def test_file_polarity_negative_sets_negative(self) -> None:
        text = "\n".join([
            "%FSLAX45Y45*%",
            "%MOMM*%",
            "%TF.FilePolarity,Negative*%",
            "M02*",
        ])
        layer = _parse(text)
        self.assertTrue(layer.is_negative)
        self.assertEqual(layer.file_polarity, "Negative")

    def test_file_function_recorded(self) -> None:
        text = "\n".join([
            "%FSLAX45Y45*%",
            "%MOMM*%",
            "%TF.FileFunction,Copper,L1,Top*%",
            "M02*",
        ])
        layer = _parse(text)
        self.assertEqual(layer.file_function, "Copper,L1,Top")

    def test_legacy_ipneg_warns_without_raising(self) -> None:
        text = "\n".join([
            "%FSLAX45Y45*%",
            "%MOMM*%",
            "%IPNEG*%",
            "M02*",
        ])
        layer = _parse(text)  # 遗留 IPNEG 不抛异常、不中断解析
        self.assertTrue(layer.legacy_ipneg)
        self.assertFalse(layer.is_negative)  # 不假装支持负片
        self.assertEqual(len(layer.warnings), 1)
        warning = layer.warnings[0]
        self.assertEqual(warning.kind, "legacy-ipneg")
        self.assertEqual(warning.file, "synthetic.GTL")
        self.assertIsNotNone(warning.line)


class TestArc(unittest.TestCase):
    def test_g02_g03_arc_not_degraded_to_line(self) -> None:
        text = "\n".join([
            "%FSLAX45Y45*%",
            "%MOMM*%",
            "%ADD10C,0.254*%",
            "G54D10*",
            "D02X0Y0*",
            "G02X100000Y100000I100000J0D01*",
            "G03X0Y100000I0J100000D01*",
            "M02*",
        ])
        layer = _parse(text)
        self.assertEqual(len(layer.tracks), 2)
        cw, ccw = layer.tracks
        self.assertTrue(cw.is_arc)
        self.assertTrue(ccw.is_arc)
        self.assertTrue(cw.clockwise)
        self.assertFalse(ccw.clockwise)
        self.assertAlmostEqual(cw.center[0], 1.0, places=3)
        self.assertAlmostEqual(cw.center[1], 0.0, places=3)
        # 圆弧端点不重合，且不得被降级成直线段对象
        self.assertNotEqual(cw.start, cw.end)

    def test_arc_without_center_raises(self) -> None:
        text = "\n".join([
            "%FSLAX45Y45*%",
            "%MOMM*%",
            "%ADD10C,0.254*%",
            "G54D10*",
            "D02X0Y0*",
            "G02X100000Y100000D01*",
            "M02*",
        ])
        with self.assertRaises(ParseError):
            _parse(text)


class TestApertures(unittest.TestCase):
    def test_polygon_aperture_params(self) -> None:
        text = "\n".join([
            "%FSLAX45Y45*%",
            "%MOMM*%",
            "%ADD15P,0.508X6X0*%",
            "G54D15*",
            "D03X100000Y100000*",
            "M02*",
        ])
        layer = _parse(text)
        aperture = layer.pads[0].aperture
        self.assertEqual(aperture.kind, "P")
        self.assertEqual(aperture.params, (0.508, 6.0, 0.0))

    def test_unsupported_macro_primitive_raises(self) -> None:
        text = "\n".join([
            "%FSLAX45Y45*%",
            "%AMBad*22,1,0.5,0,0*%",
            "%ADD10Bad,0.5*%",
            "M02*",
        ])
        with self.assertRaises(UnsupportedFeature):
            _parse(text)

    def test_unresolved_aperture_raises(self) -> None:
        text = "\n".join([
            "%FSLAX45Y45*%",
            "%MOMM*%",
            "G54D99*",
            "D03X0Y0*",
            "M02*",
        ])
        with self.assertRaises(ParseError):
            _parse(text)


class TestUnitConversion(unittest.TestCase):
    def test_inch_coordinates_converted_to_mm(self) -> None:
        text = "\n".join([
            "%FSLAX45Y45*%",
            "%MOIN*%",
            "%ADD10C,0.02*%",
            "G54D10*",
            "D03X100000Y100000*",
            "M02*",
        ])
        layer = _parse(text)
        pad = layer.pads[0]
        self.assertAlmostEqual(pad.x, 25.4, places=3)
        self.assertAlmostEqual(pad.y, 25.4, places=3)



class TestMacroDefinitions(unittest.TestCase):
    def test_multiline_roundrect_with_expressions_parses(self) -> None:
        # KiCad 导出的多行 %AM 宏：注释行(0) + primitive 4/1/20，参数含
        # ``$1+$1``、``$4-$8`` 等表达式；整块必须整体解析，不得丢层。
        text = "\n".join([
            "%FSLAX46Y46*%",
            "%MOMM*%",
            "%AMRoundRect*",
            "0 comment line*",
            "4,1,4,$2,$3,$4,$5,$6,$7,$8,$9,$2,$3,0*",
            "1,1,$1+$1,$2,$3*",
            "20,1,$1+$1,$2,$3,$4,$5,0*%",
            "%ADD10RoundRect,0.1X1X2X3X4*%",
            "G54D10*",
            "D03X100000Y100000*",
            "M02*",
        ])
        layer = _parse(text)
        self.assertEqual(len(layer.pads), 1)
        self.assertEqual(layer.pads[0].aperture.kind, "MACRO")

    def test_single_line_macro_regression(self) -> None:
        # 单行宏行为不变：参数表达式（$n、加减）照常解析成 flash。
        text = "\n".join([
            "%FSLAX46Y46*%",
            "%MOMM*%",
            "%AMRR*1,1,$1,$2,$3*20,1,$1,$2,$3,$4,$5,0*%",
            "%ADD10RR,0.1X1X2X3*%",
            "G54D10*",
            "D03X100000Y100000*",
            "M02*",
        ])
        layer = _parse(text)
        self.assertEqual(len(layer.pads), 1)
        self.assertEqual(layer.pads[0].aperture.kind, "MACRO")

    def test_non_evaluable_expression_raises(self) -> None:
        # 子集外构造（函数调用 ABS(...)）显式抛 UnsupportedFeature，
        # 不静默跳过或丢层。
        text = "\n".join([
            "%FSLAX46Y46*%",
            "%MOMM*%",
            "%AMBad*1,1,ABS($1),$2,$3*%",
            "%ADD10Bad,0.5*%",
            "M02*",
        ])
        with self.assertRaises(UnsupportedFeature):
            _parse(text)


if __name__ == "__main__":
    unittest.main()
