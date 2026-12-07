"""router 选型规则单测：规则矩阵与缺字段报错。"""

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from skills.router import select_variant  # noqa: E402


class TestRouter(unittest.TestCase):
    def test_ci_wins_over_all_other_flags(self) -> None:
        result = select_variant(
            {"project": True, "ci": True, "report": True, "mode_a": True}
        )
        self.assertEqual(result["variant"], "v4")

    def test_project_and_report_select_v2(self) -> None:
        result = select_variant(
            {"project": True, "ci": False, "report": True, "mode_a": False}
        )
        self.assertEqual(result["variant"], "v2")

    def test_no_project_selects_v1(self) -> None:
        result = select_variant(
            {"project": False, "ci": False, "report": True, "mode_a": False}
        )
        self.assertEqual(result["variant"], "v1")

    def test_mode_a_without_report_selects_v3(self) -> None:
        result = select_variant(
            {"project": True, "ci": False, "report": False, "mode_a": True}
        )
        self.assertEqual(result["variant"], "v3")

    def test_default_selects_v0(self) -> None:
        result = select_variant(
            {"project": True, "ci": False, "report": False, "mode_a": False}
        )
        self.assertEqual(result["variant"], "v0")

    def test_missing_flag_raises(self) -> None:
        with self.assertRaises(ValueError):
            select_variant({"project": True})

    def test_reason_is_nonempty(self) -> None:
        for flags in (
            {"project": True, "ci": False, "report": True, "mode_a": True},
            {"project": False, "ci": False, "report": False, "mode_a": False},
        ):
            self.assertTrue(select_variant(flags)["reason"].strip())


if __name__ == "__main__":
    unittest.main()
