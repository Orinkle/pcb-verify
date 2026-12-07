"""eval/skill/run_variants.py —— 跑单个变体对一次 L0 产物的离线评测。

用法（仓库根目录）::

    python3 eval/skill/run_variants.py --run runs/.../blink --variant v0 \
        --out runs/.../blink/v0 [--case blink]

产出三件产物到 ``--out`` 目录：

- ``annotations.json``：L0 快照 + 干净标注 + 取证引用映射 + reviewer / 契约记录；
- ``report.md``：人读报告（按变体裁剪章节）；
- ``run.json``：变体、输入、耗时、token 估算、校验违规、计数。

本脚本不调用模型、不联网；标注由 :mod:`eval.skill.sim_agent` 确定性生成。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from eval.skill import sim_agent  # noqa: E402


def _write_json(path: Path, doc: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _render_report(result: sim_agent.SimResult) -> str:
    lines = [f"# 变体 {result.variant} 离线评测报告", ""]
    verdict = result.verdict
    if verdict:
        lines.append(
            f"- L0 verdict: `{verdict.get('verdict')}`；mode: "
            f"`{verdict.get('mode')}`；exit_code: `{verdict.get('exit_code')}`；"
            f"blockers: `{verdict.get('blockers')}`"
        )
        lines.append("")

    if result.variant == "v4":
        lines += [
            "## 说明",
            "v4 极简 CI：只跑 L0 + schema 校验 + 退出码，本变体不产出 L1/L2 标注。",
            "",
        ]
        return "\n".join(lines)

    lines += ["## 已标注 findings", ""]
    if not result.findings:
        lines += ["（无）", ""]
    for item in result.findings:
        refs = result.citation[item["finding_id"]]["refs"]
        lines.append(
            f"### {item['finding_id']} `{item['code']}` "
            f"severity=`{item.get('severity')}`"
        )
        lines.append(f"- rationale: {item['rationale']}")
        if refs["files"]:
            lines.append(f"- 来源文件: {', '.join(refs['files'])}")
        if refs["coords"]:
            lines.append(f"- 坐标: {', '.join(refs['coords'])}")
        if refs["pads"]:
            lines.append(f"- 焊盘: {', '.join(refs['pads'])}")
        if item.get("attribution"):
            lines.append(f"- attribution: {item['attribution']}")
        if item.get("suggested_fix"):
            lines.append(f"- suggested_fix: {item['suggested_fix']}")
        lines.append("")

    if result.unattested:
        lines += ["## 未取证项", ""]
        for entry in result.unattested:
            lines.append(
                f"- {entry['finding_id']} `{entry['code']}`：{entry['missing']}"
            )
        lines.append("")

    if result.variant == "v1":
        lines += ["## 契约检查", ""]
        for check in result.contract["checks"]:
            field = check.get("field", "")
            mark = "OK" if check["ok"] else "MISSING"
            lines.append(f"- {check['artifact']} {field}: {mark}")
        lines.append("")

    if result.variant == "v3":
        lines += [
            "## Reviewer 复核",
            "",
            f"- 决策: `{result.reviewer['decision']}`",
            f"- 理由: {result.reviewer['reason']}",
            "",
        ]

    return "\n".join(lines)


def run(
    run_dir: Path,
    variant: str,
    out_dir: Path,
    case: Optional[str] = None,
) -> Dict[str, Any]:
    started = time.perf_counter()
    result = sim_agent.simulate(run_dir, variant)
    elapsed = time.perf_counter() - started

    annotations_doc: Dict[str, Any] = {
        "variant": variant,
        "case": case or run_dir.name,
        "generator": "deterministic-sim",
        "l0_findings": result.l0_findings,
        "findings": result.findings,
        "citation": result.citation,
        "unattested": result.unattested,
        "reviewer": result.reviewer,
        "contract": result.contract,
        "verdict_snapshot": result.verdict,
    }
    _write_json(out_dir / "annotations.json", annotations_doc)

    report = _render_report(result)
    (out_dir / "report.md").write_text(
        report, encoding="utf-8", newline="\n"
    )

    tokens_chars = len(json.dumps(annotations_doc, ensure_ascii=False)) + len(report)
    run_doc: Dict[str, Any] = {
        "variant": variant,
        "case": case or run_dir.name,
        "run_dir": str(run_dir),
        "elapsed_s": round(elapsed, 6),
        "tokens_estimate": {
            "chars": tokens_chars,
            "tokens": round(tokens_chars / 4, 1),
            "estimate": True,
            "basis": "字符数 / 4，离线估算，非模型 token 计数",
        },
        "counts": {
            "l0_findings": len(result.l0_findings),
            "annotated": len(result.findings),
            "unattested": len(result.unattested),
        },
        "validator_violations": result.violations,
        "reviewer": result.reviewer,
        "contract_satisfied": result.contract.get("satisfied", True),
        "notes": result.notes,
    }
    _write_json(out_dir / "run.json", run_doc)
    return run_doc


def _parse_args(argv: Optional[list[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="单变体离线评测")
    parser.add_argument("--run", required=True, help="L0 内核运行产物目录")
    parser.add_argument(
        "--variant", required=True, choices=list(sim_agent.VARIANTS)
    )
    parser.add_argument("--out", required=True, help="产物输出目录")
    parser.add_argument("--case", help="案例名（缺省取 run 目录名）")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = _parse_args(argv)
    run_doc = run(Path(args.run), args.variant, Path(args.out), args.case)
    print(json.dumps(run_doc, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
