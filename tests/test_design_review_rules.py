"""L1 设计评估引擎规则单测（纯标准库 + 仓库内核，无网络、无第三方包）。

口径：
- 用临时目录里合成的最小 Gerber / Excellon / 网表 / 坐标文件驱动
  :func:`design_review.engine.run_review`，逐条规则断言可跑通。
- 缺必需输入时规则必须记 ``unknown`` 且 ``missing`` 非空；不默认 pass。
- 命中客观违规才断言 finding；未命中不臆造结论。
- 本文件只加测试，不改引擎逻辑 / 规则阈值 / profile。
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from design_review import engine

REPO_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# 合成生产包构造
# ---------------------------------------------------------------------------


def _gerber_text(apertures: List[Tuple[int, str, str]],
                 commands: List[str]) -> str:
    """拼一份最小 Gerber（mm，绝对坐标，坐标可带小数点）。"""
    ap_lines = [f"%ADD{code}{kind},{params}*%" for code, kind, params in apertures]
    body = "\n".join(commands)
    return (
        "G04 synthetic test package*\n"
        "%FSLAX45Y45*%\n"
        "%MOMM*%\n"
        + "\n".join(ap_lines)
        + "\nG75*\n\n"
        + body
        + "\nM02*\n"
    )


def _flash(code: int, x: float, y: float) -> List[str]:
    return [f"G54D{code}*", f"G01X{x}Y{y}D03*"]


def _draw(code: int, x1: float, y1: float, x2: float, y2: float) -> List[str]:
    return [
        f"G54D{code}*",
        f"G01X{x1}Y{y1}D02*",
        f"G01X{x2}Y{y2}D01*",
    ]


def _outline_rect(x1: float, y1: float, x2: float, y2: float) -> str:
    ap = [(10, "C", "0.254")]
    cmds: List[str] = []
    cmds += _draw(10, x1, y1, x1, y2)
    cmds += _draw(10, x1, y2, x2, y2)
    cmds += _draw(10, x2, y2, x2, y1)
    cmds += _draw(10, x2, y1, x1, y1)
    return _gerber_text(ap, cmds)


def _drill_text(hits: List[Tuple[float, float]],
                tool_dia: float,
                slot: Optional[Tuple[float, float, float, float]] = None,
                plated: bool = True) -> str:
    lines = [
        ";TYPE=PLATED" if plated else ";TYPE=NON_PLATED",
        "M48",
        "METRIC,LZ,0000.00000",
        f"T01C{tool_dia}",
        "%",
        "G05",
        "G90",
        "T01",
    ]
    for x, y in hits:
        lines.append(f"X{x}Y{y}")
    if slot is not None:
        sx1, sy1, sx2, sy2 = slot
        lines.append(f"X{sx1}Y{sy1}G85X{sx2}Y{sy2}")
    lines.append("M30")
    return "\n".join(lines) + "\n"


def _netlist_text() -> str:
    return (
        "PROTEL NETLIST 2.0\n"
        "(\nPWR\nU1.1\n)\n"
        "(\nGND\nU1.2\n)\n"
    )


def _placement_text() -> str:
    return json.dumps({
        "lengthUnit": "mm",
        "components": {
            "rows": [
                [1, "U1", "T", 5.0, 5.0, 0],
                [2, "Y1", "T", 7.0, 6.0, 0],
            ]
        },
    })


class PackageBuilder:
    """在临时目录里落一个合成生产包。"""

    def __init__(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "gerber").mkdir()

    def cleanup(self) -> None:
        self._tmp.cleanup()

    def write(self, rel: str, text: str) -> Path:
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def add_copper(self, apertures: List[Tuple[int, str, str]],
                   commands: List[str], name: str = "Gerber_TopLayer.GTL") -> None:
        self.write(f"gerber/{name}", _gerber_text(apertures, commands))

    def add_outline(self, text: str) -> None:
        self.write("gerber/Gerber_BoardOutlineLayer.GKO", text)

    def add_mask(self, apertures: List[Tuple[int, str, str]],
                 commands: List[str]) -> None:
        self.write(
            "gerber/Gerber_TopSolderMaskLayer.GTS",
            _gerber_text(apertures, commands),
        )

    def add_drill(self, text: str, name: str = "Drill_PTH.DRL") -> None:
        self.write(f"gerber/{name}", text)

    def add_netlist(self) -> Path:
        return self.write("netlist.net", _netlist_text())

    def add_placement(self) -> Path:
        return self.write("placement.json", _placement_text())


def run(pkg: PackageBuilder, truth: Optional[Path] = None,
        placement: Optional[Path] = None) -> Dict[str, object]:
    return engine.run_review(
        package_dir=str(pkg.root),
        profile_path=None,
        truth=str(truth) if truth else None,
        placement_path=str(placement) if placement else None,
        diagnostic=False,
    )


def skipped_map(report: Dict[str, object]) -> Dict[str, Dict[str, object]]:
    return {s["rule_id"]: s for s in report["skipped"]}  # type: ignore[index]


def findings_for(report: Dict[str, object], rule_id: str) -> List[Dict[str, object]]:
    return [f for f in report["findings"] if f["rule_id"] == rule_id]  # type: ignore[index]


# ---------------------------------------------------------------------------
# 用例
# ---------------------------------------------------------------------------


class TestDfm01AnnularRing(unittest.TestCase):
    """DFM-01 PTH/NPTH 孔环：正例无 finding，负例出 blocker。"""

    def _pkg(self, pad_dia: float) -> PackageBuilder:
        pkg = PackageBuilder()
        pkg.add_copper(
            [(10, "C", f"{pad_dia}")],
            _flash(10, 5.0, 5.0),
        )
        pkg.add_drill(_drill_text([(5.0, 5.0)], tool_dia=0.6))
        # 元件引脚开窗居中于孔：可靠 THT 信号（过孔通常盖油不开窗）。
        pkg.add_mask([(10, "C", "0.5")], _flash(10, 5.0, 5.0))
        return pkg

    def test_negative_small_ring_is_blocker(self) -> None:
        # 焊盘 0.8 − 孔 0.6 => 孔环 0.10 mm < profile 0.18 mm。
        pkg = self._pkg(0.8)
        report = run(pkg)
        try:
            hits = findings_for(report, "DFM-01")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]["severity"], "blocker")
            self.assertAlmostEqual(hits[0]["evidence"]["value"], 0.10, places=3)
        finally:
            pkg.cleanup()

    def test_positive_wide_ring_no_finding(self) -> None:
        # 焊盘 2.0 − 孔 0.6 => 孔环 0.70 mm，达标。
        pkg = self._pkg(2.0)
        report = run(pkg)
        try:
            self.assertEqual(findings_for(report, "DFM-01"), [])
            self.assertNotIn("DFM-01", skipped_map(report))
        finally:
            pkg.cleanup()


class TestDfm02TraceWidth(unittest.TestCase):
    """DFM-02 线宽：窄走线负例出 blocker；--blocking 退 2，默认 advisory 退 0。"""

    def _pkg(self, width: float) -> PackageBuilder:
        pkg = PackageBuilder()
        pkg.add_copper(
            [(10, "C", f"{width}")],
            _draw(10, 2.0, 2.0, 6.0, 2.0),
        )
        return pkg

    def test_negative_narrow_trace_is_blocker(self) -> None:
        pkg = self._pkg(0.05)  # < min_trace_mm 0.09
        report = run(pkg)
        try:
            hits = findings_for(report, "DFM-02")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]["severity"], "blocker")
            self.assertAlmostEqual(hits[0]["evidence"]["value"], 0.05, places=3)
        finally:
            pkg.cleanup()

    def test_positive_normal_width_no_finding(self) -> None:
        pkg = self._pkg(0.30)
        report = run(pkg)
        try:
            self.assertEqual(findings_for(report, "DFM-02"), [])
        finally:
            pkg.cleanup()

    def test_blocking_exit_code_two_and_advisory_exit_zero(self) -> None:
        pkg = self._pkg(0.05)
        out = Path(tempfile.mkdtemp())
        try:
            # 默认 advisory：即使命中 blocker 也退 0。
            rc_advisory = engine.main([
                "--package", str(pkg.root), "--out", str(out / "adv"),
            ])
            self.assertEqual(rc_advisory, 0)

            # --blocking：命中允许阻塞的 blocker -> 退 2。
            rc_blocking = engine.main([
                "--package", str(pkg.root), "--out", str(out / "blk"),
                "--blocking",
            ])
            self.assertEqual(rc_blocking, 2)
        finally:
            pkg.cleanup()


class TestDfm03CopperToEdge(unittest.TestCase):
    """DFM-03 铜到板边：近边焊盘负例出 blocker；居中焊盘正例无 finding。"""

    def _pkg(self, pad_xy: Tuple[float, float]) -> PackageBuilder:
        pkg = PackageBuilder()
        pkg.add_outline(_outline_rect(0.0, 0.0, 10.0, 8.0))
        pkg.add_copper(
            [(10, "C", "1.0")],
            _flash(10, pad_xy[0], pad_xy[1]),
        )
        return pkg

    def test_negative_pad_close_to_edge(self) -> None:
        # 距左边 x=0 仅 0.05 mm < profile 0.20 mm。
        pkg = self._pkg((0.05, 4.0))
        report = run(pkg)
        try:
            hits = findings_for(report, "DFM-03")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]["severity"], "blocker")
            self.assertLess(hits[0]["evidence"]["value"], 0.20)
        finally:
            pkg.cleanup()

    def test_positive_pad_centered_no_finding(self) -> None:
        pkg = self._pkg((5.0, 4.0))
        report = run(pkg)
        try:
            self.assertEqual(findings_for(report, "DFM-03"), [])
        finally:
            pkg.cleanup()


class TestDfm04SlotGeometry(unittest.TestCase):
    """DFM-04 槽宽：窄槽负例出 finding；宽槽正例无 finding。"""

    def _pkg(self, slot_width: float) -> PackageBuilder:
        pkg = PackageBuilder()
        # 注：引擎 has_drill 门控按圆洞命中计数；槽孔随附一枚中性圆洞命中，
        # 使 DFM-04 输入门控通过（该圆洞无铜盘，不触发 DFM-01）。
        pkg.add_drill(_drill_text(
            hits=[(9.0, 9.0)], tool_dia=slot_width,
            slot=(2.0, 2.0, 6.0, 2.0),
        ))
        return pkg

    def test_negative_narrow_slot(self) -> None:
        pkg = self._pkg(0.30)  # < min_slot_plated_mm 0.5
        report = run(pkg)
        try:
            hits = findings_for(report, "DFM-04")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]["rule_id"], "DFM-04")
            self.assertAlmostEqual(hits[0]["evidence"]["value"], 0.30, places=3)
        finally:
            pkg.cleanup()

    def test_positive_wide_slot_no_finding(self) -> None:
        pkg = self._pkg(1.50)
        report = run(pkg)
        try:
            self.assertEqual(findings_for(report, "DFM-04"), [])
        finally:
            pkg.cleanup()


class TestDfm06ViaInPad(unittest.TestCase):
    """DFM-06 孔落入贴片盘且无开窗 -> finding；有开窗则无 finding。"""

    def _pkg(self, mask_opening: bool) -> PackageBuilder:
        pkg = PackageBuilder()
        # 方形贴片盘 2.0 x 1.5，过孔中心落在盘内。
        pkg.add_copper(
            [(10, "R", "2.0X1.5")],
            _flash(10, 5.0, 5.0),
        )
        pkg.add_drill(_drill_text([(5.0, 5.0)], tool_dia=0.6))
        mask_cmds: List[str] = []
        apertures: List[Tuple[int, str, str]] = [(10, "C", "0.5")]
        if mask_opening:
            mask_cmds += _flash(10, 5.0, 5.0)
        else:
            mask_cmds += _flash(10, 1.0, 1.0)  # 开窗在别处，不在过孔处
        pkg.add_mask(apertures, mask_cmds)
        return pkg

    def test_negative_via_in_pad_without_opening(self) -> None:
        pkg = self._pkg(mask_opening=False)
        report = run(pkg)
        try:
            hits = findings_for(report, "DFM-06")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]["rule_id"], "DFM-06")
        finally:
            pkg.cleanup()

    def test_positive_opening_present_no_finding(self) -> None:
        pkg = self._pkg(mask_opening=True)
        report = run(pkg)
        try:
            self.assertEqual(findings_for(report, "DFM-06"), [])
        finally:
            pkg.cleanup()


class TestClk01CrystalDistance(unittest.TestCase):
    """CLK-01：网表 + 坐标齐备时规则可跑通（本版只留未闭环 note）；缺网表 -> unknown。"""

    def test_runs_when_netlist_and_placement_present(self) -> None:
        pkg = PackageBuilder()
        pkg.add_copper([(10, "C", "0.3")], _draw(10, 2.0, 2.0, 6.0, 2.0))
        truth = pkg.add_netlist()
        placement = pkg.add_placement()
        report = run(pkg, truth, placement)
        try:
            skipped = skipped_map(report)
            self.assertNotIn("CLK-01", skipped)  # 门控通过，计 ran
            self.assertEqual(findings_for(report, "CLK-01"), [])
        finally:
            pkg.cleanup()

    def test_unknown_without_netlist(self) -> None:
        pkg = PackageBuilder()
        pkg.add_copper([(10, "C", "0.3")], _draw(10, 2.0, 2.0, 6.0, 2.0))
        placement = pkg.add_placement()
        report = run(pkg, None, placement)
        try:
            entry = skipped_map(report)["CLK-01"]
            self.assertEqual(entry["status"], "unknown")
            self.assertIn("netlist", entry["missing"])
        finally:
            pkg.cleanup()


class TestMissingInputsUnknown(unittest.TestCase):
    """空包：14 条规则全部缺输入 -> unknown，missing 非空；不得默认 pass。"""

    def test_all_rules_unknown_with_missing_list(self) -> None:
        pkg = PackageBuilder()
        report = run(pkg)
        try:
            rules = engine.load_rules()
            self.assertEqual(report["coverage"]["total"], len(rules))
            skipped = skipped_map(report)
            for rule in rules:
                entry = skipped[rule["id"]]
                self.assertEqual(entry["status"], "unknown")
                self.assertTrue(entry["missing"], rule["id"])
            self.assertEqual(report["counts"]["unknown"], len(rules))
        finally:
            pkg.cleanup()


class TestFullPackageStatusMatrix(unittest.TestCase):
    """输入尽量齐备的合成包：逐条核对 ran / unknown 语义。

    - has_bom / has_stackup 在本版恒 False（引擎未接入 BOM / 叠层）；
      依赖 BOM / 叠层的规则按设计进 unknown，missing 留痕。
    - DFM-05 的 profile 阻焊桥限值为 null，handler 内部记 unknown。
    """

    def _build(self) -> Tuple[PackageBuilder, Path, Path]:
        pkg = PackageBuilder()
        pkg.add_outline(_outline_rect(0.0, 0.0, 10.0, 8.0))
        # 铜层：达标环孔焊盘 + 达标线宽走线。
        pkg.add_copper(
            [(10, "C", "2.0"), (11, "C", "0.30")],
            _flash(10, 5.0, 5.0) + _draw(11, 2.0, 2.0, 6.0, 2.0),
        )
        pkg.add_mask([(10, "C", "0.5")], _flash(10, 5.0, 5.0))
        pkg.add_drill(_drill_text(
            [(5.0, 5.0)], tool_dia=0.6,
            slot=(2.0, 6.0, 5.0, 6.0),
        ))
        truth = pkg.add_netlist()
        placement = pkg.add_placement()
        return pkg, truth, placement

    def test_statuses_match_input_gating(self) -> None:
        pkg, truth, placement = self._build()
        report = run(pkg, truth, placement)
        try:
            skipped = skipped_map(report)

            # 门控通过、handler 已注册 -> 不在 skipped 里（计 ran）。
            for ran_rule in ("DFM-01", "DFM-02", "DFM-03", "DFM-04",
                             "DFM-06", "CLK-01", "CLK-02"):
                self.assertNotIn(ran_rule, skipped, ran_rule)

            # DFM-05：输入齐备但 profile 限值 null -> handler 内部 unknown。
            dfm05 = skipped["DFM-05"]
            self.assertEqual(dfm05["status"], "unknown")
            self.assertEqual(dfm05["missing"], [])
            self.assertTrue(dfm05["reason"])

            # 缺 BOM / 叠层的规则：unknown 且 missing 留痕。
            bom_rules = ("PWR-01", "PWR-03", "PROT-01", "TEST-01")
            for rid in bom_rules:
                entry = skipped[rid]
                self.assertEqual(entry["status"], "unknown")
                self.assertIn("bom", entry["missing"], rid)

            for rid in ("PWR-02", "THM-01"):
                entry = skipped[rid]
                self.assertEqual(entry["status"], "unknown")
                self.assertIn("bom", entry["missing"], rid)
                self.assertIn("stackup", entry["missing"], rid)

            # 规则去向：finding / unknown(skipped) / ran(无 finding 且未 skipped)
            # 三者必居其一，不允许静默消失。
            rule_ids = {r["id"] for r in engine.load_rules()}
            finding_ids = {f["rule_id"] for f in report["findings"]}
            ran_ids = rule_ids - set(skipped) - finding_ids
            self.assertEqual(
                len(ran_ids), report["coverage"]["rules_ran"])
            self.assertTrue(rule_ids >= finding_ids | set(skipped) | ran_ids)
        finally:
            pkg.cleanup()


if __name__ == "__main__":
    unittest.main()
