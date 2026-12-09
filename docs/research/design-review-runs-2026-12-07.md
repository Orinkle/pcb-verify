# L1 设计评估引擎：规则单测 + 真实板冒烟记录（2026-12-07 D02-smoke）

- 引擎基线 commit：`e59ea2a`（工作区 HEAD `b561137`）；本记录对应引擎代码未作改动。
- profile：`profiles/jlc-2026-11.json`（JLC 2026-11），其中 6 个能力字段为 `null`：
  `min_drill_mm`、`max_drill_mm`、`min_solder_mask_bridge_mm`、`impedance_control`、
  `via_in_pad_supported`、`castellated_holes`。null 表示未核实，不按 0 处理。
- 本次交付只包含：新增单测 `tests/test_design_review_rules.py`、冒烟产物
  `runs/2026-12-07/D02-smoke/`、本报告。未改 `kernel/`、`fixtures/`、`eval/`、
  `design_review/rules.json`、profile；未 push。
- 退出码口径：默认 advisory 模式退 0；`--blocking` 且命中 `blocking_allowed=true`
  的 blocker 才退 2。本次四块板均以默认 advisory 模式跑通。

## 1. 单测（tests/test_design_review_rules.py）

纯标准库 + 仓库内核，无网络、无第三方包。用临时目录合成最小 Gerber / Excellon /
网表 / 坐标文件驱动 `design_review.engine.run_review`；共 **15** 个用例。

| 规则 | 用例 | 断言要点 |
| --- | --- | --- |
| DFM-01 | `test_negative_small_ring_is_blocker` | 焊盘 0.8 / 孔 0.6 → 孔环 0.10 mm < 0.18 mm，出 blocker，evidence.value≈0.10 |
| DFM-01 | `test_positive_wide_ring_no_finding` | 焊盘 2.0 / 孔 0.6 → 孔环 0.70 mm，无 finding，规则计 ran |
| DFM-02 | `test_negative_narrow_trace_is_blocker` | 线宽 0.05 mm < 0.09 mm，出 blocker |
| DFM-02 | `test_positive_normal_width_no_finding` | 线宽 0.30 mm，无 finding |
| DFM-02 | `test_blocking_exit_code_two_and_advisory_exit_zero` | 默认 advisory 退 0（blocker 仅计数）；`--blocking` 退 2 |
| DFM-03 | `test_negative_pad_close_to_edge` | 焊盘距板边 0.05 mm < 0.20 mm，出 blocker |
| DFM-03 | `test_positive_pad_centered_no_finding` | 居中焊盘，无 finding |
| DFM-04 | `test_negative_narrow_slot` | 槽宽 0.30 mm < 0.50 mm，出 finding（important） |
| DFM-04 | `test_positive_wide_slot_no_finding` | 槽宽 1.50 mm，无 finding |
| DFM-06 | `test_negative_via_in_pad_without_opening` | 孔落入方形贴片盘且阻焊无开窗，出 finding |
| DFM-06 | `test_positive_opening_present_no_finding` | 阻焊层有对应开窗，无 finding |
| CLK-01 | `test_runs_when_netlist_and_placement_present` | 网表 + 坐标齐备时门控通过、计 ran，本版不出 finding（仅留未闭环 note） |
| CLK-01 | `test_unknown_without_netlist` | 缺网表 → unknown，missing 含 `netlist` |
| 全部 14 条 | `test_all_rules_unknown_with_missing_list` | 空包：14 条全部 unknown，每条 `missing` 非空；counts.unknown=14 |
| 全部 14 条 | `test_statuses_match_input_gating` | 齐备输入的合成包：ran / unknown / finding 去向符合输入门控；DFM-05 因 profile 限值 null 记内部 unknown；缺 BOM/叠层规则 missing 留痕 |

> 说明：DFM-02 本版只测线宽，线距子集记 partial note（共端点走线可能被误判为 0
> 间距，已主动放弃）；PWR/CLK/PROT/THM/TEST 多数 handler 为占位，缺
> BOM/叠层/placement 时进 unknown。测试断言的是 unknown 语义，没有逼 finding。

## 2. 冒烟板总览

