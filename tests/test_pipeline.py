"""六步薄 runner 自测：状态口径、case 断言、解释层不越权、端到端两条 case。"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from agents.validate import run_validation  # noqa: E402
from cli import explain, pipeline  # noqa: E402
from eval.run_all import load_case  # noqa: E402
from kernel.policy import load_policy  # noqa: E402
from providers.base import MockProvider  # noqa: E402

CASES = REPO_ROOT / "cases"


def _finding(fid: str, code: str, severity: str, coords=None) -> dict:
    return {
        "schema_version": "1.0.0",
        "finding_id": fid,
        "fingerprint": f"{abs(hash(fid)) & 0xFFFFFFFFFFFFFFFF:016x}",
        "code": code,
        "detector": "kernel.equivalence",
        "layer": "multi",
        "severity": severity,
        "evidence": {
            "source_files": ["Gerber_TopLayer.GTL"],
            "coordinates_mm": coords or [{"x": 1.27, "y": 3.81, "role": "pad"}],
            "counts": {"expected": 3, "rebuilt": 4},
            "note": "unit-test",
        },
    }


class TestGateStatus(unittest.TestCase):
    def test_equivalent(self) -> None:
        verdict = {"verdict": "equivalent", "checks": [
            {"id": "pad_truth_coverage", "status": "pass"}]}
        self.assertEqual(pipeline.gate_status(verdict), "equivalent")

    def test_defect(self) -> None:
        verdict = {"verdict": "not_equivalent", "checks": [
            {"id": "pad_truth_coverage", "status": "pass"}]}
        self.assertEqual(pipeline.gate_status(verdict), "defect")

    def test_truth_insufficient_wins_over_defect(self) -> None:
        verdict = {"verdict": "not_equivalent", "checks": [
            {"id": "pad_truth_coverage", "status": "fail"}]}
        self.assertEqual(pipeline.gate_status(verdict), "blocked_by_truth")

    def test_unsupported_is_blocked(self) -> None:
        verdict = {"verdict": "unsupported", "checks": []}
        self.assertEqual(pipeline.gate_status(verdict), "blocked")


class TestCaseFiles(unittest.TestCase):
    def test_three_cases_load(self) -> None:
        ids = sorted(p.stem for p in CASES.glob("*.yaml"))
        self.assertEqual(ids, ["294_blocked_by_truth", "M3_missing_via", "baseline", "real-kicad", "rev3_jlc"])

    def test_expectations(self) -> None:
        expected = {
            "baseline": "equivalent",
            "M3_missing_via": "defect",
            "294_blocked_by_truth": "blocked_by_truth",
        }
        for case_id, status in expected.items():
            case = load_case(CASES / f"{case_id}.yaml")
            self.assertEqual(case["expect_status"], status)
        m3 = load_case(CASES / "M3_missing_via.yaml")
        self.assertEqual(m3["expect_codes"], ["MISSING_VIA"])

    def test_env_expansion_and_skip(self) -> None:
        case_path = CASES / "294_blocked_by_truth.yaml"
        case = load_case(case_path)
        with mock.patch.dict("os.environ", {"PCB_VERIFY_OFFICIAL": "/tmp/x"}):
            self.assertEqual(pipeline._expand(case["package"]), "/tmp/x")
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertTrue(pipeline._unresolved(pipeline._expand(case["package"])))


class TestExplainer(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = load_policy(None)
        self.l0 = [
            _finding("F000001", "MISSING_VIA", "blocker"),
            _finding("F000002", "DANGLING_TRACK", "important"),
            _finding("F000003", "PAD_TRUTH_COVERAGE", "blocker",
                     coords=[]),
        ]

    def test_l1_and_l2_pass_validators(self) -> None:
        l1 = explain.build_l1(self.l0, policy=self.policy)
        l2 = explain.build_l2(l1, explain.rule_attributions(l1))
        self.assertEqual(run_validation(self.l0, l1, policy=self.policy,
                                        round_no=1, layer="l1"), [])
        self.assertEqual(run_validation(l1, l2, policy=self.policy,
                                        round_no=1, layer="l2"), [])

    def test_severity_never_downgraded(self) -> None:
        downgraded = [_finding("F000001", "OPEN_CIRCUIT", "nit")]
        l1 = explain.build_l1(downgraded, policy=self.policy)
        self.assertEqual(l1[0]["severity"], "blocker")

    def test_l0_fields_untouched(self) -> None:
        l2 = explain.build_l2(
            explain.build_l1(self.l0, policy=self.policy),
            explain.rule_attributions(self.l0))
        for before, after in zip(self.l0, l2):
            for key in ("code", "evidence", "detector", "fingerprint",
                        "finding_id", "schema_version"):
                self.assertEqual(before[key], after[key])
        self.assertFalse(any("verdict" in item for item in l2))

    def test_no_findings_is_empty(self) -> None:
        self.assertEqual(explain.build_l1([], policy=self.policy), [])

    def test_model_reply_is_used_only_for_wording(self) -> None:
        reply = json.dumps([
            {"finding_id": f["finding_id"],
             "attribution": "证据不足，待人工复核。",
             "suggested_fix": "人工核对后再改。"}
            for f in self.l0
        ])
        l1 = explain.build_l1(self.l0, policy=self.policy,
                              provider="deepseek", model="deepseek-chat-2026-11")
        with mock.patch("providers.get_provider",
                        return_value=MockProvider(reply=reply)):
            attributions = explain.model_attributions(
                l1, provider_name="deepseek", model="deepseek-chat-2026-11")
        self.assertEqual(len(attributions), len(l1))
        l2 = explain.build_l2(l1, attributions)
        self.assertEqual(run_validation(l1, l2, policy=self.policy,
                                        round_no=1, layer="l2"), [])

    def test_model_inventing_finding_is_rejected(self) -> None:
        reply = json.dumps([{"finding_id": "F999999",
                             "attribution": "x", "suggested_fix": "y"}])
        with mock.patch("providers.get_provider",
                        return_value=MockProvider(reply=reply)):
            with self.assertRaises(explain.ExplainError):
                explain.model_attributions(self.l0, provider_name="mock",
                                           model="rules-2026-12")


class TestExpectation(unittest.TestCase):
    def _result(self, status: str, codes, failed=False) -> pipeline.RunResult:
        result = pipeline.RunResult(case_id="x", status=status)
        result.finding_codes = sorted(codes)
        if failed:
            result.steps.append(pipeline.Step("l0", "failed", "boom"))
        return result

    def test_status_match(self) -> None:
        case = {"expect_status": "defect", "expect_codes": ["MISSING_VIA"],
                "allowed_extra": ["OPEN_CIRCUIT"]}
        self.assertTrue(pipeline._expectation_ok(
            case, self._result("defect", ["MISSING_VIA", "OPEN_CIRCUIT"])))

    def test_unplanned_code_fails(self) -> None:
        case = {"expect_status": "defect", "expect_codes": ["MISSING_VIA"],
                "allowed_extra": []}
        self.assertFalse(pipeline._expectation_ok(
            case, self._result("defect", ["MISSING_VIA", "SHORT_CIRCUIT"])))

    def test_missing_code_fails(self) -> None:
        case = {"expect_status": "defect", "expect_codes": ["MISSING_VIA"]}
        self.assertFalse(pipeline._expectation_ok(
            case, self._result("defect", ["OPEN_CIRCUIT"])))

    def test_failed_step_fails(self) -> None:
        case = {"expect_status": "equivalent"}
        self.assertFalse(pipeline._expectation_ok(
            case, self._result("equivalent", [], failed=True)))


class TestPipelineEndToEnd(unittest.TestCase):
    def test_baseline_case(self) -> None:
        case = load_case(CASES / "baseline.yaml")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            result = pipeline.run_case(case, out)
            self.assertEqual(result.status, "equivalent")
            self.assertTrue((out / "report.md").is_file())
            self.assertTrue((out / "l0" / "verdict.json").is_file())
            manifest = json.loads((out / "run.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["status"], "equivalent")
            names = [step["name"] for step in manifest["steps"]]
            self.assertEqual(names, list(pipeline.STEP_ORDER))
            report = (out / "report.md").read_text(encoding="utf-8")
            self.assertIn("口径与边界", report)
            self.assertIn("核验通过不等于可投产", report)

    def test_m3_case_hits_defect(self) -> None:
        case = load_case(CASES / "M3_missing_via.yaml")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            result = pipeline.run_case(case, out)
            self.assertEqual(result.status, "defect")
            self.assertIn("MISSING_VIA", result.finding_codes)
            l0 = json.loads((out / "l0" / "findings.json").read_text(encoding="utf-8"))
            l2 = json.loads((out / "l2.json").read_text(encoding="utf-8"))
            self.assertEqual(len(l2), len(l0))
            self.assertTrue(all(item.get("attribution") for item in l2))
            self.assertTrue(all(item.get("suggested_fix") for item in l2))


class TestReviewRound2RealExecution(unittest.TestCase):
    """round2 真实执行留痕 / diff-only 越权拒绝 / 默认轮次行为不变的回归。

    与 ``test_pipeline_loop.py`` 的编排层用例互补：这里盯住 runner 落盘结果
    （validate-round2 不得落到 skipped、越权 rc=1、默认 run.json 键集合）。
    """

    def setUp(self) -> None:
        self.policy = load_policy(None)
        self.l0 = [
            _finding("F000001", "MISSING_VIA", "blocker"),
            _finding("F000002", "DANGLING_TRACK", "important"),
        ]

    def _seed_round1(self, out: Path) -> None:
        (out / "l0").mkdir(parents=True, exist_ok=True)
        pipeline._write_json(out / "l0" / "findings.json", self.l0)
        l1 = explain.build_l1(self.l0, policy=self.policy)
        pipeline._write_json(out / "l1.json", l1)
        l2 = explain.build_l2(l1, explain.rule_attributions(l1))
        pipeline._write_json(out / "l2.json", l2)

    def test_round2_real_execution_not_skipped(self) -> None:
        """复审产物合规：validate-round2 真实执行并 ok，不允许记成 skipped。"""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            self._seed_round1(out)

            l1r2 = explain.build_l1(self.l0, policy=self.policy, round_no=2)
            l1r2[0]["rationale"] = (
                "复审后补充的长依据：坐标与文件证据链闭合，维持原定级不下调。")
            l2r2 = explain.build_l2(l1r2, explain.rule_attributions(l1r2))
            (out / "round2").mkdir()
            pipeline._write_json(out / "round2" / "l1.json", l1r2)
            pipeline._write_json(out / "round2" / "l2.json", l2r2)

            result = pipeline.RunResult(case_id="r2-real")
            pipeline.step_validate(out, result, rounds=2, diff_only=True)

            step = result.step("validate-round2")
            self.assertNotEqual(step.status, "skipped")
            self.assertEqual(step.status, "ok")
            self.assertEqual(step.exit_code, 0)
            log = (out / "round2" / "validate.log").read_text(encoding="utf-8")
            self.assertIn("[round2/L1] rc=0", log)
            self.assertIn("[round2/L2] rc=0", log)

    def test_diff_only_overreach_is_rejected(self) -> None:
        """白名单外 finding 被改：校验器拒绝，runner 记 failed、rc=1。"""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            self._seed_round1(out)

            l1r2 = explain.build_l1(self.l0, policy=self.policy, round_no=2)
            l1r2[1]["rationale"] = (
                "复审后给 F000002 补写的另一长依据，字数足以通过下限校验。")
            (out / "round2").mkdir()
            pipeline._write_json(out / "round2" / "l1.json", l1r2)

            result = pipeline.RunResult(case_id="r2-overreach")
            pipeline.step_validate(out, result, rounds=2, diff_only=True,
                                  changed_ids="F000001")

            step = result.step("validate-round2")
            self.assertEqual(step.status, "failed")
            self.assertEqual(step.exit_code, 1)
            log = (out / "round2" / "validate.log").read_text(encoding="utf-8")
            self.assertIn("DIFF_ONLY_VIOLATION", log)
            self.assertIn("F000002", log)

    def test_default_round1_behavior_unchanged(self) -> None:
        """不传新参数：步骤顺序与 run.json 键集合与基线口径一致。"""
        case = load_case(CASES / "baseline.yaml")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            result = pipeline.run_case(case, out)

            self.assertEqual(result.status, "equivalent")
            self.assertEqual([s.name for s in result.steps],
                             list(pipeline.STEP_ORDER))

            manifest = json.loads((out / "run.json").read_text(encoding="utf-8"))
            self.assertNotIn("review", manifest)
            self.assertEqual(set(manifest.keys()), {
                "schema", "case", "started_at", "finished_at", "duration_s",
                "status", "l0_verdict", "l0_exit_code", "explainer", "steps",
                "outputs", "python",
            })


if __name__ == "__main__":
    unittest.main()
