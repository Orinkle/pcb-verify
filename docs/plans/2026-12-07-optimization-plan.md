# 12-07 优化轮计划：JLCEDA 接入 + 判别节点 + 多 skill 变体盲测

> 状态：待开工（本文落库后按 P0→P1/P2/P4→P3→P5→P6 推进）。
> 上游：`docs/v1-plan.md`（架构与 DoD）、`docs/kernel-model.md`（接口冻结）、
> `docs/blind-test.md`（盲测协议）、`docs/2026-12-07-dod.md`（测量尺轮结论）、
> `SKILL.md`、`scripts/export-production.sh`、`scripts/export.js`（均已读）。
> 一句话目标：**把"测量尺"接到真实 `.eprj3` 工程上，并把两个 P0 解析缺陷修掉；
> 用可复现的离线实验回答 skill 变体有没有用，而不是靠感觉。**

## 1. 现状与判断

- v1 已能跑：180 tests、`eval/run_all.py` 5/5、294 板 7 条 findings、Mode B 端到端。
- 两个 P0 未修（12-07 盲测复现）：
  1. `%AM` 多行宏：`kernel/gerber.py` 的 `_RE_AM` 用 `(.*)` 且无 `re.S`，`RoundRect` 多行 body 解析失败 → 整张铜层丢失（Ucamco L04/L12）。
  2. Gerber 形式钻孔：`%TF.FileFunction,Plated/NonPlated` 的 `.gbr` 不被消费，只认 `Drill_*.DRL` → 526 条 `MISSING_VIA` 系统性误报。
- 真值覆盖无声：294 的 `pad-truth.json` 声明 `padCount=719`，`pads` 实际 8 条，仍按 Mode A 全板口径跑。
- 适配层仍是 shell 脚本 + JS，只有一条 happy path；没有稳定 JSON 契约、没有 mock、没有会话清理测试。

**结论：先修 P0 与覆盖率，再把 adapter 做成可测模块；skill 变体必须落在"不改 L0 真值"的边界内，用离线实验比较。**

## 2. 硬约束（违反即回退）

1. **L0 是唯一真值**：skill / prompt 变体只能改编排、取证、归因；不得改 `verdict` / `code` / `evidence`，不得把 blocker 降级。
2. 适配层优先走 CLI 导出；`.eprj3` 只做只读 inspect，绝不并发写；不把 `.eprj3` 当 kernel 输入。
3. 纯标准库 + `subprocess`；不新增运行时依赖；不默认起 MCP server；超时、会话清理、空包拒绝必须显式。
4. 原始测试数据只追加不覆盖；所有新产物写 `runs/2026-12-07/E0x/`，不写进 `fixtures/`。
5. 只本地 commit，不 push；契约/策略变更单独 commit 并写理由。
6. 结论分级：**"稳定复现" ≠ "判得对"**；294 的 7 条仍只能叫"待定"。

## 3. 实验设计（编号固定）

| 编号 | 假设 | 自变量 | 因变量（判据） |
|---|---|---|---|
| E01 JLC 适配 | 用统一 JSON 契约封装 CLI 后，导出失败能被提前拒绝而不是产出空包 | 真实 CLI / mock 信封 / 错误注入 | 导出成功率、必需文件完整性、耗时、会话残留数、空包拒绝率 |
| E02 kernel P0 | 修 `%AM` 与 Gerber 钻孔后，Ucamco 的铜层覆盖与 `MISSING_VIA` 恢复合理 | 修复前/后 | 铜层数（期望 4）、pads、`MISSING_VIA` 数、294 findings 不回退、mutant 命中不回退 |
| E03 真值覆盖 | 显式 coverage 后，Mode A 不再对"只核 8 盘"沉默 | 有/无 coverage 逻辑 | coverage finding 是否产出、checks 状态、294 判定变化 |
| E04 变体 | contract-first / evidence-first / reviewer / CI 各自改善不同指标，而不是全面更好 | V0–V4 | schema 通过率、verdict 越权率、证据引用率、降级拒绝率、rubric、token/时间 |
| E05 并行盲测 | 同一 case 上变体表现排序稳定（2 轮内不自相矛盾） | 变体 × case × 轮次 | 每轮 metrics、轮间一致性、失败模式 |

