"""tools.jlc.pcb_netlist 测试（B2-03 嘉立创 pcb_netlist.txt 解析）。

覆盖：
- rev3 四数钉死：``components=295 / pins=717 / with_net=693 / empty_net=24``；
- 样本 ``J1/13 -> net=GND`` 精确断言；
- 24 个空网脚进 ``unused``，状态由仲裁器记 ``unknown``，不进有网成员；
- 键归一化：ref 大写去空白、pad 去前导零、复合焊盘不拆；
- 结构漂移硬守卫 raise（合成数据，不碰 fixture 原件）。
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from tools.jlc import pcb_netlist  # noqa: E402

FIX = REPO_ROOT / "fixtures" / "official" / "rev3-4layer-out"
PCB = FIX / "pcb_netlist.txt"


def _load_tmp(mutator):
    """在临时副本上改一笔后走 :func:`pcb_netlist.load`，fixture 原件不被触碰。"""
    data = json.loads(PCB.read_text(encoding="utf-8"))
    mutator(data)
    fd, tmp = tempfile.mkstemp(suffix=".json")
    try:
        Path(tmp).write_text(json.dumps(data), encoding="utf-8")
        return pcb_netlist.load(tmp)
    finally:
        Path(tmp).unlink(missing_ok=True)


_OFFICIAL_FIXTURE = REPO_ROOT / "fixtures" / "official" / "rev3-4layer-out"
requires_official = unittest.skipUnless(
    _OFFICIAL_FIXTURE.exists(),
    "fixtures/official 不入库（私有生产数据），本用例需要 rev3-4layer-out；"
    "把该目录放回 fixtures/official/ 后重跑",
)
@requires_official
class TestPcbNetlistFixture(unittest.TestCase):
    def test_counts_nailed(self):
        rep = pcb_netlist.load(PCB)
        self.assertEqual(rep["components"], 295)
        self.assertEqual(rep["pins"], 717)
        self.assertEqual(rep["with_net"], 693)
        self.assertEqual(rep["empty_net"], 24)
        self.assertEqual(len(rep["members"]), 693)
        self.assertEqual(len(rep["unused"]), 24)

    def test_sample_j1_13_gnd(self):
        rep = pcb_netlist.load(PCB)
        hit = [m for m in rep["members"] if m["ref"] == "J1" and m["pad"] == "13"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["net"], "GND")

    def test_empty_pins_not_in_members(self):
        rep = pcb_netlist.load(PCB)
        member_keys = {(m["ref"], m["pad"]) for m in rep["members"]}
        for pin in rep["unused"]:
            self.assertNotIn((pin["ref"], pin["pad"]), member_keys)
        refs = sorted({p["ref"] for p in rep["unused"]})
        self.assertIn("J1", refs)
        self.assertIn("U1", refs)
        self.assertIn("U4", refs)
        self.assertIn("U5", refs)

    def test_nets_unique_sorted(self):
        rep = pcb_netlist.load(PCB)
        self.assertEqual(rep["nets"], sorted(rep["nets"]))


class TestNormalization(unittest.TestCase):
    def test_ref_upper_strip(self):
        self.assertEqual(pcb_netlist.norm_ref(" j1 "), "J1")

    def test_pad_lstrip_zeros(self):
        self.assertEqual(pcb_netlist.norm_pad("013"), "13")
        self.assertEqual(pcb_netlist.norm_pad("000"), "0")

    def test_composite_pad_kept(self):
        self.assertEqual(pcb_netlist.norm_pad("A1B12"), "A1B12")
        self.assertEqual(pcb_netlist.norm_pad("A4B9"), "A4B9")

    def test_parse_synthetic_normalizes(self):
        data = {
            "components": {
                "u1": {
                    "props": {"Designator": " u1 "},
                    "pinInfoMap": {
                        "07": {"number": "07", "net": "NET_A"},
                        "A4B9": {"number": "A4B9", "net": "VBUS"},
                        "9": {"number": "9", "net": ""},
                    },
                }
            }
        }
        rep = pcb_netlist.parse(data, source="synthetic")
        self.assertEqual(rep["components"], 1)
        self.assertEqual(rep["pins"], 3)
        self.assertEqual(rep["with_net"], 2)
        self.assertEqual(rep["empty_net"], 1)
        by = {(m["ref"], m["pad"]): m["net"] for m in rep["members"]}
        self.assertEqual(by[("U1", "7")], "NET_A")
        self.assertEqual(by[("U1", "A4B9")], "VBUS")
        self.assertEqual((rep["unused"][0]["ref"], rep["unused"][0]["pad"]), ("U1", "9"))


@requires_official
class TestGuard(unittest.TestCase):
    def test_missing_components_raises(self):
        with self.assertRaises(pcb_netlist.PcbNetlistFormatError):
            pcb_netlist.parse({"version": "2.0.0"})

    def test_component_not_object_raises(self):
        with self.assertRaises(pcb_netlist.PcbNetlistFormatError):
            pcb_netlist.parse({"components": {"x": "not-a-dict"}})

    def test_net_not_string_raises(self):
        data = {"components": {"u1": {"props": {"Designator": "U1"},
                                       "pinInfoMap": {"1": {"number": "1", "net": 5}}}}}
        with self.assertRaises(pcb_netlist.PcbNetlistFormatError):
            pcb_netlist.parse(data)

    def test_mutated_copy_parses_independent(self):
        def _mut(data):
            for comp in data["components"].values():
                if comp["props"].get("Designator") == "R1":
                    comp["pinInfoMap"]["2"]["net"] = "NET_FAKE"
        rep = _load_tmp(_mut)
        hit = [m for m in rep["members"] if m["ref"] == "R1" and m["pad"] == "2"]
        self.assertEqual(hit[0]["net"], "NET_FAKE")


if __name__ == "__main__":
    unittest.main()
