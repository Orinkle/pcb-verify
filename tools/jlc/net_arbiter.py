"""tools.jlc.net_arbiter -- 双源网络归属仲裁（``pcb_netlist.txt`` × ``netlist.net``）。

口径（2026-12-12 B2-03 对 rev3 四层板 fixture 实测钉死，非假设）：

- 归属结论只取 ``pcb_netlist`` / ``netlist.net`` 两源；飞针表（B2-02 产物）
  只能当旁证，**不得反向覆盖** 两源任一归属。
- 网络名仲裁：按网名字符串直接比，出 ``intersection / only_a / only_b``。
- 成员对称差：比对域 D = 两侧「有网」成员 ``(ref, padnum)`` 的并集；空网脚
  不入 D，另记 ``unused``（状态 ``unknown``，不是 ``mismatch``）。
- ``sd = |A △ B|``，分母 = ``|A ∪ B|``（不是脚总数 717、不是元件数、
  不是网络块数 74）；``sd_ratio`` 保留六位小数，``sd`` / 分母 / ``ratio``
  三者同时给出。
- 同一键同侧多次出现且网名不同 → 记 ``MULTI_NET``，不并入 SD；两侧成员
  相同但网名不同 → 记网名差异 ``mismatch``，不计入成员 SD。冲突必须点名
  具体 ``(ref, padnum)``。
- 缺源回退：任一源缺失 → 退单源，逐条列出缺哪一源，网络维度状态
  ``partial``（映射 ``blocked_by_truth`` / ``unknown``）；不得 raise，也不得
  用单源冒充「双源一致」。

只依赖 Python 标准库。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from tools.jlc import netlist_net, pcb_netlist

SOURCE_A = "pcb_netlist"
SOURCE_B = "netlist_net"


class NetArbiterError(ValueError):
    """仲裁输入非法（既非 dict 报告也非 None）。"""


def _index(members: List[Dict[str, Any]]) -> Tuple[Dict[Tuple[str, str], str], List[Dict[str, Any]]]:
    """成员列表 -> ``{(ref, pad): net}``；重复且网名不同的键记 ``MULTI_NET``。"""
    mapping: Dict[Tuple[str, str], str] = {}
    multi: List[Dict[str, Any]] = []
    for m in members:
        key = (m["ref"], m["pad"])
        net = m["net"]
        if key in mapping:
            if mapping[key] != net:
                multi.append(
                    {"ref": key[0], "pad": key[1],
                     "nets": [mapping[key], net]}
                )
        else:
            mapping[key] = net
    return mapping, multi


def _key_dict(mapping: Dict[Tuple[str, str], str]) -> List[Dict[str, str]]:
    return [{"ref": ref, "pad": pad} for (ref, pad) in sorted(mapping)]


def arbitrate(
    pcb_report: Optional[Dict[str, Any]],
    netlist_report: Optional[Dict[str, Any]],
    flyingprobe: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """对两份已解析报告做仲裁；任一报告为 ``None`` 表示该源缺失。

    :param pcb_report: :func:`pcb_netlist.parse` 产物，缺失传 ``None``。
    :param netlist_report: :func:`netlist_net.parse` 产物，缺失传 ``None``。
    :param flyingprobe: 飞针表旁证报告，仅记录、不参与归属裁决。
    """
    if pcb_report is not None and not isinstance(pcb_report, dict):
        raise NetArbiterError("pcb_report 必须是 dict 或 None")
    if netlist_report is not None and not isinstance(netlist_report, dict):
        raise NetArbiterError("netlist_report 必须是 dict 或 None")

    sources: Dict[str, str] = {}
    missing: List[str] = []

    if pcb_report is None:
        sources[SOURCE_A] = "missing"
        missing.append(SOURCE_A)
    else:
        sources[SOURCE_A] = "present"

    if netlist_report is None:
        sources[SOURCE_B] = "missing"
        missing.append(SOURCE_B)
    else:
        sources[SOURCE_B] = "present"

    partial = bool(missing)
    status = "partial" if partial else "double"

    map_a, multi_a = _index(pcb_report["members"] if pcb_report else [])
    map_b, multi_b = _index(netlist_report["members"] if netlist_report else [])

    nets_a = set(map_a.values())
    nets_b = set(map_b.values())

    if not partial:
        only_a_nets = sorted(nets_a - nets_b)
        only_b_nets = sorted(nets_b - nets_a)
        intersection = len(nets_a & nets_b)
    else:
        # 缺源不做双源网名差集；只列可用侧网名，禁止冒充双源一致。
        only_a_nets = sorted(nets_a) if pcb_report else []
        only_b_nets = sorted(nets_b) if netlist_report else []
        intersection = 0

    keys_a = set(map_a)
    keys_b = set(map_b)
    union = keys_a | keys_b
    sd_keys = keys_a ^ keys_b

    mismatches: List[Dict[str, str]] = []
    if not partial:
        for key in sorted(keys_a & keys_b):
            if map_a[key] != map_b[key]:
                mismatches.append(
                    {"ref": key[0], "pad": key[1],
                     "net_a": map_a[key], "net_b": map_b[key]}
                )

    unused: List[Dict[str, str]] = []
    if pcb_report:
        for pin in pcb_report.get("unused", []):
            unused.append({"ref": pin["ref"], "pad": pin["pad"], "status": "unknown"})

    denominator = len(union)
    sd_count = len(sd_keys)
    ratio = (sd_count / denominator) if denominator else 0.0
    ratio_text = f"{ratio:.6f}"

    multi_net = [
        {"side": SOURCE_A, **m} for m in multi_a
    ] + [
        {"side": SOURCE_B, **m} for m in multi_b
    ]

    double_consistent = (
        not partial
        and sd_count == 0
        and not mismatches
        and not only_a_nets
        and not only_b_nets
    )

    # 网络维度真值映射：缺源时落 unknown（调用方可按场景改判 blocked_by_truth）。
    truth_status = "unknown" if partial else "verified"

    return {
        "status": status,
        "double_source_consistent": double_consistent,
        "truth_status": truth_status,
        "sources": sources,
        "missing": missing,
        "net_name": {
            "intersection": intersection,
            "only_a": len(only_a_nets),
            "only_b": len(only_b_nets),
            "only_a_nets": only_a_nets,
            "only_b_nets": only_b_nets,
        },
        "member": {
            "union": denominator,
            "sd": sd_count,
            "denominator": denominator,
            "sd_ratio": round(ratio, 6),
            "sd_ratio_text": ratio_text,
            "sd_keys": _key_dict(dict.fromkeys(sd_keys)),
            "mismatches": mismatches,
            "multi_net": multi_net,
            "unused": unused,
        },
        "flyingprobe": {
            "used_for_ownership": False,
            "source": flyingprobe.get("source") if isinstance(flyingprobe, dict) else None,
            "note": "飞针表仅作旁证，归属以 pcb_netlist / netlist.net 为准",
        },
    }


def load_and_arbitrate(
    pcb_path: Optional[Any],
    netlist_path: Optional[Any],
    flyingprobe_path: Optional[Any] = None,
) -> Dict[str, Any]:
    """从磁盘载入两源并仲裁；源文件缺失时退单源，不 raise。

    缺失判定以「路径不存在」为准；已存在但解析失败仍抛对应格式错误。
    """
    pcb_report: Optional[Dict[str, Any]] = None
    netlist_report: Optional[Dict[str, Any]] = None
    flyingprobe: Optional[Dict[str, Any]] = None

    if pcb_path is not None and Path(pcb_path).exists():
        pcb_report = pcb_netlist.load(pcb_path)
    if netlist_path is not None and Path(netlist_path).exists():
        netlist_report = netlist_net.load(netlist_path)
    if flyingprobe_path is not None and Path(flyingprobe_path).exists():
        # 飞针只作旁证：延迟导入，避免本包强依赖 B2-02 模块存在。
        try:
            from tools.jlc import flyingprobe  # type: ignore

            flyingprobe = flyingprobe.load(flyingprobe_path)
        except Exception:  # noqa: BLE001 - 旁证失败不影响仲裁
            flyingprobe = {"source": str(flyingprobe_path), "error": "旁证载入失败"}

    return arbitrate(pcb_report, netlist_report, flyingprobe)
