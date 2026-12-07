"""report.py —— review.json / review.md 产物装配与人读渲染。"""

from __future__ import annotations

from typing import Any, Dict, List

_DISCLAIMER = ("本报告是 advisory，不替代 DRC / SI / PI / EMC / 装配评审；"
               "终局投产判断由工程师结合仿真与实测作出。")


def _fmt_subject(subject: Dict[str, Any]) -> str:
    parts: List[str] = []
    if subject.get("refdes"):
        parts.append(str(subject["refdes"]))
    if subject.get("net"):
        parts.append(str(subject["net"]))
    if subject.get("layer"):
        parts.append(str(subject["layer"]))
    xy = subject.get("xy_mm")
    if xy:
        parts.append(f"({xy[0]:.3f}, {xy[1]:.3f})")
    return " ".join(parts) if parts else "—"


def build_markdown(report: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("# L1 设计审查报告（advisory）")
    lines.append("")

    pkg = report["package"]
    prof = report["profile"]
    lines.append(f"- 生产包: `{pkg['dir']}`")
    lines.append(f"- profile: {prof.get('vendor')} {prof.get('version')} "
                 f"(retrieved_at: {prof.get('retrieved_at') or '?'})")
    lines.append(f"- 生成时间: {report['generated_at']}")
    lines.append("")

    cov = report["coverage"]
    lines.append("## 覆盖率")
    lines.append("")
    lines.append("| total | ran | unknown | skipped |")
    lines.append("| --- | ---: | ---: | ---: |")
    lines.append(f"| {cov['total']} | {cov['rules_ran']} | "
                 f"{cov['rules_unknown']} | {cov['rules_skipped']} |")
    lines.append("")

    counts = report["counts"]
    lines.append("## 计数")
    lines.append("")
    lines.append("| blocker | important | advisory | unknown | requires_simulation |")
    lines.append("| ---: | ---: | ---: | ---: | ---: |")
    lines.append(f"| {counts['blocker']} | {counts['important']} | "
                 f"{counts['advisory']} | {counts['unknown']} | "
                 f"{counts['requires_simulation']} |")
    lines.append("")

    findings = report["findings"]
    lines.append("## Findings")
    lines.append("")
    if findings:
        lines.append("| Rule | 级别 | 状态 | Subject | Observed | Expected | 置信度 | 建议 |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for f in findings:
            lines.append(
                "| {rule_id} | {severity} | {status} | {subject} | {observed} | "
                "{expected} | {confidence} | {suggestion} |".format(
                    rule_id=f["rule_id"], severity=f["severity"],
                    status=f["status"], subject=_fmt_subject(f["subject"]),
                    observed=f["observed"].replace("|", "/"),
                    expected=f["expected"].replace("|", "/"),
                    confidence=f["confidence"],
                    suggestion=f["suggestion"].replace("|", "/")))
    else:
        lines.append("（无命中 finding）")
    lines.append("")

    skipped = report["skipped"]
    if skipped:
        lines.append("## 未闭环 / 未知规则")
        lines.append("")
        for s in skipped:
            missing = f"；缺失: {', '.join(s['missing'])}" if s.get("missing") else ""
            lines.append(f"- **{s['rule_id']}** ({s['severity']}): {s['reason']}{missing}")
        lines.append("")

    notes = report.get("notes", [])
    if notes:
        lines.append("## 备注")
        lines.append("")
        for n in notes:
            lines.append(f"- {n}")
        lines.append("")

    lines.append(f"> {_DISCLAIMER}")
    lines.append("")
    return "\n".join(lines)
