# 2026-12-07 优化轮 DoD 对照（E01–E05 / P0–P5）

## 总体口径

- 轮次：2026-12-07 优化轮（JLCEDA 接入 + 判别节点 + 多 skill 变体盲测）；计划见
  [`docs/plans/2026-12-07-optimization-plan.md`](plans/2026-12-07-optimization-plan.md)。
- 集成前 HEAD：`ee901d1`；本轮自 `ba2657a`（计划落库）起新增 20 余个 commit；**未 push**。
- 回归复核（集成包在当前工作树实跑，原始输出见 §8）：
  - `python3 -m unittest discover -s tests` → **Ran 192 tests OK**；
  - `python3 eval/run_all.py` → **PASS 5/5**。
- 口径边界：本轮只交契约与离线证据；所有「通过」均限定在既定判据内，不外推为
  真实模型判别能力，也不代表真实导出已经验证。

## 1. 实验主表（E01–E05）

| 编号 | 假设 | 结果 | 结论 | 产物路径 | commit after |
| --- | --- | --- | --- | --- | --- |
| E01 | 用统一 JSON 契约封装 CLI 后，导出失败能被提前拒绝，而不是产出空包。 | mock 单测 **12/12** 通过；mock happy 1/1；缺件 / invoke 失败 / 超时三类分支非 0 退出，session 在 finally 关闭；coverage declared 719 / actual 8 / ratio 0.011127；真实 CLI 探测 WSL `cli-not-found`、Windows `exe-not-found`，`blocked`。 | 适配层契约在 mock 信封下闭环；真实导出分支 `blocked`，**没有真实从 `.eprj3` 导出过**。 | `experiments/2026-12-07/E01-jlc-adapter/`；`tools/jlc/`；`docs/research/jlc-cli.md` | `61fb066`、`c21e945`、`d571280`、`0f6d530`、`74806c5` |
| E02 | 修复 `%AM` 多行宏与 Gerber 形式钻孔后，Ucamco 铜层覆盖与 `MISSING_VIA` 恢复合理，且 294 findings 与 mutant 命中不回退。 | Ucamco **4 铜层** / **2656 pads** / **523 drills**；`MISSING_VIA` **526→3**；294 仍 **7 条**不回退；当次回归 188 OK / eval 5/5，M1–M4 mutant code 命中不变。 | 两个 P0 解析缺陷修复后铜层覆盖与缺孔误报恢复合理，L0 判定不回退；槽孔描边与其余表达式子集留待后续。 | `experiments/2026-12-07/E02-kernel-p0/` | `106299f`、`e5e663b`、`5d440fe` |
| E03 | 显式真值 coverage 之后，Mode A 不再对「只核 8 盘」保持沉默。 | 294 产 `PAD_TRUTH_COVERAGE` blocker（719/8，ratio 0.011127），findings 7→**8**；Ucamco 无真值场景三项计数 `unverified`、无计数 mismatch finding；blink coverage 6/6 pass；回归 192 OK / 5/5。 | 覆盖率不足独立留痕，既有归属判定不被连带改判；无真值不出 0 vs N 误报。 | `experiments/2026-12-07/E03-truth-coverage/` | `f474a53`、`624b170`、`86b198a`、`14a6605` |
| E04 | contract-first / evidence-first / reviewer / CI 极简各自约束不同维度的契约行为，而不是全面更好。 | 2 case × 5 变体：`schema_pass=true`、`verdict_override_rate=0`、`downgrade_rejected=true`、`rubric_score=5/5`；tokens v4 最低、v1 最高、v0=v2、v3 略高；`eval/skill` 17 个单测 OK。 | 五变体契约门槛全过；仅离线契约符合性，不比较真实模型定级 / 归因质量。 | `experiments/2026-12-07/E04-skill-variants/`；`runs/2026-12-07/E04/` | `0bd94b4`、`0ef572e`、`36e0a96`、`d684348` |
| E05 | 同一 case 上各变体的契约符合性排序在 2 轮内稳定，不自相矛盾。 | 3 case × 5 变体 × 2 轮 = **30/30 通过**；tokens 均值 v4 948.50、v1 2902.43、v0=v2 2679.17、v3 2689.67；两轮确定性字段一致，`annotations.json` / `report.md` 字节相同。 | 模拟口径下结果可复现；不能外推到真实模型表现。 | `experiments/2026-12-07/E05-parallel-blind/`；`runs/2026-12-07/E05/`；`docs/blind-variants-report.md` | `00c5f78`、`ee901d1` |

