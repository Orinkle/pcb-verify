"""tools.jlc.alignment 单测。

在临时目录里基于 ``fixtures/blink/out`` 伪造对齐 / 缺文件 / 坏真值 / 无工程
场景，覆盖：

- aligned 场景全部可比检查通过，退出码 0；
- 缺 netlist.net → required_files fail，顶层 blocked，退出码 3；
- pad-truth JSON 损坏 / 计数不符 → 对应检查 fail，顶层 mismatch，退出码 1；
- 无 .eprj3 → eprj3_parse / netlist_nets 记 unknown，不伪造；
- 报告通过手写 schema 字段自检。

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
    """复制 blink 生产包，并补齐与 Gerber 计数对齐的 pad-truth / BOM / PNP。"""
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
        return {c["id"]: c for c in report["checks"]}

    def test_aligned_scenario(self) -> None:
        export = _build_aligned_export(self.tmp)
        out = self.tmp / "report.json"
        code, report = self._run(REPO_ROOT / "fixtures" / "blink", export, out)

        self.assertEqual(code, 0)
        self.assertEqual(report["status"], "aligned")
        self.assertEqual(report["summary"]["fail"], 0)
        self.assertEqual(alignment.validate_report(report), [])
        self.assertTrue(out.is_file())

        checks = self._by_check(report)
        self.assertEqual(checks["required_files"]["status"], "pass")
        self.assertEqual(checks["pads_truth_vs_gerber"]["status"], "pass")
        self.assertEqual(
            checks["pads_truth_vs_gerber"]["left"]["value"],
            checks["pads_truth_vs_gerber"]["right"]["value"],
        )
        self.assertEqual(checks["bom_vs_placement"]["status"], "pass")
        # Gerber 不可推导网络数：固定 unknown，不得用焊盘数冒充。
        self.assertEqual(checks["netlist_vs_gerber_nets"]["status"], "unknown")
        self.assertIn("RS-274X", checks["netlist_vs_gerber_nets"]["reason"])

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

    def test_bad_pad_truth_is_fail(self) -> None:
        export = _build_aligned_export(self.tmp)
        (export / "pad-truth.json").write_text("{broken json", encoding="utf-8")
        code, report = self._run(REPO_ROOT / "fixtures" / "blink", export)

        self.assertEqual(code, 1)
        self.assertEqual(report["status"], "mismatch")
        checks = self._by_check(report)
        self.assertEqual(checks["pads_truth_vs_gerber"]["status"], "fail")
        self.assertIn("解析失败", checks["pads_truth_vs_gerber"]["reason"])

    def test_pad_count_mismatch_is_fail(self) -> None:
        export = _build_aligned_export(self.tmp)
        truth = {
            "padCount": 1,
            "pads": [{"ref": "X1", "num": "1", "net": "N", "x": 0, "y": 0}],
        }
        (export / "pad-truth.json").write_text(
            json.dumps(truth), encoding="utf-8")
        code, report = self._run(REPO_ROOT / "fixtures" / "blink", export)

        self.assertEqual(code, 1)
        checks = self._by_check(report)
        self.assertEqual(checks["pads_truth_vs_gerber"]["status"], "fail")
        self.assertEqual(checks["pads_truth_vs_gerber"]["left"]["value"], 1)
        self.assertIsNotNone(checks["pads_truth_vs_gerber"]["right"]["value"])

    def test_no_eprj3_is_unknown(self) -> None:
        export = _build_aligned_export(self.tmp)
        # project 指向导出目录本身，目录下没有 .eprj3。
        code, report = self._run(export, export)
        self.assertEqual(code, 0)
        self.assertEqual(report["status"], "aligned")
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
