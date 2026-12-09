"""W5 eval 回归自测：用例矩阵解析、基线等价、变异体命中期望 code、指纹可复现。

只跑本模块::

    python3 -m unittest tests.test_eval -v
"""

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from eval import run_all  # noqa: E402


def _load_by_id() -> dict:
    cases = [run_all.load_case(p) for p in sorted(run_all.CASES_DIR.glob("*.yaml"))]
    return {c["id"]: c for c in cases}


class TestCaseMatrix(unittest.TestCase):
    def test_matrix_parses(self) -> None:
        by_id = _load_by_id()
        self.assertEqual(
            set(by_id),
            {
                "baseline",
                "M1_open_circuit",
                "M2_short",
                "M3_missing_via",
                "M3_missing_via_real",
                "M4_missing_pad",
            },
        )
        for case in by_id.values():
            self.assertTrue(case["package"])
            self.assertIn(
                case["expect_verdict"],
                ["equivalent", "not_equivalent", "blocked", "unsupported"],
            )

    def test_inline_list_reader(self) -> None:
        self.assertEqual(
            run_all._split_inline_list("[A, B ,C]"), ["A", "B", "C"]
        )


class TestBaseline(unittest.TestCase):
    def test_baseline_equivalent_no_findings(self) -> None:
        by_id = _load_by_id()
        result = run_all.evaluate_case(by_id["baseline"])
        self.assertTrue(result.passed, result.notes)
        self.assertEqual(result.verdict, "equivalent")
        self.assertEqual(result.actual, [])


class TestMutants(unittest.TestCase):
    EXPECTED = {
        "M1_open_circuit": "OPEN_CIRCUIT",
        "M2_short": "SHORT_CIRCUIT",
        "M3_missing_via": "MISSING_VIA",
        "M4_missing_pad": "MISSING_PAD",
    }

    def test_mutants_hit_expected_code(self) -> None:
        by_id = _load_by_id()
        for mid, code in self.EXPECTED.items():
            result = run_all.evaluate_case(by_id[mid])
            self.assertIn(code, result.actual, f"{mid}: {result.notes}")
            self.assertTrue(
                result.passed,
                f"{mid}: missing={result.missing} "
                f"unexpected={result.unexpected} {result.notes}",
            )

    def test_fingerprints_repeat_across_runs(self) -> None:
        by_id = _load_by_id()
        for mid in self.EXPECTED:
            first = run_all.evaluate_case(by_id[mid])
            second = run_all.evaluate_case(by_id[mid])
            fp_first = sorted(f["fingerprint"] for f in first.findings)
            fp_second = sorted(f["fingerprint"] for f in second.findings)
            self.assertEqual(fp_first, fp_second, mid)


if __name__ == "__main__":
    unittest.main()
