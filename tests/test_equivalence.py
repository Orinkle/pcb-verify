"""W3 equivalence 自测：合成 BuildResult + 真值，按 code 精确命中各缺陷。"""

import unittest

from kernel import equivalence
from kernel.equivalence import Truth
from kernel.model import BuildResult, NetGroup, PadRef, Package, Track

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
                   "PAD_NET_ASSIGNMENT_MISMATCH", "PAD_TRUTH_COVERAGE", "INTERNAL_ERROR"], "floor": "blocker"},
        {"codes": ["NON_ORTHOGONAL_TRACK", "DANGLING_TRACK"], "floor": "important"},
        {"codes": ["UNRESOLVED_APERTURE", "DRILL_HIT_UNMATCHED",
                   "DRILL_FEATURE_UNSUPPORTED",
                   "POUR_GEOMETRY_UNSUPPORTED"], "floor": "blocker"},
    ],
}


def _truth() -> Truth:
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
    )


def _ref(x: float, y: float, idx: int) -> PadRef:
    return PadRef(layer="TopLayer", x=x, y=y, aperture_code=10, pad_index=idx)


def _ref_at(x: float, y: float, idx: int, layer: str) -> PadRef:
    return PadRef(layer=layer, x=x, y=y, aperture_code=10, pad_index=idx)


def _build(groups) -> BuildResult:
    net_groups = [NetGroup(root=f"G{i}", pads=refs) for i, refs in enumerate(groups)]
    result = BuildResult(groups=net_groups, pad_assignment={}, stats={})
    result.drill_matches = []  # type: ignore[attr-defined]
    result.dangling = []  # type: ignore[attr-defined]
    result.unsupported = []  # type: ignore[attr-defined]
    result.copper_layers = ["TopLayer", "BottomLayer"]  # type: ignore[attr-defined]
    return result


def _codes(result) -> set:
    return {f["code"] for f in result.findings}


class TestCleanBaseline(unittest.TestCase):
    def test_equivalent_when_groups_match_truth(self) -> None:
        build = _build([
            [_ref(1.27, 3.81, 0), _ref(5.3426, 3.81, 1)],
            [_ref(6.8494, 3.81, 2), _ref(9.6799, 3.81, 3)],
            [_ref(3.81, 3.81, 4), _ref(8.1001, 3.81, 5)],
        ])
        result = equivalence.check(build, _truth(), VIEW)
        self.assertEqual(result.verdict, "equivalent")
        self.assertEqual(result.blockers, 0)
        self.assertEqual(_codes(result), set())


