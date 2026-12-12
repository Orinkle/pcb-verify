"""tools.jlc.three_source -- 三源对齐归因与口径纠正（B2-04，Wave 2）。

口径（2026-12-12 对 K/J 两组 fixture 实测钉死，非假设）：

- K 组 ``fixtures/real/kicad/out/`` 是 KiCad 转换器产物，**不是嘉立创原生**：
  ``fp_pins=166 / pad_truth=141 / with_net=28 / unique_coord_layer=125``。
- J 组 ``fixtures/official/rev3-4layer-out/`` 是嘉立创原生：
  ``fp_rows=727 / unique=717 / padCount=719 / pad_array=8``。
- 三源 = 飞针表（``FlyingProbeTesting.json``）、焊盘真值（``pad-truth.json``）、
  PNP / 网表（``pnp.csv``、``pcb_netlist.txt``、``netlist.net``）。
- 原因码固定 7 个，**书写顺序即优先级**；每格只许一个码。两码都能闭合且
  优先级定不出先后 -> 记 ``AMBIGUOUS``，按 ``UNATTRIBUTED`` 同等处理。
- 归因失败必须阻断：残差 != 0 / 成员对称差成员落不到任何码 / 并列无法定序，
  任一触发 -> 状态 ``UNATTRIBUTED``（或 ``AMBIGUOUS``），进程 exit != 0。
- 三套分母不许混用：``PAD_TRUTH_COVERAGE`` 分母 ``padCount=719``；
  成员对称差分母 ``|A ∪ B|=693``；元件数 295/294、网名数 74 都不得当分母。

只依赖 Python 标准库。
"""

from __future__ import annotations

import csv
import io
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from tools.jlc import pcb_netlist

REPO_ROOT = Path(__file__).resolve().parents[2]
K_ROOT = REPO_ROOT / "fixtures" / "real" / "kicad" / "out"
J_ROOT = REPO_ROOT / "fixtures" / "official" / "rev3-4layer-out"

#: 逐字结论句：K 组来源定性（文档与模块必须同时出现）。
CONCLUSION = (
    "K 组不是嘉立创原生，出自 fixtures/real/kicad/out/，是 KiCad 转换器产物"
)

# --- 原因码（顺序即优先级，禁止增删调换） -------------------------------------

DUP_NAME_SITE = "DUP_NAME_SITE"
DUP_ROW_COORD = "DUP_ROW_COORD"
PNP_VS_FOOTPRINT_J1 = "PNP_VS_FOOTPRINT_J1"
NON_ELEC_MARK = "NON_ELEC_MARK"
UNUSED_PIN = "UNUSED_PIN"
LAYER_GRANULARITY = "LAYER_GRANULARITY"
NET_NAME_SYSTEM = "NET_NAME_SYSTEM"

CODE_ORDER: Tuple[str, ...] = (
    DUP_NAME_SITE,
    DUP_ROW_COORD,
    PNP_VS_FOOTPRINT_J1,
    NON_ELEC_MARK,
    UNUSED_PIN,
    LAYER_GRANULARITY,
    NET_NAME_SYSTEM,
)

