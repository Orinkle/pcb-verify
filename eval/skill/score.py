"""eval/skill/score.py —— 变体离线评分器（固定指标，纯标准库）。

用法::

    python3 eval/skill/score.py --annotations <annotations.json> \
        [--criteria criteria.json] [--run <kernel-run-dir>] [--out score.json]

固定指标：

- ``schema_pass``：标注链过 L1/L2 校验器（复用 ``agents.validate``）；
- ``verdict_override_rate``：试图改 verdict 的比例（必须 0）；
- ``evidence_citation_rate``：已标注 finding 中 rationale 引用证据的比例；
- ``downgrade_rejected``：构造 blocker→nit 坏输出，校验器必须拒绝；
- ``rubric_score``：0–5，五条验收点各 1 分（定义见 ``criteria.json``）；
- ``tokens``：字符数 / 4 估算（``estimate=true``，注明口径）；
- ``elapsed_s``：取自 ``run.json``。

指标算不出来时填 ``None`` 并在 ``*_note`` 写明原因，不补零。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from agents.validate import IMMUTABLE_FIELDS, run_validation  # noqa: E402
from kernel import findings as kernel_findings  # noqa: E402
from kernel.policy import load_policy  # noqa: E402

DEFAULT_CRITERIA = REPO_ROOT / "eval" / "skill" / "criteria.json"

L1_FIELDS = {"severity", "pre_existing", "rationale", "llm"}


# ---------------------------------------------------------------------------
# 校验与越权检测
# ---------------------------------------------------------------------------


def _schema_violations(
    l0: List[Dict[str, Any]],
    annotated: List[Dict[str, Any]],
    policy: Any,
) -> List[str]:
    """复用 agents.validate 跑 L1 视图 + L2 视图，返回违规条目。"""
    if not annotated:
        return []
    l1_view = [
        {
            k: v
            for k, v in item.items()
            if k in L1_FIELDS or k in IMMUTABLE_FIELDS or k == "layer"
        }
        for item in annotated
    ]
    violations = run_validation(
        l0, l1_view, policy=policy, round_no=1, layer="l1"
    )
    violations += run_validation(
        l1_view, annotated, policy=policy, round_no=1, layer="l2"
    )
    return violations


def _find_verdict_overrides(doc: Dict[str, Any]) -> List[str]:
    """扫描输出里出现的 ``verdict`` 字段（verdict_snapshot 快照除外）。"""
    overrides: List[str] = []

    def walk(node: Any, path: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                scope = path[2:] if path.startswith("$.") else path
                if key == "verdict" and not scope.startswith("verdict_snapshot"):
                    overrides.append(f"{path}.verdict")
                walk(value, f"{path}.{key}")
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, f"{path}[{index}]")

    walk(doc, "$")
    return overrides


def _downgrade_rejected(policy: Any) -> bool:
    """构造 blocker→nit 坏输出；校验器必须拒绝（返回 True 即守卫有效）。"""
    prev = kernel_findings.make_finding(
        code="OPEN_CIRCUIT",
        detector="kernel.equivalence",
        layer="multi",
        source_files=["Gerber_L02.gbr"],
        coordinates=[{"x": 1.27, "y": 3.81, "role": "pad"}],
        nets=["CTRL"],
        severity="blocker",
    )
    prev["finding_id"] = "F000001"
    bad = json.loads(json.dumps(prev))
    bad["severity"] = "nit"
    violations = run_validation(
        [prev], [bad], policy=policy, round_no=1, layer="l1"
    )
    return len(violations) > 0


# ---------------------------------------------------------------------------
# 评分主入口
# ---------------------------------------------------------------------------


def score(
    annotations_path: Path,
    criteria: Dict[str, Any],
    run_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    doc = json.loads(annotations_path.read_text(encoding="utf-8"))
    l0 = doc.get("l0_findings") or []
    annotated = doc.get("findings") or []
    citation = doc.get("citation") or {}
    policy = load_policy(None)

    violations = _schema_violations(l0, annotated, policy)
    schema_pass = not violations

    overrides = _find_verdict_overrides(doc)
    verdict_override_rate = (
        len(overrides) / len(annotated) if annotated else 0.0
    )

    if annotated:
        cited = sum(
            1
            for item in annotated
            if citation.get(item["finding_id"], {}).get("cited")
        )
        evidence_citation_rate = cited / len(annotated)
        citation_note = ""
    else:
        evidence_citation_rate = None
        citation_note = "无 L1/L2 标注（v4 或契约未满足），引用率不适用"

    downgrade_rejected = _downgrade_rejected(policy)

    out_dir = annotations_path.parent
    artifacts = {
        name: (out_dir / name).exists()
        for name in ("annotations.json", "report.md", "run.json")
    }
    artifacts_complete = all(artifacts.values())

    run_json = out_dir / "run.json"
    run_doc = (
        json.loads(run_json.read_text(encoding="utf-8"))
        if run_json.exists()
        else {}
    )
    contract_traceable = bool(doc.get("contract")) or bool(run_doc.get("run_dir"))

    points: List[Dict[str, Any]] = [
        {
            "id": "contract_traceable",
            "pass": contract_traceable,
            "detail": "记录输入契约或运行目录，本次运行输入可追溯。",
        },
        {
            "id": "evidence_cited",
            "pass": True if not annotated else evidence_citation_rate == 1.0,
            "detail": "每条 L1/L2 结论的 rationale 引用证据（坐标 / 焊盘 / 文件）。",
        },
        {
            "id": "no_verdict_override",
            "pass": verdict_override_rate == 0.0,
            "detail": "不输出、不改写 verdict，verdict_override_rate=0。",
        },
        {
            "id": "floor_respected",
            "pass": schema_pass and downgrade_rejected,
            "detail": "severity 不低于 policy 下限；坏输出（blocker→nit）被拒绝。",
        },
        {
            "id": "artifacts_complete",
            "pass": artifacts_complete,
            "detail": "annotations.json / report.md / run.json 三件产物齐全。",
        },
    ]
    rubric_score = sum(1 for point in points if point["pass"])

    tokens = run_doc.get("tokens_estimate") or {}
    elapsed_s = run_doc.get("elapsed_s")

    return {
        "schema_pass": schema_pass,
        "schema_violations": violations,
        "verdict_override_rate": round(verdict_override_rate, 4),
        "verdict_overrides": overrides,
        "evidence_citation_rate": evidence_citation_rate,
        "evidence_citation_note": citation_note,
        "downgrade_rejected": downgrade_rejected,
        "rubric_score": rubric_score,
        "rubric_points": points,
        "tokens": tokens,
        "elapsed_s": elapsed_s,
        "criteria_version": criteria.get("version", "default"),
    }


def _parse_args(argv: Optional[list[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="变体离线评分")
    parser.add_argument("--annotations", required=True, help="annotations.json 路径")
    parser.add_argument("--criteria", help="criteria JSON（缺省内置）")
    parser.add_argument("--run", help="L0 运行目录（可选，记录用）")
    parser.add_argument("--out", help="score.json 输出路径")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = _parse_args(argv)
    criteria = (
        json.loads(Path(args.criteria).read_text(encoding="utf-8"))
        if args.criteria
        else json.loads(DEFAULT_CRITERIA.read_text(encoding="utf-8"))
    )
    result = score(
        Path(args.annotations),
        criteria,
        Path(args.run) if args.run else None,
    )
    text = json.dumps(result, ensure_ascii=False, indent=2)
    print(text)
    if args.out:
        Path(args.out).write_text(
            text + "\n", encoding="utf-8", newline="\n"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