产物目录：`runs/2026-12-07/D02-smoke/<board>/`，每板含 `review.json`、
`review.md`、`command.txt`、`exit_code.txt`、`stdout.log`。

| 板 | package | truth 网表 | placement | 退出码 | blocker | important | advisory | unknown | requires_simulation | ran |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| blink | `fixtures/blink/out` | `fixtures/blink/out/netlist.net` | 包内 FlyingProbeTesting.json 自动发现 | 0 | 0 | 0 | 0 | 7 | 0 | 7 |
| M1_open_circuit | `fixtures/mutants/M1_open_circuit` | 同目录 `netlist.net` | 包内 FlyingProbeTesting.json 自动发现 | 0 | 0 | 0 | 0 | 7 | 0 | 7 |
| rev3-4layer | `/home/user/WorkBuddy/JLC/official/rev3-4layer-out` | 同目录 `netlist.net` | `gerber/FlyingProbeTesting.json` 自动发现 | 0 | 380 | 0 | 0 | 7 | 0 | 7 |
| ucamco-coldfire | `/home/user/WorkBuddy/JLC/datasets/ucamco-coldfire/extracted` | 无（未传 `--truth`） | 无（pnp 为 Gerber 格式，未接入） | 0 | 80 | 0 | 0 | 10 | 0 | 4 |

包解析规模：blink 2 铜层 / 4 钻孔 / 0 槽；M1 2 层 / 4 钻孔 / 0 槽；
rev3-4layer 4 层 / 766 钻孔命中 / 4 槽；ucamco 4 层 / 523 钻孔命中 / 0 槽。

## 3. 14 条规则 ran / unknown / finding 矩阵

| 规则 | blink | M1_open_circuit | rev3-4layer | ucamco-coldfire |
| --- | --- | --- | --- | --- |
| DFM-01 孔环 | ran(clean) | ran(clean) | finding×380（blocker） | finding×80（blocker） |
| DFM-02 线宽/线距 | ran(clean) | ran(clean) | ran(clean) | ran(clean) |
| DFM-03 铜到边 | ran(clean) | ran(clean) | ran(clean) | unknown（缺 outline） |
| DFM-04 槽孔 | ran(clean) | ran(clean) | ran(clean) | ran(clean) |
| DFM-05 阻焊桥 | unknown（profile null） | unknown（profile null） | unknown（profile null） | unknown（profile null） |
| DFM-06 via-in-pad | ran(clean) | ran(clean) | ran(clean) | ran(clean) |
| PWR-01 LDO 电容距离 | unknown（缺 bom） | unknown（缺 bom） | unknown（缺 bom） | unknown（缺 netlist/placement/bom） |
| PWR-02 LDO 散热 | unknown（缺 bom/stackup） | unknown（缺 bom/stackup） | unknown（缺 bom/stackup） | unknown（缺 placement/bom/stackup） |
| PWR-03 去耦 | unknown（缺 bom） | unknown（缺 bom） | unknown（缺 bom） | unknown（缺 netlist/placement/bom） |
| CLK-01 晶振距离 | ran(clean) | ran(clean) | ran(clean) | unknown（缺 netlist/placement） |
| CLK-02 晶振包地 | ran(clean) | ran(clean) | ran(clean) | unknown（缺 placement） |
| PROT-01 ESD/TVS | unknown（缺 bom） | unknown（缺 bom） | unknown（缺 bom） | unknown（缺 netlist/placement/bom） |
| THM-01 功率散热 | unknown（缺 bom/stackup） | unknown（缺 bom/stackup） | unknown（缺 bom/stackup） | unknown（缺 placement/bom/stackup） |
| TEST-01 可测性 | unknown（缺 bom） | unknown（缺 bom） | unknown（缺 bom） | unknown（缺 placement/bom） |

`ran(clean)` = 门控通过、handler 执行、未出 finding；`unknown` 含义见
`review.json` 的 `skipped[].reason` 与 `missing`。

## 4. 逐板记录

### 4.1 blink（已知好板基线）

- 命令（见 `blink/command.txt`）：

```bash
python3 -m design_review --package fixtures/blink/out \
  --truth fixtures/blink/out/netlist.net \
  --profile profiles/jlc-2026-11.json \
  --out runs/2026-12-07/D02-smoke/blink
```

