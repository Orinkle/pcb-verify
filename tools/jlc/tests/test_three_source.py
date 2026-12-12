"""tools.jlc.three_source 测试（B2-04 三源对齐归因与口径纠正，Wave 2）。

覆盖（含「改坏必红」反例，合成事实注入，不碰 fixture 原件）：
- K 组四数真断言：``166/141/28/125``（KiCad 转换器产物，非嘉立创原生）；
- J 组四数真断言：``727/717/719/8``（嘉立创原生）；
- 原因码 7 个、顺序即优先级；J1 差 2 归合并焊盘、U6 差 1 归非电气标记件、
  24 空网脚归 UNUSED_PIN；K 组层粒度 / 网名体系各归其码；
- 分母守卫：覆盖率分母 719、成员对称差分母 693；拒绝 295/294/74；
- 阻断实证：无法归因差值 -> ``UNATTRIBUTED`` 且 exit != 0；并列不定序 ->
  ``AMBIGUOUS`` 且 exit != 0；
- 结论句必须同时出现在研究文档与模块源码。
"""

from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from tools.jlc import three_source as ts  # noqa: E402

DOC = REPO_ROOT / "docs" / "research" / "three-source-attribution.md"
MODULE = REPO_ROOT / "tools" / "jlc" / "three_source.py"


def _load():
    return ts.load_kicad(), ts.load_official()


_OFFICIAL_FIXTURE = REPO_ROOT / "fixtures" / "official" / "rev3-4layer-out"
requires_official = unittest.skipUnless(
    _OFFICIAL_FIXTURE.exists(),
    "fixtures/official 不入库（私有生产数据），本用例需要 rev3-4layer-out；"
    "把该目录放回 fixtures/official/ 后重跑",
)
@requires_official
class TestKicadCounts(unittest.TestCase):
    def setUp(self):
        self.k, self.j = _load()

    def test_four_counts(self):
        self.assertEqual(self.k["fp_pins"], 166)
        self.assertEqual(self.k["pad_truth"], 141)
        self.assertEqual(self.k["with_net"], 28)
        self.assertEqual(self.k["unique_coord_layer"], 125)

    def test_layer_granularity(self):
        self.assertEqual(set(self.k["pt_layer_distribution"]), {1, 2, 12})
        self.assertEqual(self.k["pt_layer_distribution"][12], 25)
        self.assertEqual(set(self.k["fp_layer_distribution"]), {"T", "B"})

    def test_net_name_intersection(self):
        self.assertEqual(self.k["net_name_intersection_count"], 3)
        self.assertEqual(
            set(self.k["net_name_intersection"]),
            {"+3.3V", "GND", "Net-(U2--)"},
        )


@requires_official
class TestOfficialCounts(unittest.TestCase):
    def setUp(self):
        self.k, self.j = _load()

    def test_four_counts(self):
        self.assertEqual(self.j["fp_rows"], 727)
        self.assertEqual(self.j["unique"], 717)
        self.assertEqual(self.j["padCount"], 719)
        self.assertEqual(self.j["pad_array"], 8)

    def test_pnp_and_components(self):
        self.assertEqual(self.j["pnp_rows"], 295)
        self.assertEqual(self.j["pnp_pins"], 719)
        self.assertEqual(self.j["fp_components"], 294)
        self.assertEqual(self.j["j1_pnp_pins"], 16)
        self.assertEqual(self.j["j1_fp_entries"], 14)
        self.assertEqual(self.j["unused_pin_count"], 24)

    def test_pad_truth_pads(self):
        self.assertEqual(self.j["pad_truth_pads"], list(ts.J_PAD_TRUTH_PADS))

    def test_pad_truth_coverage(self):
        rep = ts.build_report(kicad=self.k, official=self.j)
        cov = rep["pad_truth_coverage"]
        self.assertEqual(cov["pads"], 8)
        self.assertEqual(cov["padCount"], 719)
        self.assertEqual(cov["ratio_text"], "0.011127")

    def test_denominator_guard(self):
        ts.guard_denominator("PAD_TRUTH_COVERAGE", 719)
        ts.guard_denominator("MEMBER_SD", 693)
        for bad in (295, 294, 74, 717, 693):
            with self.assertRaises(ts.AttributionError):
                ts.guard_denominator("PAD_TRUTH_COVERAGE", bad)
        for bad in (295, 294, 74, 719, 717):
            with self.assertRaises(ts.AttributionError):
                ts.guard_denominator("MEMBER_SD", bad)
        with self.assertRaises(ts.AttributionError):
            ts.guard_denominator("NO_SUCH_KIND", 1)


