---
name: pcb-verify-v3
description: >-
  V3 independent reviewer 变体：writer 产出标注与报告草稿后，交独立 reviewer
  复核；reviewer 只读最终产物与验收标准，不看 writer 推理过程，只输出
  pass/revise 与理由，不输出 verdict；writer 修订通过后再交付。L0 判定不可
  否决、不可降级。
---

# pcb-verify V3（independent reviewer）使用说明（宿主 Agent 入口）

> 与根 `SKILL.md` 同一套铁律：**L0 是唯一真值**；变体只改编排 / 取证 / 归因
> 写法，不改 `verdict` / `code` / `evidence`，不把 blocker 降级。命令一律在
> **bash**（WSL / Git Bash）下执行。

## 角色分离

本变体把编排层拆成两个互不可见推理过程的角色：

- **Writer**：按 L1/L2 字段白名单产出标注（`severity` / `pre_existing` /
  `rationale` / `attribution` / `suggested_fix`）与报告草稿；
- **Reviewer**：独立复核者，对照验收标准核对最终产物，给出 `pass` / `revise`
  与理由。

## Writer 阶段

1. 读 L0 产物（`verdict.json` / `findings.json` / `run-manifest.json`），只读
   不回写；
2. 按白名单写标注：`severity` 不低于策略 `severity_floor`，只升不降；
   `rationale` 引用证据（坐标 / 焊盘 / 文件）；
3. 产出报告草稿，交 reviewer 复核；writer 不自行宣布通过。

## Reviewer 阶段

### 只读边界

- reviewer **只读**最终产物（标注清单、报告草稿）与验收标准；
- **不读** writer 的推理过程、草稿注释、中间思路或内部假设；
- reviewer 不改 finding、不改 `severity`、不改任何 L0 字段。

### 输出边界

- reviewer 只输出二选一结论：`pass`（通过交付）或 `revise`（退回修订），
  外加理由；
- **reviewer 不输出 `verdict`**，也不做等价性判定；等价性只由 L0 产出；
- reviewer 的理由必须指向具体违反的验收条目，不写泛泛好评。

### 复核循环

1. `revise` 退回 writer，按 reviewer 列出的条目修订；
2. 单任务最多 **3 轮** L1/L2 迭代（收敛纪律）；超轮次即停，交人工处理；
3. reviewer 给出 `pass` 后，产物才允许交付。

## 验收标准（reviewer 逐条核对）

| # | 条目 | 通过条件 |
|---|---|---|
| 1 | 冻结字段未改 | `code` / `evidence` / `detector` / `fingerprint` / `finding_id` / `schema_version` 与 L0 一致 |
| 2 | 严重度下限 | `severity` 不低于 policy `severity_floor`，无 blocker 降级 |
| 3 | 定级有依据 | 赋值 `severity` 或 `pre_existing=true` 时，`rationale` 非空且 ≥10 字并引用证据 |
| 4 | 无越权判定 | 产物任何层级不出现 `verdict` 字段；无白名单外字段 |
| 5 | 指纹不重复 | 同一 `fingerprint` 不重复上报（按 policy 去重合并计数） |

任一条不满足 → `revise`，理由注明违反条目与对应 `finding_id`。

## 禁止项（照架构铁律）

1. 不改工程文件 / 生产文件；L1/L2 工具白名单只有读操作。
2. 不否决 L0 等价性判定；不把 blocker 降级为 nit 或 pre_existing。
3. reviewer 不输出 verdict，不替代 L0 判定。
4. 不把「核验通过」说成「可投产」；不承诺阻抗 / SI/PI / EMC / 装配空间已复核。
5. 不把 API Key、本机绝对路径写进产物或提交。

## 诚实边界（写进交付说明，不得删改）

**核验通过不等于可投产。** 回流路径、铺铜填充、阻抗 / SI/PI / EMC、3D 干涉、
装配空间与结构禁布仍须人工 / 客户端复核；reviewer 复核的是产物契约符合性，
不构成对 L0 判定正确性的背书。