- 退出码：0；counts：blocker 0 / important 0 / advisory 0 / unknown 7 /
  requires_simulation 0；coverage ran 7、unknown 7、skipped 0。
- 结论：好板 **0 个 false blocker**，符合验收口径。7 条 unknown 全部为缺
  BOM/叠层输入或 profile 限值 null，属预期门控。

### 4.2 M1_open_circuit（开路变异体）

- 命令：

```bash
python3 -m design_review --package fixtures/mutants/M1_open_circuit \
  --truth fixtures/mutants/M1_open_circuit/netlist.net \
  --profile profiles/jlc-2026-11.json \
  --out runs/2026-12-07/D02-smoke/M1_open_circuit
```

- 退出码：0；findings=0、blocker=0、unknown=7。
- 说明：开路属 L0 内核网表等价域（由 `kernel.cli` / `eval` 按 code 判定），
  L1 制造规则不重复报等价问题；本板 L1 无 finding 与基线一致，不代表缺陷被
  漏判——缺陷结论以 L0 为准。

### 4.3 rev3-4layer（官方 294 器件四层板）

- 命令：

```bash
python3 -m design_review \
  --package /home/user/WorkBuddy/JLC/official/rev3-4layer-out \
  --truth /home/user/WorkBuddy/JLC/official/rev3-4layer-out/netlist.net \
  --profile profiles/jlc-2026-11.json \
  --out runs/2026-12-07/D02-smoke/rev3-4layer
```

- 退出码：0（advisory）；counts：blocker 380 / important 0 / advisory 0 /
  unknown 7；coverage ran 7、unknown 7。
- 380 条 blocker **全部是 DFM-01（孔环）**，证据分布单一：
  - 孔环 0.108 mm（焊盘 0.521 mm − 钻孔 0.305 mm）×380，限值 ≥0.18 mm；
  - 766 条钻孔命中中：760 条 0.305 mm PTH（来自 `Drill_PTH_Through.DRL` 与
    `Drill_PTH_Through_Via.DRL` 两个文件，坐标重复，引擎按坐标去重后 380 个
    唯一孔）、4 条 1.10 mm 元件孔（配 1.70 mm 焊盘，孔环达标，clean）、
    2 条 0.70 mm NPTH 机械孔（无邻近铜盘，未形成 finding）；4 条槽孔 DFM-04
    达标。
- 与 L0 的关系：该板 L0 既有标定为 findings 8 条、precision 0.000、
  Mode A not_equivalent exit 0；**L1 与 L0 不混算**，本表 380 条是 L1 制造规则
  口径，不回写 L0 等价 verdict。

### 4.4 ucamco-coldfire（Ucamco 示例板，无网表）

- 命令（未传 `--truth`）：

```bash
python3 -m design_review \
  --package /home/user/WorkBuddy/JLC/datasets/ucamco-coldfire/extracted \
  --profile profiles/jlc-2026-11.json \
  --out runs/2026-12-07/D02-smoke/ucamco-coldfire
```

- 退出码：0；未崩溃；counts：blocker 80 / unknown 10；coverage ran 4、unknown 10。
- 80 条 blocker 全部 DFM-01：孔环 0.117 mm（焊盘 0.635 − 钻孔 0.400）×75、
  孔环 0.100 mm（焊盘 0.600 − 钻孔 0.400）×5。
- 无网表：PWR-01/03、CLK-01、PROT-01 等网表相关规则进 unknown；无可用
  placement：placement 相关规则进 unknown；`Edge_Cuts.gbr` 未被识别为轮廓层，
  DFM-03 进 unknown。这些都是输入缺失留痕，不是判定 pass。

## 5. False positive 与待复核项分析

### 5.1 已确认无误阻塞

- blink 好板：0 blocker / 0 important / 0 advisory，无 false blocker。
- M1 变异体 L1 无制造类 finding；开路缺陷归属 L0，不由 L1 重复计数。

### 5.2 rev3-4layer 的 380 条 DFM-01（待人工/CAM 复核，未定性为误报）

