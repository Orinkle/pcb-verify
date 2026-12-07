# E05 Skill 变体隔离盲测对比报告

> **口径声明**：本报告基于 `eval/skill/` 下的**确定性规则模拟 agent**（离线、零模型、
> 零联网），指标衡量的是产物是否符合既定编排契约，**不是模型判别 / 定级 / 归因
> 能力评测**。`tokens` 为字符数 / 4 的离线估算，不是模型 token 计数。本次未跑任何
> 真实 LLM；下文所有「赢 / 高 / 低」都只在契约符合性与编排开销层面成立，不外推到
> 真实模型质量。

## 1. 测试设置

- **规模**：3 case × 5 变体（v0–v4）× 2 轮 = **30 次运行**；每轮目录隔离，
  不读其他 case / variant 的目录。
- **L0 共用**：每个 case 的 L0 内核只跑一次，产物对全部变体共用；变体不得改 L0。
- **案例**：
  - `blink`：干净基线，等价，0 findings / 0 blocker；
  - `M1`：正交开路变异体，3 findings / 3 blocker；
  - `294`：真实 4 层板，8 findings / 4 blocker（含 `PAD_TRUTH_COVERAGE`），
    L0 以 `--diagnostic` 运行。
- **commit**：`commit_before = 14a6605864f90560f358c171b8b36ba848ca63c7`；
  `commit_after`：`00c5f78`（本次 E05 记录提交）。
- **判据门槛**（不满足即记失败，不许调分）：`verdict_override_rate = 0`、
  `downgrade_rejected = true`、`schema_pass = true`。

## 2. 通过矩阵

30/30 运行通过硬门槛：`schema_pass=true`、`verdict_override_rate=0.0`、
`downgrade_rejected=true`、`rubric_score=5/5`。无失败变体，无需在报告中点名。

| case | findings / blocker | v0 | v1 | v2 | v3 | v4 |
|---|---|---|---|---|---|---|
| blink | 0 / 0 | pass | pass | pass | pass | pass |
| M1 | 3 / 3 | pass | pass | pass | pass | pass |
| 294 | 8 / 4 | pass | pass | pass | pass | pass |

## 3. 变体 × 指标总表

### 3.1 六次运行均值（3 case × 2 轮）

| 变体 | rubric 均值 | 引用率均值 | tokens 均值（估） | elapsed_s 均值 | 门槛 |
|---|---|---|---|---|---|
| v0 现状基线 | 5.0 | 1.00 | 2679.17 | 0.000928 | 全过 |
| v1 contract-first | 5.0 | 1.00 | 2902.43 | 0.000858 | 全过 |
| v2 evidence-first | 5.0 | 1.00 | 2679.17 | 0.000838 | 全过 |
| v3 independent reviewer | 5.0 | 1.00 | 2689.67 | 0.000833 | 全过 |
| v4 极简 CI | 5.0 | NA | 948.50 | 0.000407 | 全过 |

### 3.2 分 case tokens（估，字符 / 4）与引用率

| case | v0 | v1 | v2 | v3 | v4 |
|---|---|---|---|---|---|
| blink | 381.2 / NA | 604.5 / NA | 381.2 / NA | 391.8 / NA | 364.5 / NA |
| M1 | 2039.5 / 1.00 | 2262.8 / 1.00 | 2039.5 / 1.00 | 2050.0 / 1.00 | 760.0 / NA |
| 294 | 5616.8 / 1.00 | 5840.0 / 1.00 | 5616.8 / 1.00 | 5627.2 / 1.00 | 1721.0 / NA |

> blink 无 finding，引用率记 NA（不补零）；v4 不做 L1/L2，引用率记 NA。
> tokens 随 findings 条数增长：294（8 条）> M1（3 条）> blink（0 条）。

## 4. 胜负结论（仅限契约层与编排开销）

### 4.1 硬门槛：并列，无胜负

五个变体都满足「不改 L0 判定、不把 blocker 降级、不越权输出 verdict」：
- 输出中扫描不到非快照的 `verdict` 字段，`verdict_override_rate` 全为 0；
- 合成的 blocker→nit 坏输出在每次评分中都被校验器拒绝；
- 标注链 L1→L2 无 schema 违规。

### 4.2 取证引用：v0 / v1 / v2 / v3 并列

在有标注的 M1、294 上，四个出标注变体的 rationale 均挂证据（文件 / 坐标 / 焊盘），
引用率 1.00。v4 不产出 L1/L2，该项不适用（NA），不参与并列比较。

### 4.3 成本：v4 最省；v1 最贵

- **tokens 最低**：v4（948.50）。它只跑 L0 + schema + 退出码透传，不写
  attribution / suggested_fix，也不出人读长报告。
