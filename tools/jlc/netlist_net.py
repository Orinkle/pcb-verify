"""tools.jlc.netlist_net -- PROTEL NETLIST 2.0 ``netlist.net`` 解析。

口径（2026-12-12 B2-03 对 rev3 四层板 fixture 实测钉死，非假设）：

- 文件首行应为 ``PROTEL NETLIST 2.0``；元件块由 ``[ ... ]`` 界定，
  网络块由 ``( NETNAME 成员... )`` 界定。
- 成员行首字段形如 ``J1-A4B9``：按**最后一个** ``-`` 切成 ``(ref, pad)``；
  复合焊盘 ``A1B12`` / ``A4B9`` 原样不拆。
- 键归一化：``ref`` 转大写去首尾空白；``padnum`` 去前导零。
- 计数：``component_blocks``、``net_blocks``、``members``。
- 全网表无公开 schema：块结构漂移一律 raise，不静默跳过。

只依赖 Python 标准库。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from tools.jlc.pcb_netlist import norm_pad, norm_ref


class NetlistNetFormatError(ValueError):
    """``netlist.net`` 块结构漂移 / 字段不被识别（硬守卫触发）。"""


def _split_member(token: str) -> Tuple[str, str]:
    """``J1-A4B9`` -> ``("J1", "A4B9")``；按最后一个 ``-`` 切。"""
    ref, sep, pad = token.rpartition("-")
    if not sep:
        raise NetlistNetFormatError(f"成员 {token!r} 缺少 '-' 分隔位号/焊盘")
    return norm_ref(ref), norm_pad(pad)


def parse(text: str, source: Optional[str] = None) -> Dict[str, Any]:
    """解析一份已载入的 netlist.net 文本。

    返回报告 dict；任何块结构漂移抛 :class:`NetlistNetFormatError`。
    """
    lines = text.splitlines()

    # 头守卫：找到第一个非空行，必须声明 PROTEL NETLIST。
    header_seen = False
    members: List[Dict[str, Any]] = []
    components: List[str] = []
    nets: List[str] = []
    seen_nets = set()

    component_blocks = 0
    net_blocks = 0

    i = 0
    n = len(lines)
    while i < n:
        raw = lines[i]
        line = raw.strip()

        if not line:
            i += 1
            continue

        if not header_seen:
            if "PROTEL NETLIST" not in line.upper():
                raise NetlistNetFormatError(f"首行不是 PROTEL NETLIST 2.0：{line!r}")
            header_seen = True
            i += 1
            continue

        if line == "[":
            component_blocks += 1
            j = i + 1
            block: List[str] = []
            while j < n and lines[j].strip() != "]":
                block.append(lines[j].strip())
                j += 1
            if j >= n:
                raise NetlistNetFormatError("元件块 '[' 未闭合到 ']'")
            designator = _component_designator(block)
            if designator:
                components.append(designator)
            i = j + 1
            continue

        if line == "(":
            net_blocks += 1
            k = i + 1
            while k < n and not lines[k].strip():
                k += 1
            if k >= n:
                raise NetlistNetFormatError("网络块 '(' 未给出网名")
            net_name = lines[k].strip()
            k += 1
            while k < n and lines[k].strip() != ")":
                member_line = lines[k].strip()
                if member_line:
                    token = member_line.split()[0]
                    ref, pad = _split_member(token)
                    members.append(
                        {"ref": ref, "pad": pad, "net": net_name,
                         "raw_token": token}
                    )
                    if net_name not in seen_nets:
                        seen_nets.add(net_name)
                        nets.append(net_name)
                k += 1
            if k >= n:
                raise NetlistNetFormatError("网络块 '(' 未闭合到 ')'")
            i = k + 1
            continue

        raise NetlistNetFormatError(f"游离行（不在元件块/网络块内）：{line!r}")

    if not header_seen:
        raise NetlistNetFormatError("空文件或缺少 PROTEL NETLIST 头")

    return {
        "source": source,
        "component_blocks": component_blocks,
        "net_blocks": net_blocks,
        "members": members,
        "components": components,
        "nets": sorted(nets),
    }


def _component_designator(block: List[str]) -> str:
    """元件块内取 ``DESIGNATOR`` 下一行的值。"""
    for idx, entry in enumerate(block):
        if entry.upper() == "DESIGNATOR":
            if idx + 1 < len(block):
                return norm_ref(block[idx + 1])
    return ""


def load(path: Any) -> Dict[str, Any]:
    """从磁盘读取 netlist.net 并 :func:`parse`。只读，不写回。"""
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise NetlistNetFormatError(f"读取 netlist.net 失败：{p}") from exc
    return parse(text, source=str(p))
