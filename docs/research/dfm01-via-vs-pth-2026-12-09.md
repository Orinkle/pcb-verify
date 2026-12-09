# DFM-01 孔型定性：via / 元件孔(PTH) / NPTH 口径复核（2026-12-09，D03）

- 时间：2026-12-09（Asia/Shanghai）
- 仓库：`/home/user/WorkBuddy/JLC/pcb-verify`；起点 HEAD `939e0e3`
- 范围：`design_review/checks.py` 中 `check_annular_ring` 的孔型三分类口径；`check_trace_width_space` 补同层线距。
- 产物：`runs/2026-12-09/D03-dfm01/<board>/classification.json`、`classification.md`；`runs/2026-12-09/D03-dfm/<board>/`。
- 纯标准库，未联网，未引入第三方依赖。

## 1. 背景与基线

D03 基线（`runs/2026-12-09/D03-baseline/`，profile `jlc-2026-11.json`）四块板 DFM-01 blocker：

| 板 | 基线 blocker | DFM-01 证据 |
|---|---:|---|
| blink | 0 | — |
| M1_open_circuit | 0 | — |
| rev3-4layer（294） | 380 | 孔环 0.108 mm（焊盘 0.521 − 钻孔 0.305），钻孔在两个 DRL 文件中重复，坐标去重后 380 |
| ucamco-coldfire | 80 | 孔环 0.1175 mm（0.635 − 0.400）×75；0.100 mm（0.600 − 0.400）×5 |

旧口径把所有镀覆孔都按 PTH 元件孔套用 `min_annular_ring_mm = 0.18`。本复核先定性这些孔究竟是元件孔、过孔还是 NPTH，再决定限值归属。

## 2. 判据（按可靠性排序，离线与运行期共用）

| 序号 | 信号 | 判定 | 可靠性 | 运行期可用 |
|---|---|---|---|---|
| 1 | `drill.plated == False`（`;TYPE=NON_PLATED`） | `npth` | 强 | 是 |
| 2 | 钻孔文件名含 `via`（大小写不敏感），或坐标同时出现在 via 钻孔文件 | `via` | 强（EDA 显式分文件） | 是 |
| 3 | 坐标命中装配坐标（pnp / placement）元件引脚 | `tht` | 强 | 是（坐标有效时） |
| 4 | 外层阻焊开窗居中于孔（元件引脚盘特征；过孔通常盖油不开窗） | `tht` | 中 | 是 |
| 5 | KiCad 钻孔光圈 `%TA.AperFunction,ViaDrill / ComponentDrill` | `via` / `tht` | 强（EDA 显式标注） | **否**：kernel 解析丢弃 `%TA` 块，仅离线脚本可读 |
| 6 | 以上信号均缺失 | `undetermined` | — | 是 |

口径约束：

- `npth` 对照 `min_npth_ring_mm = 0.45`；无铜盘的机械孔不构成孔环违规。
- `tht` 对照 `min_annular_ring_mm = 0.18`；`recommended_annular_ring_mm = 0.25` 仅作 advisory note，不升 blocker。
- `via`：profile 无 via 环限值字段（`min_via_ring_mm` 缺省 null），**不得套用 PTH 0.18 mm**，记 unknown。
- `undetermined`：信号不足，记 unknown，**不默认 blocker**。
- 容差沿用 `COMPARE_EPS_MM = 0.01`（blink/M1 孔环 0.178 mm 与 0.18 的临界判断不受本次口径调整影响）。

## 3. 294（rev3-4layer-out）定性

### 3.1 钻孔文件结构

| 钻孔文件 | 命中数 | 孔径 mm | 镀覆 | 说明 |
|---|---:|---:|---|---|
| `Drill_NPTH_Through.DRL` | 2 | 0.700 | NON_PLATED | 固定机械孔，无铜盘 |
| `Drill_PTH_Through.DRL` | 384 | 0.3048 ×380；1.100 ×4 | PLATED | 元件孔导出文件 |
| `Drill_PTH_Through_Via.DRL` | 380 | 0.3048 | PLATED | 过孔导出文件 |

- 380 个 0.3048 mm 孔在两个 PTH 文件中坐标完全重合（去重键 `(x, y, drill, plated)`）；专用 via 文件即为 EDA 对过孔的显式标注。
- BOM 中唯一插件元件为 `J2`（`HDR-TH_4P-P2.54`，4 脚）；其余均为 SMD。pnp.csv 坐标与 4 个 1.100 mm 孔一一对应；这 4 孔在 Top/Bottom 阻焊层均有开窗。

### 3.2 样本坐标