每个实验目录：`experiments/2026-12-07/E0x/README.md`（假设/变量/输入 SHA256/commit before-after/命令/结果/结论）、`results.jsonl`（每行一次运行）、`score.json`（汇总）。

## 4. 包拆分与文件所有权（并行不改同一文件）

| 包 | 内容 | 独占文件 | 依赖 |
|---|---|---|---|
| **P0 数据/骨架** | 快照、registry、E01–E05 骨架、基线复跑 | `data/snapshots/2026-12-07/**`、`experiments/2026-12-07/**`（仅骨架）、`docs/registry.md` | 无 |
| **P1 adapter** | `tools/jlc/`：`probe/open/export/close/inspect_eprj3/coverage`，稳定 JSON；加固 `scripts/export-production.sh`；mock CLI 单测；`docs/research/jlc-cli.md` | `tools/jlc/**`、`scripts/export-production.sh`、`docs/research/jlc-cli.md` | 无 |
| **P2 kernel P0** | `%AM` 多行；Gerber 钻孔消费；回归 | `kernel/gerber.py`、`kernel/drill.py`、`kernel/package.py`、`kernel/gerber_drill.py`（新）、`tests/test_gerber*.py`、`tests/test_drill*.py`、`tests/test_package*.py`、`docs/kernel-model.md`（§11 追加） | 无 |
| **P3 真值/语义** | coverage、Mode B 计数 `unverified`、coverage finding | `kernel/equivalence.py`、`kernel/model.py`、`kernel/findings.py`、`tests/test_coverage*.py`、`docs/kernel-model.md`（§12 追加） | **P2 完成后** |
| **P4 skill 变体** | `skills/pcb-verify-v0..v4` + router；`eval/skill/` 评测器；研究笔记 | `skills/**`、`eval/skill/**`、`docs/research/prompt-optimization.md` | 无 |
| **P5 并行盲测** | case × 变体、2 轮、隔离冻结、报告 | `runs/2026-12-07/E05/**`、`experiments/.../E05/**`、`docs/blind-variants-report.md` | P1–P4 |
| **P6 集成/文档/清理** | 全量回归、devlog、registry 回填、subagent 清理记录 | `README.md`、`docs/plans/**`、`docs/devlog/**`、`docs/registry.md` | 全部 |

### P4 变体定义（最低要求）

- **V0 现状**：`SKILL.md` 原七步流程，不额外约束。
- **V1 contract-first**：先声明本次运行的输入/输出契约与退出码，再执行；任何产物缺字段即失败。
- **V2 evidence-first**：每条 L1/L2 结论必须引用 `finding_id` + 坐标/文件行号，缺证据不写。
- **V3 独立 reviewer**：writer 产出后，reviewer 只读且不看 writer 推理，按 acceptance criteria 复核；reviewer 不输出 verdict。
- **V4 极简 CI**：只跑 L0 + schema 校验 + 退出码，不做 L1/L2。
- router：按输入（有无 `.eprj3` / 是否 CI / 是否要报告）选变体，选择理由写进 run 记录。

> 评测器用**确定性模拟 agent**（`eval/skill/sim_agent.py`）执行各变体的指令，不复用真模型；报告中必须写明"这是契约符合性测试，不是模型能力测试"。真模型跑分留作 P5 之后的可选项，未跑就写未跑。

## 5. 数据快照与目录规范

```
data/snapshots/2026-12-07/
  fixtures/            # 复制，只读基线
  eval-cases/          # 复制 eval/cases
  blind-case-b4-run/   # 复制 out/blind/case-b4/run
  docs/                # 关键文档副本（SKILL.md, kernel-model.md, blind-test.md, dod）
  manifest.json        # 每文件 sha256 + bytes + mtime
  sha256sum.txt
runs/2026-12-07/E0x/<case>/<variant>/<round>/
```

快照生成后 `git add data/snapshots`，之后任何实验不得修改快照内容；需要新数据只能新增 `2026-12-08/`。

## 6. 指标与 metrics.csv

固定长表列：

```
date,experiment,case,variant,round,metric,value,unit,commit_before,commit_after,run_id,notes
```

指标名固定（不许临时改名）：

