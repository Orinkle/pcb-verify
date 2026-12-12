"""kernel.truth_layers —— B2-01 真值分层契约（TRUTH-LAYERS）。

依据 ``research/05-debate-record.md`` §5.4「分级真值」五条规则与 §5.5 决策行
1/2/3/4/8：不设单一主真值，四个判定维度各定唯一裁判源；源间冲突交 L0 状态机
升级；本包不做源间表决、不出综合总分。

四维与裁判源（逐字固定）：

- ``anchor``（锚点：ref + padnum + 坐标 + 层 + 面）→ 清洗后飞针表
  ``flying_probe_cleaned``。
- ``net_ownership``（网络归属）→ ``pcb_netlist_txt`` 与 ``netlist_net`` 双源一致
  才采信；不一致判 ``mismatch``；飞针网名不得反向覆盖。
- ``geometry_connectivity``（几何连通：过孔 / 内层 / 覆铜）→ Gerber/DRL 并查集
  产出，强制标 ``reconstructed``（重建值），不进真值锚点集合。
- ``engineering_reference``（工程对照）→ ``.eprj3`` 在场时跨文档比对覆盖包内
  两源；不在场对应条目 ``blocked_by_truth``，包内源不得冒充工程真值。

缺失处置：单源缺该对象 → ``unknown``，禁止用邻接关系补判连通；所有源都缺 →
``blocked_by_truth``（不是 fail）。

本包只定义状态机、状态取值域与契约结构：不接 runner、不写五态计数、不调用
任何 L0 判定代码、不 import ``kernel.equivalence``。纯标准库。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, FrozenSet, Optional, Tuple

# ---- 维度与状态封闭枚举 ---------------------------------------------------

ANCHOR = "anchor"
NET_OWNERSHIP = "net_ownership"
GEOMETRY_CONNECTIVITY = "geometry_connectivity"
ENGINEERING_REFERENCE = "engineering_reference"

DIMENSIONS: FrozenSet[str] = frozenset(
    {ANCHOR, NET_OWNERSHIP, GEOMETRY_CONNECTIVITY, ENGINEERING_REFERENCE}
)

STATE_ALIGNED = "aligned"
STATE_MISMATCH = "mismatch"
STATE_UNKNOWN = "unknown"
STATE_BLOCKED_BY_TRUTH = "blocked_by_truth"
STATE_RECONSTRUCTED = "reconstructed"

STATES: FrozenSet[str] = frozenset(
    {
        STATE_ALIGNED,
        STATE_MISMATCH,
        STATE_UNKNOWN,
        STATE_BLOCKED_BY_TRUTH,
        STATE_RECONSTRUCTED,
    }
)

# 仅几何连通维度允许使用 reconstructed 状态。
RECONSTRUCTED_DIMENSION = GEOMETRY_CONNECTIVITY

SITUATION_SINGLE = "single"
SITUATION_AGREEMENT = "agreement"
SITUATION_CONFLICT = "conflict"

SITUATIONS: FrozenSet[str] = frozenset(
    {SITUATION_SINGLE, SITUATION_AGREEMENT, SITUATION_CONFLICT}
)

# ---- 裁判源登记 -----------------------------------------------------------

ADJUDICATORS: Dict[str, Tuple[str, ...]] = {
    ANCHOR: ("flying_probe_cleaned",),
    NET_OWNERSHIP: ("pcb_netlist_txt", "netlist_net"),
    GEOMETRY_CONNECTIVITY: ("gerber_drl_unionfind",),
    ENGINEERING_REFERENCE: ("eprj3",),
}

# 各维度禁止当作真值采信的源（出现只登记，不参与裁判）。
FORBIDDEN_OVERRIDES: Dict[str, Tuple[str, ...]] = {
    NET_OWNERSHIP: ("flying_probe_net_name",),
    ENGINEERING_REFERENCE: (
        "pcb_netlist_txt",
        "netlist_net",
        "flying_probe_cleaned",
    ),
}

SOURCE_ROLE: Dict[str, str] = {
    "flying_probe_cleaned": "adjudicator",
    "pcb_netlist_txt": "adjudicator",
    "netlist_net": "adjudicator",
    "gerber_drl_unionfind": "reconstructed",
    "eprj3": "engineering_reference",
}

SCHEMA_VERSION = "1.0.0"


@dataclass(frozen=True)
class Observation:
    """一个对象在某维度上的多源观测。

    - ``dimension``: 四维之一。
    - ``situation``: 单源有 / 双源一致 / 双源冲突。
    - ``missing``: 对象是否在所有适用裁判源中缺失。
    - ``values``: 裁判源 → 观测值；源缺记 None。非裁判源只登记不采信。
    - ``engineering_present``: 仅工程对照维度使用；``False`` 表示 ``.eprj3`` 不在场。
    - ``source_files``: 证据文件相对路径。
    - ``note``: 判定依据留痕。
    """

    dimension: str
    situation: str
    missing: bool
    values: Dict[str, Any] = field(default_factory=dict)
    engineering_present: Optional[bool] = None
    source_files: Tuple[str, ...] = ()
    note: str = ""


@dataclass(frozen=True)
class TruthCell:
    """真值分层单格判定结果。"""

    dimension: str
    object_ref: str
    state: str
    source: str
    evidence: Dict[str, Any]
    reconstructed: bool
    in_truth_anchor_set: bool


# ---- 决策矩阵 -------------------------------------------------------------

# 24 格：4 维度 × 3 情形 × 有/无缺失。每格规则见状态取值与维度注释。
DECISION_MATRIX: Dict[Tuple[str, str, bool], str] = {
    # anchor：唯一裁判源为清洗后飞针表；额外源不改变锚点判定。
    (ANCHOR, SITUATION_SINGLE, False): STATE_ALIGNED,
    (ANCHOR, SITUATION_SINGLE, True): STATE_UNKNOWN,
    (ANCHOR, SITUATION_AGREEMENT, False): STATE_ALIGNED,
    (ANCHOR, SITUATION_AGREEMENT, True): STATE_UNKNOWN,
    (ANCHOR, SITUATION_CONFLICT, False): STATE_UNKNOWN,
    (ANCHOR, SITUATION_CONFLICT, True): STATE_UNKNOWN,
    # net_ownership：双源一致才采信；单源不足；全缺 blocked_by_truth。
    (NET_OWNERSHIP, SITUATION_SINGLE, False): STATE_UNKNOWN,
    (NET_OWNERSHIP, SITUATION_SINGLE, True): STATE_BLOCKED_BY_TRUTH,
    (NET_OWNERSHIP, SITUATION_AGREEMENT, False): STATE_ALIGNED,
    (NET_OWNERSHIP, SITUATION_AGREEMENT, True): STATE_BLOCKED_BY_TRUTH,
    (NET_OWNERSHIP, SITUATION_CONFLICT, False): STATE_MISMATCH,
    (NET_OWNERSHIP, SITUATION_CONFLICT, True): STATE_BLOCKED_BY_TRUTH,
    # geometry_connectivity：并查集重建值；缺失 unknown；不进锚点集合。
    (GEOMETRY_CONNECTIVITY, SITUATION_SINGLE, False): STATE_RECONSTRUCTED,
    (GEOMETRY_CONNECTIVITY, SITUATION_SINGLE, True): STATE_UNKNOWN,
    (GEOMETRY_CONNECTIVITY, SITUATION_AGREEMENT, False): STATE_RECONSTRUCTED,
    (GEOMETRY_CONNECTIVITY, SITUATION_AGREEMENT, True): STATE_UNKNOWN,
    (GEOMETRY_CONNECTIVITY, SITUATION_CONFLICT, False): STATE_RECONSTRUCTED,
    (GEOMETRY_CONNECTIVITY, SITUATION_CONFLICT, True): STATE_UNKNOWN,
    # engineering_reference：.eprj3 在场才对照；不在场 blocked_by_truth。
    (ENGINEERING_REFERENCE, SITUATION_SINGLE, False): STATE_ALIGNED,
    (ENGINEERING_REFERENCE, SITUATION_SINGLE, True): STATE_BLOCKED_BY_TRUTH,
    (ENGINEERING_REFERENCE, SITUATION_AGREEMENT, False): STATE_ALIGNED,
    (ENGINEERING_REFERENCE, SITUATION_AGREEMENT, True): STATE_BLOCKED_BY_TRUTH,
    (ENGINEERING_REFERENCE, SITUATION_CONFLICT, False): STATE_MISMATCH,
    (ENGINEERING_REFERENCE, SITUATION_CONFLICT, True): STATE_BLOCKED_BY_TRUTH,
}


def _adjudicator(dimension: str) -> str:
    return ADJUDICATORS[dimension][0]


def classify(observation: Observation, object_ref: str) -> TruthCell:
    """按决策矩阵产出单格真值状态。不调用任何 L0 判定代码。"""
    if observation.dimension not in DIMENSIONS:
        raise ValueError(f"unknown dimension: {observation.dimension!r}")
    if observation.situation not in SITUATIONS:
        raise ValueError(f"unknown situation: {observation.situation!r}")

    state = DECISION_MATRIX[
        (observation.dimension, observation.situation, observation.missing)
    ]

    # 工程对照维度：.eprj3 不在场，对应条目一律 blocked_by_truth，
    # 包内源不得冒充工程真值。
    if observation.dimension == ENGINEERING_REFERENCE:
        if observation.engineering_present is False:
            state = STATE_BLOCKED_BY_TRUTH

    if (
        state == STATE_RECONSTRUCTED
        and observation.dimension != RECONSTRUCTED_DIMENSION
    ):
        raise ValueError("reconstructed 状态仅允许用于几何连通维度")

    source = _adjudicator(observation.dimension)
    ignored = tuple(
        name
        for name in observation.values
        if name in FORBIDDEN_OVERRIDES.get(observation.dimension, ())
    )

    reconstructed = state == STATE_RECONSTRUCTED
    in_anchor = observation.dimension == ANCHOR and state == STATE_ALIGNED

    evidence: Dict[str, Any] = {
        "source_files": list(observation.source_files),
        "situation": observation.situation,
        "note": observation.note or _default_note(state),
    }
    if ignored:
        evidence["ignored_non_adjudicator_sources"] = list(ignored)

    return TruthCell(
        dimension=observation.dimension,
        object_ref=object_ref,
        state=state,
        source=source,
        evidence=evidence,
        reconstructed=reconstructed,
        in_truth_anchor_set=in_anchor,
    )


def _default_note(state: str) -> str:
    notes = {
        STATE_ALIGNED: "裁判源观测一致，采信。",
        STATE_MISMATCH: "裁判源观测冲突，升级 L0 状态机。",
        STATE_UNKNOWN: "裁判源缺该对象或不可推导；禁止邻接关系补判。",
        STATE_BLOCKED_BY_TRUTH: (
            "所有裁判源缺失，或工程源不在场；记 blocked_by_truth，不记 fail。"
        ),
        STATE_RECONSTRUCTED: "Gerber/DRL 并查集重建值；不进真值锚点集合。",
    }
    return notes[state]


def cell_to_dict(cell: TruthCell) -> Dict[str, Any]:
    """序列化为符合 ``truth-layers.schema.json`` 的字典。"""
    return {
        "schema_version": SCHEMA_VERSION,
        "dimension": cell.dimension,
        "object_ref": cell.object_ref,
        "state": cell.state,
        "source": {
            "name": cell.source,
            "role": SOURCE_ROLE[cell.source],
        },
        "evidence": cell.evidence,
        "reconstructed": cell.reconstructed,
        "in_truth_anchor_set": cell.in_truth_anchor_set,
    }


def is_adjudicator(dimension: str, source: str) -> bool:
    """``source`` 是否为该维度的裁判源。"""
    return source in ADJUDICATORS.get(dimension, ())
