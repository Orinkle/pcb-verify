"""checks_power_clock.py —— PWR-01/02/03、CLK-01 的 L1 handler（Power/Clock 包独占）。

handler 签名：``handler(ctx, rule) -> List[dict]``。

口径：
- 只消费 ctx 上已有的 netlist（nets, pin_net）、placement（元件中心坐标）与
  package_dir（可选 BOM 文件扫描）；不回写包目录，不联网，不改 profile。
- 器件角色：BOM 可用时按 Comment/Value/Footprint 关键字分类；无 BOM 时只接受
  网表拓扑 / 位号前缀可判定的子集；判不定记 unknown，不按位号猜型号。
- profile（JLC 2026-11）无去耦 / LDO 电容 / 晶振距离等设计侧字段；下列距离上界
  为厂商布局卡建议值折算的工程经验值，evidence 中注明来源，severity 沿用规则
  默认（important），不升 blocker。
- 缺必需输入或角色不可判定时调用 ``ctx.record_unknown(rule, reason)``；板上无
  核对对象（如无晶振候选）时记 note 留痕、规则计 ran；命中客观违规才产出
  finding；未命中静默返回空列表。
"""

from __future__ import annotations

import csv
import math
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from design_review.checks import COMPARE_EPS_MM, _build_finding

# ---------------------------------------------------------------------------
# 经验阈值（profile 未提供对应设计侧字段；来源见 evidence.threshold_source）
# ---------------------------------------------------------------------------

# PWR-01 LDO 输入/输出电容就近上界（mm）：ROHM LDO 布局卡建议旁路电容距 VCC
# 引脚 ≤5 mm、输出电容 ≤20 mm；取较严的 5.0 mm。
LDO_CAP_DISTANCE_LIMIT_MM = 5.0

# PWR-03 本地去耦就近上界（mm）：TI PMIC/LDO 布局卡原则为输入电容靠近 IC 引脚，
# 卡片未给毫米值；取工程经验值 3.0 mm。
DECOUP_DISTANCE_LIMIT_MM = 3.0

# CLK-01 晶振到 IC 距离上界（mm）：TI 晶振布局卡建议走线 ≤200 mil（5.0 mm）。
CRYSTAL_DISTANCE_LIMIT_MM = 5.0

# CLK-01 两腿走线长度差经验容差（mm）：NextPCB/TI 卡要求 XTAL1/XTAL2 短、直、对称。
CRYSTAL_ASYMMETRY_LIMIT_MM = 1.0

_DECOUP_THRESHOLD_SOURCE = (
    "工程经验值，非板厂能力：本地去耦就近上界 3.0 mm；依据 TI PMIC/LDO 布局卡"
    "「输入电容靠近 IC 引脚」原则（kb-ti-ldo-pmic-layout），JLC profile 未提供"
    "去耦距离字段。坐标按元件中心估算，无引脚级坐标。"
)
_LDO_THRESHOLD_SOURCE = (
    "工程经验值，非板厂能力：LDO CIN/COUT 就近上界 5.0 mm；依据 ROHM LDO 布局卡"
    "旁路电容距 VCC 引脚 ≤5 mm 的建议（kb-rohm-ldo-layout），不同 LDO 的稳定性/"
    "ESR 要求须回各自 datasheet。坐标按元件中心估算。"
)
_CRYSTAL_THRESHOLD_SOURCE = (
    "工程经验值，非板厂能力：晶振到 IC 距离上界 5.0 mm、两腿长度差容差 1.0 mm；"
    "依据 TI 晶振布局卡（kb-ti-crystal-layout，≤200 mil）与 NextPCB 晶振布局卡"
    "（kb-nextpcb-crystal-layout，XTAL1/XTAL2 短直对称）。坐标按元件中心估算。"
)

# 网络名 token 分类 ----------------------------------------------------------

_GND_TOKEN_RE = re.compile(
    r"^(GND|AGND|DGND|PGND|VSS|EPAD|EP|GND_EP|GNDA|GNDQ)$", re.I)
_POWER_TOKEN_RE = re.compile(
    r"^(VCC|VDD|VIN|VOUT|AVCC|DVCC|VBUS|VSYS|VBAT|VREG|"
    r"3V3|3\.3V|5V|1V8|1\.8V|2V5|2\.5V|1V2|1\.2V|12V)$", re.I)
_LDO_IN_TOKEN_RE = re.compile(
    r"^(VIN|IN|VCC|VDD|VBUS|VSYS|VBAT|VREG|5V|12V|9V|6V|VIN1|VIN2)$", re.I)
