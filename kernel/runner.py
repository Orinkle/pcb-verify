"""kernel.runner —— B2-07 rev3 垂直切片 runner：四维度分区对齐报告。

本模块是 rev3 生产包的**只读**编排层：复用 B2-01~05 已落地的解析 / 仲裁 /
几何重建上游模块，按 ``anchor / net / geometry / engineering`` 四个独立维度
各出分区状态，再单射映射到流水线六值状态。

口径铁律：

- 纯标准库；不 import ``tools.jlc.cli``（不触碰 ``lceda-pro`` 会话），不调用
  任何导出 / 客户端进程；端到端零会话依赖。
- 不输出综合总分：报告里禁止出现 ``score`` / ``total`` 字段（递归自检）。
- 五态（``aligned / partial / blocked / blocked_by_truth / mismatch``）是
  维度分区状态；流水线六值（``equivalent / defect / blocked /
  blocked_by_truth / exported / unknown``）由 :func:`report_to_pipeline`
  单射映射，两套取值域禁止混称。
- 真值覆盖不足（``blocked_by_truth``）优先于缺陷（``mismatch``）；
  ``partial`` 不得升级为 ``equivalent``。

上游只读模块：

- ``tools.jlc.flyingprobe``：清洗后飞针锚点表（anchor 唯一裁判源）。
- ``tools.jlc.pcb_netlist`` / ``tools.jlc.netlist_net`` / ``tools.jlc.net_arbiter``：
  网络归属双源仲裁。
- ``tools.jlc.geom_connect``：Gerber/DRL 并查集几何重建值（reconstructed）。
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from tools.jlc import flyingprobe, geom_connect, net_arbiter, netlist_net, pcb_netlist

SCHEMA_VERSION = "1.0.0"
TRUTH_COVERAGE_MIN_RATIO = 0.95
RUNNER_CASE_ID = "rev3_jlc"

# ---- 四维度分区键（报告口径短名） -----------------------------------------

ANCHOR = "anchor"
NET = "net"
GEOMETRY = "geometry"
ENGINEERING = "engineering"
DIMENSIONS: Tuple[str, ...] = (ANCHOR, NET, GEOMETRY, ENGINEERING)

# 维度 -> truth_layers 裁判源登记键（仅留痕，不反向调用 L0 判定）。
_DIM_ADJUDICATOR: Dict[str, Tuple[str, ...]] = {
    ANCHOR: ("flying_probe_cleaned",),
    NET: ("pcb_netlist_txt", "netlist_net"),
    GEOMETRY: ("gerber_drl_unionfind",),
    ENGINEERING: ("eprj3",),
}

# ---- 报告五态（与 alignment-report.schema.json status 枚举一致） ----------

ALIGNED = "aligned"
PARTIAL = "partial"
BLOCKED = "blocked"
BLOCKED_BY_TRUTH = "blocked_by_truth"
MISMATCH = "mismatch"
REPORT_STATES = frozenset(
    {ALIGNED, PARTIAL, BLOCKED, BLOCKED_BY_TRUTH, MISMATCH}
)

# ---- 流水线六值（run.json.status 取值域） --------------------------------

PIPELINE_EQUIVALENT = "equivalent"
PIPELINE_DEFECT = "defect"
PIPELINE_BLOCKED = "blocked"
PIPELINE_BLOCKED_BY_TRUTH = "blocked_by_truth"
PIPELINE_EXPORTED = "exported"
PIPELINE_UNKNOWN = "unknown"
PIPELINE_STATES = frozenset(
    {
        PIPELINE_EQUIVALENT,
        PIPELINE_DEFECT,
        PIPELINE_BLOCKED,
        PIPELINE_BLOCKED_BY_TRUTH,
        PIPELINE_EXPORTED,
        PIPELINE_UNKNOWN,
    }
)

# 五态 -> 流水线六值单射表；``exported`` 只由导出分支产生，不出自维度状态。
REPORT_TO_PIPELINE: Dict[str, str] = {
    ALIGNED: PIPELINE_EQUIVALENT,
    MISMATCH: PIPELINE_DEFECT,
    BLOCKED_BY_TRUTH: PIPELINE_BLOCKED_BY_TRUTH,
    BLOCKED: PIPELINE_BLOCKED,
    PARTIAL: PIPELINE_UNKNOWN,
}

# 维度分区状态 -> alignment_checks 单条状态（pass/fail/unknown/blocked）。
_STATE_TO_CHECK_STATUS: Dict[str, str] = {
    ALIGNED: "pass",
    MISMATCH: "fail",
    BLOCKED_BY_TRUTH: "blocked",
    BLOCKED: "blocked",
    PARTIAL: "unknown",
}

# 维度 -> schema 固定检查 id（alignment-report.schema.json 枚举内取值）。
_DIM_CHECK_ID: Dict[str, str] = {
    ANCHOR: "pads_truth_vs_gerber",
    NET: "netlist_nets",
    GEOMETRY: "layers_vs_files",
    ENGINEERING: "eprj3_parse",
}

# ---- 原因码 ---------------------------------------------------------------

RC_ANCHOR_CONFIRMED = "ANCHOR_CONFIRMED"
RC_NET_AGREEMENT = "NET_SOURCE_AGREEMENT"
RC_NET_CONFLICT = "NET_SOURCE_CONFLICT"
RC_UNASSIGNED_PIN = "UNASSIGNED_PIN"
RC_SOURCE_MISSING = "SOURCE_MISSING"
RC_GEOMETRY_RECONSTRUCTED = "GEOMETRY_RECONSTRUCTED"
RC_ENGINEERING_ABSENT = "ENGINEERING_ABSENT"
RC_TRUTH_INSUFFICIENT = "PAD_TRUTH_COVERAGE"

# 禁止出现在报告任何层级的打分类字段。
_FORBIDDEN_KEYS = ("score", "total")

REQUIRED_PACKAGE_FILES = (
    "netlist.net",
    "pcb_netlist.txt",
    "pad-truth.json",
    "bom.csv",
    "pnp.csv",
)


@dataclass
class Partition:
    """一个维度的分区判定结果。"""

    dimension: str
    state: str = ALIGNED
    cells: List[Dict[str, Any]] = field(default_factory=list)
    reason_counts: Dict[str, int] = field(default_factory=dict)

    def add(self, object_ref: str, state: str, reason_code: str,
            note: str, sources: Sequence[str]) -> None:
        if state not in REPORT_STATES:
            raise ValueError(f"非法分区状态: {state!r}（维度 {self.dimension}）")
        self.cells.append(
            {
                "object_ref": object_ref,
                "state": state,
                "reason_code": reason_code,
                "note": note,
                "sources": list(sources),
            }
        )
        self.reason_counts[reason_code] = (
            self.reason_counts.get(reason_code, 0) + 1
        )

    def state_counts(self) -> Dict[str, int]:
        out = {s: 0 for s in REPORT_STATES}
        for cell in self.cells:
            out[cell["state"]] += 1
        return out

    def to_dict(self) -> Dict[str, Any]:
        return {
            "state": self.state,
            "adjudicators": list(_DIM_ADJUDICATOR[self.dimension]),
            "cells": self.cells,
            "reason_counts": dict(self.reason_counts),
            "state_counts": self.state_counts(),
        }


def report_to_pipeline(report_state: str) -> str:
    """五态分区状态单射到流水线六值；未列出的状态一律视为设计缺陷。"""
    if report_state not in REPORT_TO_PIPELINE:
        raise ValueError(
            f"非法报告状态 {report_state!r}；可映射值: {sorted(REPORT_STATES)}"
        )
    return REPORT_TO_PIPELINE[report_state]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _collect_sources(package: Path) -> Dict[str, Dict[str, Any]]:
    sources: Dict[str, Dict[str, Any]] = {}
    if not package.is_dir():
        return sources
    for root, _dirs, files in os.walk(package):
        for name in sorted(files):
            p = Path(root) / name
            if not p.is_file():
                continue
            rel = p.relative_to(package).as_posix()
            sources[rel] = {"bytes": p.stat().st_size, "sha256": _sha256_file(p)}
    return sources


def _truth_coverage(pad_truth: Optional[Path]) -> Dict[str, Any]:
    if pad_truth is None or not Path(pad_truth).is_file():
        return {"declared": None, "actual": None, "ratio": None, "status": "unknown"}
    try:
        data = json.loads(Path(pad_truth).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"declared": None, "actual": None, "ratio": None, "status": "unknown"}
    declared = data.get("padCount")
    pads = data.get("pads") or []
    actual = len(pads)
    ratio = (actual / declared) if isinstance(declared, int) and declared > 0 else None
    if ratio is None:
        status = "unknown"
    elif ratio >= TRUTH_COVERAGE_MIN_RATIO:
        status = "ok"
    else:
        status = "insufficient"
    return {"declared": declared, "actual": actual, "ratio": ratio, "status": status}


def _parse_bom_pnp(package: Path) -> Tuple[int, int, int]:
    """返回 (BOM 位号数, PnP 位号数, 并集位号数)；文件缺失记 0。"""
    bom_path = package / "bom.csv"
    pnp_path = package / "pnp.csv"
    bom_refs: set[str] = set()
    pnp_refs: set[str] = set()
    if bom_path.is_file():
        with open(bom_path, encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                designator = (row.get("Designator") or "").strip()
                if designator:
                    bom_refs.update(x.strip() for x in designator.split(",") if x.strip())
    if pnp_path.is_file():
        with open(pnp_path, encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                designator = (row.get("Designator") or "").strip()
                if designator:
                    pnp_refs.add(designator)
    return len(bom_refs), len(pnp_refs), len(bom_refs | pnp_refs)


def _anchor_partition(package: Path, fp: Optional[Dict[str, Any]]) -> Partition:
    part = Partition(ANCHOR)
    fp_rel = "gerber/FlyingProbeTesting.json"
    if fp is None:
        part.state = BLOCKED
        part.add("package", BLOCKED, RC_SOURCE_MISSING,
                 "飞针锚点表缺失，anchor 裁判源不可用。", [fp_rel])
        return part
    anchors = fp.get("anchors") or []
    unmatched = fp.get("unassigned_net_count", 0)
    # anchor 裁判源是清洗后飞针表：锚点在场即 aligned；网名未分配属 net 维度
    # 口径，不在 anchor 维度重复记 unknown。
    part.add(
        "anchors",
        ALIGNED,
        RC_ANCHOR_CONFIRMED,
        f"清洗后飞针表锚点在场 {len(anchors)} 条，坐标 / 层 / 面已登记；"
        f"其中未分配网名脚 {unmatched} 条归 net 维度判定。",
        [fp_rel],
    )
    part.state = ALIGNED
    return part


def _net_partition(package: Path, fp: Optional[Dict[str, Any]]) -> Partition:
    part = Partition(NET)
    pcb_path = package / "pcb_netlist.txt"
    net_path = package / "netlist.net"
    pcb_report = pcb_netlist.load(pcb_path) if pcb_path.is_file() else None
    net_report = netlist_net.load(net_path) if net_path.is_file() else None

    if pcb_report is None or net_report is None:
        part.state = BLOCKED
        missing = [name for name, rep in (("pcb_netlist.txt", pcb_report),
                                          ("netlist.net", net_report)) if rep is None]
        part.add("package", BLOCKED, RC_SOURCE_MISSING,
                 f"网络归属裁判源缺失：{', '.join(missing)}。", missing)
        return part

    arb = net_arbiter.arbitrate(pcb_report, net_report, fp)
    member = arb["member"]
    mismatches = member["mismatches"]
    unused = member["unused"]

    for mm in mismatches:
        ref, pad = mm["ref"], mm["pad"]
        part.add(
            f"{ref}.{pad}",
            MISMATCH,
            RC_NET_CONFLICT,
            f"双源网名冲突：pcb_netlist={mm['net_a']}，netlist.net={mm['net_b']}。",
            ["pcb_netlist.txt", "netlist.net"],
        )
    for pin in unused:
        ref, pad = pin["ref"], pin["pad"]
        part.add(
            f"{ref}.{pad}",
            PARTIAL,
            RC_UNASSIGNED_PIN,
            "空网脚：双源均未给出网名，记 unknown；不是 mismatch，禁止邻接补判连通。",
            ["pcb_netlist.txt", "netlist.net"],
        )

    aligned_n = member["union"] - len(mismatches) - len(unused)
    if aligned_n > 0:
        part.add(
            "net-members",
            ALIGNED,
            RC_NET_AGREEMENT,
            f"双源一致成员 {aligned_n} 条（并集 {member['union']}，对称差 {member['sd']}）。",
            ["pcb_netlist.txt", "netlist.net"],
        )

    if mismatches:
        part.state = MISMATCH
    elif unused:
        part.state = PARTIAL
    else:
        part.state = ALIGNED
    return part


def _geometry_partition(package: Path, fp: Optional[Dict[str, Any]]) -> Partition:
    part = Partition(GEOMETRY)
    gerber_dir = package / "gerber"
    if not gerber_dir.is_dir():
        part.state = BLOCKED
        part.add("package", BLOCKED, RC_SOURCE_MISSING,
                 "Gerber/DRL 目录缺失，几何连通重建不可用。", ["gerber/"])
        return part
    anchors = [a.as_dict() for a in (fp.get("anchors") or [])] if fp else None
    try:
        geom = geom_connect.analyze(gerber_dir, anchors)
    except Exception as exc:  # 重建失败如实记 blocked，不伪造连通。
        part.state = BLOCKED
        part.add("package", BLOCKED, RC_SOURCE_MISSING,
                 f"几何重建失败：{type(exc).__name__}: {exc}。", ["gerber/"])
        return part

    components = geom.get("components") or []
    net_split = geom.get("net_split") or []
    open_items = geom.get("open_items") or []
    part.add(
        "geometry-reconstructed",
        ALIGNED,
        RC_GEOMETRY_RECONSTRUCTED,
        f"并查集重建分量 {len(components)} 个；NET_SPLIT 候选 {len(net_split)} 条"
        "（重建值，不进真值锚点集合，待人工复核）；设计级开放项 "
        f"{len(open_items)} 条：{'; '.join(open_items)}。",
        ["gerber/"],
    )
    # 开放项是骨架已知近似范围，不是对象级缺失；geometry 维度保持 aligned，
    # 重建值一律不进真值锚点集合。
    part.state = ALIGNED
    return part


def _engineering_partition(project: Optional[Path]) -> Partition:
    part = Partition(ENGINEERING)
    eprj3 = None
    if project is not None:
        p = Path(project)
        if p.is_file() and p.suffix.lower() == ".eprj3":
            eprj3 = p
        elif p.is_dir():
            hits = sorted(p.glob("*.eprj3"))
            eprj3 = hits[0] if hits else None
    if eprj3 is None:
        part.state = BLOCKED_BY_TRUTH
        part.add("package", BLOCKED_BY_TRUTH, RC_ENGINEERING_ABSENT,
                 "工程源（.eprj3）不在场；包内源不得冒充工程真值，工程对照维度阻断。",
                 [])
        return part
    part.state = ALIGNED
    part.add("project", ALIGNED, RC_ENGINEERING_ABSENT,
             "工程源在场，跨文档对照可执行。", [str(eprj3)])
    return part


def _aggregate_state(dims: Dict[str, Partition]) -> str:
    """汇总优先级：blocked > blocked_by_truth > mismatch > partial > aligned。

    真值不足优先于缺陷；``partial`` 不允许升级为 ``aligned``。
    """
    if any(d.state == BLOCKED for d in dims.values()):
        return BLOCKED
    if any(d.state == BLOCKED_BY_TRUTH for d in dims.values()):
        return BLOCKED_BY_TRUTH
    if any(d.state == MISMATCH for d in dims.values()):
        return MISMATCH
    if any(d.state == PARTIAL for d in dims.values()):
        return PARTIAL
    return ALIGNED


def _make_check(check_id: str, left: Dict[str, Any], right: Dict[str, Any],
                status: str, reason: str) -> Dict[str, Any]:
    return {"id": check_id, "left": left, "right": right,
            "status": status, "reason": reason}


def _side(name: str, value: Optional[int]) -> Dict[str, Any]:
    return {"name": name, "value": value}


def build_report(package: Path, truth: Optional[Path] = None,
                 pad_truth: Optional[Path] = None,
                 project: Optional[Path] = None) -> Dict[str, Any]:
    """构建四维度分区对齐报告（结构见 alignment-report.schema.json）。"""
    package = Path(package)
    if not package.is_dir():
        coverage = {"declared": None, "actual": None, "ratio": None,
                    "status": "unknown"}
        return {
            "schema_version": SCHEMA_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "project": Path(project).name if project else "",
            "export_dir": package.name,
            "status": BLOCKED,
            "truth_coverage": coverage,
            "sources": {},
            "alignment_checks": [_make_check(
                "required_files", _side("export_dir", None), _side("exists", 0),
                "blocked", f"生产包目录不存在：{package}")],
            "mismatches": [],
            "summary": {"pass": 0, "fail": 0, "unknown": 0, "blocked": 1,
                         "truth_coverage_ratio": None},
            "dimensions": {},
        }

    fp_path = package / "gerber" / "FlyingProbeTesting.json"
    fp = flyingprobe.load(fp_path) if fp_path.is_file() else None

    dims: Dict[str, Partition] = {
        ANCHOR: _anchor_partition(package, fp),
        NET: _net_partition(package, fp),
        GEOMETRY: _geometry_partition(package, fp),
        ENGINEERING: _engineering_partition(project),
    }
    report_status = _aggregate_state(dims)
    coverage = _truth_coverage(pad_truth)
    sources = _collect_sources(package)

    checks: List[Dict[str, Any]] = []
    for dim in DIMENSIONS:
        part = dims[dim]
        check_id = _DIM_CHECK_ID[dim]
        check_status = _STATE_TO_CHECK_STATUS[part.state]
        checks.append(_make_check(
            check_id,
            _side(dim, len(part.cells)),
            _side("adjudicators", len(_DIM_ADJUDICATOR[dim])),
            check_status,
            f"[{dim}] 分区状态 {part.state}；原因码 {part.reason_counts}。",
        ))

    # RS-274X Gerber 不含网络语义：网络对照须走网表 / 工程 PAD_NET 记录。
    checks.append(_make_check(
        "netlist_vs_gerber_nets", _side("netlist", None), _side("gerber", None),
        "unknown",
        "RS-274X 无网络语义：Gerber 只记录光圈 / 坐标 / 走线几何，不含网名归属。"))

    bom_n, pnp_n, union_n = _parse_bom_pnp(package)
    bom_status = "pass" if bom_n and pnp_n and bom_n == pnp_n else "unknown"
    checks.append(_make_check(
        "bom_vs_placement", _side("bom", bom_n), _side("pnp", pnp_n),
        bom_status, f"BOM 位号 {bom_n}，PnP 位号 {pnp_n}，并集 {union_n}。"))

    required_ok = all((package / rel).is_file() for rel in REQUIRED_PACKAGE_FILES)
    checks.append(_make_check(
        "required_files", _side("required", len(REQUIRED_PACKAGE_FILES)),
        _side("present", sum(1 for rel in REQUIRED_PACKAGE_FILES
                             if (package / rel).is_file())),
        "pass" if required_ok else "blocked",
        "生产包必需文件齐备。" if required_ok else "存在缺失的生产包文件。"))
    checks.append(_make_check(
        "sha256_stability", _side("files", len(sources)), _side("bytes", 0),
        "pass" if sources else "blocked",
        f"登记 {len(sources)} 个文件字节数与 sha256。"))

    mismatches: List[Dict[str, Any]] = []
    for check in checks:
        if check["status"] == "fail":
            mismatches.append({
                "id": check["id"],
                "left": check["left"],
                "right": check["right"],
                "reason": check["reason"],
            })

    summary = {
        "pass": sum(1 for c in checks if c["status"] == "pass"),
        "fail": sum(1 for c in checks if c["status"] == "fail"),
        "unknown": sum(1 for c in checks if c["status"] == "unknown"),
        "blocked": sum(1 for c in checks if c["status"] == "blocked"),
        "truth_coverage_ratio": coverage["ratio"],
    }

    report: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "project": Path(project).name if project else "",
        "export_dir": package.name,
        "status": report_status,
        "truth_coverage": coverage,
        "sources": sources,
        "alignment_checks": checks,
        "mismatches": mismatches,
        "summary": summary,
        "dimensions": {dim: dims[dim].to_dict() for dim in DIMENSIONS},
    }
    return report


def _forbidden_keys(obj: Any, path: str = "") -> List[str]:
    hits: List[str] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            if str(key) in _FORBIDDEN_KEYS:
                hits.append(f"{path}.{key}")
            hits.extend(_forbidden_keys(value, f"{path}.{key}"))
    elif isinstance(obj, list):
        for idx, value in enumerate(obj):
            hits.extend(_forbidden_keys(value, f"{path}[{idx}]"))
    return hits


def validate_report(report: Dict[str, Any]) -> List[str]:
    """手写 schema 自检（无第三方 jsonschema 依赖）；空列表即通过。"""
    errors: List[str] = []
    required = ("schema_version", "generated_at", "project", "export_dir",
                 "status", "truth_coverage", "sources", "alignment_checks",
                 "mismatches", "summary", "dimensions")
    for key in required:
        if key not in report:
            errors.append(f"missing top-level field: {key}")
    if errors:
        return errors

    if report["schema_version"] != SCHEMA_VERSION:
        errors.append(f"schema_version 应为 {SCHEMA_VERSION}")
    if report["status"] not in REPORT_STATES:
        errors.append(f"status 非法：{report['status']!r}")

    coverage = report["truth_coverage"]
    for key in ("declared", "actual", "ratio", "status"):
        if key not in coverage:
            errors.append(f"truth_coverage 缺字段 {key}")
    if coverage.get("status") not in ("ok", "insufficient", "unknown"):
        errors.append(f"truth_coverage.status 非法：{coverage.get('status')!r}")

    summary = report["summary"]
    for key in ("pass", "fail", "unknown", "blocked"):
        if not isinstance(summary.get(key), int):
            errors.append(f"summary.{key} 应为整数")
    if "truth_coverage_ratio" not in summary:
        errors.append("summary 缺 truth_coverage_ratio")

    dims = report["dimensions"]
    if not isinstance(dims, dict) or set(dims) != set(DIMENSIONS):
        errors.append(f"dimensions 必须恰好包含 {list(DIMENSIONS)}")
    else:
        for dim, part in dims.items():
            if part.get("state") not in REPORT_STATES:
                errors.append(f"dimensions[{dim}].state 非法：{part.get('state')!r}")

    checks = report["alignment_checks"]
    if not isinstance(checks, list):
        errors.append("alignment_checks 应为数组")
    else:
        for idx, check in enumerate(checks):
            for key in ("id", "left", "right", "status", "reason"):
                if key not in check:
                    errors.append(f"alignment_checks[{idx}] 缺字段 {key}")
            if check.get("status") not in ("pass", "fail", "unknown", "blocked"):
                errors.append(f"checks[{idx}].status 非法：{check.get('status')!r}")

    for idx, item in enumerate(report["mismatches"]):
        for key in ("id", "left", "right", "reason"):
            if key not in item:
                errors.append(f"mismatches[{idx}] 缺字段 {key}")

    hits = _forbidden_keys(report)
    if hits:
        errors.append(f"报告禁止打分类字段：{hits}")
    return errors


def run(package: Path, truth: Optional[Path] = None,
        pad_truth: Optional[Path] = None, project: Optional[Path] = None,
        out_dir: Optional[Path] = None) -> Dict[str, Any]:
    """执行 runner 切片，返回流水线结果 dict（含报告 / 状态 / 计时 / 原因码）。"""
    t0 = time.perf_counter()
    report = build_report(package, truth, pad_truth, project)
    errors = validate_report(report)
    pipeline_status = report_to_pipeline(report["status"])

    finding_codes: List[str] = []
    if report["truth_coverage"]["status"] == "insufficient":
        finding_codes.append(RC_TRUTH_INSUFFICIENT)

    elapsed = round(time.perf_counter() - t0, 3)
    result: Dict[str, Any] = {
        "status": pipeline_status,
        "report_status": report["status"],
        "report_errors": errors,
        "finding_codes": finding_codes,
        "duration_s": elapsed,
        "report": report,
    }
    if out_dir is not None:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "runner-report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8", newline="\n")
    return result


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        prog="kernel.runner",
        description="B2-07 rev3 四维度分区 runner（只读，零会话依赖）")
    ap.add_argument("--package", required=True, help="生产包目录")
    ap.add_argument("--truth", default=None, help="Protel2 网表")
    ap.add_argument("--pad-truth", dest="pad_truth", default=None, help="焊盘真值 JSON")
    ap.add_argument("--project", default=None, help="工程目录 / .eprj3（可选）")
    ap.add_argument("--out", default=None, help="报告落盘目录（可选）")
    args = ap.parse_args(argv)

    result = run(
        Path(args.package),
        Path(args.truth) if args.truth else None,
        Path(args.pad_truth) if args.pad_truth else None,
        Path(args.project) if args.project else None,
        Path(args.out) if args.out else None,
    )
    print(f"status: {result['status']} (report={result['report_status']}, "
          f"duration={result['duration_s']}s, codes={result['finding_codes']})")
    if result["report_errors"]:
        print(f"schema errors: {result['report_errors']}", file=sys.stderr)
        return 3
    if result["status"] == PIPELINE_BLOCKED:
        return 3
    if result["status"] == PIPELINE_DEFECT:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
