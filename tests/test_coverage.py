"""真值覆盖率（pad-truth coverage）与 Mode B 无真值计数降级自测。"""

import unittest

from kernel import equivalence
from kernel.equivalence import Truth
from kernel.model import BuildResult, NetGroup, PadRef

VIEW = {
    "mode": "observe",
    "tolerance": {"endpoint_snap": 0.02, "track_join": 0.02,
                  "track_over_pad": 0.02, "non_orthogonal": 0.001},
    "checks": ["pad_count", "multi_pin_net_count", "net_size_distribution",
               "net_name_unique_mapping", "pad_net_assignment"],
    "require_unique_mapping": True,
    "non_orthogonal_enabled": False,
    "severity_floor": [
        {"codes": ["OPEN_CIRCUIT", "SHORT_CIRCUIT", "MISSING_VIA", "MISSING_PAD",
                   "PAD_COUNT_MISMATCH", "MULTI_PIN_NET_COUNT_MISMATCH",
                   "NET_SIZE_DISTRIBUTION_MISMATCH", "AMBIGUOUS_NET_MAPPING",
                   "PAD_NET_ASSIGNMENT_MISMATCH", "PAD_TRUTH_COVERAGE",
                   "INTERNAL_ERROR"], "floor": "blocker"},
        {"codes": ["NON_ORTHOGONAL_TRACK", "DANGLING_TRACK"], "floor": "important"},
        {"codes": ["UNRESOLVED_APERTURE", "DRILL_HIT_UNMATCHED",
                   "DRILL_FEATURE_UNSUPPORTED",
                   "POUR_GEOMETRY_UNSUPPORTED"], "floor": "blocker"},
    ],
}


def _truth(declared=None, source=None) -> Truth:
    return Truth(
        nets={"CTRL": ["J1.1", "R1.1"], "GND": ["J1.2", "D1.2"],
              "LED_A": ["R1.2", "D1.1"]},
        pin_net={"J1.1": "CTRL", "R1.1": "CTRL", "J1.2": "GND", "D1.2": "GND",
                 "R1.2": "LED_A", "D1.1": "LED_A"},
        pad_truth={
            "J1.1": ("CTRL", 1.27, 3.81), "R1.1": ("CTRL", 5.3426, 3.81),
            "J1.2": ("GND", 3.81, 3.81), "D1.2": ("GND", 8.1001, 3.81),
            "R1.2": ("LED_A", 6.8494, 3.81), "D1.1": ("LED_A", 9.6799, 3.81),
        },
        has_pad_truth=True,
        pad_truth_declared=declared,
        pad_truth_source=source,
    )


def _ref(x: float, y: float, idx: int) -> PadRef:
    return PadRef(layer="TopLayer", x=x, y=y, aperture_code=10, pad_index=idx)


def _build(groups) -> BuildResult:
    net_groups = [NetGroup(root=f"G{i}", pads=refs)
                  for i, refs in enumerate(groups)]
    result = BuildResult(groups=net_groups, pad_assignment={}, stats={})
    result.drill_matches = []  # type: ignore[attr-defined]
    result.dangling = []  # type: ignore[attr-defined]
    result.unsupported = []  # type: ignore[attr-defined]
    result.copper_layers = ["TopLayer", "BottomLayer"]  # type: ignore[attr-defined]
    return result


def _clean_build() -> BuildResult:
    return _build([
        [_ref(1.27, 3.81, 0), _ref(5.3426, 3.81, 1)],
        [_ref(6.8494, 3.81, 2), _ref(9.6799, 3.81, 3)],
        [_ref(3.81, 3.81, 4), _ref(8.1001, 3.81, 5)],
    ])


def _codes(result) -> set:
    return {f["code"] for f in result.findings}


class TestPadTruthCoverage(unittest.TestCase):
    def test_low_coverage_fails_and_finding(self) -> None:
        result = equivalence.check(
            _clean_build(), _truth(declared=719, source="pad-truth.json"), VIEW)
        checks = {c["id"]: c for c in result.checks}
        cov = checks["pad_truth_coverage"]
        self.assertEqual(cov["status"], "fail")
        self.assertEqual(cov["expected"], 719)
        self.assertEqual(cov["rebuilt"], 6)
        self.assertAlmostEqual(cov["rebuilt"] / cov["expected"], 6 / 719, places=5)
        self.assertIn("PAD_TRUTH_COVERAGE", _codes(result))
        finding = next(f for f in result.findings
                       if f["code"] == "PAD_TRUTH_COVERAGE")
        self.assertEqual(finding["severity"], "blocker")
        self.assertEqual(finding["evidence"]["source_files"], ["pad-truth.json"])
        self.assertEqual(finding["evidence"]["counts"]["declared"], 719)
        self.assertEqual(finding["evidence"]["counts"]["actual"], 6)
        self.assertAlmostEqual(
            finding["evidence"]["counts"]["ratio"], 6 / 719, places=5)
        self.assertEqual(result.pad_truth_coverage["declared"], 719)
        self.assertEqual(result.pad_truth_coverage["actual"], 6)
        self.assertAlmostEqual(
            result.pad_truth_coverage["ratio"], 6 / 719, places=5)

    def test_full_coverage_pass_no_finding(self) -> None:
        result = equivalence.check(_clean_build(), _truth(declared=6), VIEW)
        checks = {c["id"]: c for c in result.checks}
        self.assertEqual(checks["pad_truth_coverage"]["status"], "pass")
        self.assertNotIn("PAD_TRUTH_COVERAGE", _codes(result))

    def test_undeclared_count_falls_back_to_actual(self) -> None:
        result = equivalence.check(_clean_build(), _truth(declared=None), VIEW)
        checks = {c["id"]: c for c in result.checks}
        self.assertEqual(checks["pad_truth_coverage"]["status"], "pass")
        self.assertEqual(checks["pad_truth_coverage"]["expected"], 6)
        self.assertNotIn("PAD_TRUTH_COVERAGE", _codes(result))


class TestModeBNoTruth(unittest.TestCase):
    def test_counts_unverified_no_mismatch_finding(self) -> None:
        truth = Truth(nets={}, pin_net={}, pad_truth={}, has_pad_truth=False)
        build = _build([
            [_ref(1.27, 3.81, 0), _ref(5.3426, 3.81, 1)],
            [_ref(3.81, 3.81, 2), _ref(8.1001, 3.81, 3)],
        ])
        result = equivalence.check(build, truth, VIEW)
        checks = {c["id"]: c for c in result.checks}
        for cid in ("pad_count", "multi_pin_net_count", "net_size_distribution"):
            self.assertEqual(checks[cid]["status"], "unverified", cid)
            self.assertEqual(checks[cid]["detail"], "no truth to compare")
        self.assertEqual(checks["pad_truth_coverage"]["status"], "unverified")
        for code in ("PAD_COUNT_MISMATCH", "MULTI_PIN_NET_COUNT_MISMATCH",
                     "NET_SIZE_DISTRIBUTION_MISMATCH"):
            self.assertNotIn(code, _codes(result))
        # 既有 Mode B 降级行为不变：映射不可核验留痕。
        self.assertIn("AMBIGUOUS_NET_MAPPING", _codes(result))
        self.assertEqual(result.verdict, "blocked")
        self.assertEqual(result.exit_code, 3)


if __name__ == "__main__":
    unittest.main()
