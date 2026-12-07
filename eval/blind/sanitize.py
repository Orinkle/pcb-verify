"""eval/blind/sanitize.py —— 盲包生成：去标识化 + 中性层名 + 剥网络属性 + 盲键。

用法（仓库根目录）::

    python3 -m eval.blind.sanitize --source fixtures/blink/out --out out/blink-blind \\
        [--seed 1] [--clean] [--expect out/eval/baseline] [--source-label blink]

产出：

- ``<out>/package/``：被测方唯一可见的输入；只含 Gerber / 钻孔 / 可选 netlist
  与中性 ``manifest.json``；
- ``<out>/key.json``：盲键（标准答案），部署时放入 ``_key/`` 目录、权限 700，
  被测方不可读；
- ``<out>/assisted/``：保留源文件名与原始 ``%TO``，仅供内部对照，**不进盲包**。

去标识口径：

- 层文件重命名为中性名 ``L01.gbr`` / 钻孔 ``D01.drl``。当前内核按文件名前缀发现
  文件，兜底磁盘名保留 ``Gerber_`` / ``Drill_`` 前缀（见 manifest 的
  ``disk_name``）；层身份只靠文件头 ``%TF.FileFunction`` 与 manifest 表达。
- 删除 ``G04`` 注释行、README / ``.md`` / ``.txt`` 等文档、飞针测试表；
- 剥掉 ``%TO.*`` 对象网络属性与非身份 ``%TF``（软件 / 日期 / 工程 ID），
  只保留 ``%TF.FileFunction`` / ``%TF.FilePolarity``；
- pad-truth 默认不进盲包；netlist 默认可随包提供（合法输入）。

只依赖标准库；UTF-8、LF、无 BOM。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCHEMA_VERSION = "1.0.0"


class SanitizeError(ValueError):
    """盲包输入校验失败：源目录不可用 / 引用文件缺失 / 清单为空。

    CLI 捕获后非 0 退出，且不写出 package 与 key。
    """

_GERBER_EXTS = {
    ".gtl", ".gbl", ".gto", ".gbo", ".gts", ".gbs", ".gtp", ".gbp",
    ".gko", ".gdd", ".gbr", ".gp1", ".g1", ".g2", ".g3", ".g4",
}
_NET_EXTS = {".net"}

_RE_TO = re.compile(r"^\s*%TO")
_RE_TF_FF_PREFIX = re.compile(r"^\s*%TF\.FileFunction,")
_RE_TF_FF = re.compile(r"^\s*%TF\.FileFunction,([^*]+)\*%", re.MULTILINE)
_RE_TF_FP = re.compile(r"^\s*%TF\.FilePolarity,")

# 头属性方位词 → 中性 side 取值。
_SIDE_TOKENS = {
    "top": "top", "bot": "bottom", "bottom": "bottom",
    "inr": "inner", "inner": "inner",
}


# ---------------------------------------------------------------------------
# 文件分类与角色映射
# ---------------------------------------------------------------------------


def classify_file(name: str) -> str:
    """按文件名粗分：gerber / drill / netlist / pad_truth / other。"""
    low = name.lower()
    suffix = Path(name).suffix.lower()
    if name == "pad-truth.json":
        return "pad_truth"
    if low.startswith("gerber_") or suffix in _GERBER_EXTS:
        return "gerber"
    if low.startswith("drill_") or suffix == ".drl":
        return "drill"
    if suffix in _NET_EXTS or name == "netlist.net":
        return "netlist"
    return "other"


def _side_from_ff(parts: List[str]) -> Optional[str]:
    """从 FileFunction 分段里找 Top/Bot/Inr 方位词。"""
    for tok in reversed(parts):
        t = tok.strip().lower()
        if t in _SIDE_TOKENS:
            return _SIDE_TOKENS[t]
    return None


def _role_from_ff(ff: str) -> Tuple[str, Optional[str]]:
    """按 X2 FileFunction 判定 role：铜层 copper，其余图形层一律 gerber。"""
    parts = [p.strip() for p in ff.split(",") if p.strip()]
    if parts and parts[0].lower() == "copper":
        return "copper", _side_from_ff(parts)
    return "gerber", _side_from_ff(parts)


def _role_from_name(name: str) -> Tuple[str, Optional[str], Optional[str]]:
    """文件名兜底启发式：头属性缺失时使用；非铜图形层 role 记 gerber。"""
    low = name.lower()
    side = "bottom" if "bottom" in low else "top"
    if "bottomlayer" in low:
        return "copper", "Copper,L1,Bottom", "bottom"
    if "toplayer" in low:
        return "copper", "Copper,L1,Top", "top"
    if "innerlayer" in low:
        return "copper", "Copper,Inner", "inner"
    if "silkscreen" in low:
        return "gerber", f"Silkscreen,{side.capitalize()}Side", side
    if "soldermask" in low:
        return "gerber", f"SolderMask,{side.capitalize()}Side", side
    if "paste" in low:
        return "gerber", f"Paste,{side.capitalize()}Side", side
    if "outline" in low or low.endswith(".gko"):
        return "gerber", "Profile,Outline", None
    if "drawing" in low or low.endswith(".gdd"):
        return "gerber", "Drawing,TopSide", None
    return "gerber", "Gerber,Unspecified", None


def parse_file_function(text: str) -> Optional[str]:
    """读文件头前 4KB，取 ``%TF.FileFunction,<值>*%`` 原文；没有返回 None。"""
    match = _RE_TF_FF.search(text[:4096])
    return match.group(1).strip() if match else None


def resolve_gerber_role(
    text: str, name: str
) -> Tuple[str, Optional[str], Optional[str]]:
    """返回 ``(role, file_function, side)``。

    优先解析文件头真实 ``%TF.FileFunction``（保留原文，不覆盖）；头属性缺失时
    回退文件名启发式。role 词表：``copper`` / ``gerber`` / ``other``；非铜图形
    层（paste / silk / mask / outline / drawing）一律记 ``gerber``，层义放在
    ``file_function`` 字段。
    """
    header_ff = parse_file_function(text)
    if header_ff:
        role, side = _role_from_ff(header_ff)
        return role, header_ff, side
    return _role_from_name(name)


# ---------------------------------------------------------------------------
# 文本清洗
# ---------------------------------------------------------------------------


def scrub_gerber(text: str, file_function: Optional[str]) -> str:
    """剥 ``G04`` 注释、``%TO`` 网络属性与非身份 ``%TF``（软件/日期/工程 ID）；
    保留 ``FileFunction`` / ``FilePolarity``；缺 ``FileFunction`` 头时注入中性值。
    """
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: List[str] = []
    have_ff = False
    mo_index: Optional[int] = None
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("G04"):
            continue
        if _RE_TO.match(line):
            continue
        if line.lstrip().startswith("%TF"):
            if _RE_TF_FF_PREFIX.match(line):
                have_ff = True
            elif _RE_TF_FP.match(line):
                pass  # 极性属层身份，保留
            else:
                continue  # GenerationSoftware / CreationDate / ProjectId 等泄漏属性
        if stripped.startswith("%MO") and mo_index is None:
            mo_index = len(out)
        out.append(line)
    if file_function and not have_ff:
        ff_line = f"%TF.FileFunction,{file_function}*%"
        if mo_index is not None:
            out.insert(mo_index + 1, ff_line)
        else:
            out.insert(0, ff_line)
    return "\n".join(out).rstrip("\n") + "\n"


def scrub_drill(text: str) -> str:
    """剥钻孔注释里的导出器版本 / 日期 / 工程信息；保留 TYPE 与层角色注释。"""
    out: List[str] = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line.startswith(";"):
            low = line.lower()
            if ("easyeda" in low or "generator" in low
                    or re.search(r"\bv\d+\.\d+", low) or re.search(r"20\d\d-", low)):
                continue
        out.append(line)
    return "\n".join(out).rstrip("\n") + "\n"


# ---------------------------------------------------------------------------
# 盲键
# ---------------------------------------------------------------------------


def expected_from_run(run_dir: Path) -> Dict[str, Any]:
    """从参考运行目录的 findings/verdict 生成 expected 段。"""
    findings_p = run_dir / "findings.json"
    verdict_p = run_dir / "verdict.json"
    findings = (
        json.loads(findings_p.read_text(encoding="utf-8"))
        if findings_p.exists() else []
    )
    verdict = (
        json.loads(verdict_p.read_text(encoding="utf-8"))
        if verdict_p.exists() else {}
    )
    codes: List[Dict[str, Any]] = []
    for f in findings:
        coords = (f.get("evidence") or {}).get("coordinates_mm") or []
        at = (
            [round(float(coords[0]["x"]), 4), round(float(coords[0]["y"]), 4)]
            if coords else None
        )
        codes.append({"code": f["code"], "at_mm": at, "tol_mm": 0.1})
    severities = {f.get("severity", "important") for f in findings}
    clean = (
        verdict.get("verdict") == "equivalent"
        and not ({"blocker", "important"} & severities)
    )
    return {"verdict": verdict.get("verdict"), "clean": clean, "codes": codes}


def _parse_code_entry(raw: str) -> Dict[str, Any]:
    """解析 ``CODE`` 或 ``CODE@x,y`` 为盲键 codes 条目。"""
    if "@" in raw:
        code, coord = raw.rsplit("@", 1)
        x_str, y_str = coord.split(",", 1)
        return {
            "code": code.strip(),
            "at_mm": [float(x_str), float(y_str)],
            "tol_mm": 0.1,
        }
    return {"code": raw.strip(), "at_mm": None, "tol_mm": 0.1}


def validate_key(key: Dict[str, Any]) -> None:
    """校验盲键 schema；不合规抛 ``ValueError``。"""
    required = {"schema_version", "case_id", "source", "license",
                "expected", "withheld", "notes", "created_at"}
    missing = required - key.keys()
    if missing:
        raise ValueError(f"key 缺少字段: {sorted(missing)}")
    exp = key["expected"]
    for field in ("verdict", "clean", "codes"):
        if field not in exp:
            raise ValueError(f"expected 缺少字段: {field}")
    if not isinstance(exp["clean"], bool):
        raise ValueError("expected.clean 必须是 bool")
    for entry in exp["codes"]:
        if "code" not in entry:
            raise ValueError("codes 条目缺少 code")
        at = entry.get("at_mm")
        if at is not None and len(at) != 2:
            raise ValueError("at_mm 必须是 [x, y]")


# ---------------------------------------------------------------------------
# 盲包构建
# ---------------------------------------------------------------------------


def make_case_id(seed: Optional[str], source: Path) -> str:
    """同输入同 seed 得到同一 case id；无 seed 时随机 6 位十六进制。"""
    if seed is not None:
        digest = hashlib.sha256(
            f"{seed}|{source.resolve()}".encode("utf-8")
        ).hexdigest()[:6]
    else:
        digest = secrets.token_hex(3)
    return f"case-{digest}"


def build_blind(
    source: Path,
    out: Path,
    *,
    seed: Optional[str] = None,
    clean: bool = False,
    expect_dir: Optional[Path] = None,
    verdict: Optional[str] = None,
    source_label: str = "unknown",
    license_: str = "internal",
    keep_netlist: bool = True,
    keep_pad_truth: bool = False,
    notes: str = "",
    created_at: Optional[str] = None,
    extra_codes: Optional[List[Dict[str, Any]]] = None,
    expected_exit_code: Optional[int] = None,
    pad_truth_src: Optional[Path] = None,
) -> Dict[str, Any]:
    """生成盲包 + 盲键 + assisted 对照目录，返回盲键 dict。"""
    if not source.exists():
        raise SanitizeError(f"--source 目录不存在: {source}")
    if not source.is_dir():
        raise SanitizeError(f"--source 不是目录: {source}")
    if expect_dir is not None and not expect_dir.is_dir():
        raise SanitizeError(
            f"--expect 参考运行目录不存在或不是目录: {expect_dir}")
    if pad_truth_src is not None and not pad_truth_src.is_file():
        raise SanitizeError(f"--pad-truth 文件不存在: {pad_truth_src}")

    entries: List[Tuple[str, Path, Path]] = []
    for root, _dirs, files in os.walk(source):
        for name in sorted(files):
            full = Path(root) / name
            rel = full.relative_to(source)
            entries.append((classify_file(name), rel, full))
    entries.sort(key=lambda e: str(e[1]))

    recognizable = [e for e in entries if e[0] in ("gerber", "drill")]
    if not recognizable:
        raise SanitizeError(
            f"源目录未发现可识别的 Gerber/钻孔层文件: {source}")

    case_id = make_case_id(seed, source)
    pkg_dir = out / "package"
    assisted_dir = out / "assisted"
    pkg_dir.mkdir(parents=True, exist_ok=True)
    assisted_dir.mkdir(parents=True, exist_ok=True)

    manifest_files: List[Dict[str, Any]] = []
    gerber_n = 0
    drill_n = 0
    withheld: List[str] = []
    pad_truth_included = False

    for kind, rel, full in entries:
        if kind == "pad_truth":
            if keep_pad_truth:
                shutil.copy2(full, pkg_dir / "pad-truth.json")
                manifest_files.append({
                    "name": "pad-truth.json", "disk_name": "pad-truth.json",
                    "kind": "pad_truth", "role": "pad_truth",
                })
                pad_truth_included = True
            else:
                withheld.append("pad-truth.json")
            _copy_assisted(assisted_dir, rel, full)
            continue

        if kind == "netlist":
            if keep_netlist:
                shutil.copy2(full, pkg_dir / "netlist.net")
                manifest_files.append({
                    "name": "netlist.net", "disk_name": "netlist.net",
                    "kind": "netlist", "role": "netlist",
                })
            else:
                withheld.append("netlist.net")
            _copy_assisted(assisted_dir, rel, full)
            continue

        if kind == "gerber":
            gerber_n += 1
            canon = f"L{gerber_n:02d}.gbr"
            disk = f"Gerber_{canon}"
            text = full.read_text(encoding="utf-8", errors="replace")
            role, ff, side = resolve_gerber_role(text, full.name)
            scrubbed = scrub_gerber(text, ff)
            (pkg_dir / disk).write_text(
                scrubbed, encoding="utf-8", newline="\n")
            manifest_files.append({
                "name": canon, "disk_name": disk, "kind": "gerber",
                "role": role, "side": side, "file_function": ff,
            })
            _copy_assisted(assisted_dir, rel, full)
            continue

        if kind == "drill":
            drill_n += 1
            canon = f"D{drill_n:02d}.drl"
            disk = f"Drill_D{drill_n:02d}.DRL"
            text = full.read_text(encoding="utf-8", errors="replace")
            (pkg_dir / disk).write_text(
                scrub_drill(text), encoding="utf-8", newline="\n")
            manifest_files.append({
                "name": canon, "disk_name": disk, "kind": "drill",
                "role": "drill",
            })
            _copy_assisted(assisted_dir, rel, full)
            continue

        # 文档 / 飞针表 / 其他附件：不进盲包，也不进 assisted 对照目录。
        withheld.append(f"excluded:{rel.name}")

    if keep_pad_truth and pad_truth_src and not pad_truth_included:
        shutil.copy2(pad_truth_src, pkg_dir / "pad-truth.json")
        manifest_files.append({
            "name": "pad-truth.json", "disk_name": "pad-truth.json",
            "kind": "pad_truth", "role": "pad_truth",
        })
        pad_truth_included = True
    elif not keep_pad_truth and pad_truth_src:
        withheld.append("pad-truth.json")

    if not manifest_files:
        # 双保险：清单为空时回滚已写目录，不留下半成品 package / key。
        shutil.rmtree(pkg_dir, ignore_errors=True)
        shutil.rmtree(assisted_dir, ignore_errors=True)
        raise SanitizeError("盲包文件清单为空，未生成盲包")

    manifest = {
        "case_id": case_id,
        "format": "blind-package/1.0.0",
        "files": manifest_files,
        "netlist": "netlist.net" if keep_netlist else None,
        "compat_note": (
            "disk_name 保留当前内核可发现的前缀；中性身份由 file_function "
            "与本 manifest 表达。内核支持纯中性名后可去掉前缀。"
        ),
    }
    (pkg_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8", newline="\n",
    )

    if expect_dir:
        expected = expected_from_run(Path(expect_dir))
    else:
        expected = {"verdict": None, "clean": False, "codes": []}
    if clean:
        expected = {"verdict": "equivalent", "clean": True, "codes": []}
    if verdict:
        expected["verdict"] = verdict
    if extra_codes:
        expected["codes"] = list(extra_codes)
    if expected_exit_code is not None:
        expected["exit_code"] = expected_exit_code
    expected.setdefault("clean", False)
    expected.setdefault("codes", [])

    withheld += [
        "source file names",
        "%TO net attributes",
        "G04 comments",
        "source project metadata (version/date/author)",
        "source project files",
    ]
    withheld = list(dict.fromkeys(withheld))

    if created_at is None:
        created_at = datetime.now(timezone.utc).astimezone().isoformat(
            timespec="seconds")

    key: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "case_id": case_id,
        "source": source_label,
        "license": license_,
        "expected": expected,
        "withheld": withheld,
        "notes": notes,
        "created_at": created_at,
    }
    validate_key(key)
    (out / "key.json").write_text(
        json.dumps(key, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8", newline="\n",
    )
    return key


def _copy_assisted(assisted_dir: Path, rel: Path, full: Path) -> None:
    target = assisted_dir / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(full, target)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        prog="eval.blind.sanitize", description="生成盲包 / 盲键 / assisted 对照目录")
    ap.add_argument("--source", required=True, help="生产包目录")
    ap.add_argument("--out", required=True, help="输出目录")
    ap.add_argument("--seed", help="确定性种子；同输入同 seed 产出同一 case id")
    ap.add_argument("--clean", action="store_true",
                    help="干净板：clean=true、codes=[]、verdict=equivalent")
    ap.add_argument("--expect", help="参考运行目录（findings.json / verdict.json）")
    ap.add_argument("--verdict", help="覆盖 expected.verdict")
    ap.add_argument("--expect-code", action="append", default=[],
                    help="显式期望 code；格式 CODE 或 CODE@x,y（可重复）")
    ap.add_argument("--exit-code", type=int, dest="expected_exit_code",
                    help="期望的进程退出码（可选）")
    ap.add_argument("--source-label", default="unknown",
                    help="盲键内部来源标记（不写源工程名）")
    ap.add_argument("--license", default="internal")
    ap.add_argument("--keep-netlist", dest="keep_netlist", action="store_true",
                    default=True, help="随包提供 netlist（默认开）")
    ap.add_argument("--drop-netlist", dest="keep_netlist", action="store_false",
                    help="不随包提供 netlist")
    ap.add_argument("--keep-pad-truth", dest="keep_pad_truth", action="store_true",
                    help="把 pad-truth 放进盲包（默认不给）")
    ap.add_argument("--pad-truth", dest="pad_truth",
                    help="外部 pad-truth.json；配合 --keep-pad-truth 拷入盲包")
    ap.add_argument("--withhold-pad-truth", dest="keep_pad_truth",
                    action="store_false", help="不给 pad-truth（默认）")
    ap.add_argument("--notes", default="", help="盲键备注")
    ap.add_argument("--created-at", help="覆盖 created_at（幂等测试用）")
    return ap.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = _parse_args(argv)
    try:
        key = build_blind(
            Path(args.source), Path(args.out),
            seed=args.seed, clean=args.clean,
            expect_dir=Path(args.expect) if args.expect else None,
            verdict=args.verdict, source_label=args.source_label,
            license_=args.license, keep_netlist=args.keep_netlist,
            keep_pad_truth=args.keep_pad_truth, notes=args.notes,
            created_at=args.created_at,
            extra_codes=[_parse_code_entry(c) for c in args.expect_code],
            expected_exit_code=args.expected_exit_code,
            pad_truth_src=Path(args.pad_truth) if args.pad_truth else None,
        )
    except SanitizeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"case_id={key['case_id']}")
    print(f"package={Path(args.out) / 'package'}")
    print(f"key={Path(args.out) / 'key.json'}")
    print(f"assisted={Path(args.out) / 'assisted'}（仅内部对照，不进盲包）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
