# 架构与分工铁律

> 本文件是**契约**，不是实现说明。任何子代理在动手前必须先读它。
> 违反铁律的改动视为无效改动，验收阶段直接拒绝。

## 0. 一句话

从发给板厂的生产文件（Gerber / 钻孔 / 钢网 / 坐标 / BOM）反向重建真实物理网表，
逐焊盘核验与原理图是否 100% 等价；不等价即无条件阻塞下单。

## 1. 三层架构与权限边界

| 层 | 性质 | 是否可调用 LLM | 产出 |
|---|---|---|---|
| L0 确定性内核 | 纯算法，几何解析 + 图论 | **绝对禁止** | findings（结构化缺陷记录） |
| L1 归因与分级 | 提示 + 工具白名单 | 是（厂商可换） | attribution / severity / rationale |
| L2 报告与建议 | 提示 + 工具白名单 | 是（厂商可换） | 人类可读报告、修法建议 |

### 铁律一：L0 不得 import 任何 LLM 客户端

`kernel/` 目录下不允许出现 `openai`、`anthropic`、`requests` 到模型端点的调用，
不允许出现"让模型判断这个焊盘是否连通"这类逻辑。

**理由**：连通性、焊盘归属、网表等价有确定性真值。算法能给出 yes/no 的问题交给
投票，是把到手的确定性优势换成概率性结论。评审问"凭什么信你"，答案必须是
"因为几何解析 + 五项判定全过"，不能是"因为五个 agent 里四个说没问题"。

### 铁律二：L1/L2 只读，不得修改工程文件

L1/L2 的工具白名单里只有读操作。它们可以读 findings、读生产文件、读 `.eprj3`，
可以输出归因和修法建议，**不能**改铜皮、改原理图、改 BOM。

**理由**：PCB 改错的代价是打样费 + 交期，不是 typo。只出建议，人改。
（Anthropic 的 PR Steward 允许自动改文件只不给批准权，我们明确放弃这条。）

### 铁律三：L1/L2 不得否决 L0 的判定

模型可以解释"为什么错"、可以判断"这条发现是真问题还是历史遗留"、
可以建议"怎么改"。**不允许**模型把一条 L0 判定的 blocker 降级为 nit，
也不允许模型因为"看起来合理"就推翻一项等价性判定失败。

`policy/verify-policy.yml` 里的 `severity_floor` 是硬约束：L0 给出的 severity
是下限，L1 只能升不能降。

### 铁律四：策略与被审对象分离

`policy/verify-policy.yml` 从**默认分支**读取。被审工程分支里对 policy 的修改
不作用于本次核验。防止"提交者顺手改自己的验收门槛"。

### 铁律五：等价性判定失败 = 无条件阻塞

不存在"低风险自动通过"档。Anthropic 的 code review 有"低风险 0 人批准"，
因为文档改错是 typo。PCB 没有低风险。

人签字只出现在核验全绿之后。

## 2. 四阶段映射

借鉴 Anthropic《How the Claude Code team does code review》的 Find / Verify / Rank / Post，
但重新分配执行主体——他们用多 agent 投票是因为代码 diff 没有真值，我们有。

| 阶段 | 职责 | 执行主体 | 输出 |
|---|---|---|---|
| Find | 解析生产文件、重建连通、检出不等价与几何异常 | **L0** | 原始 findings |
| Verify | 逐焊盘对真值、五项等价判定 | **L0** | 判定结果 + 证据坐标 |
| Rank | 严重度分级、区分历史自带 vs 本次引入、去重 | **L1** | 填 `severity` / `pre_existing` / `rationale` |
| Post | 归因解释 + 修法建议 + 人类可读报告 | **L2** | 填 `attribution` / `suggested_fix` + report |

L0 的 Find+Verify 永不交给模型；L1/L2 的 Rank+Post 永不代替 L0 做判定。

## 3. 收敛纪律

借鉴 Anthropic 的三条，针对"agent 互改无限循环"（他们实测有一个 PR 一晚上审了
五十多轮，59% 是第一轮就见过的旧代码）：

1. **轮次上限**：单个核验任务最多 3 轮 L1/L2 迭代，超过即停并要求人重新给方案。
2. **diff-only 复审**：第 2、3 轮只审新增/变更的 findings，不重审已定级项。
3. **不重复已报发现**：每条 finding 带稳定 `fingerprint`，重复出现直接合并计数。

`pre_existing` 标记是收敛的关键——它让"历史工程自带问题"与"本次改版引入问题"
分开，避免每一轮都重新"发现"同一批老问题。

## 4. 通信契约

组件之间**只通过中立文件通信，不互相 import**。

```
kernel/ ──findings.json──> agents/ ──report.json──> cli/
             ▲                  │
             └── schemas/finding.schema.json ◄── 校验
```

- L0 产出 `findings.json`，必须通过 `schemas/finding.schema.json` 校验。
- L1/L2 在同一份 findings 上**追加**字段（`severity` / `attribution` / `suggested_fix`），
  不改 L0 写下的 `code` / `evidence` / `detector`。
- 校验器与生成器必须解耦：schema 校验逻辑独立于任何产出方。

## 5. 诚实边界（写进交付说明，不得删改）

沿用官方 eprj3-skill 的口径：**核验通过不等于可投产。**

| 本工具能证明 | 本工具不能证明（须人工 / 客户端复核） |
|---|---|
| 生产文件与原理图网表等价 | 回流路径连续性、平面分割与回流密度 |
| 焊盘归属、连通性、跨层连接 | 铺铜实际填充、孤岛、与走线间距 |
| 贴片旋转角是否偏置 | 真实客户端 DRC（阻抗、差分、生产公差） |
| 安规爬电距离数值 | 叠层与阻抗、SI/PI、EMC |
| — | 3D 干涉、装配空间、结构禁布 |

## 6. 目录职责

```
kernel/      L0 确定性内核，零 LLM 依赖（gerber/ drill/ pour/ connectivity/ equivalence/ findings/）
schemas/     中立文件契约（finding / verdict / run-manifest）
policy/      核验策略（阻塞级别 / 容差 / observe-mode），从默认分支读
agents/      L1/L2 薄提示 + 工具白名单
providers/   模型适配层，DeepSeek 优先，可插换厂商
fixtures/    合法基线 + 单点最小篡改变异体
eval/        事故即 eval：每个真实废板案例进回归集
cli/         pcb-verify <project.eprj3>
```

## 7. 变更流程

改动本文件、`schemas/` 或 `policy/` 属于**契约变更**，必须单独成 commit 并说明理由。
实现代码的改动不得顺手改契约。