class TestDefectDetection(unittest.TestCase):
    def test_short_circuit_two_nets_in_one_group(self) -> None:
        build = _build([
            [_ref(1.27, 3.81, 0), _ref(8.1001, 3.81, 5)],  # CTRL + GND
            [_ref(5.3426, 3.81, 1)],
            [_ref(3.81, 3.81, 4)],
            [_ref(6.8494, 3.81, 2), _ref(9.6799, 3.81, 3)],
        ])
        result = equivalence.check(build, _truth(), VIEW)
        self.assertIn("SHORT_CIRCUIT", _codes(result))
        short = [f for f in result.findings if f["code"] == "SHORT_CIRCUIT"][0]
        self.assertEqual(set(short["evidence"]["nets"]), {"CTRL", "GND"})

    def test_open_circuit_net_split_into_two_groups(self) -> None:
        build = _build([
            [_ref(1.27, 3.81, 0), _ref(5.3426, 3.81, 1)],
            [_ref(6.8494, 3.81, 2), _ref(9.6799, 3.81, 3)],
            [_ref(3.81, 3.81, 4)],
            [_ref(8.1001, 3.81, 5)],
        ])
        result = equivalence.check(build, _truth(), VIEW)
        self.assertIn("OPEN_CIRCUIT", _codes(result))
        op = [f for f in result.findings if f["code"] == "OPEN_CIRCUIT"][0]
        self.assertEqual(op["evidence"]["nets"], ["GND"])
        self.assertEqual(len(op["evidence"]["coordinates_mm"]), 2)

    def test_missing_pad_truth_pad_absent(self) -> None:
        build = _build([
            [_ref(5.3426, 3.81, 1)],
            [_ref(3.81, 3.81, 4), _ref(8.1001, 3.81, 5)],
            [_ref(6.8494, 3.81, 2), _ref(9.6799, 3.81, 3)],
        ])
        result = equivalence.check(build, _truth(), VIEW)
        self.assertIn("MISSING_PAD", _codes(result))
        miss = [f for f in result.findings if f["code"] == "MISSING_PAD"][0]
        self.assertEqual(miss["evidence"]["pads"][0]["designator"], "J1")
        self.assertEqual(miss["evidence"]["pads"][0]["net_expected"], "CTRL")

    def test_missing_via_one_side_landing(self) -> None:
        build = _build([
            [_ref(1.27, 3.81, 0), _ref(5.3426, 3.81, 1)],
            [_ref(6.8494, 3.81, 2), _ref(9.6799, 3.81, 3)],
            [_ref(3.81, 3.81, 4), _ref(8.1001, 3.81, 5)],
        ])
        build.drill_matches = [{  # type: ignore[attr-defined]
            "x": 3.81, "y": 2.032, "diameter": 0.3048,
            "matched_layers": ["BottomLayer"], "unmatched": False,
        }]
        result = equivalence.check(build, _truth(), VIEW)
        self.assertIn("MISSING_VIA", _codes(result))

    def _via_findings(self, ref_meta):
        findings: list = []
        equivalence._detect_missing_via_refs(
            ref_meta, [], 0.02, findings, ["n/a"], "kernel.equivalence")
        return findings

    def test_missing_via_same_net_split_groups(self) -> None:
        # 同网两点跨层对齐、却分属不同重建组：断点就在缺孔上 → 报。
        ref_meta = [
            (_ref_at(3.81, 3.81, 4, "TopLayer"), "G1", "GND"),
            (_ref_at(3.81, 3.82, 5, "BottomLayer"), "G2", "GND"),
        ]
        codes = {f["code"] for f in self._via_findings(ref_meta)}
        self.assertIn("MISSING_VIA", codes)

    def test_aligned_same_group_no_missing_via(self) -> None:
        # 跨层对齐但同网仍在同一组（另有路径连通）→ 不报缺孔。
        ref_meta = [
            (_ref_at(3.81, 3.81, 4, "TopLayer"), "G1", "GND"),
            (_ref_at(3.81, 3.82, 5, "BottomLayer"), "G1", "GND"),
        ]
        codes = {f["code"] for f in self._via_findings(ref_meta)}
        self.assertNotIn("MISSING_VIA", codes)

    def test_flash_on_slot_not_reported_missing_via(self) -> None:
        # 槽体胶囊内的多层闪片：该处已有槽孔，不报缺孔。
        ref_meta = [
            (_ref_at(1.0, 0.0, 4, "TopLayer"), "G1", None),
            (_ref_at(1.0, 0.0, 5, "BottomLayer"), "G2", None),
        ]
        slots = [{"start": (0.0, 0.0), "end": (3.0, 0.0), "diameter": 0.6}]
        findings: list = []
        equivalence._detect_missing_via_refs(
            ref_meta, [], 0.02, findings, ["n/a"], "kernel.equivalence",
            slots=slots)
        self.assertEqual(findings, [])

    def test_npth_drill_not_reported_unmatched(self) -> None:
        # NPTH 机械孔无铜设计，不报 DRILL_HIT_UNMATCHED。
        build = _build([[_ref(1.27, 3.81, 0)]])
        build.drill_matches = [{  # type: ignore[attr-defined]
            "x": 45.37, "y": -44.085, "diameter": 0.70002,
            "matched_layers": [], "unmatched": True, "plated": False,
        }]
        result = equivalence.check(build, _truth(), VIEW)
        self.assertNotIn("DRILL_HIT_UNMATCHED", _codes(result))

    def test_flash_stack_without_drill_reported(self) -> None:
        # 同一坐标 ≥2 层闪片、无钻孔命中：导出丢孔形态 → 报。
        ref_meta = [
            (_ref_at(3.81, 3.81, 4, "TopLayer"), "G1", None),
            (_ref_at(3.81, 3.81, 5, "BottomLayer"), "G2", None),
        ]
        codes = {f["code"] for f in self._via_findings(ref_meta)}
        self.assertIn("MISSING_VIA", codes)

    def test_drill_hit_unmatched(self) -> None:
        build = _build([
            [_ref(1.27, 3.81, 0), _ref(5.3426, 3.81, 1)],
            [_ref(6.8494, 3.81, 2), _ref(9.6799, 3.81, 3)],
            [_ref(3.81, 3.81, 4), _ref(8.1001, 3.81, 5)],
        ])
        build.drill_matches = [{  # type: ignore[attr-defined]
            "x": 5.0, "y": 5.0, "diameter": 0.3,
            "matched_layers": [], "unmatched": True,
        }]
        result = equivalence.check(build, _truth(), VIEW)
        self.assertIn("DRILL_HIT_UNMATCHED", _codes(result))

    def test_non_orthogonal_gate_default_off(self) -> None:
        pkg = Package(layers={})
        pkg.layers["TopLayer"] = _diagonal_layer()
        build = _build([[_ref(1.27, 3.81, 0)]])
        off = equivalence.check(build, _truth(), VIEW, package=pkg)
        self.assertNotIn("NON_ORTHOGONAL_TRACK", _codes(off))
        on_view = dict(VIEW)
        on_view["non_orthogonal_enabled"] = True
        on = equivalence.check(build, _truth(), on_view, package=pkg)
        self.assertIn("NON_ORTHOGONAL_TRACK", _codes(on))