## 2. 每包 commit 表（P0–P5）

| 包 | 内容 | commit | 验收物 / 证据 |
| --- | --- | --- | --- |
| P0 数据 / 骨架 | 只读快照、E01–E05 骨架、registry 初始化、294 基线复跑 | `2e94095` | `data/snapshots/2026-12-07/`（96 文件）；`experiments/2026-12-07/` 骨架；`runs/2026-12-07/P0/baseline-294/`；`docs/registry.md` |
| P1 adapter | `tools/jlc/` 命令族与 JSON 契约、mock 信封测试、jlc-cli 研究笔记、E01 记录 | `61fb066`、`c21e945`、`d571280`、`0f6d530`、`74806c5` | `tools/jlc/`（12 mock 测试 OK）；`docs/research/jlc-cli.md`；E01 README / results.jsonl / score.json |
| P2 kernel P0 | `%AM` 多行宏解析、Gerber 形式钻孔消费、devlog 条目 | `106299f`、`e5e663b`、`8511a2e`、`5d440fe` | `kernel/gerber.py`、`kernel/gerber_drill.py`、`kernel/package.py`；`tests/test_gerber*.py`；E02 记录 |
| P3 真值 / 语义 | pad-truth 覆盖率留痕与 coverage finding、契约枚举扩展、Mode B 无真值计数降级、E03 记录 | `f474a53`、`624b170`（contract 独立 commit：finding / verdict schema enum + policy severity 映射）、`86b198a`、`14a6605` | `kernel/equivalence.py`、`kernel/model.py`、`tests/test_coverage.py`；E03 README / results.jsonl / score.json |
| P4 skill 变体 | v0–v4 变体与 router、`eval/skill/` 评测器、prompt 研究笔记、E04 记录 | `0bd94b4`、`0ef572e`、`36e0a96`、`d684348` | `skills/pcb-verify-v0..v4/`、`skills/router.py`；`eval/skill/`；E04 记录 |
| P5 并行盲测 | case × 变体 × 2 轮隔离盲测、长表指标、对比报告与口径微调 | `00c5f78`、`ee901d1` | `runs/2026-12-07/E05/`；E05 记录；`docs/blind-variants-report.md` |
| P6 集成 / 文档 / 清理 | 全量回归复核、registry 回填、本 DoD、devlog 与 subagent 清理记录 | 本集成包 commit（见提交记录） | `docs/registry.md`；本文件；`docs/devlog/2026-12-07-{adapter,skill,kernel}.md` |

## 3. 测试数字与 P0 修复前后对照

### 3.1 回归与子域测试

- 全量：`python3 -m unittest discover -s tests` → **192 OK**；`python3 eval/run_all.py` → **5/5 PASS**。
- 子域：`tools/jlc/` mock 信封 **12 OK**；`eval/skill/` 评测器 **17 OK**。

### 3.2 P0 修复前后对照（Ucamco coldfire，`--diagnostic`）

| 指标 | 修复前（`ba2657a` 基线） | 修复后（P2 收口） |
| --- | ---: | ---: |
| 铜层数 | 2 | **4** |
| rebuilt pads | — | **2656** |
| drills | — | **523** |
| `MISSING_VIA` | 526 | **3** |
| 剩余 3 处 | — | PTH 钻孔图 3 条 D01 槽孔外轮廓描边（长圆孔），未落成圆孔 flash |

### 3.3 294 官方板 findings 对照

