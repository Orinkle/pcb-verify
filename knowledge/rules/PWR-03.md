---
id: PWR-03
category: power
default_severity: important
blocking_allowed: false
required_inputs: [netlist, placement, bom]
check: decoupling_presence
source_keys: [ti_ldo, jlc_regulator]
source_card_count: 2
generated_from: design_review/rules.json
---

# PWR-03 电源引脚缺少就近去耦

## 判定口径

- 默认级别：`important`；允许阻塞：`否`。
- 检查入口：`decoupling_presence`；所需输入：`netlist`、`placement`、`bom`。
- 证据要求：电源网络、器件引脚、去耦电容距离。
- 缺任一 required_input 时输出 `unknown`，不得用默认值补，不得默认 pass。
- 本规则 `blocking_allowed=false`：在任何 profile 下都不得阻塞，只做 advisory/important 提示。

## 适用边界

- 器件取值（电容值/ESR、功耗、负载电容）必须回器件 datasheet 与 BOM，知识卡只给布局/选型原则，不给具体数值结论。

## 来源卡

| 卡片 | 出版方 | 置信度 | 抓取日期 |
|---|---|---|---|
| `kb-jlcpcb-regulator-layout.md` | JLCPCB 技术博客 | high | 2026-12-07 |
| `kb-ti-ldo-pmic-layout.md` | Texas Instruments (TI) | high | 2026-12-07 |

契约键：`ti_ldo`、`jlc_regulator`。
