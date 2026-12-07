# L1 设计审查：验证计划与当前状态（design-review-validation）

> 配套 `design-review-scope.md`；规则清单对齐 `design_review/rules.json`。本文只写计划与现状，不回填未跑过的数字。
> 依据：调研日志 §10 验证计划、§5 未判断事项（`/mnt/d/Personal/JLC/worklog/2026-12-07-design-review-research.md`）。

## 1. 验证计划（待执行）

### 1.1 样本与标注

| 项 | 口径 |
| --- | --- |
| 样本 | 10 块已知良好板 + 10 块已知有问题板 + 5 块实际打样翻车板 |
| 标注 | 至少 2 名工程师独立标注；分歧经仲裁后留痕 |
| 真值 | 逐 finding 标注是否值得修、归属哪条规则；不靠规则自证 |

### 1.2 指标

| 指标 | 定义 | 口径 |
| --- | --- | --- |
| per-rule precision / recall | 每条规则独立统计命中与漏报 | 以双人标注集为真值；先不做综合总分 |
| false blocker rate | 好板子集上被误升为 blocker 的比例 | 只在 10 块好板上单独统计 |
| coverage | 各域已跑规则数 / 跳过数及跳过原因 | 与 scope §4 coverage 字段口径一致 |
| 耗时 | 每板端到端耗时，留台账 | 区分解析、规则检查、解释三段 |

### 1.3 盲测与消融

- 盲测：工具输出隐藏规则名，由工程师判断「这条是否值得修」，防止规则自嗨（调研 §10）。
- 消融：DFM only vs +power/clock vs +LLM 解释；验证 LLM 只提升可读性，不提升判定。

## 2. 当前状态（如实留痕）

- **上述校准尚未完成**：10+10+5 标注集未建，双人标注未做，per-rule precision/recall、false blocker rate 均未计算。
- 目前只做了 3–5 块板的冒烟跑通：规则可跑通、缺数据能出 unknown；**不能报任何准确率 / precision / recall / false blocker rate**，冒烟结果不构成评测结论。
- 既有 L0 精度缺口（294 precision 0.000、pad-truth 719/8）属于等价性口径，不在 L1 设计审查口径内，不混用、不互相背书。

## 3. 结果占位表（待测试包回填）

| board | profile | findings | blockers | unknown | 结论 |
| --- | --- | --- | --- | --- | --- |
| 待测试包回填 | 待测试包回填 | 待测试包回填 | 待测试包回填 | 待测试包回填 | 待测试包回填 |

> 回填前禁止填估算数字；每板须附标注人、标注日期、规则命中清单与证据路径（坐标、测量值、profile 版本或 datasheet 引用）。

## 4. 验收门槛（来自调研 §10）

| 门槛 | 标准 |
| --- | --- |
| 好板 false blocker | 0 |
| 种子问题 recall | ≥70% |
| DFM 覆盖率 | ≥80% |
| finding 证据 | 每条 finding 有证据 / 来源 |
| 缺数据处理 | 必须输出 unknown，不得默认 pass，不得用默认值补 |

## 5. 备注

- 门槛在标注集建成后按 §1.2 指标逐项核算；未达标项在本表回填时如实记录，不调低口径凑数。
- LLM 解释层的消融结论单独记录，不计入规则判定指标。

## 2026-12-07 冒烟记录

> 本节只留冒烟跑板路径与产物位置；本轮只做冒烟，不做 precision / recall 统计。

| 板 | 生产包路径 | 产物位置 |
| --- | --- | --- |
| blink | `fixtures/blink/out` | 结果见 `runs/2026-12-07/D02-smoke/blink/review.json` 与 `docs/research/design-review-runs-2026-12-07.md` |
| M1 | `fixtures/mutants/M1_open_circuit` | 结果见 `runs/2026-12-07/D02-smoke/M1_open_circuit/review.json` 与 `docs/research/design-review-runs-2026-12-07.md` |
| 294 | `/home/user/WorkBuddy/JLC/official/rev3-4layer-out/`（仓库外只读缓存，`PCB_VERIFY_OFFICIAL`） | 结果见 `runs/2026-12-07/D02-smoke/rev3-4layer/review.json` 与 `docs/research/design-review-runs-2026-12-07.md` |
| Ucamco | `$CACHE/ucamco-coldfire/`（`docs/dataset.md` §4；本机工作副本 `.tmp/ucamco-blind/package`，未入库） | 结果见 `runs/2026-12-07/D02-smoke/ucamco-coldfire/review.json` 与 `docs/research/design-review-runs-2026-12-07.md` |

- 本轮只做冒烟，不做 precision / recall 统计；各板 findings / blocker / unknown / coverage 数字待 `docs/research/design-review-runs-2026-12-07.md` 回填。
- blink / M1 本机复跑口径见 `docs/devlog/2026-12-07-D02.md` §3.1；294 / Ucamco 板级冒烟由并行测试包执行。
