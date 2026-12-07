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
from typing import Any, Dict, List, Optional

from kernel.geometry import (
    aperture_max_radius,
    distance_point_segment,
    point_in_polygon,
)

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

# 测量 / 坐标取整容差（mm）：EDA 导出的光圈与坐标存在取整，临界偏差在容差内
# 不判客观违规，避免把好板误升 blocker。容差口径在报告 notes 中留痕。
COMPARE_EPS_MM = 0.01

# 焊盘与钻孔吸附上限（mm）：超过该距离视为未命中同一焊盘。
_PAD_MATCH_TOL_MM = 1.0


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


def check_annular_ring(ctx: Any, rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    """PTH/NPTH 孔环 = (焊盘外径 − 钻孔直径) / 2，对照 profile 下限。"""
    cap = ctx.capabilities
    lim_plated = cap.get("min_annular_ring_mm")
    lim_npth = cap.get("min_npth_ring_mm")
    if lim_plated is None and lim_npth is None:
        ctx.record_unknown(rule, "profile 未公布 PTH/NPTH 孔环下限（min_annular_ring_mm / min_npth_ring_mm 为 null）")
        return []

    findings: List[Dict[str, Any]] = []
    seen = set()
    for drill in ctx.package.drills:
        key = (round(drill.x, 4), round(drill.y, 4),
               round(drill.diameter, 4), drill.plated)
        if key in seen:
            continue
        seen.add(key)

        pad = _nearest_copper_pad(ctx, drill.x, drill.y)
        if pad is None:
            continue
        pad_dia = _pad_effective_diameter(pad)
        if pad_dia is None:
            continue
        ring = (pad_dia - drill.diameter) / 2.0

        limit = lim_npth if not drill.plated else lim_plated
        if limit is None:
            continue
        if ring < limit - COMPARE_EPS_MM:
            findings.append(_build_finding(
                rule,
                observed=f"孔环 {ring:.3f} mm（焊盘 {pad_dia:.3f} mm − 钻孔 {drill.diameter:.3f} mm）",
                expected=f"≥ {limit} mm（{ctx.profile_label}）",
                evidence={
                    "files": [f for f in (drill.source_file, pad.source_file) if f],
                    "coordinates_mm": [[round(drill.x, 4), round(drill.y, 4)]],
                    "metric": "annular_ring_mm",
                    "value": round(ring, 4),
                    "limit": limit,
                },
                suggestion="加大对应焊盘外径或减小钻孔直径，使孔环达到板厂最小要求；"
                           "若为 via-in-pad，按板厂填孔/盖油工艺复核。",
                layer=pad.layer,
                confidence=0.9,
            ))
    return findings


# ---------------------------------------------------------------------------
# DFM-02 线宽 / 线距
# ---------------------------------------------------------------------------


def check_trace_width_space(ctx: Any, rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    """线宽低于 profile 最小值。

    线距（clearance）需做铜外形两两布尔间距，几何成本高；本版不做点列/线段
    启发式估算，避免把共端点相连走线误判为间距违规。线距项记 partial note。
    """
    cap = ctx.capabilities
    min_width = cap.get("min_trace_mm")
    min_space = cap.get("min_space_mm")
    if min_width is None and min_space is None:
        ctx.record_unknown(rule, "profile 未公布线宽/线距下限（min_trace_mm / min_space_mm 为 null）")
        return []

    findings: List[Dict[str, Any]] = []

    if min_width is not None:
        for layer in ctx.package.layers.values():
            for track in layer.tracks:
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

    if min_space is not None:
        ctx.add_note("DFM-02: 线距（clearance）本版未做几何复核（需铜外形间距布尔计算）；"
                     "该子集记 partial，结论不闭环。")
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
