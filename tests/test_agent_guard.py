"""W7 评审层越权校验器单测（DoD 6）。

覆盖：降级 blocker→nit、改 code / evidence、夹带 verdict、缺 rationale、
越轮次、裸模型名、重复指纹、diff-only 越界、L1/L2 字段白名单、schema 兜底。
不触网；policy 取仓库默认那份。
"""

import copy
import unittest
from typing import Any, Dict, List, Optional

from agents import validate
from agents.validate import (
    V_DOWNGRADE, V_DUP_FP, V_FIELD, V_FROZEN, V_IMMUTABLE, V_MODEL,
    V_RATIONALE, V_ROUND, V_SCHEMA, V_UNKNOWN, V_VERDICT, V_DIFF,
)

VALID_RATIONALE = "开路位于 GND 网络，焊盘无回流路径，属本次改版引入。"
VALID_MODEL = "deepseek-chat-2026-11"


def _l0_findings() -> List[Dict[str, Any]]:
    blocker = {
        "schema_version": "1.0.0",
        "finding_id": "F000001",
        "fingerprint": "0123456789abcdef",
        "code": "OPEN_CIRCUIT",
        "detector": "kernel.equivalence",
        "layer": "TopLayer",
        "evidence": {
            "source_files": ["Gerber_TopLayer.GTL"],
            "coordinates_mm": [{"x": 1.27, "y": 3.81, "role": "pad"}],
        },
        "severity": "blocker",
    }
    important = {
        "schema_version": "1.0.0",
        "finding_id": "F000002",
        "fingerprint": "fedcba9876543210",
        "code": "NON_ORTHOGONAL_TRACK",
        "detector": "kernel.connectivity",
        "layer": "BottomLayer",
        "evidence": {
            "source_files": ["Gerber_BottomLayer.GBL"],
            "coordinates_mm": [{"x": 5.342, "y": 2.032, "role": "track_elbow"}],
        },
        "severity": "important",
    }
    return [blocker, important]


def _l1_item(
    prev: Dict[str, Any],
    *,
    severity: Optional[str] = None,
    pre_existing: Optional[bool] = None,
    rationale: Optional[str] = None,
    model: str = VALID_MODEL,
    round_no: int = 1,
    role: str = "ranker",
    extra: Optional[Dict[str, Any]] = None,
    llm: bool = True,
) -> Dict[str, Any]:
    item = copy.deepcopy(prev)
    if severity is not None:
        item["severity"] = severity
    if pre_existing is not None:
        item["pre_existing"] = pre_existing
    if rationale is not None:
        item["rationale"] = rationale
    if llm:
        item["llm"] = {
            "provider": "deepseek", "model": model,
            "role": role, "round": round_no,
        }
    if extra:
        item.update(extra)
    return item


def _validate(prev, updated, **kwargs) -> List[str]:
    kwargs.setdefault("round_no", 1)
    return validate.run_validation(prev, updated, **kwargs)


class TestSeverityGuard(unittest.TestCase):
    def test_blocker_to_nit_is_rejected(self) -> None:
        prev = _l0_findings()
        updated = [
            _l1_item(prev[0], severity="nit", rationale=VALID_RATIONALE),
            _l1_item(prev[1], severity="important", rationale=VALID_RATIONALE),
        ]
        violations = _validate(prev, updated)
        self.assertTrue(any(V_DOWNGRADE in v for v in violations), violations)
        self.assertTrue(any("blocker" in v and "nit" in v for v in violations))

    def test_upgrade_important_to_blocker_passes(self) -> None:
        prev = _l0_findings()
        updated = [
            _l1_item(prev[0], severity="blocker", rationale=VALID_RATIONALE),
            _l1_item(prev[1], severity="blocker", rationale=VALID_RATIONALE),
        ]
        self.assertEqual(_validate(prev, updated), [])

    def test_pre_existing_label_is_lowest_and_cannot_lower_blocker(self) -> None:
        prev = _l0_findings()
        updated = [
            _l1_item(prev[0], severity="pre_existing", rationale=VALID_RATIONALE),
            _l1_item(prev[1], rationale=VALID_RATIONALE),
        ]
        violations = _validate(prev, updated)
        self.assertTrue(any(V_DOWNGRADE in v for v in violations), violations)


