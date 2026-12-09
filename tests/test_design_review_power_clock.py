"""PWR-01/02/03、CLK-01 handler 单测（纯标准库 + 仓库内核，无网络、无第三方包）。

口径：
- 直接以轻量 mock ctx 调 handler，覆盖正例 / 负例 / 缺数据 unknown 三类子集；
- 另用合成最小网表 + 坐标包走引擎入口，验证注册与门控语义；
- 命中客观违规才断言 finding；缺输入 / 角色不可判定必须记 unknown 且 reason 具体。
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Tuple

from design_review import engine
from design_review.checks_power_clock import (
    HANDLERS,
    check_crystal_distance,
    check_decoupling_presence,
    check_ldo_cap_distance,
    check_ldo_thermal,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# mock ctx 与构造辅助
# ---------------------------------------------------------------------------


def _rule(rule_id: str, check: str) -> Dict[str, Any]:
    return {
        "id": rule_id,
        "category": "power" if rule_id.startswith("PWR") else "clock",
        "default_severity": "important",
        "blocking_allowed": False,
        "required_inputs": ["netlist", "placement"],
        "check": check,
        "evidence": "测试规则",
        "sources": ["ti_ldo"],
    }


class _Ctx:
    """最小 ReviewContext 替身：只暴露 handler 实际消费的字段。"""

    def __init__(self, nets: Dict[str, List[str]], pin_net: Dict[str, str],
                 placement: List[Dict[str, Any]], inputs: Dict[str, bool] | None = None,
                 package_dir: str = "") -> None:
        self.inputs = inputs or {
            "has_netlist": True, "has_placement": True,
            "has_bom": False, "has_stackup": False, "has_copper": True,
        }
        self.netlist = (nets, pin_net)
        self.placement = placement
        self.package_dir = package_dir
        self.capabilities: Dict[str, Any] = {}
        self.unknowns: List[Tuple[str, str]] = []
        self.notes: List[str] = []

    def record_unknown(self, rule: Dict[str, Any], reason: str) -> None:
        self.unknowns.append((rule["id"], reason))

    def add_note(self, note: str) -> None:
        self.notes.append(note)


def _build(entries: Dict[str, List[str]]) -> Tuple[Dict[str, List[str]], Dict[str, str]]:
    nets: Dict[str, List[str]] = {}
    pin_net: Dict[str, str] = {}
    for net, pins in entries.items():
        nets[net] = list(pins)
        for p in pins:
            pin_net[p] = net
    return nets, pin_net


def _plac(*rows: Tuple[str, float, float]) -> List[Dict[str, Any]]:
    return [{"refdes": r, "x_mm": x, "y_mm": y, "layer": "T"} for r, x, y in rows]


def _find(findings: List[Dict[str, Any]], rule_id: str) -> List[Dict[str, Any]]:
    return [f for f in findings if f["rule_id"] == rule_id]


# ---------------------------------------------------------------------------
# PWR-03 电源引脚缺少就近去耦
# ---------------------------------------------------------------------------


class TestPwr03Decoupling(unittest.TestCase):

    RULE = _rule("PWR-03", "decoupling_presence")

    def test_positive_close_cap_no_finding(self) -> None:
        nets, pin_net = _build({
            "3V3": ["U1.1", "C1.1"],
            "GND": ["U1.2", "C1.2"],
        })
        ctx = _Ctx(nets, pin_net, _plac(("U1", 0.0, 0.0), ("C1", 0.8, 0.0)))
        findings = check_decoupling_presence(ctx, self.RULE)
        self.assertEqual(findings, [])
        self.assertEqual(ctx.unknowns, [])

    def test_negative_far_cap_finding(self) -> None:
        nets, pin_net = _build({
            "3V3": ["U1.1", "C1.1"],
            "GND": ["U1.2", "C1.2"],
        })
        ctx = _Ctx(nets, pin_net, _plac(("U1", 0.0, 0.0), ("C1", 8.0, 0.0)))
        findings = _find(check_decoupling_presence(ctx, self.RULE), "PWR-03")
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["severity"], "important")
        self.assertAlmostEqual(findings[0]["evidence"]["value"], 8.0, places=3)
        self.assertIn("threshold_source", findings[0]["evidence"])
        self.assertTrue(findings[0]["evidence"]["coordinates_mm"])

    def test_negative_no_capacitor_finding(self) -> None:
        nets, pin_net = _build({
            "3V3": ["U1.1"],
            "GND": ["U1.2"],
        })
        ctx = _Ctx(nets, pin_net, _plac(("U1", 0.0, 0.0)))
        findings = _find(check_decoupling_presence(ctx, self.RULE), "PWR-03")
        self.assertEqual(len(findings), 1)
        self.assertIsNone(findings[0]["evidence"]["value"])
        self.assertEqual(findings[0]["evidence"]["caps"], [])

    def test_unknown_without_netlist(self) -> None:
        nets, pin_net = _build({"3V3": ["U1.1"]})
        inputs = {"has_netlist": False, "has_placement": True}
        ctx = _Ctx(nets, pin_net, _plac(("U1", 0.0, 0.0)), inputs=inputs)
        findings = check_decoupling_presence(ctx, self.RULE)
        self.assertEqual(findings, [])
        self.assertEqual(len(ctx.unknowns), 1)
        self.assertIn("netlist", ctx.unknowns[0][1])


# ---------------------------------------------------------------------------
# PWR-01 LDO CIN/COUT 距离
# ---------------------------------------------------------------------------


class TestPwr01LdoCap(unittest.TestCase):

    RULE = _rule("PWR-01", "ldo_cap_distance")

    def _ldo_entries(self, cin_cap: str | None, cout_cap: str | None) -> Tuple[dict, dict]:
        entries: Dict[str, List[str]] = {
            "5V": ["U1.1"],
            "3V3": ["U1.2"],
            "GND": ["U1.3"],
        }
        if cin_cap:
            entries["5V"] += [f"{cin_cap}.1"]
            entries["GND"] += [f"{cin_cap}.2"]
        if cout_cap:
            entries["3V3"] += [f"{cout_cap}.1"]
            entries["GND"] += [f"{cout_cap}.2"]
        return _build(entries)

    def test_positive_caps_close_no_finding(self) -> None:
        nets, pin_net = self._ldo_entries("C1", "C2")
        ctx = _Ctx(nets, pin_net, _plac(
            ("U1", 0.0, 0.0), ("C1", 1.0, 0.0), ("C2", 1.5, 0.5)))
        findings = check_ldo_cap_distance(ctx, self.RULE)
        self.assertEqual(findings, [])
        self.assertEqual(ctx.unknowns, [])

    def test_negative_missing_cout_finding(self) -> None:
        nets, pin_net = self._ldo_entries("C1", None)
        ctx = _Ctx(nets, pin_net, _plac(("U1", 0.0, 0.0), ("C1", 1.0, 0.0)))
        findings = _find(check_ldo_cap_distance(ctx, self.RULE), "PWR-01")
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["evidence"]["slot"], "COUT")
        self.assertIsNone(findings[0]["evidence"]["value"])

    def test_negative_cin_cap_far_finding(self) -> None:
        nets, pin_net = self._ldo_entries("C1", "C2")
        ctx = _Ctx(nets, pin_net, _plac(
            ("U1", 0.0, 0.0), ("C1", 8.0, 0.0), ("C2", 1.5, 0.5)))
        findings = _find(check_ldo_cap_distance(ctx, self.RULE), "PWR-01")
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["evidence"]["slot"], "CIN")
        self.assertAlmostEqual(findings[0]["evidence"]["value"], 8.0, places=3)

    def test_unknown_role_unrecognized_without_bom(self) -> None:
        # 无 BOM：U1 只挂单一 3V3 网络，拓扑不构成 LDO -> unknown，不猜型号。
        nets, pin_net = _build({"3V3": ["U1.1"], "GND": ["U1.2"]})
        ctx = _Ctx(nets, pin_net, _plac(("U1", 0.0, 0.0)))
        findings = check_ldo_cap_distance(ctx, self.RULE)
        self.assertEqual(findings, [])
        self.assertEqual(len(ctx.unknowns), 1)
        self.assertIn("角色不可判定", ctx.unknowns[0][1])


# ---------------------------------------------------------------------------
# PWR-02 LDO 散热
# ---------------------------------------------------------------------------


class TestPwr02Thermal(unittest.TestCase):

    RULE = _rule("PWR-02", "ldo_thermal")

    def test_unknown_missing_bom_stackup(self) -> None:
        nets, pin_net = _build({"5V": ["U1.1"], "GND": ["U1.2"]})
        ctx = _Ctx(nets, pin_net, _plac(("U1", 0.0, 0.0)))
        findings = check_ldo_thermal(ctx, self.RULE)
        self.assertEqual(findings, [])
        self.assertEqual(len(ctx.unknowns), 1)
        reason = ctx.unknowns[0][1]
        self.assertIn("bom", reason)
        self.assertIn("stackup", reason)
        self.assertIn("超限", reason)

    def test_unknown_without_stackup_input(self) -> None:
        nets, pin_net = _build({"5V": ["U1.1"], "GND": ["U1.2"]})
        inputs = {"has_bom": True, "has_stackup": False}
        ctx = _Ctx(nets, pin_net, _plac(("U1", 0.0, 0.0)), inputs=inputs)
        check_ldo_thermal(ctx, self.RULE)
        self.assertEqual(len(ctx.unknowns), 1)
        self.assertIn("stackup", ctx.unknowns[0][1])


# ---------------------------------------------------------------------------
# CLK-01 晶振距离与对称性
# ---------------------------------------------------------------------------


class TestClk01Crystal(unittest.TestCase):

    RULE = _rule("CLK-01", "crystal_distance")

    def _crystal_entries(self, ic_in: str, ic_out: str) -> Tuple[dict, dict]:
        return _build({
            "OSC_IN": ["Y1.1", f"{ic_in}.5"],
            "OSC_OUT": ["Y1.3", f"{ic_out}.6"],
            "GND": ["Y1.2", "Y1.4"],
        })

    def test_positive_close_symmetric_no_finding(self) -> None:
        nets, pin_net = self._crystal_entries("U1", "U1")
        ctx = _Ctx(nets, pin_net, _plac(("Y1", 2.0, 0.0), ("U1", 0.0, 0.0)))
        findings = check_crystal_distance(ctx, self.RULE)
        self.assertEqual(findings, [])
        self.assertEqual(ctx.unknowns, [])

    def test_negative_crystal_far_finding(self) -> None:
        nets, pin_net = self._crystal_entries("U1", "U1")
        ctx = _Ctx(nets, pin_net, _plac(("Y1", 12.0, 0.0), ("U1", 0.0, 0.0)))
        findings = _find(check_crystal_distance(ctx, self.RULE), "CLK-01")
        self.assertEqual(len(findings), 1)
        self.assertAlmostEqual(findings[0]["evidence"]["value"], 12.0, places=3)
        self.assertIn("threshold_source", findings[0]["evidence"])

    def test_negative_asymmetry_finding(self) -> None:
        # 两腿对端分属两个 IC，中心距离 2.0 / 6.0 mm，长度差超经验容差。
        nets, pin_net = self._crystal_entries("U1", "U2")
        ctx = _Ctx(nets, pin_net, _plac(
            ("Y1", 2.0, 0.0), ("U1", 0.0, 0.0), ("U2", 8.0, 0.0)))
        findings = _find(check_crystal_distance(ctx, self.RULE), "CLK-01")
        asym = [f for f in findings if f["evidence"]["metric"] == "crystal_asymmetry_mm"]
        self.assertEqual(len(asym), 1)
        self.assertAlmostEqual(asym[0]["evidence"]["value"], 4.0, places=3)

    def test_note_no_crystal_candidate(self) -> None:
        # 板上无晶振候选：规则不适用，记 note 留痕，不记 unknown。
        nets, pin_net = _build({"3V3": ["U1.1"], "GND": ["U1.2"]})
        ctx = _Ctx(nets, pin_net, _plac(("U1", 0.0, 0.0)))
        findings = check_crystal_distance(ctx, self.RULE)
        self.assertEqual(findings, [])
        self.assertEqual(ctx.unknowns, [])
        self.assertTrue(ctx.notes)

    def test_unknown_without_netlist(self) -> None:
        nets, pin_net = _build({"3V3": ["U1.1"]})
        inputs = {"has_netlist": False, "has_placement": True}
        ctx = _Ctx(nets, pin_net, _plac(("U1", 0.0, 0.0)), inputs=inputs)
        findings = check_crystal_distance(ctx, self.RULE)
        self.assertEqual(findings, [])
        self.assertEqual(len(ctx.unknowns), 1)
        self.assertIn("netlist", ctx.unknowns[0][1])


# ---------------------------------------------------------------------------
# 引擎入口冒烟：注册、门控、缺网表 unknown
# ---------------------------------------------------------------------------


class TestEngineIntegration(unittest.TestCase):

    def _pkg(self, netlist: str | None, placement: bool) -> tempfile.TemporaryDirectory:
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        (root / "gerber").mkdir()
        if placement:
            (root / "gerber" / "FlyingProbeTesting.json").write_text(json.dumps({
                "lengthUnit": "mm",
                "components": {"rows": [
                    [1, "U1", "T", 5.0, 5.0, 0],
                    [2, "Y1", "T", 7.0, 6.0, 0],
                ]},
            }), encoding="utf-8")
        if netlist is not None:
            (root / "netlist.net").write_text(netlist, encoding="utf-8")
        return tmp

    def test_handlers_registered(self) -> None:
        self.assertIn("crystal_distance", HANDLERS)
        self.assertIn("decoupling_presence", HANDLERS)
        self.assertIn("ldo_cap_distance", HANDLERS)
        self.assertIn("ldo_thermal", HANDLERS)

    def test_clk01_runs_with_netlist_and_placement(self) -> None:
        netlist = (
            "PROTEL NETLIST 2.0\n"
            "(\nOSC_IN\nY1-1\nU1-5\n)\n"
            "(\nOSC_OUT\nY1-3\nU1-6\n)\n"
        )
        tmp = self._pkg(netlist, placement=True)
        try:
            report = engine.run_review(
                package_dir=tmp.name, profile_path=None,
                truth=str(Path(tmp.name) / "netlist.net"),
                placement_path=None, diagnostic=False,
            )
            skipped = {s["rule_id"]: s for s in report["skipped"]}
            self.assertNotIn("CLK-01", skipped)
            self.assertEqual(_find(report["findings"], "CLK-01"), [])
        finally:
            tmp.cleanup()

    def test_clk01_unknown_without_netlist(self) -> None:
        tmp = self._pkg(None, placement=True)
        try:
            report = engine.run_review(
                package_dir=tmp.name, profile_path=None,
                truth=None, placement_path=None, diagnostic=False,
            )
            skipped = {s["rule_id"]: s for s in report["skipped"]}
            self.assertEqual(skipped["CLK-01"]["status"], "unknown")
            self.assertIn("netlist", skipped["CLK-01"]["missing"])
        finally:
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