CODE_META: Dict[str, Dict[str, str]] = {
    DUP_NAME_SITE: {
        "title": "同名双物理站点（J1_13 / J1_14）",
        "scope": "official",
        "description": "J1_13、J1_14 各 4 行、2 个物理站点；双站点展开后首现行序保留，"
                       "多出的 6 行归本码，不并入同坐标重复行。",
    },
    DUP_ROW_COORD: {
        "title": "同坐标重复行（J2_1..4）",
        "scope": "official",
        "description": "J2_1..4 各 2 行、1 个物理站点；整行重复按坐标去重剔除，"
                       "多出的 4 行归本码。",
    },
    PNP_VS_FOOTPRINT_J1: {
        "title": "PNP 物理引脚 vs 封装锚点（J1，719−717=2）",
        "scope": "official",
        "description": "PNP 引脚合计 719，FP/pcb 唯一锚点 717，差 2 归因 J1 合并焊盘："
                       "PNP 16 脚 -> FP/pcb 14 条目；不是定位孔、不是过孔。",
    },
    NON_ELEC_MARK: {
        "title": "非电气标记件（U6 二维码，0 引脚）",
        "scope": "official",
        "description": "U6 为嘉立创二维码 5x5 工艺标记件，本体 0 引脚、无可接触焊盘；"
                       "PNP 295 行 vs FP 元件 294，差 1 归本码。",
    },
    UNUSED_PIN: {
        "title": "空网脚（24 个未分配脚）",
        "scope": "official",
        "description": "pcb 717 脚中 693 有网、24 空网；24 脚在 netlist.net 网络块中"
                       "全部缺席，状态 unknown，不入成员对称差域。",
    },
    LAYER_GRANULARITY: {
        "title": "层粒度不齐（K 组 PT 1/2/12 vs FP T/B）",
        "scope": "kicad",
        "description": "K 组 pad-truth 用数字层号 1 顶 / 2 底 / 12 内层（内层 25 条）；"
                       "飞针表只有 T/B，内层记录被折成重复行。",
    },
    NET_NAME_SYSTEM: {
        "title": "网名体系不一致（K 组自动名 vs 实名，交集 3）",
        "scope": "kicad",
        "description": "K 组 FP 128 个网名（含转换器自动名 Net-(…)）与 PT 15 个实名网名"
                       "交集仅 3 个：+3.3V、GND、Net-(U2--)。",
    },
}

# --- 分母守卫 -----------------------------------------------------------------

PAD_TRUTH_COVERAGE_DENOMINATOR = 719
MEMBER_SD_DENOMINATOR = 693
FORBIDDEN_DENOMINATORS = frozenset({295, 294, 74})

#: J 组 pad-truth 8 条焊盘位号（USB-C，layer=1，单位 mil，y=-1693.5 为负）。
J_PAD_TRUTH_PADS: Tuple[str, ...] = (
    "A1B12", "A4B9", "B8", "A5", "B7", "A6", "A7", "B6",
)

_PLACEHOLDER_NET = re.compile(r"^NET_\d+$")


class AttributionError(ValueError):
    """归因输入非法 / 分母越界 / 残差未闭合（硬守卫触发，不静默兜底）。"""


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise AttributionError(f"读取 JSON 失败：{path}") from exc
    except json.JSONDecodeError as exc:
        raise AttributionError(f"JSON 非法：{path}") from exc


def _pnp_rows(path: Path) -> List[Dict[str, str]]:
    raw = path.read_bytes()
    return list(
        csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), delimiter="\t")
    )


def load_kicad(root: Optional[Path] = None) -> Dict[str, Any]:
    """复算 K 组（KiCad 转换器产物）四数与层 / 网名事实。"""
    root = Path(root) if root else K_ROOT
    fp = _read_json(root / "gerber" / "FlyingProbeTesting.json")
    pt = _read_json(root / "pad-truth.json")
    pads = pt["pads"]

    fp_rows = fp["pins"]["rows"]
    fp_pins = len(fp_rows)
    pad_truth = len(pads)
    with_net = len([p for p in pads if p.get("net")])
    unique_coord_layer = len(
        {(p["x"], p["y"], p.get("layer")) for p in pads}
    )

    fp_nets = {
        r[6] for r in fp_rows if not _PLACEHOLDER_NET.match(r[6])
    }
    pt_nets = {p["net"] for p in pads if p.get("net")}
    net_name_intersection = sorted(fp_nets & pt_nets)

    layer_dist = {}
    for p in pads:
        layer_dist[p["layer"]] = layer_dist.get(p["layer"], 0) + 1
    fp_layer_dist = {}
    for r in fp_rows:
        fp_layer_dist[r[4]] = fp_layer_dist.get(r[4], 0) + 1

    return {
        "group": "kicad",
        "source_root": str(root),
        "fp_pins": fp_pins,
        "pad_truth": pad_truth,
        "with_net": with_net,
        "unique_coord_layer": unique_coord_layer,
        "pt_layer_distribution": dict(sorted(layer_dist.items())),
        "fp_layer_distribution": dict(sorted(fp_layer_dist.items())),
        "fp_net_count": len(fp_nets),
        "pt_net_count": len(pt_nets),
        "net_name_intersection": net_name_intersection,
        "net_name_intersection_count": len(net_name_intersection),
    }


