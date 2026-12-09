"""tools.jlc.alignment —— 嘉立创生态「导出契约 + 对齐报告」。

把 `.eprj3` / netlist / Gerber / 钻孔 / pad-truth / BOM / placement 的计数
对齐成一份 :ref:`alignment-report.schema.json` 描述的报告。

报告分三块：

- ``truth_coverage``：pad-truth 声明数 / 实际条数 / 覆盖率 / 覆盖状态
  （``ok`` / ``insufficient`` / ``unknown``）。真值覆盖不足是**真值不可用**，
  不是「对齐失败」，不得记 fail。
- ``alignment_checks``：能对齐或可判定的检查；缺数据记 ``unknown``，真值
  不可用记 ``blocked``。
- ``mismatches``：仅放「双方都有可信数据且语义口径可比、确实不等」的项。

设计口径：

- 不猜测、不用焊盘数冒充网络数；RS-274X Gerber 不含网络语义，
  「Gerber 网络数」检查固定 ``unknown``。
- 只依赖标准库 + 仓库内 ``kernel`` / ``tools.jlc.eprj3``（后者可选导入，
  不可用时相关检查记 ``unknown``）。

公开入口：

- :func:`check`：纯函数，返回报告 dict。
- :func:`main` / CLI：``python3 -m tools.jlc.alignment --project <p> --export <dir> [--out path]``。
  退出码：``aligned=0``，``partial=0``，``blocked=3``，``blocked_by_truth=3``，
  ``mismatch=1``。
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from kernel import drill as drill_mod
from kernel import gerber as gerber_mod
from kernel import gerber_drill as gerber_drill_mod
from kernel import package as package_mod

SCHEMA_VERSION = "1.0.0"

# 真值覆盖率下限：实际条数 / 声明 padCount 低于此值判 insufficient。
TRUTH_COVERAGE_MIN_RATIO = 0.95

# 焊盘坐标匹配容差（mm）。
# 依据：pad-truth 以 mil（0.1 mil 栅格）登记，Gerber 以 mm 5 位小数导出；
# 单位换算 + 坐标取整引入的残差 ≤ 约 0.013 mm（0.5 mil 栅格），真导出包实测
# 最大残差 0.0010 mm。容差取 0.05 mm（≈2 mil）：覆盖换算/取整残差与常规
# 贴片对位偏差，又远小于最小焊盘间距（0.8 mm 量级），不会把两个不同焊盘互配。
PAD_MATCH_TOL_MM = 0.05

# 顶层状态 -> 进程退出码。
_EXIT_BY_STATUS = {
    "aligned": 0,
    "partial": 0,
    "blocked": 3,
    "blocked_by_truth": 3,
    "mismatch": 1,
}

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
# 各侧计数 / 明细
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


def _collect_copper_flashes(export_dir: Path
                             ) -> Tuple[List[Dict[str, Any]], List[str]]:
    """解析铜层全部 flash，返回 (flash 明细, 解析留痕)。

    每条 flash：``x/y``（mm）、``layer``、``aperture``、``source_file``、
    ``source_line``。
    """
    groups = package_mod.discover(str(export_dir))
    flashes: List[Dict[str, Any]] = []
    notes: List[str] = []
    for path in groups.get("gerber", []):
        name = os.path.basename(path)
        if not package_mod.classify_copper(path, name):
            continue
        try:
            layer = gerber_mod.parse_gerber_file(path)
        except Exception as exc:
            notes.append(f"{name}: {type(exc).__name__}: {exc}")
            continue
        for pad in layer.pads:
            flashes.append({
                "x": pad.x,
                "y": pad.y,
                "layer": layer.name,
                "aperture": f"{pad.aperture.kind}{tuple(round(v, 4) for v in pad.aperture.params)}",
                "source_file": name,
                "source_line": pad.source_line,
                "polarity": pad.polarity,
            })
    return flashes, notes


def _collect_drill_hits(export_dir: Path) -> List[Dict[str, Any]]:
    """解析钻孔命中点（mm），供多余 flash 归类佐证。"""
    groups = package_mod.discover(str(export_dir))
    hits: List[Dict[str, Any]] = []
    for path in groups.get("drill", []):
        name = os.path.basename(path)
        try:
            if gerber_drill_mod.is_gerber_drill_file(path):
                result = gerber_drill_mod.parse_gerber_drill_file(path)
            else:
                result = drill_mod.parse_drill_file(path)
            for via in result.hits:
                hits.append({"x": via.x, "y": via.y,
                             "source_file": name, "plated": via.plated})
        except Exception:
            continue
    return hits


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
# 真值覆盖（truth_coverage）
# --------------------------------------------------------------------------- #


def _truth_coverage(export_dir: Path
                     ) -> Tuple[Dict[str, Any], Optional[Path], str, Optional[str]]:
    """计算真值覆盖率。

    返回 ``(coverage, truth_path, truth_state, detail)``；
    ``truth_state`` ∈ ``missing`` / ``parse-error`` / ``ok``，
    ``detail`` 为解析失败时的错误详情（其余为 None）。
    """
    unknown = {"declared": None, "actual": None, "ratio": None,
               "status": "unknown"}
    truth_files = _locate_pad_truth(export_dir)
    if not truth_files:
        return unknown, None, "missing", None
    truth_path = truth_files[0]
    try:
        data = json.loads(truth_path.read_text(encoding="utf-8", errors="replace"))
        entries = data.get("pads") or []
        keys = {f"{e.get('ref') or '?'}.{e.get('num')}" for e in entries}
        actual = len(keys)
        declared_raw = data.get("padCount")
        declared = int(declared_raw) if declared_raw is not None else actual
    except Exception as exc:
        return unknown, truth_path, "parse-error", \
            f"{type(exc).__name__}: {exc}"

    ratio = (actual / declared) if declared > 0 else None
    if ratio is None:
        status = "unknown"
    elif ratio < TRUTH_COVERAGE_MIN_RATIO:
        status = "insufficient"
    else:
        status = "ok"
    return ({"declared": declared, "actual": actual,
             "ratio": round(ratio, 6) if ratio is not None else None,
             "status": status}, truth_path, "ok", None)


def _load_truth_pads(truth_path: Path) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """读取 pad-truth 明细并换算成 mm。

    返回 ``(entries, error)``；``entries`` 每条含 ``key/ref/num/net/x_mm/y_mm``。
    """
    try:
        data = json.loads(truth_path.read_text(encoding="utf-8", errors="replace"))
    except Exception as exc:
        return [], f"{type(exc).__name__}: {exc}"
    unit = data.get("lengthUnit", "mil")
    entries: List[Dict[str, Any]] = []
    seen: set = set()
    for e in data.get("pads") or []:
        ref = str(e.get("ref") or "?")
        num = str(e.get("num") or "?")
        key = f"{ref}.{num}"
        if key in seen:
            continue
        seen.add(key)
        try:
            x_mm = package_mod.to_mm(float(e["x"]), unit)
            y_mm = package_mod.to_mm(float(e["y"]), unit)
        except (KeyError, TypeError, ValueError, package_mod.PackageLoadError):
            continue
        entries.append({"key": key, "ref": ref, "num": num,
                        "net": e.get("net") or "",
                        "x_mm": x_mm, "y_mm": y_mm})
    return entries, None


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
            _side(eprj_path.name, None), _side("eprj3", None), "blocked",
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
                        eprj_error: Optional[str]) -> Tuple[Dict[str, Any], bool]:
    """返回 (check, is_mismatch)。网络数两侧语义可比，不等才进 mismatches。"""
    netlist_files = _locate_netlist(export_dir)
    if not netlist_files:
        return (_make_check(
            "netlist_nets", _side("netlist", None), _side("eprj3", None),
            "unknown", "导出包内无 netlist.net，缺网络数对照侧。"), False)
    try:
        nets, _ = package_mod.load_netlist(str(netlist_files[0]))
        net_count = len(nets)
    except Exception as exc:
        return (_make_check(
            "netlist_nets", _side(netlist_files[0].name, None),
            _side("eprj3", None), "blocked",
            f"网表解析失败：{type(exc).__name__}: {exc}"), False)
    if doc is None:
        reason = ("无可用 .eprj3 工程计数"
                  + (f"（{eprj_error}）" if eprj_error else "，工程侧网络数缺失")
                  + "；仅记录网表侧网络数，不做对照判定。")
        return (_make_check(
            "netlist_nets", _side(netlist_files[0].name, net_count),
            _side("eprj3", None), "unknown", reason), False)
    eprj_nets = _counts(doc).get("nets")
    if eprj_nets is None:
        return (_make_check(
            "netlist_nets", _side(netlist_files[0].name, net_count),
            _side("eprj3", None), "unknown",
            ".eprj3 计数中未见 nets 字段，工程侧网络数缺失。"), False)
    if net_count == eprj_nets:
        return (_make_check(
            "netlist_nets", _side(netlist_files[0].name, net_count),
            _side("eprj3", eprj_nets), "pass",
            "网表网络数与工程 nets 数一致。"), False)
    reason = f"网表网络数 {net_count} 与工程 nets 数 {eprj_nets} 不一致（两侧语义可比）。"
    return (_make_check(
        "netlist_nets", _side(netlist_files[0].name, net_count),
        _side("eprj3", eprj_nets), "fail", reason), True)


def _match_pads(truth: List[Dict[str, Any]], flashes: List[Dict[str, Any]],
                tol: float) -> Tuple[Dict[int, Tuple[int, float]], List[int]]:
    """真值焊盘 ↔ 铜层 flash 最近邻贪心 1:1 匹配。

    返回 ``(matches, unmatched_truth_idx)``；``matches[truth_idx] = (flash_idx, 距离)``。
    """
    pairs: List[Tuple[float, int, int]] = []
    for ti, t in enumerate(truth):
        for fi, f in enumerate(flashes):
            d = math.hypot(t["x_mm"] - f["x"], t["y_mm"] - f["y"])
            if d <= tol:
                pairs.append((d, ti, fi))
    pairs.sort()
    matches: Dict[int, Tuple[int, float]] = {}
    used_t: set = set()
    used_f: set = set()
    for d, ti, fi in pairs:
        if ti in used_t or fi in used_f:
            continue
        used_t.add(ti)
        used_f.add(fi)
        matches[ti] = (fi, d)
    unmatched = [ti for ti in range(len(truth)) if ti not in matches]
    return matches, unmatched


def _check_pads_truth_vs_gerber(export_dir: Path, coverage: Dict[str, Any],
                                truth_state: str,
                                detail: Optional[str] = None
                                ) -> Tuple[Dict[str, Any], bool]:
    """真值焊盘 ↔ 铜层 flash 坐标级匹配；真值不可用 / 覆盖不足记 blocked。"""
    if truth_state == "missing":
        return (_make_check(
            "pads_truth_vs_gerber", _side("pad-truth", None),
            _side("gerber", None), "unknown",
            "缺 pad-truth.json，焊盘真值侧缺失。"), False)
    if truth_state == "parse-error":
        return (_make_check(
            "pads_truth_vs_gerber", _side("pad-truth", None),
            _side("gerber", None), "blocked",
            f"pad-truth 不可解析（{detail}），焊盘级真值对照阻断（不计 fail）。"), False)
    if coverage["status"] == "insufficient":
        return (_make_check(
            "pads_truth_vs_gerber",
            _side("pad-truth actual", coverage["actual"]),
            _side("gerber", None), "blocked",
            f"真值覆盖不足：实际 {coverage['actual']} / 声明 {coverage['declared']} "
            f"= {coverage['ratio']}，低于下限 {TRUTH_COVERAGE_MIN_RATIO}；"
            "焊盘级对照被阻断，属真值不可用，不是对齐失败。"), False)

    truth_path = _locate_pad_truth(export_dir)[0]
    truth, load_err = _load_truth_pads(truth_path)
    if load_err is not None or not truth:
        return (_make_check(
            "pads_truth_vs_gerber", _side("pad-truth", None),
            _side("gerber", None), "unknown",
            f"pad-truth 无可用焊盘明细（{load_err or 'pads 为空'}），坐标级对照无法建立。"),
            False)

    flashes, notes = _collect_copper_flashes(export_dir)
    if not flashes:
        reason = "铜层 Gerber 未解析出任何 flash；焊盘坐标对照无法判定。"
        if notes:
            reason += " 解析留痕：" + "; ".join(notes)
        return (_make_check(
            "pads_truth_vs_gerber", _side("pad-truth", len(truth)),
            _side("gerber copper flashes", 0), "unknown", reason), False)

    drill_hits = _collect_drill_hits(export_dir)
    matches, unmatched_truth = _match_pads(truth, flashes, PAD_MATCH_TOL_MM)

    matched_flash: set = {fi for fi, _ in matches.values()}
    unmatched_flash = [fi for fi in range(len(flashes)) if fi not in matched_flash]

    # 多余 flash 归类：钻孔佐证（过孔/通孔环）→ 已配焊盘的反面对层环 → 未归类。
    explained: List[Dict[str, Any]] = []
    unexplained: List[Dict[str, Any]] = []
    for fi in unmatched_flash:
        f = flashes[fi]
        category: Optional[str] = None
        evidence = ""
        for h in drill_hits:
            if math.hypot(f["x"] - h["x"], f["y"] - h["y"]) <= PAD_MATCH_TOL_MM:
                category = "drill-backed annular ring"
                evidence = f"钻孔 {h['source_file']}@({h['x']:.3f},{h['y']:.3f})"
                break
        if category is None:
            for ti, (mfi, _d) in matches.items():
                t = truth[ti]
                if math.hypot(f["x"] - t["x_mm"], f["y"] - t["y_mm"]) <= PAD_MATCH_TOL_MM:
                    category = "opposite-layer ring of through-hole pad"
                    evidence = f"对应真值焊盘 {t['key']}@({t['x_mm']:.3f},{t['y_mm']:.3f})"
                    break
        record = {"flash": f, "category": category or "unclassified extra flash",
                  "evidence": evidence}
        if category is None:
            unexplained.append(record)
        else:
            explained.append(record)

    fail_reasons: List[str] = []
    if unmatched_truth:
        missing = ", ".join(
            f"{truth[ti]['key']}@({truth[ti]['x_mm']:.3f},{truth[ti]['y_mm']:.3f})"
            for ti in unmatched_truth)
        fail_reasons.append(f"真值焊盘在铜层找不到对应 flash：{missing}")
    if unexplained:
        extra = ", ".join(
            f"{r['flash']['source_file']}@({r['flash']['x']:.3f},{r['flash']['y']:.3f})"
            f"[{r['flash']['aperture']}]" for r in unexplained)
        fail_reasons.append(f"铜层存在未归类多余 flash：{extra}")

    matched_lines = ", ".join(
        f"{truth[ti]['key']}←{flashes[fi]['source_file']}:{flashes[fi]['source_line']}"
        f"(Δ{d:.4f}mm)" for ti, (fi, d) in sorted(matches.items()))
    expl_lines = ", ".join(
        f"{r['flash']['source_file']}@({r['flash']['x']:.3f},{r['flash']['y']:.3f})"
        f"={r['category']}({r['evidence']})" for r in explained)

    parts = [
        f"真值焊盘 {len(truth)} 条，铜层 flash {len(flashes)} 个；"
        f"坐标匹配 {len(matches)} 对，未配真值 {len(unmatched_truth)} 条，"
        f"多余 flash {len(unmatched_flash)} 个（已解释 {len(explained)}，"
        f"未归类 {len(unexplained)}）。容差 {PAD_MATCH_TOL_MM} mm。",
    ]
    if matched_lines:
        parts.append("匹配：" + matched_lines + "。")
    if expl_lines:
        parts.append("已解释多余 flash：" + expl_lines + "。")
    if notes:
        parts.append("解析留痕：" + "; ".join(notes))

    if fail_reasons:
        status = "fail"
        parts.insert(1, "；".join(fail_reasons) + "。")
        reason = " ".join(parts)
        return (_make_check(
            "pads_truth_vs_gerber", _side("pad-truth", len(truth)),
            _side("gerber copper flashes", len(flashes)), status, reason), True)

    reason = " ".join(parts)
    return (_make_check(
        "pads_truth_vs_gerber", _side("pad-truth", len(truth)),
        _side("gerber copper flashes", len(flashes)), "pass", reason), False)


_DESIGNATOR_SPLIT = re.compile(r"[,\s/;]+")


def _split_designators(raw: str) -> List[str]:
    raw = (raw or "").strip().strip('"').strip("'")
    return [p for p in _DESIGNATOR_SPLIT.split(raw) if p]


def _read_csv_rows(path: Path) -> Tuple[List[Dict[str, str]], Optional[str]]:
    try:
        sample = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return [], f"读取失败 {type(exc).__name__}: {exc}"
    if not sample.strip():
        return [], "文件为空"
    header = sample.splitlines()[0]
    delim = "\t" if header.count("\t") >= header.count(",") else ","
    try:
        rows = list(csv.DictReader(sample.splitlines(), delimiter=delim))
    except csv.Error as exc:
        return [], f"解析失败 {type(exc).__name__}: {exc}"
    return rows, None


def _check_bom_vs_placement(export_dir: Path) -> Tuple[Dict[str, Any], bool]:
    """BOM / PNP 按位号 join：聚合行展开后比对缺位号 / 多余位号 / 数量不符。"""
    bom_files = _find_csv(export_dir, ("bom",))
    pnp_files = _find_csv(export_dir, ("pnp", "placement"))
    if not bom_files:
        return (_make_check(
            "bom_vs_placement", _side("bom", None), _side("placement", None),
            "unknown", "缺 BOM 文件（bom.csv），BOM 侧缺失，不做对照判定。"), False)
    if not pnp_files:
        return (_make_check(
            "bom_vs_placement", _side(bom_files[0].name, None),
            _side("placement", None), "unknown",
            "缺 placement/PNP 文件（pnp.csv），贴装侧缺失。"), False)
    bom_path, pnp_path = bom_files[0], pnp_files[0]

    bom_rows, bom_err = _read_csv_rows(bom_path)
    pnp_rows, pnp_err = _read_csv_rows(pnp_path)
    if bom_err is not None:
        return (_make_check(
            "bom_vs_placement", _side(bom_path.name, None),
            _side("placement", None), "unknown",
            f"BOM 不可解析：{bom_err}；不做对照判定。"), False)
    if pnp_err is not None:
        return (_make_check(
            "bom_vs_placement", _side(bom_path.name, None),
            _side(pnp_path.name, None), "unknown",
            f"PNP 不可解析：{pnp_err}；不做对照判定。"), False)

    def _col(row: Dict[str, str], keys: Tuple[str, ...]) -> str:
        for k in keys:
            if row.get(k) is not None:
                return str(row[k])
        return ""

    bom_desigs: Dict[str, int] = {}
    qty_mismatch_rows: List[str] = []
    for row in bom_rows:
        desig_raw = _col(row, ("Designator", "designator", "位号"))
        desigs = _split_designators(desig_raw)
        qty_raw = _col(row, ("Quantity", "quantity", "数量"))
        try:
            qty = int(qty_raw.strip()) if qty_raw.strip() else len(desigs)
        except ValueError:
            qty = len(desigs)
        if desigs and qty != len(desigs):
            qty_mismatch_rows.append(
                f"{desig_raw or '(空位号)'}: 数量 {qty} ≠ 位号数 {len(desigs)}")
        for d in desigs:
            bom_desigs[d] = bom_desigs.get(d, 0) + 1

    pnp_desigs: Dict[str, int] = {}
    for row in pnp_rows:
        for d in _split_designators(_col(row, ("Designator", "designator", "位号"))):
            pnp_desigs[d] = pnp_desigs.get(d, 0) + 1

    if not bom_desigs or not pnp_desigs:
        return (_make_check(
            "bom_vs_placement", _side(bom_path.name, len(bom_desigs)),
            _side(pnp_path.name, len(pnp_desigs)), "unknown",
            "BOM / PNP 未见位号列，口径不可比，不做对照判定。"), False)

    missing = sorted(set(bom_desigs) - set(pnp_desigs))
    extra = sorted(set(pnp_desigs) - set(bom_desigs))
    dup_bom = sorted(d for d, n in bom_desigs.items() if n > 1)
    dup_pnp = sorted(d for d, n in pnp_desigs.items() if n > 1)

    fail_parts: List[str] = []
    if missing:
        fail_parts.append("BOM 有、PNP 缺位号：" + ", ".join(missing))
    if extra:
        fail_parts.append("PNP 有、BOM 多余位号：" + ", ".join(extra))
    if qty_mismatch_rows:
        fail_parts.append("聚合行数量/位号数不符：" + "; ".join(qty_mismatch_rows))
    if dup_bom:
        fail_parts.append("BOM 位号重复：" + ", ".join(dup_bom))
    if dup_pnp:
        fail_parts.append("PNP 位号重复：" + ", ".join(dup_pnp))

    reason = (f"BOM 位号 {len(bom_desigs)} 个 vs PNP 位号 {len(pnp_desigs)} 个；"
              f"缺位号 {len(missing)}，多余位号 {len(extra)}。")
    if fail_parts:
        reason += " " + "；".join(fail_parts) + "。"
        return (_make_check(
            "bom_vs_placement", _side(bom_path.name, len(bom_desigs)),
            _side(pnp_path.name, len(pnp_desigs)), "fail", reason), True)

    reason += " 两侧位号集合一致，聚合行数量与位号数相符。"
    return (_make_check(
        "bom_vs_placement", _side(bom_path.name, len(bom_desigs)),
        _side(pnp_path.name, len(pnp_desigs)), "pass", reason), False)


# 工程层表 layerType → Gerber 文件名关键字 / 中文层名。
_LAYER_FILE_HINTS: Dict[str, Tuple[Tuple[str, ...], str]] = {
    "TOP": (("toplayer", ".gtl"), "顶层铜箔"),
    "BOTTOM": (("bottomlayer", ".gbl"), "底层铜箔"),
    "TOP_SILK": (("topsilkscreen", ".gto"), "顶层丝印"),
    "BOT_SILK": (("bottomsilkscreen", ".gbo"), "底层丝印"),
    "TOP_PASTE_MASK": (("toppaste", ".gtp"), "顶层钢网"),
    "BOT_PASTE_MASK": (("bottompaste", ".gbp"), "底层钢网"),
    "TOP_SOLDER_MASK": (("topsoldermask", ".gts"), "顶层阻焊"),
    "BOT_SOLDER_MASK": (("bottomsoldermask", ".gbs"), "底层阻焊"),
    "OUTLINE": (("boardoutline", ".gko"), "板框"),
    "DOCUMENT": (("document", ".gdl"), "文档层"),
    "DRILL_DRAWING": (("drilldrawing", ".gdd"), "钻孔图"),
}
_COPPER_LAYER_TYPES = {"TOP", "BOTTOM"}


def _classify_gerber_by_name(name: str) -> Optional[str]:
    low = name.lower()
    for ltype, (kws, _) in _LAYER_FILE_HINTS.items():
        if any(k in low for k in kws):
            return ltype
    if "innerlayer" in low or re.search(r"\.g\d$", low):
        return "INNER"
    return None


def _load_eprj3_layer_table(eprj_path: Path) -> List[Dict[str, str]]:
    """从工程 ``pcb/**/*.epcb2`` 的 ``LAYER`` 记录读取层表。

    返回 ``[{layer_type, layer_name, source}]``；无工程 / 无层表返回 []。
    """
    root = eprj_path.parent if eprj_path.is_file() else eprj_path
    pcb_dir = root / "pcb"
    if not pcb_dir.is_dir():
        return []
    layers: List[Dict[str, str]] = []
    for doc in sorted(pcb_dir.rglob("*.epcb2")):
        try:
            text = doc.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            parts = line.split("||")
            if not parts or not parts[0].strip():
                continue
            try:
                header = json.loads(parts[0])
            except json.JSONDecodeError:
                continue
            if header.get("type") != "LAYER":
                continue
            body: Dict[str, Any] = {}
            if len(parts) > 1:
                try:
                    body = json.loads(parts[1].rstrip("|"))
                except json.JSONDecodeError:
                    body = {}
            ltype = str(body.get("layerType") or "")
            if not ltype:
                continue
            layers.append({"layer_type": ltype,
                           "layer_name": str(body.get("layerName") or ""),
                           "source": doc.name})
    return layers


def _check_layers_vs_files(export_dir: Path, eprj_path: Optional[Path],
                           eprj_error: Optional[str]) -> Tuple[Dict[str, Any], bool]:
    groups = package_mod.discover(str(export_dir))
    gerber_files = [Path(p) for p in groups.get("gerber", [])]

    if eprj_path is None:
        return (_make_check(
            "layers_vs_files", _side("eprj3 layers", None),
            _side("gerber files", len(gerber_files)), "unknown",
            "无 .eprj3 工程索引，层身份映射无法建立；不能按文件名臆断铜层 / 辅助层身份。"),
            False)
    if eprj_error is not None and "module-unavailable" not in eprj_error:
        return (_make_check(
            "layers_vs_files", _side("eprj3 layers", None),
            _side("gerber files", len(gerber_files)), "blocked",
            f".eprj3 解析失败：{eprj_error}"), False)

    layer_table = _load_eprj3_layer_table(eprj_path)
    if not layer_table:
        return (_make_check(
            "layers_vs_files", _side("eprj3 layers", None),
            _side("gerber files", len(gerber_files)), "unknown",
            "工程内未见 LAYER 层表记录，层身份无法对照。"), False)

    declared: Dict[str, str] = {}
    for rec in layer_table:
        declared.setdefault(rec["layer_type"], rec["layer_name"])

    actual: List[Dict[str, str]] = []
    unknown_files: List[str] = []
    for p in gerber_files:
        name = p.name
        ltype = _classify_gerber_by_name(name)
        if ltype is None:
            unknown_files.append(name)
        actual.append({"file": name, "layer_type": ltype or "UNKNOWN",
                       "layer_name": declared.get(ltype) or ""})

    missing_declared: List[str] = []
    missing_aux: List[str] = []
    for ltype, lname in declared.items():
        if ltype in ("MULTI",) or ltype.startswith("TOP_ASSEMBLY") \
                or ltype.startswith("BOT_ASSEMBLY") or ltype == "MECHANICAL" \
                or ltype.startswith("COMPONENT") or ltype.startswith("PIN_"):
            continue  # 装配 / 机械 / 元件标记层不产出 Gerber
        kws = _LAYER_FILE_HINTS.get(ltype, (None,))[0]
        if ltype == "INNER" or ltype.startswith("INNER"):
            kws = ("innerlayer", ".g1", ".g2", ".g3", ".g4")
        if kws is None:
            continue
        hit = next((a["file"] for a in actual
                    if any(k in a["file"].lower() for k in kws)), None)
        if hit is None:
            label = f"{ltype}({lname})"
            if ltype in _COPPER_LAYER_TYPES or ltype == "INNER" \
                    or ltype.startswith("INNER"):
                missing_declared.append(label)
            else:
                missing_aux.append(label)

    fail_parts: List[str] = []
    if unknown_files:
        fail_parts.append("Gerber 文件无法映射到工程层表：" + ", ".join(unknown_files))
    if missing_declared:
        fail_parts.append("工程声明的铜层缺导出文件：" + ", ".join(missing_declared))

    mapping = "; ".join(
        f"{a['file']}→{a['layer_type']}"
        + (f"（{a['layer_name']}）" if a["layer_name"] else "")
        for a in actual)
    parts = [f"工程层表 {len(declared)} 类，Gerber 文件 {len(actual)} 个。"]
    if mapping:
        parts.append("映射：" + mapping + "。")
    if missing_aux:
        parts.append("辅助层未导出：" + ", ".join(missing_aux) + "。")

    if fail_parts:
        parts.insert(1, "；".join(fail_parts) + "。")
        return (_make_check(
            "layers_vs_files", _side("eprj3 layers", len(declared)),
            _side("gerber files", len(actual)), "fail", " ".join(parts)), True)

    return (_make_check(
        "layers_vs_files", _side("eprj3 layers", len(declared)),
        _side("gerber files", len(actual)), "pass", " ".join(parts)), False)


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
# 状态聚合
# --------------------------------------------------------------------------- #


def _classify_status(required_ok: bool, truth_state: str,
                     coverage_status: str,
                     mismatches: List[Dict[str, Any]],
                     checks: List[Dict[str, Any]]) -> str:
    """按优先级聚合顶层状态：blocked > blocked_by_truth > mismatch > partial > aligned。"""
    if not required_ok:
        return "blocked"
    if truth_state == "parse-error" or coverage_status == "insufficient":
        return "blocked_by_truth"
    if mismatches:
        return "mismatch"
    if any(c["status"] in ("unknown", "blocked") for c in checks):
        return "partial"
    return "aligned"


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
        blocked_check = _make_check(
            "required_files", _side("export_dir", None), _side("exists", 0), "fail",
            f"导出目录不存在：{export_dir}")
        return {
            "schema_version": SCHEMA_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "project": project.name,
            "export_dir": export_dir.name,
            "status": "blocked",
            "truth_coverage": {"declared": None, "actual": None, "ratio": None,
                                "status": "unknown"},
            "sources": {},
            "alignment_checks": [blocked_check],
            "mismatches": [],
            "summary": {"pass": 0, "fail": 1, "unknown": 0, "blocked": 0,
                        "truth_coverage_ratio": None},
        }

    sources = _collect_sources(export_dir)
    eprj_path, eprj_error, doc = _load_eprj3(project)
    coverage, _truth_path, truth_state, truth_detail = _truth_coverage(export_dir)

    netlist_check, netlist_mismatch = _check_netlist_nets(export_dir, doc, eprj_error)
    pads_check, pads_mismatch = _check_pads_truth_vs_gerber(
        export_dir, coverage, truth_state, truth_detail)
    bom_check, bom_mismatch = _check_bom_vs_placement(export_dir)
    layers_check, layers_mismatch = _check_layers_vs_files(
        export_dir, eprj_path, eprj_error)

    checks: List[Dict[str, Any]] = [
        _check_eprj3_parse(project, eprj_path, eprj_error, doc),
        netlist_check,
        _make_check(
            "netlist_vs_gerber_nets",
            _side("netlist", None), _side("gerber", None), "unknown",
            "RS-274X 无网络语义：Gerber 只记录光圈 / 坐标 / 走线几何，不含网络名"
            "归属，也不能由焊盘数或光圈尺寸反推网络数；网络对照须用网表或工程"
            "PAD_NET 记录。"),
        pads_check,
        bom_check,
        layers_check,
    ]
    required_check, required_ok = _check_required_files(export_dir)
    checks.append(required_check)
    checks.append(_check_sha256_stability(export_dir))

    mismatches: List[Dict[str, Any]] = []
    for check_item, is_mismatch in (
            (netlist_check, netlist_mismatch),
            (pads_check, pads_mismatch),
            (bom_check, bom_mismatch),
            (layers_check, layers_mismatch)):
        if is_mismatch:
            mismatches.append({
                "id": check_item["id"],
                "left": check_item["left"],
                "right": check_item["right"],
                "reason": check_item["reason"],
            })

    status = _classify_status(required_ok, truth_state, coverage["status"],
                               mismatches, checks)

    summary = {
        "pass": sum(1 for c in checks if c["status"] == "pass"),
        "fail": sum(1 for c in checks if c["status"] == "fail"),
        "unknown": sum(1 for c in checks if c["status"] == "unknown"),
        "blocked": sum(1 for c in checks if c["status"] == "blocked"),
        "truth_coverage_ratio": coverage["ratio"],
    }

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "project": project.name,
        "export_dir": export_dir.name,
        "status": status,
        "truth_coverage": coverage,
        "sources": sources,
        "alignment_checks": checks,
        "mismatches": mismatches,
        "summary": summary,
    }


# --------------------------------------------------------------------------- #
# 手写字段自检（无第三方 jsonschema 依赖）
# --------------------------------------------------------------------------- #

_REPORT_REQUIRED = ["schema_version", "generated_at", "project", "export_dir",
                    "status", "truth_coverage", "sources",
                    "alignment_checks", "mismatches", "summary"]
_CHECK_REQUIRED = ["id", "left", "right", "status", "reason"]
_MISMATCH_REQUIRED = ["id", "left", "right", "reason"]
_SIDE_REQUIRED = ["name", "value"]
_TRUTH_REQUIRED = ["declared", "actual", "ratio", "status"]
_TOP_STATUS = {"aligned", "partial", "blocked", "blocked_by_truth", "mismatch"}
_CHECK_STATUS = {"pass", "fail", "unknown", "blocked"}
_TRUTH_STATUS = {"ok", "insufficient", "unknown"}
_SUMMARY_KEYS = ("pass", "fail", "unknown", "blocked")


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

    coverage = report["truth_coverage"]
    for key in _TRUTH_REQUIRED:
        if key not in coverage:
            errors.append(f"truth_coverage 缺字段 {key}")
    if coverage.get("status") not in _TRUTH_STATUS:
        errors.append(f"truth_coverage.status 非法：{coverage.get('status')!r}")

    summary = report["summary"]
    for key in _SUMMARY_KEYS:
        if not isinstance(summary.get(key), int):
            errors.append(f"summary.{key} 应为整数")
    if "truth_coverage_ratio" not in summary:
        errors.append("summary 缺 truth_coverage_ratio")

    if not isinstance(report["sources"], dict):
        errors.append("sources 应为对象")
    else:
        for rel, meta in report["sources"].items():
            if not isinstance(meta, dict) or "bytes" not in meta or "sha256" not in meta:
                errors.append(f"sources[{rel}] 缺 bytes/sha256")

    if not isinstance(report["alignment_checks"], list):
        errors.append("alignment_checks 应为数组")
    else:
        for idx, check in enumerate(report["alignment_checks"]):
            for key in _CHECK_REQUIRED:
                if key not in check:
                    errors.append(f"alignment_checks[{idx}] 缺字段 {key}")
            if check.get("status") not in _CHECK_STATUS:
                errors.append(
                    f"alignment_checks[{idx}].status 非法：{check.get('status')!r}")
            for side_key in ("left", "right"):
                side = check.get(side_key) or {}
                for key in _SIDE_REQUIRED:
                    if key not in side:
                        errors.append(
                            f"alignment_checks[{idx}].{side_key} 缺字段 {key}")

    if not isinstance(report["mismatches"], list):
        errors.append("mismatches 应为数组")
    else:
        for idx, item in enumerate(report["mismatches"]):
            for key in _MISMATCH_REQUIRED:
                if key not in item:
                    errors.append(f"mismatches[{idx}] 缺字段 {key}")

    # summary 与 alignment_checks 一致性
    counts = {key: 0 for key in _SUMMARY_KEYS}
    for c in report["alignment_checks"]:
        counts[c["status"]] = counts.get(c["status"], 0) + 1
    for key in counts:
        if summary.get(key) != counts[key]:
            errors.append(
                f"summary.{key}={summary.get(key)} 与 checks 计数 {counts[key]} 不一致")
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
