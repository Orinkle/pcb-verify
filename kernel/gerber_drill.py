"""kernel/gerber_drill.py —— Gerber 形式钻孔文件解析（W1 解析层）。

部分 EDA（KiCad 等）把 PTH / NPTH 钻孔以 RS-274X Gerber 形式落盘：
头属性 ``%TF.FileFunction,Plated,...`` / ``NonPlated,...``，光圈为圆，
``D03`` flash 即钻孔命中。本模块把这类文件解析为 :class:`Via` 列表：

- 坐标 / 直径一律 mm；``MOIN`` 在解析层换算 mm；
- ``NonPlated`` 开头 -> ``Via.plated=False``，其余 ``plated=True``；
- 仅圆光圈（``C``）参与成孔；宏 / 方 / 腰圆 / 多边形光圈、G85 槽孔、
  未知参数块显式抛 :class:`UnsupportedFeature`，不静默丢孔；
- 钻孔图里的 ``D01`` 描边（KiCad 槽孔外轮廓）不是圆孔命中，计入
  ``skipped_strokes`` 留痕，不转成孔，也不中断整份解析。

只依赖标准库。
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from kernel.model import (
    ParseError,
    Slot,
    UnsupportedFeature,
    Via,
)

_RE_FS = re.compile(r"%FS([LI])([AI])X(\d)(\d)Y(\d)(\d)\*%")
_RE_MO = re.compile(r"%MO(MM|IN)\*%")
_RE_ADD = re.compile(r"%ADD(\d+)([A-Za-z]+)(?:,(.*))?\*%")
_RE_TF = re.compile(r"%TF([^,]*)(?:,(.*))?\*%")
_RE_GCODE = re.compile(r"G0([123])")
_RE_D_OP = re.compile(r"D0([123])")
_RE_APERTURE_G54 = re.compile(r"G54D(\d+)\*?")
_RE_APERTURE_BARE = re.compile(r"D(\d+)\*?$")
_RE_COORD = re.compile(r"([XYIJR])(-?[\d.]+)")


@dataclass
class GerberDrillResult:
    """一份 Gerber 形式钻孔文件的解析结果。

    字段与 :class:`kernel.drill.DrillFile` 对齐，供 W4 统一装配。
    """

    hits: List[Via] = field(default_factory=list)
    slots: List[Slot] = field(default_factory=list)
    plated: bool = True
    skipped_strokes: int = 0
    source_file: Optional[str] = None


def _filefunction_plated(header: str) -> Optional[bool]:
    """从 ``%TF.FileFunction,...`` 头属性判电镀类型；非钻孔属性返回 None。"""
    m = _RE_TF.match(header)
    if not m:
        return None
    name = (m.group(1) or "").lstrip(".")
    if name != "FileFunction":
        return None
    value = (m.group(2) or "").rstrip("*")
    head = value.split(",", 1)[0].strip().lower()
    if head == "plated":
        return True
    if head == "nonplated":
        return False
    return None


def _read_drill_kind(path: str) -> Optional[str]:
    """预读头部 ``%TF.FileFunction``，返回 ``plated`` / ``nonplated`` / None。"""
    try:
        with open(path, encoding="ascii", errors="replace") as fh:
            for _ in range(80):
                line = fh.readline()
                if not line:
                    break
                if line.startswith("%TF.FileFunction"):
                    plated = _filefunction_plated(line.strip())
                    if plated is None:
                        return None
                    return "plated" if plated else "nonplated"
    except OSError:
        return None
    return None


def is_gerber_drill_file(path: str) -> bool:
    """``FileFunction`` 以 Plated / NonPlated 开头即 Gerber 形式钻孔文件。"""
    return _read_drill_kind(path) is not None


class _GerberDrillParser:
    """单文件 Gerber 钻孔解析状态机（子集：FS/MO/ADD/TF/D03 flash）。"""

    def __init__(self, source_name: str) -> None:
        self.source_name = source_name
        self.result = GerberDrillResult(source_file=source_name)

        self.zero_mode = "L"
        self.coord_mode = "A"
        self.int_digits = 4
        self.dec_digits = 5
        self.unit_scale = 1.0

        self.apertures: Dict[int, float] = {}
        self.cur_ap: Optional[int] = None
        self.cx: Optional[float] = None
        self.cy: Optional[float] = None

    def _coord(self, token: str) -> float:
        sign = -1.0 if token.startswith("-") else 1.0
        digits = token.lstrip("+-")
        if "." in digits:
            return sign * float(digits) * self.unit_scale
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
        return sign * value * self.unit_scale

    def _parse_add(self, line: str, line_no: int) -> None:
        m = _RE_ADD.match(line)
        if not m:
            raise ParseError(f"malformed aperture definition: {line!r}",
                             file=self.source_name, line=line_no)
        code = int(m.group(1))
        kind = m.group(2).upper()
        if kind != "C":
            # 钻孔只认圆光圈；宏 / 方 / 腰圆 / 多边形不猜测几何。
            raise UnsupportedFeature(
                "gerber-drill-aperture",
                file=self.source_name, line=line_no,
                detail=f"aperture kind {kind} in drill file",
            )
        params = (m.group(3) or "").split("X")
        diameter = float(params[0]) * self.unit_scale if params and params[0] else 0.0
        self.apertures[code] = diameter

    def _process_block(self, line: str, line_no: int) -> None:
        if line.startswith("%FS"):
            m = _RE_FS.match(line)
            if not m:
                raise ParseError(f"malformed FS: {line!r}",
                                 file=self.source_name, line=line_no)
            self.zero_mode, self.coord_mode = m.group(1), m.group(2)
            self.int_digits, self.dec_digits = int(m.group(3)), int(m.group(4))
            if self.coord_mode == "I":
                raise UnsupportedFeature(
                    "coordinate-incremental",
                    file=self.source_name, line=line_no,
                    detail="only absolute coordinates are supported",
                )
            return
        if line.startswith("%MO"):
            m = _RE_MO.match(line)
            if m:
                self.unit_scale = 1.0 if m.group(1) == "MM" else 25.4
            return
        if line.startswith("%ADD"):
            self._parse_add(line, line_no)
            return
        if line.startswith("%TF"):
            plated = _filefunction_plated(line)
            if plated is not None:
                self.result.plated = plated
            return
        if line.startswith(("%TA", "%TO", "%TD", "%LP", "%IP")):
            # 对象属性 / 极性 / 遗留 IP 块在钻孔上下文不影响成孔，安全跳过。
            return
        raise UnsupportedFeature(
            "gerber-drill-parameter-block",
            file=self.source_name, line=line_no, detail=line[:60],
        )

    def _process_segment(self, seg: str, line_no: int) -> None:
        if "G85" in seg:
            raise UnsupportedFeature(
                "gerber-drill-slot",
                file=self.source_name, line=line_no, detail=seg[:60],
            )

        g = _RE_GCODE.search(seg)
        if g:
            return  # G01/G02/G03 模式开关：描边不成孔，记录口径见 skipped_strokes

        ap_sel = _RE_APERTURE_G54.search(seg)
        if ap_sel:
            self.cur_ap = int(ap_sel.group(1))
            return
        ap_bare = _RE_APERTURE_BARE.search(seg)
        if ap_bare and not _RE_D_OP.search(seg) and int(ap_bare.group(1)) >= 10:
            self.cur_ap = int(ap_bare.group(1))
            return

        coords: Dict[str, str] = {}
        for cm in _RE_COORD.finditer(seg):
            coords[cm.group(1)] = cm.group(2)

        op_m = _RE_D_OP.search(seg)
        if op_m:
            op = op_m.group(1)
            if op == "2":  # D02 移动
                self.cx = self._coord(coords["X"]) if "X" in coords else self.cx
                self.cy = self._coord(coords["Y"]) if "Y" in coords else self.cy
                return
            if op == "1":  # D01 描边：槽孔外轮廓，不是圆孔命中
                self.result.skipped_strokes += 1
                return
            # D03 flash -> 钻孔命中
            if "X" not in coords or "Y" not in coords:
                raise ParseError("D03 missing coordinates",
                                 file=self.source_name, line=line_no)
            if self.cur_ap is None:
                raise ParseError("drill flash without selected aperture",
                                 file=self.source_name, line=line_no)
            diameter = self.apertures.get(self.cur_ap)
            if diameter is None:
                raise ParseError(
                    f"aperture D{self.cur_ap} has no %ADD definition",
                    file=self.source_name, line=line_no,
                )
            x = self._coord(coords["X"])
            y = self._coord(coords["Y"])
            self.result.hits.append(
                Via(
                    x=x, y=y, diameter=diameter,
                    plated=self.result.plated,
                    source_file=self.source_name, source_line=line_no,
                )
            )
            return

        if "X" in coords and "Y" in coords:
            self.cx, self.cy = (
                self._coord(coords["X"]), self._coord(coords["Y"]))

    def _process_line(self, line: str, line_no: int) -> None:
        if line.startswith("%"):
            self._process_block(line, line_no)
            return
        if line.startswith("G04") or line in ("M02*", "M02"):
            return
        segments = [s.strip() for s in line.split("*") if s.strip()]
        for segment in segments:
            self._process_segment(segment, line_no)


def parse_gerber_drill(text: str, source_name: str = "") -> GerberDrillResult:
    """解析一段 Gerber 钻孔文本，返回 :class:`GerberDrillResult`。"""
    parser = _GerberDrillParser(source_name)
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        parser._process_line(raw_line.strip(), line_no)  # noqa: SLF001
    return parser.result


def parse_gerber_drill_file(path: str) -> GerberDrillResult:
    """解析 Gerber 钻孔文件；文件名作为证据来源名。"""
    source_name = os.path.basename(path)
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    return parse_gerber_drill(text, source_name=source_name)
