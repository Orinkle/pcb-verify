"""kernel/package.py —— W4 生产包发现、单位换算与真值加载。

- 扫描生产包目录（可含子目录）：``Gerber_*.G*`` 铜层 / 阻焊 / 丝印等文件、
  ``Drill_*.DRL`` 钻孔文件；可选 pnp / bom / 网表 / pad-truth。
- 若包根目录存在 ``manifest.json``，则按其 ``files[].role`` 决定文件用途
  （``copper`` / ``drill`` / ``netlist`` / ``pad_truth`` / ``other``），
  文件名不再参与判断；层身份仍以 ``%TF.FileFunction`` 为准。
- 三套单位换算集中在 :func:`to_mm`：``mm`` / ``mil`` / ``inch`` /
  ``0.01 inch``。解析层之上不再做单位换算。
- Protel2 网表解析、pad-truth JSON 加载；Mode A / B 判定。

只依赖标准库。
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from kernel import drill as drill_mod
from kernel import gerber as gerber_mod
from kernel import gerber_drill as gerber_drill_mod
from kernel.model import (
    KernelError,
    Package,
    ParseError,
    ParseWarning,
    UnsupportedFeature,
)

# 换算系数（mm）。1 inch = 25.4 mm；1 mil = 0.0254 mm；0.01 inch = 0.254 mm。
_UNIT_FACTORS = {
    "mm": 1.0,
    "mil": 0.0254,
    "inch": 25.4,
    "0.01inch": 0.254,
    "0.01in": 0.254,
}

GERBER_PREFIX = "Gerber_"
DRILL_PREFIX = "Drill_"
DRILL_SUFFIX = ".DRL"

_MANIFEST_NAME = "manifest.json"
# manifest role -> discover 分组；manifest 只区分铜层 / 钻孔 / 网表 / 真值，
# 铜层内部身份（Top/Bottom/Inner）仍由 %TF.FileFunction 判定。
_ROLE_TO_GROUP = {
    "copper": "gerber",
    "gerber": "gerber",
    "drill": "drill",
    "netlist": "netlist",
    "pad_truth": "pad_truth",
}
# sanitize 写入的 kind 字段：与 role 并行的文件类别兜底。
_KIND_TO_GROUP = {
    "gerber": "gerber",
    "drill": "drill",
    "netlist": "netlist",
    "pad_truth": "pad_truth",
}
# 非前缀时代的 Gerber 后缀兜底；进 gerber 组后仍由 FileFunction 判铜层身份。
_GERBER_SUFFIXES = {
    ".gbr", ".gtl", ".gbl", ".gto", ".gbo", ".gts", ".gbs", ".gko",
    ".gml", ".gp1", ".g1", ".g2", ".g3", ".g4",
}

_PIN_RE = re.compile(r"^([A-Za-z_][\w]*)-(\w+)\s")
_RE_COORD = re.compile(r"X(-?[\d.]+)Y(-?[\d.]+)")


def _unsupported_marker(exc: UnsupportedFeature, source: str, name: str
                        ) -> Dict[str, object]:
    """把解析层未支持特性 / 错误转成留痕标记，附文件名、行号、坐标（可取时）。"""
    detail = exc.detail or ""
    coord = _RE_COORD.search(detail)
    marker: Dict[str, object] = {
        "feature": exc.feature, "file": name, "line": exc.line,
        "detail": detail, "source": source,
    }
    if coord:
        marker["x"] = float(coord.group(1))
        marker["y"] = float(coord.group(2))
    return marker


class PackageLoadError(KernelError):
    """生产包发现 / 真值加载失败。"""


def to_mm(value: float, unit: str) -> float:
    """把 ``value`` 按 ``unit`` 换算成 mm。

    支持：``mm`` / ``mil`` / ``inch`` / ``0.01inch``（含 ``0.01 in`` 写法）。
    未知单位显式报错，不猜默认值。
    """
    key = (unit or "mm").strip().lower().replace(" ", "")
    if key not in _UNIT_FACTORS:
        raise PackageLoadError(f"unsupported coordinate unit: {unit!r}")
    return float(value) * _UNIT_FACTORS[key]


def _iter_files(package_dir: str) -> List[str]:
    matches: List[str] = []
    for root, _dirs, files in os.walk(package_dir):
        for name in files:
            matches.append(os.path.join(root, name))
    return sorted(matches)


# 非铜层文件名关键字（小写匹配）：掩膜 / 丝印 / 钢网 / 图例 / 板框 / 钻孔图等，
# 不参与网络重建；解析失败也不允许拖垮整板核验。
_NON_COPPER_NAME_HINTS = (
    "silkscreen", "mask", "paste", "outline", "cutout", "drawing",
    "drill", "dimension", "stiffener", "property", "legend", "document",
)
_COPPER_SUFFIX_RE = re.compile(r"\.g\d+$|\.gp\d*$")


def is_copper_filename(name: str) -> bool:
    """按文件名判断是否为铜层 Gerber。

    优先规则：命中非铜层关键字（mask/silkscreen/paste/outline/drawing…）
    直接跳过；其余按层名 Top/Bottom/Inner 或后缀 ``.GTL/.GBL/.G1/.GP1`` 判定。
    真正的 ``%TF.FileFunction,Copper,…`` 以解析结果为准，但非铜层文件
    不进入解析，避免其图例光圈 / 异形结构导致整包失败。
    """
    low = name.lower()
    if any(h in low for h in _NON_COPPER_NAME_HINTS):
        return False
    if _COPPER_SUFFIX_RE.search(low):
        return True
    return any(tag in low for tag in ("toplayer", "bottomlayer", "innerlayer"))


def _filefunction_copper(path: str) -> Optional[bool]:
    """预读 Gerber 头部 ``%TF.FileFunction`` 判断铜层；读不到返回 None。

    只扫前若干行头属性，不解析光圈 / 图形，避免图例层异形结构在
    分类阶段就抛解析错误。
    """
    try:
        with open(path, encoding="ascii", errors="replace") as fh:
            for _ in range(80):
                line = fh.readline()
                if not line:
                    break
                if line.startswith("%TF.FileFunction"):
                    return "copper" in line.lower()
    except OSError:
        return None
    return None


def classify_copper(path: str, name: str) -> bool:
    """铜层判定：优先 ``%TF.FileFunction`` 含 Copper，缺失再按文件名识别。"""
    ff = _filefunction_copper(path)
    if ff is not None:
        return ff
    return is_copper_filename(name)


def _load_manifest(package_dir: str
                    ) -> Optional[Tuple[Dict[str, str], List[Dict[str, str]]]]:
    """读取包根 ``manifest.json``；无文件返回 None。

    返回 ``(role_map, skipped)``：``role_map`` 为完整路径 -> role；
    ``skipped`` 为未知 role 的留痕条目。manifest 指向的文件必须存在，
    缺失直接报错，不静默跳过。
    """
    path = os.path.join(package_dir, _MANIFEST_NAME)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise PackageLoadError(f"invalid manifest.json: {exc}") from exc
    entries = data.get("files")
    if not isinstance(entries, list):
        raise PackageLoadError("manifest.json: 'files' must be a list")
    role_map: Dict[str, str] = {}
    skipped: List[Dict[str, str]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise PackageLoadError("manifest.json: file entries must be objects")
        name = entry.get("name")
        if not name:
            raise PackageLoadError("manifest.json: file entry missing 'name'")
        # 磁盘实际文件名取 disk_name（兼容保留前缀的兜底名），缺省回退 name。
        disk_name = entry.get("disk_name") or name
        kind = str(entry.get("kind") or "").lower()
        role = str(entry.get("role") or kind or "other").lower()
        full = os.path.join(package_dir, disk_name)
        if not os.path.isfile(full):
            raise PackageLoadError(
                f"manifest.json references missing file: {disk_name}")
        # role 优先；缺省按 kind 归类；仍归不出时按后缀兜底。Gerber 类文件
        # 一律进 gerber 组，铜 / 非铜身份由 %TF.FileFunction 在解析期判定，
        # 不许在 manifest 路由阶段把带 Copper 头属性的文件静默排除。
        group = (_ROLE_TO_GROUP.get(role) or _KIND_TO_GROUP.get(kind)
                 or ("gerber" if Path(disk_name).suffix.lower()
                     in _GERBER_SUFFIXES else None))
        # Gerber 形式钻孔（FileFunction Plated/NonPlated）进 drill 组，
        # 不进铜层组。
        if group == "gerber" and gerber_drill_mod.is_gerber_drill_file(full):
            group = "drill"
        if group is None:
            skipped.append({"file": name,
                            "reason": f"unknown manifest role: {role}"})
            group = "other"
        role_map[full] = group
    return role_map, skipped


def discover(package_dir: str) -> Dict[str, List[str]]:
    """把生产包文件分成 gerber / drill / netlist / pad_truth / other。

    有 ``manifest.json`` 时按 role 路由（文件名中性，不参与判断）；
    无 manifest 时保持既有前缀 / 后缀文件名逻辑，行为不变。
    """
    if not os.path.isdir(package_dir):
        raise PackageLoadError(f"package directory not found: {package_dir}")
    groups: Dict[str, List[str]] = {
        "gerber": [], "drill": [], "netlist": [], "pad_truth": [], "other": [],
    }
    manifest = _load_manifest(package_dir)
    if manifest is not None:
        role_map, skipped = manifest
        for full, group in role_map.items():
            groups[group].append(full)
        groups["skipped"] = skipped
        return groups

    for full in _iter_files(package_dir):
        name = os.path.basename(full)
        upper = name.upper()
        if name.startswith(GERBER_PREFIX):
            groups["gerber"].append(full)
        elif name.startswith(DRILL_PREFIX) and upper.endswith(DRILL_SUFFIX):
            groups["drill"].append(full)
        elif upper.endswith(".NET") or name == "netlist.net":
            groups["netlist"].append(full)
        elif name == "pad-truth.json":
            groups["pad_truth"].append(full)
        elif Path(name).suffix.lower() in _GERBER_SUFFIXES:
            # 头属性路由：Gerber 形式钻孔进 drill 组，其余进 gerber 组。
            if gerber_drill_mod.is_gerber_drill_file(full):
                groups["drill"].append(full)
            else:
                groups["gerber"].append(full)
        else:
            groups["other"].append(full)
    return groups


def load_package(package_dir: str) -> Package:
    """解析生产包目录，组装 :class:`Package`。

    非铜层（掩膜 / 丝印 / 钢网 / 图例 / 板框）跳过并留痕，不算失败；
    铜层 / 钻孔解析期的 ``UnsupportedFeature`` / ``ParseError`` 记录到
    ``package.parse_unsupported``，不中断整板核验，交 equivalence 映射 finding。
    """
    groups = discover(package_dir)
    layers: Dict[str, object] = {}
    drills: List[object] = []
    slots: List[object] = []
    warnings: List[ParseWarning] = []
    source_files: List[str] = []
    skipped: List[Dict[str, str]] = []
    skipped.extend(groups.get("skipped", []))
    parse_unsupported: List[Dict[str, object]] = []
    unit = "MM"

    for path in groups["gerber"]:
        name = os.path.basename(path)
        if not classify_copper(path, name):
            skipped.append({
                "file": name,
                "reason": "non-copper layer (mask/silkscreen/paste/legend/outline/"
                          "drawing/document); excluded from net reconstruction",
            })
            continue
        try:
            layer = gerber_mod.parse_gerber_file(path)
        except UnsupportedFeature as exc:
            parse_unsupported.append(_unsupported_marker(exc, "gerber", name))
            continue
        except ParseError as exc:
            parse_unsupported.append({
                "feature": "parse-error", "file": name, "line": exc.line,
                "detail": exc.message, "source": "gerber",
            })
            continue
        layers[layer.name] = layer
        warnings.extend(layer.warnings)
        source_files.append(name)

    gerber_drill_files: List[str] = []
    for path in groups["drill"]:
        name = os.path.basename(path)
        try:
            if gerber_drill_mod.is_gerber_drill_file(path):
                result = gerber_drill_mod.parse_gerber_drill_file(path)
                gerber_drill_files.append(name)
            else:
                result = drill_mod.parse_drill_file(path)
        except UnsupportedFeature as exc:
            parse_unsupported.append(_unsupported_marker(exc, "drill", name))
            continue
        except ParseError as exc:
            parse_unsupported.append({
                "feature": "parse-error", "file": name, "line": exc.line,
                "detail": exc.message, "source": "drill",
            })
            continue
        drills.extend(result.hits)
        slots.extend(result.slots)
        source_files.append(name)
        if getattr(result, "unit", "MM") == "IN":
            unit = "IN"

    package = Package(
        layers=layers,  # type: ignore[arg-type]
        drills=drills,  # type: ignore[arg-type]
        slots=slots,  # type: ignore[arg-type]
        unit=unit,
        source_files=source_files,
        warnings=warnings,
    )
    # NPTH 机械孔留痕：数量与来源文件写入 metadata，不静默丢；上层不报未匹配。
    npth = [d for d in drills if not getattr(d, "plated", True)]
    if npth:
        package.metadata["npth_drills"] = str(len(npth))
        package.metadata["npth_files"] = ", ".join(
            sorted({str(d.source_file) for d in npth if d.source_file}))
    # Gerber 形式钻孔留痕：命中数与来源文件写入 metadata，不静默丢。
    if gerber_drill_files:
        gerber_drill_set = set(gerber_drill_files)
        gerber_drill_hits = [d for d in drills
                             if d.source_file in gerber_drill_set]
        package.metadata["gerber_drills"] = str(len(gerber_drill_hits))
        package.metadata["gerber_drill_files"] = ", ".join(
            sorted(gerber_drill_set))
    # 附加留痕字段（model.py 冻结不改，以实例属性绕过，见 connectivity docstring）。
    package.skipped_files = skipped  # type: ignore[attr-defined]
    package.parse_unsupported = parse_unsupported  # type: ignore[attr-defined]
    # 原始进入 gerber 解析组的文件清单：供空解析护栏判定「包里有没有层文件」。
    package.raw_gerber_files = list(groups["gerber"])  # type: ignore[attr-defined]
    return package


def load_netlist(path: str) -> Tuple[Dict[str, List[str]], Dict[str, str]]:
    """解析 Protel2 网表。

    返回 ``(nets, pin_net)``：``nets`` 网络名 -> ``[ref.pin]``；
    ``pin_net`` ``ref.pin`` -> 网络名。
    """
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read().replace("\r\n", "\n").replace("\r", "\n")

    nets: Dict[str, List[str]] = {}
    pin_net: Dict[str, str] = {}
    for block in re.findall(r"\((.*?)\)", text, re.S):
        fields = [x.strip() for x in block.strip().split("\n") if x.strip()]
        if len(fields) < 2:
            continue
        net_name = fields[0]
        pins: List[str] = []
        for raw in fields[1:]:
            m = _PIN_RE.match(raw + " ")
            if m:
                pin = f"{m.group(1)}.{m.group(2)}"
                pins.append(pin)
                pin_net[pin] = net_name
        if net_name and pins:
            nets[net_name] = sorted(pins)
    return nets, pin_net


def load_pad_truth(path: str) -> Dict[str, Tuple[str, float, float]]:
    """加载焊盘级真值 JSON。

    返回 ``ref.pin -> (net, x_mm, y_mm)``；坐标按文件声明单位换算 mm，
    未声明时按 mil（嘉立创导出口径）。
    """
    with open(path, encoding="utf-8", errors="replace") as fh:
        data = json.load(fh)
    unit = data.get("lengthUnit", "mil")
    pads: Dict[str, Tuple[str, float, float]] = {}
    for entry in data.get("pads", []):
        ref = entry.get("ref") or "?"
        num = str(entry.get("num"))
        key = f"{ref}.{num}"
        x = to_mm(float(entry["x"]), unit)
        y = to_mm(float(entry["y"]), unit)
        pads[key] = (entry.get("net", "") or "", x, y)
    return pads


def classify_no_net(pad_truth: Dict[str, Tuple[str, float, float]],
                    pin_net: Dict[str, str]) -> set:
    """无网络焊盘：pad-truth 网络为空，或网表中无归属的引脚。"""
    no_net: set = set()
    for pin, (net, _x, _y) in pad_truth.items():
        if not net:
            no_net.add(pin)
    for pin in pin_net:
        if pin not in pad_truth:
            continue
    return no_net


def detect_mode(has_pad_truth: bool, eprj3_path: Optional[str]) -> str:
    """Mode A：有焊盘级真值或 .eprj3 工程；Mode B：只有生产包 + 网表。"""
    return "A" if (has_pad_truth or eprj3_path) else "B"
