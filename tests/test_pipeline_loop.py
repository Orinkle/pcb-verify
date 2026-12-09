"""多轮审核 loop 自测：复审通过 / diff-only 越权拒绝 / 输入缺失 skipped / 默认不变。

覆盖 ``cli.pipeline`` 第 2/3 轮接线：runner 只校验已落盘的修订产物，输入缺失
记 skipped 并写明原因；不传新参数时首轮行为、run.json 字段与步骤顺序不变。
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from cli import explain, pipeline  # noqa: E402
from eval.run_all import load_case  # noqa: E402
from kernel.policy import load_policy  # noqa: E402

CASES = REPO_ROOT / "cases"


def _finding(fid: str, code: str, severity: str) -> dict:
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
            "coordinates_mm": [{"x": 1.27, "y": 3.81, "role": "pad"}],
            "counts": {"expected": 3, "rebuilt": 4},
            "note": "unit-test",
        },
    }


class TestReviewLoop(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = load_policy(None)
        self.l0 = [
            _finding("F000001", "MISSING_VIA", "blocker"),
            _finding("F000002", "DANGLING_TRACK", "important"),
        ]

    def _seed_round1(self, out: Path) -> tuple:
        """铺出首轮 L0 findings / L1 / L2 产物，等价于 step_explain 的落盘结果。"""
        (out / "l0").mkdir(parents=True, exist_ok=True)
        pipeline._write_json(out / "l0" / "findings.json", self.l0)
        l1 = explain.build_l1(self.l0, policy=self.policy)
        pipeline._write_json(out / "l1.json", l1)
        l2 = explain.build_l2(l1, explain.rule_attributions(l1))
        pipeline._write_json(out / "l2.json", l2)
        return l1, l2

    def test_round2_pass_with_diff_only_auto_ids(self) -> None:
        """复审产物合规：L1/L2 都过 --round 2 --diff-only 校验，rc=0。"""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            self._seed_round1(out)

            l1r2 = explain.build_l1(self.l0, policy=self.policy, round_no=2)
            l2r2 = explain.build_l2(l1r2, explain.rule_attributions(l1r2))
            (out / "round2").mkdir()
            pipeline._write_json(out / "round2" / "l1.json", l1r2)
            pipeline._write_json(out / "round2" / "l2.json", l2r2)

            result = pipeline.RunResult(case_id="loop-test")
            pipeline.step_validate(out, result, rounds=2, diff_only=True)

            step = result.step("validate-round2")
            self.assertEqual(step.status, "ok")
            self.assertEqual(step.exit_code, 0)
            log = (out / "round2" / "validate.log").read_text(encoding="utf-8")
            self.assertIn("[round2/L1] rc=0", log)
            self.assertIn("[round2/L2] rc=0", log)
            self.assertIn("diff_only=True", log)
            # 自动比对上一轮快照，两条 finding 的 llm.round 都发生了变化。
            self.assertIn("F000001", log)
            self.assertIn("F000002", log)

    def test_diff_only_rejects_change_outside_whitelist(self) -> None:
        """未列入 --changed-ids 的 finding 被改：校验器拒绝，runner 记 failed。"""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            self._seed_round1(out)

            l1r2 = explain.build_l1(self.l0, policy=self.policy, round_no=2)
            # F000002 改了 rationale，但白名单只放 F000001。
            l1r2[1]["rationale"] = "复审后补充的另一长依据，字数足以通过下限校验。"
            (out / "round2").mkdir()
            pipeline._write_json(out / "round2" / "l1.json", l1r2)

            result = pipeline.RunResult(case_id="loop-test")
            pipeline.step_validate(
                out, result, rounds=2, diff_only=True,
                changed_ids="F000001")

            step = result.step("validate-round2")
            self.assertEqual(step.status, "failed")
            self.assertEqual(step.exit_code, 1)
            log = (out / "round2" / "validate.log").read_text(encoding="utf-8")
            self.assertIn("DIFF_ONLY_VIOLATION", log)
            self.assertIn("F000002", log)
            # L2 产物本轮缺失，单独记 skipped，不静默通过。
            self.assertIn("[round2/L2] skipped", log)

    def test_missing_round_inputs_are_skipped_with_reason(self) -> None:
        """第 2/3 轮输入不存在：记 skipped + 原因，不算 ok、不算 failed。"""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            self._seed_round1(out)

            result = pipeline.RunResult(case_id="loop-test")
            pipeline.step_validate(out, result, rounds=3, diff_only=True)

            r2 = result.step("validate-round2")
            r3 = result.step("validate-round3")
            self.assertEqual(r2.status, "skipped")
            self.assertEqual(r3.status, "skipped")
            self.assertIsNone(r2.exit_code)
            self.assertIn("缺失", r2.detail)
            self.assertIn("修订上游尚未接入", r2.detail)
            self.assertEqual(result.failed(), [])

            log2 = (out / "round2" / "validate.log").read_text(encoding="utf-8")
            self.assertIn("[round2/L1] skipped", log2)
            self.assertIn("[round2/L2] skipped", log2)
            self.assertIn("round2/l1.json", log2)
            log3 = (out / "round3" / "validate.log").read_text(encoding="utf-8")
            self.assertIn("[round3/L1] skipped", log3)

    def test_default_run_unchanged(self) -> None:
        """不传新参数：步骤顺序、run.json 字段、validate.log 与基线口径一致。"""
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
            validate_log = (out / "validate.log").read_text(encoding="utf-8")
            self.assertNotIn("round2", validate_log)
            self.assertNotIn("round3", validate_log)
            self.assertIn("[L1] rc=0", validate_log)

    def test_manifest_records_review_only_when_rounds_gt_1(self) -> None:
        """--rounds 2 时 run.json 才追加 review 块；缺失输入仍如实记 skipped。"""
        case = load_case(CASES / "M3_missing_via.yaml")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            result = pipeline.run_case(case, out, review_rounds=2,
                                       diff_only=True)
            self.assertEqual(result.status, "defect")
            manifest = json.loads((out / "run.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["review"], {
                "rounds": 2,
                "diff_only": True,
                "changed_ids": [],
            })
            r2 = result.step("validate-round2")
            self.assertEqual(r2.status, "skipped")

    def test_help_lists_new_loop_flags(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            with self.assertRaises(SystemExit) as ctx:
                pipeline.main(["--help"])
        self.assertEqual(ctx.exception.code, 0)
        help_text = buf.getvalue()
        self.assertIn("--rounds", help_text)
        self.assertIn("--diff-only", help_text)
        self.assertIn("--changed-ids", help_text)


if __name__ == "__main__":
    unittest.main()
