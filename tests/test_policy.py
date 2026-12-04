"""W4 policy 自测：无 PyYAML 子集读取器、默认策略快照、缺字段显式报错。"""

import tempfile
import unittest
from pathlib import Path

from kernel import policy


class TestYamlSubset(unittest.TestCase):
    def test_nested_map_list_scalars(self) -> None:
        text = """
# 注释行
schema_version: "1.1.1"
mode: observe
enabled: true
count: 3
ratio: 0.02
tolerance:
  endpoint_snap: 0.02
  labels:
    - a
    - b
severity:
  - codes:
      - X
      - Y
    floor: blocker
"""
        data = policy.parse_yaml_subset(text)
        self.assertEqual(data["schema_version"], "1.1.1")
        self.assertEqual(data["mode"], "observe")
        self.assertTrue(data["enabled"])
        self.assertEqual(data["count"], 3)
        self.assertAlmostEqual(data["ratio"], 0.02)
        self.assertEqual(data["tolerance"]["endpoint_snap"], 0.02)
        self.assertEqual(data["tolerance"]["labels"], ["a", "b"])
        self.assertEqual(data["severity"][0]["codes"], ["X", "Y"])
        self.assertEqual(data["severity"][0]["floor"], "blocker")


class TestDefaultPolicy(unittest.TestCase):
    def test_load_default_snapshot(self) -> None:
        p = policy.load_policy()
        self.assertEqual(p.schema_version, "1.1.2")
        self.assertEqual(p.mode, "observe")
        self.assertEqual(p.checks, [
            "pad_count", "multi_pin_net_count", "net_size_distribution",
            "net_name_unique_mapping", "pad_net_assignment",
        ])
        self.assertAlmostEqual(p.tolerance["endpoint_snap"], 0.02)
        self.assertAlmostEqual(p.tolerance["track_join"], 0.02)
        self.assertFalse(p.non_orthogonal_enabled)
        self.assertTrue(p.require_unique_mapping)
        floors = {c: e["floor"] for e in p.severity_floor for c in e["codes"]}
        self.assertEqual(floors["OPEN_CIRCUIT"], "blocker")
        self.assertEqual(floors["SHORT_CIRCUIT"], "blocker")
        self.assertEqual(floors["NON_ORTHOGONAL_TRACK"], "important")
        self.assertEqual(floors["POUR_GEOMETRY_UNSUPPORTED"], "blocker")
        self.assertEqual(len(p.sha256), 64)

    def test_missing_required_field_raises(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".yml", delete=False) as fh:
            fh.write("schema_version: \"1.1.1\"\n")
            path = fh.name
        try:
            with self.assertRaises(policy.PolicyError):
                policy.load_policy(path)
        finally:
            Path(path).unlink()

    def test_missing_file_raises(self) -> None:
        with self.assertRaises(policy.PolicyError):
            policy.load_policy("/nonexistent/policy.yml")


if __name__ == "__main__":
    unittest.main()