| 组 | metric | 含义 |
|---|---|---|
| adapter | `export_ok` / `files_complete` / `elapsed_s` / `sessions_left` / `empty_package_rejected` / `pad_truth_coverage` | 导出成功率、必需文件齐全、耗时、残留会话、空包拒绝、真值覆盖率 |
| kernel | `mutant_code_hit` / `clean_fp` / `findings_294` / `precision` / `recall` / `copper_layers` / `elapsed_s` / `peak_rss_mb` | 变异体命中、干净板误报、294 条数、精确/召回、铜层覆盖、性能 |
| skill | `schema_pass` / `verdict_override_rate` / `evidence_citation_rate` / `downgrade_rejected` / `rubric_score` / `tokens` / `elapsed_s` | 契约符合性、越权率、引用率、降级拒绝、rubric、成本 |

缺数据填 `NA` 并在 `notes` 写原因，不许补零。

## 7. 依赖与排期

```
P0 ─┬─ P1 ─┐
    ├─ P2 ─┼─ P3 ─┐
    └─ P4 ─┘      ├─ P5 ─ P6
```

- P0 先落快照（其余包开工前必须能指向快照）。
- P1 / P2 / P4 并行；P3 等 P2 收口（`equivalence.py` 与 `kernel-model.md` 不并发）。
- P5 等 P1–P4 的 commit 冻结后开跑；每变体 2 轮，轮次目录分开。
- P6 最后跑全量并回填 registry。

## 8. 停止条件（先停下报告，不自行决定）

1. 需要改 `schemas/*.json` 的既有字段语义、`verdict` 取值、退出码规则。
2. 需要把 `policy/verify-policy.yml` 的 `mode` 从 observe 切到 enforce，或新增/删除检测器 code。
3. 需要删除/覆盖任何既有 fixtures、`eval/cases`、快照或历史 run。
4. adapter 需要写工程文件、需要起 MCP server、需要新增第三方依赖。
5. 真实 `lceda-pro` 不可用且 mock 无法覆盖该分支（标 `blocked`，不伪造成功）。

> 例外：P3 新增 `PAD_TRUTH_COVERAGE` finding code 属用户硬约束明确要求（§二.5），允许实现，但必须单独 contract commit 并写理由；不改既有 code 语义。

## 9. 验收（DoD）

1. 计划文件落库；E01–E05 目录齐全且各有 README / results.jsonl / score.json。
2. P0 修掉：Ucamco 铜层 4 层全部解析（不再只剩 2 层）；`MISSING_VIA` 从 526 降到可解释水平；294 findings 不回退（≤7，code 集合不变或更少）；4 个 mutant 仍命中。
3. adapter：`tools/jlc` 有稳定 JSON 契约、mock 单测全绿、空包/超时/会话清理有测试；真实 CLI 不可用时明确 `blocked` 并给 Windows 侧命令。
4. 真值：294 跑出 coverage finding，写明 719/8；Mode B 下三项计数为 `unverified`。
5. 变体：V0–V4 可运行、router 可用、评测器产出 `metrics.csv`；报告给出胜负与"为什么"，并声明模拟 agent 的局限。
6. 全量 `python3 -m unittest discover -s tests` 全绿、`eval/run_all.py` 5/5。
7. 每人每天一份六栏 devlog，只追加；registry 回填 commit 与产物路径；subagent 清理有 id/原因/保留产物记录。
8. 未 push。

## 10. 风险

| 风险 | 应对 |
|---|---|
| 无真实 `lceda-pro`，adapter 只能 mock | 契约优先 + 错误注入；真实导出标 `blocked`，不写"已验证" |
| Gerber 钻孔语义（PTH/NPTH/槽）与 Excellon 不一致 | 先支持 round hit + plated 标记；槽孔/G85 仍走既有 Slot；不支持项显式 `unsupported` |
| `%AM` 修复引入回归 | 只扩 `_RE_AM` 与宏展开路径，补多行/单行/嵌套用例，跑 294 + Ucamco + mutants |
| 变体评测被误读为"模型评测" | 所有报告标题与结论写"确定性模拟 agent / 契约符合性" |
| 并行改同一文件 | 文件所有权表 + 每个 agent 只 `git add` 自己路径 |
