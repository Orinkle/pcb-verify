"""cli/pipeline.py —— 六步薄 runner：project → export → L0 → 解释 → 校验 → 报告。

只做编排，不重写任何一段判定逻辑：

1. **project**：``python3 -m tools.jlc.cli inspect-eprj3`` 只读解析工程结构；
2. **export**：``python3 -m tools.jlc.cli export`` 走真实 CLI 导出生产包
   （WSL / 无客户端时如实记 ``blocked``，有预置包就降级用它，不伪造导出）；
3. **L0**：``python3 -m kernel.cli`` 出 findings / verdict / run-manifest；
4. **解释**：``cli.explain`` 只追加 L1 定级与 L2 归因，不改 code / evidence / verdict；
5. **校验**：``python3 -m agents.validate`` 首轮两道（L1、L2）；``--rounds 2|3``
   时追加复审轮，每轮修订产物落 ``round<k>/`` 子目录，校验器带
   ``--round k``，复审可开 ``--diff-only --changed-ids``；
6. **报告**：写 ``report.md`` 与 ``run.json``，口径与 ``cli/pcb_verify.py report`` 一致。

退出码：带 ``--case`` 时 0 = 结果符合 case 期望（含预期的缺陷 / 真值不足）；
不符或任一步 failed 为 1；不带 ``--case`` 时按 L0 语义 0 / 2 / 3 透传。

多轮审核边界：第 2/3 轮的修订产物由上游 fixer / 复审环节产出；runner 只负责
校验已经落盘的产物。输入缺失时该轮记 ``skipped`` 并写明原因，不静默通过、
不伪造成已复审。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from cli.explain import (
    EXPLAINER_MODEL,
    ExplainError,
    build_l1,
    build_l2,
    model_attributions,
    rule_attributions,
    strip_fence,
)
from eval.run_all import load_case
from kernel.policy import load_policy

REPO_ROOT = Path(__file__).resolve().parent.parent
PYTHON = sys.executable

EXPORT_TIMEOUT = 900       # 真实导出：open + invoke，给足余量
INSPECT_TIMEOUT = 120
L0_TIMEOUT = 900
VALIDATE_TIMEOUT = 120

STEP_ORDER = ("project", "export", "l0", "explain", "validate", "report")

# B2-07：rev3_jlc 走 kernel.runner 四维度切片分支；其余 case 路径逐字不变。
RUNNER_CASE_ID = "rev3_jlc"

# pipeline 状态口径（与 kernel verdict 分开记，互不覆盖）。
STATUS_EQUIVALENT = "equivalent"
STATUS_DEFECT = "defect"
STATUS_BLOCKED_BY_TRUTH = "blocked_by_truth"
STATUS_BLOCKED = "blocked"
STATUS_EXPORTED = "exported"   # 只跑导出阶段（Windows 侧）；核验在 WSL 侧复跑
STATUS_UNKNOWN = "unknown"


@dataclass
class Step:
    """一步的执行留痕；``status`` 只取 ok / skipped / failed。"""

    name: str
    status: str = "skipped"
    detail: str = ""
    exit_code: Optional[int] = None
    evidence: Optional[str] = None


@dataclass
class RunResult:
    case_id: str
    status: str = STATUS_UNKNOWN
    l0_verdict: str = ""
    l0_exit_code: Optional[int] = None
    steps: List[Step] = field(default_factory=list)
    explainer: Dict[str, Any] = field(default_factory=dict)
    finding_codes: List[str] = field(default_factory=list)

    def step(self, name: str) -> Step:
        for s in self.steps:
            if s.name == name:
                return s
        raise KeyError(name)

    def failed(self) -> List[Step]:
        return [s for s in self.steps if s.status == "failed"]


# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _expand(value: Optional[str]) -> Optional[str]:
    """展开 ``${VAR}``；变量未设置时返回原串，由调用方判 blocked。"""
    if not value:
        return value
    out = os.path.expandvars(value)
    return out


def _unresolved(path: Optional[str]) -> bool:
    return bool(path) and "$" in str(path)


def _abs(path: str) -> str:
    p = Path(path)
    return str(p if p.is_absolute() else (REPO_ROOT / p))


def _run(cmd: Sequence[str], timeout: int) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            list(cmd), cwd=str(REPO_ROOT), capture_output=True, text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            list(cmd), 124, "", f"[pipeline] 子进程超时（{timeout}s）已终止")


def _last_json(text: str) -> Optional[Dict[str, Any]]:
    for line in reversed((text or "").strip().splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    return None


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")


def _read_json_list(path: Path) -> Optional[List[Dict[str, Any]]]:
    """读取 findings JSON 列表；文件缺失 / 损坏 / 非列表时返回 None。"""
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, list) else None


def _diff_changed_ids(prev: List[Dict[str, Any]],
                      updated: List[Dict[str, Any]]) -> List[str]:
    """比对新旧快照，返回字段发生变化的 finding_id 清单（排序去重）。"""
    prev_by_id = {str(item.get("finding_id")): item for item in prev}
    changed: List[str] = []
    for item in updated:
        fid = str(item.get("finding_id"))
        before = prev_by_id.get(fid)
        if json.dumps(item, sort_keys=True, ensure_ascii=False) != json.dumps(
                before, sort_keys=True, ensure_ascii=False):
            changed.append(fid)
    return sorted(set(changed))


def gate_status(verdict: Dict[str, Any]) -> str:
    """把 L0 verdict 翻成 pipeline 状态；真值不足优先于缺陷。"""
    v = verdict.get("verdict")
    checks = {c.get("id"): c for c in verdict.get("checks") or []}
    coverage = (checks.get("pad_truth_coverage") or {}).get("status")
    if v in ("blocked", "unsupported"):
        return STATUS_BLOCKED
    if coverage == "fail":
        # 真值只覆盖一小撮焊盘时，任何"板级结论"都不成立。
        return STATUS_BLOCKED_BY_TRUTH
    if v == "not_equivalent":
        return STATUS_DEFECT
    if v == "equivalent":
        return STATUS_EQUIVALENT
    return STATUS_UNKNOWN


def _coords(finding: Dict[str, Any], limit: int = 2) -> str:
    coords = (finding.get("evidence") or {}).get("coordinates_mm") or []
    seen: List[str] = []
    for c in coords:
        point = f"({c['x']:.3f},{c['y']:.3f})"
        if point not in seen:
            seen.append(point)
    text = " ".join(seen[:limit])
    if len(seen) > limit:
        text += f" …共{len(seen)}点"
    return text


# ---------------------------------------------------------------------------
# 六步
# ---------------------------------------------------------------------------


def step_project(case: Dict[str, Any], out: Path, result: RunResult) -> Optional[str]:
    project = _expand(case.get("project"))
    if not project:
        result.steps.append(Step("project", "skipped", "case 未给工程目录"))
        return None
    if _unresolved(project):
        result.steps.append(Step("project", "failed",
                                 "工程路径的环境变量未设置，不猜路径"))
        return None
    project_path = _abs(project)
    proc = _run([PYTHON, "-m", "tools.jlc.cli", "inspect-eprj3",
                 "--project", project_path], INSPECT_TIMEOUT)
    payload = _last_json(proc.stdout)
    _write_json(out / "project.json", payload or {"ok": False,
                                                  "stderr": proc.stderr[-2000:]})
    if proc.returncode != 0 or not payload or not payload.get("ok"):
        result.steps.append(Step("project", "failed",
                                 f"inspect-eprj3 rc={proc.returncode}",
                                 proc.returncode, "project.json"))
        return None
    counts = payload.get("counts") or {}
    detail = (f"{payload.get('index')}："
              f"{counts.get('schematics', 0)} 图 / {counts.get('sheets', 0)} 页 / "
              f"{counts.get('pcbs', 0)} PCB")
    if payload.get("warnings"):
        detail += f"，{len(payload['warnings'])} 条警告"
    result.steps.append(Step("project", "ok", detail, proc.returncode, "project.json"))
    return project_path


def step_export(case: Dict[str, Any], project: Optional[str],
                out: Path, result: RunResult) -> Dict[str, Optional[str]]:
    """尝试真实导出；不可用时回落到 case 自带的生产包（如实记 blocked）。"""
    packaged = {
        "package": _expand(case.get("package")),
        "truth": _expand(case.get("truth")),
        "pad_truth": _expand(case.get("pad_truth")),
    }
    want_export = bool(case.get("export")) and bool(project)
    if not want_export:
        result.steps.append(Step(
            "export", "skipped",
            "case 未要求导出，使用预置生产包" if packaged["package"] else "未给生产包"))
        return packaged

    export_dir = out / "package"
    proc = _run([PYTHON, "-m", "tools.jlc.cli", "export",
                 "--project", project, "--out", str(export_dir)],
                EXPORT_TIMEOUT)
    payload = _last_json(proc.stdout) or {"ok": False}
    _write_json(out / "export.json", payload)

    if proc.returncode == 0 and payload.get("ok"):
        files = payload.get("files") or []
        result.steps.append(Step(
            "export", "ok",
            f"真实导出 {len(files)} 个文件；session 已关闭",
            proc.returncode, "package/"))
        return {
            "package": str(export_dir),
            "truth": str(export_dir / "netlist.net"),
            "pad_truth": str(export_dir / "pad-truth.json"),
        }

    reason = payload.get("reason") or f"rc={proc.returncode}"
    if packaged["package"] and not _unresolved(packaged["package"]):
        result.steps.append(Step(
            "export", "skipped",
            f"CLI 导出不可用（{reason}），改用预置生产包；本轮不代表真实导出",
            proc.returncode, "export.json"))
        return packaged

    result.steps.append(Step(
        "export", "failed",
        f"CLI 导出失败（{reason}）且无预置生产包", proc.returncode, "export.json"))
    return packaged


def step_l0(package: Optional[str], truth: Optional[str],
            pad_truth: Optional[str], out: Path,
            result: RunResult) -> Optional[Dict[str, Any]]:
    if not package or _unresolved(package):
        result.steps.append(Step("l0", "failed",
                                 "生产包路径缺失或环境变量未设置"))
        return None
    package_path = _abs(package)
    if not Path(package_path).is_dir():
        result.steps.append(Step("l0", "failed", f"生产包目录不存在：{package}"))
        return None

    l0_out = out / "l0"
    cmd = [PYTHON, "-m", "kernel.cli", "--package", package_path,
           "--out", str(l0_out)]
    for flag, value in (("--truth", truth), ("--pad-truth", pad_truth)):
        if value and not _unresolved(value):
            candidate = Path(_abs(value))
            if candidate.is_file() and candidate.stat().st_size > 0:
                cmd += [flag, str(candidate)]
    proc = _run(cmd, L0_TIMEOUT)
    (out / "l0.stdout.log").write_text(proc.stdout or "", encoding="utf-8")
    (out / "l0.stderr.log").write_text(proc.stderr or "", encoding="utf-8")

    verdict_path = l0_out / "verdict.json"
    if not verdict_path.is_file():
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()
        hint = tail[-1] if tail else "无输出"
        result.steps.append(Step("l0", "failed",
                                 f"内核未产出 verdict.json（rc={proc.returncode}）：{hint}",
                                 proc.returncode, "l0/"))
        return None

    verdict = json.loads(verdict_path.read_text(encoding="utf-8"))
    result.l0_verdict = str(verdict.get("verdict"))
    result.l0_exit_code = proc.returncode
    result.status = gate_status(verdict)
    findings_path = l0_out / "findings.json"
    if findings_path.is_file():
        result.finding_codes = sorted({
            str(f.get("code"))
            for f in json.loads(findings_path.read_text(encoding="utf-8"))
        })
    total = (verdict.get("findings") or {}).get("total")
    result.steps.append(Step(
        "l0", "ok",
        f"verdict={verdict.get('verdict')} blockers={verdict.get('blockers')} "
        f"findings={total} input_mode={verdict.get('input_mode')}",
        proc.returncode, "l0/"))
    return verdict


def step_explain(verdict: Dict[str, Any], out: Path, result: RunResult,
                 *, mode: str, provider_name: str, model: str) -> None:
    findings_path = out / "l0" / "findings.json"
    findings = (json.loads(findings_path.read_text(encoding="utf-8"))
                if findings_path.is_file() else [])
    policy = load_policy(None)

    l1 = build_l1(findings, policy=policy,
                  provider=provider_name if mode == "model" else "rules",
                  model=model if mode == "model" else EXPLAINER_MODEL)
    _write_json(out / "l1.json", l1)
    result.explainer = {
        "mode": mode,
        "provider": provider_name if mode == "model" else "rules",
        "model": model if mode == "model" else EXPLAINER_MODEL,
        "findings": len(l1),
    }
    if not findings:
        _write_json(out / "l2.json", [])
        result.steps.append(Step("explain", "ok",
                                 "无 findings，L1/L2 为空，不需要解释",
                                 0, "l1.json"))
        return

    if mode == "model":
        try:
            attributions = model_attributions(l1, provider_name=provider_name,
                                              model=model)
        except ExplainError as exc:
            result.steps.append(Step("explain", "failed",
                                     f"模型解释失败：{exc}；L1 已保留，L2 未生成",
                                     None, "l1.json"))
            return
        note = f"模型解释 {len(attributions)} 条"
    else:
        attributions = rule_attributions(l1)
        note = f"规则解释 {len(attributions)} 条（离线可复现）"

    l2 = build_l2(l1, attributions)
    _write_json(out / "l2.json", l2)
    result.steps.append(Step("explain", "ok", note, 0, "l2.json"))


def _validate_layer(*, findings: Path, updated: Path, round_no: int, layer: str,
                    diff_only: bool,
                    changed_ids: Sequence[str]) -> subprocess.CompletedProcess:
    """透传 agents.validate 校验一层；复审轮按需带 --diff-only / --changed-ids。"""
    cmd = [PYTHON, "-m", "agents.validate",
           "--findings", str(findings), "--updated", str(updated),
           "--round", str(round_no), f"--{layer}"]
    if diff_only:
        cmd += ["--diff-only", "--changed-ids", ",".join(changed_ids)]
    return _run(cmd, VALIDATE_TIMEOUT)


def _validate_review_round(out: Path, result: RunResult, round_no: int, *,
                           diff_only: bool, changed_ids: str) -> None:
    """第 2/3 轮复审：校验 ``round<k>/`` 下的修订产物；缺失即 skipped 留痕。"""
    round_dir = out / f"round{round_no}"
    l1_path = round_dir / "l1.json"
    l2_path = round_dir / "l2.json"
    prev_l1 = (out / "l1.json" if round_no == 2
               else round_dir.parent / f"round{round_no - 1}" / "l1.json")

    explicit_ids = [x.strip() for x in changed_ids.split(",") if x.strip()]
    logs: List[str] = []
    status_detail: List[str] = []
    ran = False
    ok = True

    # ---- L1 复审：相对上一轮 L1 快照 ----
    if not l1_path.is_file():
        reason = (f"round {round_no} L1 产物缺失："
                  f"{l1_path.relative_to(out)}（第 2/3 轮修订上游尚未接入，"
                  "不伪造通过）")
        logs.append(f"[round{round_no}/L1] skipped：{reason}")
        status_detail.append("L1 缺失")
    else:
        prev_l1_list = _read_json_list(prev_l1) or []
        updated_l1 = _read_json_list(l1_path) or []
        ids = explicit_ids or _diff_changed_ids(prev_l1_list, updated_l1)
        proc = _validate_layer(findings=prev_l1, updated=l1_path,
                               round_no=round_no, layer="l1",
                               diff_only=diff_only, changed_ids=ids)
        ran = True
        logs.append(
            f"[round{round_no}/L1] rc={proc.returncode} "
            f"diff_only={diff_only} changed_ids={','.join(ids) or '—'}\n"
            f"{proc.stdout}{proc.stderr}")
        if proc.returncode != 0:
            ok = False
            status_detail.append("L1 被拒")
        else:
            status_detail.append("L1 通过")

    # ---- L2 复审：相对本轮 L1（缺本轮 L1 时回退上一轮 L1 快照） ----
    if not l2_path.is_file():
        reason = (f"round {round_no} L2 产物缺失："
                  f"{l2_path.relative_to(out)}（第 2/3 轮修订上游尚未接入，"
                  "不伪造通过）")
        logs.append(f"[round{round_no}/L2] skipped：{reason}")
        status_detail.append("L2 缺失")
    else:
        prev_l2 = l1_path if l1_path.is_file() else prev_l1
        prev_l2_list = _read_json_list(prev_l2) or []
        updated_l2 = _read_json_list(l2_path) or []
        ids = explicit_ids or _diff_changed_ids(prev_l2_list, updated_l2)
        proc = _validate_layer(findings=prev_l2, updated=l2_path,
                               round_no=round_no, layer="l2",
                               diff_only=diff_only, changed_ids=ids)
        ran = True
        logs.append(
            f"[round{round_no}/L2] rc={proc.returncode} "
            f"diff_only={diff_only} changed_ids={','.join(ids) or '—'}\n"
            f"{proc.stdout}{proc.stderr}")
        if proc.returncode != 0:
            ok = False
            status_detail.append("L2 被拒")
        else:
            status_detail.append("L2 通过")

    round_dir.mkdir(parents=True, exist_ok=True)
    (round_dir / "validate.log").write_text("\n".join(logs), encoding="utf-8")

    if not ran:
        result.steps.append(Step(
            f"validate-round{round_no}", "skipped",
            f"round {round_no} 复审输入缺失：" + "；".join(status_detail) +
            "（修订上游尚未接入）", None,
            f"round{round_no}/validate.log"))
        return

    result.steps.append(Step(
        f"validate-round{round_no}", "ok" if ok else "failed",
        f"round {round_no} 复审：" + "，".join(status_detail) +
        ("（diff-only）" if diff_only else ""),
        0 if ok else 1, f"round{round_no}/validate.log"))


def step_validate(out: Path, result: RunResult, *,
                 rounds: int = 1, diff_only: bool = False,
                 changed_ids: str = "") -> None:
    l1_path = out / "l1.json"
    l2_path = out / "l2.json"
    logs: List[str] = []
    ok = True

    if not l1_path.is_file():
        result.steps.append(Step("validate", "failed", "缺 l1.json"))
        return

    # L1 相对 L0 校验（首轮，口径与历史版本一致）
    proc1 = _run([PYTHON, "-m", "agents.validate",
                  "--findings", str(out / "l0" / "findings.json"),
                  "--updated", str(l1_path), "--round", "1", "--l1"],
                 VALIDATE_TIMEOUT)
    logs.append(f"[L1] rc={proc1.returncode}\n{proc1.stdout}{proc1.stderr}")
    if proc1.returncode != 0:
        ok = False

    # L2 相对 L1 校验（首轮）
    if l2_path.is_file():
        proc2 = _run([PYTHON, "-m", "agents.validate",
                      "--findings", str(l1_path),
                      "--updated", str(l2_path), "--round", "1", "--l2"],
                     VALIDATE_TIMEOUT)
        logs.append(f"[L2] rc={proc2.returncode}\n{proc2.stdout}{proc2.stderr}")
        if proc2.returncode != 0:
            ok = False
    else:
        logs.append("[L2] skipped：无 l2.json（解释步骤未完成）")

    (out / "validate.log").write_text("\n".join(logs), encoding="utf-8")
    result.steps.append(Step(
        "validate", "ok" if ok else "failed",
        "L1 / L2 越权校验通过" if ok else "校验器拒绝：见 validate.log",
        0 if ok else 1, "validate.log"))

    for round_no in range(2, rounds + 1):
        _validate_review_round(out, result, round_no,
                                diff_only=diff_only, changed_ids=changed_ids)


def step_report(case: Dict[str, Any], out: Path, result: RunResult,
                verdict: Optional[Dict[str, Any]]) -> None:
    l2_path = out / "l2.json"
    l2 = (json.loads(l2_path.read_text(encoding="utf-8"))
          if l2_path.is_file() else [])

    result.steps.append(Step(
        "report", "ok",
        "report.md（六步留痕 / 五项检查 / 缺陷与解释 / 边界）", 0, "report.md"))

    lines: List[str] = []
    lines.append(f"# pcb-verify 评审报告：{result.case_id}")
    lines.append("")
    lines.append(f"- 生成时间：{_now()}")
    lines.append(f"- 流水线状态：**{result.status}**")
    if verdict is not None:
        lines.append(f"- L0 verdict：`{verdict.get('verdict')}`"
                     f"（blockers {verdict.get('blockers')}，"
                     f"findings {(verdict.get('findings') or {}).get('total')}，"
                     f"input_mode {verdict.get('input_mode')}，"
                     f"policy {verdict.get('policy_version')}）")
    lines.append(f"- 解释层：{result.explainer.get('mode', 'n/a')}"
                 f" / {result.explainer.get('model', 'n/a')}")
    lines.append("")

    lines.append("## 六步留痕")
    lines.append("| 步骤 | 状态 | 说明 |")
    lines.append("|---|---|---|")
    for step in result.steps:
        lines.append(f"| {step.name} | {step.status} | {step.detail} |")
    lines.append("")

    if verdict is not None:
        lines.append("## 五项检查")
        lines.append("| 检查 | 状态 | 说明 |")
        lines.append("|---|---|---|")
        for check in verdict.get("checks") or []:
            detail = str(check.get("detail") or "")
            if len(detail) > 140:
                detail = detail[:137] + "…"
            lines.append(f"| {check.get('id')} | {check.get('status')} "
                         f"| {detail} |")
        lines.append("")

    lines.append("## 缺陷与解释")
    if l2:
        lines.append("| ID | code | 严重度 | 层 | 坐标 | 根因 | 修法方向 |")
        lines.append("|---|---|---|---|---|---|---|")
        for f in l2:
            lines.append(
                f"| {f.get('finding_id')} | {f.get('code')} "
                f"| {f.get('severity')} | {f.get('layer')} "
                f"| {_coords(f) or '—'} "
                f"| {f.get('attribution', '')} "
                f"| {f.get('suggested_fix', '')} |")
    elif verdict is not None and \
            (verdict.get("findings") or {}).get("total") == 0:
        lines.append("无缺陷记录，五项检查全通过。")
    elif result.status == STATUS_EXPORTED:
        lines.append("本阶段只做导出：生产包在 `package/`（含 netlist / BOM / Gerber / "
                     "PNP / pad-truth）。")
        lines.append("")
        lines.append("> 核验需在 WSL / POSIX 侧对 `package/` 复跑：kernel 依赖标准库 "
                     "`resource` / `os.uname`，Windows 原生 Python 无法执行 L0。"
                     "这不是失败，是分工。")
    else:
        lines.append("本次没有可用的解释产物（解释步骤未完成），"
                     "L0 findings 请直接看 `l0/findings.json`。")
    lines.append("")

    if result.status == STATUS_BLOCKED_BY_TRUTH:
        lines.append("> **结论受真值限制（blocked_by_truth）**：pad-truth 覆盖率低于 0.99，"
                     "只能证明被抽样焊盘，不能外推整板；不要当成\"全板核验通过\"。")
        if verdict is not None and verdict.get("verdict") == "not_equivalent":
            lines.append(">")
            lines.append("> 上表 `not_equivalent` 同样建立在未被覆盖的样本上："
                         "真值补齐之前，它不能作为板级缺陷结论，只能作为待核线索。")
        lines.append("")
    if result.status == STATUS_DEFECT:
        lines.append("> **存在阻塞级缺陷**：按当前策略 mode=observe 只报告不阻塞退出码，"
                     "但不等于可以下单。")
        lines.append("")

    lines.append("## 口径与边界")
    lines.append("")
    lines.append("- 等价性由 L0 确定性内核单点判定；L1/L2 只追加解释，"
                 "不改 `code` / `evidence` / `detector` / `verdict`。")
    lines.append("- 核验通过不等于可投产：回流路径、铺铜实际填充、阻抗 / SI-PI / EMC、"
                 "3D 干涉、装配空间仍须人工与客户端复核。")
    lines.append("- 修法建议只给方向，不代改铜皮 / 走线 / 原理图 / BOM。")
    lines.append("")

    report_path = out / "report.md"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------


def _run_runner_case(case: Dict[str, Any], out_dir: Path) -> RunResult:
    """B2-07 ``rev3_jlc`` 专用分支：走 ``kernel.runner`` 四维度切片。

    只对 ``id == "rev3_jlc"`` 触发；其它 case 仍走 :func:`run_case` 六步流水线。
    本分支不调用 ``lceda-pro`` / 导出 CLI，不产生 L1/L2 越权解释；零会话依赖。
    """
    from kernel.runner import run as runner_run  # 延迟导入：默认路径不加载 runner

    out_dir.mkdir(parents=True, exist_ok=True)
    result = RunResult(case_id=str(case.get("id") or RUNNER_CASE_ID))
    started_at = _now()
    t0 = time.perf_counter()

    package = _expand(case.get("package"))
    truth = _expand(case.get("truth"))
    pad_truth = _expand(case.get("pad_truth"))
    project = _expand(case.get("project"))

    def _resolved(value: Optional[str]) -> Optional[Path]:
        if value and not _unresolved(value):
            return Path(_abs(value))
        return None

    # project：rev3 无 .eprj3 工程，记 skipped。
    result.steps.append(Step("project", "skipped", "case 未给工程目录（rev3 切片）"))
    # export：export=false，使用预置生产包，记 skipped。
    result.steps.append(Step("export", "skipped", "case 未要求导出，使用预置生产包"))

    runner_result = runner_run(
        _resolved(package), _resolved(truth), _resolved(pad_truth),
        _resolved(project), out_dir,
    )
    report = runner_result["report"]
    result.status = runner_result["status"]
    result.l0_verdict = runner_result["report_status"]
    result.finding_codes = list(runner_result["finding_codes"])

    if runner_result["report_errors"]:
        result.steps.append(Step(
            "l0", "failed",
            f"runner 报告 schema 自检未过：{runner_result['report_errors']}",
            1, "runner-report.json"))
    else:
        dim_summary = ", ".join(
            f"{dim}={part['state']}" for dim, part in report["dimensions"].items())
        result.steps.append(Step(
            "l0", "ok",
            f"runner 四维度切片完成：{dim_summary}；"
            f"duration={runner_result['duration_s']}s；codes={result.finding_codes}",
            0, "runner-report.json"))

    result.steps.append(Step("explain", "skipped", "runner 切片不出 L1/L2 解释"))
    result.steps.append(Step("validate", "skipped", "无 L1/L2 可校验"))
    result.steps.append(Step(
        "report", "ok", "runner-report.json（四维度分区 / 无综合总分）",
        0, "runner-report.json"))

    lines = [f"# pcb-verify runner 切片报告：{result.case_id}", "",
             f"- 生成时间：{_now()}",
             f"- 流水线状态：**{result.status}**",
             "- 分区状态：" + ", ".join(
                 f"{dim}={part['state']}"
                 for dim, part in report["dimensions"].items()),
             "",
             "## 四维度分区",
             "| 维度 | 状态 | 原因码 |",
             "|---|---|---|"]
    for dim, part in report["dimensions"].items():
        lines.append(f"| {dim} | {part['state']} | {part['reason_counts']} |")
    lines.append("")
    (out_dir / "report.md").write_text("\n".join(lines) + "\n",
                                       encoding="utf-8", newline="\n")

    manifest = {
        "schema": "pipeline-run/1",
        "case": case,
        "started_at": started_at,
        "finished_at": _now(),
        "duration_s": round(time.perf_counter() - t0, 3),
        "status": result.status,
        "l0_verdict": result.l0_verdict,
        "l0_exit_code": 0 if not runner_result["report_errors"] else 1,
        "explainer": {"mode": "rules", "provider": "n/a", "model": "n/a",
                      "findings": 0},
        "steps": [asdict(s) for s in result.steps],
        "outputs": {
            name: _sha256(out_dir / name)
            for name in ("runner-report.json", "report.md")
            if (out_dir / name).is_file()
        },
        "python": "%d.%d.%d" % sys.version_info[:3],
    }
    _write_json(out_dir / "run.json", manifest)
    return result


def run_case(case: Dict[str, Any], out_dir: Path, *,
             explain_mode: str = "rules",
             provider_name: str = "deepseek",
             model: str = "deepseek-chat-2026-11",
             export_only: bool = False,
             review_rounds: int = 1,
             diff_only: bool = False,
             changed_ids: str = "") -> RunResult:
    out_dir.mkdir(parents=True, exist_ok=True)
    result = RunResult(case_id=str(case.get("id") or "adhoc"))
    started_at = _now()
    t0 = time.perf_counter()

    # B2-07：rev3_jlc 早返回走 kernel.runner 四维度切片；其余 case 路径逐字不变。
    if str(case.get("id")) == RUNNER_CASE_ID:
        return _run_runner_case(case, out_dir)

    project = step_project(case, out_dir, result)
    source = step_export(case, project, out_dir, result)

    if export_only:
        # kernel 依赖 POSIX（resource / os.uname），Windows 侧只能做导出这一段；
        # 核验由 WSL 侧对 package/ 复跑，不在这里伪造成"已核验"。
        exported = result.step("export").status == "ok"
        result.status = STATUS_EXPORTED if exported else STATUS_BLOCKED
        for name in ("l0", "explain", "validate"):
            result.steps.append(Step(name, "skipped",
                                     "export-only：本阶段不核验，交 WSL 侧复跑"))
        step_report(case, out_dir, result, None)
        _write_json(out_dir / "run.json", {
            "schema": "pipeline-run/1",
            "case": case,
            "started_at": started_at,
            "finished_at": _now(),
            "duration_s": round(time.perf_counter() - t0, 3),
            "status": result.status,
            "export_only": True,
            "steps": [asdict(s) for s in result.steps],
            "python": "%d.%d.%d" % sys.version_info[:3],
        })
        return result

    verdict = step_l0(source["package"], source["truth"], source["pad_truth"],
                      out_dir, result)
    if verdict is not None:
        step_explain(verdict, out_dir, result, mode=explain_mode,
                     provider_name=provider_name, model=model)
        step_validate(out_dir, result, rounds=review_rounds,
                      diff_only=diff_only, changed_ids=changed_ids)
    else:
        result.steps.append(Step("explain", "skipped", "L0 未出结论，不解释"))
        result.steps.append(Step("validate", "skipped", "无 L1/L2 可校验"))
    step_report(case, out_dir, result, verdict)

    manifest = {
        "schema": "pipeline-run/1",
        "case": case,
        "started_at": started_at,
        "finished_at": _now(),
        "duration_s": round(time.perf_counter() - t0, 3),
        "status": result.status,
        "l0_verdict": result.l0_verdict,
        "l0_exit_code": result.l0_exit_code,
        "explainer": result.explainer,
        "steps": [asdict(s) for s in result.steps],
        "outputs": {
            name: _sha256(out_dir / name)
            for name in ("l1.json", "l2.json", "report.md")
            if (out_dir / name).is_file()
        },
        "python": "%d.%d.%d" % sys.version_info[:3],
    }
    if review_rounds > 1:
        manifest["review"] = {
            "rounds": review_rounds,
            "diff_only": diff_only,
            "changed_ids": [x.strip() for x in changed_ids.split(",")
                            if x.strip()],
        }
    _write_json(out_dir / "run.json", manifest)
    return result


def _expectation_ok(case: Dict[str, Any], result: RunResult) -> bool:
    """case 断言：状态一致、目标 code 命中、无计划外 code、没有 failed 步。"""
    expected_status = case.get("expect_status")
    if expected_status and result.status != str(expected_status):
        return False
    expected = list(case.get("expect_codes") or [])
    allowed = set(expected) | set(case.get("allowed_extra") or [])
    actual = set(result.finding_codes)
    if expected and not set(expected).issubset(actual):
        return False
    if any(code not in allowed for code in actual):
        return False
    return not result.failed()


def _verdict_exit_code(result: RunResult) -> int:
    if result.status == STATUS_EQUIVALENT:
        return 0
    if result.status == STATUS_DEFECT:
        return 2
    return 3


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        prog="pcb_verify run",
        description="六步薄 runner：project → export → L0 → 解释 → 校验 → 报告")
    ap.add_argument("--case", help="case yaml（见 cases/）；给定时按期望判定退出码")
    ap.add_argument("--out", required=True, help="本次运行产物目录")
    ap.add_argument("--project", help="临时指定 .eprj3 工程（不带 --case 时）")
    ap.add_argument("--package", help="临时指定生产包（不带 --case 时）")
    ap.add_argument("--truth", help="Protel2 网表")
    ap.add_argument("--pad-truth", dest="pad_truth", help="焊盘真值 JSON")
    ap.add_argument("--export", action="store_true",
                    help="临时指定时尝试真实导出")
    ap.add_argument("--explain", choices=("rules", "model"), default="rules",
                    help="解释方式：rules 离线可复现（默认）；model 走厂商模型")
    ap.add_argument("--provider", default="deepseek",
                    help="--explain model 时的厂商（deepseek / openai_compat）")
    ap.add_argument("--model", default="deepseek-chat-2026-11",
                    help="--explain model 时的模型名（必须含版本）")
    ap.add_argument("--export-only", action="store_true",
                    help="只跑 project + export（Windows 原生侧），核验交 WSL 复跑")
    ap.add_argument("--rounds", type=int, choices=(1, 2, 3), default=1,
                    help="审核轮数：1 只跑首轮 L1/L2 越权校验（默认，行为不变）；"
                         "2/3 追加复审轮，每轮修订产物落 round<k>/ 子目录")
    ap.add_argument("--diff-only", action="store_true",
                    help="第 2/3 轮复审透传 --diff-only：只审 --changed-ids 列出的 "
                         "新增/变更 finding；首轮不受影响")
    ap.add_argument("--changed-ids", default="",
                    help="diff-only 下允许改动的 finding_id，逗号分隔；"
                         "缺省时 runner 自动比对上一轮快照算出变更 id 清单")
    args = ap.parse_args(argv)

    if args.case:
        case_path = Path(_abs(args.case))
        if not case_path.is_file():
            print(f"case 不存在：{args.case}", file=sys.stderr)
            return 1
        case = load_case(case_path)
        required_env = case.get("requires_env")
        if required_env and not os.environ.get(str(required_env)):
            # 本机路径不入库：缺环境变量时明确 SKIP，不猜、不伪造通过。
            print(f"SKIP: case 需要环境变量 {required_env}（未设置）",
                  file=sys.stderr)
            return 3
    else:
        if not args.package:
            print("要么给 --case，要么给 --package", file=sys.stderr)
            return 1
        case = {
            "id": Path(args.out).name,
            "project": args.project,
            "package": args.package,
            "truth": args.truth,
            "pad_truth": args.pad_truth,
            "export": args.export,
        }

    out_dir = Path(_abs(args.out))
    result = run_case(case, out_dir, explain_mode=args.explain,
                      provider_name=args.provider, model=args.model,
                      export_only=args.export_only,
                      review_rounds=args.rounds, diff_only=args.diff_only,
                      changed_ids=args.changed_ids)

    print(f"case: {result.case_id}")
    for step in result.steps:
        print(f"  [{step.status:<7}] {step.name:<9} {step.detail}")
    print(f"status: {result.status}  (l0 verdict={result.l0_verdict or 'n/a'}, "
          f"exit={result.l0_exit_code})")
    print(f"report: {out_dir / 'report.md'}")

    if args.export_only:
        print("export-only：核验请到 WSL 侧对 "
              f"{out_dir / 'package'} 复跑（--package / --truth / --pad-truth）")
        return 0 if result.status == STATUS_EXPORTED else 3

    if args.case:
        if not _expectation_ok(case, result):
            expected = case.get("expect_status") or "—"
            print(f"CASE FAIL: 期望 status={expected}，实际 {result.status}"
                  f"（failed steps: {[s.name for s in result.failed()]}）")
            return 1
        print("CASE PASS: 结果符合 case 期望")
        return 0
    return _verdict_exit_code(result)