def load_official(root: Optional[Path] = None) -> Dict[str, Any]:
    """复算 J 组（嘉立创原生）四数、重复行 / 空网脚 / 元件差事实。"""
    root = Path(root) if root else J_ROOT
    fp = _read_json(root / "gerber" / "FlyingProbeTesting.json")
    pt = _read_json(root / "pad-truth.json")
    pnp = _pnp_rows(root / "pnp.csv")

    rows = fp["pins"]["rows"]
    fp_rows = len(rows)
    unique = len({r[1] for r in rows})
    pad_count = pt["padCount"]
    pad_array = len(pt["pads"])

    pnp_rows = len(pnp)
    pnp_pins = sum(int(r["Pins"]) for r in pnp)
    fp_components = len(fp["components"]["rows"])

    groups: Dict[str, List[Sequence[Any]]] = {}
    for r in rows:
        groups.setdefault(r[1], []).append(r)

    name_site: List[Dict[str, Any]] = []
    row_coord: List[Dict[str, Any]] = []
    for name, grp in groups.items():
        sites = {(r[2], r[3]) for r in grp}
        entry = {
            "name": name,
            "rows": len(grp),
            "physical_sites": len(sites),
        }
        if len(sites) > 1:
            name_site.append(entry)
        elif len(grp) > 1:
            row_coord.append(entry)

    name_site.sort(key=lambda e: e["name"])
    row_coord.sort(key=lambda e: e["name"])

    j1_pnp = next((r["Pins"] for r in pnp if r["Designator"] == "J1"), None)

    # 24 空网脚取自 pcb_netlist（B2-03 已解析口径）。
    pcb = pcb_netlist.load(root / "pcb_netlist.txt")
    empty_net = pcb["empty_net"]
    unused_members = [
        {"ref": m["ref"], "pad": m["pad"], "net": ""}
        for m in pcb["unused"]
    ]

    return {
        "group": "official",
        "source_root": str(root),
        "fp_rows": fp_rows,
        "unique": unique,
        "padCount": pad_count,
        "pad_array": pad_array,
        "pnp_rows": pnp_rows,
        "pnp_pins": pnp_pins,
        "fp_components": fp_components,
        "j1_pnp_pins": int(j1_pnp) if j1_pnp is not None else None,
        "j1_fp_entries": len({
            n for n in groups if n.startswith("J1_")
        }),
        "dup_name_site": name_site,
        "dup_row_coord": row_coord,
        "unused_pin_count": empty_net,
        "unused_members": unused_members,
        "pad_truth_pads": [p["num"] for p in pt["pads"]],
    }


def guard_denominator(kind: str, value: int) -> bool:
    """分母硬守卫：只接受两套既定分母，拒绝元件数 / 网名数等越界值。"""
    allowed = {
        "PAD_TRUTH_COVERAGE": PAD_TRUTH_COVERAGE_DENOMINATOR,
        "MEMBER_SD": MEMBER_SD_DENOMINATOR,
    }
    if kind not in allowed:
        raise AttributionError(f"未知分母口径：{kind!r}")
    if value in FORBIDDEN_DENOMINATORS:
        raise AttributionError(
            f"分母 {value} 属禁止取值域（元件数 295/294、网名数 74 不得当分母）"
        )
    if value != allowed[kind]:
        raise AttributionError(
            f"{kind} 分母应为 {allowed[kind]}，实测 {value}"
        )
    return True