_LDO_OUT_TOKEN_RE = re.compile(
    r"^(VOUT|OUT|VO|3V3|3\.3V|1V8|1\.8V|2V5|2\.5V|1V2|1\.2V|VOUT1)$", re.I)
_CLK_TOKEN_RE = re.compile(
    r"^(OSC|OSCIN|OSCOUT|OSCI|OSCO|XTAL|XTAL1|XTAL2|XIN|XOUT|XI|XO|CLKIN|CLKOUT)$",
    re.I)

_BOM_LDO_RE = re.compile(
    r"LDO|REGULATOR|ME6211|AMS1117|HT73|RT9193|XC6206|LP5907|AP2112|LM1117|78L\d|AP2117",
    re.I)
_BOM_CRYSTAL_RE = re.compile(r"CRYSTAL|OSCILLATOR|XTAL|MHZ|KHZ", re.I)


# ---------------------------------------------------------------------------
# 基础辅助
# ---------------------------------------------------------------------------


def _refdes(pin: str) -> str:
    return pin.split(".")[0]


def _prefix(ref: str) -> str:
    m = re.match(r"^([A-Za-z]+)", ref or "")
    return m.group(1).upper() if m else ""


def _tokens(net: str) -> List[str]:
    return [t for t in re.split(r"[_\-/\. ]+", net or "") if t]


def _is_gnd_net(net: str) -> bool:
    return any(_GND_TOKEN_RE.match(t) for t in _tokens(net))


def _is_power_net(net: str) -> bool:
    return not _is_gnd_net(net) and any(_POWER_TOKEN_RE.match(t) for t in _tokens(net))


def _is_clk_net(net: str) -> bool:
    return any(_CLK_TOKEN_RE.match(t) for t in _tokens(net))


def _placement_map(placement: List[Dict[str, Any]]) -> Dict[str, Tuple[float, float, Any]]:
    out: Dict[str, Tuple[float, float, Any]] = {}
    for row in placement or []:
        ref = (row.get("refdes") or "").strip()
        x = row.get("x_mm")
        y = row.get("y_mm")
        if ref and x is not None and y is not None:
            out[ref] = (float(x), float(y), row.get("layer"))
    return out


def _refs_by_pin(pin_net: Dict[str, str]) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    for pin, net in pin_net.items():
        out.setdefault(_refdes(pin), []).append(net)
    return out