测量口径：孔环 =（最近铜盘外径 − 钻孔直径）/2，对照 JLC 2026-11 PTH 下限
0.18 mm。以下因素使这批 finding 不能直接当作真实报废依据：

1. **盘型未区分**：handler 把任意最近铜盘光圈都当作孔环盘，未区分 via 盘、
   SMD 盘与内层热散热盘；内层热 relief 的辐条结构未展开测量，光圈外径可能
   大于实际连续铜环。
2. **匹配不分层、不校网络**：孔与盘按 1.0 mm 内全局最近匹配，未校验同层 /
   同网络（本次样本匹配距离 0.0 mm，注册对齐，未发现错配，但机制上无防护）。
3. **profile 口径**：限值是 JLC 2026-11 公布值；该板若按其他厂或旧版工艺
   生产，孔环偏小不等于必然无法制造。
4. **缺 BOM / 器件角色**：无法区分信号过孔、元件引脚孔与固定孔，NPTH 与
   PTH 分类仅依赖钻孔文件注释。

### 5.3 ucamco-coldfire 的 80 条 DFM-01（同上保留意见）

- 该板为老旧 ColdFire 开发板示例文件，无网表、无可用坐标，器件角色无法识别；
- 同样存在 5.2 第 1、2、3 条口径保留；0.635 mm / 0.400 mm 与 0.600 mm /
  0.400 mm 两组孔环均低于 0.18 mm 限值，但是否为真实违规需结合原设计工艺
  复核。

### 5.4 已知设计边界（不是 bug，测试按 unknown 语义断言）

- DFM-02：本版只测线宽；线距（clearance）需铜外形布尔间距，记 partial note，
  共端点相连走线不判 0 间距。
- DFM-04：槽孔镀覆属性未回填，按已公布限值中较严者保守比较。
- DFM-05：profile `min_solder_mask_bridge_mm` 为 null，handler 记 unknown；
  开窗外形布尔未实现。
- PWR-01/02/03、CLK-02、PROT-01、THM-01、TEST-01：handler 为占位，缺
  BOM / 叠层 / 器件角色识别能力，门控通过后也只留未闭环 note。

## 6. 引擎观察到的边界 / 待修项（只记录，未改引擎逻辑）

| # | 位置 | 现象 | 复现 | 建议 |
| --- | --- | --- | --- | --- |
| 1 | `design_review/engine.py:348`（`has_drill`） | 输入门控 `has_drill` 只统计圆洞命中（`package.drills`）；包内只有 G85 槽孔、无圆洞时，DFM-04 的 `drill` 必需输入判缺失，规则被门控为 unknown，尽管 `package.slots` 非空 | 合成包：仅 `Drill_*.DRL` 内一条 `G85` 槽、无圆洞命中 → DFM-04 skipped，missing=`['drill']` | 增加独立 `has_slot` 门控键，或让 DFM-04 的 `drill` 输入判定为 圆洞 ∨ 槽孔 |
| 2 | `design_review/engine.py:330-331`（轮廓扫描谓词） | 轮廓层识别只匹配文件名含 `outline` 或后缀 `.gko`；Ucamco 风格 `*-Edge_Cuts.gbr` 不被识别，DFM-03 缺 outline 进 unknown | ucamco-coldfire 包：`...-Edge_Cuts.gbr` 存在但 DFM-03 unknown missing=`['outline']` | 谓词补充 `edge_cuts`、`edgecut`、`.gml` / `.gm1` 等轮廓命名；必要时读 `%TF.FileFunction,Outline` |
| 3 | `design_review/engine.py:153-166`（`load_placement`） | 坐标只认显式 CSV/JSON 或包内 `FlyingProbeTesting.json`；Gerber 格式贴片坐标（`pnp_top.gbr` / `pnp_bottom.gbr`）未接入，CLK/PWR/PROT/THM/TEST 相关规则全部缺 placement | ucamco-coldfire 包内 `pnp_top.gbr`、`pnp_bottom.gbr` 存在，但 placement 类规则 unknown | 增加 Gerber 格式 PnP 解析，或在报告 notes 中显式标注已发现但未接入的坐标文件 |
| 4 | `design_review/checks.py:103-116`（`_nearest_copper_pad`） | 孔-盘匹配为 1.0 mm 内全局最近，不分层、不校网络；邻近 SMD 盘可能被配给过孔 | 构造同层 1.0 mm 内并存 SMD 盘与过孔盘的合成包可观察错配 | 优先同层匹配、收紧吸附容差，并在 evidence 记录匹配盘来源与距离 |
| 5 | `design_review/checks.py` DFM-01 分支 | NPTH 机械孔无邻近铜盘时静默跳过：既无 finding 也无 note/unknown 留痕 | rev3-4layer 的 2 条 NPTH 0.70 mm 孔在报告中无任何留痕 | 无盘命中时分规则记 note（机械孔无铜盘，未审计 NPTH 孔环） |