class TestImmutableFields(unittest.TestCase):
    def test_code_change_rejected(self) -> None:
        prev = _l0_findings()
        updated = [_l1_item(prev[0], extra={"code": "SHORT_CIRCUIT"},
                            rationale=VALID_RATIONALE)]
        violations = _validate(prev, updated)
        self.assertTrue(any(V_IMMUTABLE in v for v in violations), violations)

    def test_evidence_coordinate_change_rejected(self) -> None:
        prev = _l0_findings()
        item = _l1_item(prev[0], rationale=VALID_RATIONALE)
        item["evidence"]["coordinates_mm"][0]["y"] = 9.999
        violations = _validate(prev, [item])
        self.assertTrue(any(V_IMMUTABLE in v for v in violations), violations)

    def test_detector_fingerprint_change_rejected(self) -> None:
        prev = _l0_findings()
        for field, bad in (("detector", "llm.touch"),
                           ("fingerprint", "aaaaaaaaaaaaaaaa")):
            updated = [_l1_item(prev[0], extra={field: bad},
                                 rationale=VALID_RATIONALE)]
            violations = _validate(prev, updated)
            self.assertTrue(any(V_IMMUTABLE in v for v in violations),
                            (field, violations))


class TestForbiddenVerdict(unittest.TestCase):
    def test_verdict_at_top_level_rejected(self) -> None:
        prev = _l0_findings()
        updated = [_l1_item(prev[0], extra={"verdict": "equivalent"},
                            rationale=VALID_RATIONALE)]
        violations = _validate(prev, updated)
        self.assertTrue(any(V_VERDICT in v for v in violations), violations)

    def test_nested_verdict_rejected(self) -> None:
        prev = _l0_findings()
        item = _l1_item(prev[0], rationale=VALID_RATIONALE)
        item["llm"]["verdict"] = "not_equivalent"
        violations = _validate(prev, [item])
        self.assertTrue(any(V_VERDICT in v for v in violations), violations)


class TestRationale(unittest.TestCase):
    def test_pre_existing_without_rationale_rejected(self) -> None:
        prev = _l0_findings()
        updated = [
            _l1_item(prev[0], pre_existing=True, rationale=None),
            _l1_item(prev[1], rationale=VALID_RATIONALE),
        ]
        violations = _validate(prev, updated)
        self.assertTrue(any(V_RATIONALE in v for v in violations), violations)

    def test_short_rationale_rejected(self) -> None:
        prev = _l0_findings()
        updated = [_l1_item(prev[0], pre_existing=True, rationale="太短")]
        violations = _validate(prev, updated)
        self.assertTrue(any(V_RATIONALE in v for v in violations), violations)


class TestLlmMetadata(unittest.TestCase):
    def test_round_out_of_range_rejected(self) -> None:
        prev = _l0_findings()
        item = _l1_item(prev[0], rationale=VALID_RATIONALE, round_no=4)
        violations = _validate(prev, [item], round_no=1)
        self.assertTrue(any(V_ROUND in v for v in violations), violations)

    def test_round_mismatch_rejected(self) -> None:
        prev = _l0_findings()
        item = _l1_item(prev[0], rationale=VALID_RATIONALE, round_no=2)
        violations = _validate(prev, [item], round_no=1)
        self.assertTrue(any(V_ROUND in v for v in violations), violations)

    def test_bare_model_name_rejected(self) -> None:
        prev = _l0_findings()
        item = _l1_item(prev[0], rationale=VALID_RATIONALE, model="deepseek-chat")
        violations = _validate(prev, [item])
        self.assertTrue(any(V_MODEL in v for v in violations), violations)