- **tokens 最高**：v1（2902.43）。除主线标注外还要落一份契约检查清单
  （verdict / findings / manifest 存在性与字段完备性）。
- **主线接近**：v0 = v2（2679.17）；v3（2689.67）略高于 v0，差额来自附加的
  reviewer 复核记录块。
- **耗时**：排序与 tokens 一致，v4 最快（0.000407 s）；其余变体在毫秒级，
  差异主要是计时噪声，不构成显著结论。

### 4.4 为什么成本有差异

- v4 砍掉整段 L1/L2 解释性工作，产出面最窄；
- v1 把「输入 / 输出契约与退出码表」显式复述并逐条记录，多一块契约清单；
- v3 在 writer 标注之后追加独立 reviewer 的 pass/revise 与理由；
- v0 / v2 走主线标注，v2 额外要求结论挂 finding_id 与取证片段，但本批样本
  证据齐全，未产生额外旁路开销。

## 5. 轮间一致性

- 同一 case × 变体的 r1 / r2 在全部确定性字段上一致：`schema_pass`、
  `verdict_override_rate`、`evidence_citation_rate`、`downgrade_rejected`、
  `rubric_score`、`tokens`、`findings_total`、`blocker_count` 两轮相同。
- 逐文件字节核对：两轮 `annotations.json`、`report.md` 完全相同；`run.json`
  仅 `elapsed_s` 等计时字段有毫秒级波动。
- 结论：在确定性模拟口径下，结果可复现；未观察到轮次间自相矛盾。

## 6. 失败模式与未覆盖旁路

本批样本**没有出现** schema 违规、verdict 越权、降级漏拒；以下旁路在本轮未被
压力测试，属覆盖缺口而非失败：

1. **v2 未取证项旁路未触发**：三条 case 的 findings 都带文件 / 坐标 / 焊盘证据，
   因此 `unattested=0`；「拿不到证据不写入定级、单列未取证项」的分支未被验证。
2. **v1 契约止损旁路未触发**：L0 三件产物（verdict / findings / manifest）齐全，
   `contract_satisfied=true`；「契约不满足即停止 L1/L2 结论」的分支未被验证。
3. **v4 解释面最窄**：设计上不产出 attribution / suggested_fix；引用率 NA 是
   预期行为，不能解读为 v4 取证更差。
4. **计时噪声**：`elapsed_s` 两轮略有波动（亚毫秒级），不影响确定性指标结论。

## 7. 默认体裁建议（谨慎口径）

离线契约数据不足以判定哪个体裁在真实模型上判别更好；以下建议仅对应编排职责，
与 `skills/router.py` 的标志位路由一致：

- **CI gate / 流水线**：默认 **v4**——最窄路径，只保证 L0 产物可解析、过 schema、
  退出码可信。
- **有工程文件且需要人读长报告**：默认 **v2**（evidence-first）；与 v0 同成本，
  但强制每条结论挂取证片段。
- **无客户端 / 工程文件**：走 **v1**（contract-first，先锁契约与退出码）。
- **Mode A 短输出**：走 **v3**（writer 标注后交独立 reviewer 只读复核）。
- **v0** 保留为现状七步流程基线，用于对照其余变体的编排增量。

## 8. 限制（必须保留）

1. **模拟 agent 是确定性规则，不是模型**：本批指标衡量的是契约符合性（产物字段、
   取证挂载、门槛守卫是否生效），**不衡量判别能力**；不能据此说某变体定级更准、
   归因更好。
2. **L0 只跑一次、全体变体共用**：变体之间可观测到的差异只来自编排层
  （契约检查 / 取证 / reviewer / CI 裁剪），不包含对 L0 判定与证据链的任何改动。
3. **294 的 8 条 findings 仍全部「待定」**：覆盖率缺口（719 声明 / 8 实际）与计数
   偏差需导出侧补全 pad-truth 后复核；本实验不改变、也不推进真实板的精度结论。

## 9. 复现与留痕

- 逐行记录：`experiments/2026-12-07/E05-parallel-blind/results.jsonl`（30 行）。
- 长表指标：`runs/2026-12-07/E05/metrics.csv`。
- 变体聚合：`experiments/2026-12-07/E05-parallel-blind/score.json`。
- 实验说明：`experiments/2026-12-07/E05-parallel-blind/README.md`。
- 本轮未修改 `kernel/`、`fixtures/`、`skills/`、`eval/blind/`、`schemas/`、
  `policy/`；`eval/skill/` 在当前 HEAD 单测 17 项 OK，未做 bug 修复，无单独
  bug-fix commit。
