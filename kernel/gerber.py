"""kernel/gerber.py —— RS-274X Gerber 解析（W1 解析层）。

覆盖嘉立创 / EasyEDA Pro 导出的常见子集：
- ``%FS`` 前导 / 后导零、绝对坐标；``%MO MM/IN``（IN 在解析层换算 mm）。
- ``%ADD`` 光圈 C / R / O / P；``%AM`` 宏定义（校验常见 primitive，
  未支持的 primitive 抛 :class:`UnsupportedFeature`，不静默忽略）。
- ``D01`` 画线 / ``D02`` 移动 / ``D03`` flash；``G01`` 直线、``G02`` 顺时针、
  ``G03`` 逆时针圆弧（圆弧保留圆心与转向，**不降级成斜线**）。
- ``G36`` / ``G37`` 区域填充；``%LPD`` / ``%LPC`` 图元极性；``%IPNEG`` 整层负片。
- X2 属性 ``%TF/%TA/%TO/%TD`` 与 ``G04`` 注释安全跳过；``M02`` 结束。

每个图元记录来源文件名与行号，供 evidence 追溯。

只依赖标准库。
"""

from __future__ import annotations

import math
import os
import re
from typing import Dict, List, Optional, Tuple

from kernel.model import (
    APERTURE_CIRCLE,
    APERTURE_MACRO,
    APERTURE_OBROUND,
    APERTURE_POLYGON,
    APERTURE_RECT,
    Aperture,
    Layer,
    Pad,
    POLARITY_CLEAR,
    POLARITY_DARK,
    ParseError,
    ParseWarning,
    Region,
    Track,
    UnsupportedFeature,
    XY,
)

# ---------------------------------------------------------------------------
# 正则
# ---------------------------------------------------------------------------

_RE_FS = re.compile(r"%FS([LI])([AI])X(\d)(\d)Y(\d)(\d)\*%")
_RE_MO = re.compile(r"%MO(MM|IN)\*%")
_RE_ADD = re.compile(r"%ADD(\d+)([A-Za-z]+)(?:,(.*))?\*%")
_RE_AM = re.compile(r"%AM([A-Za-z_]\w*)\*(.*)\*%", re.DOTALL)
_RE_LP = re.compile(r"%LP([DC])\*%")
_RE_IP = re.compile(r"%IP(POS|NEG)\*%")
_RE_ATTR = re.compile(r"%(TA|TO|TD)(.*)\*%")
_RE_TF = re.compile(r"%TF([^,]*)(?:,(.*))?\*%")
_RE_GCODE = re.compile(r"G0([123])")
_RE_D_OP = re.compile(r"D0([123])")
_RE_APERTURE_G54 = re.compile(r"G54D(\d+)\*?")
_RE_APERTURE_BARE = re.compile(r"D(\d+)\*?$")
_RE_COORD = re.compile(r"([XYIJR])(-?[\d.]+)")
_RE_LAYER_COMMENT = re.compile(r"G04\s*Layer:\s*(.+?)\s*\*")

# 宏光圈 primitive 编号（Gerber 规范）：
# 1 圆 / 2 矢量线段 / 4 多边形轮廓 / 20 连接矢量线 / 21 圆弧
_SUPPORTED_MACRO_PRIMITIVES = {1, 2, 4, 20, 21}

_SHAPE_KINDS = {
    APERTURE_CIRCLE,
    APERTURE_RECT,
    APERTURE_OBROUND,
    APERTURE_POLYGON,
}


# 宏参数表达式最小求值子集：数字字面量、``$n`` 宏参数引用、``+ - * /`` 与括号；
# 函数调用、位运算、取模、关系运算等其余构造不在子集内，显式抛
# :class:`UnsupportedFeature`，不静默跳过或丢层。


