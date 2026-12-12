"""cli.api —— 结构化 JSON 入口（``stdin-json-v1`` 传输）。

能力契约的唯一结构化实现，工具清单与字段以 ``packages/capabilities.json`` 为准：

- ``analyze``：跑 L0 等价性判定，返回 verdict / 六项 checks / 四维度分区 / findings。
- ``explain``：把 L0 findings 翻译成规则归因解释。
- ``doctor``：环境自检。

传输口径（``engine.transfer = stdin-json-v1``）：

- 从 ``argv[1]`` 取子命令；stdin 读一个 JSON 对象作为参数；
- 成功 rc=0，stdout 写单个结果 JSON 文档；
- 失败 rc=2，stdout 写 ``{"error": {"code": ..., "message": ...}}``；
  人类可读日志一律走 stderr，stdout 只保留单个结构化 JSON。

本模块是纯增量：不修改 ``kernel/**``、``tools/**``、``schemas/**`` 或既有
``cli/*.py``。
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent

# 引擎关键模块探测：analyze 的降级判定与 doctor 的依赖自检共用同一套清单与逻辑，
# 避免两处各写一份导致缺失口径漂移。
_PROBE_MODULES = (
    "kernel.cli",
    "kernel.runner",
    "tools.jlc.flyingprobe",
    "tools.jlc.net_arbiter",
    "cli.explain",
)

# 四维度契约名；kernel.runner 不可导入时作为兜底枚举，保证四个键一个不少。
_DIMENSION_NAMES = ("anchor", "net", "geometry", "engineering")


def _probe_imports() -> List[Dict[str, str]]:
    """返回导入失败的关键模块，每项 ``{"module", "error": "<Type>: msg>"}``。"""
    missing: List[Dict[str, str]] = []
    for mod in _PROBE_MODULES:
        try:
            __import__(mod)
        except Exception as exc:  # noqa: BLE001 —— 汇总为缺失项
            missing.append({"module": mod, "error": f"{type(exc).__name__}: {exc}"})
    return missing


# ---- 错误口径 -------------------------------------------------------------


class ApiError(Exception):
    """结构化工具失败：rc=2，stdout 返回 error 信封。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _params_object(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        raise ApiError("invalid_params", "参数必须是一个 JSON 对象。")
    return raw


def _require_path(value: Any, field: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ApiError("invalid_params", f"缺少必填参数 {field}。")
    p = Path(value).expanduser()
    if not p.is_absolute():
        p = Path.cwd() / p
    return p.resolve()


def _opt_path(value: Any) -> Optional[Path]:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ApiError("invalid_params", "路径参数必须是字符串。")
    p = Path(value).expanduser()
    if not p.is_absolute():
        p = Path.cwd() / p
    return p.resolve()


# ---- analyze --------------------------------------------------------------


def _cmd_analyze(params: Dict[str, Any]) -> Dict[str, Any]:
    package_dir = _require_path(params.get("package_dir"), "package_dir")
    if not package_dir.is_dir():
        raise ApiError("package_not_found", f"生产包目录不存在：{package_dir}")

    truth = _opt_path(params.get("truth_netlist"))
    pad_truth = _opt_path(params.get("pad_truth"))
    project = _opt_path(params.get("project_dir"))

    mode = params.get("mode") or "observe"
    if mode not in ("observe", "enforce"):
        raise ApiError("invalid_params", "mode 只能是 observe 或 enforce。")
    policy = params.get("policy") or None

    out_dir = _opt_path(params.get("out_dir"))
    if out_dir is None:
        out_dir = Path(tempfile.mkdtemp(prefix="pcb-verify-api-"))

    argv: List[str] = [
        "--package",
        str(package_dir),
        "--out",
        str(out_dir),
        "--mode",
        mode,
    ]
    if truth is not None:
        argv += ["--truth", str(truth)]
    if pad_truth is not None:
        argv += ["--pad-truth", str(pad_truth)]
    if policy:
        argv += ["--policy", str(policy)]

    # 进程内调用既有 L0 内核；内核打印的人类可读表重定向到 stderr，
    # 保证 stdout 只输出本入口的结构化 JSON 文档。
    from kernel.cli import run as kernel_run

    captured = io.StringIO()
    try:
        with contextlib.redirect_stdout(captured):
            l0_rc = kernel_run(argv)
    except Exception as exc:  # noqa: BLE001 —— 兜底转结构化 error
        raise ApiError(
            "engine_error", f"L0 内核异常：{type(exc).__name__}: {exc}"
        ) from exc
    sys.stderr.write(captured.getvalue())

    verdict_path = out_dir / "verdict.json"
    findings_path = out_dir / "findings.json"
    if not verdict_path.is_file():
        raise ApiError("engine_error", "L0 内核未产出 verdict.json。")

    verdict = json.loads(verdict_path.read_text(encoding="utf-8"))
    findings = (
        json.loads(findings_path.read_text(encoding="utf-8"))
        if findings_path.is_file()
        else []
    )

    # 共享探测：关键模块缺失时降级，L0 结果照常返回，不因可选模块炸掉整体调用。
    missing_modules = [
        f"{m['module']}: {m['error']}" for m in _probe_imports()
    ]
    degraded = bool(missing_modules)

    # 四维度分区报告（kernel.runner）：anchor / net / geometry / engineering。
    # 缺工程源时 engineering 维度由 runner 记为 blocked_by_truth，不伪造通过；
    # runner 不可用时四个维度记 unavailable，绝不伪造 aligned。
    dimensions: Dict[str, Any] = {}
    try:
        from kernel.runner import DIMENSIONS, build_report

        report = build_report(
            package_dir, truth=truth, pad_truth=pad_truth, project=project
        )
        dims_raw = report.get("dimensions") or {}
        for dim in DIMENSIONS:
            part = dims_raw.get(dim) or {}
            dimensions[dim] = {
                "state": part.get("state"),
                "adjudicators": part.get("adjudicators", []),
                "cells": part.get("cells", []),
                "reason_counts": part.get("reason_counts", {}),
                "state_counts": part.get("state_counts", {}),
            }
    except Exception as exc:  # noqa: BLE001 —— 四维度不可用：降级，不伪造通过
        degraded = True
        detail = f"{type(exc).__name__}: {exc}"
        runner_entry = f"kernel.runner: {detail}"
        if runner_entry not in missing_modules:
            missing_modules.append(runner_entry)
        for dim in _DIMENSION_NAMES:
            dimensions[dim] = {"state": "unavailable", "detail": detail}

    findings_summary = verdict.get("findings") or {}
    return {
        "verdict": verdict.get("verdict"),
        "input_mode": verdict.get("input_mode"),
        "checks": verdict.get("checks", []),
        "dimensions": dimensions,
        "findings_summary": {
            "total": findings_summary.get("total", len(findings)),
            "by_severity": findings_summary.get("by_severity", {}),
            "by_code": findings_summary.get("by_code", {}),
        },
        "findings": findings,
        "blockers": verdict.get("blockers", 0),
        "unsupported": verdict.get("unsupported", []),
        "exit_code": verdict.get("exit_code", l0_rc),
        "artifacts_dir": str(out_dir),
        "command": ["python3", "-m", "kernel.cli", *argv],
        "degraded": degraded,
        "missing_modules": missing_modules,
    }


# ---- explain --------------------------------------------------------------


def _cmd_explain(params: Dict[str, Any]) -> Dict[str, Any]:
    findings = params.get("findings")
    if not isinstance(findings, list) or not findings:
        raise ApiError("invalid_params", "findings 必须是非空对象数组。")
    for idx, finding in enumerate(findings):
        if not isinstance(finding, dict):
            raise ApiError("invalid_params", f"findings[{idx}] 必须是对象。")

    from cli.explain import build_l1, build_l2, rule_attributions
    from kernel.policy import load_policy

    policy_path = params.get("policy") or None
    policy = load_policy(policy_path) if policy_path else load_policy(None)

    l1 = build_l1(findings, policy=policy)
    attributions = rule_attributions(l1)
    l2 = build_l2(l1, attributions)

    return {"explanations": l2, "mode": "rules", "count": len(l2)}


# ---- doctor ---------------------------------------------------------------


def _cmd_doctor(params: Dict[str, Any]) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []

    py_ok = sys.version_info >= (3, 10)
    checks.append(
        {
            "name": "python_version",
            "status": "ok" if py_ok else "fail",
            "detail": f"Python {sys.version.split()[0]}，要求 >=3.10。",
        }
    )

    # 依赖：引擎 stdlib-only；探测关键模块能否在当前环境导入。
    # 与 analyze 共用同一套 _probe_imports()，缺失口径保持一致。
    missing_entries = _probe_imports()
    missing = [f"{m['module']}: {m['error']}" for m in missing_entries]
    stdlib_only = not missing
    checks.append(
        {
            "name": "deps",
            "status": "ok" if stdlib_only else "fail",
            "detail": "引擎仅依赖标准库。" if stdlib_only else "；".join(missing),
        }
    )

    fixtures_root = REPO_ROOT / "fixtures"
    fixture_status: Dict[str, bool] = {}
    for name in ("blink", "mutants", "real", "official"):
        fixture_status[name] = (fixtures_root / name).is_dir()
    checks.append(
        {
            "name": "fixtures",
            "status": "ok" if all(fixture_status.values()) else "warn",
            "detail": "；".join(
                f"{k}={'在场' if v else '缺失'}" for k, v in fixture_status.items()
            ),
        }
    )

    policy_path = REPO_ROOT / "policy" / "verify-policy.yml"
    policy_info: Dict[str, Any] = {
        "path": str(policy_path),
        "exists": policy_path.is_file(),
        "sha256": None,
    }
    if policy_path.is_file():
        policy_info["sha256"] = hashlib.sha256(
            policy_path.read_bytes()
        ).hexdigest()
    checks.append(
        {
            "name": "policy",
            "status": "ok" if policy_path.is_file() else "fail",
            "detail": f"策略文件 {policy_path}。",
        }
    )

    commit = "0000000"
    try:
        out = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        commit = out.stdout.strip() or commit
    except (OSError, subprocess.SubprocessError):
        pass
    engine_info = {
        "repo_root": str(REPO_ROOT),
        "git_commit": commit,
        "tool_name": "pcb-verify",
        "tool_version": "0.1.0",
    }

    package_info: Dict[str, Any] = {}
    pkg_dir = _opt_path(params.get("package_dir"))
    if pkg_dir is not None:
        gerber_dir = pkg_dir / "gerber"
        gerber = sorted(gerber_dir.glob("*")) if gerber_dir.is_dir() else []
        drill = list(pkg_dir.rglob("*.DRL")) + list(pkg_dir.rglob("*.drl"))
        looks_like = bool(gerber) and bool(drill)
        package_info = {
            "dir": str(pkg_dir),
            "gerber_files": len(gerber),
            "drill_files": len(drill),
            "looks_like_package": looks_like,
        }
        checks.append(
            {
                "name": "package",
                "status": "ok" if looks_like else "warn",
                "detail": f"Gerber {len(gerber)} 个，钻孔 {len(drill)} 个。",
            }
        )

    ok = py_ok and stdlib_only and policy_path.is_file()
    result: Dict[str, Any] = {
        "ok": ok,
        "python": {
            "version": sys.version.split()[0],
            "executable": sys.executable,
            "meets_minimum": py_ok,
        },
        "deps": {"stdlib_only": stdlib_only, "missing": missing},
        "fixtures": fixture_status,
        "policy": policy_info,
        "engine": engine_info,
        "checks": checks,
    }
    if package_info:
        result["package"] = package_info
    return result


# ---- 分发与入口 ------------------------------------------------------------

_SUBCOMMANDS = {
    "analyze": _cmd_analyze,
    "explain": _cmd_explain,
    "doctor": _cmd_doctor,
}


def dispatch(subcommand: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """按子命令分发；供 MCP 进程内调用与 CLI 入口共用。"""
    if subcommand not in _SUBCOMMANDS:
        raise ApiError("invalid_command", f"未知子命令：{subcommand}")
    return _SUBCOMMANDS[subcommand](params)


def main(argv: Optional[Sequence[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        sys.stderr.write("usage: pcb-verify-api <analyze|explain|doctor>\n")
        sys.stdout.write(
            json.dumps(
                {"error": {"code": "invalid_command", "message": "缺少子命令。"}},
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )
        return 2

    subcommand = argv[0]
    try:
        raw = json.loads(sys.stdin.read() or "null")
        params = _params_object(raw)
        result = dispatch(subcommand, params)
        sys.stdout.write(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        )
        return 0
    except ApiError as exc:
        sys.stdout.write(
            json.dumps(
                {"error": {"code": exc.code, "message": exc.message}},
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )
        return 2
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        sys.stdout.write(
            json.dumps(
                {
                    "error": {
                        "code": "invalid_params",
                        "message": f"参数 JSON 非法：{exc}",
                    }
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )
        return 2
    except Exception as exc:  # noqa: BLE001 —— 兜底结构化错误
        sys.stdout.write(
            json.dumps(
                {
                    "error": {
                        "code": "internal_error",
                        "message": f"{type(exc).__name__}: {exc}",
                    }
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