def _collect_facts(kicad: Dict[str, Any], official: Dict[str, Any]) -> List[Dict[str, Any]]:
    """把两组实测差距展开为待归因事实清单（每事实挂候选原因码）。"""
    facts: List[Dict[str, Any]] = []

    # --- J 组：双站点 / 同坐标重复行（FP 行数 727 - 唯一 717 = 10） ---
    name_site_dropped = sum(
        e["rows"] - 1 for e in official["dup_name_site"]
    )
    facts.append({
        "fact_id": "dup_name_site",
        "group": "official",
        "subjects": [e["name"] for e in official["dup_name_site"]],
        "measure": name_site_dropped,
        "candidates": [DUP_NAME_SITE],
        "detail": "J1_13/J1_14 同名双站点，展开后多出 %d 行" % name_site_dropped,
    })

    row_coord_dropped = sum(
        e["rows"] - 1 for e in official["dup_row_coord"]
    )
    facts.append({
        "fact_id": "dup_row_coord",
        "group": "official",
        "subjects": [e["name"] for e in official["dup_row_coord"]],
        "measure": row_coord_dropped,
        "candidates": [DUP_ROW_COORD],
        "detail": "J2_1..4 同坐标整行重复，去重后多出 %d 行" % row_coord_dropped,
    })

    # --- J 组：PNP 引脚 719 vs 封装锚点 717，差 2（J1 合并焊盘） ---
    pin_gap = official["pnp_pins"] - official["unique"]
    facts.append({
        "fact_id": "pnp_vs_footprint_j1",
        "group": "official",
        "subjects": ["J1"],
        "measure": pin_gap,
        "candidates": [PNP_VS_FOOTPRINT_J1],
        "detail": "PNP %d 脚 - FP/pcb %d 锚点 = %d；J1 PNP %s 脚 -> FP/pcb 14 条目"
                  % (official["pnp_pins"], official["unique"], pin_gap,
                     official["j1_pnp_pins"]),
    })

    # --- J 组：非电气标记件 U6（PNP 295 vs FP 294，差 1） ---
    comp_gap = official["pnp_rows"] - official["fp_components"]
    facts.append({
        "fact_id": "non_elec_mark_u6",
        "group": "official",
        "subjects": ["U6"],
        "measure": comp_gap,
        "candidates": [NON_ELEC_MARK],
        "detail": "PNP %d 元件 - FP %d 元件 = %d；U6 二维码 0 引脚"
                  % (official["pnp_rows"], official["fp_components"], comp_gap),
    })

    # --- J 组：24 空网脚 ---
    facts.append({
        "fact_id": "unused_pin",
        "group": "official",
        "subjects": [m["ref"] for m in official["unused_members"]],
        "measure": official["unused_pin_count"],
        "candidates": [UNUSED_PIN],
        "detail": "pcb 空网脚 %d 个，netlist.net 网络块全部缺席"
                  % official["unused_pin_count"],
    })

    # --- K 组：层粒度不齐 ---
    facts.append({
        "fact_id": "layer_granularity",
        "group": "kicad",
        "subjects": ["pad-truth.layer", "flyingprobe.LAYER"],
        "measure": sum(kicad["pt_layer_distribution"].values()),
        "candidates": [LAYER_GRANULARITY],
        "detail": "PT 层号 %s vs FP 侧面 %s"
                  % (kicad["pt_layer_distribution"], kicad["fp_layer_distribution"]),
    })

    # --- K 组：网名体系不一致，交集 3 ---
    facts.append({
        "fact_id": "net_name_system",
        "group": "kicad",
        "subjects": kicad["net_name_intersection"],
        "measure": kicad["net_name_intersection_count"],
        "candidates": [NET_NAME_SYSTEM],
        "detail": "FP 自动名 %d 个 ∩ PT 实名 %d 个 = %d：%s"
                  % (kicad["fp_net_count"], kicad["pt_net_count"],
                     kicad["net_name_intersection_count"],
                     ", ".join(kicad["net_name_intersection"])),
    })

    return facts