class _MacroExprParser:
    """递归下降校验器：``expr = term {('+'|'-') term}``，``term = factor {('*'|'/') factor}``。

    只校验表达式落在最小子集内；含 ``$n`` 引用的符号表达式在 W1 不求值成数字
    （实参在 ``%ADD`` 调用处才给出，几何展开是 W2 职责）。
    """

    def __init__(self, text: str, macro: str, source: str, line: int) -> None:
        self.text = text
        self.macro = macro
        self.source = source
        self.line = line
        self.i = 0
        self.n = len(text)

    def _skip_ws(self) -> None:
        while self.i < self.n and self.text[self.i] in " \t":
            self.i += 1

    def _peek(self) -> str:
        self._skip_ws()
        return self.text[self.i] if self.i < self.n else ""

    def _fail(self, detail: str) -> None:
        raise UnsupportedFeature(
            "macro-expression", file=self.source, line=self.line,
            detail=f"macro {self.macro}: {detail}",
        )

    def parse(self) -> None:
        self._expr()
        if self.i != self.n:
            self._fail(f"unexpected token in {self.text!r}")

    def _expr(self) -> None:
        self._term()
        while self._peek() and self._peek() in "+-":
            self.i += 1
            self._term()

    def _term(self) -> None:
        self._factor()
        while self._peek() and self._peek() in "*/":
            self.i += 1
            self._factor()

    def _factor(self) -> None:
        ch = self._peek()
        if ch in ("+", "-"):
            self.i += 1
            self._factor()
            return
        if ch == "(":
            self.i += 1
            self._expr()
            if self._peek() != ")":
                self._fail("missing closing parenthesis")
            self.i += 1
            return
        if ch == "$":
            self.i += 1
            self._param_ref()
            return
        if ch.isdigit() or ch == ".":
            self._number()
            return
        self._fail(f"unsupported token {ch!r} in {self.text!r}")

    def _param_ref(self) -> None:
        start = self.i
        while self.i < self.n and self.text[self.i].isdigit():
            self.i += 1
        if self.i == start:
            self._fail("malformed macro parameter reference")

    def _number(self) -> None:
        while self.i < self.n and (self.text[self.i].isdigit()
                                   or self.text[self.i] == "."):
            self.i += 1


def _validate_macro_expression(expr: str, macro: str, source: str,
                               line: int) -> None:
    """校验宏参数表达式；空参数 / 子集外构造显式失败。"""
    if not expr:
        raise ParseError(f"macro {macro}: empty expression parameter",
                         file=source, line=line)
    _MacroExprParser(expr, macro, source, line).parse()


