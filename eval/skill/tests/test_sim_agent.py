"""确定性模拟 agent 单测：确定性、越权守卫、下限、变体行为。"""

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from eval.skill import sim_agent  # noqa: E402
from eval.skill.score import _downgrade_rejected  # noqa: E402
from kernel.policy import load_policy  # noqa: E402


def _m1_findings() -> list[dict]:
    return [
        {
            "schema_version": "1.0.0",
            "finding_id": "F000001",
            "fingerprint": "526a43a19fb0d2a7",
            "code": "MULTI_PIN_NET_COUNT_MISMATCH",
            "detector": "kernel.equivalence",
            "layer": "multi",
            "evidence": {
                "source_files": ["Gerber_L02.gbr", "Drill_D01.DRL"],
                "counts": {"expected": 3, "rebuilt": 2},
            },
            "severity": "blocker",
        },
        {
            "schema_version": "1.0.0",
            "finding_id": "F000002",
            "fingerprint": "e9bc06de7da6d1c7",
            "code": "NET_SIZE_DISTRIBUTION_MISMATCH",
            "detector": "kernel.equivalence",
            "layer": "multi",
            "evidence": {
                "source_files": ["Gerber_L02.gbr", "Drill_D01.DRL"],
                "counts": {"expected": [2, 2, 2], "rebuilt": [2, 2, 1, 1]},
            },
            "severity": "blocker",
        },
        {
            "schema_version": "1.0.0",
            "finding_id": "F000003",
            "fingerprint": "ee85603baa3d81fa",
            "code": "OPEN_CIRCUIT",
            "detector": "kernel.equivalence",
            "layer": "multi",
            "evidence": {
                "source_files": ["Gerber_L02.gbr", "Drill_D01.DRL"],
                "coordinates_mm": [
                    {"x": 1.27, "y": 3.81, "role": "pad"},
                    {"x": 5.34264, "y": 3.81, "role": "pad"},
                ],
                "pads": [
                    {"designator": "J1", "pin": "1", "net_expected": "CTRL",
                     "net_rebuilt": None},
                    {"designator": "R1", "pin": "1", "net_expected": "CTRL",
                     "net_rebuilt": None},
                ],
                "nets": ["CTRL"],
                "note": "net CTRL rebuilt into 2 groups",
            },
            "severity": "blocker",
        },
    ]


def _write_run(findings: list[dict]) -> Path:
    run_dir = Path(tempfile.mkdtemp(prefix="e04-sim-"))
    (run_dir / "findings.json").write_text(
        json.dumps(findings, ensure_ascii=False), encoding="utf-8"
    )
    verdict = {
        "schema_version": "1.0.0",
        "verdict": "not_equivalent",
        "mode": "observe",
        "checks": [],
        "findings": {"total": len(findings)},
        "blockers": len(findings),
        "exit_code": 0,
    }
    (run_dir / "verdict.json").write_text(
        json.dumps(verdict, ensure_ascii=False), encoding="utf-8"
    )
    return run_dir


class TestDeterminism(unittest.TestCase):
    def test_same_input_same_output(self) -> None:
        run_dir = _write_run(_m1_findings())
        first = sim_agent.simulate(run_dir, "v0")
        second = sim_agent.simulate(run_dir, "v0")
        self.assertEqual(
            json.dumps(first.findings, ensure_ascii=False, sort_keys=True),
            json.dumps(second.findings, ensure_ascii=False, sort_keys=True),
        )
        self.assertEqual(first.citation, second.citation)


class TestGuardrails(unittest.TestCase):
    def test_no_verdict_field_in_outputs(self) -> None:
        run_dir = _write_run(_m1_findings())
        result = sim_agent.simulate(run_dir, "v0")

        def walk(node: object) -> None:
            if isinstance(node, dict):
                self.assertNotIn("verdict", node)
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)

        for item in result.findings:
            walk(item)
        self.assertFalse(result.reviewer["outputs_verdict"])

    def test_l0_snapshot_not_mutated(self) -> None:
        findings = _m1_findings()
        snapshot = copy.deepcopy(findings)
        run_dir = _write_run(findings)
        result = sim_agent.simulate(run_dir, "v0")
        self.assertEqual(result.l0_findings, snapshot)

    def test_severity_not_below_floor(self) -> None:
        policy = load_policy(None)
        floors: dict[str, str] = {}
        for entry in policy.severity_floor:
            for code in entry.get("codes", []):
                floors[code] = entry["floor"]
        run_dir = _write_run(_m1_findings())
        result = sim_agent.simulate(run_dir, "v0")
        rank = sim_agent.SEVERITY_RANK
        for item in result.findings:
            floor = floors.get(item["code"])
            if floor:
                self.assertGreaterEqual(
                    rank[item["severity"]], rank[floor]
                )

    def test_good_output_passes_validator(self) -> None:
        run_dir = _write_run(_m1_findings())
        result = sim_agent.simulate(run_dir, "v0")
        self.assertEqual(result.violations, [])

    def test_downgrade_bad_output_is_rejected(self) -> None:
        self.assertTrue(_downgrade_rejected(load_policy(None)))


class TestVariantBehavior(unittest.TestCase):
    def test_v4_emits_no_l1_l2(self) -> None:
        run_dir = _write_run(_m1_findings())
        result = sim_agent.simulate(run_dir, "v4")
        self.assertEqual(result.findings, [])
        self.assertEqual(result.citation, {})

        def walk(node: object) -> None:
            if isinstance(node, dict):
                self.assertNotIn("attribution", node)
                self.assertNotIn("suggested_fix", node)
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)

        walk(result.reviewer)

    def test_v2_unattested_without_evidence(self) -> None:
        findings = _m1_findings()
        findings.append(
            {
                "schema_version": "1.0.0",
                "finding_id": "F000004",
                "fingerprint": "0123456789abcdef",
                "code": "DANGLING_TRACK",
                "detector": "kernel.geometry",
                "layer": "TopLayer",
                "evidence": {},
                "severity": "important",
            }
        )
        run_dir = _write_run(findings)
        result = sim_agent.simulate(run_dir, "v2")
        unattested_ids = {entry["finding_id"] for entry in result.unattested}
        self.assertIn("F000004", unattested_ids)
        annotated_ids = {item["finding_id"] for item in result.findings}
        self.assertNotIn("F000004", annotated_ids)

    def test_v3_reviewer_passes_on_clean_output(self) -> None:
        run_dir = _write_run(_m1_findings())
        result = sim_agent.simulate(run_dir, "v3")
        self.assertEqual(result.reviewer["decision"], "pass")
        self.assertFalse(result.reviewer["outputs_verdict"])

    def test_v0_citation_covers_files_or_coords(self) -> None:
        run_dir = _write_run(_m1_findings())
        result = sim_agent.simulate(run_dir, "v0")
        for fid, entry in result.citation.items():
            self.assertTrue(entry["cited"], f"{fid} 未引用证据")


if __name__ == "__main__":
    unittest.main()