| 类别 | x (mm) | y (mm) | drill | pad | ring | 信号 |
|---|---:|---:|---:|---:|---:|---|
| via（基线 finding） | 54.5099 | -30.8819 | 0.3048 | 0.5207 | 0.108 | via 文件 + 坐标重合；无外层开窗 |
| via（基线 finding） | 49.0099 | -26.3319 | 0.3048 | 0.5207 | 0.108 | 同上 |
| via（基线 finding） | 24.5100 | -43.5319 | 0.3048 | 0.5207 | 0.108 | 同上 |
| tht（J2，非基线） | 93.7260 | -33.0200 | 1.1000 | 1.7000 | 0.300 | pnp 引脚匹配 + 双面开窗 |
| tht（J2，非基线） | 93.7260 | -35.5600 | 1.1000 | 1.7000 | 0.300 | 同上 |
| tht（J2，非基线） | 93.7260 | -38.1000 | 1.1000 | 1.7000 | 0.300 | 同上 |
| tht（J2，非基线） | 93.7260 | -40.6400 | 1.1000 | 1.7000 | 0.300 | 同上 |
| npth（非基线） | 45.3701 | -44.0849 | 0.7000 | — | — | NON_PLATED，无铜盘 |
| npth（非基线） | 51.1501 | -44.0849 | 0.7000 | — | — | NON_PLATED，无铜盘 |

### 3.3 计数与对账

- 基线 DFM-01 finding：**380**；已归类：**380**，对账一致。
- 基线 finding 孔型：`via 380`；裁决：`spec_mismatch 380`（旧口径误用 PTH 0.18 mm 限值；profile 无 via 环限值，运行期转 unknown，不阻断）。
- 板内其余孔：`tht 4`（ring 0.300 ≥ 0.25，pass）、`npth 2`（无铜盘，pass）。
- 板内孔总数 386 = 380 via + 4 tht + 2 npth。

## 4. Ucamco（kit-dev-coldfire-xilinx_5213）定性

### 4.1 KiCad 光圈函数标注

钻孔文件 `kit-dev-coldfire-xilinx_5213-PTH-drl.gbr` 用 `%TA.AperFunction` 逐光圈标注角色（离线脚本解析原始 Gerber 恢复）：

| 光圈 | 孔径 mm | AperFunction | 命中数 |
|---:|---:|---|---:|
| D10 | 0.400 | `ViaDrill` | 253 |
| D11 | 0.750 | `ComponentDrill` | 3 |
| D12 | 0.800 | `ComponentDrill` | 8 |
| D13 | 0.8128 | `ComponentDrill` | 16 |
| D14 | 1.000 | `ComponentDrill` | 230 |
| D15 | 1.200 | `ComponentDrill` | 2 |
| D16 | 1.500 | `ComponentDrill` | 2 |
| D17 | 1.600 | `ComponentDrill` | 3 |
| D18 | 3.200 | `ComponentDrill` | 6 |

### 4.2 基线 80 条归类

| 孔环 mm | 焊盘 mm | 钻孔 mm | 条数 | 光圈函数 | 裁决 |
|---:|---:|---:|---:|---|---|
| 0.1175 | 0.635 | 0.400 | 75 | `ViaDrill` | spec_mismatch |
| 0.1000 | 0.600 | 0.400 | 5 | `ViaDrill` | spec_mismatch |

样本（基线 finding）：

| x (mm) | y (mm) | drill | pad | ring | 光圈函数 |
|---:|---:|---:|---:|---:|---|
| 189.165 | -77.216 | 0.400 | 0.500 | 0.050（线距对照，非孔环） | ViaDrill |
| 103.443 | -86.487 | 0.400 | 0.500 | 0.050（线距对照） | ViaDrill |

> 注：上表坐标同时出现在 DFM-02 线距清单；DFM-01 孔环值以基线 review.json 为准（0.1175 / 0.100）。

- 基线 DFM-01 finding：**80**；已归类：**80**，对账一致。
- 其余 173 个 `ViaDrill` 孔环 0.100–0.3715 mm，未触发基线；其余 270 个 `ComponentDrill` 孔环 0.275–0.750 mm，全部 pass。
- 板内孔总数 523 = 253 via + 270 tht；无 NPTH。

### 4.3 运行期与离线的差异

kernel 钻孔解析不保留 `%TA.AperFunction`，运行期拿不到 KiCad 光圈角色标注；Ucamco 又无网表 / 装配坐标。因此运行期这 80 孔落 `undetermined` → unknown（不阻断），离线分类脚本依原始 Gerber 标注记为 `via` / `spec_mismatch`。两种口径都不产生 blocker；差异仅在 unknown 原因文案与离线证据强度。

## 5. 汇总结论（DFM-01）

| 板 | 基线 blocker | 真违规 | 口径误报（spec_mismatch） | 待定（undetermined） | 板内其余孔 |
|---|---:|---:|---:|---:|---|
| blink | 0 | 0 | 0 | 0 | via 2（无基线 finding） |
| M1 | 0 | 0 | 0 | 0 | via 2（无基线 finding） |
| 294 | 380 | 0 | 380（via） | 0 | tht 4、npth 2，均 pass |
| ucamco | 80 | 0 | 80（via，离线标注） | 80（运行期缺信号） | via 173、tht 270，均 pass |

