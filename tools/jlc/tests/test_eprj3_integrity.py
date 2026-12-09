"""``tools.jlc.eprj3`` 完整性 gate 测试。

覆盖：
- 完整样本（body 齐全）→ ``degraded=False``；
- 剥离样本（body 大面积为空）→ ``degraded=True``；
- ``integrity`` 结构正确：``total`` 等于文件内该类型实际记录条数，
  ``empty`` 等于空 body 条数，``ratio = (total - empty) / total``；
- 仓库夹具 ``fixtures/blink`` 实测完整、不被误判。
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from tools.jlc import eprj3  # noqa: E402

BLINK = REPO_ROOT / "fixtures" / "blink" / "blink.eprj3"


def _write_project(tmp: Path, pcb_lines: list[str]) -> Path:
    """在临时目录里造一个最小可解析工程，返回索引文件路径。"""
    proj = tmp / "Board.eprj3-proj"
    (proj / "pcb").mkdir(parents=True)
    (proj / "sch").mkdir(parents=True)
    (proj / "Board.eprj3").write_text(
        json.dumps({"name": "Board", "profile": {}}), encoding="utf-8"
    )
    (proj / "sch" / "S1.esch2").write_text('{"type": "sheet"}\n', encoding="utf-8")
    (proj / "pcb" / "PCB1.epcb2").write_text(
        "\n".join(pcb_lines) + "\n", encoding="utf-8"
    )
    return proj / "Board.eprj3"


def _component_line(comp_id: str, body: dict | None) -> str:
    header = json.dumps(
        {"type": "COMPONENT", "id": json.dumps(["COMPONENT", comp_id])}
    )
    if body is None:
        return f"{header}|||"
    return f"{header}||{json.dumps(body)}|"


def _padnet_line(comp_uuid: str, num: str, pad_id: str,
                 body: dict | None) -> str:
    header = json.dumps(
        {"type": "PAD_NET",
         "id": json.dumps(["PAD_NET", comp_uuid, num, pad_id])}
    )
    if body is None:
        return f"{header}|||"
    return f"{header}||{json.dumps(body)}|"


DOCHEAD = '{"type":"DOCHEAD"}||{"docType":"PCB"}|'


def _count_raw(pcb_file: Path) -> dict[str, list[int]]:
    """独立复核：直接数 PCB 文档行内的记录条数与空 body 条数。"""
    out = {"COMPONENT": [0, 0], "PAD_NET": [0, 0]}
    for line in pcb_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split("||")
        try:
            header = json.loads(parts[0]) if parts and parts[0] else {}
        except json.JSONDecodeError:
            header = {}
        t = header.get("type")
        if t not in out:
            continue
        raw = parts[1].rstrip("|") if len(parts) > 1 else ""
        body = {}
        if raw:
            try:
                body = json.loads(raw)
            except json.JSONDecodeError:
                body = {}
        out[t][0] += 1
        if not body:
            out[t][1] += 1
    return out


class IntegrityGateTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _assert_integrity_counts(self, result: dict, pcb_file: Path) -> None:
        raw = _count_raw(pcb_file)
        self.assertEqual(set(result["integrity"].keys()),
                         {"COMPONENT", "PAD_NET"})
        for rec_type, (raw_total, raw_empty) in raw.items():
            stats = result["integrity"][rec_type]
            self.assertEqual(set(stats.keys()), {"total", "empty", "ratio"})
            self.assertEqual(stats["total"], raw_total, rec_type)
            self.assertEqual(stats["empty"], raw_empty, rec_type)
            expect_ratio = 1.0 if raw_total == 0 else (raw_total - raw_empty) / raw_total
            self.assertAlmostEqual(stats["ratio"], expect_ratio, places=6,
                                   msg=rec_type)

    def test_complete_project_not_degraded(self) -> None:
        lines = [
            DOCHEAD,
            _component_line("u1", {"x": 100, "y": 150, "attrs": {}}),
            _component_line("u2", {"x": 200, "y": 150, "attrs": {}}),
            _padnet_line("u1", "1", "p1", {"padNet": "CTRL", "attrsMap": {}}),
            _padnet_line("u1", "2", "p2", {"padNet": "GND", "attrsMap": {}}),
            _padnet_line("u2", "1", "p3", {"padNet": "VCC", "attrsMap": {}}),
        ]
        index = _write_project(self.tmp, lines)
        result = eprj3.load(index)

        self.assertFalse(result["degraded"])
        self._assert_integrity_counts(
            result, self.tmp / "Board.eprj3-proj" / "pcb" / "PCB1.epcb2")
        self.assertEqual(result["integrity"]["COMPONENT"]["total"], 2)
        self.assertEqual(result["integrity"]["COMPONENT"]["empty"], 0)
        self.assertEqual(result["integrity"]["PAD_NET"]["total"], 3)
        self.assertEqual(result["integrity"]["PAD_NET"]["empty"], 0)

    def test_stripped_project_degraded(self) -> None:
        lines = [
            DOCHEAD,
            _component_line("u1", {"x": 100, "y": 150, "attrs": {}}),
            _component_line("u2", None),
            _component_line("u3", None),
            _padnet_line("u1", "1", "p1", {"padNet": "CTRL", "attrsMap": {}}),
            _padnet_line("u1", "2", "p2", None),
            _padnet_line("u2", "1", "p3", None),
            _padnet_line("u3", "1", "p4", None),
        ]
        index = _write_project(self.tmp, lines)
        result = eprj3.load(index)

        self.assertTrue(result["degraded"])
        self._assert_integrity_counts(
            result, self.tmp / "Board.eprj3-proj" / "pcb" / "PCB1.epcb2")
        comp = result["integrity"]["COMPONENT"]
        padnet = result["integrity"]["PAD_NET"]
        self.assertEqual((comp["total"], comp["empty"]), (3, 2))
        self.assertAlmostEqual(comp["ratio"], 1 / 3, places=6)
        self.assertEqual((padnet["total"], padnet["empty"]), (4, 3))
        self.assertAlmostEqual(padnet["ratio"], 1 / 4, places=6)

    def test_no_records_not_degraded(self) -> None:
        lines = [DOCHEAD, '{"type":"META","id":"META"}||{"title":"x"}|']
        index = _write_project(self.tmp, lines)
        result = eprj3.load(index)

        self.assertFalse(result["degraded"])
        for stats in result["integrity"].values():
            self.assertEqual(stats["total"], 0)
            self.assertEqual(stats["empty"], 0)
            self.assertEqual(stats["ratio"], 1.0)

    def test_blink_fixture_not_degraded(self) -> None:
        if not BLINK.exists():
            self.skipTest(f"fixture missing: {BLINK}")
        result = eprj3.load(BLINK)

        self.assertFalse(result["degraded"])
        comp = result["integrity"]["COMPONENT"]
        padnet = result["integrity"]["PAD_NET"]
        self.assertEqual((comp["total"], comp["empty"]), (3, 0))
        self.assertEqual(comp["ratio"], 1.0)
        self.assertEqual((padnet["total"], padnet["empty"]), (6, 0))
        self.assertEqual(padnet["ratio"], 1.0)

    def test_existing_keys_preserved(self) -> None:
        index = _write_project(self.tmp, [DOCHEAD])
        result = eprj3.load(index)
        for key in ("index", "pads", "nets", "components", "counts",
                    "warnings", "integrity", "degraded"):
            self.assertIn(key, result)


if __name__ == "__main__":
    unittest.main()
