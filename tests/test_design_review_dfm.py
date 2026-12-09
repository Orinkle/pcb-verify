"""DFM-01 孔型三分类 / DFM-02 线距单测（纯标准库 + 仓库内核，无网络、无第三方包）。

口径：
- 合成最小 Gerber / Excellon 驱动 :func:`design_review.engine.run_review`。
- 元件孔(tht) 套 PTH 限值；过孔(via) 无 profile 限值时记 unknown，不阻断；
  待定(undetermined) 同样记 unknown，不默认 blocker。
- 线距仅比较不同连通簇的同层深色铜特征；同簇 / 共端点相连走线不算违规。
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from design_review import engine, checks


# ---------------------------------------------------------------------------
# 合成生产包构造（与 test_design_review_rules 同构，本文件自带）
# ---------------------------------------------------------------------------


def _gerber_text(apertures: List[Tuple[int, str, str]], commands: List[str]) -> str:
    ap_lines = [f"%ADD{code}{kind},{params}*%" for code, kind, params in apertures]
    return (
        "G04 synthetic test package*\n"
        "%FSLAX45Y45*%\n"
        "%MOMM*%\n"
        + "\n".join(ap_lines)
        + "\nG75*\n\n"
        + "\n".join(commands)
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


def _drill_text(hits: List[Tuple[float, float]], tool_dia: float,
                plated: bool = True) -> str:
    lines = [
        ";TYPE=PLATED" if plated else ";TYPE=NON_PLATED",
        "M48", "METRIC,LZ,0000.00000", f"T01C{tool_dia}", "%",
        "G05", "G90", "T01",
    ]
    for x, y in hits:
        lines.append(f"X{x}Y{y}")
    lines.append("M30")
    return "\n".join(lines) + "\n"


class PackageBuilder:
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

    def add_mask(self, apertures: List[Tuple[int, str, str]],
                 commands: List[str]) -> None:
        self.write("gerber/Gerber_TopSolderMaskLayer.GTS",
                   _gerber_text(apertures, commands))

    def add_drill(self, text: str, name: str = "Drill_PTH.DRL") -> None:
        self.write(f"gerber/{name}", text)


def run(pkg: PackageBuilder) -> Dict[str, object]:
    return engine.run_review(
        package_dir=str(pkg.root), profile_path=None,
        truth=None, placement_path=None, diagnostic=False,
    )


def findings_for(report: Dict[str, object], rule_id: str) -> List[Dict[str, object]]:
    return [f for f in report["findings"] if f["rule_id"] == rule_id]  # type: ignore[index]


def skipped_map(report: Dict[str, object]) -> Dict[str, Dict[str, object]]:
    return {s["rule_id"]: s for s in report["skipped"]}  # type: ignore[index]


# ---------------------------------------------------------------------------
# DFM-01 孔型分类
# ---------------------------------------------------------------------------


class TestDfm01Classification(unittest.TestCase):
    """过孔 / 待定孔不得套用 PTH 0.18 mm 限值升 blocker。"""

    def test_via_drill_small_ring_is_unknown_not_blocker(self) -> None:
        # 过孔钻孔文件（文件名含 via）；孔环 0.108 mm，profile 无 via 环限值。
        pkg = PackageBuilder()
        pkg.add_copper([(10, "C", "0.52")], _flash(10, 5.0, 5.0))
        pkg.add_drill(
            _drill_text([(5.0, 5.0)], tool_dia=0.305),
            name="Drill_PTH_Through_Via.DRL",
        )
        report = run(pkg)
        try:
            self.assertEqual(findings_for(report, "DFM-01"), [])
            skipped = skipped_map(report)
            self.assertIn("DFM-01", skipped)
            self.assertEqual(skipped["DFM-01"]["status"], "unknown")
            self.assertIn("via", skipped["DFM-01"]["reason"])
        finally:
            pkg.cleanup()

    def test_undetermined_hole_is_unknown_not_blocker(self) -> None:
        # 通用 PTH 文件、无装配坐标 / 阻焊开窗：信号不足，归待定，记 unknown。
        pkg = PackageBuilder()
        pkg.add_copper([(10, "C", "0.8")], _flash(10, 5.0, 5.0))
        pkg.add_drill(_drill_text([(5.0, 5.0)], tool_dia=0.6))
        report = run(pkg)
        try:
            self.assertEqual(findings_for(report, "DFM-01"), [])
            skipped = skipped_map(report)
            self.assertIn("DFM-01", skipped)
            self.assertEqual(skipped["DFM-01"]["status"], "unknown")
            self.assertIn("无法可靠区分", skipped["DFM-01"]["reason"])
        finally:
            pkg.cleanup()

    def test_npth_small_ring_is_blocker(self) -> None:
        # 非金属化孔：套 min_npth_ring_mm 0.45；孔环 0.10 mm 出 blocker。
        pkg = PackageBuilder()
        pkg.add_copper([(10, "C", "0.8")], _flash(10, 5.0, 5.0))
        pkg.add_drill(
            _drill_text([(5.0, 5.0)], tool_dia=0.6, plated=False),
            name="Drill_NPTH.DRL",
        )
        report = run(pkg)
        try:
            hits = findings_for(report, "DFM-01")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]["severity"], "blocker")
            self.assertEqual(hits[0]["evidence"]["hole_class"], "npth")
            self.assertAlmostEqual(hits[0]["evidence"]["value"], 0.10, places=3)
        finally:
            pkg.cleanup()

    def test_tht_below_recommended_is_note_only(self) -> None:
        # THT（阻焊开窗居中）：孔环 0.20 mm ≥ 0.18 绝对最小，但 < 0.25 推荐值；
        # 只记 advisory note，不升 blocker。
        pkg = PackageBuilder()
        pkg.add_copper([(10, "C", "1.0")], _flash(10, 5.0, 5.0))
        pkg.add_mask([(10, "C", "0.5")], _flash(10, 5.0, 5.0))
        pkg.add_drill(_drill_text([(5.0, 5.0)], tool_dia=0.6))
        report = run(pkg)
        try:
            self.assertEqual(findings_for(report, "DFM-01"), [])
            self.assertTrue(any("推荐值" in n for n in report["notes"]))
        finally:
            pkg.cleanup()


# ---------------------------------------------------------------------------
# DFM-02 线距
# ---------------------------------------------------------------------------


class _FakeCtx:
    """handler 直测用最小 ctx。"""

    def __init__(self, capabilities: Dict[str, Any]) -> None:
        self.package = type("Pkg", (), {"layers": {}})()
        self.mask_layers: List[Any] = []
        self.placement: List[Any] = []
        self.capabilities = capabilities
        self.profile_label = "test-profile"
        self.notes: List[str] = []
        self.unknowns: List[Tuple[str, str]] = []

    def add_note(self, message: str) -> None:
        self.notes.append(message)

    def record_unknown(self, rule: Dict[str, Any], message: str) -> None:
        self.unknowns.append((rule["rule_id"], message))


_RULE_02: Dict[str, Any] = {"rule_id": "DFM-02", "category": "pcb", "severity": "blocker"}


class TestDfm02Clearance(unittest.TestCase):
    def test_close_pads_below_min_space_is_blocker(self) -> None:
        # 两焊盘 0.5 mm 直径，中心距 0.55 mm -> 间距 0.05 mm < 0.09 mm。
        pkg = PackageBuilder()
        pkg.add_copper(
            [(10, "C", "0.5")],
            _flash(10, 5.0, 5.0) + _flash(10, 5.55, 5.0),
        )
        report = run(pkg)
        try:
            hits = findings_for(report, "DFM-02")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]["severity"], "blocker")
            self.assertAlmostEqual(hits[0]["evidence"]["value"], 0.05, places=3)
            self.assertEqual(hits[0]["evidence"]["metric"], "trace_clearance_mm")
        finally:
            pkg.cleanup()

    def test_blocking_exit_code_two_for_close_pads(self) -> None:
        pkg = PackageBuilder()
        pkg.add_copper(
            [(10, "C", "0.5")],
            _flash(10, 5.0, 5.0) + _flash(10, 5.55, 5.0),
        )
        out = Path(tempfile.mkdtemp())
        try:
            self.assertEqual(engine.main([
                "--package", str(pkg.root), "--out", str(out / "blk"), "--blocking",
            ]), 2)
        finally:
            pkg.cleanup()

    def test_pad_track_same_cluster_no_finding(self) -> None:
        # 走线穿过焊盘本体：并入同一连通簇，不报线距违规。
        pkg = PackageBuilder()
        pkg.add_copper(
            [(10, "C", "0.5"), (11, "C", "0.2")],
            _flash(10, 5.0, 5.0) + _draw(11, 5.0, 5.0, 8.0, 5.0),
        )
        report = run(pkg)
        try:
            self.assertEqual(findings_for(report, "DFM-02"), [])
        finally:
            pkg.cleanup()

    def test_unknown_when_space_limit_null(self) -> None:
        ctx = _FakeCtx({"min_trace_mm": None, "min_space_mm": None})
        findings = checks.check_trace_width_space(ctx, _RULE_02)
        self.assertEqual(findings, [])
        self.assertEqual(ctx.unknowns[0][0], "DFM-02")

    def test_space_subset_unknown_width_still_runs(self) -> None:
        # 线宽限值可用、线距限值 null：线宽子集照跑，线距子集记 unknown。
        ctx = _FakeCtx({"min_trace_mm": 0.09, "min_space_mm": None})
        checks.check_trace_width_space(ctx, _RULE_02)
        self.assertTrue(any("min_space_mm" in m for _, m in ctx.unknowns))


if __name__ == "__main__":
    unittest.main()
