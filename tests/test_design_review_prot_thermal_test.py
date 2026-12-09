"""PROT-01 / THM-01 / TEST-01 handler 单测（纯标准库 + 仓库内核，无网络）。

口径：
- 直接构造 :class:`ReviewContext` 调 handler，逐条规则覆盖正例 / 负例 / unknown。
- 缺 BOM / 叠层 / 角色不可确认时必须记 unknown，不得按位号前缀硬判。
- TEST-01 只产 advisory，不阻塞；候选数=0 时 evidence 须写明判据与漏检风险。
"""

from __future__ import annotations

import csv
import io
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional

from design_review import engine
from design_review import checks_prot_thermal_test as m
from kernel.model import Aperture, Layer, Pad, Via


# ---------------------------------------------------------------------------
# 合成上下文构造
# ---------------------------------------------------------------------------


class _Package:
    """最小包替身：只暴露 handler 读取的 layers / drills。"""

    def __init__(self, layers: Dict[str, Layer], drills: List[Via]) -> None:
        self.layers = layers
        self.drills = drills


def _make_ctx(*, pin_net: Dict[str, str],
              placement: Optional[List[Dict[str, Any]]] = None,
              layers: Optional[Dict[str, Layer]] = None,
              drills: Optional[List[Via]] = None,
              mask_layers: Optional[List[Layer]] = None,
              inputs: Optional[Dict[str, bool]] = None,
              package_dir: str = "") -> engine.ReviewContext:
    return engine.ReviewContext(
        package=_Package(layers or {}, drills or []),
        profile={"vendor": "test", "version": "t", "capabilities": {}},
        rules=[],
        inputs=inputs or {},
        netlist=({}, pin_net),
        placement=placement or [],
        package_dir=package_dir,
        outline_layers=[],
        mask_layers=mask_layers or [],
    )


def _rule(rule_id: str) -> Dict[str, Any]:
    return next(r for r in engine.load_rules() if r["id"] == rule_id)


def _pad(x: float, y: float, kind: str = "C",
         params: tuple = (1.5,), layer: str = "TopLayer",
         designator: Optional[str] = None) -> Pad:
    ap = Aperture(code=10, kind=kind, params=params)
    return Pad(x=x, y=y, aperture=ap, layer=layer, designator=designator)


def _layer(name: str, pads: List[Pad]) -> Layer:
    return Layer(name=name, pads=pads)


def _write_bom(tmp: Path, rows: List[List[str]],
               header: tuple = ("Designator", "Comment", "Value")) -> None:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header)
    writer.writerows(rows)
    (tmp / "bom.csv").write_text(buf.getvalue(), encoding="utf-8")


# ---------------------------------------------------------------------------
# PROT-01 外部连接器 ESD/TVS 保护
# ---------------------------------------------------------------------------


