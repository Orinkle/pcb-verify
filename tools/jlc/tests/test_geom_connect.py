"""tools.jlc.geom_connect 测试（B2-05 几何连通层：过孔 / 内层重建）。

基线（2026-12-12 首跑 rev3-4layer-out 实测钉死，不许回退）：

- 过孔：``Drill_PTH_Through_Via.DRL`` 坐标记录 **380** 条；
  ``NPTH`` 2 孔；``PTH`` 384 孔（380×0.30480 + 4×1.10002）+ 4 槽；
- 铜层图元（pads / tracks / regions）：
  GTL 1099 / 3505 / 19，GBL 388 / 1828 / 8，
  G1 388 / 752 / 1，G2 388 / 789 / 1；
- 连通分量总数 **568**；跨层分量 **112**；已匹配锚点 **717**（未匹配 0）；
- 网络摘要 **75** 个；NET_SPLIT 候选 **54** 个。

口径守卫：
- 只产出 reconstructed 重建值：每个分量 / 候选都带 ``source="reconstructed"``；
  重建结果不写回真值锚点集合（哈希前后不变），不参与 L0 判定。
- 过孔只出现在重建值栏；漏识别过孔 -> 380 断言红。
- NET_SPLIT：同网焊盘落 >1 分量 -> ``mismatch`` + 「待人工复核」，
  ``defect=False``，不直接判缺陷。
- 缺源 -> ``blocked_by_truth``，显式列出缺失文件；不 raise、不用空图冒充 0 过孔。
- 在场但改坏（未知单位 / 截断）-> :class:`GeomFormatError`（fail），不 skip。

只依赖 Python 标准库。
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from tools.jlc import geom_connect  # noqa: E402
from tools.jlc.geom_connect import (  # noqa: E402
    COPPER_LAYERS,
    DRILL_FILES,
    GeomFormatError,
    SOURCE_RECONSTRUCTED,
    analyze,
    evaluate_net_split,
)

GERBER_DIR = REPO_ROOT / "fixtures" / "official" / "rev3-4layer-out" / "gerber"
FP_JSON = GERBER_DIR / "FlyingProbeTesting.json"


def _copy_gerber_dir(dst: Path) -> None:
    """把 4 铜层 + 3 DRL 复制到临时目录（fixture 原件不被触碰）。"""
    dst.mkdir(parents=True, exist_ok=True)
    for _, fn, _ in COPPER_LAYERS:
        shutil.copy2(GERBER_DIR / fn, dst / fn)
    for _, fn in DRILL_FILES:
        shutil.copy2(GERBER_DIR / fn, dst / fn)


def _anchor_dump(anchors) -> str:
    """锚点集合稳定序列化（用于写回真值守卫的哈希前后比对）。"""
    rows = []
    for a in anchors:
        rows.append({
            "name": getattr(a, "name", ""),
            "ref": getattr(a, "ref", ""),
            "net": getattr(a, "net", ""),
            "x": getattr(a, "x", 0),
            "y": getattr(a, "y", 0),
            "layer": getattr(a, "layer", ""),
        })
    return hashlib.sha256(
        json.dumps(rows, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


_OFFICIAL_FIXTURE = REPO_ROOT / "fixtures" / "official" / "rev3-4layer-out"
requires_official = unittest.skipUnless(
    _OFFICIAL_FIXTURE.exists(),
    "fixtures/official 不入库（私有生产数据），本用例需要 rev3-4layer-out；"
    "把该目录放回 fixtures/official/ 后重跑",
)
@requires_official
class Rev3BaselineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tools.jlc import flyingprobe
        fp = flyingprobe.load(FP_JSON)
        cls.anchors = fp["anchors"]
        cls.before = _anchor_dump(cls.anchors)
        cls.report = analyze(GERBER_DIR, anchors=cls.anchors)

    def test_state_reconstructed(self):
        r = self.report
        self.assertEqual(r["state"], "reconstructed")
        self.assertIs(r["reconstructed"], True)
        self.assertEqual(r["source"], SOURCE_RECONSTRUCTED)

    def test_via_count_380(self):
        via = self.report["drills"]["VIA"]
        self.assertEqual(via["holes"], 380)
        self.assertEqual(via["slots"], 0)
        self.assertEqual(via["tool_diameter_distribution"], {"0.30480": 380})

    def test_drill_baselines(self):
        npth = self.report["drills"]["NPTH"]
        pth = self.report["drills"]["PTH"]
        self.assertEqual(npth["holes"], 2)
        self.assertEqual(npth["slots"], 0)
        self.assertFalse(npth["plated"])
        self.assertEqual(npth["tool_diameter_distribution"], {"0.70002": 2})
        self.assertEqual(pth["holes"], 384)
        self.assertEqual(pth["slots"], 4)
        self.assertTrue(pth["plated"])
        self.assertEqual(
            pth["tool_diameter_distribution"], {"0.30480": 380, "1.10002": 4}
        )

    def test_layer_baselines(self):
        layers = self.report["layers"]
        self.assertEqual(
            layers["GTL"],
            {"file": "Gerber_TopLayer.GTL", "name": "TopLayer",
             "pads": 1099, "tracks": 3505, "regions": 19},
        )
        self.assertEqual(
            layers["GBL"],
            {"file": "Gerber_BottomLayer.GBL", "name": "BottomLayer",
             "pads": 388, "tracks": 1828, "regions": 8},
        )
        self.assertEqual(
            layers["G1"],
            {"file": "Gerber_InnerLayer1.G1", "name": "InnerLayer1",
             "pads": 388, "tracks": 752, "regions": 1},
        )
        self.assertEqual(
            layers["G2"],
            {"file": "Gerber_InnerLayer2.G2", "name": "InnerLayer2",
             "pads": 388, "tracks": 789, "regions": 1},
        )

    def test_component_totals(self):
        comps = self.report["components"]
        self.assertEqual(len(comps), 568)
        cross = [c for c in comps if c["cross_layer"]]
        self.assertEqual(len(cross), 112)

    def test_every_component_tagged(self):
        valid_layers = {code for code, _, _ in COPPER_LAYERS}
        for comp in self.report["components"]:
            self.assertEqual(comp["source"], SOURCE_RECONSTRUCTED)
            self.assertTrue(comp["derived_from"])
            self.assertTrue(set(comp["derived_from"]) <= valid_layers)
            # derived_from 必须与分量实际层一致，不允许写死全层
            self.assertEqual(sorted(comp["derived_from"]), sorted(comp["layers"]))
            for pad in comp["pads"]:
                self.assertEqual(pad["source_file"] is not None, True)

    def test_net_summary_and_split(self):
        summary = self.report["net_summary"]
        self.assertEqual(len(summary), 75)
        split = self.report["net_split"]
        self.assertEqual(len(split), 54)
        for cand in split:
            self.assertEqual(cand["status"], "mismatch")
            self.assertIs(cand["defect"], False)
            self.assertEqual(cand["review"], "待人工复核")
            self.assertEqual(cand["source"], SOURCE_RECONSTRUCTED)
            self.assertIn(">1", cand["note"])

    def test_anchor_coverage(self):
        self.assertEqual(self.report["anchor_matched"], 717)
        self.assertEqual(self.report["anchor_unmatched"], 0)

    def test_truth_anchor_not_written_back(self):
        after = _anchor_dump(self.anchors)
        # 重建值写回真值锚点 -> 哈希变化；此处断言前后一致（守卫写回）
        self.assertEqual(self.before, after)


@requires_official
class MissingSourceTest(unittest.TestCase):
    def test_missing_drl_blocked_by_truth(self):
        with tempfile.TemporaryDirectory() as td:
            dst = Path(td)
            _copy_gerber_dir(dst)
            (dst / "Drill_PTH_Through_Via.DRL").unlink()
            rep = analyze(dst)
        self.assertEqual(rep["state"], "blocked_by_truth")
        self.assertIn("Drill_PTH_Through_Via.DRL", rep["missing_sources"])
        self.assertIsNone(rep["drills"])
        self.assertIsNone(rep["components"])
        # 缺源不得仍报 380；重建值不得冒充真值
        self.assertNotEqual(rep.get("drills", {}), {"VIA": {"holes": 380}})
        self.assertEqual(rep["source"], SOURCE_RECONSTRUCTED)

    def test_empty_dir_blocked_by_truth(self):
        with tempfile.TemporaryDirectory() as td:
            rep = analyze(Path(td))
        self.assertEqual(rep["state"], "blocked_by_truth")
        self.assertEqual(len(rep["missing_sources"]), 7)
        self.assertIsNone(rep["components"])

    def test_missing_does_not_raise(self):
        with tempfile.TemporaryDirectory() as td:
            dst = Path(td)
            _copy_gerber_dir(dst)
            (dst / "Gerber_InnerLayer1.G1").unlink()
            # 缺源分支不得 raise；返回 blocked 报告
            rep = analyze(dst)
        self.assertEqual(rep["state"], "blocked_by_truth")


@requires_official
class CorruptedContentTest(unittest.TestCase):
    def test_unknown_unit_raises(self):
        with tempfile.TemporaryDirectory() as td:
            dst = Path(td)
            _copy_gerber_dir(dst)
            p = dst / "Gerber_TopLayer.GTL"
            text = p.read_text(encoding="utf-8").replace("%MOMM*%", "%MOXX*%")
            p.write_text(text, encoding="utf-8")
            with self.assertRaises(GeomFormatError):
                analyze(dst)

    def test_truncated_gerber_raises(self):
        with tempfile.TemporaryDirectory() as td:
            dst = Path(td)
            _copy_gerber_dir(dst)
            p = dst / "Gerber_BottomLayer.GBL"
            text = p.read_text(encoding="utf-8").replace("M02*", "")
            p.write_text(text, encoding="utf-8")
            with self.assertRaises(GeomFormatError):
                analyze(dst)

    def test_truncated_drill_raises(self):
        with tempfile.TemporaryDirectory() as td:
            dst = Path(td)
            _copy_gerber_dir(dst)
            p = dst / "Drill_PTH_Through.DRL"
            text = p.read_text(encoding="utf-8").replace("M30", "")
            p.write_text(text, encoding="utf-8")
            with self.assertRaises(GeomFormatError):
                analyze(dst)


class NetSplitPureFunctionTest(unittest.TestCase):
    def _pad(self, x_mm: float, y_mm: float, layer: str = "GTL"):
        return {"layer": layer, "x": x_mm, "y": y_mm,
                "aperture_code": 10, "aperture_kind": "C",
                "source_file": "x", "source_line": 1}

    def test_split_across_two_components(self):
        comps = [
            {"component_id": "C000", "pads": [self._pad(1.0, 2.0)]},
            {"component_id": "C001", "pads": [self._pad(3.0, 4.0)]},
        ]
        # 锚点坐标为 mil；pad 为 mm，按 0.0254 换算对齐
        anchors = [
            {"net": "LED", "x": 1.0 / 0.0254, "y": 2.0 / 0.0254, "layer": "T"},
            {"net": "LED", "x": 3.0 / 0.0254, "y": 4.0 / 0.0254, "layer": "T"},
        ]
        summary, split, matched, unmatched = evaluate_net_split(anchors, comps)
        self.assertEqual(matched, 2)
        self.assertEqual(unmatched, 0)
        self.assertEqual(summary["LED"]["component_count"], 2)
        self.assertEqual(len(split), 1)
        cand = split[0]
        self.assertEqual(cand["status"], "mismatch")
        self.assertIs(cand["defect"], False)
        self.assertEqual(cand["review"], "待人工复核")
        # 不得直接判缺陷
        self.assertNotIn("defect=True", json.dumps(cand, ensure_ascii=False))

    def test_single_component_no_split(self):
        comps = [
            {"component_id": "C000",
             "pads": [self._pad(1.0, 2.0), self._pad(1.2, 2.2)]},
        ]
        anchors = [
            {"net": "RST", "x": 1.0 / 0.0254, "y": 2.0 / 0.0254, "layer": "T"},
            {"net": "RST", "x": 1.2 / 0.0254, "y": 2.2 / 0.0254, "layer": "T"},
        ]
        summary, split, matched, _ = evaluate_net_split(anchors, comps)
        self.assertEqual(matched, 2)
        self.assertEqual(summary["RST"]["component_count"], 1)
        self.assertEqual(split, [])


if __name__ == "__main__":
    unittest.main()