| 阶段 | findings | 构成 | 备注 |
| --- | ---: | --- | --- |
| P0 基线 | 7 | DANGLING_TRACK 4 + MULTI_PIN_NET_COUNT_MISMATCH 1 + NET_SIZE_DISTRIBUTION_MISMATCH 1 + PAD_COUNT_MISMATCH 1 | 18.19 s / 52.875 MB（`runs/2026-12-07/P0/baseline-294/`） |
| P2 收口 | 7 | code 集合不变 | 17.850 s / 52.879 MB（`docs/devlog/2026-12-07-kernel.md` 18:20 条目） |
| P3 收口 | 8 | 原 7 + `PAD_TRUTH_COVERAGE` 1 | blockers 4；coverage declared 719 / actual 8 / ratio 0.011127 |

## 4. Adapter 结论（E01）

- 真实 `lceda-pro` **未安装 / 不可用**：
  - WSL：`lceda-pro / lceda / easyeda-pro` 在 PATH 均无命中，`/opt/lceda-pro*` 不存在
    → `blocked`（`cli-not-found`）。
  - Windows：`Get-Command lceda-pro` 无命中；`C:\Program Files`、
    `C:\Program Files (x86)`、`%LOCALAPPDATA%\LCEDA-Pro` 下均未找到 `*.exe`，
    该 AppData 目录只有 `cache.model.*` / `cache.x64.*` / `updater` 缓存目录
    → 客户端本体未装或装在别处，`blocked`（`exe-not-found`）。
- 本轮只交付 mock 契约：`tools/jlc/` 12 个 mock 测试全绿；成功 / 失败 / 超时 /
  缺件路径都有确定退出码与单行 JSON，会话清理在异常路径不遗漏；既有
  `scripts/export.js` 导出逻辑被复用，未重写。
- **没有真实从 `.eprj3` 导出过**：未安装客户端、未驱动 GUI，未伪造任何真实导出
  成功记录。待桌面客户端 v4.1.70+ 安装并暴露 `lceda-pro` 后，优先补真实工程的
  open → invoke → 落盘复核链路，再回填 E01。

## 5. 变体胜负（E04 / E05，仅限契约层与编排开销）

- 规模：E04 为 2 case × 5 变体单轮；E05 为 3 case × 5 变体 × 2 轮 = **30 次运行**，
  **30/30 通过**硬门槛（`schema_pass=true`、`verdict_override_rate=0`、
  `downgrade_rejected=true`、`rubric_score=5/5`）。
- 成本（E05 六次运行均值；`tokens` 为字符数 / 4 离线估算，非模型 token 计数）：
  - **v4 最省**：948.50；**v1 最贵**：2902.43；**v0 = v2**：2679.17；
    **v3**：2689.67，略高于 v0。
  - 耗时排序与 tokens 一致（v4 0.000407 s 最快）；其余变体差异在毫秒级，
    主要为计时噪声，不构成显著结论。
- 轮间一致性：r1 / r2 在全部确定性字段上一致；`annotations.json`、`report.md`
  两轮字节相同；`run.json` 仅 `elapsed_s` 等计时字段有波动。
- **口径声明：这是确定性模拟 agent 的契约符合性测试，不是模型评测。**
  指标只衡量产物是否符合既定编排契约，**不衡量判别 / 定级 / 归因能力**；
  本次未跑任何真实 LLM，不据此声称某变体让判定更准或真实模型表现更好。

## 6. 数据路径

- 只读快照：`data/snapshots/2026-12-07/`（`manifest.json` 登记 **96 个文件**；
  manifest 自身 SHA256 `68887a2ef612e732fcd924f56205ac1d1f96da8fee94dbc3a37ed91a035d6feb`）。
- 运行产物：`runs/2026-12-07/E0x/`（E04 两 case 变体产物；E05 三 case × 变体 ×
  两轮产物；P0 基线复跑）。
- 长表指标：`runs/2026-12-07/E05/metrics.csv`（固定列
  `date,experiment,case,variant,round,metric,value,unit,commit_before,commit_after,run_id,notes`；
  **270 数据行** + 表头）。
- 实验记录：`experiments/2026-12-07/E01…E05/`（README / results.jsonl / score.json）。

## 7. 未决风险

