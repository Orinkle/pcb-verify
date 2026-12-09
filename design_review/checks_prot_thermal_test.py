"""checks_prot_thermal_test.py —— PROT-01、THM-01、TEST-01 的 handler。

本文件由 Protection/Thermal/Test 包独占写入；其它包只读 import。
handler 签名与 `design_review.checks` 一致：``handler(ctx, rule) -> List[dict]``。

边界口径：
- PROT-01：只判「连接器有无并联保护器件且位置是否合理」，不判 ESD 等级；
  器件角色必须由 BOM / 规格书确认，不按位号前缀（D*/U*）硬判型号。
- THM-01：只判非 LDO 功率器件 / 散热焊盘的散热过孔数与铜面积；
  LDO（U* 且网络含 VIN/VOUT）相关一律跳过，归 PWR-02。
  缺功耗 / 热阻 / 叠层时记 unknown，可测的过孔数 / 铜面积只作 evidence。
- TEST-01：只产 advisory，不阻塞；缺 placement/BOM 时降低置信度，
  仍可给「候选数=0」的 advisory finding，并在 evidence 写明判据与漏检风险。

纯标准库；不联网。
"""

from __future__ import annotations

import csv
import io
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from design_review.checks import _build_finding  # noqa: F401  (供实现使用)

# ---------------------------------------------------------------------------
# 常量（布局 / 几何参考口径；profile 未公布对应限值时仅作参考，不回写 profile）
# ---------------------------------------------------------------------------

# 连接器保护器件布局参考距离（mm）：TVS/ESD 应尽量靠近连接器入口。
PROT_REF_DISTANCE_MM = 10.0

# 功率器件散热统计半径（mm）：以器件放置中心为圆心统计过孔 / 铜盘。
THM_SCAN_RADIUS_MM = 3.0
# 功率器件散热参考下限（几何口径，非 profile 限值）。
THM_MIN_VIAS = 1
THM_MIN_COPPER_AREA_MM2 = 6.0

# fiducial 候选：表层独立圆形铜盘直径区间（mm）；周围净空环宽度（mm）。
FID_DIA_MIN_MM = 0.8
FID_DIA_MAX_MM = 3.0
FID_CLEAR_RING_MM = 1.5
# 阻焊开窗与铜盘中心吸附容差（mm）。
MASK_MATCH_TOL_MM = 0.3

_CONNECTOR_RE = re.compile(r"^(J|CN|P)\d+[A-Za-z]*$", re.I)
_PROT_CANDIDATE_RE = re.compile(r"^(D|U)\d+[A-Za-z]*$", re.I)

# BOM 文本中可确认 TVS/ESD 角色的关键词（小写匹配）。
_TVS_ESD_KEYWORDS = (
    "tvs", "esd", "surge", "transient", "diode array",
    "压敏", "防雷", "保护管", "保护二极管", "esd保护", "esd 保护",
)
# BOM 文本中可确认 LDO / 线性稳压器角色的关键词（归 PWR-02）。
_LDO_KEYWORDS = (
    "ldo", "稳压器", "稳压", "1117", "317", "me6211", "ams1117",
    "linear regulator", "vreg",
)
# BOM 文本中可确认非 LDO 功率器件角色的关键词（THM-01 统计对象）。
_POWER_KEYWORDS = (
    "mosfet", "mos 管", "mos管", "三极管", "功率管", "开关管", "driver",
    "驱动器", "整流", "桥堆", "可控硅", "igbt",
)

# 网络名中指示 LDO 输入 / 输出的关键词（与 BOM 关键词互为补充）。
_LDO_NET_RE = re.compile(
    r"(vin|vout|vcc_in|vdd_in|vin\d|vout\d|in_|out_)", re.I)

# 电源 / 地网络不按信号口核对 ESD 保护。
_POWER_NET_RE = re.compile(
    r"^(gnd|vcc|vdd|vs|vbat|vbus|vss|\+?\d+\.?\d*v?)$", re.I)


# ---------------------------------------------------------------------------
# 通用辅助
# ---------------------------------------------------------------------------


def _refdes(ref: str) -> str:
    """从 ``R1.2`` 形式的引脚键提取大写位号。"""
    return (ref or "").split(".")[0].strip().upper()