class _GerberParser:
    """单文件 Gerber 解析状态机。"""

    def __init__(self, source_name: str) -> None:
        self.source_name = source_name
        self.layer = Layer(name=source_name, source_file=source_name)

        # 格式声明
        self.zero_mode = "L"          # L = 省前导零, T = 省后导零
        self.coord_mode = "A"        # A = 绝对, I = 增量
        self.int_digits = 4
        self.dec_digits = 5
        self.unit = "MM"
        self.unit_scale = 1.0

        self.apertures: Dict[int, Aperture] = {}
        self.macros: Dict[str, str] = {}

        self.cur_ap: Optional[int] = None
        self.cx: Optional[float] = None
        self.cy: Optional[float] = None
        self.cur_g = "01"
        self.polarity = POLARITY_DARK

        self.in_region = False
        self.region_vertices: List[XY] = []
        self.region_line: Optional[int] = None
        self.warnings: List[ParseWarning] = []

        # 多行 %AM 宏块累积：首行无结尾 ``*%`` 时续行收集到闭合行。
        self._am_buffer: Optional[List[str]] = None
        self._am_start_line: Optional[int] = None

    # -- 坐标换算 -----------------------------------------------------------

    def _coord(self, token: str) -> float:
        """把 Gerber 坐标整数串换算成 mm。"""
        sign = -1.0 if token.startswith("-") else 1.0
        digits = token.lstrip("+-")
        if "." in digits:  # 防御：个别导出带小数点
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

    # -- 光圈 / 宏 ---------------------------------------------------------

    def _aperture_or_raise(self, dcode: int, line: int) -> Aperture:
        ap = self.apertures.get(dcode)
        if ap is None:
            raise ParseError(
                f"aperture D{dcode} is not defined",
                file=self.source_name, line=line,
            )
        return ap

    def _parse_add(self, body: str, line: int) -> None:
        m = _RE_ADD.match(body)
        if not m:
            raise ParseError(f"malformed aperture definition: {body!r}",
                             file=self.source_name, line=line)
        code = int(m.group(1))
        kind_raw = m.group(2).upper()
        params_raw = m.group(3)
        params: Tuple[float, ...] = tuple(
            float(p) for p in params_raw.split("X") if p
        ) if params_raw else ()

        if kind_raw in _SHAPE_KINDS:
            aperture = Aperture(
                code=code, kind=kind_raw, params=params, source_line=line,
            )
        else:
            macro_body = self.macros.get(kind_raw)
            if macro_body is None:
                raise ParseError(
                    f"macro aperture {kind_raw} has no %AM definition",
                    file=self.source_name, line=line,
                )
            aperture = Aperture(
                code=code, kind=APERTURE_MACRO, params=params,
                macro_name=kind_raw, macro_body=macro_body, source_line=line,
            )
        self.apertures[code] = aperture

    def _parse_am(self, block: str, line: int) -> None:
        m = _RE_AM.match(block)
        if not m:
            raise ParseError(f"malformed macro definition: {block!r}",
                             file=self.source_name, line=line)
        name, macro_body = m.group(1), m.group(2)
        for prim in macro_body.split("*"):
            prim = prim.strip()
            if not prim:
                continue
            head = prim.split(",", 1)[0].strip()
            head_token = re.split(r"[,\s]", head, maxsplit=1)[0]
            try:
                prim_id = int(head_token)
            except ValueError:
                raise ParseError(
                    f"macro {name}: bad primitive {head!r}",
                    file=self.source_name, line=line,
                ) from None
            if prim_id == 0:
                # primitive 0 为注释行（自由文本），不参与几何展开。
                continue
            if prim_id not in _SUPPORTED_MACRO_PRIMITIVES:
                raise UnsupportedFeature(
                    f"macro-primitive-{prim_id}",
                    file=self.source_name, line=line,
                    detail=f"macro {name}",
                )
            for param in prim.split(",")[1:]:
                _validate_macro_expression(param.strip(), name,
                                          self.source_name, line)
        # Gerber 宏名大小写不敏感，统一大写存储与查表
        self.macros[name.upper()] = macro_body

    # -- 圆弧 --------------------------------------------------------------

    def _arc_center(self, start: XY, end: XY, radius: float,
                    clockwise: bool) -> XY:
        """R 模式求圆心：取小于 180° 弧，CCW 取弦左侧、CW 取右侧。"""
        sx, sy = start
        ex, ey = end
        chord = math.hypot(ex - sx, ey - sy)
        if chord < 1e-9:
            raise ParseError("arc with zero-length chord",
                             file=self.source_name)
        half = chord / 2.0
        if radius < half - 1e-9:
            raise ParseError(
                f"arc radius {radius} smaller than chord {chord}",
                file=self.source_name,
            )
        h = math.sqrt(max(radius * radius - half * half, 0.0))
        mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0
        px, py = -(ey - sy) / chord, (ex - sx) / chord
        sign = 1.0 if not clockwise else -1.0
        return (mx + sign * h * px, my + sign * h * py)

    # -- 图元命令 ----------------------------------------------------------

    def _handle_draw(self, x: Optional[float], y: Optional[float],
                     i: Optional[float], j: Optional[float],
                     r: Optional[float], op: str, line: int) -> None:
        if op == "2":  # D02 移动
            if x is None or y is None:
                raise ParseError("D02 missing coordinates",
                                 file=self.source_name, line=line)
            self.cx, self.cy = x, y
            if self.in_region:
                self.region_vertices.append((x, y))
            return

        if x is None or y is None:
            raise ParseError(f"D0{op} missing coordinates",
                             file=self.source_name, line=line)

        # 区域轮廓：D02/D01 只记录顶点，区域轮廓不要求选中光圈
        if self.in_region:
            self.region_vertices.append((x, y))
            self.cx, self.cy = x, y
            return

        if self.cur_ap is None:
            raise ParseError("drawing command without selected aperture",
                             file=self.source_name, line=line)
        aperture = self._aperture_or_raise(self.cur_ap, line)
        width = aperture.diameter
        if width is None:
            # R/O/P/MACRO 光圈的线宽取首参（外接圆 / 宽度）；缺失时记 0.0，
            # 由 W2 几何层按光圈形状展开，不在解析层猜。
            width = aperture.params[0] if aperture.params else 0.0

        if op == "3":  # D03 flash
            pad = Pad(
                x=x, y=y, aperture=aperture, layer=self.layer.name,
                polarity=self.polarity, source_file=self.source_name,
                source_line=line,
            )
            self.layer.pads.append(pad)
            self.cx, self.cy = x, y
            return

        # D01 画线 / 圆弧
        if self.cx is None or self.cy is None:
            raise ParseError("D01 without starting point (no preceding D02)",
                             file=self.source_name, line=line)
        start = (self.cx, self.cy)
        end = (x, y)

        is_arc = self.cur_g in ("02", "03")
        center: Optional[XY] = None
        clockwise: Optional[bool] = None
        if is_arc:
            clockwise = self.cur_g == "02"
            if i is not None and j is not None:
                center = (self.cx + i, self.cy + j)
            elif r is not None:
                center = self._arc_center(start, end, r, clockwise)
            else:
                raise ParseError(
                    "arc needs I/J center offset or R radius",
                    file=self.source_name, line=line,
                )

        track = Track(
            start=start, end=end, width=width, layer=self.layer.name,
            polarity=self.polarity, is_arc=is_arc, center=center,
            clockwise=clockwise, source_file=self.source_name,
            source_line=line,
        )
        self.layer.tracks.append(track)
        self.cx, self.cy = x, y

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
                self.unit = m.group(1)
                self.unit_scale = 1.0 if self.unit == "MM" else 25.4
            return
        if line.startswith("%ADD"):
            self._parse_add(line, line_no)
            return
        if line.startswith("%LP"):
            m = _RE_LP.match(line)
            if m:
                self.polarity = (
                    POLARITY_DARK if m.group(1) == "D" else POLARITY_CLEAR
                )
            return
        if line.startswith("%TF"):
            # X2 文件头属性：FileFunction / FilePolarity 必须解析，其余跳过。
            m = _RE_TF.match(line)
            if m:
                attr_name = (m.group(1) or "").lstrip(".")
                attr_value = (m.group(2) or "").rstrip("*")
                if attr_name == "FilePolarity":
                    self.layer.file_polarity = attr_value
                    if attr_value.strip().lower() == "negative":
                        self.layer.is_negative = True
                elif attr_name == "FileFunction":
                    self.layer.file_function = attr_value
            return
        if line.startswith("%IP"):
            # 遗留 %IPNEG（2013 起废弃）：不中断解析，记告警 + legacy 标记，
            # 由 W3 据此报 POUR_GEOMETRY_UNSUPPORTED；不假装支持负片。
            m = _RE_IP.match(line)
            if m and m.group(1) == "NEG":
                self.layer.legacy_ipneg = True
                self.warnings.append(ParseWarning(
                    kind="legacy-ipneg",
                    message=("%IPNEG is deprecated since Gerber 2013; negative "
                             "layers must use %TF.FilePolarity,Negative. "
                             "Flagged for W3 POUR_GEOMETRY_UNSUPPORTED."),
                    file=self.source_name, line=line_no,
                ))
            return
        if _RE_ATTR.match(line):
            # X2 对象属性 %TA/%TO/%TD 安全跳过（W1 不解析属性语义）。
            return
        # 其余未知参数块：不静默——抛未支持特性
        raise UnsupportedFeature(
            "gerber-parameter-block",
            file=self.source_name, line=line_no, detail=line[:60],
        )

    def _process_segment(self, seg: str, line_no: int) -> None:
        if seg in ("G36", "G36*"):
            self.in_region = True
            self.region_vertices = []
            self.region_line = line_no
            if self.cx is not None and self.cy is not None:
                self.region_vertices.append((self.cx, self.cy))
            return
        if seg in ("G37", "G37*"):
            if not self.in_region:
                raise ParseError("G37 without G36",
                                 file=self.source_name, line=line_no)
            self.in_region = False
            verts = self.region_vertices
            if len(verts) >= 2 and verts[0] != verts[-1]:
                verts.append(verts[0])
            self.layer.regions.append(
                Region(
                    vertices=verts, polarity=self.polarity,
                    source_file=self.source_name, source_line=self.region_line,
                )
            )
            return
        if seg in ("G75", "G75*", "G05", "G05*"):
            return  # 多象限圆弧 / 模式开关，接受

        g = _RE_GCODE.search(seg)
        if g:
            self.cur_g = "0" + g.group(1)

        ap_sel = _RE_APERTURE_G54.search(seg)
        if ap_sel:
            self.cur_ap = int(ap_sel.group(1))
            return

        op_m = _RE_D_OP.search(seg)
        ap_bare = _RE_APERTURE_BARE.search(seg)
        if ap_bare and not op_m and int(ap_bare.group(1)) >= 10:
            self.cur_ap = int(ap_bare.group(1))
            return

        coords: Dict[str, str] = {}
        for cm in _RE_COORD.finditer(seg):
            coords[cm.group(1)] = cm.group(2)

        if op_m:
            x = self._coord(coords["X"]) if "X" in coords else None
            y = self._coord(coords["Y"]) if "Y" in coords else None
            i = self._coord(coords["I"]) if "I" in coords else None
            j = self._coord(coords["J"]) if "J" in coords else None
            r = float(coords["R"]) * self.unit_scale if "R" in coords else None
            self._handle_draw(x, y, i, j, r, op_m.group(1), line_no)
            return

        # 无操作码的纯坐标段：沿用当前点，不擅自画线。
        if "X" in coords and "Y" in coords:
            self.cx, self.cy = self._coord(coords["X"]), self._coord(coords["Y"])

    def _process_line(self, line: str, line_no: int) -> None:
        if self._am_buffer is not None:
            # 多行 %AM 宏块：续行累积，直到闭合 ``*%``。
            self._am_buffer.append(line)
            if line.endswith("%"):
                block = "\n".join(self._am_buffer)
                start = self._am_start_line or line_no
                self._am_buffer = None
                self._am_start_line = None
                self._parse_am(block, start)
            return
        if line.startswith("%AM"):
            if line.endswith("%"):
                self._parse_am(line, line_no)
            else:
                self._am_buffer = [line]
                self._am_start_line = line_no
            return
        if line.startswith("%"):
            self._process_block(line, line_no)
            return
        if line.startswith("G04"):
            m = _RE_LAYER_COMMENT.match(line)
            if m:
                self.layer.name = m.group(1).strip()
            return
        if line in ("M02*", "M02"):
            return

        segments = [s.strip() for s in line.split("*") if s.strip()]
        for segment in segments:
            self._process_segment(segment, line_no)


def parse_gerber(text: str, source_name: str = "") -> Layer:
    """解析一段 Gerber 文本，返回 :class:`Layer`。"""
    parser = _GerberParser(source_name)
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        parser._process_line(line, line_no)  # noqa: SLF001
    parser.layer.warnings = parser.warnings
    return parser.layer


def parse_gerber_file(path: str) -> Layer:
    """解析 Gerber 文件；文件名作为层名回退与证据来源名。"""
    source_name = os.path.basename(path)
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    return parse_gerber(text, source_name=source_name)
