---
id: DFM-01
category: manufacturing
default_severity: blocker
blocking_allowed: true
required_inputs: [drill, gerber_copper, profile]
check: annular_ring
source_keys: [jlc, pcbway]
source_card_count: 7
generated_from: design_review/rules.json
---

# DFM-01 PTH/NPTH 孔环小于板厂最小值

## 判定口径

- 默认级别：`blocker`；允许阻塞：`是`。
- 检查入口：`annular_ring`；所需输入：`drill`、`gerber_copper`、`profile`。
- 证据要求：孔坐标、孔径、焊盘直径、孔环=(pad-drill)/2。
- 缺任一 required_input 时输出 `unknown`，不得用默认值补，不得默认 pass。
- 只有客观违反 profile 能力值、且 profile 对应字段非 null 时才可升级为 blocker；profile 字段为 null 时最多 important。

## 适用边界

- 依赖板厂能力值：profile 字段为 null 视为未知，输出 unknown 而非 pass。

## 来源卡

| 卡片 | 出版方 | 置信度 | 抓取日期 |
|---|---|---|---|
| `kb-altium-dfm-problems.md` | Altium 官方资源站（中文） | high | 2026-12-07 |
| `kb-ipc-a600-acceptability.md` | IPC | high | 2026-12-07 |
| `kb-jlc-capabilities.md` | JLCPCB | high | 2026-12-07 |
| `kb-jlc-ordering-guide.md` | JLCPCB | high | 2026-12-07 |
| `kb-jlc-via-slot.md` | JLCPCB | high | 2026-12-07 |
| `kb-pcbway-advanced.md` | PCBWay | medium | 2026-12-07 |
| `kb-pcbway-capabilities.md` | PCBWay | high | 2026-12-07 |

契约键：`jlc`、`pcbway`。
