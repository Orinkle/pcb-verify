---
id: THM-01
category: thermal
default_severity: important
blocking_allowed: false
required_inputs: [placement, bom, stackup, gerber_copper]
check: thermal_vias
source_keys: [ti_ldo, altium]
source_card_count: 4
generated_from: design_review/rules.json
---

# THM-01 功率器件散热过孔/铜面积不足

## 判定口径

- 默认级别：`important`；允许阻塞：`否`。
- 检查入口：`thermal_vias`；所需输入：`placement`、`bom`、`stackup`、`gerber_copper`。
- 证据要求：器件功耗、散热焊盘、过孔阵列。
- 缺任一 required_input 时输出 `unknown`，不得用默认值补，不得默认 pass。
- 本规则 `blocking_allowed=false`：在任何 profile 下都不得阻塞，只做 advisory/important 提示。

## 适用边界

- 器件取值（电容值/ESR、功耗、负载电容）必须回器件 datasheet 与 BOM，知识卡只给布局/选型原则，不给具体数值结论。

## 来源卡

| 卡片 | 出版方 | 置信度 | 抓取日期 |
|---|---|---|---|
| `kb-altium-dfm-problems.md` | Altium 官方资源站（中文） | high | 2026-12-07 |
| `kb-ipc-2152-current-carrying.md` | IPC | high | 2026-12-07 |
| `kb-ti-ldo-pmic-layout.md` | Texas Instruments (TI) | high | 2026-12-07 |
| `kb-ti-via-current-thermal.md` | Texas Instruments | high | 2026-12-07 |

契约键：`ti_ldo`、`altium`。
