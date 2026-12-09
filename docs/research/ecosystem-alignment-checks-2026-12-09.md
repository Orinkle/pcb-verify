# 生态对齐检查记录（2026-12-09 D03-align）

- 入口：`python3 -m tools.jlc.alignment --project <工程> --export <生产包> [--out report.json]`
- 报告契约：`schemas/alignment-report.schema.json`（schema_version 1.0.0）
- 范围：把 `.eprj3` / netlist / Gerber / 钻孔 / pad-truth / BOM / placement 的计数逐项对齐；
  缺数据记 `unknown`，不可推导的对照（Gerber 网络数）固定 `unknown`，不用焊盘数冒充网络数。
- 退出码：`aligned=0`，`mismatch=1`，`blocked=3`。
- 数据：blink = `fixtures/blink`（工程）+ `fixtures/blink/out`（生产包）；
  294 = `/home/user/WorkBuddy/JLC/official/rev3-4layer-out`（官方 rev3 四层板）。

## 检查口径（8 项，ID 固定）

| 检查 ID | 左（left） | 右（right） | 判定规则 |
| --- | --- | --- | --- |
| `eprj3_parse` | .eprj3 解析结果 | usable（是否含 pads/nets 计数） | 可解析 pass；模块不可用/无索引 unknown；解析异常 fail |
| `netlist_nets` | netlist 网络数 | .eprj3 nets 数 | 两侧都有才对照；无工程侧 unknown |
| `netlist_vs_gerber_nets` | netlist | gerber | 固定 unknown：RS-274X 无网络语义，Gerber 不含网络名归属 |
| `pads_truth_vs_gerber` | pad-truth 去重条数 | Gerber 铜层 flash 总数（kernel 解析） | 相等 pass，否则 fail；声明 padCount 与数组不符如实留痕 |
| `bom_vs_placement` | BOM 数据行数 | PNP 数据行数 | 两侧都有才对照；缺 BOM unknown；行口径不同（聚合 vs 逐位号）写入 reason |
| `layers_vs_files` | 工程层数 | Gerber 文件数 | 无 `%TF.FileFunction` 属性时 unknown/partial；有属性才对照 |
| `required_files` | 已齐备项数 | 必需项数（netlist / pad-truth / 铜层 Gerber / 钻孔） | 任一缺失或为空 fail |
| `sha256_stability` | 第一次目录哈希 | 第二次目录哈希 | 同目录两次复算一致 pass；重复导出稳定性需真实 CLI 复测 |

## blink 结果（`runs/2026-12-09/D03-align/blink/alignment-report.json`）

顶层状态：**blocked**；summary：pass 3 / fail 1 / unknown 4。

| 检查 | 左 | 右 | 状态 | 原因摘要 |
| --- | --- | --- | --- | --- |
| `eprj3_parse` | 4（counts 键） | usable=1 | pass | 可解析；pads=6, nets=3, components=3, sheets=1，PAD_NET 归属可用 |
| `netlist_nets` | 3 | 3 | pass | 网表网络数与工程 nets 数一致 |
| `netlist_vs_gerber_nets` | — | — | unknown | RS-274X 无网络语义，不能由焊盘数推导网络数 |
| `pads_truth_vs_gerber` | — | — | unknown | `out/` 内缺 pad-truth.json；真值在工程目录 `fixtures/blink/pad-truth.json`，未随包携带 |
| `bom_vs_placement` | — | — | unknown | 缺 bom.csv / pnp.csv，BOM 与贴装侧均缺失 |
| `layers_vs_files` | — | 9（Gerber 文件） | unknown | 0 处 `%TF.FileFunction`；层身份按文件名/G04 注释识别，不下结论 |
| `required_files` | 3 | 4 | fail | 缺失或为空：pad-truth.json |
| `sha256_stability` | 1 | 1 | pass | 同目录两次哈希一致；重复导出稳定性不在本检查覆盖范围 |

说明：blink 生产包目录不完整（真值/贴装表留在工程目录），故必需文件判缺、顶层 blocked；
已能对照的网表网络数（3 vs 3）与工程解析均通过。

## 294 结果（`runs/2026-12-09/D03-align/294/alignment-report.json`）

顶层状态：**mismatch**；summary：pass 2 / fail 2 / unknown 4。

| 检查 | 左 | 右 | 状态 | 原因摘要 |
| --- | --- | --- | --- | --- |
| `eprj3_parse` | — | — | unknown | 包内无 .eprj3 索引，工程侧结构未解析 |
| `netlist_nets` | 74 | — | unknown | 无可用工程计数对照；仅记录网表侧 74 个网络 |
| `netlist_vs_gerber_nets` | — | — | unknown | RS-274X 无网络语义 |
| `pads_truth_vs_gerber` | 8 | 2263 | **fail** | pad-truth 数组 8 条 vs Gerber 铜层 flash 2263 个，不一致；**声明 padCount=719，实际数组仅 8 条，声明与数组不符（已知导出异常，stub/截断）** |
| `bom_vs_placement` | 18 | 295 | **fail** | BOM 18 聚合行 vs PNP 295 逐位号行；BOM 数量合计 294，PNP 位号 295，组件级差 1 待核；行口径天然不可直接相等 |
| `layers_vs_files` | — | 12（Gerber 文件） | unknown | 0 处 `%TF.FileFunction`，层数对照仅作参考 |
| `required_files` | 4 | 4 | pass | 必需文件齐备且非空 |
| `sha256_stability` | 1 | 1 | pass | 同目录两次哈希一致；重复导出需真实 CLI 复测 |

### 719/8 异常留痕（如实记录，不掩盖）

- pad-truth.json 文件仅 1042 B：`padCount` 声明 **719**，`pads` 数组实际 **8** 条（USB-C 封装脚位片段）。
- 对照 Gerber：四层铜层 flash 合计 **2263**（Top 1099 / Inner1 388 / Inner2 388 / Bottom 388），
  钻孔命中 766（PTH 384 + Via 380 + NPTH 2）。
- 判定：`pads_truth_vs_gerber` = **fail**。该异常与 2026-12-07 L0/L1 记录一致：
  294 板 L0 既有标定 findings 8 条、Mode A not_equivalent；pad-truth 覆盖不可作为焊盘真值使用。
- 口径提示：通孔/贴片焊盘在多层重复 flash，Gerber flash 总数天然多于唯一焊盘数；
  即便 pad-truth 完整，两侧计数也需按坐标去重后再比，本报告先按条数对齐并写明口径。

## 边界与未覆盖

- 未接真实 `lceda-pro` CLI：`sha256_stability` 只验证同一份文件可复算，「重复导出产物是否稳定」未覆盖。
- 无 `%TF.FileFunction` 的导出包，层身份退化为文件名/G04 注释，`layers_vs_files` 不下结论。
- BOM 聚合行与 PNP 逐位号行不做强行相等判定；组件级对照（数量合计 vs 位号数）写入 reason 供人工核对。
- 单测：`tools/jlc/tests/test_alignment.py`（aligned / 缺网表 blocked / 坏真值 fail / 计数不符 fail /
  无工程 unknown / schema 自检）；全量 unittest 与 eval 5/5 均通过。
