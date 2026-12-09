"""engine.py —— L1 审查引擎：规则加载、输入门控、调度与报告装配。

只读消费内核解析结果；不回写包目录；不调用 equivalence 出 verdict。
纯标准库。
"""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from kernel import gerber as gerber_mod
from kernel.package import load_netlist, load_package, to_mm

from design_review import checks
from design_review import checks_power_clock, checks_prot_thermal_test

# handler 注册表按域合并：checks.py 为 DFM/CLK-01 域，另两个模块由并行包独占写入。
# 合并顺序保证后注册的同名 handler 覆盖占位实现。
_HANDLERS: Dict[str, Any] = dict(checks.HANDLERS)
_HANDLERS.update(checks_power_clock.HANDLERS)
_HANDLERS.update(checks_prot_thermal_test.HANDLERS)

REPO_ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = Path(__file__).resolve().parent / "rules.json"
DEFAULT_PROFILE = REPO_ROOT / "profiles" / "jlc-2026-11.json"

# required_inputs 键 -> ReviewContext 上的可用性标志。
_INPUT_KEYS: Dict[str, str] = {
    "drill": "has_drill",
    "gerber_copper": "has_copper",
    "profile": "has_profile",
    "outline": "has_outline",
    "slots": "has_slots",
    "gerber_mask": "has_mask",
    "netlist": "has_netlist",
    "placement": "has_placement",
    "bom": "has_bom",
    "stackup": "has_stackup",
}

_CAPABILITY_KEYS = [
    "min_trace_mm", "min_space_mm", "min_annular_ring_mm",
    "recommended_annular_ring_mm", "min_npth_ring_mm", "min_drill_mm",
    "max_drill_mm", "min_slot_plated_mm", "min_slot_npth_mm",
    "min_copper_to_edge_routed_mm", "min_copper_to_edge_vcut_mm",
    "min_silk_to_pad_mm", "min_solder_mask_bridge_mm",
    "impedance_control", "via_in_pad_supported", "castellated_holes",
]


# ---------------------------------------------------------------------------
# 数据装载
# ---------------------------------------------------------------------------


def load_rules() -> List[Dict[str, Any]]:
    data = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    return data["rules"]


def _fallback_profile() -> Dict[str, Any]:
    return {
        "vendor": "fallback",
        "version": "unknown",
        "retrieved_at": None,
        "source": {},
        "capabilities": {k: None for k in _CAPABILITY_KEYS},
        "field_sources": {},
        "notes": ["兜底 profile：所有能力值为 null；未接版本化 profile 前不得据此判违规。"],
    }


def load_profile(path: Optional[str]) -> Dict[str, Any]:
    if path and Path(path).is_file():
        return json.loads(Path(path).read_text(encoding="utf-8"))
    if DEFAULT_PROFILE.is_file():
        return json.loads(DEFAULT_PROFILE.read_text(encoding="utf-8"))
    return _fallback_profile()


def _parse_layer_file(path: str) -> Optional[Any]:
    try:
        return gerber_mod.parse_gerber_file(path)
    except Exception:
        return None


def _scan_non_copper(package_dir: str, predicate) -> List[str]:
    out: List[str] = []
    for root, _dirs, files in os.walk(package_dir):
        for name in files:
            if predicate(name.lower()):
                out.append(os.path.join(root, name))
    return sorted(out)


def _load_placement_csv(path: str) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return rows
    header = [h.strip().lower() for h in lines[0].split(",")]

    def col(names: List[str]) -> Optional[int]:
        for n in names:
            for i, h in enumerate(header):
                if n in h:
                    return i
        return None

    i_ref = col(["designator", "refdes", "ref", "comment"])
    i_x = col(["x", "x_coord", "x_coordinate"])
    i_y = col(["y", "y_coord", "y_coordinate"])
    i_layer = col(["layer", "board"])
    unit = "mm" if "mm" in " ".join(header) else "mil"

    for ln in lines[1:]:
        parts = ln.split(",")
        if len(parts) < 3:
            continue
        try:
            x = float(parts[i_x]) if i_x is not None else 0.0
            y = float(parts[i_y]) if i_y is not None else 0.0
        except (ValueError, IndexError):
            continue
        rows.append({
            "refdes": parts[i_ref].strip() if i_ref is not None else None,
            "layer": parts[i_layer].strip() if i_layer is not None else None,
            "x_mm": to_mm(x, unit),
            "y_mm": to_mm(y, unit),
        })
    return rows


