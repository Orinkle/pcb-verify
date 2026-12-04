#!/usr/bin/env python3
"""pcb-verify 人类入口薄壳。

- ``verify``：透传参数给 L0 内核（``kernel.cli.run``）完成解析 / 重建 / 判定。
- ``report``：只读已有 ``findings.json`` / ``verdict.json``，汇总成 markdown；
  不做 L1/L2 归因、不修改工程文件。

L0 判定不可被本层推翻（架构铁律三）。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional


def _cmd_verify(rest: List[str]) -> int:
    from kernel.cli import run
    return run(rest)


def _cmd_report(args: argparse.Namespace) -> int:
    out = Path(args.out)
    verdict_path = out / "verdict.json"
    findings_path = out / "findings.json"
    if not verdict_path.exists() or not findings_path.exists():
        print(f"report: 缺少 {verdict_path} 或 {findings_path}，请先运行 verify",
              file=sys.stderr)
        return 3

    verdict = json.loads(verdict_path.read_text(encoding="utf-8"))
    findings = json.loads(findings_path.read_text(encoding="utf-8"))

    lines: List[str] = ["# pcb-verify 报告", ""]
    lines.append(f"- verdict: **{verdict['verdict']}**")
    lines.append(f"- mode: {verdict['mode']}；input_mode: {verdict.get('input_mode', 'n/a')}")
    lines.append(f"- blockers: {verdict['blockers']}；findings 总数: {verdict['findings']['total']}")
    lines.append("")

    lines.append("## 五项检查")
    lines.append("| 检查 | 状态 | 说明 |")
    lines.append("|---|---|---|")
    for check in verdict.get("checks", []):
        lines.append(f"| {check['id']} | {check['status']} | {check.get('detail', '')} |")
    lines.append("")

    lines.append("## 缺陷清单")
    if findings:
        lines.append("| ID | code | 严重度 | 层 | 坐标 |")
        lines.append("|---|---|---|---|---|")
        for f in findings:
            coords = f["evidence"].get("coordinates_mm") or []
            coord_str = " ".join(
                f"({c['x']:.3f},{c['y']:.3f})" for c in coords[:2]
            )
            lines.append(
                f"| {f['finding_id']} | {f['code']} | {f.get('severity', '-')} "
                f"| {f['layer']} | {coord_str} |"
            )
    else:
        lines.append("无缺陷记录。")
    lines.append("")
    lines.append("> 本报告由 L0 确定性内核产出；归因与修法建议属 L1/L2 范围，本层不做推断。")

    report_path = Path(args.report) if args.report else out / "report.md"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"report written: {report_path}")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="pcb_verify")
    sub = ap.add_subparsers(dest="command", required=True)

    v = sub.add_parser("verify", help="运行核验（其余参数透传内核）")
    v.add_argument("rest", nargs=argparse.REMAINDER)

    r = sub.add_parser("report", help="由已有产物汇总 markdown 报告")
    r.add_argument("--out", required=True, help="verify 产物目录")
    r.add_argument("--report", default=None, help="报告输出路径")

    args = ap.parse_args(argv)
    if args.command == "verify":
        return _cmd_verify(args.rest)
    return _cmd_report(args)


if __name__ == "__main__":
    sys.exit(main())