def _dist(a: Tuple[float, float, Any], b: Tuple[float, float, Any]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _load_bom(ctx: Any) -> Dict[str, Dict[str, str]]:
    """扫描 package_dir 下常见 BOM 文件，返回 refdes -> {comment, value, footprint}。

    解析失败 / 无文件时返回空字典；handler 据此区分「有角色信息」与「无角色信息」。
    """
    bom: Dict[str, Dict[str, str]] = {}
    base = getattr(ctx, "package_dir", "") or ""
    if not base or not os.path.isdir(base):
        return bom
    candidates: List[str] = []
    for root, _dirs, files in os.walk(base):
        for name in files:
            low = name.lower()
            if low in ("bom.csv", "bom.tsv") or (low.startswith("bom") and low.endswith(".csv")):
                candidates.append(os.path.join(root, name))
    for path in candidates[:3]:
        try:
            text = open(path, encoding="utf-8", errors="replace").read()
            lines = text.splitlines()
            if not lines:
                continue
            delim = "\t" if "\t" in lines[0] else ","
            reader = csv.DictReader(lines, delimiter=delim)
            cols = {(c or "").lower(): c for c in (reader.fieldnames or [])}

            def col(names: List[str]) -> Optional[str]:
                for n in names:
                    if n in cols:
                        return cols[n]
                return None

            c_ref = col(["designator", "refdes", "ref", "designator"])
            c_comment = col(["comment", "comment/value", "description"])
            c_value = col(["value", "partvalue", "part"])
            c_fp = col(["footprint", "package", "footprint/package"])
            if c_ref is None:
                continue
            for row in reader:
                raw = (row.get(c_ref) or "").strip()
                if not raw:
                    continue
                for ref in [x.strip() for x in raw.replace(";", ",").split(",") if x.strip()]:
                    bom[ref] = {
                        "comment": (row.get(c_comment) or "").strip() if c_comment else "",
                        "value": (row.get(c_value) or "").strip() if c_value else "",
                        "footprint": (row.get(c_fp) or "").strip() if c_fp else "",
                    }
        except Exception:
            continue
    return bom


def _bom_roles(entry: Dict[str, str]) -> set:
    text = " ".join(str(v) for v in entry.values()).upper()
    roles: set = set()
    if _BOM_LDO_RE.search(text):
        roles.add("ldo")
    if _BOM_CRYSTAL_RE.search(text):
        roles.add("crystal")
    return roles


def _is_cap(ref: str, bom: Dict[str, Dict[str, str]]) -> bool:
    if _prefix(ref) == "C":
        return True
    return "cap" in _bom_roles(bom.get(ref, {}))


def _is_ic(ref: str, bom: Dict[str, Dict[str, str]]) -> bool:
    return _prefix(ref) == "U"


def _is_crystal_ref(ref: str, bom: Dict[str, Dict[str, str]]) -> bool:
    if _prefix(ref) in ("Y", "X"):
        return True
    return "crystal" in _bom_roles(bom.get(ref, {}))


def _split_in_out(nets_of: List[str]) -> Tuple[Optional[str], Optional[str]]:
    """从器件所属网络中区分 LDO 输入 / 输出网络；判不定返回 None。"""
    in_net: Optional[str] = None
    out_net: Optional[str] = None
    for net in nets_of:
        if _is_gnd_net(net):
            continue
        if in_net is None and any(_LDO_IN_TOKEN_RE.match(t) for t in _tokens(net)):
            in_net = net
        if out_net is None and any(_LDO_OUT_TOKEN_RE.match(t) for t in _tokens(net)):
            out_net = net
    return in_net, out_net


# ---------------------------------------------------------------------------
# PWR-03 电源引脚缺少就近去耦
# ---------------------------------------------------------------------------


def check_decoupling_presence(ctx: Any, rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    """电源网络上是否有就近去耦电容。

    有 BOM/角色信息时按角色区分；无角色信息时只做网络级粗判：电源网络是否有
    C* 电容、最近电容到 IC 元件中心的距离是否在经验阈值内。
    """
    findings: List[Dict[str, Any]] = []
    if not ctx.inputs.get("has_netlist"):
        ctx.record_unknown(rule, "缺 netlist：无法解析电源网络与器件引脚归属")
        return findings
    if not ctx.inputs.get("has_placement"):
        ctx.record_unknown(rule, "缺 placement：无器件坐标，无法计算去耦距离")
        return findings

    nets, pin_net = ctx.netlist
    plac = _placement_map(ctx.placement)
    bom = _load_bom(ctx)

    for net, pins in sorted(nets.items()):
        if not _is_power_net(net):
            continue
        refs: List[str] = []
        for pin in pins:
            ref = _refdes(pin)
            if ref not in refs:
                refs.append(ref)
        caps = [r for r in refs if _is_cap(r, bom)]
        loads = [r for r in refs if _is_ic(r, bom)]  # 去耦目标按 IC 位号限定
        if not loads:
            continue

        if not caps:
            findings.append(_build_finding(
                rule,
                observed=f"电源网络 {net} 上未并接去耦电容（网络上无 C* 器件）",
                expected="电源网络应就近并接去耦电容，电容靠近 IC 电源引脚",
                evidence={
                    "files": [ctx.package_dir],
                    "net": net,
                    "refs": refs,
                    "loads": loads,
                    "caps": [],
                    "metric": "decoupling_presence",
                    "value": None,
                    "limit": DECOUP_DISTANCE_LIMIT_MM,
                    "threshold_source": _DECOUP_THRESHOLD_SOURCE,
                },
                suggestion="在该电源网络就近补放去耦电容，紧贴相关 IC 电源引脚与地回路。",
                net=net,
                confidence=0.7,
            ))
            continue

        for load in loads:
            if load not in plac:
                continue
            load_xy = plac[load]
            placed_caps = [c for c in caps if c in plac]
            if not placed_caps:
                continue
            near = min(placed_caps, key=lambda c: _dist(plac[c], load_xy))
            d = _dist(plac[near], load_xy)
            if d > DECOUP_DISTANCE_LIMIT_MM - COMPARE_EPS_MM:
                findings.append(_build_finding(
                    rule,
                    observed=f"电源网络 {net}：去耦电容 {near} 距 {load} 约 {d:.2f} mm",
                    expected=f"去耦电容距 IC 电源引脚 ≤ {DECOUP_DISTANCE_LIMIT_MM:.1f} mm"
                             "（工程经验值，非板厂能力）",
                    evidence={
                        "files": [ctx.package_dir],
                        "net": net,
                        "load": load,
                        "caps": caps,
                        "nearest_cap": near,
                        "coordinates_mm": [
                            [round(load_xy[0], 4), round(load_xy[1], 4)],
                            [round(plac[near][0], 4), round(plac[near][1], 4)],
                        ],
                        "metric": "decoupling_distance_mm",
                        "value": round(d, 4),
                        "limit": DECOUP_DISTANCE_LIMIT_MM,
                        "threshold_source": _DECOUP_THRESHOLD_SOURCE,
                    },
                    suggestion="将去耦电容移到对应 IC 电源引脚附近，缩短电源与地回流路径。",
                    refdes=load,
                    net=net,
                    confidence=0.7,
                ))
    return findings


# ---------------------------------------------------------------------------
# PWR-01 LDO CIN/COUT 距离
# ---------------------------------------------------------------------------


def _identify_ldos(
    nets: Dict[str, List[str]],
    pin_net: Dict[str, str],
    bom: Dict[str, Dict[str, str]],
) -> List[Dict[str, str]]:
    """识别 LDO：BOM 关键字优先；无 BOM 时按网表拓扑（地 + 输入/输出双电源网络）。"""
    out: List[Dict[str, str]] = []
    refs = _refs_by_pin(pin_net)

    bom_ldos = [r for r, entry in bom.items() if "ldo" in _bom_roles(entry)]
    for ref in bom_ldos:
        nets_of = refs.get(ref, [])
        in_net, out_net = _split_in_out(nets_of)
        if in_net or out_net:
            out.append({"ref": ref, "in_net": in_net or "", "out_net": out_net or ""})

    if out:
        return out

    for ref, nets_of in refs.items():
        if not _is_ic(ref, bom):
            continue
        if not any(_is_gnd_net(n) for n in nets_of):
            continue
        in_net, out_net = _split_in_out(nets_of)
        if in_net and out_net:
            out.append({"ref": ref, "in_net": in_net, "out_net": out_net})
    return out


def check_ldo_cap_distance(ctx: Any, rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    """LDO 输入 / 输出电容就近检查。

    BOM 缺失时不按位号猜型号；网表拓扑无法识别 LDO 时记 unknown。
    """
    findings: List[Dict[str, Any]] = []
    if not ctx.inputs.get("has_netlist"):
        ctx.record_unknown(rule, "缺 netlist：无法解析 LDO 引脚网络与电容归属")
        return findings
    if not ctx.inputs.get("has_placement"):
        ctx.record_unknown(rule, "缺 placement：无器件坐标，无法计算电容距离")
        return findings

    nets, pin_net = ctx.netlist
    plac = _placement_map(ctx.placement)
    bom = _load_bom(ctx)
    ldos = _identify_ldos(nets, pin_net, bom)

    if not ldos:
        ctx.record_unknown(
            rule,
            "角色不可判定：缺 BOM 且网表拓扑未识别到 LDO（无地 + 输入/输出双电源引脚"
            "模式）；未按位号猜型号。",
        )
        return findings

    for ldo in ldos:
        ref = ldo["ref"]
        ldo_xy = plac.get(ref)
        slots = [
            ("CIN", ldo["in_net"]),
            ("COUT", ldo["out_net"]),
        ]
        for label, net in slots:
            if not net:
                continue
            pins = nets.get(net, [])
            caps = [_refdes(p) for p in pins if _is_cap(_refdes(p), bom)]
            caps = list(dict.fromkeys(caps))
            if not caps:
                findings.append(_build_finding(
                    rule,
                    observed=f"LDO {ref} 在 {net} 网络上缺少{label}电容",
                    expected=f"LDO 输入/输出回路应就近配置 {label} 电容",
                    evidence={
                        "files": [ctx.package_dir],
                        "ldo": ref,
                        "net": net,
                        "slot": label,
                        "caps": [],
                        "metric": "ldo_cap_presence",
                        "value": None,
                        "limit": LDO_CAP_DISTANCE_LIMIT_MM,
                        "threshold_source": _LDO_THRESHOLD_SOURCE,
                    },
                    suggestion=f"在 {net} 网络就近补放 {label} 电容，紧贴 LDO 对应引脚。",
                    refdes=ref,
                    net=net,
                    confidence=0.7,
                ))
                continue

            if ldo_xy is None:
                continue
            placed_caps = [c for c in caps if c in plac]
            if not placed_caps:
                continue
            near = min(placed_caps, key=lambda c: _dist(plac[c], ldo_xy))
            d = _dist(plac[near], ldo_xy)
            if d > LDO_CAP_DISTANCE_LIMIT_MM - COMPARE_EPS_MM:
                findings.append(_build_finding(
                    rule,
                    observed=f"LDO {ref} 的{label}电容 {near} 距 LDO 约 {d:.2f} mm（{net}）",
                    expected=f"{label} 电容距 LDO 引脚 ≤ {LDO_CAP_DISTANCE_LIMIT_MM:.1f} mm"
                             "（工程经验值，非板厂能力）",
                    evidence={
                        "files": [ctx.package_dir],
                        "ldo": ref,
                        "net": net,
                        "slot": label,
                        "caps": caps,
                        "nearest_cap": near,
                        "coordinates_mm": [
                            [round(ldo_xy[0], 4), round(ldo_xy[1], 4)],
                            [round(plac[near][0], 4), round(plac[near][1], 4)],
                        ],
                        "metric": "ldo_cap_distance_mm",
                        "value": round(d, 4),
                        "limit": LDO_CAP_DISTANCE_LIMIT_MM,
                        "threshold_source": _LDO_THRESHOLD_SOURCE,
                    },
                    suggestion=f"将{label}电容移到 LDO 对应引脚附近，缩短高频电流回路。",
                    refdes=ref,
                    net=net,
                    confidence=0.7,
                ))
    return findings


# ---------------------------------------------------------------------------
# PWR-02 LDO 散热铜/过孔
# ---------------------------------------------------------------------------


def check_ldo_thermal(ctx: Any, rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    """LDO 散热：缺功耗 / 热阻 / 叠层参数时记 unknown，不下超限结论。

    profile 无 ldo_max_power / 散热过孔数 / 铜面积限值字段；无 BOM 时器件功耗与
    封装热阻未知。散热过孔数 / 铜面积等可观测量在本版不单独作为超限依据。
    """
    findings: List[Dict[str, Any]] = []
    missing: List[str] = []
    if not ctx.inputs.get("has_bom"):
        missing.append("bom")
    if not ctx.inputs.get("has_stackup"):
        missing.append("stackup")

    cap = ctx.capabilities
    profile_fields_missing = [
        k for k in ("ldo_max_power", "thermal_via", "thermal_pad_copper_mm2")
        if cap.get(k) is None
    ]

    reasons: List[str] = []
    if missing:
        reasons.append(f"缺 {', '.join(missing)}")
    if profile_fields_missing:
        reasons.append("profile 无 " + "/".join(profile_fields_missing) + " 限值字段")
    if reasons:
        ctx.record_unknown(
            rule,
            "；".join(reasons) + "：无器件功耗、热阻、叠层铜厚参数，无法判定散热铜/"
            "过孔是否超限；散热过孔数 / 铜面积可观测量本版不单独下超限结论。",
        )
    else:
        ctx.add_note("PWR-02: 已具备 BOM/叠层/profile 限值，散热判定子集待后续实现。")
    return findings


# ---------------------------------------------------------------------------
# CLK-01 晶振距离与两腿对称性
# ---------------------------------------------------------------------------


def _identify_crystals(
    nets: Dict[str, List[str]],
    pin_net: Dict[str, str],
    bom: Dict[str, Dict[str, str]],
) -> List[Dict[str, Any]]:
    """识别晶振：Y*/X* 位号（或 BOM crystal 角色）挂在两条时钟网络上，对端为 IC。"""
    out: List[Dict[str, Any]] = []
    refs = _refs_by_pin(pin_net)
    for ref, nets_of in refs.items():
        if not _is_crystal_ref(ref, bom):
            continue
        clk_nets = [n for n in nets_of if _is_clk_net(n)]
        if len(clk_nets) < 2:
            continue
        pairs: List[Tuple[str, str]] = []
        for net in clk_nets:
            peers = [_refdes(p) for p in nets.get(net, []) if _refdes(p) != ref]
            ics = [p for p in peers if _is_ic(p, bom)]
            if ics:
                pairs.append((net, ics[0]))
        if len(pairs) >= 2:
            out.append({"ref": ref, "nets": pairs})
    return out


def check_crystal_distance(ctx: Any, rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    """晶振到 IC 距离与 XIN/XOUT 两腿对称性。

    缺 netlist/placement 记 unknown；板上无晶振候选记 note（规则不适用）；
    不判定「必须 PI 滤波」等 advisory 经验项。
    """
    findings: List[Dict[str, Any]] = []
    if not ctx.inputs.get("has_netlist"):
        ctx.record_unknown(rule, "缺 netlist：无法解析晶振网络与对端 IC 引脚")
        return findings
    if not ctx.inputs.get("has_placement"):
        ctx.record_unknown(rule, "缺 placement：无器件坐标，无法计算晶振距离")
        return findings

    nets, pin_net = ctx.netlist
    plac = _placement_map(ctx.placement)
    bom = _load_bom(ctx)
    crystals = _identify_crystals(nets, pin_net, bom)

    if not crystals:
        # 板上无晶振候选（无 Y*/X* 位号且无 OSC/XTAL 双网络）：规则不适用，
        # 记 note 留痕，不计 unknown；不按位号猜器件角色。
        ctx.add_note(
            "CLK-01: 未识别到晶振候选（Y*/X* + XIN/XOUT 双网络 + 对端 IC），"
            "本板无晶振核对对象；角色未确认的器件不猜。")
        return findings

    for cry in crystals:
        ref = cry["ref"]
        cxy = plac.get(ref)
        if cxy is None:
            continue
        segs: List[Tuple[str, str, float]] = []
        for net, ic_ref in cry["nets"]:
            if ic_ref in plac:
                segs.append((net, ic_ref, _dist(cxy, plac[ic_ref])))
        if len(segs) < 1:
            continue

        nearest = min(s[2] for s in segs)
        if nearest > CRYSTAL_DISTANCE_LIMIT_MM - COMPARE_EPS_MM:
            net, ic_ref, d = min(segs, key=lambda s: s[2])
            findings.append(_build_finding(
                rule,
                observed=f"晶振 {ref} 距 IC {ic_ref} 约 {nearest:.2f} mm（{net}）",
                expected=f"晶振到 IC 引脚 ≤ {CRYSTAL_DISTANCE_LIMIT_MM:.1f} mm"
                         "（工程经验值，非板厂能力）",
                evidence={
                    "files": [ctx.package_dir],
                    "crystal": ref,
                    "ic": ic_ref,
                    "nets": [s[0] for s in segs],
                    "coordinates_mm": [
                        [round(cxy[0], 4), round(cxy[1], 4)],
                        [round(plac[ic_ref][0], 4), round(plac[ic_ref][1], 4)],
                    ],
                    "metric": "crystal_distance_mm",
                    "value": round(nearest, 4),
                    "limit": CRYSTAL_DISTANCE_LIMIT_MM,
                    "threshold_source": _CRYSTAL_THRESHOLD_SOURCE,
                },
                suggestion="将晶振（含负载电容）移到对应 IC 时钟引脚附近，缩短时钟走线。",
                refdes=ref,
                net=net,
                confidence=0.7,
            ))

        if len(segs) >= 2:
            asym = abs(segs[0][2] - segs[1][2])
            if asym > CRYSTAL_ASYMMETRY_LIMIT_MM - COMPARE_EPS_MM:
                findings.append(_build_finding(
                    rule,
                    observed=f"晶振 {ref} 两腿走线长度差约 {asym:.2f} mm"
                             f"（{segs[0][0]} {segs[0][2]:.2f} mm / "
                             f"{segs[1][0]} {segs[1][2]:.2f} mm）",
                    expected=f"两腿走线长度差 ≤ {CRYSTAL_ASYMMETRY_LIMIT_MM:.1f} mm"
                             "（工程经验值，非板厂能力）",
                    evidence={
                        "files": [ctx.package_dir],
                        "crystal": ref,
                        "segments": [
                            {"net": s[0], "ic": s[1], "distance_mm": round(s[2], 4)}
                            for s in segs
                        ],
                        "metric": "crystal_asymmetry_mm",
                        "value": round(asym, 4),
                        "limit": CRYSTAL_ASYMMETRY_LIMIT_MM,
                        "threshold_source": _CRYSTAL_THRESHOLD_SOURCE,
                    },
                    suggestion="对称布置晶振两腿走线与负载电容，使两段长度尽量接近。",
                    refdes=ref,
                    confidence=0.6,
                ))
    return findings


# ---------------------------------------------------------------------------
# 注册表（checks.py 占位实现由本字典覆盖）
# ---------------------------------------------------------------------------

HANDLERS: Dict[str, Any] = {
    "ldo_cap_distance": check_ldo_cap_distance,
    "ldo_thermal": check_ldo_thermal,
    "decoupling_presence": check_decoupling_presence,
    "crystal_distance": check_crystal_distance,
}
