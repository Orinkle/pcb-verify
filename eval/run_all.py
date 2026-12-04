"""eval/run_all.py —— W5 回归总入口：一条命令跑完用例矩阵并出通过表。

用法（仓库根目录）::

    python3 eval/run_all.py [--verbose] [--include-official]

遍历 ``eval/cases/*.yaml``，子进程调 ``python3 -m kernel.cli`` 产出
``out/eval/<id>/``，读 ``verdict.json`` 与 ``findings.json`` 后按 **code** 断言：

- 目标 code（``expect_codes``）必须出现；
- 其余实际 code 必须在 ``allowed_extra`` 显式列出，防止「碰巧 FAIL」蒙混；
- verdict 必须与 ``expect_verdict`` 一致；
- 目标 code 的证据必须带 ``coordinates_mm`` 坐标。

全部通过 exit 0；任一失败 exit 1。仅标准库，不依赖网络。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
CASES_DIR = REPO_ROOT / "eval" / "cases"
EVAL_OUT = REPO_ROOT / "out" / "eval"

# 官方 294 器件四层板（仓库外，只读）。路径由环境变量 PCB_VERIFY_OFFICIAL 给出，
# 仓库内不写本机绝对路径；未设置时跳过该 informational 案例。仅 --include-official
# 时跑：不要求 verdict 全绿，只要求解析完成、出 findings、耗时 < 60s、内存 < 1GB。
_official_env = os.environ.get("PCB_VERIFY_OFFICIAL", "").strip()
OFFICIAL_DIR: Optional[Path] = Path(_official_env) if _official_env else None
OFFICIAL_TIME_LIMIT_S = 60.0
OFFICIAL_MEM_LIMIT_MB = 1024.0


# ---------------------------------------------------------------------------
# YAML 子集读取器（扁平键值 + 行内列表；无 PyYAML 依赖）
# ---------------------------------------------------------------------------


def _split_inline_list(raw: str) -> List[str]:
    raw = raw.strip()
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    return [item.strip() for item in raw.split(",") if item.strip()]


def load_case(path: Path) -> Dict[str, Any]:
    """读取单个用例 yaml。支持 ``key: value``、``[A, B]`` 行内列表、``#`` 注释。"""
    case: Dict[str, Any] = {}
    for lineno, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        if ":" not in line:
            raise ValueError(f"{path.name}:{lineno}: malformed line: {line!r}")
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip()
        if value.startswith("["):
            case[key] = _split_inline_list(value)
        elif value in ("true", "false"):
            case[key] = value == "true"
        else:
            case[key] = value.strip('"').strip("'")
    case.setdefault("expect_codes", [])
    case.setdefault("allowed_extra", [])
    case.setdefault("mode", "observe")
    return case


# ---------------------------------------------------------------------------
# 用例执行与断言
# ---------------------------------------------------------------------------


@dataclass
class CaseResult:
    case_id: str
    verdict: str = ""
    expected: List[str] = field(default_factory=list)
    actual: List[str] = field(default_factory=list)
    missing: List[str] = field(default_factory=list)
    unexpected: List[str] = field(default_factory=list)
    verdict_ok: bool = False
    findings: List[Dict[str, Any]] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    passed: bool = False


def _run_cli(case: Dict[str, Any], out_dir: Path) -> Tuple[int, str, str]:
    cmd: List[str] = [
        sys.executable, "-m", "kernel.cli",
        "--package", str(REPO_ROOT / case["package"]),
        "--out", str(out_dir),
    ]
    if case.get("truth"):
        cmd += ["--truth", str(REPO_ROOT / case["truth"])]
    if case.get("pad_truth"):
        cmd += ["--pad-truth", str(REPO_ROOT / case["pad_truth"])]
    if case.get("mode"):
        cmd += ["--mode", case["mode"]]
    proc = subprocess.run(
        cmd, cwd=str(REPO_ROOT), capture_output=True, text=True
    )
    return proc.returncode, proc.stdout, proc.stderr


def _actual_ordered(findings: List[Dict[str, Any]], actual: List[str]) -> List[str]:
    """实际 code 展示顺序：blocker 级优先，其余按字母序。"""
    blocker = sorted({f["code"] for f in findings if f.get("severity") == "blocker"})
    rest = [c for c in actual if c not in blocker]
    return blocker + rest


def evaluate_case(case: Dict[str, Any]) -> CaseResult:
    """跑单个用例并完成断言，返回 :class:`CaseResult`。"""
    result = CaseResult(case_id=case["id"])
    out_dir = EVAL_OUT / case["id"]
    rc, _stdout, stderr = _run_cli(case, out_dir)

    verdict_path = out_dir / "verdict.json"
    findings_path = out_dir / "findings.json"
    if not verdict_path.exists():
        result.notes.append(
            f"CLI 未产出 verdict.json (rc={rc}); stderr: {stderr.strip()[:200]}"
        )
        return result

    verdict = json.loads(verdict_path.read_text(encoding="utf-8"))
    findings = (
        json.loads(findings_path.read_text(encoding="utf-8"))
        if findings_path.exists()
        else []
    )
    result.verdict = verdict["verdict"]
    result.findings = findings
    result.actual = sorted({f["code"] for f in findings})
    result.expected = list(case.get("expect_codes") or [])
    result.verdict_ok = result.verdict == case.get("expect_verdict")
    result.missing = [c for c in result.expected if c not in result.actual]
    allowed = set(result.expected) | set(case.get("allowed_extra") or [])
    result.unexpected = [c for c in result.actual if c not in allowed]

    # 目标 code 的证据必须带坐标（契约：无 coordinates_mm 的记录视为失败）。
    for f in findings:
        if f["code"] in result.expected:
            coords = f["evidence"].get("coordinates_mm") or []
            if not coords:
                result.notes.append(f"{f['code']} 缺少 coordinates_mm")

    result.passed = (
        result.verdict_ok
        and not result.missing
        and not result.unexpected
        and not result.notes
    )
    return result


