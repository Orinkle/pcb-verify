"""tools.jlc.net_arbiter 测试（B2-03 双源网络归属仲裁）。

覆盖（含「改坏必红」反例，全部在临时目录造副本，不碰 fixture 原件）：
- 基线：网名 ``intersection=74 / only_a=0 / only_b=0``；成员 ``union=693``、
  ``sd=0``、``denominator=693``、``sd_ratio_text=0.000000``；
- 冲突副本：改一个引脚网名 -> 必须 ``mismatch`` 且点名 ``(ref, pad)``，
  且该键不计入成员 SD；
- 飞针覆盖反例：飞针表与两源冲突时，归属仍取两源，飞针 ``used_for_ownership=False``；
- 空网脚反例：24 个空网脚状态 ``unknown``，不得判成 ``mismatch``，不入比对域 D；
- 分母反例：分母必须是 ``|A ∪ B|=693``，不得用脚总数 717；
- 缺源反例：缺源退单源、``partial``、不冒充双源一致，不得 raise。
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from tools.jlc import net_arbiter, netlist_net, pcb_netlist  # noqa: E402

FIX = REPO_ROOT / "fixtures" / "official" / "rev3-4layer-out"
PCB = FIX / "pcb_netlist.txt"
NET = FIX / "netlist.net"

SOURCE_A = net_arbiter.SOURCE_A
SOURCE_B = net_arbiter.SOURCE_B


def _load_real():
    return pcb_netlist.load(PCB), netlist_net.load(NET)


def _mutated_pcb(mutator):
    data = json.loads(PCB.read_text(encoding="utf-8"))
    mutator(data)
    fd, tmp = tempfile.mkstemp(suffix=".json")
    try:
        Path(tmp).write_text(json.dumps(data), encoding="utf-8")
        return pcb_netlist.load(tmp)
    finally:
        Path(tmp).unlink(missing_ok=True)


def _set_pin(data, ref, pad, net):
    for comp in data["components"].values():
        if comp["props"].get("Designator", "").strip().upper() == ref:
            comp["pinInfoMap"][pad]["net"] = net


_OFFICIAL_FIXTURE = REPO_ROOT / "fixtures" / "official" / "rev3-4layer-out"
requires_official = unittest.skipUnless(
    _OFFICIAL_FIXTURE.exists(),
    "fixtures/official 不入库（私有生产数据），本用例需要 rev3-4layer-out；"
    "把该目录放回 fixtures/official/ 后重跑",
)
@requires_official
class TestBaselineArbitration(unittest.TestCase):
    def setUp(self):
        self.a, self.b = _load_real()
        self.rep = net_arbiter.arbitrate(self.a, self.b)

    def test_status_double_consistent(self):
        self.assertEqual(self.rep["status"], "double")
        self.assertTrue(self.rep["double_source_consistent"])
        self.assertEqual(self.rep["truth_status"], "verified")

    def test_net_name_nailed(self):
        nn = self.rep["net_name"]
        self.assertEqual(nn["intersection"], 74)
        self.assertEqual(nn["only_a"], 0)
        self.assertEqual(nn["only_b"], 0)
        self.assertEqual(nn["only_a_nets"], [])
        self.assertEqual(nn["only_b_nets"], [])

    def test_member_symmetric_diff_nailed(self):
        m = self.rep["member"]
        self.assertEqual(m["union"], 693)
        self.assertEqual(m["sd"], 0)
        self.assertEqual(m["denominator"], 693)
        self.assertEqual(m["sd_ratio"], 0.0)
        self.assertEqual(m["sd_ratio_text"], "0.000000")
        self.assertEqual(m["sd_keys"], [])
        self.assertEqual(m["mismatches"], [])
        self.assertEqual(m["multi_net"], [])

    def test_unused_24_unknown(self):
        m = self.rep["member"]
        self.assertEqual(len(m["unused"]), 24)
        for pin in m["unused"]:
            self.assertEqual(pin["status"], "unknown")
            self.assertNotEqual(pin["status"], "mismatch")
        # 空网脚不进比对域 D。
        member_keys = {(x["ref"], x["pad"]) for x in self.a["members"]}
        for pin in m["unused"]:
            self.assertNotIn((pin["ref"], pin["pad"]), member_keys)


@requires_official
class TestConflictCopy(unittest.TestCase):
    def test_mismatch_names_pin_not_counted_in_sd(self):
        _, b = _load_real()

        def _mut(data):
            _set_pin(data, "R1", "2", "ZZ_CONFLICT")

        a = _mutated_pcb(_mut)
        rep = net_arbiter.arbitrate(a, b)
        m = rep["member"]

        self.assertEqual(len(m["mismatches"]), 1)
        mm = m["mismatches"][0]
        # 冲突必须点名具体 (ref, pad)。
        self.assertEqual(mm["ref"], "R1")
        self.assertEqual(mm["pad"], "2")
        self.assertEqual(mm["net_a"], "ZZ_CONFLICT")
        self.assertEqual(mm["net_b"], "GND")
        # 两侧成员相同、仅网名不同 -> 不计入成员 SD。
        self.assertEqual(m["sd"], 0)
        self.assertEqual(m["denominator"], 693)
        self.assertFalse(rep["double_source_consistent"])


class TestMultiNet(unittest.TestCase):
    def test_same_key_side_diff_net_recorded_multi_not_sd(self):
        a = {"members": [
            {"ref": "R1", "pad": "1", "net": "NET_A"},
            {"ref": "R1", "pad": "1", "net": "NET_B"},
        ], "unused": []}
        b = {"members": [{"ref": "R1", "pad": "1", "net": "NET_A"}], "unused": []}
        rep = net_arbiter.arbitrate(a, b)
        m = rep["member"]
        self.assertEqual(len(m["multi_net"]), 1)
        self.assertEqual(m["multi_net"][0]["side"], SOURCE_A)
        self.assertEqual(m["multi_net"][0]["nets"], ["NET_A", "NET_B"])
        # MULTI_NET 键不并入成员对称差。
        self.assertEqual(m["sd"], 0)
        self.assertEqual(m["denominator"], 1)


@requires_official
class TestFlyingprobeNotOverride(unittest.TestCase):
    def test_flyingprobe_conflict_does_not_override(self):
        a, b = _load_real()
        fake_fp = {
            "source": "fake-fp.json",
            "anchors": [{"ref": "R1", "pad": "2", "net": "FP_WRONG"}],
        }
        rep = net_arbiter.arbitrate(a, b, flyingprobe=fake_fp)
        self.assertFalse(rep["flyingprobe"]["used_for_ownership"])
        # 归属仍以两源为准：基线一致，飞针错误网名不进入 mismatches。
        self.assertTrue(rep["double_source_consistent"])
        self.assertEqual(rep["member"]["mismatches"], [])


@requires_official
class TestDenominatorGuard(unittest.TestCase):
    def test_denominator_is_union_not_pin_total(self):
        a, b = _load_real()
        rep = net_arbiter.arbitrate(a, b)
        m = rep["member"]
        # 分母 = |A ∪ B| = 693，不是脚总数 717。
        self.assertEqual(m["denominator"], m["union"])
        self.assertEqual(m["denominator"], 693)
        self.assertNotEqual(m["denominator"], 717)
        # ratio 必须用 union 当分母。
        expected = f"{m['sd'] / m['denominator']:.6f}"
        self.assertEqual(m["sd_ratio_text"], expected)


@requires_official
class TestMissingSourceFallback(unittest.TestCase):
    def test_missing_pcb_falls_back_single_source(self):
        _, b = _load_real()
        rep = net_arbiter.arbitrate(None, b)
        self.assertEqual(rep["status"], "partial")
        self.assertEqual(rep["sources"][SOURCE_A], "missing")
        self.assertEqual(rep["sources"][SOURCE_B], "present")
        self.assertIn(SOURCE_A, rep["missing"])
        self.assertFalse(rep["double_source_consistent"])
        self.assertEqual(rep["truth_status"], "unknown")

    def test_missing_netlist_falls_back_single_source(self):
        a, _ = _load_real()
        rep = net_arbiter.arbitrate(a, None)
        self.assertEqual(rep["status"], "partial")
        self.assertIn(SOURCE_B, rep["missing"])
        self.assertFalse(rep["double_source_consistent"])

    def test_load_and_arbitrate_missing_path_no_raise(self):
        rep = net_arbiter.load_and_arbitrate(
            "/nonexistent/pcb_netlist.txt", str(NET)
        )
        self.assertEqual(rep["status"], "partial")
        self.assertIn(SOURCE_A, rep["missing"])
        self.assertFalse(rep["double_source_consistent"])

    def test_both_missing_no_raise(self):
        rep = net_arbiter.load_and_arbitrate("/no/a", "/no/b")
        self.assertEqual(rep["status"], "partial")
        self.assertEqual(rep["missing"], [SOURCE_A, SOURCE_B])
        self.assertEqual(rep["member"]["denominator"], 0)
        self.assertEqual(rep["member"]["sd_ratio_text"], "0.000000")


if __name__ == "__main__":
    unittest.main()
