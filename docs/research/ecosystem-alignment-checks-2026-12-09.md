# 生态对齐检查记录（2026-12-09 D03-align）

- 入口：`python3 -m tools.jlc.alignment --project <工程> --export <生产包> [--out report.json]`
- 报告契约：`schemas/alignment-report.schema.json`（schema_version 1.0.0）
- 报告分三块：
  - `truth_coverage`：pad-truth 声明数 / 实际条数 / 覆盖率 / 覆盖状态（`ok`/`insufficient`/`unknown`）；
  - `alignment_checks`：可对齐 / 可判定的检查；
  - `mismatches`：仅放「双方可信、语义口径可比、确实不等」的项。
- 判定口径：真值覆盖不足是**真值不可用**，不是对齐失败，不记 fail；口径不可比的对照
  （BOM 聚合行 vs PNP 逐位号行、Gerber 多层 flash vs 唯一焊盘）一律 `unknown`，不进 mismatches。
- 顶层状态：`aligned` / `partial` / `blocked` / `blocked_by_truth` / `mismatch`；
  退出码：`aligned=0`、`partial=0`、`blocked=3`、`blocked_by_truth=3`、`mismatch=1`。
- 数据：blink = `fixtures/blink`（工程）+ `fixtures/blink/out`（生产包）；
  294 = `/home/user/WorkBuddy/JLC/official/rev3-4layer-out`（官方 rev3 四层板）。

## 检查口径（8 项，ID 固定）

| 检查 ID | 左（left） | 右（right） | 判定规则 |
| --- | --- | --- | --- |
| `eprj3_parse` | .eprj3 解析结果 | usable（是否含 pads/nets 计数） | 可解析 pass；模块不可用/无索引 unknown；解析异常 blocked |
| `netlist_nets` | netlist 网络数 | .eprj3 nets 数 | 两侧语义可比；不等 → fail 并进 mismatches；无工程侧 unknown |
| `netlist_vs_gerber_nets` | netlist | gerber | 固定 unknown：RS-274X 无网络语义，Gerber 不含网络名归属 |
| `pads_truth_vs_gerber` | pad-truth 去重条数 | Gerber 铜层 flash 总数 | 真值缺失 unknown；覆盖不足/不可解析 blocked；可用但口径不可比 unknown；不等不进 mismatches |
| `bom_vs_placement` | BOM 聚合行数 | PNP 逐位号行数 | 行口径不可比，两侧都有也只记 unknown，不进 mismatches；组件级数量写入 reason |
| `layers_vs_files` | 工程层数 | Gerber 文件数 | 无 `%TF.FileFunction` 属性时 unknown；有属性才对照 |
| `required_files` | 已齐备项数 | 必需项数（netlist / pad-truth / 铜层 Gerber / 钻孔） | 任一缺失或为空 fail |
| `sha256_stability` | 第一次目录哈希 | 第二次目录哈希 | 同目录两次复算一致 pass；重复导出稳定性需真实 CLI 复测 |

## blink 结果（`runs/2026-12-09/D03-align/blink/alignment-report.json`）

顶层状态：**blocked**；summary：pass 3 / fail 1 / unknown 4 / blocked 0；truth_coverage_ratio = null。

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

说明：blink 生产包目录不完整（真值/贴装表留在工程目录），必需文件判缺、顶层 blocked；
已能对照的网表网络数（3 vs 3）与工程解析均通过。`mismatches` 为空。

## 294 结果（`runs/2026-12-09/D03-align/294/alignment-report.json`）

顶层状态：**blocked_by_truth**；summary：pass 2 / fail 0 / unknown 5 / blocked 1。

`truth_coverage`：declared **719** / actual **8** / ratio **0.011127** / status **insufficient**。

| 检查 | 左 | 右 | 状态 | 原因摘要 |
| --- | --- | --- | --- | --- |
| `eprj3_parse` | — | — | unknown | 包内无 .eprj3 索引，工程侧结构未解析 |
| `netlist_nets` | 74 | — | unknown | 无可用工程计数对照；仅记录网表侧 74 个网络 |
| `netlist_vs_gerber_nets` | — | — | unknown | RS-274X 无网络语义 |
| `pads_truth_vs_gerber` | 8 | — | **blocked** | 真值覆盖不足 8/719=0.011127，低于下限 0.95；焊盘级对照阻断，属真值不可用，不是对齐失败 |
| `bom_vs_placement` | 18 | 295 | unknown | BOM 聚合行 18 vs PNP 逐位号行 295，行口径不可比；组件级参考：BOM 数量合计 294，PNP 位号 295，差 1 待核；不进 mismatches |
| `layers_vs_files` | — | 12（Gerber 文件） | unknown | 0 处 `%TF.FileFunction`，层数对照仅作参考 |
| `required_files` | 4 | 4 | pass | 必需文件齐备且非空 |
| `sha256_stability` | 1 | 1 | pass | 同目录两次哈希一致；重复导出需真实 CLI 复测 |

`mismatches` 为空：本板没有「双方可信且口径可比、确实不等」的项；BOM/PNP 与真值/Gerber
均因口径不可比或真值不足记入 unknown/blocked，未判 mismatch。

### 719/8 异常留痕（如实记录，不掩盖）

- pad-truth.json 文件仅 1042 B：`padCount` 声明 **719**，`pads` 数组实际 **8** 条（USB-C 封装脚位片段），
  `truth_coverage = 8/719 = 0.011127`。
- 对照 Gerber：四层铜层 flash 合计 **2263**（Top 1099 / Inner1 388 / Inner2 388 / Bottom 388），
  钻孔命中 766（PTH 384 + Via 380 + NPTH 2）。
- 判定：`pads_truth_vs_gerber` = **blocked**（非 fail）。该异常与 2026-12-07 L0/L1 记录一致：
  294 板 L0 既有标定 findings 8 条、Mode A not_equivalent；pad-truth 覆盖不可作为焊盘真值使用。
- 口径提示：通孔/贴片焊盘在多层重复 flash，Gerber flash 总数天然多于唯一焊盘数；
  即便 pad-truth 完整，两侧计数也需按坐标去重后再比。

## 边界与未覆盖

- 未接真实 `lceda-pro` CLI：`sha256_stability` 只验证同一份文件可复算，「重复导出产物是否稳定」未覆盖。
- 无 `%TF.FileFunction` 的导出包，层身份退化为文件名/G04 注释，`layers_vs_files` 不下结论。
- BOM 聚合行与 PNP 逐位号行不做强行相等判定；组件级对照（数量合计 vs 位号数）写入 reason 供人工核对。
- 单测：`tools/jlc/tests/test_alignment.py`（partial / blocked_by_truth / blocked / 坏真值 blocked /
  口径不可比不判 mismatch / 网表 mismatch 入口 / 无工程 unknown / schema 自检）；
  `discover -s tests`、`discover -s tools/jlc/tests` 与 eval 5/5 均通过。
