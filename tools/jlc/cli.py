"""tools.jlc.cli —— JLCEDA 专业版 CLI（``lceda-pro``）适配层。

统一契约
--------
- 全部子命令向 stdout 打印**一行** JSON；``--json-out <path>`` 可选落盘同内容。
- 失败信封：``{"ok": false, "reason": ..., "stderr_tail": ...}``，退出码非 0。
- 结果里不携带本机绝对路径 / 密钥：路径只保留 basename；需要目录线索时
  用 ``--root-hint`` 显式打开（默认关闭）。

子命令
------
- ``probe``：探测 CLI 版本 / 可用性（只读，不起编辑器）。信封同时带
  ``ok`` 与 ``available``：二进制找不到 / doctor 不可用都是 ``available:false``
  且非 0 退出，绝不把「命令没找到」写成成功。
- ``open``：headless 打开工程，返回 ``sessionId``；session 只回传给调用方，
  不引入全局状态文件。
- ``export``：open → invoke ``scripts/export.js`` → 解包 Gerber → 核对必需文件
  → 复核 ``value`` 与磁盘一致；自己开的 session 在正常 / 异常路径下都关闭；
  缺件 / 不符非 0，不产出空包（新建目录失败即清除；预置目录留 ``.failed.json`` 标记）。
- ``close``：幂等关闭指定 session。
- ``inspect-eprj3``：只读解析文件夹化工程结构，不写任何文件。
- ``coverage``：对照 pad-truth 声明焊盘数与数组实际条数。

只使用标准库；复用既有 ``scripts/export.js``，不重写其导出逻辑。
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EXPORT_JS = REPO_ROOT / "scripts" / "export.js"

DEFAULT_TIMEOUT = 120          # 通用子命令默认超时（秒）
EXPORT_TIMEOUT = 300          # 导出 invoke 超时（秒）
STDERR_TAIL_LIMIT = 4096      # 错误信封保留的错误尾部字节上限
FAILED_MARKER = ".failed.json"  # 预置输出目录失败时留下的标记文件名

# 与 detect-lceda.sh 同口径：清掉会让 Electron 误当 Node 启动的环境变量。
_STRIP_ENV = {
    "ELECTRON_RUN_AS_NODE",
    "LCEDA_RUN_AS_NODE",
    "LCEDA_CLI_CTX",
    "NODE_OPTIONS",
}

# 生产包必需文件（相对输出目录）；任一缺失 / 为空即判失败。
REQUIRED_FILES = [
    "netlist.net",
    "pad-truth.json",
    "gerber/Gerber_TopLayer.GTL",
    "gerber/Drill_PTH_Through.DRL",
]

CLI_NAMES = ["lceda-pro", "lceda", "easyeda-pro"]


# --------------------------------------------------------------------------- #
# 底层进程封装
# --------------------------------------------------------------------------- #

class _RunResult:
    """一次 subprocess 调用的原始结果。"""

    def __init__(self, rc: int, stdout: str, stderr: str,
                 timed_out: bool, duration: float) -> None:
        self.rc = rc
        self.stdout = stdout
        self.stderr = stderr
        self.timed_out = timed_out
        self.duration = duration


def _clean_env() -> Dict[str, str]:
    env = os.environ.copy()
    for key in _STRIP_ENV:
        env.pop(key, None)
    return env


def _run(cli: str, args: List[str], timeout: int) -> _RunResult:
    """运行 CLI；超时必须 kill 进程并回收管道。"""
    started = time.monotonic()
    proc = subprocess.Popen(
        [cli, *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=_clean_env(),
        text=True,
    )
    try:
        out, err = proc.communicate(timeout=timeout)
        timed_out = False
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            out, err = proc.communicate(timeout=10)
        except Exception:
            out, err = "", ""
        timed_out = True
        err = (err or "") + f"\n[adapter] subprocess timed out after {timeout}s, killed"
    duration = time.monotonic() - started
    return _RunResult(proc.returncode, out or "", err or "", timed_out, duration)


def _parse_envelope(stdout: str) -> Tuple[Optional[Dict[str, Any]], str]:
    """从 CLI 标准输出解析统一 JSON 信封；容忍前置日志行。"""
    text = (stdout or "").strip()
    if not text:
        return None, "empty-stdout"
    try:
        return json.loads(text), ""
    except Exception:
        pass
    for line in reversed(text.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line), ""
            except Exception:
                continue
    return None, "envelope-parse-error"


# --------------------------------------------------------------------------- #
# 输出 / 脱敏工具
# --------------------------------------------------------------------------- #

def _base(name: Optional[str]) -> Optional[str]:
    return os.path.basename(name) if name else None


def _tail(text: str) -> str:
    return (text or "")[-STDERR_TAIL_LIMIT:]


def _emit(payload: Dict[str, Any], json_out: Optional[str]) -> None:
    line = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    print(line)
    if json_out:
        Path(json_out).write_text(line + "\n", encoding="utf-8")


def _fail(reason: str, *, cli: Optional[str] = None,
          stderr_tail: str = "", extra: Optional[Dict[str, Any]] = None,
          code: int = 1) -> Tuple[Dict[str, Any], int]:
    payload: Dict[str, Any] = {
        "ok": False,
        "reason": reason,
        "cli": _base(cli),
    }
    if stderr_tail:
        payload["stderr_tail"] = _tail(stderr_tail)
    if extra:
        payload.update(extra)
    return payload, code


# --------------------------------------------------------------------------- #
# CLI 探测
# --------------------------------------------------------------------------- #

def _executable(path: str) -> bool:
    return os.path.isfile(path) and os.access(path, os.X_OK)


def _resolve_cli(requested: str) -> Optional[str]:
    """解析 CLI 路径；``auto`` 按环境 → PATH → 通用目录顺序找。

    候选名严格按 ``CLI_NAMES`` 顺序；显式路径既不存在又不可执行时判缺件。
    """
    if requested and requested != "auto":
        return requested if _executable(requested) else None

    candidates: List[str] = []
    home = os.environ.get("LCEDA_PRO_HOME")
    if home:
        for name in CLI_NAMES:
            candidates.append(str(Path(home) / name))
            candidates.append(str(Path(home) / "bin" / name))
    for name in CLI_NAMES:
        found = shutil.which(name)
        if found:
            candidates.append(found)
    for base in (
        Path.home() / ".local/bin",
        "/usr/local/bin",
        "/opt/lceda-pro/bin",
        "/opt/easyeda-pro/bin",
        "/opt/lceda-pro",
        "/opt/easyeda-pro",
    ):
        base_p = Path(base)
        for name in CLI_NAMES:
            candidates.append(str(base_p / name))

    seen = set()
    for cand in candidates:
        if cand and cand not in seen and _executable(cand):
            seen.add(cand)
            return cand
    return None


def _probe(cli: str, timeout: int) -> Tuple[Dict[str, Any], int]:
    res = _run(cli, ["doctor"], timeout)
    if res.timed_out:
        return _fail("timeout", cli=cli, stderr_tail=res.stderr or res.stdout,
                     extra={"available": False, "connected": False, "version": ""})

    env, perr = _parse_envelope(res.stdout)
    if env is None:
        return _fail("envelope-parse-error", cli=cli,
                     stderr_tail=res.stderr or res.stdout or perr,
                     extra={"available": False, "connected": False, "version": ""})

    ok = bool(env.get("ok"))
    value = env.get("value") or {}
    connected = value.get("connected")
    version = value.get("bridgeVersion") or value.get("version") or "unknown"
    conn = connected is True

    if not ok:
        return _fail("doctor-ok-false", cli=cli,
                     stderr_tail=res.stderr or res.stdout,
                     extra={"available": False, "version": version,
                            "connected": conn}, code=3)

    # 信封声称成功但进程退出码非 0：保守判不可用，不把告警当成健康。
    if res.rc != 0:
        return _fail("doctor-nonzero", cli=cli,
                     stderr_tail=res.stderr or res.stdout,
                     extra={"available": False, "version": version,
                            "connected": conn}, code=4)

    return {
        "ok": True,
        "available": True,
        "cli": _base(cli),
        "version": version,
        "connected": conn,
        "reason": "ok",
    }, 0


# --------------------------------------------------------------------------- #
# 子命令实现
# --------------------------------------------------------------------------- #

def cmd_probe(args: argparse.Namespace) -> int:
    cli = _resolve_cli(args.cli)
    if not cli:
        payload, code = _fail("cli-not-found",
                              extra={"available": False, "connected": False,
                                     "version": ""})
        _emit(payload, args.json_out)
        return code
    payload, code = _probe(cli, args.timeout)
    _emit(payload, args.json_out)
    return code


def _open_session(cli: str, project: str, timeout: int
                  ) -> Tuple[Optional[str], _RunResult, Optional[Dict[str, Any]], int]:
    """headless 打开工程；返回 (sessionId, result, error_payload, exit_code)。"""
    res = _run(cli, ["open", "--path", project, "--headless", "true"], timeout)
    if res.timed_out:
        payload, code = _fail("open-timeout", cli=cli,
                              stderr_tail=res.stderr or res.stdout)
        return None, res, payload, code

    env, perr = _parse_envelope(res.stdout)
    if env is None or not env.get("ok"):
        payload, code = _fail("open-failed", cli=cli,
                              stderr_tail=res.stderr or res.stdout or perr)
        return None, res, payload, code

    sid = (env.get("value") or {}).get("sessionId")
    if not isinstance(sid, str) or not sid:
        payload, code = _fail("open-missing-session-id", cli=cli,
                              stderr_tail=res.stdout)
        return None, res, payload, code
    return sid, res, None, 0


def cmd_open(args: argparse.Namespace) -> int:
    cli = _resolve_cli(args.cli)
    if not cli:
        payload, code = _fail("cli-not-found", extra={"available": False})
        _emit(payload, args.json_out)
        return code

    sid, res, err_payload, code = _open_session(cli, args.project, args.timeout)
    if err_payload is not None:
        _emit(err_payload, args.json_out)
        return code

    payload: Dict[str, Any] = {
        "ok": True,
        "sessionId": sid,
        "cli": _base(cli),
        "elapsed_s": round(res.duration, 3),
    }
    _emit(payload, args.json_out)
    return 0


def _close_session(cli: str, sid: str, timeout: int) -> Dict[str, Any]:
    """幂等关闭 session；已关闭 / 不存在都视为成功清理。

    返回 ``closed`` 表示是否确认关闭；关闭自身失败只记录，不向调用方抛。
    """
    res = _run(cli, ["session", "close", "--session", sid, "--destroy"], timeout)
    env, _ = _parse_envelope(res.stdout)
    closed = (not res.timed_out) and (env is None or bool(env.get("ok", True)))
    info: Dict[str, Any] = {
        "ok": closed,
        "sessionId": sid,
        "closed": closed,
        "timed_out": res.timed_out,
    }
    tail = (res.stderr or res.stdout).strip()
    if tail:
        info["stderr_tail"] = _tail(tail)
    return info


def cmd_close(args: argparse.Namespace) -> int:
    cli = _resolve_cli(args.cli)
    if not cli:
        payload, code = _fail("cli-not-found")
        _emit(payload, args.json_out)
        return code
    info = _close_session(cli, args.session, args.timeout)
    _emit(info, args.json_out)
    return 0


def _check_value_disk(out_dir: Path, declared_files: Dict[str, Any]
                      ) -> List[str]:
    """复核 invoke 信封 ``value.files`` 与磁盘落盘一致。

    - 声明了但磁盘缺失 → 记不符；
    - ``pad-truth.json``：对比 ``value.files`` 焊盘数、文件内 ``padCount`` 与
      解析出的 ``pads`` 条数；
    - 其余文件：对比声明字节数与磁盘实际大小。
    返回不符项列表；空列表表示一致。
    """
    mismatches: List[str] = []
    if not isinstance(declared_files, dict):
        return ["value.files: 不是对象"]

    for rel, declared in declared_files.items():
        path = out_dir / rel
        if not path.is_file():
            mismatches.append(f"{rel}: 信封声明但磁盘缺失")
            continue
        if rel == "pad-truth.json":
            try:
                truth = json.loads(path.read_text(encoding="utf-8"))
            except Exception as exc:
                mismatches.append(f"pad-truth.json: 解析失败 {type(exc).__name__}")
                continue
            pads = truth.get("pads") or []
            actual = len(pads)
            declared_count = truth.get("padCount")
            if isinstance(declared_count, int) and declared_count != actual:
                mismatches.append(
                    f"pad-truth.json: padCount={declared_count} 与 pads={actual} 不符")
            if isinstance(declared, int) and declared != actual:
                mismatches.append(
                    f"pad-truth.json: 信封焊盘数={declared} 与磁盘={actual} 不符")
        else:
            size = path.stat().st_size
            if (isinstance(declared, (int, float)) and declared > 0
                    and size != declared):
                mismatches.append(
                    f"{rel}: 信封大小={declared} 与磁盘={size} 不符")
    return mismatches


def cmd_export(args: argparse.Namespace) -> int:
    cli = _resolve_cli(args.cli)
    if not cli:
        payload, code = _fail("cli-not-found", extra={"available": False})
        _emit(payload, args.json_out)
        return code

    out_dir = Path(args.out)
    pre_existed = out_dir.exists()
    out_dir.mkdir(parents=True, exist_ok=True)

    session_id: Optional[str] = None
    close_info: Optional[Dict[str, Any]] = None
    payload: Dict[str, Any] = {"ok": False}
    code = 1
    open_duration = 0.0
    failure_reason: Optional[str] = None
    missing: List[str] = []

    try:
        # 1) headless 打开工程
        sid, open_res, err_payload, oc = _open_session(
            cli, args.project, args.timeout)
        if err_payload is not None:
            payload, code = err_payload, oc
            failure_reason = str(payload.get("reason") or "open-failed")
            return code
        session_id = sid
        open_duration = open_res.duration

        # 2) invoke 既有导出脚本（dir 强制带尾斜杠，与 shell 流程同口径）
        args_json = json.dumps({"dir": str(out_dir).rstrip("/") + "/"})
        invoke_args = [
            "invoke", "--session", session_id,
            "--ext-uuid", "eda",
            "--code-file", str(args.export_js or DEFAULT_EXPORT_JS),
            "--args", args_json,
            "--timeout", "300000",
        ]
        res2 = _run(cli, invoke_args, args.invoke_timeout)
        if res2.timed_out:
            payload, code = _fail("invoke-timeout", cli=cli,
                                  stderr_tail=res2.stderr or res2.stdout)
            failure_reason = "invoke-timeout"
            return code

        env2, perr = _parse_envelope(res2.stdout)
        if env2 is None or not env2.get("ok"):
            payload, code = _fail("invoke-ok-false", cli=cli,
                                  stderr_tail=res2.stderr or res2.stdout or perr)
            failure_reason = "invoke-ok-false"
            return code

        # 3) 解包 Gerber zip（存在才解包；缺失记入缺件清单继续复核）
        gerber_zip = out_dir / "gerber.zip"
        if not gerber_zip.is_file():
            missing.append("gerber.zip")
        else:
            gerber_dir = out_dir / "gerber"
            gerber_dir.mkdir(exist_ok=True)
            try:
                with zipfile.ZipFile(gerber_zip) as zf:
                    zf.extractall(gerber_dir)
            except Exception as exc:  # 损坏的 zip 也算缺件失败
                payload, code = _fail("gerber-unpack-error", cli=cli,
                                      stderr_tail=f"{type(exc).__name__}: {exc}")
                failure_reason = "gerber-unpack-error"
                return code

        # 4) 必需文件存在性 / 非空复核
        missing += [
            rel for rel in REQUIRED_FILES
            if not (out_dir / rel).is_file()
            or (out_dir / rel).stat().st_size == 0
        ]
        if missing:
            payload, code = _fail("missing-files", cli=cli,
                                  extra={"missing": missing})
            failure_reason = "missing-files"
            return code

        # 5) value ↔ 磁盘一致性复核：信封成功不等于产物可信
        mismatches = _check_value_disk(
            out_dir, (env2.get("value") or {}).get("files") or {})
        if mismatches:
            payload, code = _fail("value-mismatch", cli=cli,
                                  extra={"mismatches": mismatches})
            failure_reason = "value-mismatch"
            return code

        files = sorted(
            p.relative_to(out_dir).as_posix()
            for p in out_dir.rglob("*") if p.is_file()
        )
        payload = {
            "ok": True,
            "out": out_dir.name,
            "files": files,
            "sessionId": session_id,
            "elapsed_s": round(open_duration + res2.duration, 3),
        }
        code = 0
        return code
    finally:
        # 异常路径也必须关闭自己开的 session；关闭结果统一记入信封。
        if session_id:
            close_info = _close_session(cli, session_id, args.timeout)
        # close 失败不掩盖原始错误：只把 close 的尾部错误并入 stderr_tail。
        if close_info is not None and not close_info.get("closed"):
            close_tail = close_info.get("stderr_tail") or ""
            if close_tail:
                merged = (str(payload.get("stderr_tail") or "")
                          + "\n[session-close] " + close_tail).strip()
                payload["stderr_tail"] = _tail(merged)
        payload["session_close"] = close_info

        # 不产出空包：本次新建的失败目录整体清掉；预置目录留 .failed 标记，
        # 不写出看似成功的 review / 产物。
        if code != 0:
            if not pre_existed:
                shutil.rmtree(out_dir, ignore_errors=True)
            elif out_dir.is_dir():
                marker = {
                    "ok": False,
                    "reason": failure_reason,
                    "missing": missing,
                    "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                }
                (out_dir / FAILED_MARKER).write_text(
                    json.dumps(marker, ensure_ascii=False) + "\n",
                    encoding="utf-8")
        _emit(payload, args.json_out)


def cmd_inspect(args: argparse.Namespace) -> int:
    project = Path(args.project)
    warnings: List[str] = []

    if project.is_file() and project.suffix == ".eprj3":
        root = project.parent
        index_file: Optional[Path] = project
    elif project.is_dir():
        idx = sorted(project.glob("*.eprj3"))
        root = project
        index_file = idx[0] if idx else None
        if index_file is None:
            warnings.append("no-eprj3-index")
    else:
        payload, code = _fail("project-not-found",
                              extra={"project": _base(str(project))})
        _emit(payload, args.json_out)
        return code

    if index_file is not None and index_file.suffix == ".eprj2":
        warnings.append("legacy-eprj2-sqlite-unsupported")

    profile: Dict[str, Any] = {}
    if index_file is not None and index_file.is_file():
        try:
            data = json.loads(index_file.read_text(encoding="utf-8"))
            profile = data.get("profile") or {}
        except Exception as exc:
            warnings.append(f"index-parse-error: {type(exc).__name__}")

    # 原理图：sch/<图名>/<页>.esch2 + <图名>.ecfg + <图名>.evar
    schematics: List[Dict[str, Any]] = []
    sch_dir = root / "sch"
    if sch_dir.is_dir():
        for sch in sorted(p for p in sch_dir.iterdir() if p.is_dir()):
            pages = sorted(p.name for p in sch.glob("*.esch2"))
            ecfg = next((p.name for p in sch.glob("*.ecfg")), None)
            evar = next((p.name for p in sch.glob("*.evar")), None)
            schematics.append({
                "name": sch.name,
                "pages": pages,
                "ecfg": ecfg,
                "evar": evar,
            })
    else:
        warnings.append("sch-dir-missing")

    # PCB：pcb/<PCB>.epcb2
    pcb_dir = root / "pcb"
    if pcb_dir.is_dir():
        pcbs = sorted(p.name for p in pcb_dir.glob("*.epcb2"))
    else:
        pcbs = []
        warnings.append("pcb-dir-missing")

    # 拼板：panel/*.epan2
    panel_dir = root / "panel"
    if panel_dir.is_dir():
        panels = sorted(p.name for p in panel_dir.glob("*.epan2"))
    else:
        panels = []
        warnings.append("panel-dir-missing")

    # 索引里登记但落盘缺失的，记入警告（不改动工程文件）。
    for kind, profile_key, found in (
        ("schematic", "schematics", {s["name"] for s in schematics}),
        ("pcb", "pcbs", {Path(n).stem for n in pcbs}),
        ("panel", "panels", {Path(n).stem for n in panels}),
    ):
        for entry in (profile.get(profile_key) or {}).values():
            title = entry.get("title") or entry.get("name")
            if title and title not in found:
                warnings.append(f"{kind}-registered-not-on-disk:{title}")

    counts = {
        "schematics": len(schematics),
        "sheets": sum(len(s["pages"]) for s in schematics),
        "pcbs": len(pcbs),
        "panels": len(panels),
    }

    payload = {
        "ok": True,
        "index": index_file.name if index_file else None,
        "schematics": schematics,
        "pcbs": pcbs,
        "panels": panels,
        "counts": counts,
        "warnings": warnings,
    }
    _emit(payload, args.json_out)
    return 0


def cmd_coverage(args: argparse.Namespace) -> int:
    path = Path(args.pad_truth)
    if not path.is_file():
        payload, code = _fail("pad-truth-not-found",
                             extra={"pad_truth": _base(str(path))})
        _emit(payload, args.json_out)
        return code

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        payload, code = _fail("pad-truth-parse-error",
                              stderr_tail=f"{type(exc).__name__}: {exc}")
        _emit(payload, args.json_out)
        return code

    pads = data.get("pads") or []
    actual = len(pads)
    declared_raw = data.get("padCount")
    declared = int(declared_raw) if declared_raw is not None else actual
    ratio = (actual / declared) if declared > 0 else 0.0

    payload = {
        "ok": True,
        "declared": declared,
        "actual": actual,
        "ratio": round(ratio, 6),
    }
    _emit(payload, args.json_out)
    return 0


# --------------------------------------------------------------------------- #
# 参数装配
# --------------------------------------------------------------------------- #

def _add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--json-out", help="可选：把同一行 JSON 额外落盘到该路径")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tools.jlc", description="JLCEDA CLI 适配层")
    sub = parser.add_subparsers(dest="command", required=True)

    p_probe = sub.add_parser("probe", help="探测 CLI 版本 / 可用性")
    p_probe.add_argument("--cli", default="auto", help="CLI 路径或 auto")
    p_probe.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    _add_common(p_probe)
    p_probe.set_defaults(func=cmd_probe)

    p_open = sub.add_parser("open", help="headless 打开工程，返回 sessionId")
    p_open.add_argument("--project", required=True)
    p_open.add_argument("--cli", default="auto")
    p_open.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    _add_common(p_open)
    p_open.set_defaults(func=cmd_open)

    p_export = sub.add_parser("export", help="导出生产包并核对必需文件")
    p_export.add_argument("--project", required=True)
    p_export.add_argument("--out", required=True)
    p_export.add_argument("--cli", default="auto")
    p_export.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    p_export.add_argument("--export-js", default=None,
                          help="覆盖默认 scripts/export.js（测试 / 自定义场景）")
    p_export.add_argument("--invoke-timeout", type=int, default=EXPORT_TIMEOUT,
                          help="invoke 单步超时（秒），默认 300")
    _add_common(p_export)
    p_export.set_defaults(func=cmd_export)

    p_close = sub.add_parser("close", help="幂等关闭 session")
    p_close.add_argument("--session", required=True)
    p_close.add_argument("--cli", default="auto")
    p_close.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    _add_common(p_close)
    p_close.set_defaults(func=cmd_close)

    p_inspect = sub.add_parser("inspect-eprj3", help="只读解析 .eprj3 工程结构")
    p_inspect.add_argument("--project", required=True)
    _add_common(p_inspect)
    p_inspect.set_defaults(func=cmd_inspect)

    p_cov = sub.add_parser("coverage", help="pad-truth 声明 / 实际焊盘覆盖率")
    p_cov.add_argument("--pad-truth", required=True)
    _add_common(p_cov)
    p_cov.set_defaults(func=cmd_coverage)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print(json.dumps({"ok": False, "reason": "interrupted"},
                         ensure_ascii=False), file=sys.stderr)
        return 130
    except Exception as exc:  # 兜底：异常也走 JSON 信封 + 非 0
        payload, code = _fail("adapter-exception",
                              stderr_tail=f"{type(exc).__name__}: {exc}")
        _emit(payload, None)
        return code


if __name__ == "__main__":
    raise SystemExit(main())
