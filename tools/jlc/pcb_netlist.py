"""tools.jlc.pcb_netlist -- 嘉立创 ``pcb_netlist.txt``（JLCEDA 专业版导出 JSON）解析。

口径（2026-12-12 B2-03 对 rev3 四层板 fixture 实测钉死，非假设）：

- 根节点是 JSON 对象；``components`` 为元件字典，键是内部 UID，
  ``props.Designator`` 是位号，``pinInfoMap`` 按焊盘号逐脚登记 ``net``。
- 计数：``components``（元件数）、``pins``（pinInfoMap 脚总数）、
  ``with_net``（网名非空）、``empty_net``（网名空）。
- 键归一化：``ref`` 转大写并去首尾空白；``padnum`` 去前导零；复合焊盘
  （``A1B12`` / ``A4B9``）原样不拆。
- 空网脚状态记 ``unknown``，不进有网成员集合，由仲裁器另记 ``unused``。
- 全网表无公开 schema：结构漂移一律 raise，不静默跳过、不静默换算。

只依赖 Python 标准库。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class PcbNetlistFormatError(ValueError):
    """``pcb_netlist.txt`` 结构漂移 / 字段不被识别（硬守卫触发）。"""


#: 空网名归一后视为未分配。
EMPTY_NET = ""


def norm_ref(ref: Any) -> str:
    """位号归一：转大写、去首尾空白。"""
    return str(ref).strip().upper()


def norm_pad(pad: Any) -> str:
    """焊盘号归一：去首尾空白后去前导零；全零焊盘号保留为 ``"0"``。"""
    p = str(pad).strip()
    if not p:
        return ""
    if set(p) == {"0"}:
        return "0"
    return p.lstrip("0")


@dataclass(frozen=True)
class PcbPin:
    """一条有网 / 空网焊盘站点（双物理站点各占一条）。"""

    ref: str
    pad: str
    net: str
    raw_ref: str
    raw_pad: str

    def as_dict(self) -> Dict[str, Any]:
        return {
            "ref": self.ref,
            "pad": self.pad,
            "net": self.net,
            "raw_ref": self.raw_ref,
            "raw_pad": self.raw_pad,
        }


def _guard_component(uid: str, comp: Any) -> Tuple[str, Dict[str, Any], Dict[str, Any]]:
    if not isinstance(comp, dict):
        raise PcbNetlistFormatError(f"components[{uid!r}] 不是对象")
    props = comp.get("props")
    pins = comp.get("pinInfoMap")
    if not isinstance(props, dict):
        raise PcbNetlistFormatError(f"components[{uid!r}].props 不是对象")
    if not isinstance(pins, dict):
        raise PcbNetlistFormatError(f"components[{uid!r}].pinInfoMap 不是对象")
    designator = props.get("Designator", "")
    if not isinstance(designator, str) or not designator.strip():
        raise PcbNetlistFormatError(f"components[{uid!r}].Designator 非法")
    return designator, props, pins


def parse(data: Dict[str, Any], source: Optional[str] = None) -> Dict[str, Any]:
    """解析并归一一份已载入的 pcb_netlist dict。

    返回报告 dict（键见模块文档）；任何结构漂移抛
    :class:`PcbNetlistFormatError`。
    """
    if not isinstance(data, dict):
        raise PcbNetlistFormatError("pcb_netlist 根节点必须是 JSON 对象")

    components = data.get("components")
    if not isinstance(components, dict):
        raise PcbNetlistFormatError("缺少 components 段或其不是对象")

    members: List[Dict[str, Any]] = []
    unused: List[Dict[str, Any]] = []
    nets: List[str] = []
    seen_nets = set()

    pins = 0
    with_net = 0
    empty_net = 0

    for uid, comp in components.items():
        designator, _props, pin_map = _guard_component(uid, comp)
        raw_ref = designator
        ref = norm_ref(designator)

        for raw_pad, info in pin_map.items():
            pins += 1
            if not isinstance(info, dict):
                raise PcbNetlistFormatError(
                    f"components[{uid!r}].pinInfoMap[{raw_pad!r}] 不是对象"
                )
            net = info.get("net")
            if net is None:
                net = ""
            if not isinstance(net, str):
                raise PcbNetlistFormatError(
                    f"components[{uid!r}] 焊盘 {raw_pad!r} 的 net 不是字符串"
                )
            net = net.strip()
            pad = norm_pad(info.get("number", raw_pad))

            if net:
                with_net += 1
                members.append(
                    {"ref": ref, "pad": pad, "net": net,
                     "raw_ref": raw_ref, "raw_pad": str(raw_pad)}
                )
                if net not in seen_nets:
                    seen_nets.add(net)
                    nets.append(net)
            else:
                empty_net += 1
                unused.append(
                    {"ref": ref, "pad": pad,
                     "raw_ref": raw_ref, "raw_pad": str(raw_pad)}
                )

    return {
        "source": source,
        "components": len(components),
        "pins": pins,
        "with_net": with_net,
        "empty_net": empty_net,
        "members": members,
        "unused": unused,
        "nets": sorted(nets),
    }


def load(path: Any) -> Dict[str, Any]:
    """从磁盘读取 pcb_netlist.txt 并 :func:`parse`。只读，不写回。"""
    p = Path(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except OSError as exc:
        raise PcbNetlistFormatError(f"读取 pcb_netlist 失败：{p}") from exc
    except json.JSONDecodeError as exc:
        raise PcbNetlistFormatError(f"pcb_netlist 不是合法 JSON：{p}") from exc
    return parse(data, source=str(p))
