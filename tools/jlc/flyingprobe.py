"""tools.jlc.flyingprobe -- 嘉立创飞针测试表（FlyingProbeTesting.json）解析与清洗。

口径（2026-12-12 B2-02 对 rev3 / blink 两份 fixture 实测确立，非假设）：

- 飞针表是**元件焊盘级**记录：``pins.rows`` 每行一个焊盘站点，字段顺序见
  :data:`PIN_FIELDS`。
- 坐标单位 **mil 直用，不做任何换算**；Y 坐标**不取反**（blink 6 对与
  ``pad-truth.json`` 直等，最大残差 0.04 mil）。
- 确定性去重：按 ``PIN_NAME`` 分组，首现行序保留；同坐标重复行整行剔除；
  同名不同坐标的双物理站点把全部坐标保留在 :class:`PinAnchor.sites`。
- ``NET_1`` … ``NET_24`` 这类自动占位网名一律映射为 :data:`UNASSIGNED`，
  不进已分配网名集合。
- 全网无公开 schema：格式漂移一律 **raise**，不静默换算、不静默跳过。

只依赖 Python 标准库。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

#: ``pins.fields`` 实测顺序（rev3 / blink 两份 fixture 一致）。
PIN_FIELDS: Tuple[str, ...] = (
    "PIN_NO", "PIN_NAME", "PIN_X", "PIN_Y", "LAYER", "PIN_TYPE",
    "NET_NAME", "NET_TYPE", "PAD_SHAPE", "PAD_SIZEX", "PAD_SIZEY",
    "HOLE_SIZE", "HOLE_LEN", "PAD_ANGLE",
)

#: ``components.fields`` 实测顺序。
COMPONENT_FIELDS: Tuple[str, ...] = (
    "COMPONENT_NO", "COMPONENT_NAME", "LAYER",
    "X_COORDINATE", "Y_COORDINATE", "ANGLE",
)

VALID_PIN_TYPES = frozenset({"SMD", "DIP"})
VALID_LAYERS = frozenset({"T", "B"})

#: 飞针自动命名的空网占位名（``NET_1`` … ``NET_24``）。
PLACEHOLDER_NET = re.compile(r"^NET_\d+$")

UNASSIGNED = "unassigned"


class FlyingProbeFormatError(ValueError):
    """飞针表格式漂移 / 字段不被识别（硬守卫触发，不静默兜底）。"""


@dataclass(frozen=True)
class PinAnchor:
    """清洗后的唯一焊盘锚点（同名一条；双物理站点坐标见 ``sites``）。"""

    name: str
    ref: str
    num: str
    x: float
    y: float
    layer: str
    pin_type: str
    net: str
    net_type: str
    multi_site: bool
    sites: Tuple[Tuple[float, float], ...]

    def as_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "ref": self.ref,
            "num": self.num,
            "x": self.x,
            "y": self.y,
            "layer": self.layer,
            "pin_type": self.pin_type,
            "net": self.net,
            "net_type": self.net_type,
            "multi_site": self.multi_site,
            "sites": list(self.sites),
        }


def _split_ref_num(name: str) -> Tuple[str, str]:
    """``J1_13`` -> ``("J1", "13")``；无下划线时整串入 ``ref``。"""
    if "_" in name:
        ref, num = name.rsplit("_", 1)
        return ref, num
    return name, ""


def _guard_fields(section: str, fields: Any, expected: Sequence[str]) -> None:
    if not isinstance(fields, list) or tuple(fields) != expected:
        raise FlyingProbeFormatError(
            f"{section}.fields 格式漂移：实测 {fields!r}，期望 {list(expected)!r}"
        )


def parse(data: Dict[str, Any], source: Optional[str] = None) -> Dict[str, Any]:
    """解析并清洗一份已载入的飞针表 dict。

    返回报告 dict（键见模块文档）；任何格式漂移都抛
    :class:`FlyingProbeFormatError`。
    """
    if not isinstance(data, dict):
        raise FlyingProbeFormatError("飞针表根节点必须是 JSON 对象")

    # --- 单位硬守卫：非 mil 直接 raise，不做 mm/mil 换算 -----------------
    unit = data.get("lengthUnit")
    if unit != "mil":
        raise FlyingProbeFormatError(
            f"lengthUnit={unit!r} 不支持：本库只按 mil 直用，禁止静默换算"
        )

    pins = data.get("pins")
    components = data.get("components")
    if not isinstance(pins, dict) or not isinstance(components, dict):
        raise FlyingProbeFormatError("缺少 pins / components 段")

    _guard_fields("pins", pins.get("fields"), PIN_FIELDS)
    _guard_fields("components", components.get("fields"), COMPONENT_FIELDS)

    raw_rows = pins.get("rows")
    if not isinstance(raw_rows, list):
        raise FlyingProbeFormatError("pins.rows 必须是数组")

    anchors: List[PinAnchor] = []
    groups: Dict[str, List[Sequence[Any]]] = {}
    group_order: List[str] = []

    for line_no, row in enumerate(raw_rows):
        if not isinstance(row, list) or len(row) != len(PIN_FIELDS):
            raise FlyingProbeFormatError(
                f"pins.rows[{line_no}] 列数漂移：{row!r}（期望 {len(PIN_FIELDS)} 列）"
            )
        name = row[1]
        x, y = row[2], row[3]
        layer = row[4]
        pin_type = row[5]
        net_name = row[6]
        net_type = row[7]

        if not isinstance(name, str) or not name:
            raise FlyingProbeFormatError(f"pins.rows[{line_no}] PIN_NAME 非法：{row!r}")
        if layer not in VALID_LAYERS:
            raise FlyingProbeFormatError(
                f"pins.rows[{line_no}] LAYER={layer!r} 不在 {sorted(VALID_LAYERS)} 内"
            )
        if pin_type not in VALID_PIN_TYPES:
            raise FlyingProbeFormatError(
                f"pins.rows[{line_no}] PIN_TYPE={pin_type!r} 不在 "
                f"{sorted(VALID_PIN_TYPES)} 内（无 VIA 收录口径）"
            )
        if not isinstance(net_name, str):
            raise FlyingProbeFormatError(f"pins.rows[{line_no}] NET_NAME 非法：{row!r}")

        groups.setdefault(name, [])
        if name not in group_order:
            group_order.append(name)
        groups[name].append(row)

    duplicate_groups: List[Dict[str, Any]] = []

    for name in group_order:
        group = groups[name]
        # 坐标去重（保留首现顺序），双物理站点全部保留。
        sites: List[Tuple[float, float]] = []
        seen_sites = set()
        for row in group:
            coord = (row[2], row[3])
            if coord not in seen_sites:
                seen_sites.add(coord)
                sites.append(coord)

        multi_site = len(sites) > 1
        first = group[0]
        ref, num = _split_ref_num(name)
        net = UNASSIGNED if PLACEHOLDER_NET.match(first[6]) else first[6]

        anchors.append(
            PinAnchor(
                name=name,
                ref=ref,
                num=num,
                x=first[2],
                y=first[3],
                layer=first[4],
                pin_type=first[5],
                net=net,
                net_type=first[7],
                multi_site=multi_site,
                sites=tuple(sites),
            )
        )

        if len(group) > 1:
            duplicate_groups.append(
                {
                    "name": name,
                    "rows": len(group),
                    "kind": "multi_site" if multi_site else "same_coordinate",
                    "action": "expand_sites" if multi_site else "drop_duplicate_rows",
                    "sites": [list(s) for s in sites],
                }
            )

    rows = len(raw_rows)
    unique = len(anchors)
    assigned = [a for a in anchors if a.net != UNASSIGNED]
    unassigned = [a for a in anchors if a.net == UNASSIGNED]

    return {
        "source": source,
        "length_unit": unit,
        "rows": rows,
        "unique": unique,
        "dropped": rows - unique,
        "dup_groups": len(duplicate_groups),
        "assigned_net_count": len(assigned),
        "unassigned_net_count": len(unassigned),
        "nets": sorted({a.net for a in assigned}),
        "anchors": anchors,
        "duplicate_groups": duplicate_groups,
        "component_count": len(components.get("rows") or []),
    }


def load(path: Any) -> Dict[str, Any]:
    """从磁盘读取飞针表 JSON 并 :func:`parse`。只读，不写回。"""
    p = Path(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except OSError as exc:
        raise FlyingProbeFormatError(f"读取飞针表失败：{p}") from exc
    except json.JSONDecodeError as exc:
        raise FlyingProbeFormatError(f"飞针表不是合法 JSON：{p}") from exc
    return parse(data, source=str(p))