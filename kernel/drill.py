"""kernel/drill.py —— Excellon 钻孔解析（W1 解析层）。

支持嘉立创导出的通孔钻孔文件：
- ``M48`` 头部、``%`` 头部结束、``M30`` 文件结束；``;`` 注释行。
- ``METRIC[,LZ/TZ,format]`` / ``INCH[,TZ/LZ,format]`` 单位声明；
  INCH 在解析层换算 mm。
- ``T01C0.30480`` 刀具定义（直径，单位随头部声明）；``T01`` 选刀；
  ``X..Y..`` 命中点；重复坐标如实保留两条命中，不去重。
- ``G85`` 直线槽孔（长圆孔）解析为 :class:`Slot`（两端点 + 当前刀具直径）；
  弧形槽（G85 带 G02/G03）与其余未支持结构抛
  :class:`UnsupportedFeature`，不静默跳过。
- 头部注释 ``;TYPE=NON_PLATED`` / ``NPTH`` 标记的文件判为非电镀孔
  （NPTH），命中点 ``plated=False``；上层不报未匹配钻孔。

输出坐标与直径一律 mm。只依赖标准库。
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from kernel.model import ParseError, Slot, UnsupportedFeature, Via

_RE_UNIT = re.compile(r"(METRIC|INCH)(?:,([A-Z]+),(\d+)\.(\d+))?")
_RE_TOOL_DEF = re.compile(r"^(T\d+)C([\d.]+)")
_RE_TOOL_SEL = re.compile(r"^(T\d+)$")
_RE_COORD = re.compile(r"X(-?[\d.]+)Y(-?[\d.]+)")
_RE_SLOT = re.compile(r"G85")
_RE_SLOT_COORD = re.compile(r"X(-?[\d.]+)Y(-?[\d.]+)")
_RE_ARC = re.compile(r"G0[23]")
_RE_NPTH = re.compile(r"NON[_\s-]?PLATED|\bNPTH\b", re.IGNORECASE)


@dataclass
class DrillFile:
    """一张钻孔文件的解析结果。

    字段：
        tools:      刀具号 -> 直径（mm）。
        hits:       命中点列表（:class:`Via`，直径取自当前刀具；
                    起止于层留 None，由 W2 回填）。
        unit:       原始头部单位（``MM`` / ``IN``）。
        source_file: 来源文件名。
    """

    tools: Dict[str, float] = field(default_factory=dict)
    hits: List[Via] = field(default_factory=list)
    slots: List[Slot] = field(default_factory=list)
    unit: str = "MM"
    plated: bool = True
    source_file: Optional[str] = None


def _to_mm(value: float, unit: str) -> float:
    return value if unit == "MM" else value * 25.4


class _DrillParser:
    def __init__(self, source_name: str) -> None:
        self.source_name = source_name
        self.result = DrillFile(source_file=source_name)
        self.unit = "MM"
        self.zero_mode = "L"
        self.int_digits = 4
        self.dec_digits = 5
        self.in_header = False
        self.cur_tool: Optional[str] = None

    def _coord(self, token: str) -> float:
        sign = -1.0 if token.startswith("-") else 1.0
        digits = token.lstrip("+-")
        if "." in digits:
            return sign * float(digits)
        total = self.int_digits + self.dec_digits
        if self.zero_mode == "L":
            digits = digits.rjust(total, "0")
        else:
            digits = digits.ljust(total, "0")
        if len(digits) > total:
            digits = digits[:total]
        int_part = digits[: self.int_digits] or "0"
        dec_part = digits[self.int_digits : total] or "0"
        value = int(int_part) + int(dec_part) / (10 ** self.dec_digits)
        return sign * value

    def _process_line(self, line: str, line_no: int) -> None:
        if line.startswith(";"):
            # 文件级 NPTH 标记（;TYPE=NON_PLATED / ;NPTH 等）；机械孔设计上无铜。
            if _RE_NPTH.search(line):
                self.result.plated = False
            return
        if not line:
            return
        if line == "M48":
            self.in_header = True
            return
        if line == "%":
            self.in_header = False
            return
        if line == "M30":
            return
        if _RE_SLOT.search(line):
            # 弧形槽：G85 走向带 G02/G03 圆弧，不在 v1 可判定子集内。
            if _RE_ARC.search(line):
                raise UnsupportedFeature(
                    "slot-drill-arc",
                    file=self.source_name, line=line_no, detail=line[:60],
                )
            coords = _RE_SLOT_COORD.findall(line)
            if len(coords) < 2:
                raise ParseError(
                    "malformed G85 slot: missing second endpoint",
                    file=self.source_name, line=line_no,
                )
            if self.cur_tool is None:
                raise ParseError(
                    "G85 slot without selected tool",
                    file=self.source_name, line=line_no,
                )
            diameter = self.result.tools.get(self.cur_tool)
            if diameter is None:
                raise ParseError(
                    f"tool {self.cur_tool} has no TxxC definition",
                    file=self.source_name, line=line_no,
                )
            x1 = _to_mm(self._coord(coords[0][0]), self.unit)
            y1 = _to_mm(self._coord(coords[0][1]), self.unit)
            x2 = _to_mm(self._coord(coords[1][0]), self.unit)
            y2 = _to_mm(self._coord(coords[1][1]), self.unit)
            self.result.slots.append(
                Slot(
                    start=(x1, y1), end=(x2, y2), diameter=diameter,
                    source_file=self.source_name, source_line=line_no,
                )
            )
            return
        if line in ("G05", "G90", "G71", "G70"):
            return

        m_unit = _RE_UNIT.match(line)
        if m_unit:
            self.unit = "MM" if m_unit.group(1) == "METRIC" else "IN"
            if m_unit.group(2):
                self.zero_mode = m_unit.group(2)[0]
            if m_unit.group(3):
                self.int_digits = int(m_unit.group(3))
                self.dec_digits = int(m_unit.group(4))
            self.result.unit = self.unit
            return

        m_tool = _RE_TOOL_DEF.match(line)
        if m_tool:
            diameter = _to_mm(float(m_tool.group(2)), self.unit)
            self.result.tools[m_tool.group(1)] = diameter
            return

        m_sel = _RE_TOOL_SEL.match(line)
        if m_sel:
            self.cur_tool = m_sel.group(1)
            return

        m_hit = _RE_COORD.search(line)
        if m_hit:
            if self.cur_tool is None:
                raise ParseError(
                    "drill hit without selected tool",
                    file=self.source_name, line=line_no,
                )
            diameter = self.result.tools.get(self.cur_tool)
            if diameter is None:
                raise ParseError(
                    f"tool {self.cur_tool} has no TxxC definition",
                    file=self.source_name, line=line_no,
                )
            x = _to_mm(self._coord(m_hit.group(1)), self.unit)
            y = _to_mm(self._coord(m_hit.group(2)), self.unit)
            self.result.hits.append(
                Via(
                    x=x, y=y, diameter=diameter,
                    plated=self.result.plated,
                    source_file=self.source_name, source_line=line_no,
                )
            )
            return

        # 未识别行：不静默跳过
        raise UnsupportedFeature(
            "excellon-command",
            file=self.source_name, line=line_no, detail=line[:60],
        )


def parse_drill(text: str, source_name: str = "") -> DrillFile:
    """解析一段 Excellon 文本，返回 :class:`DrillFile`。"""
    parser = _DrillParser(source_name)
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        parser._process_line(raw_line.strip(), line_no)  # noqa: SLF001
    return parser.result


def parse_drill_file(path: str) -> DrillFile:
    """解析钻孔文件；文件名作为证据来源名。"""
    source_name = os.path.basename(path)
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    return parse_drill(text, source_name=source_name)
