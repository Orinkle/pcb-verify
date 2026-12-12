"""B2-01 真值分层契约自测：24 格决策矩阵、互斥/单向性、schema 自校验、纯标准库。"""

import ast
import json
import re
import sys
import unittest
from pathlib import Path

from kernel import truth_layers as tl
from kernel.truth_layers import (
    ANCHOR,
    DECISION_MATRIX,
    ENGINEERING_REFERENCE,
    GEOMETRY_CONNECTIVITY,
    NET_OWNERSHIP,
    SITUATION_AGREEMENT,
    SITUATION_CONFLICT,
    SITUATION_SINGLE,
    STATE_ALIGNED,
    STATE_BLOCKED_BY_TRUTH,
    STATE_MISMATCH,
    STATE_RECONSTRUCTED,
    STATE_UNKNOWN,
    Observation,
    cell_to_dict,
    classify,
    is_adjudicator,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
KERNEL_FILE = REPO_ROOT / "kernel" / "truth_layers.py"
SCHEMA_FILE = REPO_ROOT / "schemas" / "truth-layers.schema.json"

DIMENSIONS = [
    ANCHOR,
    NET_OWNERSHIP,
    GEOMETRY_CONNECTIVITY,
    ENGINEERING_REFERENCE,
]
SITUATIONS = [SITUATION_SINGLE, SITUATION_AGREEMENT, SITUATION_CONFLICT]


# ---- 标准库最小 schema 校验器 ---------------------------------------------


class SchemaError(Exception):
    pass


def _type_ok(value: object, expected: object) -> bool:
    if isinstance(expected, list):
        return any(_type_ok(value, t) for t in expected)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "array":
        return isinstance(value, list)
    return True


def validate(instance: object, schema: dict, errors: list, path: str = "$") -> None:
    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: const mismatch {instance!r}")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: {instance!r} not in enum")
    if "type" in schema:
        if not _type_ok(instance, schema["type"]):
            errors.append(f"{path}: wrong type {type(instance).__name__}")
            return
    if isinstance(instance, dict):
        props = schema.get("properties", {})
        for req in schema.get("required", []):
            if req not in instance:
                errors.append(f"{path}: missing required {req!r}")
        if schema.get("additionalProperties") is False:
            for key in instance:
                if key not in props:
                    errors.append(f"{path}: additional property {key!r}")
        for key, sub in props.items():
            if key in instance:
                validate(instance[key], sub, errors, f"{path}.{key}")
    elif isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: minItems {len(instance)}")
        if "items" in schema:
            for i, item in enumerate(instance):
                validate(item, schema["items"], errors, f"{path}[{i}]")
    if isinstance(instance, str) and "pattern" in schema:
        if not re.search(schema["pattern"], instance):
            errors.append(f"{path}: pattern mismatch {instance!r}")


def _observation(dimension: str, situation: str, missing: bool) -> Observation:
    values: dict = {}
    if dimension == NET_OWNERSHIP:
        if situation == SITUATION_SINGLE and not missing:
            values = {"pcb_netlist_txt": "GND", "netlist_net": None}
        elif situation == SITUATION_AGREEMENT and not missing:
            values = {"pcb_netlist_txt": "GND", "netlist_net": "GND"}
        elif situation == SITUATION_CONFLICT and not missing:
            values = {"pcb_netlist_txt": "GND", "netlist_net": "VBUS"}
        else:
            values = {"pcb_netlist_txt": None, "netlist_net": None}
    engineering_present = True if dimension == ENGINEERING_REFERENCE else None
    return Observation(
        dimension=dimension,
        situation=situation,
        missing=missing,
        values=values,
        engineering_present=engineering_present,
        source_files=["gerber/TopLayer.GTL"],
    )


