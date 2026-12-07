---
id: DFM-06
category: manufacturing
default_severity: important
blocking_allowed: false
required_inputs: [drill, gerber_copper, gerber_mask]
check: via_in_pad
source_keys: [jlc, altium]
source_card_count: 5
generated_from: design_review/rules.json
---

# DFM-06 via-in-pad 未填/未盖

## 判定口径

- 默认级别：`important`；允许阻塞：`否`。
- 检查入口：`via_in_pad`；所需输入：`drill`、`gerber_copper`、`gerber_mask`。
- 证据要求：孔中心是否落在焊盘内、是否有阻焊开窗。
- 缺任一 required_input 时输出 `unknown`，不得用默认值补，不得默认 pass。
- 本规则 `blocking_allowed=false`：在任何 profile 下都不得阻塞，只做 advisory/important 提示。

## 适用边界

- 依赖板厂能力值：profile 字段为 null 视为未知，输出 unknown 而非 pass。

## 来源卡

| 卡片 | 出版方 | 置信度 | 抓取日期 |
|---|---|---|---|
| `kb-altium-dfm-problems.md` | Altium 官方资源站（中文） | high | 2026-12-07 |
| `kb-altium-via-in-pad.md` | Altium Resources | high | 2026-12-07 |
| `kb-ipc-a600-acceptability.md` | IPC | high | 2026-12-07 |
| `kb-jlc-ordering-guide.md` | JLCPCB | high | 2026-12-07 |
| `kb-jlc-via-slot.md` | JLCPCB | high | 2026-12-07 |

契约键：`jlc`、`altium`。
