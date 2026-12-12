"""tools.jlc.flyingprobe 测试（B2-02 飞针表解析与清洗）。

覆盖：
- rev3 四数钉死：``rows=727 / unique=717 / dropped=10 / dup_groups=6``；
- ``J1_13`` / ``J1_14`` 双物理站点展开为两条坐标，专门用例；
- ``J2_1…4`` 同坐标重复行整行剔除，专门用例；
- ``NET_1…NET_24`` 映射 ``unassigned``，``assigned_net_count=693``，
  净网名集合正则断言不含 ``NET_\\d+``；
- blink 6 对坐标与 pad-truth 直等（mil、Y 不取反），残差 ≤ 0.04 mil；
- 硬守卫：``lengthUnit=mm`` / ``PIN_TYPE=VIA`` / fields 漂移必须 raise
  （临时副本，不碰 fixture 原件）。
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from tools.jlc import flyingprobe  # noqa: E402

REV3 = REPO_ROOT / "fixtures" / "official" / "rev3-4layer-out" / "gerber" / "FlyingProbeTesting.json"
BLINK = REPO_ROOT / "fixtures" / "blink" / "out" / "gerber" / "FlyingProbeTesting.json"
BLINK_TRUTH = REPO_ROOT / "fixtures" / "blink" / "pad-truth.json"

PLACEHOLDER = re.compile(r"^NET_\d+$")


def _load_tmp(mutator):
    """在临时副本上改一笔后走 :func:`flyingprobe.load`，fixture 原件不被触碰。"""
    data = json.loads(REV3.read_text(encoding="utf-8"))
    mutator(data)
    fd, tmp = tempfile.mkstemp(suffix=".json")
    try:
        with open(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return flyingprobe.load(tmp)
    finally:
        Path(tmp).unlink()


_OFFICIAL_FIXTURE = REPO_ROOT / "fixtures" / "official" / "rev3-4layer-out"
requires_official = unittest.skipUnless(
    _OFFICIAL_FIXTURE.exists(),
    "fixtures/official 不入库（私有生产数据），本用例需要 rev3-4layer-out；"
    "把该目录放回 fixtures/official/ 后重跑",
)
@requires_official
class Rev3ReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = flyingprobe.load(REV3)

    def test_counts_pinned(self):
        r = self.report
        self.assertEqual(r["rows"], 727)
        self.assertEqual(r["unique"], 717)
        self.assertEqual(r["dropped"], 10)
        self.assertEqual(r["dup_groups"], 6)

    def test_assigned_net_count(self):
        self.assertEqual(self.report["assigned_net_count"], 693)
        self.assertEqual(self.report["unassigned_net_count"], 24)

    def test_placeholder_nets_mapped_unassigned(self):
        for name in self.report["nets"]:
            self.assertIsNone(PLACEHOLDER.match(name))
        anchors = {a.name: a for a in self.report["anchors"]}
        for ph in ("J1_A8", "J1_B8", "U1_11", "U4_4", "U5_10"):
            self.assertEqual(anchors[ph].net, flyingprobe.UNASSIGNED)

    def test_multi_site_j1_expanded_two_sites(self):
        anchors = {a.name: a for a in self.report["anchors"]}
        for name in ("J1_13", "J1_14"):
            a = anchors[name]
            self.assertTrue(a.multi_site)
            self.assertEqual(len(a.sites), 2)
        groups = {g["name"]: g for g in self.report["duplicate_groups"]}
        self.assertEqual(groups["J1_13"]["action"], "expand_sites")
        self.assertEqual(groups["J1_14"]["action"], "expand_sites")

    def test_same_coord_j2_duplicates_dropped(self):
        anchors = {a.name: a for a in self.report["anchors"]}
        for name in ("J2_1", "J2_2", "J2_3", "J2_4"):
            a = anchors[name]
            self.assertFalse(a.multi_site)
            self.assertEqual(len(a.sites), 1)
        groups = {g["name"]: g for g in self.report["duplicate_groups"]}
        for name in ("J2_1", "J2_2", "J2_3", "J2_4"):
            self.assertEqual(groups[name]["kind"], "same_coordinate")
            self.assertEqual(groups[name]["action"], "drop_duplicate_rows")
        names = [a.name for a in self.report["anchors"]]
        self.assertEqual(len(names), len(set(names)))

    def test_fixture_layer_and_type_without_via(self):
        for a in self.report["anchors"]:
            self.assertIn(a.layer, ("T", "B"))
            self.assertIn(a.pin_type, ("SMD", "DIP"))


class BlinkCoordinateTest(unittest.TestCase):
    def test_blink_matches_pad_truth_mil_no_y_flip(self):
        report = flyingprobe.load(BLINK)
        truth = {
            (p["ref"], p["num"]): p
            for p in json.loads(BLINK_TRUTH.read_text(encoding="utf-8"))["pads"]
        }
        self.assertEqual(len(report["anchors"]), 6)
        max_residual = 0.0
        for a in report["anchors"]:
            pad = truth[(a.ref, a.num)]
            self.assertEqual(a.y, pad["y"])  # Y 不取反
            max_residual = max(
                max_residual, abs(a.x - pad["x"]), abs(a.y - pad["y"])
            )
        self.assertLessEqual(round(max_residual, 4), 0.04)


@requires_official
class GuardTest(unittest.TestCase):
    def test_unit_mm_must_raise_no_silent_conversion(self):
        def mutator(data):
            data["lengthUnit"] = "mm"

        with self.assertRaises(flyingprobe.FlyingProbeFormatError):
            _load_tmp(mutator)

    def test_pin_type_via_must_raise(self):
        def mutator(data):
            data["pins"]["rows"][0][5] = "VIA"

        with self.assertRaises(flyingprobe.FlyingProbeFormatError):
            _load_tmp(mutator)

    def test_fields_drift_must_raise(self):
        def mutator(data):
            data["pins"]["fields"].pop()

        with self.assertRaises(flyingprobe.FlyingProbeFormatError):
            _load_tmp(mutator)


if __name__ == "__main__":
    unittest.main()