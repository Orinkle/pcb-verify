"""eval/blind/score.py —— 盲测评分器。

用法（仓库根目录）::

    python3 -m eval.blind.score --findings <被测方产物目录> --key <key.json> \\
        [--tol-mm 0.1] [--json-out <摘要.json>]

被测方产物目录需含 ``findings.json`` / ``verdict.json`` /
``run-manifest.json``（缺失项按未通过记录）。评分维度：

- **code 命中**：盲键每个期望 code 必须在 findings 中出现；同 code 多条时按
  最近坐标匹配；
- **定位误差**：同 code 内到期望点的最小距离 ≤ ``tol_mm``（默认 0.1mm）记命中，
  否则记「code 对、位置偏 d mm」；
- **干净板误报**：``clean:true`` 时任何 blocker / important 都算误报，nit 单列；
- **verdict 一致性**、**exit code 符合性**、**耗时**（读 manifest.duration_ms）、
  **findings 总数**。

全对 exit 0，否则 exit 1。只依赖标准库。
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from eval.blind.sanitize import validate_key


def _load(path: Path) -> Optional[Any]:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _coords(finding: Dict[str, Any]) -> List[Tuple[float, float]]:
    out: List[Tuple[float, float]] = []
    for c in (finding.get("evidence") or {}).get("coordinates_mm") or []:
        out.append((float(c["x"]), float(c["y"])))
    return out


def _nearest_distance(findings: List[Dict[str, Any]],
                      x: float, y: float) -> Optional[float]:
    best: Optional[float] = None
    for finding in findings:
        for cx, cy in _coords(finding):
            d = math.hypot(cx - x, cy - y)
            best = d if best is None else min(best, d)
    return best


def score(findings_dir: Path, key: Dict[str, Any],
          tol_mm: float = 0.1) -> Dict[str, Any]:
    """对照盲键评分，返回摘要 dict；``passed`` 为总判定。"""
    findings = _load(findings_dir / "findings.json")
    if findings is None:
        findings = []
    verdict_doc = _load(findings_dir / "verdict.json") or {}
    manifest = _load(findings_dir / "run-manifest.json") or {}

    expected = key["expected"]
    exp_codes = expected.get("codes") or []
    by_code: Dict[str, List[Dict[str, Any]]] = {}
    for f in findings:
        by_code.setdefault(f["code"], []).append(f)

    missing: List[str] = []
    position_misses: List[Dict[str, Any]] = []
    code_hits = 0
    pos_ok = 0

    for entry in exp_codes:
        code = entry["code"]
        group = by_code.get(code)
        if not group:
            missing.append(code)
            continue
        code_hits += 1
        at = entry.get("at_mm")
        tol = entry.get("tol_mm", tol_mm)
        if at is None:
            pos_ok += 1
            continue
        d = _nearest_distance(group, float(at[0]), float(at[1]))
        if d is None or d > tol:
            position_misses.append({
                "code": code,
                "distance_mm": None if d is None else round(d, 4),
                "expected": at,
                "tol_mm": tol,
            })
        else:
            pos_ok += 1

    clean = bool(expected.get("clean"))
    if clean:
        fp = [f["code"] for f in findings
              if f.get("severity") in ("blocker", "important")]
        nits = [f["code"] for f in findings
                if f.get("severity") == "nit"]
    else:
        fp, nits = [], []

    verdict_ok = True
    if expected.get("verdict"):
        verdict_ok = verdict_doc.get("verdict") == expected["verdict"]

    exit_code = manifest.get("exit_code")
    expected_exit = expected.get("exit_code")
    exit_ok = True if expected_exit is None else exit_code == expected_exit
    duration_ms = manifest.get("duration_ms")

    total = len(exp_codes)
    passed = (
        not missing
        and not position_misses
        and verdict_ok
        and exit_ok
        and not fp
    )
    return {
        "case_id": key["case_id"],
        "verdict": verdict_doc.get("verdict"),
        "verdict_expected": expected.get("verdict"),
        "verdict_ok": verdict_ok,
        "codes_hit": code_hits,
        "codes_total": total,
        "pos_ok": pos_ok,
        "pos_total": total,
        "missing_codes": missing,
        "position_misses": position_misses,
        "fp": len(fp),
        "fp_codes": fp,
        "nit": len(nits),
        "exit_code": exit_code,
        "exit_ok": exit_ok,
        "duration_ms": duration_ms,
        "findings_total": len(findings),
        "passed": passed,
    }


def _time_str(summary: Dict[str, Any]) -> str:
    ms = summary.get("duration_ms")
    if ms is None:
        return "n/a"
    return f"{ms / 1000.0:.3f}"


def render(summary: Dict[str, Any]) -> str:
    """人读表 + 一行摘要。"""
    lines = [
        f"case: {summary['case_id']}",
        f"verdict: {summary['verdict']} (expected {summary['verdict_expected']}, "
        f"ok={summary['verdict_ok']})",
        f"codes: {summary['codes_hit']}/{summary['codes_total']} hit, "
        f"pos_ok {summary['pos_ok']}/{summary['pos_total']}",
        f"false positives: {summary['fp']} (nit {summary['nit']}), "
        f"findings total: {summary['findings_total']}",
        f"exit_code: {summary['exit_code']} (ok={summary['exit_ok']}), "
        f"time: {_time_str(summary)}s",
    ]
    if summary["missing_codes"]:
        lines.append(f"missing codes: {', '.join(summary['missing_codes'])}")
    for miss in summary["position_misses"]:
        lines.append(
            f"position miss: {miss['code']} off by "
            f"{miss['distance_mm']} mm (tol {miss['tol_mm']})")
    if summary["fp_codes"]:
        lines.append(f"fp codes: {', '.join(summary['fp_codes'])}")
    lines.append(
        f"case={summary['case_id']} verdict={summary['verdict']} "
        f"codes={summary['codes_hit']}/{summary['codes_total']} "
        f"pos_ok={summary['pos_ok']}/{summary['pos_total']} "
        f"fp={summary['fp']} exit={summary['exit_code']} "
        f"time={_time_str(summary)}s")
    return "\n".join(lines)


def _parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="eval.blind.score", description="盲测评分器")
    ap.add_argument("--findings", required=True, help="被测方产物目录")
    ap.add_argument("--key", required=True, help="盲键 key.json")
    ap.add_argument("--tol-mm", type=float, default=0.1,
                    help="定位命中容差 mm，默认 0.1")
    ap.add_argument("--json-out", help="把 JSON 摘要写入该路径")
    return ap.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = _parse_args(argv)
    key = json.loads(Path(args.key).read_text(encoding="utf-8"))
    validate_key(key)
    summary = score(Path(args.findings), key, tol_mm=args.tol_mm)

    print(render(summary))
    print()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8", newline="\n")
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