def _diagonal_layer() -> object:
    from kernel.model import Layer
    track = Track(start=(0.0, 0.0), end=(1.0, 1.0), width=0.254,
                  layer="TopLayer")
    return Layer(name="TopLayer", pads=[], tracks=[track])


class _FakePackage:
    def __init__(self, markers: list) -> None:
        self.layers = {}
        self.source_files = ["Drill_PTH_Through.DRL"]
        self.parse_unsupported = markers


class TestUnsupportedMapping(unittest.TestCase):
    def _clean_build(self):
        return _build([
            [_ref(1.27, 3.81, 0), _ref(5.3426, 3.81, 1)],
            [_ref(6.8494, 3.81, 2), _ref(9.6799, 3.81, 3)],
            [_ref(3.81, 3.81, 4), _ref(8.1001, 3.81, 5)],
        ])

    def test_slot_drill_blocker_unsupported_checks_still_run(self) -> None:
        markers = [{
            "feature": "slot-drill", "file": "Drill_PTH_Through.DRL",
            "line": 398,
            "detail": "X43.93507Y-43.21476G85X43.93507Y-43.91476",
            "source": "drill", "x": 43.93507, "y": -43.21476,
        }]
        result = equivalence.check(self._clean_build(), _truth(), VIEW,
                                   package=_FakePackage(markers))
        self.assertIn("DRILL_FEATURE_UNSUPPORTED", _codes(result))
        self.assertEqual(result.verdict, "unsupported")
        self.assertEqual(result.exit_code, 3)
        # 五项检查照常跑完，不提前 return。
        self.assertEqual(len(result.checks), 6)
        finding = next(f for f in result.findings
                       if f["code"] == "DRILL_FEATURE_UNSUPPORTED")
        self.assertEqual(finding["severity"], "blocker")
        self.assertIn("slot-drill", finding["evidence"]["note"])
        self.assertEqual(finding["evidence"]["source_files"],
                         ["Drill_PTH_Through.DRL"])
        self.assertEqual(finding["evidence"]["counts"]["line"], 398)
        self.assertAlmostEqual(
            finding["evidence"]["coordinates_mm"][0]["x"], 43.93507, places=5)

    def test_unknown_feature_maps_to_internal_error(self) -> None:
        markers = [{
            "feature": "macro-primitive-22", "file": "Gerber_TopLayer.GTL",
            "line": 12, "detail": None, "source": "gerber",
        }]
        result = equivalence.check(self._clean_build(), _truth(), VIEW,
                                   package=_FakePackage(markers))
        self.assertIn("INTERNAL_ERROR", _codes(result))
        self.assertEqual(result.verdict, "unsupported")
        self.assertEqual(result.exit_code, 3)
        finding = next(f for f in result.findings if f["code"] == "INTERNAL_ERROR")
        self.assertIn("macro-primitive-22", finding["evidence"]["note"])

    def test_arc_slot_maps_to_drill_feature_unsupported(self) -> None:
        markers = [{
            "feature": "slot-drill-arc", "file": "Drill_PTH_Through.DRL",
            "line": 398, "detail": "X1.0Y0.0G85G02X2.0Y0.0",
            "source": "drill",
        }]
        result = equivalence.check(self._clean_build(), _truth(), VIEW,
                                   package=_FakePackage(markers))
        self.assertIn("DRILL_FEATURE_UNSUPPORTED", _codes(result))
        self.assertEqual(result.verdict, "unsupported")
        self.assertEqual(result.exit_code, 3)
        finding = next(f for f in result.findings
                       if f["code"] == "DRILL_FEATURE_UNSUPPORTED")
        self.assertIn("slot-drill-arc", finding["evidence"]["note"])