class TestTruthLayersContract(unittest.TestCase):
    def test_matrix_has_24_cells(self) -> None:
        self.assertEqual(len(DECISION_MATRIX), 24)
        expected = {
            (dim, sit, miss)
            for dim in DIMENSIONS
            for sit in SITUATIONS
            for miss in (False, True)
        }
        self.assertEqual(set(DECISION_MATRIX), expected)

    def test_classify_matrix_cells(self) -> None:
        for (dim, sit, missing), state in DECISION_MATRIX.items():
            with self.subTest(dimension=dim, situation=sit, missing=missing):
                cell = classify(_observation(dim, sit, missing), "J1.1")
                self.assertEqual(cell.state, state)
                self.assertIn(cell.state, tl.STATES)
                if dim == GEOMETRY_CONNECTIVITY:
                    self.assertFalse(cell.in_truth_anchor_set)
                    if state == STATE_RECONSTRUCTED:
                        self.assertTrue(cell.reconstructed)
                    else:
                        self.assertFalse(cell.reconstructed)
                if dim == ANCHOR and state == STATE_ALIGNED:
                    self.assertTrue(cell.in_truth_anchor_set)

    def test_mutex_mismatch_blocked(self) -> None:
        for (dim, sit, missing), state in DECISION_MATRIX.items():
            with self.subTest(dimension=dim, situation=sit, missing=missing):
                self.assertFalse(
                    state == STATE_MISMATCH and state == STATE_BLOCKED_BY_TRUTH
                )
                cell = classify(_observation(dim, sit, missing), "J1.1")
                self.assertFalse(
                    cell.state == STATE_MISMATCH
                    and cell.state == STATE_BLOCKED_BY_TRUTH
                )

    def test_unknown_never_escalates_to_mismatch(self) -> None:
        for (dim, sit, missing), state in DECISION_MATRIX.items():
            if state == STATE_UNKNOWN:
                with self.subTest(dimension=dim, situation=sit, missing=missing):
                    cell = classify(_observation(dim, sit, missing), "J1.1")
                    self.assertEqual(cell.state, STATE_UNKNOWN)
                    self.assertNotEqual(cell.state, STATE_MISMATCH)

    def test_reconstructed_only_in_geometry(self) -> None:
        for (dim, _sit, _miss), state in DECISION_MATRIX.items():
            if state == STATE_RECONSTRUCTED:
                self.assertEqual(dim, GEOMETRY_CONNECTIVITY)

    def test_engineering_absent_blocked(self) -> None:
        for sit in SITUATIONS:
            obs = Observation(
                ENGINEERING_REFERENCE, sit, False, engineering_present=False
            )
            self.assertEqual(
                classify(obs, "U1.1").state, STATE_BLOCKED_BY_TRUTH
            )

    def test_net_forbidden_source_not_adjudicator(self) -> None:
        self.assertFalse(
            is_adjudicator(NET_OWNERSHIP, "flying_probe_net_name")
        )
        obs = Observation(
            NET_OWNERSHIP,
            SITUATION_AGREEMENT,
            False,
            values={
                "pcb_netlist_txt": "GND",
                "netlist_net": "GND",
                "flying_probe_net_name": "VBUS",
            },
        )
        cell = classify(obs, "J1.2")
        self.assertEqual(cell.state, STATE_ALIGNED)
        self.assertIn(
            "flying_probe_net_name",
            cell.evidence["ignored_non_adjudicator_sources"],
        )

    def test_engineering_package_source_not_adjudicator(self) -> None:
        self.assertFalse(
            is_adjudicator(ENGINEERING_REFERENCE, "pcb_netlist_txt")
        )
        self.assertFalse(
            is_adjudicator(ENGINEERING_REFERENCE, "netlist_net")
        )

    def test_schema_accepts_matrix_samples(self) -> None:
        schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
        for key, _state in DECISION_MATRIX.items():
            cell = classify(_observation(*key), "J1.1")
            doc = cell_to_dict(cell)
            errors: list = []
            validate(doc, schema, errors)
            self.assertEqual(errors, [], f"{key}: {errors}")

    def test_schema_rejects_bad_state(self) -> None:
        schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
        cell = classify(
            _observation(NET_OWNERSHIP, SITUATION_CONFLICT, False), "J1.1"
        )
        doc = cell_to_dict(cell)
        doc["state"] = "verdict_score"
        errors: list = []
        validate(doc, schema, errors)
        self.assertTrue(errors)

    def test_schema_no_scoring_fields(self) -> None:
        schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
        names: set = set()

        def collect(props: dict) -> None:
            for k, v in props.items():
                names.add(k)
                if isinstance(v, dict) and "properties" in v:
                    collect(v["properties"])

        collect(schema["properties"])
        forbidden = {"score", "total", "weight", "vote", "majority"}
        self.assertEqual(names & forbidden, set())

    def test_kernel_stdlib_only(self) -> None:
        tree = ast.parse(KERNEL_FILE.read_text(encoding="utf-8"))
        roots: set = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                roots.add(node.module.split(".")[0])
        bad = sorted(r for r in roots if r not in sys.stdlib_module_names)
        self.assertEqual(bad, [])

    def test_kernel_does_not_import_equivalence(self) -> None:
        tree = ast.parse(KERNEL_FILE.read_text(encoding="utf-8"))
        imported: set = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
        self.assertNotIn("kernel.equivalence", imported)
        self.assertNotIn("equivalence", imported)

    def test_schema_matches_kernel_enums(self) -> None:
        schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
        self.assertEqual(
            set(schema["properties"]["state"]["enum"]), set(tl.STATES)
        )
        self.assertEqual(
            set(schema["properties"]["dimension"]["enum"]), set(tl.DIMENSIONS)
        )

    def test_cell_dict_roundtrip_keys(self) -> None:
        cell = classify(
            _observation(ANCHOR, SITUATION_SINGLE, False), "R1.1"
        )
        doc = cell_to_dict(cell)
        for key in (
            "schema_version",
            "dimension",
            "object_ref",
            "state",
            "source",
            "evidence",
            "reconstructed",
            "in_truth_anchor_set",
        ):
            self.assertIn(key, doc)

    def test_state_enum_closed(self) -> None:
        cell = classify(
            _observation(ANCHOR, SITUATION_SINGLE, False), "R1.1"
        )
        self.assertIn(cell.state, tl.STATES)


if __name__ == "__main__":
    unittest.main()
