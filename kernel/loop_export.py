"""kernel/loop_export.py —— 方案 B′：旧词表不动，只读投影到 v2 findings.json 契约。

口径（见 docs/research/wordlist-conflict-verify.md §3.2 与 2026-12-09 契约探针）：

- **opt-in**：默认路径（``emit_v2=False``）原样返回 v1 记录副本，不产出任何 v2 字段；
  只有显式 ``emit_v2=True`` 才投影到 v2 L0 形态。
- v2 L0 主键 ``id``（← v1 ``finding_id``）；严重度承在 ``severity_l0``，取值只落在
  四档枚举 :data:`V2_SEVERITY_LEVELS`（``blocker / major / minor / info``）。
- v2 记录上**不出现** v1 的 ``finding_id`` / ``severity`` / ``pre_existing`` 布尔；
  ``pre_existing`` 以标志位形式进入 ``flags``。
- 本模块是只读投影层，不改旧 schema、不改既有消费点；仓库内其他模块不得导入本模块。
"""

from __future__ import annotations

from typing import Any, Dict, List

#: v2 L0 severity_l0 合法四档枚举（封闭集合，不允许第五档）。
V2_SEVERITY_LEVELS: frozenset[str] = frozenset({"blocker", "major", "minor", "info"})

#: v1 旧枚举 -> v2 四档枚举映射；blocker 保持，important->major，nit->minor，
#: pre_existing->info。未知 v1 取值在投影时回落 ``info``（仍在四档内）。
_SEVERITY_TO_V2: Dict[str, str] = {
    "blocker": "blocker",
    "important": "major",
    "nit": "minor",
    "pre_existing": "info",
}

#: 投影时原样透传的 v1 附加键（不属 L0 契约核心字段，存在才带）。
_PASSTHROUGH = ("attribution", "rationale", "suggested_fix", "llm")


def _flags(finding: Dict[str, Any]) -> List[str]:
    flags: List[str] = []
    if finding.get("pre_existing") is True or finding.get("severity") == "pre_existing":
        flags.append("pre_existing")
    return flags


def _project_v2(finding: Dict[str, Any]) -> Dict[str, Any]:
    """把单条 v1 finding 投影到 v2 L0 形态；不改动入参。"""
    sev = finding.get("severity")
    projected: Dict[str, Any] = {
        "id": finding.get("finding_id"),
        "fingerprint": finding.get("fingerprint"),
        "code": finding.get("code"),
        "detector": finding.get("detector"),
        "layer": finding.get("layer"),
        "evidence": finding.get("evidence"),
        "severity_l0": _SEVERITY_TO_V2.get(sev, "info"),
        "flags": _flags(finding),
    }
    for key in _PASSTHROUGH:
        if key in finding:
            projected[key] = finding[key]
    return projected


def project_finding(finding: Dict[str, Any], *, emit_v2: bool = False) -> Dict[str, Any]:
    """投影单条 finding。

    :param finding: v1 形态 finding 记录（只读，不被修改）。
    :param emit_v2: opt-in 开关；``False``（默认）返回 v1 记录浅拷贝、不带任何 v2 字段；
        ``True`` 投影为 v2 L0 形态。
    """
    if not emit_v2:
        return dict(finding)
    return _project_v2(finding)


def project_findings(findings: List[Dict[str, Any]], *, emit_v2: bool = False) -> List[Dict[str, Any]]:
    """投影整组 findings；默认路径逐条原样返回，不接入内核默认流水线。"""
    return [project_finding(item, emit_v2=emit_v2) for item in findings]
