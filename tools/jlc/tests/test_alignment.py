"""tools.jlc.alignment 单测。

在临时目录里基于 ``fixtures/blink/out`` 伪造对齐 / 缺文件 / 真值覆盖不足 /
无工程场景，覆盖新报告结构（``truth_coverage`` / ``alignment_checks`` /
``mismatches``）与状态判定：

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


def _build_aligned_export(tmp: Path) -> Path:
    """复制 blink 生产包，补齐与 Gerber 计数对齐的 pad-truth / BOM / PNP。"""
    src = REPO_ROOT / "fixtures" / "blink" / "out"
    export = tmp / "export"
    shutil.copytree(src, export)

    gerber_pads = alignment._gerber_pad_count(export)[0]
    entries = [
        {"ref": "U1", "num": str(i + 1), "net": "NET", "x": 0, "y": 0}
        for i in range(gerber_pads)
    ]
    (export / "pad-truth.json").write_text(
        json.dumps({"padCount": gerber_pads, "pads": entries}),
        encoding="utf-8",
    )

    n = 3
    bom = ["No.\tQuantity\tComment\tDesignator\tFootprint\tValue"]
    pnp = ["Designator\tDevice\tFootprint"]
    for i in range(n):
        bom.append(f"{i + 1}\t1\tC{i + 1}\tC{i + 1}\tC0805\t100nF")
        pnp.append(f"C{i + 1}\tC0805\tC0805")
    (export / "bom.csv").write_text("\n".join(bom) + "\n", encoding="utf-8")
    (export / "pnp.csv").write_text("\n".join(pnp) + "\n", encoding="utf-8")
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

    def test_partial_when_unknowns_no_mismatch(self) -> None:
        """缺可选数据 / 格式受限导致 unknown，但无 mismatch → partial，退出 0。"""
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
        self.assertEqual(checks["bom_vs_placement"]["status"], "unknown")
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

    def test_pads_count_mismatch_not_treated_as_mismatch(self) -> None:
        """真值可用但计数不等：口径不可比 → unknown，不进 mismatches。"""
        export = _build_aligned_export(self.tmp)
        truth = {
            "padCount": 1,
            "pads": [{"ref": "X1", "num": "1", "net": "N", "x": 0, "y": 0}],
        }
        (export / "pad-truth.json").write_text(
            json.dumps(truth), encoding="utf-8")
        code, report = self._run(REPO_ROOT / "fixtures" / "blink", export)

        self.assertEqual(code, 0)
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["mismatches"], [])
        pads = self._by_check(report)["pads_truth_vs_gerber"]
        self.assertEqual(pads["status"], "unknown")
        self.assertIsNotNone(pads["right"]["value"])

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
        self.assertIn("未找到 .eprj3", checks["eprj3_parse"]["reason"])

    def test_report_schema_self_check_reports_errors(self) -> None:
        # 手造一份缺字段的报告，确认自检能报错（而不是永远返回空）。
        bad = {"schema_version": "1.0.0", "status": "aligned"}
        errors = alignment.validate_report(bad)
        self.assertTrue(errors)
        self.assertTrue(any("missing" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