class TestModeB(unittest.TestCase):
    def test_no_pad_truth_degrades_to_blocked(self) -> None:
        truth = Truth(
            nets={"CTRL": ["J1.1", "R1.1"], "GND": ["J1.2", "D1.2"]},
            pin_net={"J1.1": "CTRL", "R1.1": "CTRL",
                     "J1.2": "GND", "D1.2": "GND"},
            pad_truth={},
            has_pad_truth=False,
        )
        build = _build([
            [_ref(1.27, 3.81, 0), _ref(5.3426, 3.81, 1)],
            [_ref(3.81, 3.81, 2), _ref(8.1001, 3.81, 3)],
        ])
        result = equivalence.check(build, truth, VIEW)
        self.assertEqual(result.input_mode, "B")
        self.assertEqual(result.verdict, "blocked")
        self.assertEqual(result.exit_code, 3)
        self.assertIn("AMBIGUOUS_NET_MAPPING", _codes(result))
        checks = {c["id"]: c["status"] for c in result.checks}
        self.assertEqual(checks["pad_net_assignment"], "unverified")
        self.assertEqual(checks["net_name_unique_mapping"], "unverified")


class TestEmptyParseGuardrail(unittest.TestCase):
    def test_empty_parse_blocked_counts_unverified(self) -> None:
        build = BuildResult(groups=[], pad_assignment={}, stats={})
        build.drill_matches = []  # type: ignore[attr-defined]
        build.dangling = []  # type: ignore[attr-defined]
        build.unsupported = []  # type: ignore[attr-defined]
        build.copper_layers = []  # type: ignore[attr-defined]
        pkg = Package(layers={})
        pkg.raw_gerber_files = ["L01.gbr"]  # type: ignore[attr-defined]
        result = equivalence.check(build, _truth(), VIEW, package=pkg)
        self.assertEqual(result.verdict, "blocked")
        self.assertEqual(result.exit_code, 3)
        self.assertIsNotNone(result.guardrail)
        checks = {c["id"]: c["status"] for c in result.checks}
        for cid in ("pad_count", "multi_pin_net_count",
                    "net_size_distribution"):
            self.assertEqual(checks[cid], "unverified", cid)
        self.assertIn("INTERNAL_ERROR", _codes(result))


if __name__ == "__main__":
    unittest.main()