def attribute_facts(facts: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """按优先级归因事实清单；落不到码 / 并列不定序 -> 阻断状态。"""
    assigned: Dict[str, List[Dict[str, Any]]] = {c: [] for c in CODE_ORDER}
    ambiguous: List[Dict[str, Any]] = []
    unassigned: List[Dict[str, Any]] = []

    for fact in facts:
        cands = [c for c in CODE_ORDER if c in fact.get("candidates", ())]
        if not cands:
            unassigned.append(fact)
            continue
        if fact.get("tie"):
            ambiguous.append({"fact": fact, "candidates": cands})
            continue
        assigned[cands[0]].append(fact)

    if ambiguous:
        status = "AMBIGUOUS"
    elif unassigned:
        status = "UNATTRIBUTED"
    else:
        status = "ATTRIBUTED"

    return {
        "status": status,
        "assigned": assigned,
        "ambiguous": ambiguous,
        "unassigned": unassigned,
    }


def _validate(kicad: Dict[str, Any], official: Dict[str, Any],
              attr: Dict[str, Any]) -> List[str]:
    """残差闭合校验：每条实测差距必须落到唯一原因码，返回未闭合说明。"""
    residual: List[str] = []

    # FP 行数差 = 双站点多出 + 同坐标重复多出。
    name_dropped = sum(
        e["rows"] - 1 for e in official["dup_name_site"]
    )
    coord_dropped = sum(
        e["rows"] - 1 for e in official["dup_row_coord"]
    )
    fp_row_gap = official["fp_rows"] - official["unique"]
    if name_dropped + coord_dropped != fp_row_gap:
        residual.append(
            "FP 行数差 %d 未闭合：双站点 %d + 同坐标 %d"
            % (fp_row_gap, name_dropped, coord_dropped)
        )

    # PNP 引脚差 2 必须归 J1 合并焊盘。
    if official["pnp_pins"] - official["unique"] != 2:
        residual.append("PNP 引脚差不是 2：%d"
                        % (official["pnp_pins"] - official["unique"]))

    # 元件差 1 必须归 U6 非电气标记件。
    if official["pnp_rows"] - official["fp_components"] != 1:
        residual.append("元件差不是 1：%d"
                        % (official["pnp_rows"] - official["fp_components"]))

    # 空网脚必须 24。
    if official["unused_pin_count"] != 24:
        residual.append("空网脚不是 24：%d" % official["unused_pin_count"])

    # 交集必须 3。
    if kicad["net_name_intersection_count"] != 3:
        residual.append("K 组网名交集不是 3：%d"
                        % kicad["net_name_intersection_count"])

    # 未归因 / 并列事实直接阻断。
    for fact in attr["unassigned"]:
        residual.append("事实落不到任何原因码：%s" % fact["fact_id"])
    for amb in attr["ambiguous"]:
        residual.append("原因码并列无法定序：%s -> %s"
                        % (amb["fact"]["fact_id"], amb["candidates"]))

    return residual


def build_report(kicad: Optional[Dict[str, Any]] = None,
                 official: Optional[Dict[str, Any]] = None,
                 facts: Optional[Sequence[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """生成三源归因报告；残差未闭合时状态置为阻断态。

    :param facts: 待测归因事实清单；缺省由两组实测数据展开。测试可注入合成
        事实以验证阻断路径。
    """
    kicad = kicad or load_kicad()
    official = official or load_official()

    facts = list(facts) if facts is not None else _collect_facts(kicad, official)
    attr = attribute_facts(facts)
    residual = _validate(kicad, official, attr)

    coverage_ratio = official["pad_array"] / official["padCount"]
    report: Dict[str, Any] = {
        "conclusion": CONCLUSION,
        "kicad": kicad,
        "official": official,
        "attribution": attr["assigned"],
        "ambiguous": attr["ambiguous"],
        "unassigned": attr["unassigned"],
        "residual": residual,
        "status": "ATTRIBUTED" if not residual else (
            "AMBIGUOUS" if attr["ambiguous"] else "UNATTRIBUTED"
        ),
        "denominators": {
            "PAD_TRUTH_COVERAGE": PAD_TRUTH_COVERAGE_DENOMINATOR,
            "MEMBER_SD": MEMBER_SD_DENOMINATOR,
        },
        "pad_truth_coverage": {
            "pads": official["pad_array"],
            "padCount": official["padCount"],
            "ratio": round(coverage_ratio, 6),
            "ratio_text": "%.6f" % coverage_ratio,
        },
    }
    return report


def format_summary(report: Dict[str, Any]) -> str:
    """人类可读的归因摘要（CLI / 证据归档共用）。"""
    k, j = report["kicad"], report["official"]
    lines = [
        CONCLUSION,
        "",
        "【K 组（KiCad 转换器产物，fixtures/real/kicad/out/）】",
        "fp_pins=%d pad_truth=%d with_net=%d unique_coord_layer=%d"
        % (k["fp_pins"], k["pad_truth"], k["with_net"],
           k["unique_coord_layer"]),
        "PT 层号分布=%s；FP 侧面分布=%s"
        % (k["pt_layer_distribution"], k["fp_layer_distribution"]),
        "FP 网名 %d ∩ PT 实名 %d = %d：%s"
        % (k["fp_net_count"], k["pt_net_count"],
           k["net_name_intersection_count"],
           ", ".join(k["net_name_intersection"])),
        "",
        "【J 组（嘉立创原生，fixtures/official/rev3-4layer-out/）】",
        "fp_rows=%d unique=%d padCount=%d pad_array=%d"
        % (j["fp_rows"], j["unique"], j["padCount"], j["pad_array"]),
        "pnp_rows=%d pnp_pins=%d fp_components=%d j1_pnp=%s j1_fp_entries=%d"
        % (j["pnp_rows"], j["pnp_pins"], j["fp_components"],
           j["j1_pnp_pins"], j["j1_fp_entries"]),
        "空网脚 unused_pin=%d；pad-truth 焊盘=%s"
        % (j["unused_pin_count"], ", ".join(j["pad_truth_pads"])),
        "PAD_TRUTH_COVERAGE = %d/%d = %s"
        % (j["pad_array"], j["padCount"],
           report["pad_truth_coverage"]["ratio_text"]),
        "",
        "【原因码分布（优先级从高到低）】",
    ]
    for code in CODE_ORDER:
        entries = report["attribution"][code]
        measure = sum(e["measure"] for e in entries)
        subjects = sorted({s for e in entries for s in e["subjects"]})
        lines.append(
            "- %s: 条目 %d，计量 %d，主体 %s"
            % (code, len(entries), measure, ", ".join(subjects) or "—")
        )
    lines += [
        "",
        "状态: %s" % report["status"],
    ]
    if report["residual"]:
        lines.append("残差:")
        lines.extend("  * %s" % r for r in report["residual"])
    return "\n".join(lines)


def run(facts: Optional[Sequence[Dict[str, Any]]] = None,
        kicad: Optional[Dict[str, Any]] = None,
        official: Optional[Dict[str, Any]] = None) -> int:
    """跑归因并返回退出码：完全归因 0；阻断态 1，stderr 记 UNATTRIBUTED。"""
    report = build_report(kicad=kicad, official=official, facts=facts)
    print(format_summary(report))
    if report["status"] != "ATTRIBUTED":
        print("UNATTRIBUTED: 归因未闭合，见残差清单。", file=sys.stderr)
        return 1
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI 入口：完全归因 exit 0；阻断态 exit 1。"""
    return run()


if __name__ == "__main__":
    sys.exit(main())