def _placement_index(placement: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for row in placement:
        rd = str(row.get("refdes") or "").strip().upper()
        if rd:
            out[rd] = row
    return out


def _nets_of_ref(pin_net: Dict[str, str], ref: str) -> Set[str]:
    nets: Set[str] = set()
    for pin, net in pin_net.items():
        if _refdes(pin) == ref:
            nets.add(net)
    return nets


def _load_bom(ctx: Any) -> Dict[str, Dict[str, str]]:
    """扫描包目录 BOM（bom.csv / bom.tsv / BOM.*），解析位号 -> 文本字段。

    解析失败 / 无文件返回空 dict；不猜器件值、不猜角色。
    """
    bom: Dict[str, Dict[str, str]] = {}
    base = Path(getattr(ctx, "package_dir", "") or "")
    if not base.is_dir():
        return bom

    candidates: List[Path] = []
    for folder in (base, *[p for p in base.iterdir() if p.is_dir()]):
        candidates += [
            p for p in folder.iterdir()
            if p.is_file() and p.suffix.lower() in (".csv", ".tsv", ".txt")
            and "bom" in p.name.lower()
        ]

    for path in candidates:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        first_line = text.splitlines()[0] if text.splitlines() else ""
        delim = "\t" if "\t" in first_line else ","
        reader = csv.DictReader(io.StringIO(text), delimiter=delim)
        if not reader.fieldnames:
            continue
        fields = {fn.lower().strip(): fn for fn in reader.fieldnames}

        def col(*names: str) -> Optional[str]:
            for n in names:
                if n in fields:
                    return fields[n]
            return None

        c_ref = col("designator", "refdes", "ref")
        c_comment = col("comment", "part", "description")
        c_value = col("value")
        c_mfr = col("manufacturer part", "mfr part", "mpn", "manufacturer")
        c_fp = col("footprint")
        if not c_ref:
            continue
        for row in reader:
            raw = (row.get(c_ref) or "").strip().strip('"')
            if not raw:
                continue
            for rd in [x.strip().upper() for x in raw.split(",") if x.strip()]:
                bom.setdefault(rd, {})
                for key, colname in (("comment", c_comment), ("value", c_value),
                                     ("mfr", c_mfr), ("footprint", c_fp)):
                    if colname:
                        val = (row.get(colname) or "").strip().strip('"')
                        if val:
                            bom[rd][key] = val
    return bom


def _bom_text(info: Dict[str, str]) -> str:
    return " ".join(
        info.get(k, "") for k in ("comment", "value", "mfr", "footprint")).lower()


def _matches_keywords(text: str, keywords: Tuple[str, ...]) -> bool:
    return any(k in text for k in keywords)


def _pad_area_mm2(pad: Any) -> float:
    """焊盘外形面积近似（mm²）；无法识别形状时返回 0。"""
    ap = pad.aperture
    try:
        if ap.kind == "C" and ap.params:
            r = ap.params[0] / 2.0
            return math.pi * r * r
        if ap.kind in ("R", "O") and len(ap.params) >= 2:
            w, h = ap.params[0], ap.params[1]
            if ap.kind == "R":
                return w * h
            # 腰圆：矩形 + 两端半圆，扣去矩形内重复的半圆部分。
            return w * h - (w - h) ** 2 / 4.0
        if ap.kind == "P" and ap.params:
            r = ap.params[0] / 2.0
            return math.pi * r * r * 0.82
    except Exception:
        return 0.0
    return 0.0


# ---------------------------------------------------------------------------
# PROT-01 外部连接器 ESD/TVS 保护
# ---------------------------------------------------------------------------


def check_esd_protection(ctx: Any, rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    """外部连接器有无并联 TVS/ESD 器件，以及位置是否合理。

    只判「有无保护器件且位置」，不判 ESD 等级是否达标；等级需回规格书。
    """
    findings: List[Dict[str, Any]] = []

    if not ctx.inputs.get("has_netlist"):
        ctx.record_unknown(rule, "缺网表（netlist）：无法枚举连接器引脚网络，未做保护器件核对。")
        return findings
    if not ctx.inputs.get("has_placement"):
        ctx.record_unknown(rule, "缺坐标（placement）：无法定位连接器与候选保护器件位置，未做距离核对。")
        return findings

    _nets, pin_net = ctx.netlist
    place = _placement_index(ctx.placement)

    # 连接器候选：placement 与网表中按位号前缀枚举（前缀仅作候选筛选，不作角色判定）。
    refs = set(place) | {_refdes(p) for p in pin_net}
    connectors = sorted(r for r in refs if _CONNECTOR_RE.match(r))
    if not connectors:
        ctx.add_note("PROT-01: 未识别到外部连接器候选（位号前缀 J*/CN*/P*），无保护核对对象。")
        return findings

    bom = _load_bom(ctx)
    bom_available = bool(bom) or bool(ctx.inputs.get("has_bom"))

    # 候选保护器件：D*/U*；角色必须由 BOM 文本确认，不按位号前缀硬判。
    prot_candidates = sorted(r for r in refs if _PROT_CANDIDATE_RE.match(r))

    if not bom_available:
        ctx.record_unknown(
            rule,
            "缺 BOM：候选器件（D*/U*）角色无法确认（TVS/ESD、普通二极管或 IC 无法区分），"
            "不得按位号前缀硬判；已枚举连接器 " + ", ".join(connectors) +
            " 及其网络，保护器件角色需回 BOM / 规格书确认。",
        )
        return findings

    confirmed_prot: Dict[str, Dict[str, str]] = {}
    for rd in prot_candidates:
        info = bom.get(rd, {})
        if _matches_keywords(_bom_text(info), _TVS_ESD_KEYWORDS):
            confirmed_prot[rd] = info

    # 保护器件 -> 网络（并联到同一信号网）。
    prot_net_to_ref: Dict[str, str] = {}
    for rd in confirmed_prot:
        for net in _nets_of_ref(pin_net, rd):
            prot_net_to_ref.setdefault(net, rd)

    for conn in connectors:
        conn_nets = sorted(_nets_of_ref(pin_net, conn))
        if not conn_nets:
            continue
        conn_pos = place.get(conn)
        for net in conn_nets:
            # 电源 / 地网络不按信号口核对 ESD（口径留痕）。
            if _POWER_NET_RE.match(net):
                continue
            prot_ref = prot_net_to_ref.get(net)
            if prot_ref is None:
                findings.append(_build_finding(
                    rule,
                    observed=f"连接器 {conn} 的信号网络 {net} 未见并联的 TVS/ESD 保护器件",
                    expected="外部信号口应有就近并联的 TVS/ESD 器件（角色经 BOM 确认）",
                    evidence={
                        "connector": conn,
                        "net": net,
                        "protection_candidates": prot_candidates,
                        "protection_confirmed": sorted(confirmed_prot),
                        "metric": "esd_protection",
                        "value": "missing",
                    },
                    suggestion="在该信号入口就近并联 TVS/ESD 器件，地回路短而直；"
                               "ESD 等级需回器件规格书，本规则不判等级。",
                    refdes=conn, net=net,
                    confidence=0.7,
                ))
                continue

            # 距离核对（placement 齐备时）。
            prot_pos = place.get(prot_ref)
            if conn_pos and prot_pos:
                d = math.hypot(float(conn_pos["x_mm"]) - float(prot_pos["x_mm"]),
                               float(conn_pos["y_mm"]) - float(prot_pos["y_mm"]))
                if d > PROT_REF_DISTANCE_MM + 0.01:
                    findings.append(_build_finding(
                        rule,
                        observed=f"保护器件 {prot_ref} 距连接器 {conn} {d:.2f} mm",
                        expected=f"布局参考距离 ≤ {PROT_REF_DISTANCE_MM:.1f} mm（参考口径，非 profile 限值）",
                        evidence={
                            "connector": conn,
                            "protection": prot_ref,
                            "net": net,
                            "coordinates_mm": [
                                [float(conn_pos["x_mm"]), float(conn_pos["y_mm"])],
                                [float(prot_pos["x_mm"]), float(prot_pos["y_mm"])],
                            ],
                            "metric": "protection_distance_mm",
                            "value": round(d, 3),
                            "limit": PROT_REF_DISTANCE_MM,
                        },
                        suggestion="将 TVS/ESD 器件移近连接器入口，缩短保护路径。",
                        refdes=prot_ref, net=net, confidence=0.6,
                    ))
    return findings


# ---------------------------------------------------------------------------
# THM-01 非 LDO 功率器件散热过孔 / 铜面积
# ---------------------------------------------------------------------------


def _is_ldo(rd: str, info: Dict[str, str], pin_net: Dict[str, str]) -> bool:
    """判定 LDO / 线性稳压器相关器件（散热核对归 PWR-02）。"""
    if _matches_keywords(_bom_text(info), _LDO_KEYWORDS):
        return True
    # U* 且网络含 VIN/VOUT 视为 LDO 相关。
    if re.match(r"^U\d+", rd, re.I):
        if any(_LDO_NET_RE.search(n) for n in _nets_of_ref(pin_net, rd)):
            return True
    return False


def check_thermal_vias(ctx: Any, rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    """非 LDO 功率器件 / 散热焊盘的散热过孔数与铜面积。"""
    findings: List[Dict[str, Any]] = []

    if not ctx.inputs.get("has_copper"):
        ctx.record_unknown(rule, "缺铜层 Gerber（gerber_copper）：无法统计散热铜面积与过孔落点。")
        return findings
    if not ctx.inputs.get("has_placement"):
        ctx.record_unknown(rule, "缺坐标（placement）：无法把过孔 / 铜盘归到具体功率器件。")
        return findings

    _nets, pin_net = ctx.netlist
    place = _placement_index(ctx.placement)
    bom = _load_bom(ctx)
    bom_available = bool(bom) or bool(ctx.inputs.get("has_bom"))
    stackup_available = bool(ctx.inputs.get("has_stackup"))

    refs = set(place) | {_refdes(p) for p in pin_net}
    ldo_refs: List[str] = []
    power_refs: List[str] = []

    for rd in sorted(refs):
        info = bom.get(rd, {})
        if _is_ldo(rd, info, pin_net):
            ldo_refs.append(rd)
            continue
        if bom_available and _matches_keywords(_bom_text(info), _POWER_KEYWORDS):
            power_refs.append(rd)

    for rd in ldo_refs:
        ctx.add_note(
            f"THM-01: {rd} 判定为 LDO / 线性稳压器相关，散热核对归 PWR-02，本规则跳过。")

    # 统计每个非 LDO 功率器件的过孔数与铜盘面积（几何口径 evidence）。
    measurements: List[Dict[str, Any]] = []
    drills = list(ctx.package.drills)
    copper_pads = [p for layer in ctx.package.layers.values() for p in layer.pads]

    for rd in power_refs:
        pos = place.get(rd)
        if not pos:
            continue
        cx, cy = float(pos["x_mm"]), float(pos["y_mm"])
        vias = [d for d in drills
                if math.hypot(d.x - cx, d.y - cy) <= THM_SCAN_RADIUS_MM]
        area = 0.0
        near_pads = [p for p in copper_pads
                     if math.hypot(p.x - cx, p.y - cy) <= THM_SCAN_RADIUS_MM]
        for pad in near_pads:
            area += _pad_area_mm2(pad)
        measurements.append({
            "refdes": rd,
            "vias": len(vias),
            "copper_area_mm2": round(area, 3),
            "coordinates_mm": [[round(cx, 4), round(cy, 4)]],
        })

    # 缺功耗 / 热阻 / 叠层：无法判定散热是否充足，测量值只作 evidence。
    if not bom_available or not stackup_available:
        missing: List[str] = []
        if not bom_available:
            missing.append("BOM（器件角色 / 功耗）")
        if not stackup_available:
            missing.append("叠层（stackup / 热阻路径）")
        ctx.record_unknown(
            rule,
            "缺 " + "、".join(missing) + "：无法复核散热是否充足；"
            "已统计的非 LDO 功率器件过孔数 / 铜面积仅作 evidence，"
            "结论需叠层、热阻与器件功耗复核。",
        )
        for m in measurements:
            ctx.add_note(
                f"THM-01: {m['refdes']} 统计半径 {THM_SCAN_RADIUS_MM} mm 内 "
                f"过孔 {m['vias']} 个、铜盘面积 {m['copper_area_mm2']} mm²。")
        return findings

    # 输入齐备：几何口径参考下限核对（参考阈值，非 profile 限值）。
    for m in measurements:
        if m["vias"] < THM_MIN_VIAS or m["copper_area_mm2"] < THM_MIN_COPPER_AREA_MM2:
            findings.append(_build_finding(
                rule,
                observed=(f"{m['refdes']} 散热过孔 {m['vias']} 个、铜盘面积 "
                          f"{m['copper_area_mm2']} mm²（统计半径 {THM_SCAN_RADIUS_MM} mm）"),
                expected=(f"参考口径：过孔 ≥ {THM_MIN_VIAS} 个且铜面积 ≥ "
                          f"{THM_MIN_COPPER_AREA_MM2} mm²；充分性仍需叠层 / 热阻复核"),
                evidence={
                    **m,
                    "metric": "thermal_vias_copper",
                    "via_limit": THM_MIN_VIAS,
                    "copper_area_limit_mm2": THM_MIN_COPPER_AREA_MM2,
                },
                suggestion="在散热焊盘下增加散热过孔阵列并扩展覆铜；"
                           "具体数量 / 面积按器件 datasheet 热阻与叠层设计。",
                refdes=m["refdes"], confidence=0.5,
            ))
    return findings


# ---------------------------------------------------------------------------
# TEST-01 fiducial / 测试点 / 调试接口候选
# ---------------------------------------------------------------------------


def _outer_layer(name: str) -> bool:
    n = name.lower()
    return ("top" in n) or ("bottom" in n) or ("bot" in n)


def check_fiducial_testpoints(ctx: Any, rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    """fiducial / 测试点候选扫描；只产 advisory，不阻塞。"""
    findings: List[Dict[str, Any]] = []

    if not ctx.inputs.get("has_copper"):
        ctx.record_unknown(rule, "缺铜层 Gerber（gerber_copper）：无法扫描焊盘 / fiducial 候选。")
        return findings
    if not ctx.inputs.get("has_mask"):
        ctx.record_unknown(rule, "缺阻焊层 Gerber（gerber_mask）：无法核对开窗，测试点 / fiducial 候选不可信。")
        return findings

    mask_points = [(p.x, p.y) for layer in ctx.mask_layers for p in layer.pads]
    copper_pads = [
        p for layer in ctx.package.layers.values()
        if _outer_layer(layer.name) for p in layer.pads
    ]

    def has_mask_opening(x: float, y: float) -> bool:
        return any(math.hypot(mx - x, my - y) <= MASK_MATCH_TOL_MM
                   for mx, my in mask_points)

    place = _placement_index(ctx.placement)
    placed = set(place)

    fiducials: List[Dict[str, Any]] = []
    testpoints: List[Dict[str, Any]] = []

    for pad in copper_pads:
        if not has_mask_opening(pad.x, pad.y):
            continue
        neighbors = [
            q for q in copper_pads
            if q is not pad and math.hypot(q.x - pad.x, q.y - pad.y) <= FID_CLEAR_RING_MM
        ]
        dia = pad.aperture.diameter if pad.aperture.kind == "C" else None

        # fiducial：圆形盘、直径区间、有开窗、周围净空环内无其它铜盘。
        if dia is not None and FID_DIA_MIN_MM <= dia <= FID_DIA_MAX_MM and not neighbors:
            fiducials.append({
                "refdes": pad.designator,
                "coordinates_mm": [[round(pad.x, 4), round(pad.y, 4)]],
                "diameter_mm": round(dia, 3),
            })
            continue

        # 测试点：独立表层盘；有 placement 时排除已归属器件的焊盘。
        ref = _refdes(pad.designator or "")
        if placed and ref in placed:
            continue
        if len(neighbors) <= 1:
            testpoints.append({
                "refdes": pad.designator,
                "coordinates_mm": [[round(pad.x, 4), round(pad.y, 4)]],
            })

    placement_bom_ok = bool(ctx.inputs.get("has_placement") and ctx.inputs.get("has_bom"))
    confidence = 0.9 if placement_bom_ok else 0.6
    if placement_bom_ok:
        miss_risk = "按表层铜盘 + 阻焊开窗几何扫描；异形 / 工艺边 fiducial 仍可能漏检。"
    else:
        miss_risk = ("缺 placement/BOM：无法按位号 / 器件名确认专用测试点与 fiducial；"
                     "可能漏检异形盘、拼版工艺边 fiducial、丝印标记或未导出的测试层。")

    if not fiducials:
        findings.append(_build_finding(
            rule,
            observed=f"未识别到 fiducial 候选（候选 {len(fiducials)} 个）",
            expected="板边 / 拼版处应有可识别的 fiducial（独立圆形铜盘 + 阻焊开窗 + 周围净空环）",
            evidence={
                "candidate_kind": "fiducial",
                "candidate_count": 0,
                "criteria": "判据：表层独立圆形铜盘直径 0.8–3.0 mm + 阻焊开窗 + 周围 1.5 mm 净空环无其它铜盘",
                "miss_risk": miss_risk,
                "placement_bom_available": placement_bom_ok,
            },
            suggestion="确认拼版 / 板边 fiducial 是否导出；如为人工贴装工艺，按板厂能力补充光学对位标记。",
            confidence=confidence,
        ))
    if not testpoints:
        findings.append(_build_finding(
            rule,
            observed=f"未识别到独立测试点候选（候选 {len(testpoints)} 个）",
            expected="预留可探针访问的测试点（表层开窗焊盘），关键网络应有测试点引出",
            evidence={
                "candidate_kind": "testpoint",
                "candidate_count": 0,
                "criteria": "判据：表层独立铜盘 + 阻焊开窗；有 placement 时排除已归属器件的焊盘",
                "miss_risk": miss_risk,
                "placement_bom_available": placement_bom_ok,
            },
            suggestion="为电源 / 关键信号网络预留测试点；飞针 / 工装探针位号与坐标按装配工艺复核。",
            confidence=confidence,
        ))
    return findings


# ---------------------------------------------------------------------------
# 注册表
# ---------------------------------------------------------------------------

HANDLERS: Dict[str, Any] = {
    "esd_protection": check_esd_protection,
    "thermal_vias": check_thermal_vias,
    "fiducial_testpoints": check_fiducial_testpoints,
}
