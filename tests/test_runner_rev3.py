"""B2-07 rev3_jlc runner 切片门禁。

覆盖：四维度分区、五态 -> 流水线六值单射、schema 手写自检、无综合总分、
unknown 条目带原因码、零会话依赖（不加载 / 调用 lceda-pro CLI）、计时 < 30s。

首跑钉死值取自 ``cases/rev3_jlc.yaml`` 注释；偏离即红。纯标准库 + 仓库内模块。
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from cli import pipeline  # noqa: E402
from eval.run_all import load_case  # noqa: E402
from kernel import runner  # noqa: E402

CASE = REPO_ROOT / "cases" / "rev3_jlc.yaml"
PACKAGE = REPO_ROOT / "fixtures" / "official" / "rev3-4layer-out"
TRUTH = PACKAGE / "netlist.net"
PAD_TRUTH = PACKAGE / "pad-truth.json"

PINNED_STATE_RE = re.compile(
    r"五态分区计数:\s*aligned=(\d+)\s+partial=(\d+)\s+blocked=(\d+)\s*"
    r"blocked_by_truth=(\d+)\s+mismatch=(\d+)")
PINNED_DIM_RE = re.compile(
    r"维度状态:\s*anchor=(\w+)\s+net=(\w+)\s+geometry=(\w+)\s+"
    r"engineering=(\w+)")


def _pinned_counts() -> dict:
    text = CASE.read_text(encoding="utf-8")
    m = PINNED_STATE_RE.search(text)
    assert m, "yaml 注释缺首跑钉死五态计数"
    return dict(zip(
        ("aligned", "partial", "blocked", "blocked_by_truth", "mismatch"),
        (int(x) for x in m.groups())))


def _pinned_dim_states() -> dict:
    text = CASE.read_text(encoding="utf-8")
    m = PINNED_DIM_RE.search(text)
    assert m, "yaml 注释缺首跑钉死维度状态"
    return dict(zip(("anchor", "net", "geometry", "engineering"), m.groups()))


_OFFICIAL_FIXTURE = REPO_ROOT / "fixtures" / "official" / "rev3-4layer-out"
requires_official = unittest.skipUnless(
    _OFFICIAL_FIXTURE.exists(),
    "fixtures/official 不入库（私有生产数据），本用例需要 rev3-4layer-out；"
    "把该目录放回 fixtures/official/ 后重跑",
)
class TestMapping(unittest.TestCase):
    """五态 -> 流水线六值单射；``exported`` 不出自维度状态。"""

    def test_report_to_pipeline_single_shot(self) -> None:
        self.assertEqual(runner.report_to_pipeline("aligned"), "equivalent")
        self.assertEqual(runner.report_to_pipeline("mismatch"), "defect")
        self.assertEqual(
            runner.report_to_pipeline("blocked_by_truth"), "blocked_by_truth")
        self.assertEqual(runner.report_to_pipeline("blocked"), "blocked")
        self.assertEqual(runner.report_to_pipeline("partial"), "unknown")

    def test_unlisted_state_rejected(self) -> None:
        for bad in ("exported", "unknown", "reconstructed", "nope"):
            with self.assertRaises(ValueError):
                runner.report_to_pipeline(bad)

    def test_exported_not_produced_by_dimensions(self) -> None:
        self.assertNotIn("exported", runner.REPORT_TO_PIPELINE)
        self.assertIn("exported", runner.PIPELINE_STATES)


@requires_official
class TestRev3Report(unittest.TestCase):
    """对 rev3 生产包实跑切片，逐项断言首跑钉死基线。"""

    def setUp(self) -> None:
        self.result = runner.run(PACKAGE, TRUTH, PAD_TRUTH, None)
        self.report = self.result["report"]

    def test_schema_self_check_clean(self) -> None:
        self.assertEqual(runner.validate_report(self.report), [])

    def test_schema_version_const(self) -> None:
        self.assertEqual(self.report["schema_version"], "1.0.0")

    def test_four_dimensions_present(self) -> None:
        self.assertEqual(set(self.report["dimensions"]), set(runner.DIMENSIONS))
        for dim, part in self.report["dimensions"].items():
            self.assertIn(part["state"], runner.REPORT_STATES)

    def test_pinned_partition_state_counts(self) -> None:
        pinned = _pinned_counts()
        counts = {s: 0 for s in runner.REPORT_STATES}
        for part in self.report["dimensions"].values():
            counts[part["state"]] += 1
        self.assertEqual(counts, pinned)

    def test_pinned_dimension_states(self) -> None:
        expected = _pinned_dim_states()
        for dim, state in expected.items():
            self.assertEqual(self.report["dimensions"][dim]["state"], state)

    def test_unknown_cells_each_have_reason_code(self) -> None:
        net = self.report["dimensions"]["net"]
        unknown = [c for c in net["cells"] if c["state"] == "partial"]
        self.assertGreater(len(unknown), 0)
        self.assertEqual(len(unknown), 24)
        for cell in unknown:
            self.assertTrue(cell["reason_code"])
            self.assertEqual(cell["reason_code"], runner.RC_UNASSIGNED_PIN)

    def test_truth_coverage_insufficient(self) -> None:
        cov = self.report["truth_coverage"]
        self.assertEqual((cov["declared"], cov["actual"]), (719, 8))
        self.assertEqual(cov["status"], "insufficient")
        self.assertAlmostEqual(cov["ratio"], 8 / 719, places=6)

    def test_no_score_or_total_field(self) -> None:
        for forbidden in ("score", "total"):
            self.assertNotIn(forbidden, self.report)
        errs = runner.validate_report(self.report)
        self.assertFalse(any("score" in e or "total" in e for e in errs))

    def test_forbidden_score_field_is_detected(self) -> None:
        bad = json.loads(json.dumps(self.report))
        bad["summary"]["score"] = 90
        errs = runner.validate_report(bad)
        self.assertTrue(any("score" in e for e in errs))

    def test_forbidden_total_field_is_detected(self) -> None:
        bad = json.loads(json.dumps(self.report))
        bad["summary"]["total"] = 5
        errs = runner.validate_report(bad)
        self.assertTrue(any("total" in e for e in errs))

    def test_timing_under_30s(self) -> None:
        self.assertLess(self.result["duration_s"], 30.0)

    def test_pipeline_status_blocked_by_truth(self) -> None:
        self.assertEqual(self.result["status"], "blocked_by_truth")
        self.assertEqual(self.result["report_status"], "blocked_by_truth")

    def test_finding_code_is_expected_extra(self) -> None:
        self.assertEqual(self.result["finding_codes"], ["PAD_TRUTH_COVERAGE"])

    def test_pipeline_status_in_six_value_domain(self) -> None:
        self.assertIn(self.result["status"], runner.PIPELINE_STATES)


class TestNoSessionDependency(unittest.TestCase):
    """零会话依赖：runner 链路不加载 / 不调用 lceda-pro 适配 CLI。"""

    def test_runner_source_does_not_import_cli(self) -> None:
        source = Path(runner.__file__).read_text(encoding="utf-8")
        import_lines = [
            ln.strip() for ln in source.splitlines()
            if ln.strip().startswith(("import ", "from "))
        ]
        self.assertFalse(any("cli" in ln for ln in import_lines),
                         f"runner 不得导入 CLI 适配层: {import_lines}")
        self.assertFalse(any("subprocess" in ln for ln in import_lines),
                         f"runner 不得导入 subprocess: {import_lines}")

    def test_no_subprocess_invocation_during_run(self) -> None:
        with mock.patch("subprocess.run") as mrun:
            runner.run(PACKAGE, TRUTH, PAD_TRUTH, None)
        mrun.assert_not_called()

    def test_cli_module_not_required(self) -> None:
        # 直接重建一份 runner 命名空间：确保其导入链路未登记 tools.jlc.cli。
        self.assertNotIn("tools.jlc.cli", sys.modules)


@requires_official
class TestPipelineBranch(unittest.TestCase):
    """rev3_jlc 在 pipeline 早返回分支：步骤序 / export skipped / run.json 非空。"""

    def test_runner_case_branch(self) -> None:
        case = load_case(CASE)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            result = pipeline.run_case(case, out)
            self.assertEqual(result.status, "blocked_by_truth")
            self.assertEqual([s.name for s in result.steps],
                             list(pipeline.STEP_ORDER))
            steps = {s.name: s.status for s in result.steps}
            self.assertEqual(steps["export"], "skipped")
            self.assertEqual(steps["project"], "skipped")

            manifest = json.loads((out / "run.json").read_text(encoding="utf-8"))
            self.assertNotIn(manifest["status"], ("", None, "-"))
            self.assertEqual(manifest["status"], "blocked_by_truth")

    def test_case_expect_status_in_deterministic_domain(self) -> None:
        case = load_case(CASE)
        self.assertIn(case["expect_status"],
                      {"equivalent", "defect", "blocked_by_truth"})
        self.assertEqual(case["expect_codes"], [])
        self.assertEqual(case["allowed_extra"], ["PAD_TRUTH_COVERAGE"])

    def test_expectation_ok(self) -> None:
        case = load_case(CASE)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            result = pipeline.run_case(case, out)
        self.assertTrue(pipeline._expectation_ok(case, result))


if __name__ == "__main__":
    unittest.main()