- **真违规：0**；**口径误报：460**（380 + 80）；**运行期待定：80**（Ucamco，离线可归 via）。
- 改后 DFM-01 在 294 / ucamco 上 blocker 均为 0；原 460 条未静默丢弃，逐条去向见 `classification.json` / `classification.md`。
- 未为把计数降下来而放宽阈值：tht 仍套 0.18，npth 仍套 0.45；via 因 profile 缺字段而不套限值。

## 6. DFM-02 线距复核结果

线距口径：同层深色铜特征（焊盘 / 走线）两两计算外轮廓间距；**不同连通簇**才比较，同簇 / 共端点相连走线不算违规；物理重叠（间距 < 0）视为相连铜，真短路归网表短路检查，几何线距子集不据此阻断。网格分桶 + 邻近查询，避免 O(n²) 全量暴力。

| 板 | 状态 | finding 数 | 类型（焊盘-走线 / 走线-走线） | 耗时 |
|---|---|---:|---|---:|
| blink | ran | 0 | — | 0.003 s |
| M1 | ran | 0 | — | 0.002 s |
| 294 | ran | 84 | 47 / 37 | 2.634 s |
| ucamco | ran | 13 | 7 / 6 | 2.956 s |

- 负例：合成两焊盘 0.5 mm 直径、中心距 0.55 mm（间距 0.05 mm < `min_space_mm 0.09`）出 blocker；`--blocking` 退出码 2（`tests/test_design_review_dfm.py`）。
- 好板 blink / M1：0 blocker。
- 294 / ucamco 残留 finding 为几何簇代理下的邻近铜对；见剩余风险第 2 条。

## 7. 剩余风险与缺口

1. **无网表坐标时无法做精确同网判定**：ctx.netlist 只有 `ref.pin → net`，无引脚坐标；线距比较以几何连通簇作同网代理。边缘扇出 / 引脚盘走线可能被误并或误分，残留 finding 需 CAM 或网表坐标复核。
2. **簇代理误报**：294 的 47 条焊盘-走线 finding 多为 via 焊盘与邻近扇出走线；几何上未并为一簇，但可能同网。置信度 0.85，不升级为定论。
3. **铺铜（G36/G37 区域铜皮）未纳入线距布尔比较**：铺铜与相邻铜特征的间距子集本版未闭环，已在报告 note 留痕。
4. **profile 缺 via 环限值字段**：`profiles/jlc-2026-11.json` 与 `pcbway-2026-11.json` 均无 `min_via_ring_mm`；本版不自行补 profile。若后续补字段，需注明来源与 `retrieved_at`，再让 via 子集闭环。
5. **kernel 丢弃 `%TA.AperFunction`**：运行期无法读取 KiCad 光圈角色；需要在 kernel 层保留该属性才能把离线 via/tht 标注带入运行期（本次未改 kernel）。
6. **阻焊开窗例外**：via-in-pad / 开盖过孔也可能开窗，开窗信号判 tht 在该例外下偏保守；当前无此类样本复核。
7. **孔径-焊盘比未单独成判据**：小钻孔 + 小盘是 via 常见形态，但不作为单独定性依据，避免与阈值口径混淆。

## 8. 验收记录

| 项 | 命令 | 结果 |
|---|---|---|
| 单测 | `python3 -m unittest discover -s tests` | `Ran 247 tests` / `OK`（基线 207 + 并行包 30 + 本次新增 9） |
| 端到端回归 | `python3 eval/run_all.py` | `PASS 5/5` |
| 复跑产物 | `runs/2026-12-09/D03-dfm/<board>/` | blink / M1 0 blocker；294 blocker 84（均 DFM-02）；ucamco blocker 13（均 DFM-02） |
| 分类产物 | `runs/2026-12-09/D03-dfm01/<board>/` | 380/380、80/80 对账一致 |

### 8.1 本次改动文件

- `design_review/checks.py`：DFM-01 三分类 + 限值归属；DFM-02 同层线距（连通簇代理 + 网格邻近）。
- `tests/test_design_review_dfm.py`：新增 9 条单测（via/undetermined 不阻断、npth 阻断、tht 推荐值 note、线距负例阻断与退出码、同簇不报、null 限值 unknown）。
- `tests/test_design_review_rules.py`：仅调整 `TestDfm01AnnularRing` 两条旧夹具——补元件引脚阻焊开窗，使合成孔可可靠判为 tht 以匹配新口径；未删除用例，未改阈值。

### 8.2 未触碰的文件（按并行纪律）

`design_review/engine.py`、`design_review/rules.json`、`profiles/`、`kernel/`、`fixtures/`、`eval/`、`runs/2026-12-07/`；未 `git reset` / `amend` / `checkout` 他人文件；未 push。

> **历史计数注（2026-12-09 11:40 追加）**：本文测试计数为撰写当时的快照；2026-12-09 11:30 复跑为 `discover -s tests` 256 OK、`tools/jlc/tests` 26 OK、`eval/run_all.py` 5/5。本条只标注时点，不改正文结论。
