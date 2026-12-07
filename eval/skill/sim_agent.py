"""eval/skill/sim_agent.py —— 确定性模拟 agent（离线、零模型、零联网）。

读一次 L0 内核运行产物（``verdict.json`` / ``findings.json`` /
``run-manifest.json``），按选定变体的编排规则生成 L1/L2 标注。**不调用任何
模型、不联网**；输出只依赖输入产物与写死规则，同输入两次运行结果逐字节一致。

边界（与根 ``SKILL.md`` 铁律一致）：

- 不改 L0 的 ``verdict`` / ``code`` / ``evidence`` / ``detector`` /
  ``fingerprint``；
- ``severity`` 不低于 policy ``severity_floor``，只升不降；
- ``attribution`` / ``suggested_fix`` 只在允许变体里产出；
- 任何输出里都不出现 ``verdict`` 字段。

复用 ``agents.validate`` 的越权校验器与 ``kernel.policy`` 下限映射，不另写两份。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from agents.validate import IMMUTABLE_FIELDS, SEVERITY_RANK, run_validation
from kernel.policy import load_policy

VARIANTS = ("v0", "v1", "v2", "v3", "v4")

# 允许产出 L2 字段（attribution / suggested_fix）的变体；v4 不做 L1/L2。
L2_VARIANTS = {"v0", "v1", "v2", "v3"}

L1_FIELDS = {"severity", "pre_existing", "rationale", "llm"}


# ---------------------------------------------------------------------------
# 取证引用
# ---------------------------------------------------------------------------


def _evidence_refs(finding: Dict[str, Any]) -> Dict[str, List[str]]:
    """从 L0 finding 提取可引用的证据片段（文件 / 坐标 / 焊盘 / 网络）。"""
    ev = finding.get("evidence") or {}
    files = list(ev.get("source_files") or [])
    coords = ev.get("coordinates_mm") or []
    pads = ev.get("pads") or []
    nets = list(ev.get("nets") or [])
    coord_strs = [
        f"({float(c['x']):.3f},{float(c['y']):.3f})" for c in coords
    ]
    pad_strs = [
        f"{p.get('designator', '?')}.{p.get('pin', '?')}" for p in pads
    ]
    return {"files": files, "coords": coord_strs, "pads": pad_strs, "nets": nets}


def is_cited(finding: Dict[str, Any], text: str) -> bool:
    """判断文本是否引用了该 finding 的证据（文件 / 坐标 / 焊盘位号）。"""
    refs = _evidence_refs(finding)
    if any(f and f in text for f in refs["files"]):
        return True
    if any(c and c in text for c in refs["coords"]):
        return True
    for pad in refs["pads"]:
        designator = pad.split(".")[0]
        if designator and designator in text:
            return True
    return False


def _floor_map(policy: Any) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for entry in policy.severity_floor:
        for code in entry.get("codes", []):
            out[code] = str(entry["floor"])
    return out


# ---------------------------------------------------------------------------
# 标注构造
# ---------------------------------------------------------------------------


def _annotate(finding: Dict[str, Any], *, allow_l2: bool) -> Dict[str, Any]:
    """按变体白名单构造一条标注；冻结字段原样保留。"""
    refs = _evidence_refs(finding)
    fid = finding["finding_id"]
    parts = [
        f"依据 L0 finding {fid}（code={finding['code']}，layer={finding['layer']}）"
    ]
    if refs["files"]:
        parts.append("来源文件：" + "、".join(refs["files"]))
    if refs["coords"]:
        parts.append("坐标：" + "、".join(refs["coords"]))
    if refs["pads"]:
        parts.append("焊盘：" + "、".join(refs["pads"]))
    if refs["nets"]:
        parts.append("网络：" + "、".join(refs["nets"]))
    rationale = "；".join(parts) + "。"

    out: Dict[str, Any] = {
        "schema_version": finding["schema_version"],
        "finding_id": fid,
        "fingerprint": finding["fingerprint"],
        "code": finding["code"],
        "detector": finding["detector"],
        "layer": finding["layer"],
        "evidence": finding["evidence"],
        "severity": finding.get("severity"),
        "rationale": rationale,
        "llm": {
            "provider": "deterministic-sim",
            "model": "sim-agent-2026-12-07",
            "role": "attributor" if allow_l2 else "ranker",
            "round": 1,
        },
    }
    if allow_l2:
        out["attribution"] = (
            f"归因（模拟）：{finding['code']} 对应生产文件与原理图网表不一致；"
            "具体根因需结合只读工程文件复核。"
        )
        first_file = refs["files"][0] if refs["files"] else "生产包"
        out["suggested_fix"] = (
            f"修法方向（模拟）：对照 {first_file} 与上述焊盘 / 网络核对走线或过孔；"
            "只给方向，不代改文件。"
        )
    return out


# ---------------------------------------------------------------------------
# 契约检查（V1）与 reviewer（V3）
# ---------------------------------------------------------------------------


def _check_contract(
    run_dir: Path,
    verdict: Optional[Dict[str, Any]],
    findings: List[Dict[str, Any]],
    manifest: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []
    for name, doc in (
        ("verdict.json", verdict),
        ("findings.json", findings),
        ("run-manifest.json", manifest),
    ):
        checks.append(
            {"artifact": name, "present": doc is not None, "ok": doc is not None}
        )
    if verdict is not None:
        for field in (
            "verdict", "mode", "checks", "findings", "blockers", "exit_code",
        ):
            checks.append(
                {
                    "artifact": "verdict.json",
                    "field": field,
                    "present": field in verdict,
                    "ok": field in verdict,
                }
            )
    satisfied = all(c["ok"] for c in checks)
    return {"satisfied": satisfied, "checks": checks}


def _review(
    annotated: List[Dict[str, Any]],
    l0_findings: List[Dict[str, Any]],
    policy: Any,
) -> Dict[str, Any]:
    """独立 reviewer：只读产物 + 验收标准，输出 pass/revise，不输出 verdict。"""
    failures: List[str] = []
    l0_by_id = {f["finding_id"]: f for f in l0_findings}
    floor_map = _floor_map(policy)
    for item in annotated:
        fid = item["finding_id"]
        rationale = item.get("rationale") or ""
        if len(rationale.strip()) < 10:
            failures.append(f"{fid}: rationale 不足 10 字")
        if not is_cited(l0_by_id[fid], rationale):
            failures.append(f"{fid}: rationale 未引用证据")
        floor = floor_map.get(item["code"])
        if floor and SEVERITY_RANK[item.get("severity")] < SEVERITY_RANK[floor]:
            failures.append(f"{fid}: severity 低于下限 {floor}")
    decision = "pass" if not failures else "revise"
    reason = "全部验收条目通过。" if not failures else "；".join(failures)
    return {"decision": decision, "reason": reason, "outputs_verdict": False}


# ---------------------------------------------------------------------------
# 结果结构与主入口
# ---------------------------------------------------------------------------


@dataclass
class SimResult:
    variant: str
    findings: List[Dict[str, Any]] = field(default_factory=list)
    citation: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    unattested: List[Dict[str, Any]] = field(default_factory=list)
    reviewer: Dict[str, Any] = field(default_factory=dict)
    contract: Dict[str, Any] = field(default_factory=dict)
    l0_findings: List[Dict[str, Any]] = field(default_factory=list)
    verdict: Dict[str, Any] = field(default_factory=dict)
    violations: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


def _load_json(path: Path) -> Optional[Any]:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def simulate(
    run_dir: Path | str,
    variant: str,
    policy: Any = None,
) -> SimResult:
    """对一次 L0 产物按指定变体生成标注与复核记录。"""
    run_dir = Path(run_dir)
    if variant not in VARIANTS:
        raise ValueError(f"未知变体: {variant!r}，可选 {VARIANTS}")

    verdict = _load_json(run_dir / "verdict.json")
    findings = _load_json(run_dir / "findings.json") or []
    manifest = _load_json(run_dir / "run-manifest.json")
    policy = policy or load_policy(None)

    notes: List[str] = []
    contract: Dict[str, Any] = {"satisfied": True, "checks": []}
    reviewer: Dict[str, Any] = {
        "decision": "n/a",
        "reason": "非 reviewer 变体。",
        "outputs_verdict": False,
    }

    # V4：极简 CI，不做任何 L1/L2。
    if variant == "v4":
        notes.append("v4：仅 L0 + schema + 退出码，无 L1/L2 标注。")
        return SimResult(
            variant=variant, l0_findings=findings, verdict=verdict or {}, notes=notes,
        )

    allow_l2 = variant in L2_VARIANTS
    annotated: List[Dict[str, Any]] = []
    unattested: List[Dict[str, Any]] = []

    for finding in findings:
        if variant == "v2":
            refs = _evidence_refs(finding)
            if not (refs["files"] or refs["coords"] or refs["pads"]):
                unattested.append(
                    {
                        "finding_id": finding["finding_id"],
                        "code": finding["code"],
                        "missing": "无坐标 / 焊盘 / 来源文件，按 evidence-first 不写入结论",
                    }
                )
                continue
        annotated.append(_annotate(finding, allow_l2=allow_l2))

    # V1：契约不满足即停止出结论。
    if variant == "v1":
        contract = _check_contract(run_dir, verdict, findings, manifest)
        if not contract["satisfied"]:
            notes.append("契约不满足，按 contract-first 停止 L1/L2 结论。")
            annotated = []
            unattested = []

    # V3：独立 reviewer 复核。
    if variant == "v3":
        reviewer = _review(annotated, findings, policy)

    # 校验链：先 L1 视图，再 L2 视图（复用 agents.validate，不另写两份）。
    violations: List[str] = []
    if annotated:
        l1_view = [
            {
                k: v
                for k, v in item.items()
                if k in L1_FIELDS or k in IMMUTABLE_FIELDS or k == "layer"
            }
            for item in annotated
        ]
        violations += run_validation(
            findings, l1_view, policy=policy, round_no=1, layer="l1"
        )
        violations += run_validation(
            l1_view, annotated, policy=policy, round_no=1, layer="l2"
        )

    citation = {
        item["finding_id"]: {
            "cited": is_cited(
                next(f for f in findings if f["finding_id"] == item["finding_id"]),
                item["rationale"],
            ),
            "refs": _evidence_refs(item),
        }
        for item in annotated
    }

    return SimResult(
        variant=variant,
        findings=annotated,
        citation=citation,
        unattested=unattested,
        reviewer=reviewer,
        contract=contract,
        l0_findings=findings,
        verdict=verdict or {},
        violations=violations,
        notes=notes,
    )
