"""kernel/geometry.py —— W2 几何工具：距离 / 相交 / 点在多边形 / 光圈外形 / 圆弧离散 / 空间网格。

只依赖标准库。所有坐标、尺寸单位均为毫米（mm）；上层拿到的已经是 mm，
本模块不再做单位换算。

覆盖：
- 点到线段距离、两线段接触 / 相交判定（含端点容差）。
- 射线法点在多边形内（边界视为在内）。
- 圆 / 方 / 腰圆 / 多边形 / 宏光圈外形近似；宏光圈至少展开 primitive
  1（圆）/ 2（矢量线）/ 4（多边形）/ 20（连接矢量线）/ 21（圆弧），
  其余 primitive 显式抛 :class:`UnsupportedFeature`，不静默跳过。
- 圆弧按 G75 多象限语义离散成折线；**圆弧不会被当作斜线**（非正交判定
  由 equivalence 层跳过 ``is_arc`` 走线）。
- 均匀网格空间索引（:class:`SpatialGrid`），供焊盘吸附与线段相交查询，
  避免 O(n²) 退化。
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Set, Tuple

from kernel.model import (
    APERTURE_CIRCLE,
    APERTURE_MACRO,
    APERTURE_OBROUND,
    APERTURE_POLYGON,
    APERTURE_RECT,
    Aperture,
    UnsupportedFeature,
    XY,
)

# 圆弧离散步长：相邻采样点弧长不超过 0.1 mm（可按板规模调整）。
ARC_CHORD_STEP_MM = 0.1
# 圆 / 腰圆外形近似的边数。
CIRCLE_SEGMENTS = 16

_EPS = 1e-9


# ---------------------------------------------------------------------------
# 基础距离与相交
# ---------------------------------------------------------------------------


def distance_point_segment(p: XY, a: XY, b: XY) -> float:
    """点 p 到线段 ab 的最短距离（mm）。退化线段按点到点距离处理。"""
    px, py = p
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    if dx * dx + dy * dy <= _EPS:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    qx, qy = ax + t * dx, ay + t * dy
    return math.hypot(px - qx, py - qy)


def point_in_capsule(p: XY, a: XY, b: XY, radius: float,
                     tol: float = 0.0) -> bool:
    """点 p 是否落在长圆孔（胶囊形）内：轴线段 ab + 半径 ``radius``，两端半圆头。

    复用点到线段最短距离：投影落在线段上按垂直距离，落在线段外按端点距离，
    即胶囊本体 + 两端半圆帽的并集。``tol`` 为吸附余量（mm）。
    """
    return distance_point_segment(p, a, b) <= radius + tol


def _ccw(a: XY, b: XY, c: XY) -> float:
    return (c[1] - a[1]) * (b[0] - a[0]) - (b[1] - a[1]) * (c[0] - a[0])


def segments_contact(a: XY, b: XY, c: XY, d: XY, tol: float = 0.0) -> bool:
    """两线段是否接触 / 相交。

    包含：端点落在另一线段上（容差 ``tol``）、跨立相交。共线重叠由
    端点距离容差覆盖；容差为 0 时退化为严格相交。
    """
    # 端点吸附：任一端点距另一线段 ≤ tol。
    for p in (a, b):
        if distance_point_segment(p, c, d) <= tol:
            return True
    for p in (c, d):
        if distance_point_segment(p, a, b) <= tol:
            return True
    # 跨立实验（严格相交）。
    d1 = _ccw(c, d, a)
    d2 = _ccw(c, d, b)
    d3 = _ccw(a, b, c)
    d4 = _ccw(a, b, d)
    return (d1 * d2 < 0.0) and (d3 * d4 < 0.0)


def point_in_polygon(p: XY, polygon: Sequence[XY]) -> bool:
    """射线法判定点是否在多边形内；落在边界上视为在内。"""
    px, py = p
    n = len(polygon)
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        # 边界命中。
        if distance_point_segment(p, (xi, yi), (xj, yj)) <= 1e-7:
            return True
        if ((yi > py) != (yj > py)):
            x_hit = (xj - xi) * (py - yi) / (yj - yi) + xi
            if px < x_hit:
                inside = not inside
        j = i
    return inside


# ---------------------------------------------------------------------------
# 圆弧离散（G75 多象限语义）
# ---------------------------------------------------------------------------


def arc_polyline(
    start: XY,
    end: XY,
    center: XY,
    clockwise: bool,
    chord_step: float = ARC_CHORD_STEP_MM,
) -> List[XY]:
    """把圆弧离散成折线点列（含起终点）。

    - ``clockwise=True`` 为 G02 顺时针，``False`` 为 G03 逆时针。
    - 按方向从起始角扫到终止角；G75 多象限允许 >180° 弧，这里取方向
      对应的完整扫掠角。R 模式圆心已由解析层复核，这里做半径一致性校验。
    - 圆弧只产出折线采样点，不允许调用方把圆弧当斜线。
    """
    sx, sy = start
    ex, ey = end
    cx, cy = center
    r0 = math.hypot(sx - cx, sy - cy)
    r1 = math.hypot(ex - cx, ey - cy)
    if r0 <= _EPS or r1 <= _EPS:
        raise ValueError("arc radius must be > 0")
    if abs(r0 - r1) > 1e-4:
        raise ValueError(
            f"arc radius mismatch: start r={r0:.4f}, end r={r1:.4f}"
        )

    a0 = math.atan2(sy - cy, sx - cx)
    a1 = math.atan2(ey - cy, ex - cx)
    if clockwise:
        sweep = (a0 - a1) % (2.0 * math.pi)
        if sweep <= _EPS and math.hypot(ex - sx, ey - sy) > _EPS:
            sweep = 2.0 * math.pi
    else:
        sweep = (a1 - a0) % (2.0 * math.pi)
        if sweep <= _EPS and math.hypot(ex - sx, ey - sy) > _EPS:
            sweep = 2.0 * math.pi

    arc_len = r0 * sweep
    steps = max(2, int(math.ceil(arc_len / chord_step)))
    points: List[XY] = []
    for k in range(steps + 1):
        frac = k / steps
        angle = a0 + (-1.0 if clockwise else 1.0) * sweep * frac
        points.append((cx + r0 * math.cos(angle), cy + r0 * math.sin(angle)))
    # 强制终点精确落在 end 上，避免采样累计误差。
    points[-1] = (ex, ey)
    return points


# ---------------------------------------------------------------------------
# 光圈外形近似
# ---------------------------------------------------------------------------


def _circle_polygon(cx: float, cy: float, r: float,
                    segments: int = CIRCLE_SEGMENTS) -> List[XY]:
    return [
        (cx + r * math.cos(2.0 * math.pi * k / segments),
         cy + r * math.sin(2.0 * math.pi * k / segments))
        for k in range(segments)
    ]


# 腰圆两端半圆的分段数；每帽 6 段，整周近似共 12 顶点。
_OBROUND_CAP_SEGMENTS = 6


def _obround_polygon(cx: float, cy: float, w: float, h: float) -> List[XY]:
    """腰圆（长圆形）外形：短边方向为半圆，长边为直边。"""
    if w >= h:
        rx, ry = h / 2.0, w / 2.0 - h / 2.0
        # 左右两端半圆，中心在 (cx±ry, cy)。
        left = _circle_polygon(cx - ry, cy, rx, _OBROUND_CAP_SEGMENTS)
        right = _circle_polygon(cx + ry, cy, rx, _OBROUND_CAP_SEGMENTS)
        return [left[0]] + right + list(reversed(left[1:]))
    rx, ry = w / 2.0, h / 2.0 - w / 2.0
    bottom = _circle_polygon(cx, cy - ry, rx, _OBROUND_CAP_SEGMENTS)
    top = _circle_polygon(cx, cy + ry, rx, _OBROUND_CAP_SEGMENTS)
    return [bottom[0]] + top + list(reversed(bottom[1:]))


def _macro_substitute(body: str, params: Sequence[float]) -> List[List[str]]:
    """展开宏定义：替换 ``$n`` 形参，按 ``*`` 拆 primitive，返回 token 表。"""
    prims: List[List[str]] = []
    for prim in body.split("*"):
        prim = prim.strip()
        if not prim:
            continue
        tokens: List[str] = []
        for tok in prim.split(","):
            tok = tok.strip()
            if tok.startswith("$"):
                idx = int(tok[1:]) - 1
                tok = str(params[idx]) if 0 <= idx < len(params) else "0"
            tokens.append(tok)
        prims.append(tokens)
    return prims


def _macro_line_polygon(x1: float, y1: float, x2: float, y2: float,
                        width: float) -> List[XY]:
    """矢量线 primitive 2/20 的外形近似：沿线宽方向扩成矩形。"""
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    if length <= _EPS:
        return _circle_polygon(x1, y1, width / 2.0)
    nx, ny = -dy / length * width / 2.0, dx / length * width / 2.0
    return [
        (x1 + nx, y1 + ny),
        (x2 + nx, y2 + ny),
        (x2 - nx, y2 - ny),
        (x1 - nx, y1 - ny),
    ]


def aperture_polygons(aperture: Aperture, x: float, y: float) -> List[List[XY]]:
    """返回光圈在 (x, y) 处的外形多边形列表（一个宏光圈可能含多个子多边形）。

    连通性判定以焊盘中心 + 外接半径为主；外形多边形用于区域铜 / 挖孔
    布尔判定。无法展开的宏 primitive 显式抛 :class:`UnsupportedFeature`。
    """
    kind = aperture.kind
    params = aperture.params

    if kind == APERTURE_CIRCLE:
        r = (params[0] if params else 0.0) / 2.0
        return [_circle_polygon(x, y, r)]

    if kind == APERTURE_RECT:
        w, h = params[0], params[1]
        return [[
            (x - w / 2.0, y - h / 2.0),
            (x + w / 2.0, y - h / 2.0),
            (x + w / 2.0, y + h / 2.0),
            (x - w / 2.0, y + h / 2.0),
        ]]

    if kind == APERTURE_OBROUND:
        w, h = params[0], params[1]
        return [_obround_polygon(x, y, w, h)]

    if kind == APERTURE_POLYGON:
        diameter = params[0]
        sides = int(params[1])
        rot = math.radians(params[2]) if len(params) > 2 else 0.0
        r = diameter / 2.0
        poly: List[XY] = []
        for k in range(sides):
            ang = rot + 2.0 * math.pi * k / sides
            poly.append((x + r * math.cos(ang), y + r * math.sin(ang)))
        return [poly]

    if kind == APERTURE_MACRO:
        return _macro_polygons(aperture, x, y)

    raise UnsupportedFeature(
        f"aperture-kind-{kind}", detail=f"D{aperture.code}"
    )


def _macro_polygons(aperture: Aperture, x: float, y: float) -> List[List[XY]]:
    body = aperture.macro_body or ""
    prims = _macro_substitute(body, aperture.params)
    polygons: List[List[XY]] = []
    for tokens in prims:
        prim_id = int(tokens[0])
        # exposure = tokens[1]，v1 不按曝光极性裁剪子多边形。
        if prim_id == 1:  # 圆: 1, exposure, diameter, cx, cy
            diameter = float(tokens[2])
            cx, cy = float(tokens[3]), float(tokens[4])
            polygons.append(_circle_polygon(x + cx, y + cy, diameter / 2.0))
        elif prim_id == 2:  # 矢量线: 2, exposure, width, x1,y1,x2,y2, rotation
            width = float(tokens[2])
            x1, y1, x2, y2 = (float(tokens[3]), float(tokens[4]),
                              float(tokens[5]), float(tokens[6]))
            rot = math.radians(float(tokens[7])) if len(tokens) > 7 else 0.0
            if abs(rot) > _EPS:
                cr, sr = math.cos(rot), math.sin(rot)
                x1, y1 = x1 * cr - y1 * sr, x1 * sr + y1 * cr
                x2, y2 = x2 * cr - y2 * sr, x2 * sr + y2 * cr
            polygons.append(_macro_line_polygon(x + x1, y + y1, x + x2, y + y2, width))
        elif prim_id == 4:  # 多边形: 4, exposure, n, cx, cy, rotation, vx,vy...
            sides = int(tokens[2])
            cx, cy = float(tokens[3]), float(tokens[4])
            rot = math.radians(float(tokens[5])) if len(tokens) > 5 else 0.0
            cr, sr = math.cos(rot), math.sin(rot)
            poly: List[XY] = []
            for k in range(sides):
                vx = float(tokens[6 + 2 * k])
                vy = float(tokens[7 + 2 * k])
                vx, vy = vx * cr - vy * sr, vx * sr + vy * cr
                poly.append((x + cx + vx, y + cy + vy))
            polygons.append(poly)
        elif prim_id == 20:  # 连接矢量线: 20, exposure, width, x1,y1,..., rotation
            width = float(tokens[2])
            rot = math.radians(float(tokens[-1])) if len(tokens) % 2 == 0 else 0.0
            coords = tokens[3:-1] if rot else tokens[3:]
            points: List[XY] = []
            for k in range(0, len(coords), 2):
                vx, vy = float(coords[k]), float(coords[k + 1])
                if abs(rot) > _EPS:
                    vx, vy = vx * cr - vy * sr, vx * sr + vy * cr
                points.append((x + vx, y + vy))
            for k in range(len(points) - 1):
                polygons.append(_macro_line_polygon(
                    points[k][0], points[k][1], points[k + 1][0], points[k + 1][1], width))
        elif prim_id == 21:  # 圆弧: 21, exposure, width, x1,y1,x2,y2, cx,cy, rotation
            x1, y1 = float(tokens[3]), float(tokens[4])
            x2, y2 = float(tokens[5]), float(tokens[6])
            # 圆弧 primitive 只记录中心走向，外形以两端点连线矩形近似。
            polygons.append(_macro_line_polygon(x + x1, y + y1, x + x2, y + y2,
                                                float(tokens[2])))
        else:
            raise UnsupportedFeature(
                f"macro-primitive-{prim_id}",
                detail=f"macro {aperture.macro_name}",
            )
    return polygons


def aperture_max_radius(aperture: Aperture) -> float:
    """光圈外接半径（mm）；连通性吸附 / 压盘判定的保守上界。"""
    params = aperture.params
    if aperture.kind == APERTURE_CIRCLE:
        return (params[0] if params else 0.0) / 2.0
    if aperture.kind in (APERTURE_RECT, APERTURE_OBROUND):
        return math.hypot(params[0], params[1]) / 2.0 if params else 0.0
    if aperture.kind == APERTURE_POLYGON:
        return (params[0] if params else 0.0) / 2.0
    # 宏光圈：取 ADD 首参作为线宽 / 直径上界。
    return abs(params[0]) / 2.0 if params else 0.0


# ---------------------------------------------------------------------------
# 均匀网格空间索引
# ---------------------------------------------------------------------------


class SpatialGrid:
    """按固定尺寸分桶的均匀网格索引。

    插入点 / 线段；查询某点或某线段邻域内的键。线段只登记其包围盒
    覆盖到的桶，相交判定在共享桶内的候选之间做，避免全量两两比较。
    """

    # 单条线段允许登记的最大桶数；超出说明是长线段，只登记两端点桶，
    # 避免长包围盒把索引退化成全量两两比较。
    _MAX_BUCKETS = 16

    def __init__(self, cell_size: float) -> None:
        if cell_size <= _EPS:
            raise ValueError("grid cell_size must be > 0")
        self.cell = cell_size
        self._cells: Dict[Tuple[int, int], Set[str]] = {}
        # 键 -> 几何缓存，供候选取回。
        self._points: Dict[str, XY] = {}
        self._segments: Dict[str, Tuple[XY, XY]] = {}

    def _bucket(self, x: float, y: float) -> Tuple[int, int]:
        return (int(math.floor(x / self.cell)),
                int(math.floor(y / self.cell)))

    def insert_point(self, key: str, p: XY) -> None:
        self._points[key] = p
        b = self._bucket(p[0], p[1])
        self._cells.setdefault(b, set()).add(key)

    def _bbox_buckets(self, a: XY, b: XY, radius: float = 0.0
                      ) -> Tuple[int, int, int, int]:
        x0, x1 = min(a[0], b[0]), max(a[0], b[0])
        y0, y1 = min(a[1], b[1]), max(a[1], b[1])
        bx0 = self._bucket(x0 - radius, y0 - radius)[0]
        bx1 = self._bucket(x1 + radius, y1 + radius)[0]
        by0 = self._bucket(x0 - radius, y0 - radius)[1]
        by1 = self._bucket(x1 + radius, y1 + radius)[1]
        return bx0, bx1, by0, by1

    def insert_segment(self, key: str, a: XY, b: XY) -> None:
        self._segments[key] = (a, b)
        bx0, bx1, by0, by1 = self._bbox_buckets(a, b)
        if (bx1 - bx0 + 1) * (by1 - by0 + 1) <= self._MAX_BUCKETS:
            for bx in range(bx0, bx1 + 1):
                for by in range(by0, by1 + 1):
                    self._cells.setdefault((bx, by), set()).add(key)
        else:
            # 长线段：只登记两端点桶；跨段相接按端点吸附判定。
            self._cells.setdefault(self._bucket(a[0], a[1]), set()).add(key)
            self._cells.setdefault(self._bucket(b[0], b[1]), set()).add(key)

    def _near_buckets(self, x: float, y: float, radius: float) -> List[Tuple[int, int]]:
        cx, cy = self._bucket(x, y)
        r = int(math.ceil(radius / self.cell))
        return [(bx, by) for bx in range(cx - r, cx + r + 1)
                for by in range(cy - r, cy + r + 1)]

    def query_point(self, p: XY, radius: float) -> Set[str]:
        out: Set[str] = set()
        for b in self._near_buckets(p[0], p[1], radius):
            out.update(self._cells.get(b, set()))
        return out

    def query_segment(self, a: XY, b: XY, radius: float) -> Set[str]:
        bx0, bx1, by0, by1 = self._bbox_buckets(a, b, radius)
        if (bx1 - bx0 + 1) * (by1 - by0 + 1) > self._MAX_BUCKETS:
            # 长查询线段：退化为两端点邻域候选，避免逐桶扫描大包围盒。
            return self.query_point(a, radius) | self.query_point(b, radius)
        out: Set[str] = set()
        for bx in range(bx0, bx1 + 1):
            for by in range(by0, by1 + 1):
                out.update(self._cells.get((bx, by), set()))
        return out

    def point(self, key: str) -> Optional[XY]:
        return self._points.get(key)

    def segment(self, key: str) -> Optional[Tuple[XY, XY]]:
        return self._segments.get(key)