## 7. 回归实测

环境说明：WSL Ubuntu，`python3`；环境内**未安装 pytest**
（`No module named pytest`），仓库既有测试为标准库 `unittest`，回归命令用
`python3 -m unittest discover -s tests`。

### 7.1 单元测试

- 新增测试前基线：`Ran 192 tests in 6.857s` —— `OK`。
- 本次最终结果（原 192 项 + 新增 15 项）：

```text
$ python3 -m unittest discover -s tests
Ran 207 tests in 6.508s
OK
```

原 192 项全部通过；新增 15 项见第 1 节。

### 7.2 eval 用例矩阵

```text
$ python3 eval/run_all.py
case             verdict         expected codes  actual codes                                                                                             result
---------------  --------------  --------------  -------------------------------------------------------------------------------------------------------  ------------
M1_open_circuit  not_equivalent  OPEN_CIRCUIT    MULTI_PIN_NET_COUNT_MISMATCH,NET_SIZE_DISTRIBUTION_MISMATCH,OPEN_CIRCUIT                                 PASS
M2_short         not_equivalent  SHORT_CIRCUIT   AMBIGUOUS_NET_MAPPING,MULTI_PIN_NET_COUNT_MISMATCH,NET_SIZE_DISTRIBUTION_MISMATCH,SHORT_CIRCUIT          PASS
M3_missing_via   not_equivalent  MISSING_VIA     MULTI_PIN_NET_COUNT_MISMATCH,NET_SIZE_DISTRIBUTION_MISMATCH,OPEN_CIRCUIT,PAD_COUNT_MISMATCH,MISSING_VIA  PASS
M4_missing_pad   not_equivalent  MISSING_PAD     MISSING_PAD,MULTI_PIN_NET_COUNT_MISMATCH,NET_SIZE_DISTRIBUTION_MISMATCH,PAD_COUNT_MISMATCH               PASS
baseline         equivalent      —               —                                                                                                        PASS

PASS 5/5
```

## 8. 复现步骤

```bash
cd /home/user/WorkBuddy/JLC/pcb-verify

# 单测
python3 -m unittest discover -s tests

# eval 回归
python3 eval/run_all.py

# 四块板冒烟（命令逐字记录在各板 command.txt）
python3 -m design_review --package fixtures/blink/out \
  --truth fixtures/blink/out/netlist.net \
  --profile profiles/jlc-2026-11.json \
  --out runs/2026-12-07/D02-smoke/blink

python3 -m design_review --package fixtures/mutants/M1_open_circuit \
  --truth fixtures/mutants/M1_open_circuit/netlist.net \
  --profile profiles/jlc-2026-11.json \
  --out runs/2026-12-07/D02-smoke/M1_open_circuit

python3 -m design_review \
  --package /home/user/WorkBuddy/JLC/official/rev3-4layer-out \
  --truth /home/user/WorkBuddy/JLC/official/rev3-4layer-out/netlist.net \
  --profile profiles/jlc-2026-11.json \
  --out runs/2026-12-07/D02-smoke/rev3-4layer

python3 -m design_review \
  --package /home/user/WorkBuddy/JLC/datasets/ucamco-coldfire/extracted \
  --profile profiles/jlc-2026-11.json \
  --out runs/2026-12-07/D02-smoke/ucamco-coldfire
```

> **历史计数注（2026-12-09 11:40 追加）**：文中 207 / 380 / 80 等为 2026-12-07 跑板快照；当前总测试 256（`discover -s tests`）、`tools/jlc` 26、eval 5/5。
