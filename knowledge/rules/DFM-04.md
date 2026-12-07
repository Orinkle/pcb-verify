---
id: DFM-04
category: manufacturing
default_severity: important
blocking_allowed: true
required_inputs: [slots, drill, profile]
check: slot_geometry
source_keys: [jlc, ucamco]
source_card_count: 3
generated_from: design_review/rules.json
---

# DFM-04 金属化/非金属化槽宽或长宽比不达标

## 判定口径

- 默认级别：`important`；允许阻塞：`是`。
- 检查入口：`slot_geometry`；所需输入：`slots`、`drill`、`profile`。
- 证据要求：槽起止点、槽宽、镀覆属性。
- 缺任一 required_input 时输出 `unknown`，不得用默认值补，不得默认 pass。
- 只有客观违反 profile 能力值、且 profile 对应字段非 null 时才可升级为 blocker；profile 字段为 null 时最多 important。

## 适用边界

- 依赖板厂能力值：profile 字段为 null 视为未知，输出 unknown 而非 pass。

## 来源卡

| 卡片 | 出版方 | 置信度 | 抓取日期 |
|---|---|---|---|
| `kb-excellon-g85-slot.md` | Vectree（第三方技术说明，非 Excellon 官方标准） | medium | 2026-12-07 |
| `kb-jlc-via-slot.md` | JLCPCB | high | 2026-12-07 |
| `kb-ucamco-gerber-spec.md` | Ucamco | low | 2026-12-07 |

契约键：`jlc`、`ucamco`。
