"""tools.jlc.eprj3 摄取库自测。

覆盖：
- 真实 fixture（索引 JSON 文件形态）可 load，counts / 明细与 fixture 一致；
- 文件夹化目录形态可 load；
- 坏 JSON / 路径不存在 / 空目录抛 :class:`Eprj3Error`；
- 缺字段 / 缺 footprint 不崩，填 None 并记 warning；
- load 全程只读，不改工程目录。
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from tools.jlc import eprj3  # noqa: E402

FIXTURE_INDEX = REPO_ROOT / "fixtures" / "blink" / "blink.eprj3"
FIXTURE_PCB = REPO_ROOT / "fixtures" / "blink" / "pcb" / "PCB1.epcb2"

# 由 fixture 手工数出的实测口径（见 docs/research/eprj3-ingest-2026-12-09.md）。
EXPECTED_COUNTS = {"pads": 6, "nets": 3, "components": 3, "sheets": 1}
EXPECTED_NET_NAMES = {"CTRL", "GND", "LED_A"}
EXPECTED_REFDES = {"J1", "R1", "D1"}
# 真值（mil，pad-truth.json）× 0.0254 mm，按 refdes + 焊盘号定位。
EXPECTED_PADS = {
    ("J1", "1"): (1.27, 3.81, "CTRL"),
    ("J1", "2"): (3.81, 3.81, "GND"),
    ("R1", "1"): (5.342636, 3.81, "CTRL"),
    ("R1", "2"): (6.849364, 3.81, "LED_A"),
    ("D1", "1"): (9.67994, 3.81, "LED_A"),
    ("D1", "2"): (8.10006, 3.81, "GND"),
}


class Eprj3LoadCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="eprj3-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write_index(self, root: Path, payload: dict) -> Path:
        idx = root / "Board.eprj3"
        idx.write_text(json.dumps(payload), encoding="utf-8")
        return idx

    # --------------------------- 真实 fixture --------------------------- #

    def test_load_fixture_index_file(self) -> None:
        result = eprj3.load(FIXTURE_INDEX)

        self.assertEqual(result["counts"], EXPECTED_COUNTS)
        self.assertEqual({n["name"] for n in result["nets"]}, EXPECTED_NET_NAMES)
        self.assertEqual(
            {c["refdes"] for c in result["components"]}, EXPECTED_REFDES,
        )
        # 每个网络的 pad_count 与 PAD_NET 关联条数一致。
        for net in result["nets"]:
            self.assertEqual(
                net["pad_count"],
                sum(1 for p in result["pads"] if p["net"] == net["name"]),
            )

        pads = {(p["refdes"], p["num"]): p for p in result["pads"]}
        self.assertEqual(set(pads), set(EXPECTED_PADS))
        for key, (x_mm, y_mm, net) in EXPECTED_PADS.items():
            pad = pads[key]
            self.assertAlmostEqual(pad["x_mm"], x_mm, places=5)
            self.assertAlmostEqual(pad["y_mm"], y_mm, places=5)
            self.assertEqual(pad["net"], net)
            self.assertIsNotNone(pad["layer"])

        # 元件明细字段齐全；拿不到的字段允许 None，这里 fixture 都有值。
        for comp in result["components"]:
            self.assertIn(comp["refdes"], EXPECTED_REFDES)
            self.assertIsNotNone(comp["value"])
            self.assertIsNotNone(comp["x_mm"])
            self.assertIsNotNone(comp["y_mm"])

    def test_fixture_load_is_read_only(self) -> None:
        before = {
            p: (p.stat().st_mtime_ns, p.stat().st_size)
            for p in FIXTURE_INDEX.parent.rglob("*") if p.is_file()
        }
        eprj3.load(FIXTURE_INDEX)
        after = {
            p: (p.stat().st_mtime_ns, p.stat().st_size)
            for p in FIXTURE_INDEX.parent.rglob("*") if p.is_file()
        }
        self.assertEqual(before, after)

    # --------------------------- 目录形态 --------------------------- #

    def test_load_folder_form(self) -> None:
        proj = self.tmp / "Board.eprj3"
        pcb_dir = proj / "pcb"
        sch_dir = proj / "sch" / "Schematic1"
        pcb_dir.mkdir(parents=True)
        sch_dir.mkdir(parents=True)

        index = {
            "name": "Board",
            "profile": {
                "schematics": {"6517": {"uuid": "6517", "name": "Schematic1"}},
                "sheets": {"58cb": {"uuid": "58cb", "title": "P1"}},
                "pcbs": {"3381": {"uuid": "3381", "title": "PCB1"}},
            },
        }
        self._write_index(proj, index)
        shutil.copy(FIXTURE_PCB, pcb_dir / "PCB1.epcb2")
        (sch_dir / "P1.esch2").write_text(
            '{"type": "DOCHEAD"}||{"docType": "SCH"}|\n', encoding="utf-8")

        result = eprj3.load(proj)
        self.assertEqual(result["counts"], EXPECTED_COUNTS)
        self.assertEqual({n["name"] for n in result["nets"]}, EXPECTED_NET_NAMES)

    def test_load_index_file_alongside_dirs(self) -> None:
        # 文件形态：索引文件旁就是 pcb/、sch/（与 fixture 布局一致）。
        root = self.tmp / "proj"
        pcb_dir = root / "pcb"
        pcb_dir.mkdir(parents=True)
        self._write_index(root, {"profile": {"sheets": {"s1": {}}}})
        shutil.copy(FIXTURE_PCB, pcb_dir / "PCB1.epcb2")

        result = eprj3.load(root / "Board.eprj3")
        self.assertEqual(result["counts"]["pads"], 6)
        self.assertEqual(result["counts"]["components"], 3)

    # --------------------------- 错误路径 --------------------------- #

    def test_bad_json_raises(self) -> None:
        bad = self.tmp / "broken.eprj3"
        bad.write_text("this is not json {{{", encoding="utf-8")
        with self.assertRaises(eprj3.Eprj3Error) as ctx:
            eprj3.load(bad)
        msg = str(ctx.exception)
        self.assertIn("broken.eprj3", msg)
        self.assertIn("not valid JSON", msg)
        self.assertIn("supported forms", msg)

    def test_missing_path_raises(self) -> None:
        with self.assertRaises(eprj3.Eprj3Error) as ctx:
            eprj3.load(self.tmp / "nope.eprj3")
        self.assertIn("does not exist", str(ctx.exception))

    def test_empty_folder_raises(self) -> None:
        empty = self.tmp / "empty.eprj3"
        empty.mkdir()
        with self.assertRaises(eprj3.Eprj3Error) as ctx:
            eprj3.load(empty)
        self.assertIn("no .eprj3 index", str(ctx.exception))

    # --------------------------- 缺字段不崩 --------------------------- #

    def test_missing_profile_fields_do_not_crash(self) -> None:
        root = self.tmp / "minimal.eprj3"
        (root / "pcb").mkdir(parents=True)
        self._write_index(root, {"profile": {}})

        result = eprj3.load(root)
        self.assertEqual(
            result["counts"], {"pads": 0, "nets": 0, "components": 0, "sheets": 0},
        )
        self.assertEqual(result["pads"], [])
        self.assertEqual(result["nets"], [])
        self.assertEqual(result["components"], [])
        self.assertTrue(result["warnings"])

    def test_pad_without_footprint_resolves_to_none(self) -> None:
        root = self.tmp / "partial.eprj3"
        pcb_dir = root / "pcb"
        pcb_dir.mkdir(parents=True)
        self._write_index(root, {"profile": {"sheets": {"s1": {}}}})

        doc = (
            '{"type":"DOCHEAD","ticket":1}||{"docType":"PCB","uuid":"p1"}|\n'
            '{"type":"COMPONENT","ticket":2,"id":"c1"}||'
            '{"x":100,"y":200,"angle":0,"attrs":{}}|\n'
            '{"type":"ATTR","ticket":3,"id":"a1"}||'
            '{"parentId":"c1","key":"Designator","value":"U1"}|\n'
            '{"type":"PAD_NET","ticket":4,"id":"[\\"PAD_NET\\",\\"c1\\",\\"1\\",\\"px\\"]"}||'
            '{"padNet":"N1"}|\n'
            '{"type":"NET","ticket":5,"id":"[\\"NET\\",\\"N1\\"]"}||{}|\n'
        )
        (pcb_dir / "Board1.epcb2").write_text(doc, encoding="utf-8")

        result = eprj3.load(root)
        self.assertEqual(result["counts"]["components"], 1)
        self.assertEqual(result["counts"]["nets"], 1)
        self.assertEqual(result["counts"]["pads"], 1)
        pad = result["pads"][0]
        self.assertIsNone(pad["x_mm"])
        self.assertIsNone(pad["y_mm"])
        self.assertIsNone(pad["layer"])
        self.assertEqual(pad["net"], "N1")
        self.assertTrue(any("footprint pad not found" in w for w in result["warnings"]))


if __name__ == "__main__":
    unittest.main()
