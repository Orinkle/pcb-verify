"""tools.jlc.netlist_net 测试（B2-03 PROTEL NETLIST 2.0 netlist.net 解析）。

覆盖：
- rev3 三数钉死：``component_blocks=294 / net_blocks=74 / members=693``；
- 复合焊盘 ``J1-A4B9`` 按最后一个 ``-`` 切，焊盘号原样保留；
- 键归一化：ref 大写去空白、pad 去前导零；
- 头守卫 / 未闭合块硬守卫 raise（合成文本，不碰 fixture 原件）。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from tools.jlc import netlist_net  # noqa: E402

FIX = REPO_ROOT / "fixtures" / "official" / "rev3-4layer-out"
NET = FIX / "netlist.net"


_OFFICIAL_FIXTURE = REPO_ROOT / "fixtures" / "official" / "rev3-4layer-out"
requires_official = unittest.skipUnless(
    _OFFICIAL_FIXTURE.exists(),
    "fixtures/official 不入库（私有生产数据），本用例需要 rev3-4layer-out；"
    "把该目录放回 fixtures/official/ 后重跑",
)
@requires_official
class TestNetlistNetFixture(unittest.TestCase):
    def test_counts_nailed(self):
        rep = netlist_net.load(NET)
        self.assertEqual(rep["component_blocks"], 294)
        self.assertEqual(rep["net_blocks"], 74)
        self.assertEqual(len(rep["members"]), 693)

    def test_composite_pad_kept(self):
        rep = netlist_net.load(NET)
        hit = [m for m in rep["members"] if m["ref"] == "J1" and m["pad"] == "A4B9"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["net"], "VBUS")

    def test_nets_unique_sorted(self):
        rep = netlist_net.load(NET)
        self.assertEqual(rep["nets"], sorted(rep["nets"]))


class TestParsing(unittest.TestCase):
    def test_split_last_dash(self):
        ref, pad = netlist_net._split_member("U1-VSS_1")
        self.assertEqual((ref, pad), ("U1", "VSS_1"))
        ref, pad = netlist_net._split_member("J1-A4B9")
        self.assertEqual((ref, pad), ("J1", "A4B9"))

    def test_parse_synthetic(self):
        text = (
            "PROTEL NETLIST 2.0\n"
            "[\nDESIGNATOR\nR1\n]\n"
            "(\nGND\nR1-2 0402 Passive\nJ1-A1B12 FP-GND Passive\n)\n"
        )
        rep = netlist_net.parse(text, source="synthetic")
        self.assertEqual(rep["component_blocks"], 1)
        self.assertEqual(rep["net_blocks"], 1)
        self.assertEqual(len(rep["members"]), 2)
        by = {(m["ref"], m["pad"]): m["net"] for m in rep["members"]}
        self.assertEqual(by[("R1", "2")], "GND")
        self.assertEqual(by[("J1", "A1B12")], "GND")

    def test_header_guard_raises(self):
        with self.assertRaises(netlist_net.NetlistNetFormatError):
            netlist_net.parse("not a protel file\n")

    def test_unclosed_net_block_raises(self):
        text = "PROTEL NETLIST 2.0\n(\nGND\nR1-2 x\n"
        with self.assertRaises(netlist_net.NetlistNetFormatError):
            netlist_net.parse(text)

    def test_member_without_dash_raises(self):
        text = "PROTEL NETLIST 2.0\n(\nGND\nR1\n)\n"
        with self.assertRaises(netlist_net.NetlistNetFormatError):
            netlist_net.parse(text)


if __name__ == "__main__":
    unittest.main()
