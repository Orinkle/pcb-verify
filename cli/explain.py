"""cli/explain.py —— 解释层：L1 定级 / L2 归因的确定性实现。

边界（架构铁律二 / 三）：

- 只读 L0 的 ``findings.json``，只追加 ``severity`` / ``pre_existing`` /
  ``rationale`` / ``llm`` / ``attribution`` / ``suggested_fix``；
- 不改 ``code`` / ``evidence`` / ``detector`` / ``fingerprint`` /
  ``finding_id`` / ``schema_version``，不输出 ``verdict``；
- ``severity`` 以 ``policy.severity_floor`` 为硬下限，只升不降；
- 默认 ``rules`` 解释器完全离线、可复现；``model`` 模式只把**归因措辞**交给
  厂商模型，定级仍由策略表给出，模型输出必须过 ``agents.validate`` 才算数。

解释不是判定。这里给出的根因与修法只供人看，不能反过来改变 L0 结论。
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Sequence

from kernel.policy import load_policy

# 解释器自身的版本号；``llm.model`` 必须带版本（校验器裸名会拒绝）。
EXPLAINER_MODEL = "rules-2026-12"

SEVERITY_RANK: Dict[str, int] = {
    "pre_existing": 0,
    "nit": 1,
    "important": 2,
    "blocker": 3,
}

# code -> (根因, 修法方向, 参考规则)。参考规则只取 knowledge/ 已有的 14 条，
# 不给解释层新增规则；没有确切对应就不硬挂。
_CODE_NOTES: Dict[str, Dict[str, Any]] = {
    "OPEN_CIRCUIT": {
        "cause": "同一网络的两处铜之间没有连续铜连接，连线在生产文件里断了；"
                 "DRC 不会报，板厂照做就是废板。",
        "fix": "回到 PCB 在两端焊盘之间补齐缺失线段（或恢复被删的走线），"
               "重新导出生产包后复跑。",
    },
    "SHORT_CIRCUIT": {
        "cause": "两个不同网络在铜层被连在一起（跨网走线或铜皮相接）。",
        "fix": "定位该坐标的跨网线段并删除或改线，检查铺铜与网络间距后重导。",
    },
    "MISSING_VIA": {
        "cause": "该点在多层铜层都有闪片（跨层连接点），钻孔层却没有对应钻孔；"
                 "跨层连接在制造上不成立。",
        "fix": "在过孔位置补 via（孔 + 各层焊盘），或核对导出是否漏了钻孔文件后重导。",
    },
    "MISSING_PAD": {
        "cause": "网表给出的焊盘在生产文件里不存在，该引脚没有可焊位置。",
        "fix": "检查该器件封装是否被删改、焊盘是否被误删、导出是否漏层；补齐后重导。",
    },
    "PAD_COUNT_MISMATCH": {
        "cause": "生产文件重建出的焊盘数与真值不一致；无网络焊盘已单列，不计入本项。",
        "fix": "对比两侧焊盘清单，找出多出 / 缺失的焊盘，确认是封装改动还是导出缺层。",
    },
    "MULTI_PIN_NET_COUNT_MISMATCH": {
        "cause": "引脚数 ≥2 的网络个数与真值不一致，通常意味着有网络被合并或拆散。",
        "fix": "按网络逐条对照，找出被合并 / 拆分的网络，回原理图核对连接。",
    },
    "NET_SIZE_DISTRIBUTION_MISMATCH": {
        "cause": "网络规模分布（每个网络几个引脚）与真值不一致，说明有连接被改接。",
        "fix": "比对分布差异对应的网络，确认是漏连还是错连。",
    },
    "AMBIGUOUS_NET_MAPPING": {
        "cause": "缺 pad-truth（Mode B）或映射存在多解，重建组到网络名无法唯一确定；"
                 "这是真值不足，不是板子缺陷。",
        "fix": "补 pad-truth（或用 CLI 重新导出）后走 Mode A；在此之前不下逐盘结论。",
    },
    "PAD_NET_ASSIGNMENT_MISMATCH": {
        "cause": "逐焊盘归属与原理图不符：某个焊盘在生产文件里连到了别的网络。",
        "fix": "按坐标核对该焊盘实际连的铜，回到 PCB 修正连接。",
    },
    "PAD_TRUTH_COVERAGE": {
        "cause": "pad-truth 声明覆盖全板，实际只给出少量样本（声明数与数组条数不符），"
                 "真值不足以支撑全板结论。",
        "fix": "用 tools.jlc.cli export 重新导出完整 pad-truth 再复跑；"
               "在此之前结论标 blocked_by_truth，不外推全板。",
    },
    "NON_ORTHOGONAL_TRACK": {
        "cause": "走线既非水平也非垂直（G02/G03 圆弧不计入斜线）。",
        "fix": "改为正交走线；确属有意设计的 45° 走线，由人在策略里显式开启后再评。",
    },
    "DANGLING_TRACK": {
        "cause": "走线端点悬空：既不接焊盘 / 过孔，也不与其他铜相接。",
        "fix": "删除多余线段，或补上它本该连接的端点。",
    },
    "UNRESOLVED_APERTURE": {
        "cause": "光圈（aperture）在文件里没有定义，该段几何无法解析。",
        "fix": "检查 Gerber 头部 %ADD 定义是否缺失；先修文件再核验。",
    },
    "DRILL_HIT_UNMATCHED": {
        "cause": "钻孔命中处没有对应的铜环 / 闪片，孔打在了没有铜的位置。",
        "fix": "核对钻孔与铜层是否同一版，确认孔位与焊盘中心对齐。",
        "refs": "DFM-01（孔环）",
    },
    "DRILL_FEATURE_UNSUPPORTED": {
        "cause": "钻孔文件出现 v1 未支持的钻型（如 G85 槽孔），该特性未被几何模型覆盖。",
        "fix": "属显式未支持：先人工核对槽孔，再决定是否补槽孔几何模型（契约变更）。",
        "refs": "DFM-04（槽孔）",
    },
    "POUR_GEOMETRY_UNSUPPORTED": {
        "cause": "铺铜几何超出 v1 可判定子集（孤岛 / 热焊盘 relief / 铜皮间距），"
                 "按策略显式报未支持，不静默跳过。",
        "fix": "该项交人工或客户端复核；不得当成已证明。",
    },
    "INTERNAL_ERROR": {
        "cause": "内核自身异常，本次结论不成立。",
        "fix": "保留产物与输入交维护者定位；不要据此放行。",
    },
}

_FALLBACK = {
    "cause": "该 code 没有预置解释模板，只能确认它由 L0 内核给出；"
             "根因证据不足，待人工复核。",
    "fix": "按 evidence 里的文件与坐标人工核对；不要凭猜测改板。",
}


class ExplainError(Exception):
    """解释层失败：模型输出不可用 / 缺 Key / 解析失败。"""


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------


def severity_floor_map(policy: Any = None) -> Dict[str, str]:
    """从 policy.severity_floor 取 code -> 下限，与校验器同一出处。"""
    if policy is None:
        policy = load_policy(None)
    floors: Dict[str, str] = {}
    for entry in policy.severity_floor:
        floor = str(entry["floor"])
        for code in entry.get("codes", []):
            floors[str(code)] = floor
    return floors


def _coords_text(finding: Dict[str, Any], limit: int = 3) -> str:
    coords = (finding.get("evidence") or {}).get("coordinates_mm") or []
    parts = []
    for c in coords[:limit]:
        role = c.get("role")
        point = f"({c['x']:.3f},{c['y']:.3f})"
        parts.append(f"{point}[{role}]" if role else point)
    if len(coords) > limit:
        parts.append(f"…共 {len(coords)} 点")
    return " ".join(parts)


def _counts_text(finding: Dict[str, Any], limit: int = 4) -> str:
    counts = (finding.get("evidence") or {}).get("counts") or {}
    items = []
    for key, value in list(counts.items())[:limit]:
        if isinstance(value, list):
            shown = ",".join(str(v) for v in value[:6])
            items.append(f"{key}=[{shown}{'…' if len(value) > 6 else ''}]")
        else:
            items.append(f"{key}={value}")
    return "；".join(items)


def _sources_text(finding: Dict[str, Any]) -> str:
    files = (finding.get("evidence") or {}).get("source_files") or []
    return ", ".join(files) if files else "（未给出源文件）"


def _rationale(finding: Dict[str, Any], floor: Optional[str],
               severity: str) -> str:
    code = finding.get("code")
    layer = finding.get("layer")
    parts = [f"L0 确定性内核判 {code}（{layer}），依据 {_sources_text(finding)}"]
    coords = _coords_text(finding)
    if coords:
        parts.append(f"证据坐标 {coords}")
    counts = _counts_text(finding)
    if counts:
        parts.append(f"计数 {counts}")
    if floor:
        parts.append(f"策略下限 {floor}，本条维持 {severity}，未下调")
    else:
        parts.append(f"策略未登记该 code 的下限，按 L0 原值 {severity} 保留")
    return "；".join(parts) + "。"


def _notes_for(code: str) -> Dict[str, Any]:
    return _CODE_NOTES.get(code, _FALLBACK)


def attribution_for(finding: Dict[str, Any]) -> Dict[str, str]:
    """规则解释器：给单条 finding 的 attribution / suggested_fix。"""
    notes = _notes_for(finding["code"])
    attribution = (
        f"{notes['cause']}证据位置：{_sources_text(finding)}"
        + (f" @ {_coords_text(finding)}" if _coords_text(finding) else "")
    )
    if notes.get("refs"):
        # 知识库规则属正向设计审查，这里只作线索，不改判定。
        attribution += f"（参考 {notes['refs']}，仅作线索，判定仍以 L0 证据为准）"
    attribution += " 本解释不改变 L0 判定。"
    return {"attribution": attribution, "suggested_fix": notes["fix"]}


# ---------------------------------------------------------------------------
# L1 / L2 构造
# ---------------------------------------------------------------------------


def build_l1(
    findings: Sequence[Dict[str, Any]],
    *,
    policy: Any = None,
    provider: str = "rules",
    model: str = EXPLAINER_MODEL,
    round_no: int = 1,
) -> List[Dict[str, Any]]:
    """在 L0 findings 上追加 L1 字段，返回新列表（不修改入参）。"""
    floors = severity_floor_map(policy)
    out: List[Dict[str, Any]] = []
    for finding in findings:
        code = str(finding.get("code"))
        floor = floors.get(code)
        severity = finding.get("severity") or floor or "important"
        if floor and SEVERITY_RANK.get(severity, 0) < SEVERITY_RANK.get(floor, 0):
            severity = floor  # 只升不降
        item = dict(finding)
        item["severity"] = severity
        item["pre_existing"] = False  # 无法证明是历史遗留，一律不标记
        item["rationale"] = _rationale(finding, floor, severity)
        item["llm"] = {
            "provider": provider,
            "model": model,
            "role": "ranker",
            "round": round_no,
        }
        out.append(item)
    return out


def build_l2(
    l1_findings: Sequence[Dict[str, Any]],
    attributions: Dict[str, Dict[str, str]],
) -> List[Dict[str, Any]]:
    """在 L1 结果上追加 attribution / suggested_fix；L1 字段原样保留。"""
    out: List[Dict[str, Any]] = []
    for finding in l1_findings:
        fid = str(finding.get("finding_id"))
        pair = attributions.get(fid) or attribution_for(finding)
        item = dict(finding)
        item["attribution"] = pair["attribution"]
        item["suggested_fix"] = pair["suggested_fix"]
        out.append(item)
    return out


def rule_attributions(
    findings: Sequence[Dict[str, Any]],
) -> Dict[str, Dict[str, str]]:
    return {
        str(f.get("finding_id")): attribution_for(f) for f in findings
    }


# ---------------------------------------------------------------------------
# 模型解释（只换措辞，不换判定）
# ---------------------------------------------------------------------------

_PROMPT_RULES = (
    "你是 PCB 生产包核验的归因助手。下面每条 finding 由确定性内核判定，"
    "code、证据、严重度与判定都不可更改，也不允许否认缺陷存在。\n"
    "只输出一个 JSON 数组，每项形如 "
    '{"finding_id": "F000001", "attribution": "…", "suggested_fix": "…"}，'
    "不要输出数组以外的任何文字。\n"
    "要求：attribution 说清根因环节并用 evidence 里的文件 / 坐标作证；"
    "suggested_fix 只给方向，不建议忽略或放行；"
    "根因无法从证据推断时写「证据不足，待人工复核」；"
    "禁止输出 verdict 字段。"
)


def _compact_findings(findings: Sequence[Dict[str, Any]]) -> str:
    rows = []
    for f in findings:
        rows.append({
            "finding_id": f.get("finding_id"),
            "code": f.get("code"),
            "layer": f.get("layer"),
            "severity": f.get("severity"),
            "evidence": {
                "source_files": (f.get("evidence") or {}).get("source_files"),
                "coordinates_mm": (f.get("evidence") or {}).get("coordinates_mm"),
                "counts": (f.get("evidence") or {}).get("counts"),
                "nets": (f.get("evidence") or {}).get("nets"),
                "note": (f.get("evidence") or {}).get("note"),
            },
        })
    return json.dumps(rows, ensure_ascii=False, indent=2)


def _extract_json_array(text: str) -> List[Any]:
    start = text.find("[")
    end = text.rfind("]")
    if start < 0 or end <= start:
        raise ExplainError("模型输出里找不到 JSON 数组")
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise ExplainError(f"模型输出不是合法 JSON：{exc}") from exc
    if not isinstance(data, list):
        raise ExplainError("模型输出的顶层不是数组")
    return data


def model_attributions(
    findings: Sequence[Dict[str, Any]],
    *,
    provider_name: str,
    model: str,
) -> Dict[str, Dict[str, str]]:
    """调用厂商模型产出归因；任何不合规输出都抛 ExplainError。"""
    if not findings:
        return {}
    from providers import get_provider  # 延迟导入：无 Key 环境不构造厂商客户端

    provider = get_provider(provider_name)
    messages = [
        {"role": "system", "content": _PROMPT_RULES},
        {"role": "user", "content": "findings：\n" + _compact_findings(findings)},
    ]
    try:
        raw = provider.complete(messages, model=model, temperature=0.2)
    except Exception as exc:  # ProviderError 或底层网络异常
        raise ExplainError(f"{provider_name} 调用失败：{type(exc).__name__}") from exc

    data = _extract_json_array(strip_fence(raw))
    known = {str(f.get("finding_id")) for f in findings}
    out: Dict[str, Dict[str, str]] = {}
    for entry in data:
        if not isinstance(entry, dict):
            raise ExplainError("模型输出数组里有非对象元素")
        fid = str(entry.get("finding_id") or "")
        if fid not in known:
            raise ExplainError(f"模型编造了不存在的 finding_id：{fid!r}")
        attribution = str(entry.get("attribution") or "").strip()
        fix = str(entry.get("suggested_fix") or "").strip()
        if not attribution or not fix:
            raise ExplainError(f"{fid}: attribution / suggested_fix 为空")
        out[fid] = {"attribution": attribution, "suggested_fix": fix}

    missing = known - set(out)
    if missing:
        raise ExplainError(f"模型漏答 {len(missing)} 条：{sorted(missing)[:3]}")
    return out


_JSON_FENCE_RE = re.compile(r"^```[a-zA-Z]*\n|\n```$")


def strip_fence(text: str) -> str:
    """容错：去掉 ```json 围栏。"""
    return _JSON_FENCE_RE.sub("", (text or "").strip())
