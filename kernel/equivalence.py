"""kernel/equivalence.py —— W3 等价性判定（只吃 :class:`BuildResult` + 真值）。

按 ``policy.equivalence.checks`` 顺序实现五项判定，并给出按 ``code`` 精确的
缺陷记录；不允许用「任一项 FAIL」兜底。

判定口径（与原型 ``compare()`` 对齐，并按 schema 细化）：

- ``MISSING_PAD``：pad-truth 有、生产包容差内没有对应铜焊盘。
- ``MISSING_VIA``：钻孔只对齐单侧闪片（缺另一侧落盘），或两层走线端点
  跨层对齐但该处无钻孔命中。
- ``OPEN_CIRCUIT``：期望单网络被重建拆成 ≥2 组；证据给断裂处两组最近端点。
- ``SHORT_CIRCUIT``：两个期望网络落进同一组；证据给 nets + 焊盘。
- ``PAD_NET_ASSIGNMENT_MISMATCH``：逐焊盘归属与网表不符。
- 计数类：``PAD_COUNT_MISMATCH`` / ``MULTI_PIN_NET_COUNT_MISMATCH`` /
  ``NET_SIZE_DISTRIBUTION_MISMATCH`` / ``AMBIGUOUS_NET_MAPPING``。
- ``DRILL_HIT_UNMATCHED``：钻孔命中处没有任何铜。
- ``NON_ORTHOGONAL_TRACK``：仅 policy 开关开启时检测；圆弧不算斜线。
- ``DANGLING_TRACK``：一端不接焊盘 / 过孔 / 其他走线。

无网络焊盘按 ``policy.equivalence.no_net`` 单列，不计入 pad_count 与逐盘归属。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from kernel import findings, geometry
from kernel.model import BuildResult, Package, PadRef, Track

# 判定码 → 检测器标识。
_DETECTOR = "kernel.equivalence"
_CONN_DETECTOR = "kernel.connectivity"


@dataclass
class Truth:
    """原理图 / 客户端真值。

    - ``nets``: 网络名 -> ``[ref.pin]``。
    - ``pin_net``: ``ref.pin`` -> 网络名。
    - ``pad_truth``: ``ref.pin`` -> ``(net, x_mm, y_mm)``（焊盘级真值）。
    - ``no_net_pins``: 无网络焊盘（机械孔 / 测试点 / 安装孔）。
    - ``has_pad_truth``: 是否带焊盘级坐标真值（Mode A 为 True）。
    - ``pad_truth_declared``: pad-truth 文件声明的焊盘总数（``padCount``）；
      文件未声明时为 None，判定侧按实际条数兜底。
    - ``pad_truth_source``: pad-truth 来源文件名（证据留痕用）。
    """

    nets: Dict[str, List[str]] = field(default_factory=dict)
    pin_net: Dict[str, str] = field(default_factory=dict)
    pad_truth: Dict[str, Tuple[str, float, float]] = field(default_factory=dict)
    no_net_pins: Set[str] = field(default_factory=set)
    has_pad_truth: bool = False
    pad_truth_declared: Optional[int] = None
    pad_truth_source: Optional[str] = None


@dataclass
class EquivalenceResult:
    """判定结果：findings / checks / verdict / 退出码。"""

    findings: List[Dict[str, Any]] = field(default_factory=list)
    checks: List[Dict[str, Any]] = field(default_factory=list)
    verdict: str = "blocked"
    exit_code: int = 3
    blockers: int = 0
    no_net_pads: int = 0
    unsupported: List[str] = field(default_factory=list)
    input_mode: str = "B"
    guardrail: Optional[Dict[str, Any]] = None
    pad_truth_coverage: Optional[Dict[str, Any]] = None


def _floor_for(code: str, severity_floor: List[Dict[str, Any]]) -> str:
    for entry in severity_floor:
        if code in entry.get("codes", []):
            return entry["floor"]
    return "important"


def _locate_pad(refs: Sequence[PadRef], x: float, y: float,
                tol: float) -> Optional[PadRef]:
    best: Optional[PadRef] = None
    best_d = tol
    for ref in refs:
        d = math.hypot(ref.x - x, ref.y - y)
        if d <= best_d:
            best, best_d = ref, d
    return best


def _all_refs(build: BuildResult) -> List[PadRef]:
    refs: List[PadRef] = []
    for group in build.groups:
        refs.extend(group.pads)
    return refs


def _drill_locations(build: BuildResult) -> List[Tuple[float, float, float]]:
    out: List[Tuple[float, float, float]] = []
    for m in getattr(build, "drill_matches", []):
        out.append((m["x"], m["y"], m["diameter"]))
    return out


def _is_via_flash(ref: PadRef, drills: List[Tuple[float, float, float]],
                  tol: float) -> bool:
    for dx, dy, dia in drills:
        if math.hypot(ref.x - dx, ref.y - dy) <= tol + dia / 2.0:
            return True
    return False


def _group_component_size(group_pads: List[PadRef], drills, tol) -> int:
    return sum(1 for r in group_pads if not _is_via_flash(r, drills, tol))


def check(
    build: BuildResult,
    truth: Truth,
    policy_view: Dict[str, Any],
    package: Optional[Package] = None,
) -> EquivalenceResult:
    """执行等价性判定，返回 :class:`EquivalenceResult`。"""
    tol = policy_view.get("tolerance", {})
    snap = tol.get("endpoint_snap", 0.02)
    non_orth_tol = tol.get("non_orthogonal", 0.001)
    severity_floor = policy_view.get("severity_floor", [])
    mode = policy_view.get("mode", "observe")
    checks_order = policy_view.get("checks", [])
    non_orth_enabled = policy_view.get("non_orthogonal_enabled", False)

    result = EquivalenceResult()
    result.input_mode = "A" if truth.has_pad_truth else "B"

    findings_list: List[Dict[str, Any]] = []
    checks: Dict[str, Dict[str, Any]] = {}

    drills = _drill_locations(build)
    all_refs = _all_refs(build)

    copper_count = len(getattr(build, "copper_layers", []))
    rebuilt_pads_total = len(all_refs)
    raw_gerber = (len(getattr(package, "raw_gerber_files", []) or [])
                  if package is not None else 0)
    # 空解析护栏：包里有层文件，却解析出 0 铜层 / 0 焊盘，说明包被误路由或
    # 全是非铜层，重建侧为空。此时计数检查不得给 pass（0==0 不算通过）。
    empty_parse = raw_gerber > 0 and (
        copper_count == 0 or rebuilt_pads_total == 0)
    # 无网表且无 pad-truth：计数类检查没有真值可比，降级 unverified，
    # 不再按 expected 0 / rebuilt N 判 fail 并出计数 mismatch finding。
    no_truth = not truth.nets and not truth.pad_truth

    # ------------------------------------------------------------------
    # 真值焊盘 -> 重建分组映射
    # ------------------------------------------------------------------
    pin_to_group: Dict[str, str] = {}
    pin_to_ref: Dict[str, PadRef] = {}
    group_votes: Dict[str, Dict[str, int]] = {
        g.root: {} for g in build.groups
    }
    group_pins: Dict[str, List[str]] = {g.root: [] for g in build.groups}

    for pin, (net, x, y) in truth.pad_truth.items():
        if pin in truth.no_net_pins:
            continue
        ref = _locate_pad(all_refs, x, y, snap)
        if ref is not None:
            group = next(g for g in build.groups if ref in g.pads)
            pin_to_group[pin] = group.root
            pin_to_ref[pin] = ref
            group_votes[group.root][net] = group_votes[group.root].get(net, 0) + 1
            group_pins[group.root].append(pin)

    def _group_net(root: str) -> Optional[str]:
        votes = group_votes.get(root, {})
        if len(votes) == 1:
            return next(iter(votes))
        return None

    def _src_files(pin: Optional[str] = None) -> List[str]:
        if package and package.source_files:
            return list(package.source_files)
        return ["n/a"]

    def _add_finding(**kwargs: Any) -> None:
        code = kwargs["code"]
        kwargs.setdefault("severity", _floor_for(code, severity_floor))
        findings_list.append(findings.make_finding(**kwargs))

    # ------------------------------------------------------------------
    # 未支持特性（解析层遗留 / 负片 / 宏 primitive 等）
    # ------------------------------------------------------------------
    for marker in getattr(build, "unsupported", []):
        result.unsupported.append(str(marker.get("feature")))
        _add_finding(
            code="POUR_GEOMETRY_UNSUPPORTED",
            detector=_CONN_DETECTOR,
            layer="n/a",
            source_files=[marker.get("file") or "n/a"],
            note=marker.get("message"),
            counts={"feature": marker.get("feature")},
        )

    # 解析层未支持特性 / 解析错误（package 加载期留痕，不中断整板）。
    if package is not None:
        for marker in getattr(package, "parse_unsupported", []):
            feature = str(marker.get("feature"))
            source = marker.get("source")
            # 钻孔侧未支持特性（弧形槽 / 未知钻命令）-> DRILL_FEATURE_UNSUPPORTED；
            # 其余解析特性 -> INTERNAL_ERROR。
            if source == "drill":
                code = "DRILL_FEATURE_UNSUPPORTED"
            else:
                code = "INTERNAL_ERROR"
            result.unsupported.append(feature)
            detail = marker.get("detail")
            note = f"unsupported feature: {feature}"
            if detail:
                note += f" ({detail})"
            coordinates: Optional[List[Dict[str, Any]]] = None
            if marker.get("x") is not None and marker.get("y") is not None:
                coordinates = [{"x": marker["x"], "y": marker["y"],
                                "role": "slot_drill" if feature.startswith("slot-")
                                else "unsupported"}]
            _add_finding(
                code=code,
                detector="kernel.package",
                layer="drill" if marker.get("source") == "drill" else "multi",
                source_files=[marker.get("file") or "n/a"],
                coordinates=coordinates,
                note=note,
                counts={"feature": feature, "line": marker.get("line")},
            )

    # 空解析护栏：重建侧为空，显式阻塞并留痕，不允许计数检查 0==0 判 pass。
    if empty_parse:
        result.guardrail = {
            "reason": "empty_parse",
            "gerber_files": raw_gerber,
            "copper_layers": copper_count,
            "rebuilt_pads": rebuilt_pads_total,
        }
        _add_finding(
            code="INTERNAL_ERROR",
            detector=_DETECTOR,
            layer="multi",
            source_files=_src_files(),
            counts={"gerber_files": raw_gerber,
                    "copper_layers": copper_count,
                    "rebuilt_pads": rebuilt_pads_total},
            note="empty parse guardrail: package yielded 0 copper layer(s) "
                 "and 0 rebuilt pad(s); count checks unverified, verdict blocked",
        )

    # ------------------------------------------------------------------
    # 计数类判定
    # ------------------------------------------------------------------
    truth_pins = [p for p in truth.pin_net if p not in truth.no_net_pins]
    rebuilt_component = [r for r in all_refs if not _is_via_flash(r, drills, snap)]

    # 1) pad 总数
    expected_pads = len(truth_pins)
    rebuilt_pads = len(rebuilt_component)
    pad_count_ok = expected_pads == rebuilt_pads
    if empty_parse:
        pad_status = "unverified"
        pad_detail = ("empty parse: rebuilt side has no copper/pad; "
                      "pad count unverified")
    elif no_truth:
        pad_status = "unverified"
        pad_detail = "no truth to compare"
    elif pad_count_ok:
        pad_status, pad_detail = "pass", "OK"
    else:
        pad_status = "fail"
        pad_detail = f"expected {expected_pads}, rebuilt {rebuilt_pads}"
    checks["pad_count"] = {
        "id": "pad_count",
        "status": pad_status,
        "expected": expected_pads,
        "rebuilt": rebuilt_pads,
        "detail": pad_detail,
        "finding_ids": [],
    }
    if not pad_count_ok and not empty_parse and not no_truth:
        _add_finding(
            code="PAD_COUNT_MISMATCH",
            detector=_DETECTOR,
            layer="multi",
            source_files=_src_files(),
            counts={"expected": expected_pads, "rebuilt": rebuilt_pads},
            note="component pad count differs from netlist/pad-truth",
        )

    # 2) 多 pin 网络数
    truth_multi = [n for n, pins in truth.nets.items() if len(pins) > 1]
    rebuilt_multi = [g for g in build.groups
                     if _group_component_size(g.pads, drills, snap) > 1]
    multi_ok = len(truth_multi) == len(rebuilt_multi)
    if empty_parse:
        multi_status = "unverified"
        multi_detail = ("empty parse: rebuilt side has no copper/pad; "
                        "multi-pin net count unverified")
    elif no_truth:
        multi_status = "unverified"
        multi_detail = "no truth to compare"
    elif multi_ok:
        multi_status, multi_detail = "pass", "OK"
    else:
        multi_status = "fail"
        multi_detail = f"expected {len(truth_multi)}, rebuilt {len(rebuilt_multi)}"
    checks["multi_pin_net_count"] = {
        "id": "multi_pin_net_count",
        "status": multi_status,
        "expected": len(truth_multi),
        "rebuilt": len(rebuilt_multi),
        "detail": multi_detail,
        "finding_ids": [],
    }
    if not multi_ok and not empty_parse and not no_truth:
        _add_finding(
            code="MULTI_PIN_NET_COUNT_MISMATCH",
            detector=_DETECTOR,
            layer="multi",
            source_files=_src_files(),
            counts={"expected": len(truth_multi), "rebuilt": len(rebuilt_multi)},
        )

    # 3) 网络规模分布
    truth_dist = sorted((len(p) for p in truth.nets.values()), reverse=True)
    rebuilt_dist = sorted(
        (_group_component_size(g.pads, drills, snap) for g in build.groups),
        reverse=True,
    )
    dist_ok = truth_dist == rebuilt_dist
    if empty_parse:
        dist_status = "unverified"
        dist_detail = ("empty parse: rebuilt side has no copper/pad; "
                       "net size distribution unverified")
    elif no_truth:
        dist_status = "unverified"
        dist_detail = "no truth to compare"
    elif dist_ok:
        dist_status, dist_detail = "pass", "OK"
    else:
        dist_status = "fail"
        dist_detail = f"expected {truth_dist}, rebuilt {rebuilt_dist}"
    checks["net_size_distribution"] = {
        "id": "net_size_distribution",
        "status": dist_status,
        "expected": truth_dist and len(truth_dist) or None,
        "rebuilt": rebuilt_dist and len(rebuilt_dist) or None,
        "detail": dist_detail,
        "finding_ids": [],
    }
    if not dist_ok and not empty_parse and not no_truth:
        _add_finding(
            code="NET_SIZE_DISTRIBUTION_MISMATCH",
            detector=_DETECTOR,
            layer="multi",
            source_files=_src_files(),
            counts={"expected": truth_dist, "rebuilt": rebuilt_dist},
        )

    # ------------------------------------------------------------------
    # pad-truth 覆盖率：声明全板 / 实际样本条数比对
    # ------------------------------------------------------------------
    actual_pads = len(truth.pad_truth)
    declared = truth.pad_truth_declared
    if declared is None:
        declared = actual_pads
    coverage_ratio = (actual_pads / declared) if declared > 0 else None
    if not truth.has_pad_truth:
        cov_status = "unverified"
        cov_detail = "no pad-truth to compare"
    elif coverage_ratio is None:
        cov_status = "unverified"
        cov_detail = "pad-truth declares 0 pads; coverage unverified"
    elif coverage_ratio >= 0.99:
        cov_status, cov_detail = "pass", f"OK {actual_pads}/{declared}"
    else:
        cov_status = "fail"
        cov_detail = (f"coverage {actual_pads}/{declared} = "
                      f"{coverage_ratio:.4f} < 0.99")
    checks["pad_truth_coverage"] = {
        "id": "pad_truth_coverage",
        "status": cov_status,
        "expected": declared,
        "rebuilt": actual_pads,
        "detail": cov_detail,
        "finding_ids": [],
    }
    result.pad_truth_coverage = {
        "declared": declared,
        "actual": actual_pads,
        "ratio": coverage_ratio,
        "source": truth.pad_truth_source,
    }
    if (truth.has_pad_truth and coverage_ratio is not None
            and coverage_ratio < 0.99):
        cov_src = ([truth.pad_truth_source] if truth.pad_truth_source
                   else _src_files())
        _add_finding(
            code="PAD_TRUTH_COVERAGE",
            detector=_DETECTOR,
            layer="multi",
            source_files=cov_src,
            counts={"declared": declared, "actual": actual_pads,
                    "ratio": round(coverage_ratio, 6)},
            note=(f"pad-truth covers {actual_pads}/{declared} pads "
                  f"(ratio {coverage_ratio:.4f}); Mode A conclusion "
                  "cannot be treated as board-wide coverage"),
        )

    # ------------------------------------------------------------------
    # 映射 / 逐盘归属（Mode B 无焊盘真值时降级 unverified）
    # ------------------------------------------------------------------
    if not truth.has_pad_truth:
        checks["net_name_unique_mapping"] = {
            "id": "net_name_unique_mapping", "status": "unverified",
            "detail": "Mode B: no pad-level truth; group-to-net mapping unverified",
            "finding_ids": [],
        }
        checks["pad_net_assignment"] = {
            "id": "pad_net_assignment", "status": "unverified",
            "detail": "Mode B: per-pad assignment unverified",
            "finding_ids": [],
        }
        # 缺焊盘级真值：分组到网络名的映射不可核验，显式留痕，不假装通过。
        _add_finding(
            code="AMBIGUOUS_NET_MAPPING",
            detector=_DETECTOR,
            layer="multi",
            source_files=_src_files(),
            nets=[],
            note="Mode B: 缺 pad-truth，逐焊盘归属未验证；"
                 "分组到网络名的映射不可核验",
        )
    else:
        # 4) 唯一映射：一组投出 ≥2 个期望网络名 → 歧义 / 短路。
        ambiguous: List[str] = []
        for root, votes in group_votes.items():
            if len(votes) > 1:
                ambiguous.append(root)
        mapping_ok = not ambiguous
        checks["net_name_unique_mapping"] = {
            "id": "net_name_unique_mapping",
            "status": "pass" if mapping_ok else "fail",
            "detail": "OK" if mapping_ok else f"{len(ambiguous)} group(s) map to multiple nets",
            "finding_ids": [],
        }
        for root in ambiguous:
            nets = sorted(group_votes[root].keys())
            pad_entries = [
                {"designator": pin.split(".")[0], "pin": pin.split(".")[1],
                 "net_expected": truth.pin_net.get(pin, ""), "net_rebuilt": None}
                for pin in group_pins[root]
            ]
            coords = [{"x": pin_to_ref[pin].x, "y": pin_to_ref[pin].y, "role": "pad"}
                      for pin in group_pins[root] if pin in pin_to_ref]
            _add_finding(
                code="AMBIGUOUS_NET_MAPPING",
                detector=_DETECTOR,
                layer="multi",
                source_files=_src_files(),
                coordinates=coords,
                pads=pad_entries,
                nets=nets,
            )

        # 5) 逐盘归属 + MISSING_PAD
        mismatch: List[Tuple[str, str, str, Optional[PadRef]]] = []
        missing: List[Tuple[str, str, float, float]] = []
        for pin, (net, x, y) in truth.pad_truth.items():
            if pin in truth.no_net_pins:
                continue
            if pin not in pin_to_group:
                missing.append((pin, net, x, y))
                continue
            rebuilt_net = _group_net(pin_to_group[pin])
            if rebuilt_net is not None and rebuilt_net != net:
                mismatch.append((pin, net, rebuilt_net, pin_to_ref.get(pin)))

        assignment_ok = not mismatch and not missing
        checks["pad_net_assignment"] = {
            "id": "pad_net_assignment",
            "status": "pass" if assignment_ok else "fail",
            "detail": "OK" if assignment_ok else f"{len(mismatch)} mismatch, {len(missing)} missing",
            "finding_ids": [],
        }

        for pin, net, x, y in missing:
            designator, pin_num = pin.split(".")
            _add_finding(
                code="MISSING_PAD",
                detector=_DETECTOR,
                layer="multi",
                source_files=_src_files(),
                coordinates=[{"x": x, "y": y, "role": "pad"}],
                pads=[{"designator": designator, "pin": pin_num,
                       "net_expected": net, "net_rebuilt": None}],
                note="truth pad has no copper pad within tolerance",
            )

        for pin, net, rebuilt_net, ref in mismatch:
            designator, pin_num = pin.split(".")
            coords = [{"x": ref.x, "y": ref.y, "role": "pad"}] if ref else []
            _add_finding(
                code="PAD_NET_ASSIGNMENT_MISMATCH",
                detector=_DETECTOR,
                layer="multi",
                source_files=_src_files(),
                coordinates=coords,
                pads=[{"designator": designator, "pin": pin_num,
                       "net_expected": net, "net_rebuilt": rebuilt_net}],
            )

    # ------------------------------------------------------------------
    # OPEN_CIRCUIT：期望网络被拆成 ≥2 组
    # ------------------------------------------------------------------
    net_groups: Dict[str, Set[str]] = {}
    for pin, root in pin_to_group.items():
        net = truth.pin_net.get(pin)
        if net:
            net_groups.setdefault(net, set()).add(root)
    for net, roots in net_groups.items():
        if len(roots) >= 2:
            root_list = sorted(roots)
            # 找两组之间最近的焊盘坐标作为断裂证据。
            refs_by_root: Dict[str, List[PadRef]] = {}
            for g in build.groups:
                if g.root in roots:
                    refs_by_root[g.root] = g.pads
            nearest: Optional[Tuple[PadRef, PadRef, float]] = None
            for i in range(len(root_list)):
                for j in range(i + 1, len(root_list)):
                    for ra in refs_by_root[root_list[i]]:
                        for rb in refs_by_root[root_list[j]]:
                            d = math.hypot(ra.x - rb.x, ra.y - rb.y)
                            if nearest is None or d < nearest[2]:
                                nearest = (ra, rb, d)
            coords = []
            if nearest:
                coords = [
                    {"x": nearest[0].x, "y": nearest[0].y, "role": "pad"},
                    {"x": nearest[1].x, "y": nearest[1].y, "role": "pad"},
                ]
            pins_in = [p for p, n in truth.pin_net.items() if n == net]
            _add_finding(
                code="OPEN_CIRCUIT",
                detector=_DETECTOR,
                layer="multi",
                source_files=_src_files(),
                coordinates=coords,
                nets=[net],
                pads=[{"designator": p.split(".")[0], "pin": p.split(".")[1],
                       "net_expected": net, "net_rebuilt": None} for p in pins_in],
                note=f"net {net} rebuilt into {len(roots)} groups",
            )

    # SHORT_CIRCUIT：一组投出 ≥2 个期望网络
    for root, votes in group_votes.items():
        if len(votes) > 1:
            nets = sorted(votes.keys())
            coords = [{"x": pin_to_ref[p].x, "y": pin_to_ref[p].y, "role": "pad"}
                      for p in group_pins[root] if p in pin_to_ref]
            pad_entries = [
                {"designator": p.split(".")[0], "pin": p.split(".")[1],
                 "net_expected": truth.pin_net.get(p, ""), "net_rebuilt": None}
                for p in group_pins[root]
            ]
            _add_finding(
                code="SHORT_CIRCUIT",
                detector=_DETECTOR,
                layer="multi",
                source_files=_src_files(),
                coordinates=coords,
                pads=pad_entries,
                nets=nets,
            )

    # ------------------------------------------------------------------
    # 过孔 / 钻孔判定
    # ------------------------------------------------------------------
    copper_layers = getattr(build, "copper_layers", [])
    for m in getattr(build, "drill_matches", []):
        if not m.get("plated", True):
            # NPTH 机械孔设计上无铜：不报未匹配钻孔（数量留痕在 package.metadata）。
            continue
        if m["unmatched"]:
            _add_finding(
                code="DRILL_HIT_UNMATCHED",
                detector=_CONN_DETECTOR,
                layer="drill",
                source_files=_src_files(),
                coordinates=[{"x": m["x"], "y": m["y"], "role": "drill_hit"}],
                note="drill hit has no copper flash on any layer",
            )
        elif len(copper_layers) > 1 and len(m["matched_layers"]) < len(copper_layers):
            _add_finding(
                code="MISSING_VIA",
                detector=_CONN_DETECTOR,
                layer="drill",
                source_files=_src_files(),
                coordinates=[{"x": m["x"], "y": m["y"], "role": "drill_hit"}],
                counts={"matched_layers": m["matched_layers"],
                         "copper_layers": copper_layers},
                note="drill lands on only one side; opposite landing flash missing",
            )

    # 跨层对齐 / 多层闪片缺孔判定（仅在能解释真实断网或确定丢孔时报）。
    ref_meta: List[Tuple[PadRef, str, Optional[str]]] = []
    for g in build.groups:
        net = _group_net(g.root)
        for ref in g.pads:
            ref_meta.append((ref, g.root, net))
    slot_dicts = [
        {"start": s.start, "end": s.end, "diameter": s.diameter}
        for s in getattr(package, "slots", [])
    ]
    _detect_missing_via_refs(
        ref_meta, drills, snap, findings_list, _src_files(), _DETECTOR,
        slots=slot_dicts)

    # ------------------------------------------------------------------
    # 几何异常：非正交走线（开关默认关闭）/ 悬空端点
    # ------------------------------------------------------------------
    if non_orth_enabled and package is not None:
        _detect_non_orthogonal(package, non_orth_tol, findings_list, _src_files())

    for dangling in getattr(build, "dangling", []):
        _add_finding(
            code="DANGLING_TRACK",
            detector=_CONN_DETECTOR,
            layer=dangling["layer"],
            source_files=_src_files(),
            coordinates=[{"x": dangling["x"], "y": dangling["y"],
                          "role": dangling["role"]}],
            note="track endpoint connects to no pad, via or other track",
        )

    # ------------------------------------------------------------------
    # 汇总 verdict / 退出码
    # ------------------------------------------------------------------
    ordered = findings.finalize_findings(findings_list)
    result.findings = ordered
    result.no_net_pads = len(truth.no_net_pins)

    blockers = [f for f in ordered if f.get("severity") == "blocker"]
    result.blockers = len(blockers)

    # checks 按 policy 顺序输出，补齐缺失项。
    ordered_checks: List[Dict[str, Any]] = []
    for cid in checks_order:
        if cid in checks:
            ordered_checks.append(checks[cid])
    for cid, entry in checks.items():
        if cid not in checks_order:
            ordered_checks.append(entry)
    result.checks = ordered_checks

    fail_checks = any(c["status"] == "fail" for c in ordered_checks)

    if result.unsupported:
        result.verdict = "unsupported"
        result.exit_code = 3
    elif result.guardrail is not None:
        # 空解析护栏：重建侧为空，不得给 equivalent / 计数 pass，阻塞退出。
        result.verdict = "blocked"
        result.exit_code = 3
    elif not truth.nets and not truth.pad_truth:
        result.verdict = "blocked"
        result.exit_code = 3
    elif not truth.has_pad_truth:
        # Mode B：缺焊盘级真值，逐盘归属 / 唯一映射不可核验，不得判 equivalent。
        result.verdict = "blocked"
        result.exit_code = 3
    elif result.blockers > 0 or fail_checks:
        result.verdict = "not_equivalent"
        result.exit_code = 2 if mode == "enforce" else 0
    else:
        result.verdict = "equivalent"
        result.exit_code = 0

    # blocked / unsupported 一律 3，覆盖 enforce 退出码。
    if result.verdict in ("blocked", "unsupported"):
        result.exit_code = 3
    return result


def _detect_missing_via_refs(
    ref_meta: List[Tuple[PadRef, str, Optional[str]]],
    drills: List[Tuple[float, float, float]],
    snap: float,
    findings_list: List[Dict[str, Any]],
    src_files: Sequence[str],
    detector: str,
    slots: Sequence[Dict[str, Any]] = (),
) -> None:
    """缺孔判定（精确口径）。

    形态一：两个跨层对齐（容差内）的焊盘 / 闪片，期望网络相同、却落在不同
    重建组——即该网络已被拆开，断点就在这颗缺失的孔上，才报 `MISSING_VIA`。
    网络仍连通（另有路径 / 铺铜连通）的对齐不报，那是正常的多层替代路径。

    形态二：同一坐标在 ≥2 个铜层都有闪片、却无任何钻孔命中，几乎必然是
    导出丢孔，直接报 `MISSING_VIA`。

    同一坐标只报一条，按坐标 + 层对去重。
    """
    reported_pairs: Set[Tuple] = set()
    reported_coords: Set[Tuple[float, float]] = set()

    def _at_drill(x: float, y: float) -> bool:
        if any(math.hypot(x - dx, y - dy) <= snap for dx, dy, _ in drills):
            return True
        # 槽孔（长圆孔）同样算「该处已有孔」：点落在胶囊内即对齐槽体。
        for slot in slots:
            if geometry.point_in_capsule(
                    (x, y), slot["start"], slot["end"],
                    slot["diameter"] / 2.0, snap):
                return True
        return False

    # 形态一：同网跨层、分属不同组。
    for i in range(len(ref_meta)):
        ra, roota, neta = ref_meta[i]
        for j in range(i + 1, len(ref_meta)):
            rb, rootb, netb = ref_meta[j]
            if ra.layer == rb.layer:
                continue
            if math.hypot(ra.x - rb.x, ra.y - rb.y) > snap:
                continue
            if _at_drill(ra.x, ra.y):
                continue
            if not (neta and netb and neta == netb and roota != rootb):
                continue
            key = (round(ra.x, 3), round(ra.y, 3),
                   tuple(sorted((ra.layer, rb.layer))))
            if key in reported_pairs:
                continue
            reported_pairs.add(key)
            reported_coords.add((round(ra.x, 3), round(ra.y, 3)))
            findings_list.append(findings.make_finding(
                code="MISSING_VIA",
                detector=detector,
                layer="multi",
                source_files=list(src_files),
                coordinates=[
                    {"x": ra.x, "y": ra.y, "role": "pad"},
                    {"x": rb.x, "y": rb.y, "role": "pad"},
                ],
                nets=[neta],
                note=("cross-layer aligned pads of the same net sit in different "
                      "rebuilt groups; drill missing at the break point"),
            ))

    # 形态二：多层闪片堆叠但无钻孔命中。
    by_coord: Dict[Tuple[float, float], List[PadRef]] = {}
    for ref, _root, _net in ref_meta:
        by_coord.setdefault((round(ref.x, 3), round(ref.y, 3)), []).append(ref)
    for (x, y), refs in by_coord.items():
        layers = {r.layer for r in refs}
        if len(layers) < 2 or _at_drill(x, y):
            continue
        if (x, y) in reported_coords:
            continue
        reported_coords.add((x, y))
        findings_list.append(findings.make_finding(
            code="MISSING_VIA",
            detector=detector,
            layer="multi",
            source_files=list(src_files),
            coordinates=[{"x": x, "y": y, "role": "pad"}],
            note="copper flash on multiple layers without any drill hit",
        ))


def _detect_non_orthogonal(
    package: Package,
    tol: float,
    findings_list: List[Dict[str, Any]],
    src_files: Sequence[str],
) -> None:
    from kernel import connectivity as conn

    for layer in package.layers.values():
        if not conn.is_copper_layer(layer):
            continue
        for track in layer.tracks:
            if track.is_arc:
                continue  # 圆弧不算斜线
            dx = abs(track.end[0] - track.start[0])
            dy = abs(track.end[1] - track.start[1])
            if dx > tol and dy > tol:
                findings_list.append(findings.make_finding(
                    code="NON_ORTHOGONAL_TRACK",
                    detector="kernel.equivalence",
                    layer=layer.name,
                    source_files=list(src_files),
                    coordinates=[
                        {"x": track.start[0], "y": track.start[1], "role": "track_end"},
                        {"x": track.end[0], "y": track.end[1], "role": "track_end"},
                    ],
                ))
