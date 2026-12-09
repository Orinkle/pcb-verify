"""tools.jlc.alignment 单测。

在临时目录里基于 ``fixtures/blink/out`` 伪造对齐 / 缺文件 / 真值覆盖不足 /
无工程场景，覆盖新报告结构（``truth_coverage`` / ``alignment_checks`` /
``mismatches``）与坐标级焊盘匹配、BOM/PNP 位号 join、层表映射判定：

- ``aligned``：可比检查全部通过；
- ``partial``：无 mismatch，但存在 unknown/blocked；
- ``blocked``：必需文件缺失；
- ``blocked_by_truth``：必需文件齐备但真值覆盖不足 / 不可解析；
- ``mismatch``：存在可比且确实不等的项。

退出码：aligned=0、partial=0、blocked=3、blocked_by_truth=3、mismatch=1。
只依赖标准库；不接触真实 CLI / 编辑器。
"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from tools.jlc import alignment  # noqa: E402


def _write_bom(export: Path, designators: list[str]) -> None:
    bom = ["No.\tQuantity\tComment\tDesignator\tFootprint\tValue"]
    for i, desig in enumerate(designators, start=1):
        bom.append(f"{i}\t1\tC{ i }\t{desig}\tC0805\t100nF")
    (export / "bom.csv").write_text("\n".join(bom) + "\n", encoding="utf-8")


def _write_pnp(export: Path, designators: list[str]) -> None:
    pnp = ["Designator\tDevice\tFootprint"]
    for desig in designators:
        pnp.append(f"{desig}\tC0805\tC0805")
    (export / "pnp.csv").write_text("\n".join(pnp) + "\n", encoding="utf-8")


def _build_aligned_export(tmp: Path) -> Path:
    """复制 blink 生产包，补齐与 Gerber flash 坐标对齐的 pad-truth / BOM / PNP。"""
    src = REPO_ROOT / "fixtures" / "blink" / "out"
    export = tmp / "export"
    shutil.copytree(src, export)

    flashes, _ = alignment._collect_copper_flashes(export)
    entries = [
        {"ref": f"U{i + 1}", "num": str(i + 1), "net": "NET",
         "x": round(f["x"], 4), "y": round(f["y"], 4)}
        for i, f in enumerate(flashes)
    ]
    (export / "pad-truth.json").write_text(
        json.dumps({"lengthUnit": "mm", "padCount": len(entries),
                    "pads": entries}),
        encoding="utf-8",
    )

    desigs = ["C1", "C2", "C3"]
    _write_bom(export, desigs)
    _write_pnp(export, desigs)
    return export


class TestAlignment(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run(self, project: Path, export: Path, out: Path | None = None):
        args = ["--project", str(project), "--export", str(export)]
        if out is not None:
            args += ["--out", str(out)]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = alignment.main(args)
        report = json.loads(buf.getvalue().strip())
        return code, report

    @staticmethod
    def _by_check(report: dict) -> dict:
        return {c["id"]: c for c in report["alignment_checks"]}

    # ------------------------------------------------------------------ #
    # 既有口径回归
    # ------------------------------------------------------------------ #

    def test_partial_when_unknowns_no_mismatch(self) -> None:
        """可比检查通过，仅网络语义检查 unknown → partial，退出 0。"""
        export = _build_aligned_export(self.tmp)
        out = self.tmp / "report.json"
        code, report = self._run(REPO_ROOT / "fixtures" / "blink", export, out)

        self.assertEqual(code, 0)
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["mismatches"], [])
        self.assertEqual(alignment.validate_report(report), [])
        self.assertTrue(out.is_file())

        checks = self._by_check(report)
        self.assertEqual(checks["required_files"]["status"], "pass")
        self.assertEqual(checks["pads_truth_vs_gerber"]["status"], "pass")
        self.assertEqual(checks["bom_vs_placement"]["status"], "pass")
        self.assertEqual(checks["layers_vs_files"]["status"], "pass")
        # Gerber 不可推导网络数：固定 unknown，不得用焊盘数冒充。
        self.assertEqual(checks["netlist_vs_gerber_nets"]["status"], "unknown")
        self.assertIn("RS-274X", checks["netlist_vs_gerber_nets"]["reason"])
        self.assertEqual(report["truth_coverage"]["status"], "ok")

    def test_blocked_by_truth_insufficient_coverage(self) -> None:
        """声明 719 / 实际 8：真值覆盖不足 → blocked_by_truth，退出 3，不算 fail。"""
        export = _build_aligned_export(self.tmp)
        truth = {
            "padCount": 719,
            "pads": [
                {"ref": f"U{i}", "num": str(i), "net": "N", "x": 0, "y": 0}
                for i in range(8)
            ],
        }
        (export / "pad-truth.json").write_text(
            json.dumps(truth), encoding="utf-8")

        code, report = self._run(REPO_ROOT / "fixtures" / "blink", export)

        self.assertEqual(code, 3)
        self.assertEqual(report["status"], "blocked_by_truth")
        self.assertEqual(report["mismatches"], [])
        self.assertEqual(alignment.validate_report(report), [])

        coverage = report["truth_coverage"]
        self.assertEqual(coverage["declared"], 719)
        self.assertEqual(coverage["actual"], 8)
        self.assertEqual(coverage["ratio"], round(8 / 719, 6))
        self.assertEqual(coverage["status"], "insufficient")
        self.assertEqual(
            report["summary"]["truth_coverage_ratio"], coverage["ratio"])

        pads = self._by_check(report)["pads_truth_vs_gerber"]
        self.assertEqual(pads["status"], "blocked")
        self.assertNotEqual(pads["status"], "fail")
        self.assertIn("覆盖不足", pads["reason"])

    def test_missing_netlist_is_blocked(self) -> None:
        export = _build_aligned_export(self.tmp)
        (export / "netlist.net").unlink()
        code, report = self._run(REPO_ROOT / "fixtures" / "blink", export)

        self.assertEqual(code, 3)
        self.assertEqual(report["status"], "blocked")
        checks = self._by_check(report)
        self.assertEqual(checks["required_files"]["status"], "fail")
        self.assertIn("netlist.net", checks["required_files"]["reason"])

    def test_missing_export_dir_is_blocked(self) -> None:
        code, report = self._run(
            REPO_ROOT / "fixtures" / "blink", self.tmp / "no-such-dir")
        self.assertEqual(code, 3)
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(alignment.validate_report(report), [])

    def test_bad_pad_truth_blocked_not_fail(self) -> None:
        """真值不可解析：coverage unknown，对照 blocked，不得记 fail。"""
        export = _build_aligned_export(self.tmp)
        (export / "pad-truth.json").write_text("{broken json", encoding="utf-8")
        code, report = self._run(REPO_ROOT / "fixtures" / "blink", export)

        self.assertEqual(code, 3)
        self.assertEqual(report["status"], "blocked_by_truth")
        checks = self._by_check(report)
        self.assertEqual(checks["pads_truth_vs_gerber"]["status"], "blocked")
        self.assertNotEqual(checks["pads_truth_vs_gerber"]["status"], "fail")
        self.assertEqual(report["truth_coverage"]["status"], "unknown")

    def test_netlist_nets_mismatch_entry(self) -> None:
        """网表网络数与工程 nets 数语义可比：不等 → fail 并进 mismatches。"""
        export = _build_aligned_export(self.tmp)
        fake_doc = {"counts": {"nets": 99}}
        check, is_mismatch = alignment._check_netlist_nets(export, fake_doc, None)

        self.assertEqual(check["status"], "fail")
        self.assertTrue(is_mismatch)
        self.assertEqual(check["left"]["value"], 3)
        self.assertEqual(check["right"]["value"], 99)

    def test_no_eprj3_is_unknown(self) -> None:
        export = _build_aligned_export(self.tmp)
        # project 指向导出目录本身，目录下没有 .eprj3。
        code, report = self._run(export, export)
        self.assertEqual(code, 0)
        checks = self._by_check(report)
        self.assertEqual(checks["eprj3_parse"]["status"], "unknown")
        self.assertEqual(checks["netlist_nets"]["status"], "unknown")
        self.assertEqual(checks["layers_vs_files"]["status"], "unknown")
        self.assertIn("未找到 .eprj3", checks["eprj3_parse"]["reason"])

    def test_report_schema_self_check_reports_errors(self) -> None:
        # 手造一份缺字段的报告，确认自检能报错（而不是永远返回空）。
        bad = {"schema_version": "1.0.0", "status": "aligned"}
        errors = alignment.validate_report(bad)
        self.assertTrue(errors)
        self.assertTrue(any("missing" in e for e in errors))

    # ------------------------------------------------------------------ #
    # pads_truth_vs_gerber 坐标级匹配
    # ------------------------------------------------------------------ #

    def test_pads_missing_truth_pad_is_fail(self) -> None:
        """真值焊盘在铜层找不到 flash → fail（缺焊盘），进 mismatches。"""
        export = _build_aligned_export(self.tmp)
        truth = {
            "padCount": 1,
            "pads": [{"ref": "X1", "num": "1", "net": "N",
                      "x": 999, "y": 999}],
        }
        (export / "pad-truth.json").write_text(
            json.dumps(truth), encoding="utf-8")
        code, report = self._run(REPO_ROOT / "fixtures" / "blink", export)

        self.assertEqual(code, 1)
        self.assertEqual(report["status"], "mismatch")
        pads = self._by_check(report)["pads_truth_vs_gerber"]
        self.assertEqual(pads["status"], "fail")
        self.assertIn("找不到对应 flash", pads["reason"])
        self.assertTrue(any(m["id"] == "pads_truth_vs_gerber"
                            for m in report["mismatches"]))

    def test_pads_unclassified_extra_flash_is_fail(self) -> None:
        """多出的非钻孔 flash 无法归类 → fail（未归类多余 flash）。"""
        export = _build_aligned_export(self.tmp)
        flashes, _ = alignment._collect_copper_flashes(export)
        # 只登记前一半 flash 为真值；剩余组件焊盘 flash 既非钻孔佐证、
        # 又不对应已配焊盘，必须判未归类。
        keep = flashes[: len(flashes) // 2]
        entries = [
            {"ref": f"U{i + 1}", "num": str(i + 1), "net": "NET",
             "x": round(f["x"], 4), "y": round(f["y"], 4)}
            for i, f in enumerate(keep)
        ]
        (export / "pad-truth.json").write_text(
            json.dumps({"lengthUnit": "mm", "padCount": len(entries),
                        "pads": entries}),
            encoding="utf-8")
        _check, is_mismatch = alignment._check_pads_truth_vs_gerber(
            export, {"actual": len(entries), "declared": len(entries),
                     "ratio": 1.0, "status": "ok"}, "ok")
        self.assertEqual(_check["status"], "fail")
        self.assertTrue(is_mismatch)
        self.assertIn("未归类", _check["reason"])

    # ------------------------------------------------------------------ #
    # bom_vs_placement 位号 join
    # ------------------------------------------------------------------ #

    def test_bom_placement_pass_when_designators_match(self) -> None:
        """两侧位号集合一致、聚合行数量相符 → pass。"""
        export = _build_aligned_export(self.tmp)
        check, is_mismatch = alignment._check_bom_vs_placement(export)
        self.assertEqual(check["status"], "pass")
        self.assertFalse(is_mismatch)

    def test_bom_missing_designator_is_fail(self) -> None:
        """BOM 有、PNP 缺位号 → fail。"""
        export = _build_aligned_export(self.tmp)
        _write_bom(export, ["C1", "C2", "C3", "R9"])
        _write_pnp(export, ["C1", "C2", "C3"])
        check, is_mismatch = alignment._check_bom_vs_placement(export)
        self.assertEqual(check["status"], "fail")
        self.assertTrue(is_mismatch)
        self.assertIn("R9", check["reason"])

    def test_bom_extra_designator_is_fail(self) -> None:
        """PNP 有、BOM 多余位号 → fail。"""
        export = _build_aligned_export(self.tmp)
        _write_bom(export, ["C1", "C2", "C3"])
        _write_pnp(export, ["C1", "C2", "C3", "U6"])
        check, is_mismatch = alignment._check_bom_vs_placement(export)
        self.assertEqual(check["status"], "fail")
        self.assertTrue(is_mismatch)
        self.assertIn("U6", check["reason"])

    def test_bom_aggregate_qty_mismatch_is_fail(self) -> None:
        """聚合行数量 ≠ 位号数 → fail。"""
        export = _build_aligned_export(self.tmp)
        bom = ["No.\tQuantity\tComment\tDesignator\tFootprint\tValue",
               "1\t3\tC\tC1,C2\tC0805\t100nF"]
        (export / "bom.csv").write_text("\n".join(bom) + "\n", encoding="utf-8")
        _write_pnp(export, ["C1", "C2", "C3"])
        check, _ = alignment._check_bom_vs_placement(export)
        self.assertEqual(check["status"], "fail")
        self.assertIn("数量 3", check["reason"])

    def test_bom_missing_pnp_is_unknown(self) -> None:
        export = _build_aligned_export(self.tmp)
        (export / "pnp.csv").unlink()
        check, is_mismatch = alignment._check_bom_vs_placement(export)
        self.assertEqual(check["status"], "unknown")
        self.assertFalse(is_mismatch)

    # ------------------------------------------------------------------ #
    # layers_vs_files 层表映射
    # ------------------------------------------------------------------ #

    def test_layers_pass_with_eprj3(self) -> None:
        """工程层表与 Gerber 文件映射一致 → pass。"""
        export = _build_aligned_export(self.tmp)
        check, is_mismatch = alignment._check_layers_vs_files(
            export, REPO_ROOT / "fixtures" / "blink" / "blink.eprj3", None)
        self.assertEqual(check["status"], "pass")
        self.assertFalse(is_mismatch)

    def test_layers_unknown_without_eprj3(self) -> None:
        export = _build_aligned_export(self.tmp)
        check, is_mismatch = alignment._check_layers_vs_files(
            export, None, "no-eprj3-index")
        self.assertEqual(check["status"], "unknown")
        self.assertFalse(is_mismatch)

    def test_layers_fail_unrecognized_gerber(self) -> None:
        """Gerber 文件映射不到工程层表 → fail。"""
        export = _build_aligned_export(self.tmp)
        (export / "gerber" / "Gerber_CustomLayer.GXX").write_text(
            "M02*\n", encoding="utf-8")
        check, is_mismatch = alignment._check_layers_vs_files(
            export, REPO_ROOT / "fixtures" / "blink" / "blink.eprj3", None)
        self.assertEqual(check["status"], "fail")
        self.assertTrue(is_mismatch)
        self.assertIn("CustomLayer", check["reason"])

    def test_layers_fail_missing_copper(self) -> None:
        """工程声明的铜层缺导出文件 → fail。"""
        export = _build_aligned_export(self.tmp)
        (export / "gerber" / "Gerber_TopLayer.GTL").unlink()
        check, is_mismatch = alignment._check_layers_vs_files(
            export, REPO_ROOT / "fixtures" / "blink" / "blink.eprj3", None)
        self.assertEqual(check["status"], "fail")
        self.assertTrue(is_mismatch)
        self.assertIn("TOP", check["reason"])

    def test_classify_gerber_by_name(self) -> None:
        c = alignment._classify_gerber_by_name
        self.assertEqual(c("Gerber_TopLayer.GTL"), "TOP")
        self.assertEqual(c("Gerber_BottomLayer.GBL"), "BOTTOM")
        self.assertEqual(c("Gerber_InnerLayer1.G1"), "INNER")
        self.assertEqual(c("Gerber_TopSilkscreenLayer.GTO"), "TOP_SILK")
        self.assertEqual(c("Gerber_BottomSilkscreenLayer.GBO"), "BOT_SILK")
        self.assertEqual(c("Gerber_TopPasteMaskLayer.GTP"), "TOP_PASTE_MASK")
        self.assertEqual(c("Gerber_BottomPasteMaskLayer.GBP"), "BOT_PASTE_MASK")
        self.assertEqual(c("Gerber_TopSolderMaskLayer.GTS"), "TOP_SOLDER_MASK")
        self.assertEqual(c("Gerber_BottomSolderMaskLayer.GBS"), "BOT_SOLDER_MASK")
        self.assertEqual(c("Gerber_BoardOutlineLayer.GKO"), "OUTLINE")
        self.assertEqual(c("Gerber_DocumentLayer.GDL"), "DOCUMENT")
        self.assertEqual(c("Gerber_DrillDrawingLayer.GDD"), "DRILL_DRAWING")
        self.assertIsNone(c("Gerber_CustomLayer.GXX"))

    def test_layers_real_kicad_auxiliary_layers(self) -> None:
        """第二组真实配对：GBP/GDL/GDD 逐文件映射到工程层表条目，不留 unknown。"""
        project = REPO_ROOT / "fixtures" / "real" / "kicad" / "kicad-project.eprj3"
        export = REPO_ROOT / "fixtures" / "real" / "kicad" / "out"
        check, is_mismatch = alignment._check_layers_vs_files(
            export, project, None)
        self.assertEqual(check["status"], "pass")
        self.assertFalse(is_mismatch)
        reason = check["reason"]
        self.assertIn("Gerber_TopLayer.GTL→TOP", reason)
        self.assertIn("Gerber_BottomLayer.GBL→BOTTOM", reason)
        self.assertIn("Gerber_TopSolderMaskLayer.GTS→TOP_SOLDER_MASK", reason)
        self.assertIn("Gerber_BottomSolderMaskLayer.GBS→BOT_SOLDER_MASK", reason)
        self.assertIn("Gerber_TopSilkscreenLayer.GTO→TOP_SILK", reason)
        self.assertIn("Gerber_BottomSilkscreenLayer.GBO→BOT_SILK", reason)
        self.assertIn("Gerber_TopPasteMaskLayer.GTP→TOP_PASTE_MASK", reason)
        self.assertIn("Gerber_BottomPasteMaskLayer.GBP→BOT_PASTE_MASK", reason)
        self.assertIn("Gerber_BoardOutlineLayer.GKO→OUTLINE", reason)
        self.assertIn("Gerber_DocumentLayer.GDL→DOCUMENT", reason)
        self.assertIn("Gerber_DrillDrawingLayer.GDD→DRILL_DRAWING", reason)
        # 映射留痕带工程层表层名（确定性对照，不靠文件名臆断身份）。
        self.assertIn("Bottom Paste Mask Layer", reason)
        self.assertIn("Document Layer", reason)


if __name__ == "__main__":
    unittest.main()