# ---------------------------------------------------------------------------
# 官方大包 informational 案例（不参与通过/失败计数）
# ---------------------------------------------------------------------------


def run_official_informational() -> Dict[str, Any]:
    """跑官方 294 器件板；只校验可解析、出 findings、限时、限内存。"""
    info: Dict[str, Any] = {
        "available": bool(OFFICIAL_DIR and OFFICIAL_DIR.exists()),
        "hint": "" if OFFICIAL_DIR else "未设置 PCB_VERIFY_OFFICIAL，跳过官方板案例",
    }
    if not info["available"]:
        return info

    out_dir = EVAL_OUT / "official_rev3"
    cmd = [
        sys.executable, "-m", "kernel.cli",
        "--package", str(OFFICIAL_DIR),
        "--truth", str(OFFICIAL_DIR / "netlist.net"),
        "--pad-truth", str(OFFICIAL_DIR / "pad-truth.json"),
        "--out", str(out_dir),
    ]
    started = time.perf_counter()
    proc = subprocess.run(
        cmd, cwd=str(REPO_ROOT), capture_output=True, text=True
    )
    wall_s = time.perf_counter() - started

    manifest: Dict[str, Any] = {}
    manifest_path = out_dir / "run-manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    findings_path = out_dir / "findings.json"
    findings = (
        json.loads(findings_path.read_text(encoding="utf-8"))
        if findings_path.exists()
        else []
    )
    verdict_path = out_dir / "verdict.json"
    verdict = (
        json.loads(verdict_path.read_text(encoding="utf-8")).get("verdict")
        if verdict_path.exists()
        else None
    )

    duration_ms = manifest.get("duration_ms")
    peak_mb = manifest.get("peak_rss_mb")
    info.update(
        {
            "verdict": verdict,
            "findings_total": len(findings),
            "duration_ms": duration_ms,
            "peak_rss_mb": peak_mb,
            "wall_s": round(wall_s, 3),
            "parse_ok": findings_path.exists(),
            "time_ok": duration_ms is not None
            and duration_ms / 1000.0 < OFFICIAL_TIME_LIMIT_S,
            "mem_ok": peak_mb is not None and peak_mb < OFFICIAL_MEM_LIMIT_MB,
            "cli_rc": proc.returncode,
        }
    )
    info["passed"] = (
        info["parse_ok"] and info["time_ok"] and info["mem_ok"]
    )
    return info


# ---------------------------------------------------------------------------
# 表格输出
# ---------------------------------------------------------------------------


def _format_codes(codes: List[str]) -> str:
    return ",".join(codes) if codes else "—"


def _print_case_table(results: List[CaseResult], verbose: bool) -> None:
    headers = ("case", "verdict", "expected codes", "actual codes", "result")
    widths = [max(len(h), 12) for h in headers]
    rows: List[List[str]] = []
    for r in results:
        row = [
            r.case_id,
            r.verdict or "n/a",
            _format_codes(r.expected),
            _format_codes(_actual_ordered(r.findings, r.actual)),
            "PASS" if r.passed else "FAIL",
        ]
        rows.append(row)
    for i, row in enumerate(rows):
        for j, cell in enumerate(row):
            widths[j] = max(widths[j], len(cell))

    def fmt(row: List[str]) -> str:
        return "  ".join(cell.ljust(widths[j]) for j, cell in enumerate(row))

    print(fmt(list(headers)))
    print("  ".join("-" * w for w in widths))
    for r, row in zip(results, rows):
        print(fmt(row))
        if verbose:
            for f in r.findings:
                coords = " ".join(
                    f"({c['x']:.3f},{c['y']:.3f})"
                    for c in f["evidence"].get("coordinates_mm") or []
                )
                print(
                    f"      {f['finding_id']} {f['code']:<32} "
                    f"[{f.get('severity', '?'):<9}] {f['layer']:<10} {coords}"
                )
            for note in r.notes:
                print(f"      note: {note}")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="PCB 核验回归入口（eval）")
    ap.add_argument("--verbose", action="store_true", help="逐条打印 finding 坐标")
    ap.add_argument(
        "--include-official",
        action="store_true",
        help="额外跑官方 294 器件板（informational，不计入通过/失败）",
    )
    args = ap.parse_args(argv)

    case_paths = sorted(CASES_DIR.glob("*.yaml"))
    cases = [load_case(p) for p in case_paths]
    if not cases:
        print(f"no cases found in {CASES_DIR}", file=sys.stderr)
        return 1

    results = [evaluate_case(case) for case in cases]
    _print_case_table(results, args.verbose)

    if args.include_official:
        print()
        info = run_official_informational()
        if not info["available"]:
            print("official: informational case skipped (official package not found)")
        else:
            status = "OK" if info["passed"] else "FAIL"
            print(
                f"official [informational]: verdict={info['verdict']} "
                f"findings={info['findings_total']} "
                f"duration={info['duration_ms']}ms peak_rss={info['peak_rss_mb']}MB "
                f"wall={info['wall_s']}s -> {status}"
            )
            if not info["passed"]:
                print(
                    "  (informational only: unsupported verdict 不计入失败；"
                    "仅解析 / 耗时 / 内存门槛参与判断)"
                )

    total = len(results)
    passed = sum(1 for r in results if r.passed)
    print()
    print(f"PASS {passed}/{total}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
