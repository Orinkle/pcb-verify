"""W3 findings 自测：指纹稳定性、ID 分配、内置 schema 子集校验器。"""

import unittest

from kernel import findings
from kernel.model import KernelError


def _valid_finding(**overrides):
    f = findings.make_finding(
        code="OPEN_CIRCUIT",
        detector="kernel.equivalence",
        layer="TopLayer",
        source_files=["Gerber_TopLayer.GTL"],
        coordinates=[{"x": 1.27, "y": 3.81, "role": "pad"}],
        nets=["GND"],
    )
    f["finding_id"] = "F000001"
    f.update(overrides)
    return f


class TestFingerprint(unittest.TestCase):
    def test_format_and_deterministic(self) -> None:
        fp1 = findings.compute_fingerprint(
            "MISSING_PAD", "multi",
            [{"x": 1.27, "y": 3.81}], ["CTRL"])
        fp2 = findings.compute_fingerprint(
            "MISSING_PAD", "multi",
            [{"x": 1.27, "y": 3.81}], ["CTRL"])
        self.assertRegex(fp1, r"^[a-f0-9]{16}$")
        self.assertEqual(fp1, fp2)

    def test_changes_with_nets_or_coords(self) -> None:
        base = findings.compute_fingerprint("X", "L", [{"x": 1, "y": 2}], ["A"])
        other_net = findings.compute_fingerprint("X", "L", [{"x": 1, "y": 2}], ["B"])
        other_coord = findings.compute_fingerprint("X", "L", [{"x": 1, "y": 3}], ["A"])
        self.assertNotEqual(base, other_net)
        self.assertNotEqual(base, other_coord)

    def test_rounding_ignores_sub_micron_jitter(self) -> None:
        fp1 = findings.compute_fingerprint("X", "L", [{"x": 1.2700004, "y": 3.81}], [])
        fp2 = findings.compute_fingerprint("X", "L", [{"x": 1.2699996, "y": 3.81}], [])
        self.assertEqual(fp1, fp2)


class TestFinalize(unittest.TestCase):
    def test_ids_assigned_in_deterministic_order(self) -> None:
        f_a = _valid_finding(code="SHORT_CIRCUIT")
        f_b = _valid_finding(code="OPEN_CIRCUIT")
        out = findings.finalize_findings([f_a, f_b])
        self.assertEqual(out[0]["finding_id"], "F000001")
        self.assertEqual(out[1]["finding_id"], "F000002")
        self.assertEqual(out[0]["code"], "OPEN_CIRCUIT")


class TestSchemaValidator(unittest.TestCase):
    def test_valid_finding_passes(self) -> None:
        f = _valid_finding()
        findings.validate_findings([f])

    def test_bad_enum_raises(self) -> None:
        f = _valid_finding(code="NOT_A_CODE")
        with self.assertRaises(findings.SchemaError):
            findings.validate_findings([f])

    def test_missing_required_raises(self) -> None:
        f = _valid_finding()
        del f["detector"]
        with self.assertRaises(findings.SchemaError):
            findings.validate_findings([f])

    def test_additional_property_raises(self) -> None:
        f = _valid_finding()
        f["bogus"] = 1
        with self.assertRaises(findings.SchemaError):
            findings.validate_findings([f])

    def test_type_array_of_types(self) -> None:
        schema = {"type": ["string", "null"]}
        findings.validate("ok", schema)
        findings.validate(None, schema)
        with self.assertRaises(findings.SchemaError):
            findings.validate(1, schema)

    def test_pattern_and_minimum(self) -> None:
        schema = {"type": "string", "pattern": r"^F\d{6}$"}
        findings.validate("F000001", schema)
        with self.assertRaises(findings.SchemaError):
            findings.validate("1", schema)
        num_schema = {"type": "integer", "minimum": 0}
        findings.validate(3, num_schema)
        with self.assertRaises(findings.SchemaError):
            findings.validate(-1, num_schema)

    def test_nested_object_and_items(self) -> None:
        schema = {
            "type": "object",
            "required": ["items"],
            "properties": {"items": {"type": "array", "minItems": 1,
                                     "items": {"type": "integer"}}},
            "additionalProperties": False,
        }
        findings.validate({"items": [1]}, schema)
        with self.assertRaises(findings.SchemaError):
            findings.validate({"items": []}, schema)
        with self.assertRaises(findings.SchemaError):
            findings.validate({"items": [1], "x": 2}, schema)

    def test_const(self) -> None:
        schema = {"const": "1.0.0"}
        findings.validate("1.0.0", schema)
        with self.assertRaises(findings.SchemaError):
            findings.validate("1.0.1", schema)


if __name__ == "__main__":
    unittest.main()