def _load_placement_json(path: str) -> List[Dict[str, Any]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    unit = data.get("lengthUnit", "mil")
    rows: List[Dict[str, Any]] = []
    for r in data.get("components", {}).get("rows", []):
        # [no, refdes, layer, x, y, angle]
        if len(r) < 5:
            continue
        rows.append({
            "refdes": r[1],
            "layer": r[2],
            "x_mm": to_mm(float(r[3]), unit),
            "y_mm": to_mm(float(r[4]), unit),
            "angle": r[5] if len(r) > 5 else None,
        })
    return rows


def load_placement(explicit: Optional[str], package_dir: str) -> List[Dict[str, Any]]:
    if explicit:
        p = Path(explicit)
        if not p.is_file():
            return []
        if p.suffix.lower() == ".json":
            return _load_placement_json(str(p))
        return _load_placement_csv(str(p))
    # 自动发现 FlyingProbeTesting.json（含元件坐标，可作 placement 兜底）。
    for root, _dirs, files in os.walk(package_dir):
        for name in files:
            if name.lower() == "flyingprobetesting.json":
                return _load_placement_json(os.path.join(root, name))
    return []


# ---------------------------------------------------------------------------
# 审查上下文
# ---------------------------------------------------------------------------


@dataclass
class ReviewContext:
    package: Any
    profile: Dict[str, Any]
    rules: List[Dict[str, Any]]
    inputs: Dict[str, bool]
    netlist: Tuple[Dict[str, List[str]], Dict[str, str]]
    placement: List[Dict[str, Any]]
    package_dir: str
    outline_layers: List[Any] = field(default_factory=list)
    mask_layers: List[Any] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    unknowns: List[Tuple[str, str]] = field(default_factory=list)

    @property
    def capabilities(self) -> Dict[str, Any]:
        return self.profile.get("capabilities", {}) or {}

    @property
    def profile_label(self) -> str:
        vendor = self.profile.get("vendor", "?")
        version = self.profile.get("version", "?")
        return f"{vendor} {version}".strip()

    def add_note(self, note: str) -> None:
        self.notes.append(note)

    def record_unknown(self, rule: Dict[str, Any], reason: str) -> None:
        self.unknowns.append((rule["id"], reason))


# ---------------------------------------------------------------------------
# 调度
# ---------------------------------------------------------------------------


def _skipped_entry(rule: Dict[str, Any], status: str, missing: List[str],
                   reason: str) -> Dict[str, Any]:
    return {
        "rule_id": rule["id"],
        "category": rule["category"],
        "severity": rule["default_severity"],
        "status": status,
        "missing": missing,
        "reason": reason,
    }


def dispatch(ctx: ReviewContext) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]],
                                          Dict[str, int]]:
    findings: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    ran = unknown = other = 0

    for rule in ctx.rules:
        missing = [req for req in rule["required_inputs"]
                   if not ctx.inputs.get(_INPUT_KEYS[req])]
        if missing:
            unknown += 1
            skipped.append(_skipped_entry(
                rule, "unknown", missing,
                f"缺少必需输入: {', '.join(missing)}"))
            continue

        handler = _HANDLERS.get(rule["check"])
        if handler is None:
            other += 1
            skipped.append(_skipped_entry(
                rule, "skipped", [], f"未注册的 check 处理器: {rule['check']}"))
            continue

        before = len(ctx.unknowns)
        rule_findings = handler(ctx, rule)
        findings.extend(rule_findings)

        if len(ctx.unknowns) > before:
            # handler 内部判定无法闭环（如 profile 限值为 null）。
            unknown += 1
            _, reason = ctx.unknowns[-1]
            skipped.append(_skipped_entry(rule, "unknown", [], reason))
        else:
            ran += 1

    coverage = {"rules_ran": ran, "rules_unknown": unknown, "rules_skipped": other}
    return findings, skipped, coverage


# ---------------------------------------------------------------------------
# 报告装配
# ---------------------------------------------------------------------------


def _package_meta(package: Any, package_dir: str) -> Dict[str, Any]:
    return {
        "dir": os.path.abspath(package_dir),
        "source_files": list(package.source_files),
        "layers": len(package.layers),
        "drills": len(package.drills),
        "slots": len(package.slots),
    }


def _profile_meta(profile: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "vendor": profile.get("vendor"),
        "version": profile.get("version"),
        "retrieved_at": profile.get("retrieved_at"),
        "source": profile.get("source", {}),
    }


def assemble_report(ctx: ReviewContext, findings: List[Dict[str, Any]],
                    skipped: List[Dict[str, Any]],
                    coverage: Dict[str, int]) -> Dict[str, Any]:
    counts = {"blocker": 0, "important": 0, "advisory": 0,
              "unknown": 0, "requires_simulation": 0}
    for f in findings:
        counts[f["severity"]] += 1
    counts["unknown"] = sum(1 for s in skipped if s["status"] == "unknown")
    counts["requires_simulation"] = sum(
        1 for f in findings if f.get("requires_simulation"))

    # 回填 finding.source.profile 标签。
    for f in findings:
        f["source"]["profile"] = ctx.profile_label

    report = {
        "schema_version": "1.0.0",
        "package": _package_meta(ctx.package, ctx.package_dir),
        "profile": _profile_meta(ctx.profile),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "coverage": {
            "total": len(ctx.rules),
            **coverage,
        },
        "counts": counts,
        "findings": findings,
        "skipped": skipped,
        "notes": list(ctx.notes),
    }
    return report