@requires_official
class TestAttributionDistribution(unittest.TestCase):
    def setUp(self):
        self.rep = ts.build_report()

    def test_status_attributed(self):
        self.assertEqual(self.rep["status"], "ATTRIBUTED")
        self.assertEqual(self.rep["residual"], [])
        self.assertEqual(self.rep["unassigned"], [])
        self.assertEqual(self.rep["ambiguous"], [])

    def test_code_order_seven(self):
        self.assertEqual(len(ts.CODE_ORDER), 7)
        self.assertEqual(set(ts.CODE_ORDER), set(ts.CODE_META))

    def test_official_code_members(self):
        a = self.rep["attribution"]

        name_site = a[ts.DUP_NAME_SITE]
        self.assertEqual(
            sorted(s for e in name_site for s in e["subjects"]),
            ["J1_13", "J1_14"],
        )
        self.assertEqual(sum(e["measure"] for e in name_site), 6)

        row_coord = a[ts.DUP_ROW_COORD]
        self.assertEqual(
            sorted(s for e in row_coord for s in e["subjects"]),
            ["J2_1", "J2_2", "J2_3", "J2_4"],
        )
        self.assertEqual(sum(e["measure"] for e in row_coord), 4)

        j1 = a[ts.PNP_VS_FOOTPRINT_J1]
        self.assertEqual([s for e in j1 for s in e["subjects"]], ["J1"])
        self.assertEqual(sum(e["measure"] for e in j1), 2)

        mark = a[ts.NON_ELEC_MARK]
        self.assertEqual([s for e in mark for s in e["subjects"]], ["U6"])
        self.assertEqual(sum(e["measure"] for e in mark), 1)

        unused = a[ts.UNUSED_PIN]
        self.assertEqual(sum(e["measure"] for e in unused), 24)

    def test_kicad_code_members(self):
        a = self.rep["attribution"]
        layer = a[ts.LAYER_GRANULARITY]
        self.assertEqual(layer[0]["group"], "kicad")
        net = a[ts.NET_NAME_SYSTEM]
        self.assertEqual(net[0]["group"], "kicad")
        self.assertEqual(net[0]["measure"], 3)

    def test_no_mounting_hole_code(self):
        for code in ts.CODE_ORDER:
            self.assertNotIn("HOLE", code)
        # 719-717=2 必须归 J1 合并焊盘，不得记定位孔 / 过孔 / PNP 产物。
        j1 = self.rep["attribution"][ts.PNP_VS_FOOTPRINT_J1]
        self.assertEqual(sum(e["measure"] for e in j1), 2)


class TestConclusionSentence(unittest.TestCase):
    def test_doc_contains_conclusion(self):
        text = DOC.read_text(encoding="utf-8")
        self.assertIn(ts.CONCLUSION, text)

    def test_module_contains_conclusion(self):
        text = MODULE.read_text(encoding="utf-8")
        self.assertIn(ts.CONCLUSION, text)


@requires_official
class TestBlockingUnattributed(unittest.TestCase):
    def test_unattributed_fact_blocks(self):
        facts = [{
            "fact_id": "unknown_gap",
            "group": "official",
            "subjects": ["Z99"],
            "measure": 1,
            "candidates": [],
        }]
        attr = ts.attribute_facts(facts)
        self.assertEqual(attr["status"], "UNATTRIBUTED")
        self.assertEqual(len(attr["unassigned"]), 1)

        stderr = io.StringIO()
        stdout = io.StringIO()
        with redirect_stderr(stderr), redirect_stdout(stdout):
            rc = ts.run(facts=facts)
        self.assertNotEqual(rc, 0)
        self.assertIn("UNATTRIBUTED", stderr.getvalue())

    def test_ambiguous_tie_blocks(self):
        facts = [{
            "fact_id": "tie_gap",
            "group": "official",
            "subjects": ["J1"],
            "measure": 2,
            "candidates": [ts.PNP_VS_FOOTPRINT_J1, ts.NON_ELEC_MARK],
            "tie": True,
        }]
        attr = ts.attribute_facts(facts)
        self.assertEqual(attr["status"], "AMBIGUOUS")
        self.assertEqual(len(attr["ambiguous"]), 1)

        stderr = io.StringIO()
        stdout = io.StringIO()
        with redirect_stderr(stderr), redirect_stdout(stdout):
            rc = ts.run(facts=facts)
        self.assertNotEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