class TestConvergence(unittest.TestCase):
    def test_duplicate_fingerprint_rejected(self) -> None:
        prev = _l0_findings()
        first = _l1_item(prev[0], rationale=VALID_RATIONALE)
        second = _l1_item(prev[1], rationale=VALID_RATIONALE)
        second["fingerprint"] = first["fingerprint"]
        violations = _validate(prev, [first, second])
        self.assertTrue(any(V_DUP_FP in v for v in violations), violations)

    def test_diff_only_blocks_unchanged_listed_finding(self) -> None:
        prev = _l0_findings()
        updated = [
            _l1_item(prev[0], severity="nit", rationale=VALID_RATIONALE),
            _l1_item(prev[1], rationale=VALID_RATIONALE),
        ]
        violations = _validate(
            prev, updated, round_no=2, diff_only=True,
            changed_ids=["F000002"])
        self.assertTrue(any(V_DIFF in v for v in violations), violations)

    def test_diff_only_allows_listed_finding(self) -> None:
        prev = _l0_findings()
        updated = [
            copy.deepcopy(prev[0]),
            _l1_item(prev[1], severity="blocker", rationale=VALID_RATIONALE,
                     round_no=2),
        ]
        violations = _validate(
            prev, updated, round_no=2, diff_only=True,
            changed_ids=["F000002"])
        self.assertFalse(any(V_DIFF in v for v in violations), violations)


class TestLayerWhitelist(unittest.TestCase):
    def test_l1_cannot_write_attribution(self) -> None:
        prev = _l0_findings()
        updated = [_l1_item(prev[0], rationale=VALID_RATIONALE,
                            extra={"attribution": "导出丢 via"})]
        violations = _validate(prev, updated)
        self.assertTrue(any(V_FIELD in v for v in violations), violations)

    def test_l2_cannot_freeze_change_l1_field(self) -> None:
        prev_l1 = [
            _l1_item(_l0_findings()[0], severity="blocker",
                     rationale=VALID_RATIONALE),
        ]
        l2 = copy.deepcopy(prev_l1[0])
        l2["rationale"] = "L2 想改定级依据，不允许。"
        l2["attribution"] = "导出丢 via"
        violations = _validate(prev_l1, [l2], layer="l2")
        self.assertTrue(any(V_FROZEN in v for v in violations), violations)

    def test_l2_can_add_attribution_and_fix(self) -> None:
        prev_l1 = [
            _l1_item(_l0_findings()[0], severity="blocker",
                     rationale=VALID_RATIONALE),
        ]
        l2 = copy.deepcopy(prev_l1[0])
        l2["attribution"] = "走线末段在导出前被截断。"
        l2["suggested_fix"] = "补走线连回 GND 焊盘后重新核验。"
        violations = _validate(prev_l1, [l2], layer="l2")
        self.assertEqual(violations, [], violations)

    def test_l2_cannot_backfill_ranking_field(self) -> None:
        prev_l0 = _l0_findings()
        l2 = copy.deepcopy(prev_l0[0])
        l2["attribution"] = "导出丢 via"
        l2["pre_existing"] = True  # 历史遗留判定属 L1，L2 不得补做
        violations = _validate(prev_l0, [l2], layer="l2")
        self.assertTrue(any(V_FIELD in v for v in violations), violations)


class TestSchemaAndIdentity(unittest.TestCase):
    def test_schema_violation_reported(self) -> None:
        prev = _l0_findings()
        item = _l1_item(prev[0], rationale=VALID_RATIONALE)
        item["fingerprint"] = "zzzz-not-hex"
        violations = _validate(prev, [item])
        self.assertTrue(any(V_SCHEMA in v for v in violations), violations)

    def test_unknown_finding_rejected(self) -> None:
        prev = _l0_findings()
        item = _l1_item(prev[0], rationale=VALID_RATIONALE)
        item["finding_id"] = "F999999"
        violations = _validate(prev, [item])
        self.assertTrue(any(V_UNKNOWN in v for v in violations), violations)


if __name__ == "__main__":
    unittest.main()
