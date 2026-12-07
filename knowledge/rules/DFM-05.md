---
id: DFM-05
category: manufacturing
default_severity: important
blocking_allowed: false
required_inputs: [gerber_mask, gerber_copper, profile]
check: solder_mask_bridge
source_keys: [jlc, altium]
source_card_count: 5
generated_from: design_review/rules.json
---

# DFM-05 阻焊桥过窄或开窗错误

## 判定口径

- 默认级别：`important`；允许阻塞：`否`。
- 检查入口：`solder_mask_bridge`；所需输入：`gerber_mask`、`gerber_copper`、`profile`。
- 证据要求：相邻开窗间距、焊盘间距。
- 缺任一 required_input 时输出 `unknown`，不得用默认值补，不得默认 pass。
- 本规则 `blocking_allowed=false`：在任何 profile 下都不得阻塞，只做 advisory/important 提示。

## 适用边界

- 依赖板厂能力值：profile 字段为 null 视为未知，输出 unknown 而非 pass。

## 来源卡

| 卡片 | 出版方 | 置信度 | 抓取日期 |
|---|---|---|---|
| `kb-altium-dfm-problems.md` | Altium 官方资源站（中文） | high | 2026-12-07 |
| `kb-ipc-2221b.md` | IPC | high | 2026-12-07 |
| `kb-ipc-a600-acceptability.md` | IPC | high | 2026-12-07 |
| `kb-jlc-capabilities.md` | JLCPCB | high | 2026-12-07 |
| `kb-jlc-ordering-guide.md` | JLCPCB | high | 2026-12-07 |

契约键：`jlc`、`altium`。
