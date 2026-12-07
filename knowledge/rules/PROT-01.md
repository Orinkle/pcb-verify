---
id: PROT-01
category: protection
default_severity: important
blocking_allowed: false
required_inputs: [netlist, placement, bom]
check: esd_protection
source_keys: [altium, eda_agent]
source_card_count: 3
generated_from: design_review/rules.json
---

# PROT-01 外部连接器无 ESD/TVS 或距离过远

## 判定口径

- 默认级别：`important`；允许阻塞：`否`。
- 检查入口：`esd_protection`；所需输入：`netlist`、`placement`、`bom`。
- 证据要求：连接器网络、TVS 器件、距离。
- 缺任一 required_input 时输出 `unknown`，不得用默认值补，不得默认 pass。
- 本规则 `blocking_allowed=false`：在任何 profile 下都不得阻塞，只做 advisory/important 提示。

## 适用边界

- 只判「是否有保护器件且位置合理」，不判 ESD 等级是否达标；等级需回器件规格书。

## 来源卡

| 卡片 | 出版方 | 置信度 | 抓取日期 |
|---|---|---|---|
| `kb-altium-dfm-problems.md` | Altium 官方资源站（中文） | high | 2026-12-07 |
| `kb-eda-agent.md` | Salitronic（eda-agent 项目页） | high | 2026-12-07 |
| `kb-ti-esd-layout.md` | Texas Instruments (TI) | high | 2026-12-07 |

契约键：`altium`、`eda_agent`。
