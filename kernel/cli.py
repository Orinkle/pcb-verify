"""kernel/cli.py —— W4 命令行入口：一条命令完成解析 / 重建 / 判定 / 出报告。

用法::

    python3 -m kernel.cli --package <生产包目录> [--truth netlist.net] \
        [--pad-truth pad-truth.json] [--eprj3 <dir>] [--out <dir>] \
        [--mode observe|enforce] [--policy <path>] [--diagnostic]

产出 ``findings.json`` / ``verdict.json`` / ``run-manifest.json``，三者都过
对应 schema；stdout 打一张人读表。退出码：0 通过或 observe 下有发现；
2 enforce 下存在 blocker；3 blocked / unsupported / 内部错误。

``--mode`` 与 ``--diagnostic`` 是两条正交的开关，不要混淆：

- ``--mode observe|enforce``：只影响 **blocker 的退出码**。observe 只报告不
  阻塞（有发现也返回 0）；enforce 下存在 blocker 返回 2。判定规则本身不变。
- ``--diagnostic``：**不改变 verdict 判定规则与退出码**。它声明即使命中未
  支持特性，也保证解析、连通、五项检查、findings 全部跑完（不提前 return），
  并在 stdout 附加「按 code 的计数表 + 未支持特性清单」，供标定 / 复核使用。
  有未支持特性时 verdict 仍为 ``unsupported``、exit 仍为 3。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import resource
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from kernel import connectivity, equivalence, findings, package, policy as policy_mod
from kernel.equivalence import Truth
from kernel.model import KernelError

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOL_NAME = "pcb-verify"
TOOL_VERSION = "0.1.0"


def _sha256_file(path: str) -> Dict[str, Any]:
    data = Path(path).read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def _git_commit() -> tuple[str, Optional[str]]:
    try:
        out = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, check=True,
        )
        commit = out.stdout.strip()
        if re_commit_ok(commit):
            return commit, None
    except (OSError, subprocess.SubprocessError):
        pass
    return "0000000", "git commit unavailable; placeholder 0000000 recorded"


def re_commit_ok(commit: str) -> bool:
    import re
    return bool(re.fullmatch(r"[a-f0-9]{7,40}", commit))


def _parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="kernel.cli", description="PCB 生产文件等价性核验")
    ap.add_argument("--package", required=True, help="生产包目录")
    ap.add_argument("--truth", help="Protel2 网表文件 (.net)")
    ap.add_argument("--pad-truth", help="焊盘级真值 JSON")
    ap.add_argument("--eprj3", help=".eprj3 工程目录（Mode A 标识）")
    ap.add_argument("--out", default="out/verify", help="产物输出目录")
    ap.add_argument("--mode", choices=["observe", "enforce"], help="覆盖策略模式")
    ap.add_argument("--diagnostic", action="store_true",
                    help="标定模式：遇未支持特性仍走完全流程，输出按 code 计数表"
                         "与未支持清单；不改变 verdict 与退出码")
    ap.add_argument("--policy", help="显式覆盖策略文件路径")
    return ap.parse_args(argv)


def _build_verdict(result: equivalence.EquivalenceResult,
                   policy: policy_mod.Policy, mode: str) -> Dict[str, Any]:
    by_severity = {"blocker": 0, "important": 0, "nit": 0, "pre_existing": 0}
    by_code: Dict[str, int] = {}
    for finding in result.findings:
        sev = finding.get("severity", "important")
        by_severity[sev] = by_severity.get(sev, 0) + 1
        by_code[finding["code"]] = by_code.get(finding["code"], 0) + 1

    return {
        "schema_version": findings.SCHEMA_VERSION,
        "verdict": result.verdict,
        "mode": mode,
        "policy_version": policy.schema_version,
        "policy_sha256": policy.sha256,
        "input_mode": result.input_mode,
        "checks": result.checks,
        "findings": {
            "total": len(result.findings),
            "by_severity": by_severity,
            "by_code": dict(sorted(by_code.items())),
        },
        "no_net": {"pads_excluded": result.no_net_pads},
        "blockers": result.blockers,
        "exit_code": result.exit_code,
        "unsupported": result.unsupported,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "tool": {"name": TOOL_NAME, "version": TOOL_VERSION},
    }


def _build_manifest(
    policy: policy_mod.Policy,
    mode: str,
    input_files: List[Dict[str, str]],
    started_at: str,
    finished_at: str,
    duration_ms: float,
    exit_code: int,
    input_mode: str,
    outputs: Dict[str, str],
    commit_note: Optional[str],
    notes_extra: Optional[List[str]] = None,
) -> Dict[str, Any]:
    peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # Linux ru_maxrss 单位为 KB；换算成 MB。
    peak_rss_mb = round(peak_rss / 1024.0, 3)
    commit, note = _git_commit()
    notes_parts = [p for p in [commit_note, note, *(notes_extra or [])] if p]
    notes = "; ".join(notes_parts) or None
    manifest: Dict[str, Any] = {
        "schema_version": findings.SCHEMA_VERSION,
        "tool": {"name": TOOL_NAME, "version": TOOL_VERSION, "commit": commit},
        "kernel": {"stdlib_only": True, "python": "%d.%d.%d" % sys.version_info[:3]},
        "policy": {"path": os.path.relpath(policy.path, REPO_ROOT),
                   "sha256": policy.sha256, "mode": mode},
        "inputs": input_files,
        "command": sys.argv,
        "cwd": os.getcwd(),
        "started_at": started_at,
        "finished_at": finished_at,
        "duration_ms": round(duration_ms, 3),
        "peak_rss_mb": peak_rss_mb,
        "exit_code": exit_code,
        "input_mode": input_mode,
        "llm": None,
        "outputs": outputs,
        "host": {"os": os.uname().sysname, "arch": os.uname().machine},
    }
    if notes:
        manifest["notes"] = notes
    return manifest


def _print_human_table(result: equivalence.EquivalenceResult,
                       verdict: Dict[str, Any],
                       skipped: Optional[List[Dict[str, str]]] = None) -> None:
    print(f"verdict: {verdict['verdict']}  (mode={verdict['mode']}, "
          f"exit_code={verdict['exit_code']}, blockers={verdict['blockers']})")
    if skipped:
        print(f"skipped non-copper layers: {len(skipped)} "
              f"({', '.join(s['file'] for s in skipped)})")
    print("checks:")
    for check in result.checks:
        print(f"  [{check['status']:<10}] {check['id']}: {check.get('detail', '')}")
    if result.findings:
        print("findings:")
        for finding in result.findings:
            coords = finding["evidence"].get("coordinates_mm") or []
            coord_str = " ".join(
                f"({c['x']:.3f},{c['y']:.3f})" for c in coords[:2]
            )
            print(f"  {finding['finding_id']} {finding['code']:<32} "
                  f"{finding['layer']:<12} {coord_str}")
    else:
        print("findings: none")


def _print_diagnostic_report(result: equivalence.EquivalenceResult,
                             verdict: Dict[str, Any]) -> None:
    """diagnostic 附加报告：按 code 计数表 + 未支持特性清单（不改判定）。"""
    print("diagnostic: 按 code 计数")
    by_code = verdict["findings"]["by_code"]
    if by_code:
        for code, count in sorted(by_code.items()):
            print(f"  {code:<32} {count}")
    else:
        print("  (none)")
    print("diagnostic: 未支持特性")
    if result.unsupported:
        for feature in result.unsupported:
            print(f"  - {feature}")
    else:
        print("  (none)")


def run(argv: Optional[List[str]] = None) -> int:
    args = _parse_args(argv)
    started = time.perf_counter()
    started_at = datetime.now().isoformat(timespec="seconds")

    policy = policy_mod.load_policy(args.policy)
    mode = args.mode or policy.mode

    pkg = package.load_package(args.package)
    skipped_files = getattr(pkg, "skipped_files", [])

    nets: Dict[str, List[str]] = {}
    pin_net: Dict[str, str] = {}
    pad_truth: Dict[str, tuple] = {}
    pad_truth_declared: Optional[int] = None
    pad_truth_source: Optional[str] = None
    if args.truth and os.path.exists(args.truth):
        nets, pin_net = package.load_netlist(args.truth)
    if args.pad_truth and os.path.exists(args.pad_truth):
        pad_truth = package.load_pad_truth(args.pad_truth)
        pad_truth_source = os.path.basename(args.pad_truth)
        try:
            with open(args.pad_truth, encoding="utf-8",
                      errors="replace") as fh:
                _pt_raw = json.load(fh)
            _declared = _pt_raw.get("padCount")
            if _declared is not None:
                pad_truth_declared = int(_declared)
        except (OSError, ValueError, TypeError, AttributeError):
            pad_truth_declared = None

    no_net = package.classify_no_net(pad_truth, pin_net)
    truth = Truth(
        nets=nets,
        pin_net=pin_net,
        pad_truth=pad_truth,
        no_net_pins=no_net,
        has_pad_truth=bool(pad_truth),
        pad_truth_declared=pad_truth_declared,
        pad_truth_source=pad_truth_source,
    )

    build = connectivity.build(pkg, tolerance=policy.tolerance)
    view = policy.view()
    view["mode"] = mode
    result = equivalence.check(build, truth, view, package=pkg)

    # schema 自校验：失败抛 SchemaError，不允许带瑕疵产物落盘。
    findings.validate_findings(result.findings)
    verdict = _build_verdict(result, policy, mode)
    findings.validate(verdict, findings.load_schema("verdict.schema.json"))

    # 输入文件清单与哈希。
    input_files: List[Dict[str, str]] = []
    groups = package.discover(args.package)
    role_by_group = {"gerber": "gerber", "drill": "drill", "netlist": "netlist",
                     "pad_truth": "pad_truth"}
    for group_name, role in role_by_group.items():
        for path in groups[group_name]:
            meta = _sha256_file(path)
            input_files.append({"role": role, "path": os.path.basename(path), **meta})
    if args.truth and os.path.exists(args.truth):
        truth_name = os.path.basename(args.truth)
        if not any(i["path"] == truth_name for i in input_files):
            meta = _sha256_file(args.truth)
            input_files.append({"role": "netlist", "path": truth_name, **meta})
    if args.pad_truth and os.path.exists(args.pad_truth):
        meta = _sha256_file(args.pad_truth)
        input_files.append({"role": "pad_truth", "path": os.path.basename(args.pad_truth), **meta})
    policy_meta = _sha256_file(policy.path)
    input_files.append({"role": "policy", "path": os.path.relpath(policy.path, REPO_ROOT),
                        **policy_meta})

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs: Dict[str, str] = {}

    def _write(name: str, payload: Any, logical: str) -> Path:
        path = out_dir / name
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8", newline="\n")
        outputs[logical] = str(path)
        return path

    _write("findings.json", result.findings, "findings")
    _write("verdict.json", verdict, "verdict")

    finished_at = datetime.now().isoformat(timespec="seconds")
    duration_ms = (time.perf_counter() - started) * 1000.0
    notes_extra: List[str] = []
    notes_extra.append(f"diagnostic: {'true' if args.diagnostic else 'false'}")
    if result.input_mode == "B":
        notes_extra.append("Mode B: 缺 pad-truth，逐焊盘归属未验证")
    cov = getattr(result, "pad_truth_coverage", None)
    if cov and truth.has_pad_truth:
        notes_extra.append(
            f"pad_truth_coverage={cov['actual']}/{cov['declared']}")
    if getattr(result, "guardrail", None):
        g = result.guardrail
        notes_extra.append(
            f"empty-parse guardrail: copper_layers={g['copper_layers']} "
            f"rebuilt_pads={g['rebuilt_pads']} gerber_files={g['gerber_files']}")
    npth = pkg.metadata.get("npth_drills")
    if npth and int(npth) > 0:
        notes_extra.append(f"NPTH 机械孔 {npth} 颗（无铜，不计未匹配钻孔）")
    if skipped_files:
        notes_extra.append(
            "skipped non-copper files: " + "; ".join(
                f"{s['file']} ({s['reason']})" for s in skipped_files
            )
        )
    manifest = _build_manifest(
        policy=policy, mode=mode, input_files=input_files,
        started_at=started_at, finished_at=finished_at, duration_ms=duration_ms,
        exit_code=result.exit_code, input_mode=result.input_mode, outputs=outputs,
        commit_note=None, notes_extra=notes_extra,
    )
    findings.validate(manifest, findings.load_schema("run-manifest.schema.json"))
    _write("run-manifest.json", manifest, "manifest")

    _print_human_table(result, verdict, skipped_files)
    if result.input_mode == "B":
        print("Mode B：缺 pad-truth，逐焊盘归属未验证")
    if args.diagnostic:
        _print_diagnostic_report(result, verdict)
    return result.exit_code


def main() -> int:
    try:
        return run()
    except KernelError as exc:
        print(f"INTERNAL_ERROR: {exc}", file=sys.stderr)
        return 3
    except Exception as exc:  # noqa: BLE001 —— 兜底转 blocked 退出码 3
        print(f"INTERNAL_ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
