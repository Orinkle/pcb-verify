---
id: CLK-02
category: clock
default_severity: advisory
blocking_allowed: false
required_inputs: [gerber_copper, placement]
check: crystal_ground_keepout
source_keys: [ti_crystal, epson_crystal]
source_card_count: 4
generated_from: design_review/rules.json
---

# CLK-02 晶振下方走线/地不完整/无包地

## 判定口径

- 默认级别：`advisory`；允许阻塞：`否`。
- 检查入口：`crystal_ground_keepout`；所需输入：`gerber_copper`、`placement`。
- 证据要求：晶振区域下方铜/走线、地过孔间距。
- 缺任一 required_input 时输出 `unknown`，不得用默认值补，不得默认 pass。
- 本规则 `blocking_allowed=false`：在任何 profile 下都不得阻塞，只做 advisory/important 提示。

## 适用边界

- 器件取值（电容值/ESR、功耗、负载电容）必须回器件 datasheet 与 BOM，知识卡只给布局/选型原则，不给具体数值结论。

## 来源卡

| 卡片 | 出版方 | 置信度 | 抓取日期 |
|---|---|---|---|
| `kb-epson-crystal-circuit.md` | Epson Device | high | 2026-12-07 |
| `kb-jlc-impedance-stackup.md` | JLCPCB | high | 2026-12-07 |
| `kb-nextpcb-crystal-layout.md` | NextPCB | high | 2026-12-07 |
| `kb-ti-crystal-layout.md` | Texas Instruments (TI) | high | 2026-12-07 |

契约键：`ti_crystal`、`epson_crystal`。
