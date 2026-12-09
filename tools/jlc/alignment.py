"""tools.jlc.alignment —— 嘉立创生态「导出契约 + 对齐报告」。

把 `.eprj3` / netlist / Gerber / 钻孔 / pad-truth / BOM / placement 的计数
对齐成一份 :ref:`alignment-report.schema.json` 描述的报告。

设计口径（与 2026-12-09 D03 对齐任务一致）：

- 缺数据一律记 ``unknown``，不猜测、不用焊盘数冒充网络数。
- RS-274X Gerber 不含网络语义，「Gerber 网络数」检查固定 ``unknown``。
- 只依赖标准库 + 仓库内 ``kernel`` / ``tools.jlc.eprj3``（后者可选导入，
  S1 未交付时相关检查记 ``unknown``）。

公开入口：

- :func:`check`：纯函数，返回报告 dict。
- :func:`main` / CLI：``python3 -m tools.jlc.alignment --project <p> --export <dir> [--out path]``。
  退出码：``aligned=0``，``mismatch=1``，``blocked=3``。
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from kernel import gerber as gerber_mod
from kernel import package as package_mod

SCHEMA_VERSION = "1.0.0"

# 顶层状态 -> 进程退出码。
_EXIT_BY_STATUS = {"aligned": 0, "mismatch": 1, "blocked": 3}

_COPPER_SUFFIXES = {".gtl", ".gbl", ".g1", ".g2", ".g3", ".g4", ".gp1"}


# --------------------------------------------------------------------------- #
# 基础工具
# --------------------------------------------------------------------------- #


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _relpath(base: Path, path: Path) -> str:
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return path.name


def _collect_sources(export_dir: Path) -> Dict[str, Dict[str, Any]]:
    """遍历导出目录，记录每个常规文件的字节数与 sha256。"""
    sources: Dict[str, Dict[str, Any]] = {}
    for root, _dirs, files in os.walk(export_dir):
        for name in sorted(files):
            p = Path(root) / name
            if not p.is_file():
                continue
            sources[_relpath(export_dir, p)] = {
                "bytes": p.stat().st_size,
                "sha256": _sha256_file(p),
            }
    return sources


def _make_check(check_id: str, left: Dict[str, Any], right: Dict[str, Any],
                status: str, reason: str) -> Dict[str, Any]:
    return {"id": check_id, "left": left, "right": right,
            "status": status, "reason": reason}


def _side(name: str, value: Optional[int]) -> Dict[str, Any]:
    return {"name": name, "value": value}


def _counts(doc: Any) -> Dict[str, Any]:
    """从 eprj3 解析结果（dict 或对象）取 ``counts`` 映射，容错。"""
    if doc is None:
        return {}
    if isinstance(doc, dict):
        return doc.get("counts") or {}
    return getattr(doc, "counts", {}) or {}


# --------------------------------------------------------------------------- #
# 工程（.eprj3）解析
# --------------------------------------------------------------------------- #


def _resolve_eprj3(project: Path) -> Optional[Path]:
    if project.is_file() and project.suffix.lower() == ".eprj3":
        return project
    if project.is_dir():
        hits = sorted(project.glob("*.eprj3"))
        return hits[0] if hits else None
    return None


def _load_eprj3(project: Path) -> Tuple[Optional[Path], Optional[str], Any]:
    """返回 ``(路径, 错误原因, 解析结果)``；错误时结果为 None。"""
    path = _resolve_eprj3(project)
    if path is None:
        return None, "no-eprj3-index", None
    try:
        from tools.jlc import eprj3 as eprj3_mod  # type: ignore
    except ImportError as exc:
        return path, f"eprj3-module-unavailable: {type(exc).__name__}: {exc}", None
    try:
        doc = eprj3_mod.load(path)
        return path, None, doc
    except Exception as exc:  # 解析失败留痕，不中断其它检查
        return path, f"parse-error: {type(exc).__name__}: {exc}", None


# --------------------------------------------------------------------------- #
# 各侧计数
# --------------------------------------------------------------------------- #


def _locate_netlist(export_dir: Path) -> List[Path]:
    groups = package_mod.discover(str(export_dir))
    return [Path(p) for p in groups.get("netlist", [])]


def _locate_pad_truth(export_dir: Path) -> List[Path]:
    groups = package_mod.discover(str(export_dir))
    hits = [Path(p) for p in groups.get("pad_truth", [])]
    if not hits and (export_dir / "pad-truth.json").is_file():
        hits.append(export_dir / "pad-truth.json")
    return hits


def _find_csv(export_dir: Path, keywords: Tuple[str, ...]) -> List[Path]:
    hits: List[Path] = []
    for root, _dirs, files in os.walk(export_dir):
        for name in files:
            low = name.lower()
            if low.endswith(".csv") and any(k in low for k in keywords):
                hits.append(Path(root) / name)
    return sorted(hits)


def _gerber_pad_count(export_dir: Path) -> Tuple[int, List[str]]:
    """统计铜层 Gerber 的 flash 焊盘总数；返回 (总数, 解析留痕)。"""
    groups = package_mod.discover(str(export_dir))
    total = 0
    notes: List[str] = []
    for path in groups.get("gerber", []):
        name = os.path.basename(path)
        if not package_mod.classify_copper(path, name):
            continue
        try:
            layer = gerber_mod.parse_gerber_file(path)
            total += len(layer.pads)
        except Exception as exc:  # 单层解析失败不拖垮整包
            notes.append(f"{name}: {type(exc).__name__}: {exc}")
    return total, notes


def _gerber_file_count(export_dir: Path) -> Tuple[int, int]:
    """返回 (Gerber 文件数, ``%TF.FileFunction`` 出现次数)。"""
    groups = package_mod.discover(str(export_dir))
    gerber_files = groups.get("gerber", [])
    ff_count = 0
    for path in gerber_files:
        try:
            with open(path, encoding="ascii", errors="replace") as fh:
                for line in fh:
                    if line.startswith("%TF.FileFunction"):
                        ff_count += 1
        except OSError:
            continue
    return len(gerber_files), ff_count


def _drill_files(export_dir: Path) -> List[Path]:
    groups = package_mod.discover(str(export_dir))
    return [Path(p) for p in groups.get("drill", [])]


def _data_rows(path: Path) -> int:
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = [ln for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
             if ln.strip()]
    return max(0, len(lines) - 1)


def _bom_qty_total(path: Path) -> Optional[int]:
    """BOM 数量合计（Quantity 列）；解析不出返回 None。"""
    try:
        sample = path.read_text(encoding="utf-8", errors="replace")
        header = sample.splitlines()[0] if sample.splitlines() else ""
        delim = "\t" if header.count("\t") >= header.count(",") else ","
        rows = list(csv.DictReader(sample.splitlines(), delimiter=delim))
        qty = 0
        for row in rows:
            raw = row.get("Quantity") or row.get("数量") or "0"
            qty += int(str(raw).strip())
        return qty
    except (OSError, ValueError, AttributeError):
        return None


# --------------------------------------------------------------------------- #
# 检查实现
# --------------------------------------------------------------------------- #


def _check_eprj3_parse(project: Path, eprj_path: Optional[Path],
                       eprj_error: Optional[str], doc: Any) -> Dict[str, Any]:
    if eprj_path is None:
        return _make_check(
            "eprj3_parse",
            _side("project", None), _side("eprj3", None), "unknown",
            "工程目录下未找到 .eprj3 索引，工程侧结构无法解析。")
    if eprj_error is not None:
        if "module-unavailable" in eprj_error:
            return _make_check(
                "eprj3_parse",
                _side(eprj_path.name, None), _side("eprj3", None), "unknown",
                f"tools.jlc.eprj3.load 不可用（S1 未交付）：{eprj_error}；"
                "未解析工程结构，未伪造计数。")
        return _make_check(
            "eprj3_parse",
            _side(eprj_path.name, None), _side("eprj3", None), "fail",
            f".eprj3 解析失败：{eprj_error}")
    counts = _counts(doc)
    usable = bool(counts.get("pads") is not None and counts.get("nets") is not None)
    summary = ", ".join(f"{k}={counts.get(k)}"
                        for k in ("pads", "nets", "components", "sheets"))
    return _make_check(
        "eprj3_parse",
        _side(eprj_path.name, len(counts)),
        _side("usable", 1 if usable else 0), "pass",
        f".eprj3 可解析；counts: {summary or '（空）'}；"
        f"PAD_NET/网络归属数据{'可用' if usable else '未见可用计数'}。")


def _check_netlist_nets(export_dir: Path, doc: Any,
                        eprj_error: Optional[str]) -> Dict[str, Any]:
    netlist_files = _locate_netlist(export_dir)
    if not netlist_files:
        return _make_check(
            "netlist_nets", _side("netlist", None), _side("eprj3", None),
            "unknown", "导出包内无 netlist.net，缺网络数对照侧。")
    try:
        nets, _ = package_mod.load_netlist(str(netlist_files[0]))
        net_count = len(nets)
    except Exception as exc:
        return _make_check(
            "netlist_nets", _side(netlist_files[0].name, None),
            _side("eprj3", None), "fail",
            f"网表解析失败：{type(exc).__name__}: {exc}")
    if doc is None:
        reason = ("无可用 .eprj3 工程计数"
                  + (f"（{eprj_error}）" if eprj_error else "，工程侧网络数缺失")
                  + "；仅记录网表侧网络数，不做对照判定。")
        return _make_check(
            "netlist_nets", _side(netlist_files[0].name, net_count),
            _side("eprj3", None), "unknown", reason)
    eprj_nets = _counts(doc).get("nets")
    if eprj_nets is None:
        return _make_check(
            "netlist_nets", _side(netlist_files[0].name, net_count),
            _side("eprj3", None), "unknown",
            ".eprj3 计数中未见 nets 字段，工程侧网络数缺失。")
    status = "pass" if net_count == eprj_nets else "fail"
    reason = ("网表网络数与工程 nets 数一致。" if status == "pass"
              else f"网表网络数 {net_count} 与工程 nets 数 {eprj_nets} 不一致。")
    return _make_check(
        "netlist_nets", _side(netlist_files[0].name, net_count),
        _side("eprj3", eprj_nets), status, reason)


def _check_pads_truth_vs_gerber(export_dir: Path) -> Dict[str, Any]:
    truth_files = _locate_pad_truth(export_dir)
    if not truth_files:
        return _make_check(
            "pads_truth_vs_gerber", _side("pad-truth", None),
            _side("gerber", None), "unknown",
            "缺 pad-truth.json，焊盘真值侧缺失。")
    truth_path = truth_files[0]
    try:
        data = json.loads(truth_path.read_text(encoding="utf-8", errors="replace"))
        entries = data.get("pads") or []
        keys = {f"{e.get('ref') or '?'}.{e.get('num')}" for e in entries}
        truth_count = len(keys)
        declared = data.get("padCount")
    except Exception as exc:
        return _make_check(
            "pads_truth_vs_gerber", _side(truth_path.name, None),
            _side("gerber", None), "fail",
            f"pad-truth 解析失败：{type(exc).__name__}: {exc}")
    gerber_count, notes = _gerber_pad_count(export_dir)
    status = "pass" if truth_count == gerber_count else "fail"
    reason = (
        f"pad-truth 去重后 {truth_count} 条 vs Gerber 铜层 flash {gerber_count} 个；"
        + ("两侧计数一致。" if status == "pass" else "两侧计数不一致。"))
    if declared is not None and int(declared) != truth_count:
        reason += (f" 注意：pad-truth 声明 padCount={declared}，"
                   f"实际数组 {truth_count} 条（声明与数组不符，已知导出异常）。")
    reason += (" 口径提示：通孔/贴片焊盘会在多层重复 flash，overlay/单面板等"
               "结构也会造成两侧计数不完全可比。")
    if notes:
        reason += " 解析留痕：" + "; ".join(notes)
    return _make_check(
        "pads_truth_vs_gerber", _side(truth_path.name, truth_count),
        _side("gerber copper flashes", gerber_count), status, reason)


def _check_bom_vs_placement(export_dir: Path) -> Dict[str, Any]:
    bom_files = _find_csv(export_dir, ("bom",))
    pnp_files = _find_csv(export_dir, ("pnp", "placement"))
    if not bom_files:
        return _make_check(
            "bom_vs_placement", _side("bom", None), _side("placement", None),
            "unknown", "缺 BOM 文件（bom.csv），BOM 侧缺失，不做对照判定。")
    if not pnp_files:
        return _make_check(
            "bom_vs_placement", _side(bom_files[0].name, None),
            _side("placement", None), "unknown",
            "缺 placement/PNP 文件（pnp.csv），贴装侧缺失。")
    bom_path, pnp_path = bom_files[0], pnp_files[0]
    bom_rows = _data_rows(bom_path)
    pnp_rows = _data_rows(pnp_path)
    bom_qty = _bom_qty_total(bom_path)
    status = "pass" if bom_rows == pnp_rows else "fail"
    reason = (
        f"BOM 数据行 {bom_rows} vs PNP 数据行 {pnp_rows}；"
        + ("两侧行数一致。" if status == "pass" else "两侧行数不一致。"))
    reason += (" 口径提示：BOM 按位号聚合（一行多件），PNP 逐位号一行，"
               "行数天然不可直接相等；")
    if bom_qty is not None:
        reason += f"BOM 数量合计 {bom_qty}，PNP 位号 {pnp_rows}，供组件级对照。"
    return _make_check(
        "bom_vs_placement", _side(bom_path.name, bom_rows),
        _side(pnp_path.name, pnp_rows), status, reason)


def _check_layers_vs_files(export_dir: Path, doc: Any) -> Dict[str, Any]:
    gerber_count, ff_count = _gerber_file_count(export_dir)
    eprj_layers: Optional[int] = None
    if doc is not None:
        eprj_layers = _counts(doc).get("layers")
    if ff_count == 0:
        return _make_check(
            "layers_vs_files",
            _side("eprj3 layers", eprj_layers),
            _side("gerber files", gerber_count), "unknown",
            f"导出包无 %TF.FileFunction 属性（出现 {ff_count} 次），层身份只能按"
            "文件名 / G04 注释识别；层数与文件数对照仅作参考，不下结论。")
    if eprj_layers is None:
        return _make_check(
            "layers_vs_files", _side("eprj3 layers", None),
            _side("gerber files", gerber_count), "unknown",
            "无可用工程层数（.eprj3 缺失或未含 layers 计数），缺对照侧。")
    status = "pass" if eprj_layers == gerber_count else "fail"
    reason = (f"工程层数 {eprj_layers} vs Gerber 文件数 {gerber_count}"
              f"（含 {ff_count} 处 FileFunction）；"
              + ("一致。" if status == "pass" else "不一致（注意 Gerber 含阻焊/"
                 "丝印/钢网等辅助层，文件数天然多于铜层数）。"))
    return _make_check(
        "layers_vs_files", _side("eprj3 layers", eprj_layers),
        _side("gerber files", gerber_count), status, reason)


def _check_required_files(export_dir: Path) -> Tuple[Dict[str, Any], bool]:
    netlist = _locate_netlist(export_dir)
    truth = _locate_pad_truth(export_dir)
    drills = _drill_files(export_dir)
    groups = package_mod.discover(str(export_dir))
    copper = [Path(p) for p in groups.get("gerber", [])
              if package_mod.classify_copper(p, os.path.basename(p))
              or Path(p).suffix.lower() in _COPPER_SUFFIXES]

    def nonempty(paths: List[Path]) -> bool:
        return any(p.is_file() and p.stat().st_size > 0 for p in paths)

    items = [
        ("netlist.net", nonempty(netlist)),
        ("pad-truth.json", nonempty(truth)),
        ("copper Gerber (.GTL/.GBL)", nonempty(copper)),
        ("drill (.DRL)", nonempty(drills)),
    ]
    missing = [label for label, ok in items if not ok]
    ok = not missing
    reason = ("必需文件齐备且非空。" if ok
              else "缺失或为空：" + "、".join(missing) + "。")
    check = _make_check(
        "required_files",
        _side("satisfied", len(items) - len(missing)),
        _side("required", len(items)),
        "pass" if ok else "fail", reason)
    return check, ok


def _check_sha256_stability(export_dir: Path) -> Dict[str, Any]:
    def fingerprint() -> str:
        sources = _collect_sources(export_dir)
        h = hashlib.sha256()
        for rel in sorted(sources):
            h.update(rel.encode("utf-8"))
            h.update(b":")
            h.update(sources[rel]["sha256"].encode("utf-8"))
            h.update(b"\n")
        return h.hexdigest()

    first, second = fingerprint(), fingerprint()
    stable = first == second
    reason = ("同一目录两次哈希计算一致。" if stable else "两次哈希不一致（异常）。")
    reason += (" 口径提示：本检查只验证同一份文件的可复算性；「重复导出」"
               "（CLI 重新导出后产物是否稳定）不在覆盖范围，需真实 CLI 复测。")
    return _make_check(
        "sha256_stability", _side("pass-1", 1 if stable else 0),
        _side("pass-2", 1 if stable else 0),
        "pass" if stable else "fail", reason)


# --------------------------------------------------------------------------- #
# 报告装配
# --------------------------------------------------------------------------- #


def check(project: Path, export_dir: Path,
          profile: Optional[Path] = None) -> Dict[str, Any]:
    """对齐导出包与工程，返回对齐报告 dict（结构见 schema）。

    :param project: 工程目录或 ``.eprj3`` 文件；可为不存在路径，记 unknown。
    :param export_dir: 生产包导出目录。
    :param profile: 预留配置文件路径，当前版本不参与判定。
    """
    project = Path(project)
    export_dir = Path(export_dir)

    if not export_dir.is_dir():
        report = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "project": project.name,
            "export_dir": export_dir.name,
            "status": "blocked",
            "sources": {},
            "checks": [_make_check(
                "required_files", _side("export_dir", None),
                _side("exists", 0), "fail",
                f"导出目录不存在：{export_dir}")],
            "summary": {"pass": 0, "fail": 1, "unknown": 0},
        }
        return report

    sources = _collect_sources(export_dir)
    eprj_path, eprj_error, doc = _load_eprj3(project)

    checks: List[Dict[str, Any]] = [
        _check_eprj3_parse(project, eprj_path, eprj_error, doc),
        _check_netlist_nets(export_dir, doc, eprj_error),
        _make_check(
            "netlist_vs_gerber_nets",
            _side("netlist", None), _side("gerber", None), "unknown",
            "RS-274X 无网络语义：Gerber 只记录光圈 / 坐标 / 走线几何，不含网络名"
            "归属，不能由焊盘数推导网络数；网络对照须用网表或工程文件。"),
        _check_pads_truth_vs_gerber(export_dir),
        _check_bom_vs_placement(export_dir),
        _check_layers_vs_files(export_dir, doc),
    ]
    required_check, required_ok = _check_required_files(export_dir)
    checks.append(required_check)
    checks.append(_check_sha256_stability(export_dir))

    summary = {
        "pass": sum(1 for c in checks if c["status"] == "pass"),
        "fail": sum(1 for c in checks if c["status"] == "fail"),
        "unknown": sum(1 for c in checks if c["status"] == "unknown"),
    }

    if not required_ok:
        status = "blocked"
    elif any(c["status"] == "fail" for c in checks):
        status = "mismatch"
    else:
        status = "aligned"

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "project": project.name,
        "export_dir": export_dir.name,
        "status": status,
        "sources": sources,
        "checks": checks,
        "summary": summary,
    }


# --------------------------------------------------------------------------- #
# 手写字段自检（无第三方 jsonschema 依赖）
# --------------------------------------------------------------------------- #

_REPORT_REQUIRED = ["schema_version", "generated_at", "project", "export_dir",
                    "status", "sources", "checks", "summary"]
_CHECK_REQUIRED = ["id", "left", "right", "status", "reason"]
_SIDE_REQUIRED = ["name", "value"]
_TOP_STATUS = {"aligned", "mismatch", "blocked"}
_CHECK_STATUS = {"pass", "fail", "unknown"}


def validate_report(report: Dict[str, Any]) -> List[str]:
    """按 schema 约束做手写校验，返回错误列表（空列表即通过）。"""
    errors: List[str] = []
    for key in _REPORT_REQUIRED:
        if key not in report:
            errors.append(f"missing top-level field: {key}")
    if errors:
        return errors
    if report["schema_version"] != SCHEMA_VERSION:
        errors.append(f"schema_version 应为 {SCHEMA_VERSION}")
    if report["status"] not in _TOP_STATUS:
        errors.append(f"status 非法：{report['status']!r}")
    summary = report["summary"]
    for key in ("pass", "fail", "unknown"):
        if not isinstance(summary.get(key), int):
            errors.append(f"summary.{key} 应为整数")
    if not isinstance(report["sources"], dict):
        errors.append("sources 应为对象")
    else:
        for rel, meta in report["sources"].items():
            if not isinstance(meta, dict) or "bytes" not in meta or "sha256" not in meta:
                errors.append(f"sources[{rel}] 缺 bytes/sha256")
    if not isinstance(report["checks"], list):
        errors.append("checks 应为数组")
    else:
        for idx, check in enumerate(report["checks"]):
            for key in _CHECK_REQUIRED:
                if key not in check:
                    errors.append(f"checks[{idx}] 缺字段 {key}")
            if check.get("status") not in _CHECK_STATUS:
                errors.append(f"checks[{idx}].status 非法：{check.get('status')!r}")
            for side_key in ("left", "right"):
                side = check.get(side_key) or {}
                for key in _SIDE_REQUIRED:
                    if key not in side:
                        errors.append(f"checks[{idx}].{side_key} 缺字段 {key}")
    # summary 与 checks 一致性
    counts = {"pass": 0, "fail": 0, "unknown": 0}
    for c in report["checks"]:
        counts[c["status"]] = counts.get(c["status"], 0) + 1
    for key in counts:
        if summary.get(key) != counts[key]:
            errors.append(f"summary.{key}={summary.get(key)} 与 checks 计数 {counts[key]} 不一致")
    return errors


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="tools.jlc.alignment",
        description="导出契约对齐报告：核对工程 / 网表 / Gerber / 钻孔 / 真值 / BOM / 贴装计数。")
    parser.add_argument("--project", required=True, help="工程目录或 .eprj3 文件")
    parser.add_argument("--export", required=True, help="生产包导出目录")
    parser.add_argument("--profile", default=None, help="预留：配置文件路径")
    parser.add_argument("--out", default=None, help="报告落盘路径（可选）")
    args = parser.parse_args(argv)

    report = check(Path(args.project), Path(args.export),
                   Path(args.profile) if args.profile else None)

    errors = validate_report(report)
    if errors:
        report["schema_errors"] = errors

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                            encoding="utf-8")
    sys.stdout.write(json.dumps(report, ensure_ascii=False) + "\n")
    return _EXIT_BY_STATUS[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