class TestProt01(unittest.TestCase):

    def _pin_net(self) -> Dict[str, str]:
        return {"J1.1": "USB_DP", "J1.2": "USB_DM",
                "D1.1": "USB_DP", "D1.2": "USB_DM"}

    def test_positive_protection_near_connector_no_finding(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        try:
            _write_bom(Path(tmp.name), [
                ["D1", "ESD保护管 USBLC6", "USBLC6-2"],
                ["J1", "TYPE-C", ""],
            ])
            placement = [
                {"refdes": "J1", "x_mm": 0.0, "y_mm": 0.0, "layer": "T"},
                {"refdes": "D1", "x_mm": 2.0, "y_mm": 0.0, "layer": "T"},
            ]
            ctx = _make_ctx(
                pin_net=self._pin_net(), placement=placement,
                inputs={"has_netlist": True, "has_placement": True, "has_bom": True},
                package_dir=tmp.name,
            )
            findings = m.check_esd_protection(ctx, _rule("PROT-01"))
            self.assertEqual(findings, [])
            self.assertEqual(ctx.unknowns, [])
        finally:
            tmp.cleanup()

    def test_negative_connector_without_protection_finding(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        try:
            _write_bom(Path(tmp.name), [["J1", "TYPE-C", ""]])
            pin_net = {"J1.1": "USB_DP", "J1.2": "USB_DM"}
            placement = [{"refdes": "J1", "x_mm": 0.0, "y_mm": 0.0, "layer": "T"}]
            ctx = _make_ctx(
                pin_net=pin_net, placement=placement,
                inputs={"has_netlist": True, "has_placement": True, "has_bom": True},
                package_dir=tmp.name,
            )
            findings = m.check_esd_protection(ctx, _rule("PROT-01"))
            self.assertEqual(len(findings), 2)
            nets = {f["evidence"]["net"] for f in findings}
            self.assertEqual(nets, {"USB_DP", "USB_DM"})
            for f in findings:
                self.assertEqual(f["rule_id"], "PROT-01")
                self.assertEqual(f["severity"], "important")
                self.assertEqual(f["evidence"]["value"], "missing")
        finally:
            tmp.cleanup()

    def test_negative_protection_too_far_finding(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        try:
            _write_bom(Path(tmp.name), [
                ["D1", "TVS diode SMAJ", "SMAJ15"],
                ["J1", "TYPE-C", ""],
            ])
            pin_net = {"J1.1": "USB_DP", "D1.1": "USB_DP", "D1.2": "GND"}
            placement = [
                {"refdes": "J1", "x_mm": 0.0, "y_mm": 0.0, "layer": "T"},
                {"refdes": "D1", "x_mm": 25.0, "y_mm": 0.0, "layer": "T"},
            ]
            ctx = _make_ctx(
                pin_net=pin_net, placement=placement,
                inputs={"has_netlist": True, "has_placement": True, "has_bom": True},
                package_dir=tmp.name,
            )
            findings = m.check_esd_protection(ctx, _rule("PROT-01"))
            self.assertEqual(len(findings), 1)
            f = findings[0]
            self.assertEqual(f["evidence"]["metric"], "protection_distance_mm")
            self.assertGreater(f["evidence"]["value"], m.PROT_REF_DISTANCE_MM)
        finally:
            tmp.cleanup()

    def test_unknown_without_bom_role_unconfirmed(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        try:
            placement = [
                {"refdes": "J1", "x_mm": 0.0, "y_mm": 0.0, "layer": "T"},
                {"refdes": "D1", "x_mm": 2.0, "y_mm": 0.0, "layer": "T"},
            ]
            ctx = _make_ctx(
                pin_net=self._pin_net(), placement=placement,
                inputs={"has_netlist": True, "has_placement": True, "has_bom": False},
                package_dir=tmp.name,
            )
            findings = m.check_esd_protection(ctx, _rule("PROT-01"))
            self.assertEqual(findings, [])
            self.assertEqual(len(ctx.unknowns), 1)
            self.assertIn("BOM", ctx.unknowns[0][1])
            self.assertIn("不得按位号前缀硬判", ctx.unknowns[0][1])
        finally:
            tmp.cleanup()

    def test_unknown_without_netlist(self) -> None:
        ctx = _make_ctx(
            pin_net={},
            inputs={"has_netlist": False, "has_placement": True, "has_bom": False},
        )
        findings = m.check_esd_protection(ctx, _rule("PROT-01"))
        self.assertEqual(findings, [])
        self.assertEqual(len(ctx.unknowns), 1)
        self.assertIn("netlist", ctx.unknowns[0][1])


# ---------------------------------------------------------------------------
# THM-01 非 LDO 功率器件散热过孔 / 铜面积
# ---------------------------------------------------------------------------


class TestThm01(unittest.TestCase):

    def _bom_rows(self) -> List[List[str]]:
        return [
            ["Q1", "N-MOSFET SI2302", "SI2302"],
            ["U4", "LDO 稳压器 ME6211", "ME6211"],
        ]

    def test_positive_power_device_adequate_vias_copper(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        try:
            _write_bom(Path(tmp.name), self._bom_rows())
            placement = [
                {"refdes": "Q1", "x_mm": 10.0, "y_mm": 10.0, "layer": "T"},
                {"refdes": "U4", "x_mm": 20.0, "y_mm": 20.0, "layer": "T"},
            ]
            pin_net = {"Q1.1": "PWR_SW", "U4.1": "VIN", "U4.2": "VOUT"}
            pads = [_pad(10.0, 10.0, "C", (3.0,))]
            drills = [Via(x=10.0, y=10.0, diameter=0.4),
                     Via(x=10.4, y=10.0, diameter=0.4)]
            layers = {"TopLayer": _layer("TopLayer", pads)}
            ctx = _make_ctx(
                pin_net=pin_net, placement=placement, layers=layers, drills=drills,
                inputs={"has_copper": True, "has_placement": True,
                        "has_bom": True, "has_stackup": True},
                package_dir=tmp.name,
            )
            findings = m.check_thermal_vias(ctx, _rule("THM-01"))
            self.assertEqual(findings, [])
            # LDO 边界：U4 跳过并留痕「归 PWR-02」。
            self.assertTrue(any("归 PWR-02" in n for n in ctx.notes))
            self.assertTrue(any("U4" in n for n in ctx.notes))
        finally:
            tmp.cleanup()

    def test_negative_power_device_no_vias_small_copper(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        try:
            _write_bom(Path(tmp.name), [["Q1", "N-MOSFET", "SI2302"]])
            placement = [{"refdes": "Q1", "x_mm": 10.0, "y_mm": 10.0, "layer": "T"}]
            pin_net = {"Q1.1": "PWR_SW"}
            pads = [_pad(10.0, 10.0, "C", (1.0,))]
            layers = {"TopLayer": _layer("TopLayer", pads)}
            ctx = _make_ctx(
                pin_net=pin_net, placement=placement, layers=layers, drills=[],
                inputs={"has_copper": True, "has_placement": True,
                        "has_bom": True, "has_stackup": True},
                package_dir=tmp.name,
            )
            findings = m.check_thermal_vias(ctx, _rule("THM-01"))
            self.assertEqual(len(findings), 1)
            f = findings[0]
            self.assertEqual(f["rule_id"], "THM-01")
            self.assertEqual(f["severity"], "important")
            self.assertEqual(f["evidence"]["vias"], 0)
            self.assertLess(f["evidence"]["copper_area_mm2"],
                            m.THM_MIN_COPPER_AREA_MM2)
        finally:
            tmp.cleanup()

    def test_unknown_without_bom_stackup(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        try:
            placement = [{"refdes": "Q1", "x_mm": 10.0, "y_mm": 10.0, "layer": "T"}]
            pin_net = {"Q1.1": "PWR_SW"}
            pads = [_pad(10.0, 10.0, "C", (3.0,))]
            layers = {"TopLayer": _layer("TopLayer", pads)}
            ctx = _make_ctx(
                pin_net=pin_net, placement=placement, layers=layers, drills=[],
                inputs={"has_copper": True, "has_placement": True,
                        "has_bom": False, "has_stackup": False},
                package_dir=tmp.name,
            )
            findings = m.check_thermal_vias(ctx, _rule("THM-01"))
            self.assertEqual(findings, [])
            self.assertEqual(len(ctx.unknowns), 1)
            self.assertIn("BOM", ctx.unknowns[0][1])
            self.assertIn("叠层", ctx.unknowns[0][1])
        finally:
            tmp.cleanup()

    def test_unknown_without_copper(self) -> None:
        ctx = _make_ctx(
            pin_net={},
            inputs={"has_copper": False, "has_placement": True},
        )
        findings = m.check_thermal_vias(ctx, _rule("THM-01"))
        self.assertEqual(findings, [])
        self.assertEqual(len(ctx.unknowns), 1)
        self.assertIn("gerber_copper", ctx.unknowns[0][1])


# ---------------------------------------------------------------------------
# TEST-01 fiducial / 测试点候选
# ---------------------------------------------------------------------------


class TestTest01(unittest.TestCase):

    def test_positive_fiducial_and_testpoint_no_finding(self) -> None:
        fid = _pad(5.0, 5.0, "C", (1.5,))
        tp = _pad(15.0, 5.0, "R", (1.0, 0.5))
        layers = {"TopLayer": _layer("TopLayer", [fid, tp])}
        mask = [_layer("TopMask", [_pad(5.0, 5.0), _pad(15.0, 5.0)])]
        ctx = _make_ctx(
            pin_net={}, layers=layers, mask_layers=mask,
            inputs={"has_copper": True, "has_mask": True,
                    "has_placement": True, "has_bom": True},
        )
        findings = m.check_fiducial_testpoints(ctx, _rule("TEST-01"))
        self.assertEqual(findings, [])
        self.assertEqual(ctx.unknowns, [])

    def test_negative_no_candidates_advisory_findings(self) -> None:
        # 铜盘无开窗；阻焊层为空 -> 两类候选均为 0。
        layers = {"TopLayer": _layer("TopLayer", [_pad(5.0, 5.0, "C", (1.5,))])}
        ctx = _make_ctx(
            pin_net={}, layers=layers, mask_layers=[],
            inputs={"has_copper": True, "has_mask": True},
        )
        findings = m.check_fiducial_testpoints(ctx, _rule("TEST-01"))
        self.assertEqual(len(findings), 2)
        kinds = {f["evidence"]["candidate_kind"] for f in findings}
        self.assertEqual(kinds, {"fiducial", "testpoint"})
        for f in findings:
            self.assertEqual(f["severity"], "advisory")
            self.assertEqual(f["evidence"]["candidate_count"], 0)
            self.assertIn("判据", f["evidence"]["criteria"])
            self.assertIn("漏检", f["evidence"]["miss_risk"])
            self.assertLessEqual(f["confidence"], 0.6)

    def test_unknown_without_copper(self) -> None:
        ctx = _make_ctx(
            pin_net={},
            inputs={"has_copper": False, "has_mask": True},
        )
        findings = m.check_fiducial_testpoints(ctx, _rule("TEST-01"))
        self.assertEqual(findings, [])
        self.assertEqual(len(ctx.unknowns), 1)
        self.assertIn("gerber_copper", ctx.unknowns[0][1])

    def test_unknown_without_mask(self) -> None:
        layers = {"TopLayer": _layer("TopLayer", [_pad(5.0, 5.0, "C", (1.5,))])}
        ctx = _make_ctx(
            pin_net={}, layers=layers, mask_layers=[],
            inputs={"has_copper": True, "has_mask": False},
        )
        findings = m.check_fiducial_testpoints(ctx, _rule("TEST-01"))
        self.assertEqual(findings, [])
        self.assertEqual(len(ctx.unknowns), 1)
        self.assertIn("gerber_mask", ctx.unknowns[0][1])


if __name__ == "__main__":
    unittest.main()
