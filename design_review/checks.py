"""checks.py —— L1 各规则的判定实现。

每条规则的 handler 签名：``handler(ctx, rule) -> List[dict]``。

口径：
- 只在制造包 / 网表 / 坐标上做可测量的几何比较；不猜器件值、不猜 datasheet 参数。
- profile 限值为 ``null``（未公布 / 未核实）时，对应比较记 unknown，不用默认值补。
- 命中违规才产出 finding；未命中静默返回空列表（规则计为 ran）。
- severity 一律沿用 rules.json 的 ``default_severity``，handler 不升级。
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Tuple

from kernel.geometry import (
    aperture_max_radius,
    distance_point_segment,
    point_in_polygon,
    segments_contact,
    SpatialGrid,
)
from kernel.model import POLARITY_DARK

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

# 测量 / 坐标取整容差（mm）：EDA 导出的光圈与坐标存在取整，临界偏差在容差内
# 不判客观违规，避免把好板误升 blocker。容差口径在报告 notes 中留痕。
COMPARE_EPS_MM = 0.01

# 焊盘与钻孔吸附上限（mm）：超过该距离视为未命中同一焊盘。
_PAD_MATCH_TOL_MM = 1.0

# 钻孔坐标与元件引脚 / 阻焊开窗的吸附容差（mm）。
_PIN_MATCH_TOL_MM = 0.15

# 钻孔文件名中标识过孔的关键字（大小写不敏感）。
_VIA_FILE_RE = re.compile(r"via", re.IGNORECASE)

# 线距连通簇判定：端点吸附 / 走线相接容差（mm），与 kernel.connectivity 默认对齐。
_CLUSTER_SNAP_MM = 0.02


# ---------------------------------------------------------------------------
# finding 构造辅助
# ---------------------------------------------------------------------------


def _build_finding(
    rule: Dict[str, Any],
    *,
    observed: str,
    expected: str,
    evidence: Dict[str, Any],
    suggestion: str,
    subject: Optional[Dict[str, Any]] = None,
    layer: Optional[str] = None,
    net: Optional[str] = None,
    refdes: Optional[str] = None,
    confidence: float = 0.9,
    requires_simulation: bool = False,
) -> Dict[str, Any]:
    """按固定字段形状组装一条 finding。"""
    subject = subject or {}
    subject.setdefault("refdes", refdes)
    subject.setdefault("net", net)
    subject.setdefault("layer", layer)
    coords = evidence.get("coordinates_mm") if evidence else None
    if coords and isinstance(coords[0], list):
        subject.setdefault("xy_mm", coords[0])
    return {
        "rule_id": rule["id"],
        "category": rule["category"],
        "severity": rule["default_severity"],
        "status": "finding",
        "confidence": round(float(confidence), 2),
        "subject": subject,
        "observed": observed,
        "expected": expected,
        "evidence": evidence,
        "source": {
            "profile": None,  # 由 engine 回填 profile 标签
            "rule": rule["id"],
            "sources": rule.get("sources", []),
        },
        "requires_simulation": bool(requires_simulation),
        "suggestion": suggestion,
    }


# ---------------------------------------------------------------------------
# 几何辅助
# ---------------------------------------------------------------------------


def _pad_effective_diameter(pad: Any) -> Optional[float]:
    """焊盘有效外径（mm）：圆取直径；方 / 腰圆取短边；多边形取外接圆直径。

    宏光圈退化为外接直径上界。无法取值时返回 None。
    """
    ap = pad.aperture
    params = ap.params
    if ap.kind == "C":
        return params[0] if params else None
    if ap.kind in ("R", "O"):
        return min(params[0], params[1]) if len(params) >= 2 else None
    if ap.kind == "P":
        return params[0] if params else None
    return aperture_max_radius(ap) * 2.0


def _nearest_copper_pad(ctx: Any, x: float, y: float) -> Optional[Any]:
    """在所有铜层上找距 (x, y) 最近的 flash 焊盘；超过吸附容差返回 None。"""
    best: Optional[Any] = None
    best_d = _PAD_MATCH_TOL_MM
    for layer in ctx.package.layers.values():
        for pad in layer.pads:
            d = math.hypot(pad.x - x, pad.y - y)
            if d <= best_d:
                best_d, best = d, pad
    return best


# ---------------------------------------------------------------------------
# DFM-01 孔环
# ---------------------------------------------------------------------------


def _drill_key(drill: Any) -> Tuple[float, float, float, bool]:
    """钻孔去重键：坐标 + 孔径 + 镀覆属性。"""
    return (round(drill.x, 4), round(drill.y, 4),
            round(drill.diameter, 4), drill.plated)


def _collect_via_keys(ctx: Any) -> set:
    """坐标出现在文件名含 ``via`` 的钻孔文件中的孔键集合。"""
    keys: set = set()
    for drill in ctx.package.drills:
        if _VIA_FILE_RE.search(drill.source_file or ""):
            keys.add(_drill_key(drill))
    return keys


def _collect_mask_points(ctx: Any) -> List[Tuple[float, float]]:
    """外层阻焊开窗中心坐标（元件引脚开窗 / 过孔盖油区分信号）。"""
    pts: List[Tuple[float, float]] = []
    for layer in ctx.mask_layers:
        for pad in layer.pads:
            pts.append((pad.x, pad.y))
    return pts


def _collect_placement_points(ctx: Any) -> List[Tuple[float, float, Optional[str]]]:
    """装配坐标（refdes, x, y）；坐标缺失的行跳过。"""
    pts: List[Tuple[float, float, Optional[str]]] = []
    for row in getattr(ctx, "placement", []) or []:
        x, y = row.get("x_mm"), row.get("y_mm")
        if x is None or y is None:
            continue
        pts.append((float(x), float(y), row.get("refdes")))
    return pts


def _classify_drill(
    drill: Any,
    via_keys: set,
    mask_pts: List[Tuple[float, float]],
    placement_pts: List[Tuple[float, float, Optional[str]]],
) -> Tuple[str, str]:
    """区分元件孔(tht) / 过孔(via) / 非金属化(npth) / 待定(undetermined)。

    判据按可靠性排序，任一可靠信号命中即定性；信号不足时落
    ``undetermined``，不默认按元件孔（PTH）套用 0.18 mm 限值。
    """
    if not drill.plated:
        return "npth", "钻孔文件标记 NON_PLATED / NPTH（非金属化孔）"
    if _VIA_FILE_RE.search(drill.source_file or "") or _drill_key(drill) in via_keys:
        return "via", "孔位属于过孔钻孔文件（文件名含 via），或坐标同时出现在 via 钻孔文件"
    for px, py, ref in placement_pts:
        if math.hypot(px - drill.x, py - drill.y) <= _PIN_MATCH_TOL_MM:
            return "tht", f"坐标匹配装配引脚 {ref or '?'}（元件孔）"
    for mx, my in mask_pts:
        if math.hypot(mx - drill.x, my - drill.y) <= _PIN_MATCH_TOL_MM:
            return "tht", "外层阻焊开窗居中于孔（元件引脚盘特征；过孔通常盖油不开窗）"
    return "undetermined", "缺网表 / 装配坐标 / 阻焊开窗等可靠信号，无法区分元件孔与过孔"


def check_annular_ring(ctx: Any, rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    """孔环 = (焊盘外径 − 钻孔直径) / 2，按孔型对照对应 profile 限值。

    口径：
    - ``npth``：对照 ``min_npth_ring_mm``；无铜盘的机械孔不构成孔环违规。
    - ``tht``（元件孔）：对照 ``min_annular_ring_mm``；低于推荐值
      ``recommended_annular_ring_mm`` 仅记 advisory note，不升 blocker。
    - ``via``：profile 无 via 环限值字段，不套用 PTH 限值，记 unknown。
    - ``undetermined``：可靠信号不足，记 unknown，不默认 blocker。
    """
    cap = ctx.capabilities
    lim_tht = cap.get("min_annular_ring_mm")
    lim_npth = cap.get("min_npth_ring_mm")
    recommended = cap.get("recommended_annular_ring_mm")

    via_keys = _collect_via_keys(ctx)
    mask_pts = _collect_mask_points(ctx)
    placement_pts = _collect_placement_points(ctx)

    findings: List[Dict[str, Any]] = []
    seen: set = set()
    unknown_bits: List[str] = []
    has_via = has_undetermined = False

    for drill in ctx.package.drills:
        key = _drill_key(drill)
        if key in seen:
            continue
        seen.add(key)

        cls, reason = _classify_drill(drill, via_keys, mask_pts, placement_pts)
        if cls == "via":
            has_via = True
        elif cls == "undetermined":
            has_undetermined = True

        pad = _nearest_copper_pad(ctx, drill.x, drill.y)
        pad_dia = _pad_effective_diameter(pad) if pad is not None else None
        ring = ((pad_dia - drill.diameter) / 2.0) if pad_dia is not None else None

        if cls == "npth":
            if lim_npth is None:
                unknown_bits.append("NPTH 孔环下限 min_npth_ring_mm 为 null")
                continue
            if ring is None:
                continue  # 机械孔无铜盘：不构成孔环违规
            if ring < lim_npth - COMPARE_EPS_MM:
                findings.append(_build_finding(
                    rule,
                    observed=f"NPTH 孔环 {ring:.3f} mm（焊盘 {pad_dia:.3f} mm − 钻孔 {drill.diameter:.3f} mm）",
                    expected=f"≥ {lim_npth} mm（{ctx.profile_label}，NPTH）",
                    evidence={
                        "files": [f for f in (drill.source_file, pad.source_file) if f],
                        "coordinates_mm": [[round(drill.x, 4), round(drill.y, 4)]],
                        "metric": "annular_ring_mm",
                        "value": round(ring, 4),
                        "limit": lim_npth,
                        "hole_class": cls,
                        "classification_reason": reason,
                    },
                    suggestion="加大 NPTH 焊盘外径或确认该孔应为非金属化固定孔；"
                               "无铜盘的机械孔不需孔环。",
                    layer=pad.layer if pad else None,
                    confidence=0.9,
                ))
            continue

        if cls == "via":
            # profile 无 via 环限值字段：不套用 PTH 0.18 mm，该子集记 unknown。
            continue

        if cls == "undetermined":
            continue

        # tht 元件孔
        if lim_tht is None:
            unknown_bits.append("元件孔（PTH）孔环下限 min_annular_ring_mm 为 null")
            continue
        if ring is None:
            continue
        if ring < lim_tht - COMPARE_EPS_MM:
            findings.append(_build_finding(
                rule,
                observed=f"元件孔孔环 {ring:.3f} mm（焊盘 {pad_dia:.3f} mm − 钻孔 {drill.diameter:.3f} mm）",
                expected=f"≥ {lim_tht} mm（{ctx.profile_label}，PTH 元件孔）",
                evidence={
                    "files": [f for f in (drill.source_file, pad.source_file) if f],
                    "coordinates_mm": [[round(drill.x, 4), round(drill.y, 4)]],
                    "metric": "annular_ring_mm",
                    "value": round(ring, 4),
                    "limit": lim_tht,
                    "hole_class": cls,
                    "classification_reason": reason,
                },
                suggestion="加大对应元件孔焊盘外径或减小钻孔直径，使孔环达到板厂最小要求；"
                           "若为 via-in-pad，按板厂填孔 / 盖油工艺复核。",
                layer=pad.layer,
                confidence=0.9,
            ))
        elif recommended is not None and ring < recommended - COMPARE_EPS_MM:
            ctx.add_note(
                f"DFM-01: 元件孔 ({drill.x:.3f}, {drill.y:.3f}) 孔环 {ring:.3f} mm "
                f"低于推荐值 {recommended} mm（未达 blocker）。"
            )

    if has_via:
        unknown_bits.append(
            "profile 缺 via 环限值字段（如 min_via_ring_mm）；过孔环不套用 PTH 限值，"
            "该子集记 unknown")
    if has_undetermined:
        unknown_bits.append(
            "存在无法可靠区分元件孔 / 过孔的孔位（缺网表 / 装配坐标 / 阻焊开窗信号），"
            "记 unknown，不默认 blocker")
    if unknown_bits:
        ctx.record_unknown(rule, "；".join(unknown_bits))
    return findings


# ---------------------------------------------------------------------------
# DFM-02 线宽 / 线距
# ---------------------------------------------------------------------------


def _copper_features(layer: Any) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """提取一层的深色铜焊盘 / 走线，附带半径 / 半线宽；CLEAR 极性跳过。"""
    pads: List[Dict[str, Any]] = []
    tracks: List[Dict[str, Any]] = []
    for i, pad in enumerate(layer.pads):
        if pad.polarity != POLARITY_DARK:
            continue
        dia = _pad_effective_diameter(pad)
        if dia is None:
            continue
        pads.append({"id": f"P{i}", "x": pad.x, "y": pad.y, "r": dia / 2.0,
                     "source": pad.source_file})
    for j, tr in enumerate(layer.tracks):
        if tr.polarity != POLARITY_DARK:
            continue
        tracks.append({"id": f"T{j}", "a": tr.start, "b": tr.end,
                       "hw": tr.width / 2.0, "source": tr.source_file})
    return pads, tracks


def _build_cluster_parent(pads: List[Dict[str, Any]],
                          tracks: List[Dict[str, Any]]) -> Dict[str, str]:
    """同层几何连通簇：端点吸附焊盘、走线相接即并入同一簇。

    无网表坐标时，连通簇作为「同网」代理：同簇铜特征不参与线距比较。
    """
    parent: Dict[str, str] = {}

    def find(n: str) -> str:
        parent.setdefault(n, n)
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for p in pads:
        parent[p["id"]] = p["id"]
    for t in tracks:
        parent[t["id"]] = t["id"]

    pad_grid = SpatialGrid(cell_size=max(_CLUSTER_SNAP_MM, 0.5))
    for p in pads:
        pad_grid.insert_point(p["id"], (p["x"], p["y"]))

    by_pad = {p["id"]: p for p in pads}
    for t in tracks:
        for pt in (t["a"], t["b"]):
            for pid in pad_grid.query_point(pt, _CLUSTER_SNAP_MM + 1.0):
                p = by_pad[pid]
                if math.hypot(p["x"] - pt[0], p["y"] - pt[1]) <= (
                        _CLUSTER_SNAP_MM + p["r"] + t["hw"]):
                    union(t["id"], pid)

    trk_grid = SpatialGrid(cell_size=max(_CLUSTER_SNAP_MM, 0.5))
    for t in tracks:
        trk_grid.insert_segment(t["id"], t["a"], t["b"])
    by_trk = {t["id"]: t for t in tracks}

    # 走线压焊盘本体（扇出 / 引脚盘中走线）：段身落入焊盘半径范围即并入同簇。
    for p in pads:
        for tid in trk_grid.query_point((p["x"], p["y"]), p["r"] + 1.0):
            t = by_trk[tid]
            if distance_point_segment((p["x"], p["y"]), t["a"], t["b"]) <= (
                    _CLUSTER_SNAP_MM + p["r"] + t["hw"]):
                union(p["id"], tid)

    seen: set = set()
    for t in tracks:
        for oid in trk_grid.query_segment(t["a"], t["b"], _CLUSTER_SNAP_MM + 1.0):
            if oid == t["id"]:
                continue
            pair = tuple(sorted((t["id"], oid)))
            if pair in seen:
                continue
            seen.add(pair)
            o = by_trk[oid]
            if segments_contact(t["a"], t["b"], o["a"], o["b"], _CLUSTER_SNAP_MM):
                union(t["id"], oid)
    return parent


def _same_cluster(parent: Dict[str, str], a: str, b: str) -> bool:
    def find(n: str) -> str:
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n
    return find(a) == find(b)


def _pad_pad_clearance(p: Dict[str, Any], q: Dict[str, Any]) -> float:
    return math.hypot(p["x"] - q["x"], p["y"] - q["y"]) - p["r"] - q["r"]


def _pad_track_clearance(p: Dict[str, Any], t: Dict[str, Any]) -> float:
    return distance_point_segment((p["x"], p["y"]), t["a"], t["b"]) - p["r"] - t["hw"]


def _track_track_clearance(t1: Dict[str, Any], t2: Dict[str, Any]) -> float:
    if segments_contact(t1["a"], t1["b"], t2["a"], t2["b"], 0.0):
        return 0.0
    d = min(
        distance_point_segment(t1["a"], t2["a"], t2["b"]),
        distance_point_segment(t1["b"], t2["a"], t2["b"]),
        distance_point_segment(t2["a"], t1["a"], t1["b"]),
        distance_point_segment(t2["b"], t1["a"], t1["b"]),
    )
    return d - t1["hw"] - t2["hw"]


def check_trace_width_space(ctx: Any, rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    """线宽低于 profile 最小值；线距比较同层不同连通簇铜特征的最小间距。

    线距口径：
    - 仅比较同一铜层、不同连通簇（无网表坐标时的同网代理）的深色铜特征；
      同簇 / 共端点相连走线不算间距违规。
    - 网格分桶 + 邻近查询，避免 O(n²) 全量两两比较。
    - profile 无 ``min_space_mm`` 时线距子集记 unknown；区域铜皮（pour）
      外形未纳入布尔比较，留 note 说明未闭环子集。
    """
    cap = ctx.capabilities
    min_width = cap.get("min_trace_mm")
    min_space = cap.get("min_space_mm")
    if min_width is None and min_space is None:
        ctx.record_unknown(rule, "profile 未公布线宽/线距下限（min_trace_mm / min_space_mm 为 null）")
        return []

    findings: List[Dict[str, Any]] = []

    # ---- 线宽子集 ----
    if min_width is not None:
        for layer in ctx.package.layers.values():
            for track in layer.tracks:
                if track.polarity != POLARITY_DARK:
                    continue
                if track.width < min_width - COMPARE_EPS_MM:
                    findings.append(_build_finding(
                        rule,
                        observed=f"线宽 {track.width:.3f} mm",
                        expected=f"≥ {min_width} mm（{ctx.profile_label}）",
                        evidence={
                            "files": [f for f in [track.source_file] if f],
                            "coordinates_mm": [
                                [round(track.start[0], 4), round(track.start[1], 4)],
                                [round(track.end[0], 4), round(track.end[1], 4)],
                            ],
                            "metric": "trace_width_mm",
                            "value": round(track.width, 4),
                            "limit": min_width,
                        },
                        suggestion="加粗该走线至板厂最小线宽以上；若为关键网络，复核阻抗与载流。",
                        layer=layer.name,
                        confidence=0.9,
                    ))

    # ---- 线距子集 ----
    if min_space is None:
        ctx.record_unknown(rule, "profile 未公布线距下限 min_space_mm 为 null；线距子集记 unknown")
        return findings

    query_radius = min_space + 1.0
    for layer in ctx.package.layers.values():
        pads, tracks = _copper_features(layer)
        if not pads and not tracks:
            continue
        by_id = {f["id"]: f for f in pads + tracks}
        parent = _build_cluster_parent(pads, tracks)

        pad_grid = SpatialGrid(cell_size=max(min_space, 0.5))
        for p in pads:
            pad_grid.insert_point(p["id"], (p["x"], p["y"]))
        trk_grid = SpatialGrid(cell_size=max(min_space, 0.5))
        for t in tracks:
            trk_grid.insert_segment(t["id"], t["a"], t["b"])

        reported: set = set()

        def _emit(fid1: str, fid2: str, clearance: float,
                  coords: List[List[float]], kind: str) -> None:
            pair = tuple(sorted((fid1, fid2)))
            if pair in reported:
                return
            if _same_cluster(parent, fid1, fid2):
                return
            # 物理重叠（clearance < 0）：几何上属于相连铜，真短路归网表短路检查，
            # 纯几何线距子集不据此阻断。
            if clearance < 0.0:
                return
            reported.add(pair)
            f1, f2 = by_id[fid1], by_id[fid2]
            findings.append(_build_finding(
                rule,
                observed=f"{kind} 间距 {clearance:.3f} mm",
                expected=f"≥ {min_space} mm（{ctx.profile_label}，线距）",
                evidence={
                    "files": [f for f in (f1.get("source"), f2.get("source")) if f],
                    "coordinates_mm": coords,
                    "metric": "trace_clearance_mm",
                    "value": round(clearance, 4),
                    "limit": min_space,
                },
                suggestion="拉开相邻不同网络铜特征的间距；若两端本应相连，复核是否存在短接 / 孤岛。",
                layer=layer.name,
                confidence=0.85,
            ))

        # 焊盘 ↔ 焊盘
        for p in pads:
            for qid in pad_grid.query_point((p["x"], p["y"]), query_radius):
                if qid == p["id"]:
                    continue
                q = by_id[qid]
                cl = _pad_pad_clearance(p, q)
                if cl < min_space - COMPARE_EPS_MM:
                    _emit(p["id"], qid, cl, [
                        [round(p["x"], 4), round(p["y"], 4)],
                        [round(q["x"], 4), round(q["y"], 4)],
                    ], "焊盘-焊盘")

        # 焊盘 ↔ 走线
        for p in pads:
            for tid in trk_grid.query_point((p["x"], p["y"]), query_radius):
                t = by_id[tid]
                cl = _pad_track_clearance(p, t)
                if cl < min_space - COMPARE_EPS_MM:
                    _emit(p["id"], tid, cl, [
                        [round(p["x"], 4), round(p["y"], 4)],
                        [round(t["a"][0], 4), round(t["a"][1], 4)],
                    ], "焊盘-走线")

        # 走线 ↔ 走线
        for t in tracks:
            for oid in trk_grid.query_segment(t["a"], t["b"], query_radius):
                if oid == t["id"]:
                    continue
                o = by_id[oid]
                cl = _track_track_clearance(t, o)
                if cl < min_space - COMPARE_EPS_MM:
                    _emit(t["id"], oid, cl, [
                        [round(t["a"][0], 4), round(t["a"][1], 4)],
                        [round(o["a"][0], 4), round(o["a"][1], 4)],
                    ], "走线-走线")

    ctx.add_note("DFM-02: 区域铜皮（G36/G37 铺铜）外形未纳入线距布尔比较；"
                 "铺铜与相邻铜特征的间距子集本版未闭环。")
    return findings


# ---------------------------------------------------------------------------
# DFM-03 铜到板边
# ---------------------------------------------------------------------------


def _outline_segments(ctx: Any) -> List[Any]:
    """轮廓层线段：取 outline 层走线（矩形框 / 直线边）。"""
    segs: List[Any] = []
    for layer in ctx.outline_layers:
        segs.extend(layer.tracks)
    return segs


def check_copper_to_edge(ctx: Any, rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    """铜特征（焊盘 / 走线端点）到板边轮廓的最小距离对照 profile 下限。"""
    cap = ctx.capabilities
    lim_routed = cap.get("min_copper_to_edge_routed_mm")
    lim_vcut = cap.get("min_copper_to_edge_vcut_mm")
    if lim_routed is None and lim_vcut is None:
        ctx.record_unknown(rule, "profile 未公布铜到板边下限（min_copper_to_edge_* 为 null）")
        return []

    # 板边工艺类型未知：取铣边限值；若仅有 V-cut 限值则用 V-cut 限值并留 note。
    if lim_routed is not None:
        limit = lim_routed
        edge_kind = "routed"
    else:
        limit = lim_vcut
        edge_kind = "vcut"
    segs = _outline_segments(ctx)
    if not segs:
        ctx.record_unknown(rule, "未解析到板边轮廓线段（outline 层为空）")
        return []

    findings: List[Dict[str, Any]] = []

    def _check_point(x: float, y: float, layer_name: str, files: List[str]) -> None:
        best = min(distance_point_segment((x, y), s.start, s.end) for s in segs)
        if best < limit - COMPARE_EPS_MM:
            findings.append(_build_finding(
                rule,
                observed=f"铜特征距板边 {best:.3f} mm（{edge_kind}）",
                expected=f"≥ {limit} mm（{ctx.profile_label}）",
                evidence={
                    "files": files,
                    "coordinates_mm": [[round(x, 4), round(y, 4)]],
                    "metric": "copper_to_edge_mm",
                    "value": round(best, 4),
                    "limit": limit,
                },
                suggestion="将靠近板边的铜皮 / 走线 / 焊盘内移至板边安全距离以上。",
                layer=layer_name,
                confidence=0.8,
            ))

    for layer in ctx.package.layers.values():
        for pad in layer.pads:
            _check_point(pad.x, pad.y, layer.name,
                         [f for f in [pad.source_file] if f])
        for track in layer.tracks:
            _check_point(track.start[0], track.start[1], layer.name,
                         [f for f in [track.source_file] if f])
            _check_point(track.end[0], track.end[1], layer.name,
                         [f for f in [track.source_file] if f])
    return findings


# ---------------------------------------------------------------------------
# DFM-04 槽孔几何
# ---------------------------------------------------------------------------


def check_slot_geometry(ctx: Any, rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    """槽宽对照 profile 金属化 / 非金属化槽下限；镀覆属性未知时按保守口径标注。"""
    cap = ctx.capabilities
    lim_plated = cap.get("min_slot_plated_mm")
    lim_npth = cap.get("min_slot_npth_mm")
    if lim_plated is None and lim_npth is None:
        ctx.record_unknown(rule, "profile 未公布槽宽下限（min_slot_*_slot_mm 为 null）")
        return []

    findings: List[Dict[str, Any]] = []
    for slot in ctx.package.slots:
        width = slot.diameter
        length = math.hypot(slot.end[0] - slot.start[0], slot.end[1] - slot.start[1])
        # 镀覆属性在 Slot 模型上未回填：保守地取已公布限值中的较严者比较，
        # 并在 observed 里标注属性未知。
        published = [v for v in (lim_plated, lim_npth) if v is not None]
        limit = min(published)
        if width < limit - COMPARE_EPS_MM:
            findings.append(_build_finding(
                rule,
                observed=f"槽宽 {width:.3f} mm，槽长 {length:.3f} mm（镀覆属性未知，按保守口径）",
                expected=f"≥ {limit} mm（{ctx.profile_label}）",
                evidence={
                    "files": [f for f in [slot.source_file] if f],
                    "coordinates_mm": [
                        [round(slot.start[0], 4), round(slot.start[1], 4)],
                        [round(slot.end[0], 4), round(slot.end[1], 4)],
                    ],
                    "metric": "slot_width_mm",
                    "value": round(width, 4),
                    "limit": limit,
                },
                suggestion="加宽槽孔至板厂最小槽宽以上；确认金属化 / 非金属化属性与对应限值。",
                confidence=0.7,
            ))
    return findings


# ---------------------------------------------------------------------------
# DFM-05 阻焊桥 / 开窗
# ---------------------------------------------------------------------------


def check_solder_mask_bridge(ctx: Any, rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    """阻焊桥宽度：profile 未公布限值则 unknown；本版仅留接口，不做外形布尔。"""
    limit = ctx.capabilities.get("min_solder_mask_bridge_mm")
    if limit is None:
        ctx.record_unknown(rule, "profile 未公布阻焊桥下限（min_solder_mask_bridge_mm 为 null）")
        return []
    # 外形布尔 / 开窗展开属几何成本较高的子集；本版不臆造结论，留待后续。
    ctx.add_note("DFM-05: 阻焊桥几何复核未在本版实现（需阻焊开窗外形展开）。")
    return []


# ---------------------------------------------------------------------------
# DFM-06 via-in-pad
# ---------------------------------------------------------------------------


def check_via_in_pad(ctx: Any, rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    """via 中心落入贴片焊盘且无对应阻焊开窗 -> advisory/important 提示。"""
    findings: List[Dict[str, Any]] = []
    mask_points: List[tuple] = []
    for layer in ctx.mask_layers:
        for pad in layer.pads:
            mask_points.append((pad.x, pad.y))

    for drill in ctx.package.drills:
        pad = None
        for layer in ctx.package.layers.values():
            for candidate in layer.pads:
                ap = candidate.aperture
                if ap.kind not in ("R", "O", "P"):
                    continue
                # 点是否落入贴片焊盘外形。
                try:
                    from kernel.geometry import aperture_polygons
                    polys = aperture_polygons(ap, candidate.x, candidate.y)
                    if any(point_in_polygon((drill.x, drill.y), poly) for poly in polys):
                        pad = candidate
                        break
                except Exception:
                    continue
            if pad is not None:
                break
        if pad is None:
            continue
        has_opening = any(
            math.hypot(mx - drill.x, my - drill.y) <= 0.15 for mx, my in mask_points
        )
        if not has_opening:
            findings.append(_build_finding(
                rule,
                observed="过孔中心落入贴片焊盘外形，且未在阻焊层发现对应开窗",
                expected="via-in-pad 需按板厂工艺填孔 / 盖油，或改为表贴盘外扇出",
                evidence={
                    "files": [f for f in [drill.source_file] if f],
                    "coordinates_mm": [[round(drill.x, 4), round(drill.y, 4)]],
                    "metric": "via_in_pad",
                    "value": None,
                    "limit": None,
                },
                suggestion="确认该过孔是否需树脂塞孔 + 盖油；避免焊料从过孔流失。",
                layer=pad.layer,
                confidence=0.6,
            ))
    return findings


# ---------------------------------------------------------------------------
# 电源 / 时钟 / 保护 / 热 / 可测性：本版可做子集有限
# ---------------------------------------------------------------------------


def _not_implemented(ctx: Any, rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    """占位 handler：对应规则在输入门控通过后仍缺器件角色 / 参数识别能力。"""
    ctx.add_note(f"{rule['id']}: 本版未实现该规则的可判定子集；"
                 "需 BOM / datasheet / 叠层等数据支撑，记为未闭环。")
    return []


# CLK-01：网表 + 坐标在时，仅能按网络分组；晶振 / IC 角色识别依赖 BOM，不猜。
def check_crystal_distance(ctx: Any, rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    ctx.add_note("CLK-01: 缺 BOM / 器件角色信息，无法识别晶振与对应 IC 引脚；"
                 "距离 / 对称性本版未闭环。")
    return []


# ---------------------------------------------------------------------------
# 注册表
# ---------------------------------------------------------------------------

HANDLERS = {
    "annular_ring": check_annular_ring,
    "trace_width_space": check_trace_width_space,
    "copper_to_edge": check_copper_to_edge,
    "slot_geometry": check_slot_geometry,
    "solder_mask_bridge": check_solder_mask_bridge,
    "via_in_pad": check_via_in_pad,
    "ldo_cap_distance": _not_implemented,
    "ldo_thermal": _not_implemented,
    "decoupling_presence": _not_implemented,
    "crystal_distance": check_crystal_distance,
    "crystal_ground_keepout": _not_implemented,
    "esd_protection": _not_implemented,
    "thermal_vias": _not_implemented,
    "fiducial_testpoints": _not_implemented,
}