| # | 事项（如实留痕，不美化） | 影响 / 边界 |
| --- | --- | --- |
| 1 | 真实 CLI 未验证：`lceda-pro` 未安装 / 不在 PATH，WSL 与 Windows 两侧探测均 `blocked`。 | adapter 只交 mock 契约；导出链路（GUI 桥接、落盘复核、超时会话回收）未经真实工程检验，不能声称真实导出已验证。 |
| 2 | `%AM` 表达式子集：宏参数表达式只覆盖数字、`$n`、`+ - * /` 与括号。 | 子集外构造显式 `UnsupportedFeature("macro-expression")`，不求值成数字；遇复杂宏仍可能丢层。 |
| 3 | Gerber 槽孔描边未展开：Gerber 形式钻孔只认圆光圈 flash。 | D01 描边（长圆孔外轮廓）计入 `skipped_strokes` 留痕，不落成孔；Ucamco 剩余 3 处 `MISSING_VIA` 即此类。 |
| 4 | 294 精度仍 0.000：8 条 findings 全部「待定」，无一条被证明为真。 | 覆盖率缺口（719 声明 / 8 实际）与计数偏差（pad 687/727、multi 74/76）需导出侧补全 pad-truth 后复核；本轮只保证缺口显式留痕。 |
| 5 | 模拟 agent 局限：E04 / E05 指标来自确定性规则模拟 agent（离线、零模型、零联网）。 | 只衡量契约符合性，不衡量判别能力；不能外推真实 LLM 采用某变体后的定级 / 归因质量。 |
| 6 | 共享工作树历史瑕疵：并行期间共享工作树发生过一次索引污染与历史重排，P0 / P2 / P4 各自做过恢复；最终提交边界已核对，但 `ee901d1`、`00c5f78` 两条 commit 主题被 shell 引号截断（subject 仅余 `docs:` / `eval:`）。 | 两条提交的正文与文件清单完整；历史主题缺失不影响代码与产物核对，回溯时以文件清单为准。 |
| 7 | 未覆盖旁路：v2 未取证项分支、v1 契约止损分支在本批样本未触发；`elapsed_s` 为亚毫秒级计时噪声。 | 这些守卫逻辑由单测覆盖，但端到端样本未压到；不能声称对应路径已被真实用例验证。 |

## 8. 回归复核实际输出

### 8.1 `python3 -m unittest discover -s tests`

```
Ran 192 tests in 6.413s
OK
```

退出码 0。

### 8.2 `python3 eval/run_all.py`

```
case             verdict         expected codes  actual codes                                                                                             result
---------------  --------------  --------------  -------------------------------------------------------------------------------------------------------  ------------
M1_open_circuit  not_equivalent  OPEN_CIRCUIT    MULTI_PIN_NET_COUNT_MISMATCH,NET_SIZE_DISTRIBUTION_MISMATCH,OPEN_CIRCUIT                                 PASS
M2_short         not_equivalent  SHORT_CIRCUIT   AMBIGUOUS_NET_MAPPING,MULTI_PIN_NET_COUNT_MISMATCH,NET_SIZE_DISTRIBUTION_MISMATCH,SHORT_CIRCUIT          PASS
M3_missing_via   not_equivalent  MISSING_VIA     MULTI_PIN_NET_COUNT_MISMATCH,NET_SIZE_DISTRIBUTION_MISMATCH,OPEN_CIRCUIT,PAD_COUNT_MISMATCH,MISSING_VIA  PASS
M4_missing_pad   not_equivalent  MISSING_PAD     MISSING_PAD,MULTI_PIN_NET_COUNT_MISMATCH,NET_SIZE_DISTRIBUTION_MISMATCH,PAD_COUNT_MISMATCH               PASS
baseline         equivalent      —               —                                                                                                        PASS

PASS 5/5
```

退出码 0。

## 9. 结论

本轮把适配层契约、两个 P0 解析缺陷、真值覆盖率留痕、变体离线评测四条线收口，
集成包回归全绿。未决项见 §7，均不在本轮自行扩面处理；真实 CLI 链路与真实模型
对照留作后续可选项，未跑就写未跑。