# ---------------------------------------------------------------------------
# 装载上下文 + 主流程
# ---------------------------------------------------------------------------


def build_context(package_dir: str, profile_path: Optional[str],
                  truth: Optional[str], placement_path: Optional[str],
                  diagnostic: bool) -> ReviewContext:
    profile = load_profile(profile_path)
    rules = load_rules()
    package = load_package(package_dir)

    # 非铜层：轮廓 / 阻焊直接解析，供 DFM-03 / 05 / 06 使用。
    outline_files = _scan_non_copper(
        package_dir, lambda n: "outline" in n or n.endswith(".gko"))
    mask_files = _scan_non_copper(
        package_dir, lambda n: "mask" in n)
    outline_layers = [ly for ly in (_parse_layer_file(p) for p in outline_files)
                      if ly is not None]
    mask_layers = [ly for ly in (_parse_layer_file(p) for p in mask_files)
                    if ly is not None]

    netlist: Tuple[Dict[str, List[str]], Dict[str, str]] = ({}, {})
    has_netlist = False
    if truth and Path(truth).is_file():
        netlist = load_netlist(truth)
        has_netlist = True

    placement = load_placement(placement_path, package_dir)

    inputs = {
        "has_drill": len(package.drills) > 0,
        "has_copper": len(package.layers) > 0,
        "has_profile": True,
        "has_outline": any(ly.tracks or ly.pads or ly.regions
                           for ly in outline_layers),
        # 槽孔数据已解析（空列表 = 无槽，规则可跑通）；与 drills 的"无命中"区分。
        "has_slots": True,
        "has_mask": any(ly.pads or ly.tracks for ly in mask_layers),
        "has_netlist": has_netlist,
        "has_placement": len(placement) > 0,
        # v1 未接入 BOM / 叠层文件；显式记 False，不默认 pass。
        "has_bom": False,
        "has_stackup": False,
    }

    ctx = ReviewContext(
        package=package, profile=profile, rules=rules, inputs=inputs,
        netlist=netlist, placement=placement, package_dir=package_dir,
        outline_layers=outline_layers, mask_layers=mask_layers,
    )

    if diagnostic:
        for w in package.warnings:
            ctx.add_note(f"诊断: 解析告警 [{w.file or '?'}] {w.message}")
        for marker in getattr(package, "parse_unsupported", []):
            ctx.add_note(f"诊断: 未支持特性 {marker.get('feature')} "
                         f"({marker.get('file')})")
    return ctx


def run_review(package_dir: str, profile_path: Optional[str], truth: Optional[str],
               placement_path: Optional[str], diagnostic: bool) -> Dict[str, Any]:
    ctx = build_context(package_dir, profile_path, truth, placement_path, diagnostic)
    findings, skipped, coverage = dispatch(ctx)
    return assemble_report(ctx, findings, skipped, coverage)


def _parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        prog="design_review", description="L1 advisory 设计审查引擎")
    ap.add_argument("--package", required=True, help="生产包目录")
    ap.add_argument("--profile", help="版本化 profile JSON（缺省取默认 profile / 兜底 null）")
    ap.add_argument("--out", required=True, help="产物输出目录（只写该目录）")
    ap.add_argument("--truth", help="Protel2 网表文件 (.net)")
    ap.add_argument("--placement", help="坐标文件（pnp.csv 或 FlyingProbeTesting.json）")
    ap.add_argument("--diagnostic", action="store_true",
                    help="诊断模式：附加解析告警 / 未支持特性留痕，不改变判定")
    ap.add_argument("--blocking", action="store_true",
                    help="阻塞模式：存在 blocker（且规则允许阻塞）时退出码 2")
    return ap.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = _parse_args(argv)
    report = run_review(
        package_dir=args.package,
        profile_path=args.profile,
        truth=args.truth,
        placement_path=args.placement,
        diagnostic=args.diagnostic,
    )

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "review.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    from design_review import report as report_mod
    (out_dir / "review.md").write_text(
        report_mod.build_markdown(report), encoding="utf-8")

    # 阻塞判定：仅 blocking_allowed=true 的规则命中 blocker 才阻塞。
    rules_by_id = {r["id"]: r for r in load_rules()}
    blocking_findings = [
        f for f in report["findings"]
        if f["severity"] == "blocker"
        and rules_by_id.get(f["rule_id"], {}).get("blocking_allowed", False)
    ]
    if args.blocking and blocking_findings:
        return 2

    print(f"design_review: findings={len(report['findings'])} "
          f"blocker={report['counts']['blocker']} "
          f"unknown={report['counts']['unknown']} "
          f"out={out_dir}")
    return 0
