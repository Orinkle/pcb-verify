"""tools.jlc.eprj3 —— ``.eprj3`` 工程最小只读摄取库。

只解析嘉立创 EDA 专业版文件夹化工程（``.eprj3``），抽取
``PAD_NET``（焊盘-网络关联）、``NET``、``COMPONENT`` 三类记录，
输出统一计数与明细；**全程只读**，不写、不改工程目录里的任何文件。

支持两种形态（与 ``docs/research/jlc-cli.md`` §3 一致）：

(a) **索引 JSON 文件**：路径直接指向 ``<name>.eprj3`` 索引文件，
    ``pcb/``、``sch/`` 子目录位于索引文件旁（fixture 即此形态）。
(b) **文件夹化目录**：路径指向 ``<name>.eprj3/`` 目录，目录内含
    索引 JSON 与 ``pcb/``、``sch/`` 子目录。

字段拿不到一律填 ``None`` 并记入 ``warnings``，不猜测、不补默认值。
只依赖 Python 标准库。

完整性 gate
-----------
外部工程存在「记录头还在、body 真值被剥离」的上传形态（行内只剩
``header|||``，body 解析为空 dict）。此类工程解析不报错，但抽出的
网络 / 器件明细是假结论。``load()`` 因此对 ``COMPONENT``、``PAD_NET``
两类关键记录统计 body 完整率，返回 ``integrity`` 与 ``degraded`` 标记；
**只追加键**，既有键名与语义不变。
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# 1 mil = 0.0254 mm（与 fixtures/blink/README.md、kernel/package.py 同口径）。
_MIL_TO_MM = 0.0254

_SUPPORTED_FORMS = (
    "supported forms: (a) a single .eprj3 index JSON file; "
    "(b) a folder containing a .eprj3 index JSON plus pcb/ sch/ subdirectories"
)

# 完整性 gate 阈值（``integrity[*].ratio`` = 非空 body 占比，越大越完整）。
#
# 实测来源：2026-12-09 在本 worktree 内对三个本地样本逐行统计
# （COMPONENT / PAD_NET 记录条数，body 为空 dict 记为 empty）：
#
#   样本                              COMPONENT total/empty/ratio   PAD_NET total/empty/ratio
#   fixtures/blink/blink.eprj3        3 / 0 / 1.0000                6 / 0 / 1.0000
#   stm32ruler/STM32Ruler_Demo.eprj3  76 / 44 / 0.4211              394 / 213 / 0.4594
#   passkeyband/RealPassKeyBand.eprj3 78 / 28 / 0.6410              269 / 62 / 0.7695
#
# 完整样本（blink）两类记录 ratio 最大值 = 1.0000；剥离样本 ratio 最小值
# = 0.4211（stm32ruler COMPONENT）。阈值取 0.90，落在
# (0.4211, 1.0000) 空档内：
#   - 距完整样本下界余量 1.0000 - 0.90 = 0.1000，blink 不会被误判 degraded；
#   - 距最接近的剥离样本最弱类型（passkeyband COMPONENT 0.6410）余量
#     0.90 - 0.6410 = 0.2590，stm32ruler / passkeyband 都不会被放过。
# 某类记录条数为 0 时该类不参与判定（ratio 记 1.0）。
_INTEGRITY_MIN_RATIO = 0.90

# 纳入完整性统计的关键记录类型（新增类型只在此处与 integrity 装配处追加）。
_INTEGRITY_RECORD_TYPES = ("COMPONENT", "PAD_NET")


class Eprj3Error(Exception):
    """工程摄取失败。

    消息必须写清：路径 + 缺什么 + 支持哪种形态。
    """


def _error(path: str | Path, what: str) -> Eprj3Error:
    return Eprj3Error(f"{what} (path: {path}); {_SUPPORTED_FORMS}")


# --------------------------------------------------------------------------- #
# 索引 JSON
# --------------------------------------------------------------------------- #

def _load_index(path: Path) -> Dict[str, Any]:
    """读取并校验索引 JSON；非对象 / 非法 JSON 抛 :class:`Eprj3Error`。"""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise _error(path, f"cannot read index file: {type(exc).__name__}: {exc}")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise _error(path, f"index file is not valid JSON: {exc}")
    if not isinstance(data, dict):
        raise _error(path, "index file is not a JSON object")
    return data


def _resolve_index(path: Path) -> Tuple[Path, Path]:
    """解析输入路径，返回 ``(索引文件, 工程根目录)``。

    文件形态：根目录 = 索引文件所在目录。
    目录形态：在目录内找 ``*.eprj3`` 索引文件；找不到抛 :class:`Eprj3Error`。
    """
    if not path.exists():
        raise _error(path, "path does not exist")
    if path.is_file():
        return path, path.parent
    if not path.is_dir():
        raise _error(path, "path is neither a file nor a directory")

    candidates = sorted(
        p for p in path.iterdir()
        if p.is_file() and p.name.endswith(".eprj3")
    )
    if not candidates:
        raise _error(path, "no .eprj3 index file found inside folder")
    return candidates[0], path


# --------------------------------------------------------------------------- #
# 文档行解析（.epcb2 / .esch2：每行 ``<header-json>||<body-json>|``）
# --------------------------------------------------------------------------- #

def _iter_doc_rows(path: Path) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
    rows: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                parts = line.split("||")
                header: Dict[str, Any] = {}
                body: Dict[str, Any] = {}
                if parts and parts[0]:
                    try:
                        header = json.loads(parts[0])
                    except json.JSONDecodeError:
                        header = {}
                if len(parts) > 1:
                    raw = parts[1].rstrip("|")
                    if raw:
                        try:
                            body = json.loads(raw)
                        except json.JSONDecodeError:
                            body = {}
                rows.append((header, body))
    except OSError:
        return rows
    return rows


def _split_segments(rows: List[Tuple[Dict[str, Any], Dict[str, Any]]]
                    ) -> List[Dict[str, Any]]:
    """按 ``DOCHEAD`` 把文档行切成若干嵌入文档段。"""
    segments: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None
    for header, body in rows:
        if header.get("type") == "DOCHEAD":
            if current is not None:
                segments.append(current)
            current = {"head": body, "rows": []}
        elif current is not None:
            current["rows"].append((header, body))
    if current is not None:
        segments.append(current)
    return segments


def _attr_value(attrs: List[Dict[str, Any]], key: str) -> Optional[Any]:
    for attr in attrs:
        if attr.get("key") == key:
            return attr.get("value")
    return None


def _device_name(raw: Any) -> Optional[str]:
    """从 ``DeviceName`` JSON 字符串里取器件名；失败返回 ``None``，不猜。"""
    if not isinstance(raw, str) or not raw:
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if isinstance(parsed, dict) and parsed.get("name"):
        return str(parsed["name"])
    return None


def _as_float(value: Any) -> Optional[float]:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _rotate(dx: float, dy: float, angle_deg: Any) -> Tuple[float, float]:
    """按器件放置角度旋转相对焊盘坐标；角度缺失 / 非法按 0° 处理。"""
    angle = _as_float(angle_deg)
    if angle is None:
        angle = 0.0
    rad = math.radians(angle)
    cos_a, sin_a = math.cos(rad), math.sin(rad)
    return dx * cos_a - dy * sin_a, dx * sin_a + dy * cos_a


# --------------------------------------------------------------------------- #
# 主入口
# --------------------------------------------------------------------------- #

def load(path: str | Path) -> Dict[str, Any]:
    """只读摄取 ``.eprj3`` 工程。

    返回::

        {
          "index": {...},          # 原始索引 JSON（dict）
          "pads": [...],           # 每项至少 x_mm/y_mm/net/layer
          "nets": [...],           # 每项 {name, pad_count}
          "components": [...],     # 每项 {refdes, value, x_mm, y_mm}
          "counts": {"pads", "nets", "components", "sheets"},
          "integrity": {           # 关键记录 body 完整率（只追加键）
            "COMPONENT": {"total", "empty", "ratio"},
            "PAD_NET":   {"total", "empty", "ratio"},
          },
          "degraded": bool,        # 任一关键记录类型 ratio < 阈值 → True
          "warnings": [str],
        }

    ``integrity[*].ratio`` 为非空 body 占比（``(total - empty) / total``，
    total 为 0 时记 1.0）；``total`` 对应该类型记录的实际条数，
    ``empty`` 对应 body 为空 dict 的条数。

    解析失败抛 :class:`Eprj3Error`；字段缺失填 ``None`` 并记 warning。
    """
    warnings: List[str] = []
    src = Path(path)

    index_file, root = _resolve_index(src)
    index = _load_index(index_file)

    profile = index.get("profile")
    if not isinstance(profile, dict):
        profile = {}
        warnings.append("index: profile missing or not an object")

    sheets = profile.get("sheets")
    if isinstance(sheets, dict):
        sheet_count = len(sheets)
    else:
        sheet_count = 0
        warnings.append("index: profile.sheets missing")

    # ---- 收集 PCB 文档中的嵌入段 ------------------------------------------ #
    fp_pads: Dict[str, Dict[str, Dict[str, Any]]] = {}
    pcb_components: Dict[str, Dict[str, Any]] = {}
    component_attrs: Dict[str, List[Dict[str, Any]]] = {}
    pad_net_rows: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []
    net_rows: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []

    # 完整性计数：逐条记录计数（同一 id 重复出现仍逐条累加）；
    # body 为空 dict（剥离后留下的 ``header|||`` 形态）记为 empty。
    integrity_counts: Dict[str, List[int]] = {
        rec_type: [0, 0] for rec_type in _INTEGRITY_RECORD_TYPES
    }

    pcb_dir = root / "pcb"
    if not pcb_dir.is_dir():
        warnings.append(f"pcb-dir-missing: {pcb_dir.name}")
    else:
        pcb_files = sorted(
            p for p in pcb_dir.rglob("*.epcb2") if p.is_file()
        )
        for doc in pcb_files:
            for seg in _split_segments(_iter_doc_rows(doc)):
                doc_type = seg["head"].get("docType")
                if doc_type == "FOOTPRINT":
                    fp_uuid = seg["head"].get("uuid") or ""
                    pads: Dict[str, Dict[str, Any]] = {}
                    for header, body in seg["rows"]:
                        if header.get("type") == "PAD":
                            pads[str(header.get("id"))] = body
                    if fp_uuid:
                        fp_pads[fp_uuid] = pads
                elif doc_type == "PCB":
                    for header, body in seg["rows"]:
                        rec_type = header.get("type")
                        if rec_type == "COMPONENT":
                            integrity_counts["COMPONENT"][0] += 1
                            if not body:
                                integrity_counts["COMPONENT"][1] += 1
                            pcb_components[str(header.get("id"))] = body
                        elif rec_type == "ATTR":
                            comp_id = str(body.get("parentId") or "")
                            component_attrs.setdefault(comp_id, []).append(body)
                        elif rec_type == "PAD_NET":
                            integrity_counts["PAD_NET"][0] += 1
                            if not body:
                                integrity_counts["PAD_NET"][1] += 1
                            pad_net_rows.append((header, body))
                        elif rec_type == "NET":
                            net_rows.append((header, body))

    # ---- 元件明细 ---------------------------------------------------------- #
    components: List[Dict[str, Any]] = []
    for comp_id, comp_body in pcb_components.items():
        attrs = component_attrs.get(comp_id, [])
        refdes = _attr_value(attrs, "Designator")
        refdes = str(refdes) if refdes is not None else None
        value = _device_name(comp_body.get("attrs", {}).get("DeviceName"))
        x_mm = None
        y_mm = None
        cx = _as_float(comp_body.get("x"))
        cy = _as_float(comp_body.get("y"))
        if cx is not None:
            x_mm = round(cx * _MIL_TO_MM, 6)
        if cy is not None:
            y_mm = round(cy * _MIL_TO_MM, 6)
        components.append({
            "refdes": refdes,
            "value": value,
            "x_mm": x_mm,
            "y_mm": y_mm,
        })

    # ---- 焊盘明细（PAD_NET 关联 footprint PAD 坐标） ----------------------- #
    pads: List[Dict[str, Any]] = []
    for header, body in pad_net_rows:
        rec_id = header.get("id")
        comp_uuid: Optional[str] = None
        pad_num: Optional[str] = None
        pad_id: Optional[str] = None
        try:
            arr = json.loads(rec_id) if isinstance(rec_id, str) else rec_id
            if isinstance(arr, list) and len(arr) >= 4:
                comp_uuid, pad_num, pad_id = arr[1], arr[2], arr[3]
        except (json.JSONDecodeError, TypeError, ValueError):
            arr = None

        net_name = body.get("padNet")
        net_name = str(net_name) if net_name not in (None, "") else None

        x_mm: Optional[float] = None
        y_mm: Optional[float] = None
        layer: Optional[str] = None
        refdes: Optional[str] = None

        comp_body = pcb_components.get(str(comp_uuid)) if comp_uuid else None
        if comp_body is None:
            warnings.append(f"pad-net: component not found (uuid={comp_uuid})")
        else:
            attrs = component_attrs.get(str(comp_uuid), [])
            refdes = _attr_value(attrs, "Designator")
            refdes = str(refdes) if refdes is not None else None
            fp_uuid = _attr_value(attrs, "Footprint")
            fp_pad = None
            if fp_uuid:
                for known_uuid, pads_map in fp_pads.items():
                    if known_uuid and str(fp_uuid).startswith(known_uuid):
                        fp_pad = pads_map.get(str(pad_id))
                        break
            if fp_pad is None:
                warnings.append(
                    f"pad-net: footprint pad not found "
                    f"(ref={refdes}, pad={pad_id})"
                )
            else:
                cx = _as_float(comp_body.get("x"))
                cy = _as_float(comp_body.get("y"))
                rel_x = _as_float(fp_pad.get("centerX"))
                rel_y = _as_float(fp_pad.get("centerY"))
                if cx is not None and cy is not None and rel_x is not None \
                        and rel_y is not None:
                    rx, ry = _rotate(rel_x, rel_y, comp_body.get("angle"))
                    x_mm = round((cx + rx) * _MIL_TO_MM, 6)
                    y_mm = round((cy + ry) * _MIL_TO_MM, 6)
                layer_id = fp_pad.get("layerId")
                layer = str(layer_id) if layer_id is not None else None

        pads.append({
            "x_mm": x_mm,
            "y_mm": y_mm,
            "net": net_name,
            "layer": layer,
            "refdes": refdes,
            "num": str(pad_num) if pad_num is not None else None,
            "pad_id": str(pad_id) if pad_id is not None else None,
        })

    # ---- 网络明细 ---------------------------------------------------------- #
    net_names: List[str] = []
    for header, _body in net_rows:
        rec_id = header.get("id")
        name: Optional[str] = None
        try:
            arr = json.loads(rec_id) if isinstance(rec_id, str) else rec_id
            if isinstance(arr, list) and len(arr) >= 2:
                name = arr[1]
        except (json.JSONDecodeError, TypeError, ValueError):
            name = None
        if name not in (None, ""):
            net_names.append(str(name))

    pad_net_by_name: Dict[str, int] = {}
    for pad in pads:
        if pad["net"]:
            pad_net_by_name[pad["net"]] = pad_net_by_name.get(pad["net"], 0) + 1

    nets: List[Dict[str, Any]] = []
    for name in net_names:
        nets.append({
            "name": name,
            "pad_count": pad_net_by_name.get(name, 0),
        })

    # ---- 索引登记 vs 落盘核对（只记 warning，不改工程） --------------------- #
    sch_dir = root / "sch"
    if not sch_dir.is_dir():
        warnings.append("sch-dir-missing")
    for kind, profile_key, found in (
        ("schematic", "schematics",
         {p.name for p in sch_dir.iterdir()} if sch_dir.is_dir() else set()),
        ("pcb", "pcbs",
         {p.stem for p in pcb_dir.rglob("*.epcb2")} if pcb_dir.is_dir() else set()),
    ):
        for entry in (profile.get(profile_key) or {}).values():
            if not isinstance(entry, dict):
                continue
            title = entry.get("title") or entry.get("name")
            if title and title not in found:
                warnings.append(f"{kind}-registered-not-on-disk:{title}")

    counts = {
        "pads": len(pads),
        "nets": len(nets),
        "components": len(components),
        "sheets": sheet_count,
    }

    # ---- 完整性 gate -------------------------------------------------------- #
    integrity: Dict[str, Dict[str, Any]] = {}
    for rec_type, (total, empty) in integrity_counts.items():
        ratio = 1.0 if total == 0 else (total - empty) / total
        integrity[rec_type] = {
            "total": total,
            "empty": empty,
            "ratio": ratio,
        }

    degraded = any(
        stats["total"] > 0 and stats["ratio"] < _INTEGRITY_MIN_RATIO
        for stats in integrity.values()
    )

    return {
        "index": index,
        "pads": pads,
        "nets": nets,
        "components": components,
        "counts": counts,
        "integrity": integrity,
        "degraded": degraded,
        "warnings": warnings,
    }
