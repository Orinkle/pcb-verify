# 板厂能力 Profile

本目录存放版本化的板厂制造能力 profile，供 L1 设计审查（`design_review/`）按厂商取值。字段契约见 `design_review/profile.schema.json`。

- 本批版本：`2026-11`
- 取数日期（`retrieved_at`）：`2026-12-07`
- 数字来源：调研日志 `JLC-WORKLOG-2026-12-07-DESIGN-REVIEW` §4.1；官方链接见日志 §12 及各 profile 的 `source.official_urls` 与 `field_sources.<field>.url`。
- 每个非 null 能力值都必须在 `field_sources.<field>` 留有 `{value, url, retrieved_at, confidence, quote_max_40_words?}`；`value` 必须与 `capabilities.<field>` 一致。

## 字段含义

| 字段 | 类型 | 含义 |
|---|---|---|
| `layers` | `{min:int, max:int}` 或 null | 板厂可加工的层数区间。 |
| `min_trace_mm` | float 或 null | 最小线宽（mm）。 |
| `min_space_mm` | float 或 null | 最小线距（mm）。 |
| `min_annular_ring_mm` | float 或 null | PTH 焊盘孔环绝对最小值（mm）；孔环宽 =(pad 直径 − drill 直径)/2。 |
| `recommended_annular_ring_mm` | float 或 null | 推荐孔环（mm），是工艺余量口径，不等于绝对最小；两者不可混用。 |
| `min_npth_ring_mm` | float 或 null | 非金属化孔（NPTH）焊盘环最小宽度（mm）。 |
| `min_drill_mm` | float 或 null | 钻孔直径下限（mm）。 |
| `max_drill_mm` | float 或 null | 钻孔直径上限（mm）。 |
| `min_slot_plated_mm` | float 或 null | 金属化槽最小槽宽（mm）。 |
| `min_slot_npth_mm` | float 或 null | 非金属化槽最小槽宽（mm）。 |
| `min_copper_to_edge_routed_mm` | float 或 null | 铣边（routed outline）铜特征到板边最小距离（mm）。 |
| `min_copper_to_edge_vcut_mm` | float 或 null | V-cut 外形铜特征到板边最小距离（mm）。 |
| `min_silk_to_pad_mm` | float 或 null | 丝印字符到焊盘最小距离（mm）。 |
| `min_solder_mask_bridge_mm` | float 或 null | 阻焊桥最小宽度（mm）。 |
| `impedance_control` | bool 或 null | 是否支持阻抗控制；`true`/`false` 仅在官方明确说明时填写。 |
| `via_in_pad_supported` | bool 或 null | 是否支持盘中孔（via-in-pad，含填孔/盖油政策）。 |
| `castellated_holes` | bool 或 null | 是否支持半孔（castellated holes）。 |

## null 是未知，不是 0

- `null` 表示本次调研未从官方渠道核实到该数值；**它既不是 0，也不等于板厂不支持**。
- 规则引擎遇到 `null` 必须按 `unknown` 跳过该检查，不得把 `null` 当 0 去比对，也不得用经验值补齐。
- 补值前必须回到官方页面复核，在对应 `field_sources` 条目里写清 `value`、`url`、`retrieved_at`、`confidence`；查不到就继续保留 `null`。

## 怎么新增/更换厂商

1. 复制本目录任一 JSON，命名为 `<vendor>-YYYY-MM.json`（如 `pcbpop-2027-03.json`）。
2. 改顶层 `vendor`、`version`、`retrieved_at`、`source`；`source` 里写日志批次与官方链接。
3. 按官方能力表逐字段填 `capabilities`：**知道才写数字，不知道写 `null`**；不要照抄其他厂商 profile。
4. 每填一个非 null 字段，在 `field_sources` 对应条目写 `{value, url, retrieved_at, confidence, quote_max_40_words?}`；`value` 与 `capabilities` 保持一致。
5. 只新增 `profiles/` 下的文件；不改代码、不改 `knowledge/`、不改 `design_review/`。

## 版本与来源留痕

- profile 按 `version`（口径月份）+ `retrieved_at`（实际复核日期）双日期留痕；旧版本文件保留，不原地改历史数值。
- 每条非 null 能力值的 `url` 为官方页面；`confidence` 取 `high|medium|low`，调研摘要转述而非逐字核对的条目不得标 `high`。
- `notes` 只记录口径差异、option 级能力与未核实项，不写设计侧阈值；设计规则见 `design_review/rules.json`。

## 限制与复核周期

- 板厂公开能力表会随工艺调整而变化，本目录数字是 `2026-11` 时点的快照，**不是永久真值**。
- 建议每季度复核一次官方能力表；复核后新建带新月度 `version` 的 profile，旧 profile 归档保留。
- option 级 / 加急 / 特殊板材能力不在通用字段内；确需记录时写进 `notes`，不要塞进通用能力字段。

## 本批 null 清单与理由

### `jlc-2026-11.json`：非 null 11 项，null 6 项

| null 字段 | 理由 |
|---|---|
| `min_drill_mm` | 日志 §4.1 未给 JLC 钻孔直径下限。 |
| `max_drill_mm` | 日志 §4.1 未给 JLC 钻孔直径上限。 |
| `min_solder_mask_bridge_mm` | 日志仅提阻焊 LDI 可 1:1，未给阻焊桥最小宽度。 |
| `impedance_control` | 本次调研未核实是否支持阻抗控制。 |
| `via_in_pad_supported` | 本次调研未核实 via-in-pad 填/盖政策。 |
| `castellated_holes` | 本次调研未核实半孔能力。 |

非 null 11 项：`layers`、`min_trace_mm`、`min_space_mm`、`min_annular_ring_mm`、`recommended_annular_ring_mm`、`min_npth_ring_mm`、`min_slot_plated_mm`、`min_slot_npth_mm`、`min_copper_to_edge_routed_mm`、`min_copper_to_edge_vcut_mm`、`min_silk_to_pad_mm`。

### `pcbway-2026-11.json`：非 null 6 项，null 11 项

| null 字段 | 理由 |
|---|---|
| `recommended_annular_ring_mm` | 日志只给最小孔环 0.15 mm，未给推荐孔环。 |
| `min_npth_ring_mm` | 未给 NPTH 焊盘环宽度。 |
| `min_slot_plated_mm` | 未给金属化槽最小槽宽。 |
| `min_slot_npth_mm` | 未给非金属化槽最小槽宽。 |
| `min_copper_to_edge_routed_mm` | 未给铣边铜到板边距离。 |
| `min_copper_to_edge_vcut_mm` | 未给 V-cut 铜到板边距离。 |
| `min_silk_to_pad_mm` | 未给丝印到焊盘距离。 |
| `min_solder_mask_bridge_mm` | 未给阻焊桥最小宽度。 |
| `impedance_control` | 本次调研未核实。 |
| `via_in_pad_supported` | 本次调研未核实。 |
| `castellated_holes` | 本次调研未核实。 |

非 null 6 项：`layers`、`min_trace_mm`、`min_space_mm`、`min_annular_ring_mm`、`min_drill_mm`、`max_drill_mm`。
