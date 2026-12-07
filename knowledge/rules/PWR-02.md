---
id: PWR-02
category: power
default_severity: important
blocking_allowed: false
required_inputs: [placement, bom, stackup, gerber_copper]
check: ldo_thermal
source_keys: [ti_ldo, rohm_ldo]
source_card_count: 5
generated_from: design_review/rules.json
---

# PWR-02 LDO 散热铜/过孔不足或功耗超限

## 判定口径

- 默认级别：`important`；允许阻塞：`否`。
- 检查入口：`ldo_thermal`；所需输入：`placement`、`bom`、`stackup`、`gerber_copper`。
- 证据要求：预计功耗、散热铜面积、散热过孔数。
- 缺任一 required_input 时输出 `unknown`，不得用默认值补，不得默认 pass。
- 本规则 `blocking_allowed=false`：在任何 profile 下都不得阻塞，只做 advisory/important 提示。

## 适用边界

- 器件取值（电容值/ESR、功耗、负载电容）必须回器件 datasheet 与 BOM，知识卡只给布局/选型原则，不给具体数值结论。

## 来源卡

| 卡片 | 出版方 | 置信度 | 抓取日期 |
|---|---|---|---|
| `kb-ipc-2152-current-carrying.md` | IPC | high | 2026-12-07 |
| `kb-jlc-impedance-stackup.md` | JLCPCB | high | 2026-12-07 |
| `kb-rohm-ldo-layout.md` | ROHM | high | 2026-12-07 |
| `kb-ti-ldo-pmic-layout.md` | Texas Instruments (TI) | high | 2026-12-07 |
| `kb-ti-via-current-thermal.md` | Texas Instruments | high | 2026-12-07 |

契约键：`ti_ldo`、`rohm_ldo`。
