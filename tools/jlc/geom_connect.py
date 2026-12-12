"""tools.jlc.geom_connect —— B2-05 几何连通层（过孔 / 内层）重建包。

口径（2026-12-12 对 rev3-4layer-out 实测确立，非假设）：

- **只产出重建值，永不当真值**：本包任何输出对象都带 ``source="reconstructed"``；
  不写回真值锚点集合，重建结果不参与 L0 判定。状态取值域与
  ``kernel/truth_layers.py`` 对齐（``reconstructed / blocked_by_truth`` 等），
  本包不修改该文件。
- 过孔识别：过孔只取自 ``Drill_PTH_Through_Via.DRL``（Excellon）；rev3 实测
  **380** 条坐标记录。飞针表对这 380 个过孔 0 收录，过孔只出现在重建值栏。
  三个 DRL 的分项孔数与孔径分布首跑取基线后钉进测试注释与 runs 证据。
- 每个连通分量元素带 ``source="reconstructed"`` 与 ``derived_from``；
  ``derived_from`` 写**真实参与该分量重建的层**（分量内出现图元的层），
  不把全部层名写死造假。
- 纯 Gerber 推不出网名（gerbv / pcb-tools / tracespace / FlatCAM 均不产网表），
  本包不硬凑网名；焊盘到网络的归属由调用方锚点表按坐标容差匹配。

SCOPE（已交付 / 未交付，未完成项必须与 runs/2026-12-12/B2-05/OPEN-ITEMS.md 一致）：

已交付：
  1. 380 过孔识别（VIA DRL 坐标记录）；
  2. 4 铜层图元解析（flash 焊盘 / 走线 / G36-G37 区域）；
  3. 同层并查集连通分量骨架（显式接触规则，见下）；
  4. 跨层电镀孔位链接（PTH + VIA；NPTH 不连铜）；
  5. NET_SPLIT 候选评估：同网焊盘落 >1 分量 -> ``mismatch`` + 「待人工复核」，
     不直接判缺陷；
  6. 缺源回退 ``blocked_by_truth``；在场但改坏 -> :class:`GeomFormatError`（fail）。

未交付（显式登记，不静默降级）：
  1. 真实多边形布尔重叠 / 热焊盘（thermal relief）连通判定；当前骨架用显式接触
     规则近似，跨覆铜区的连通以区域轮廓 + 落入焊盘/走线为准；
  2. Gerber 网名推导；
  3. 内层分割平面（split plane）合法性校验；
  4. 圆弧走线未做离散折线展开，骨架按弦近似（open item）；
  5. 锚点级焊盘-分量归属用坐标容差匹配，未做孔径 / 形状几何核对。

接触规则（同层，保守、可复核）：
  - 走线-走线：线段相交，或端点落在对方线段上（端点容差 ``EP_TOL_MM``）；
  - 焊盘-走线：焊盘中心到线段距离 ≤ 焊盘等效半径 + 走线半宽 + 容差；
  - 焊盘-焊盘：中心距 ≤ 两等效半径之和 + 容差；
  - 区域：焊盘中心 / 走线中点落在区域多边形内，则与该区域分量合并。

只依赖 Python 标准库；解析复用 kernel 既有 W1 解析层（只读，不修改）。
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from kernel.gerber import parse_gerber_file
from kernel.drill import parse_drill_file
from kernel.model import ParseError, UnsupportedFeature

# ---- 状态取值域（与 kernel/truth_layers.py 对齐，本地副本不回写真值） ----
STATE_RECONSTRUCTED = "reconstructed"
STATE_BLOCKED_BY_TRUTH = "blocked_by_truth"
STATE_MISMATCH = "mismatch"
SOURCE_RECONSTRUCTED = "reconstructed"

# 接触容差（mm）。
EP_TOL_MM = 0.01
PAD_TRACK_TOL_MM = 0.02
HOLE_MATCH_TOL_MM = 0.05
ANCHOR_MATCH_TOL_MM = 0.05

#: 铜层登记：(层代码, 文件名, 层名)。
COPPER_LAYERS: Tuple[Tuple[str, str, str], ...] = (
    ("GTL", "Gerber_TopLayer.GTL", "TopLayer"),
    ("GBL", "Gerber_BottomLayer.GBL", "BottomLayer"),
    ("G1", "Gerber_InnerLayer1.G1", "InnerLayer1"),
    ("G2", "Gerber_InnerLayer2.G2", "InnerLayer2"),
)

#: 钻孔登记：(种类, 文件名)。
DRILL_FILES: Tuple[Tuple[str, str], ...] = (
    ("NPTH", "Drill_NPTH_Through.DRL"),
    ("PTH", "Drill_PTH_Through.DRL"),
    ("VIA", "Drill_PTH_Through_Via.DRL"),
)

#: 飞针表层标识 -> 铜层代码。
_ANCHOR_LAYER_MAP: Dict[str, str] = {"T": "GTL", "B": "GBL"}


class GeomConnectError(Exception):
    """几何连通包基础异常。"""


class GeomFormatError(GeomConnectError):
    """在场文件内容不可解析（未知单位 / 宏指令 / 截断等）。

    触发后必须记 ``fail``，不得 skip，不得用空图冒充「0 过孔 = 无缺陷」。
    """


# ---------------------------------------------------------------------------
# 基础几何工具
# ---------------------------------------------------------------------------


def _point_seg_dist(
    px: float, py: float, ax: float, ay: float, bx: float, by: float
) -> float:
    """点到线段距离（mm）。"""
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    c1 = vx * wx + vy * wy
    if c1 <= 0:
        return math.hypot(px - ax, py - ay)
    c2 = vx * vx + vy * vy
    if c2 <= c1:
        return math.hypot(px - bx, py - by)
    t = c1 / c2
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def _cross(ax: float, ay: float, bx: float, by: float) -> float:
    return ax * by - ay * bx


def _seg_intersect(
    ax: float, ay: float, bx: float, by: float,
    cx: float, cy: float, dx: float, dy: float,
) -> bool:
    """线段相交；端点接触落在容差内也算连通。"""
    o1 = _cross(bx - ax, by - ay, cx - ax, cy - ay)
    o2 = _cross(bx - ax, by - ay, dx - ax, dy - ay)
    o3 = _cross(dx - cx, dy - cy, ax - cx, ay - cy)
    o4 = _cross(dx - cx, dy - cy, bx - cx, by - cy)
    if o1 * o2 < 0 and o3 * o4 < 0:
        return True
    # 端点到对方线段距离
    for ex, ey in ((ax, ay), (bx, by)):
        if _point_seg_dist(ex, ey, cx, cy, dx, dy) <= EP_TOL_MM:
            return True
    for ex, ey in ((cx, cy), (dx, dy)):
        if _point_seg_dist(ex, ey, ax, ay, bx, by) <= EP_TOL_MM:
            return True
    return False


def _point_in_poly(x: float, y: float, verts: Sequence[Tuple[float, float]]) -> bool:
    """射线法点在多边形内（边界按外处理）。"""
    inside = False
    n = len(verts)
    j = n - 1
    for i in range(n):
        xi, yi = verts[i]
        xj, yj = verts[j]
        if (yi > y) != (yj > y):
            if x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                inside = not inside
        j = i
    return inside


def _aperture_radius(aperture: Any) -> float:
    """焊盘等效半径（mm）。非圆光圈按外接半对角线保守取值。"""
    diam = getattr(aperture, "diameter", None)
    if diam is not None:
        return diam / 2.0
    params = getattr(aperture, "params", ()) or ()
    if len(params) >= 2:
        w, h = params[0], params[1]
        return math.hypot(w, h) / 2.0
    if params:
        return params[0] / 2.0
    return 0.1


# ---------------------------------------------------------------------------
# 空间分桶（朴素网格，避免 O(n²) 两两比对）
# ---------------------------------------------------------------------------


class _Buckets:
    def __init__(self, cell: float = 1.0) -> None:
        self.cell = cell
        self._b: Dict[Tuple[int, int], List[int]] = {}

    def add(self, nid: int, x: float, y: float) -> None:
        key = (math.floor(x / self.cell), math.floor(y / self.cell))
        self._b.setdefault(key, []).append(nid)

    def near(self, x: float, y: float) -> List[int]:
        cx, cy = math.floor(x / self.cell), math.floor(y / self.cell)
        out: List[int] = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                out.extend(self._b.get((cx + dx, cy + dy), []))
        return out


# ---------------------------------------------------------------------------
# 特征与并查集
# ---------------------------------------------------------------------------


@dataclass
class _Node:
    kind: str  # pad / track / region
    layer: str
    x: float
    y: float
    aperture_code: Optional[int] = None
    aperture_kind: Optional[str] = None
    radius: float = 0.0
    source_file: Optional[str] = None
    source_line: Optional[int] = None
    # 走线端点 / 区域顶点
    pts: List[Tuple[float, float]] = field(default_factory=list)
    extra: Dict[str, Any] = field(default_factory=dict)


class _UnionFind:
    def __init__(self) -> None:
        self.nodes: List[_Node] = []
        self.parent: List[int] = []

    def add(self, node: _Node) -> int:
        nid = len(self.nodes)
        self.nodes.append(node)
        self.parent.append(nid)
        return nid

    def find(self, nid: int) -> int:
        root = nid
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[nid] != root:
            self.parent[nid], nid = root, self.parent[nid]
        return root

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


# ---------------------------------------------------------------------------
# 锚点归一化
# ---------------------------------------------------------------------------


def _normalize_anchor(a: Any) -> Dict[str, Any]:
    if isinstance(a, dict):
        return {
            "name": a.get("name") or a.get("ref") or "",
            "ref": a.get("ref", ""),
            "net": a.get("net", ""),
            "x": float(a["x"]),
            "y": float(a["y"]),
            "layer": a.get("layer", ""),
        }
    return {
        "name": getattr(a, "name", ""),
        "ref": getattr(a, "ref", ""),
        "net": getattr(a, "net", ""),
        "x": float(a.x),
        "y": float(a.y),
        "layer": getattr(a, "layer", ""),
    }


# ---------------------------------------------------------------------------
# 分析器
# ---------------------------------------------------------------------------


class GeometryAnalyzer:
    """解析 Gerber 铜层 + Excellon 钻孔，重建连通分量骨架。"""

    def __init__(self, gerber_dir: Path) -> None:
        self.dir = Path(gerber_dir)
        self.uf = _UnionFind()

    # -- 文件存在性 / 缺失登记 --------------------------------------------

    def _required_files(self) -> List[Tuple[str, Path]]:
        out: List[Tuple[str, Path]] = []
        for code, fn, _ in COPPER_LAYERS:
            out.append((fn, self.dir / fn))
        for kind, fn in DRILL_FILES:
            out.append((fn, self.dir / fn))
        return out

    # -- 解析 -------------------------------------------------------------

    def _parse_copper(self, code: str, fn: str) -> Any:
        path = self.dir / fn
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise GeomFormatError(f"读取铜层失败 {fn}: {exc}") from exc
        if not re.search(r"%MO(MM|IN)\*%", text):
            raise GeomFormatError(f"铜层 {fn} 未知 / 缺失单位声明（%MO）")
        if "M02" not in text:
            raise GeomFormatError(f"铜层 {fn} 流截断：未见 M02")
        try:
            return parse_gerber_file(str(path))
        except (ParseError, UnsupportedFeature) as exc:
            raise GeomFormatError(f"铜层 {fn} 解析失败: {exc}") from exc

    def _parse_drill(self, kind: str, fn: str) -> Any:
        path = self.dir / fn
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise GeomFormatError(f"读取钻孔失败 {fn}: {exc}") from exc
        if "M30" not in text:
            raise GeomFormatError(f"钻孔 {fn} 流截断：未见 M30")
        try:
            return parse_drill_file(str(path))
        except (ParseError, UnsupportedFeature) as exc:
            raise GeomFormatError(f"钻孔 {fn} 解析失败: {exc}") from exc

    # -- 特征装载 ---------------------------------------------------------

    def _load_layer(self, layer: Any, code: str) -> None:
        src = layer.source_file or ""
        for pad in layer.pads:
            ap = pad.aperture
            node = _Node(
                kind="pad",
                layer=code,
                x=pad.x,
                y=pad.y,
                aperture_code=ap.code,
                aperture_kind=ap.kind,
                radius=_aperture_radius(ap),
                source_file=src,
                source_line=pad.source_line,
            )
            self.uf.add(node)
        for track in layer.tracks:
            sx, sy = track.start
            ex, ey = track.end
            center = None
            if track.center is not None:
                cx, cy = track.center
                center = [cx, cy]
            node = _Node(
                kind="track",
                layer=code,
                x=(sx + ex) / 2.0,
                y=(sy + ey) / 2.0,
                source_file=src,
                source_line=track.source_line,
                pts=[(sx, sy), (ex, ey)],
                extra={
                    "is_arc": track.is_arc,
                    "width": track.width,
                    "center": center,
                },
            )
            self.uf.add(node)
        for region in layer.regions:
            verts = list(region.vertices)
            cx = sum(v[0] for v in verts) / len(verts)
            cy = sum(v[1] for v in verts) / len(verts)
            node = _Node(
                kind="region",
                layer=code,
                x=cx,
                y=cy,
                source_file=src,
                source_line=region.source_line,
                pts=verts,
            )
            self.uf.add(node)

    # -- 同层连通 ---------------------------------------------------------

    def _connect(self) -> None:
        uf = self.uf
        pads = [nid for nid, n in enumerate(uf.nodes) if n.kind == "pad"]
        tracks = [nid for nid, n in enumerate(uf.nodes) if n.kind == "track"]
        regions = [nid for nid, n in enumerate(uf.nodes) if n.kind == "region"]

        pgrid = _Buckets()
        tgrid = _Buckets()
        for nid in pads:
            n = uf.nodes[nid]
            pgrid.add(nid, n.x, n.y)
        for nid in tracks:
            n = uf.nodes[nid]
            tgrid.add(nid, n.x, n.y)

        # 走线-走线
        for nid in tracks:
            n = uf.nodes[nid]
            (ax, ay), (bx, by) = n.pts[0], n.pts[1]
            for other in tgrid.near(n.x, n.y):
                if other <= nid:
                    continue
                m = uf.nodes[other]
                (cx, cy), (dx, dy) = m.pts[0], m.pts[1]
                if n.layer != m.layer:
                    continue
                if _seg_intersect(ax, ay, bx, by, cx, cy, dx, dy):
                    uf.union(nid, other)

        # 焊盘-走线
        for nid in pads:
            n = uf.nodes[nid]
            for other in tgrid.near(n.x, n.y):
                m = uf.nodes[other]
                if n.layer != m.layer:
                    continue
                (ax, ay), (bx, by) = m.pts[0], m.pts[1]
                dist = _point_seg_dist(n.x, n.y, ax, ay, bx, by)
                if dist <= n.radius + m.extra["width"] / 2.0 + PAD_TRACK_TOL_MM:
                    uf.union(nid, other)

        # 焊盘-焊盘
        for nid in pads:
            n = uf.nodes[nid]
            for other in pgrid.near(n.x, n.y):
                if other <= nid:
                    continue
                m = uf.nodes[other]
                if n.layer != m.layer:
                    continue
                if math.hypot(n.x - m.x, n.y - m.y) <= n.radius + m.radius + PAD_TRACK_TOL_MM:
                    uf.union(nid, other)

        # 区域并入：落入区域的焊盘 / 走线中点
        for rid in regions:
            r = uf.nodes[rid]
            verts = r.pts
            for nid in pads:
                n = uf.nodes[nid]
                if n.layer != r.layer:
                    continue
                if _point_in_poly(n.x, n.y, verts):
                    uf.union(rid, nid)
            for nid in tracks:
                n = uf.nodes[nid]
                if n.layer != r.layer:
                    continue
                if _point_in_poly(n.x, n.y, verts):
                    uf.union(rid, nid)

    # -- 跨层电镀孔位链接 -------------------------------------------------

    def _link_plated_holes(self, parsed: Dict[str, Any]) -> None:
        uf = self.uf
        # 全部焊盘空间索引
        pad_grid = _Buckets()
        for nid, n in enumerate(uf.nodes):
            if n.kind == "pad":
                pad_grid.add(nid, n.x, n.y)
        for kind, d in parsed.items():
            if kind == "NPTH":
                continue  # 非电镀孔不连铜
            for hit in d.hits:
                near = pad_grid.near(hit.x, hit.y)
                roots = [uf.find(nid) for nid in near
                         if math.hypot(uf.nodes[nid].x - hit.x,
                                       uf.nodes[nid].y - hit.y) <= HOLE_MATCH_TOL_MM]
                if len(roots) > 1:
                    base = roots[0]
                    for r in roots[1:]:
                        uf.parent[r] = base

    # -- 分量装配 ---------------------------------------------------------

    def _assemble(self) -> List[Dict[str, Any]]:
        uf = self.uf
        groups: Dict[int, List[int]] = {}
        for nid, n in enumerate(uf.nodes):
            root = uf.find(nid)
            groups.setdefault(root, []).append(nid)

        components: List[Dict[str, Any]] = []
        for idx, (root, members) in enumerate(sorted(groups.items())):
            layers = sorted({uf.nodes[m].layer for m in members})
            pads = [m for m in members if uf.nodes[m].kind == "pad"]
            tracks = [m for m in members if uf.nodes[m].kind == "track"]
            regions = [m for m in members if uf.nodes[m].kind == "region"]
            pad_records = []
            for m in pads:
                n = uf.nodes[m]
                pad_records.append({
                    "x": round(n.x, 5),
                    "y": round(n.y, 5),
                    "layer": n.layer,
                    "aperture_code": n.aperture_code,
                    "aperture_kind": n.aperture_kind,
                    "source_file": n.source_file,
                    "source_line": n.source_line,
                })
            components.append({
                "component_id": f"C{idx:03d}",
                "source": SOURCE_RECONSTRUCTED,
                "derived_from": layers,
                "layers": layers,
                "cross_layer": len(layers) > 1,
                "pad_count": len(pads),
                "track_count": len(tracks),
                "region_count": len(regions),
                "pads": pad_records,
            })
        return components

    # -- 主入口 -----------------------------------------------------------

    def analyze(self, anchors: Optional[Sequence[Any]] = None) -> Dict[str, Any]:
        required = self._required_files()
        missing = [name for name, p in required if not p.exists()]
        if missing:
            return self._blocked_report(missing)

        layers: Dict[str, Any] = {}
        drills: Dict[str, Any] = {}

        for code, fn, _ in COPPER_LAYERS:
            layer = self._parse_copper(code, fn)
            self._load_layer(layer, code)
            layers[code] = {
                "file": fn,
                "name": layer.name,
                "pads": len(layer.pads),
                "tracks": len(layer.tracks),
                "regions": len(layer.regions),
            }

        parsed_drills: Dict[str, Any] = {}
        for kind, fn in DRILL_FILES:
            d = self._parse_drill(kind, fn)
            parsed_drills[kind] = d
            dist: Dict[float, int] = {}
            for h in d.hits:
                key = round(h.diameter, 5)
                dist[key] = dist.get(key, 0) + 1
            drills[kind] = {
                "file": fn,
                "holes": len(d.hits),
                "slots": len(d.slots),
                "plated": d.plated,
                "tool_diameter_distribution": {
                    ("%.5f" % k): v for k, v in sorted(dist.items())
                },
                "tools": {k: round(v, 5) for k, v in d.tools.items()},
            }

        self._connect()
        self._link_plated_holes(parsed_drills)
        components = self._assemble()

        anchor_list = [_normalize_anchor(a) for a in (anchors or [])]
        net_summary, net_split, anchor_matched, anchor_unmatched = evaluate_net_split(
            anchor_list, components
        )

        return {
            "schema_version": "1.0.0",
            "dimension": "geometry_connectivity",
            "source": SOURCE_RECONSTRUCTED,
            "reconstructed": True,
            "state": STATE_RECONSTRUCTED,
            "gerber_dir": str(self.dir),
            "layers": layers,
            "drills": drills,
            "components": components,
            "net_summary": net_summary,
            "net_split": net_split,
            "anchor_matched": anchor_matched,
            "anchor_unmatched": anchor_unmatched,
            "open_items": [
                "真实多边形布尔重叠 / 热焊盘连通判定未做（骨架为显式接触规则近似）",
                "Gerber 网名推导未做；焊盘-网络归属由锚点坐标容差匹配",
                "内层分割平面合法性未校验",
                "圆弧走线按弦近似，未做离散折线展开",
                "锚点级归属未做孔径 / 形状几何核对",
            ],
        }

    def _blocked_report(self, missing: List[str]) -> Dict[str, Any]:
        return {
            "schema_version": "1.0.0",
            "dimension": "geometry_connectivity",
            "source": SOURCE_RECONSTRUCTED,
            "reconstructed": True,
            "state": STATE_BLOCKED_BY_TRUTH,
            "gerber_dir": str(self.dir),
            "missing_sources": missing,
            "layers": None,
            "drills": None,
            "components": None,
            "net_summary": None,
            "net_split": None,
            "open_items": [
                "缺源回退：几何维度记 blocked_by_truth；未解析任何铜层 / 钻孔",
            ],
        }


# ---------------------------------------------------------------------------
# NET_SPLIT 评估（纯函数，供 analyze 与测试直接调用）
# ---------------------------------------------------------------------------


def _pad_component_index(
    components: Sequence[Dict[str, Any]],
) -> Dict[Tuple[str, float, float], str]:
    """焊盘坐标 -> 分量 ID 索引（同层最近邻由调用方匹配）。"""
    idx: Dict[Tuple[str, float, float], str] = {}
    for comp in components:
        for pad in comp["pads"]:
            idx[(pad["layer"], round(pad["x"], 5), round(pad["y"], 5))] = comp["component_id"]
    return idx


def evaluate_net_split(
    anchors: Sequence[Dict[str, Any]],
    components: Sequence[Dict[str, Any]],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """按锚点表评估各网络的重建分量归属。

    返回 ``(net_summary, net_split)``：

    - ``net_summary``: 每网络锚点数 / 命中分量数 / 分量 ID；
    - ``net_split``: 同网焊盘落在 >1 个分量的候选，状态 ``mismatch``，
      标注「待人工复核」，``defect=False``（不直接判缺陷）。
    """
    comp_by_id = {c["component_id"]: c for c in components}
    # 锚点 -> 最近重建焊盘（同层，容差内）。锚点坐标为 mil，先换算 mm。
    MIL_TO_MM = 0.0254
    matched: List[Tuple[Dict[str, Any], str]] = []
    for anchor in anchors:
        layer_code = _ANCHOR_LAYER_MAP.get(anchor["layer"], anchor["layer"])
        ax = anchor["x"] * MIL_TO_MM
        ay = anchor["y"] * MIL_TO_MM
        best: Optional[Tuple[float, str]] = None
        for comp in components:
            for pad in comp["pads"]:
                if pad["layer"] != layer_code:
                    continue
                d = math.hypot(pad["x"] - ax, pad["y"] - ay)
                if d <= ANCHOR_MATCH_TOL_MM and (best is None or d < best[0]):
                    best = (d, comp["component_id"])
        if best is not None:
            matched.append((anchor, best[1]))

    by_net: Dict[str, Dict[str, Any]] = {}
    for anchor, comp_id in matched:
        net = anchor["net"] or "unassigned"
        entry = by_net.setdefault(net, {"anchors": 0, "component_ids": []})
        entry["anchors"] += 1
        if comp_id not in entry["component_ids"]:
            entry["component_ids"].append(comp_id)

    net_summary: Dict[str, Any] = {}
    net_split: List[Dict[str, Any]] = []
    for net, entry in sorted(by_net.items()):
        comp_ids = sorted(entry["component_ids"])
        net_summary[net] = {
            "anchors": entry["anchors"],
            "component_count": len(comp_ids),
            "component_ids": comp_ids,
        }
        if len(comp_ids) > 1:
            net_split.append({
                "net": net,
                "anchor_count": entry["anchors"],
                "component_ids": comp_ids,
                "component_count": len(comp_ids),
                "status": STATE_MISMATCH,
                "defect": False,
                "review": "待人工复核",
                "note": "同一网络焊盘落在 >1 个重建连通分量；不直接判缺陷，交人工复核。",
                "source": SOURCE_RECONSTRUCTED,
            })
    return net_summary, net_split, len(matched), len(anchors) - len(matched)


def analyze(gerber_dir: Any, anchors: Optional[Sequence[Any]] = None) -> Dict[str, Any]:
    """包级入口：解析 ``gerber_dir`` 下铜层与钻孔，返回重建报告 dict。"""
    return GeometryAnalyzer(Path(gerber_dir)).analyze(anchors=anchors)
