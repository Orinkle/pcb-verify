# Prompt / 编排优化研究笔记（E04 支撑）

## 背景与边界

本仓库的硬约束：**L0 内核是唯一真值**，等价性判定不可投票、不可被模型
否决；skill 变体只能改编排、取证、归因的写法，不能改 `verdict` / `code` /
`evidence`，不能把 blocker 降级。本笔记整理 E04 借鉴了哪些外部做法、哪些
明确不做，供后续变体设计与评审对照。

## 借鉴的做法（已落到变体 / 评测器）

1. **Writer / reviewer 角色分离（V3）**：产出标注与独立复核分成两个角色，
   避免自审自批；复核结论与撰写结论解耦。
2. **Reviewer 只读、不看 writer 推理**：reviewer 只拿最终产物 + 验收标准，
   不读 writer 的草稿注释、中间思路或内部假设，降低确认偏误，也避免复核被
   撰写过程带偏。
3. **明确 acceptance criteria**：五条验收点前置写进
   `eval/skill/criteria.json`，reviewer 与评分器逐条核对；标准先于 prompt
   文本，不靠事后解释。
4. **Agent 自己跑检查**：标注产出后自动复用 `agents.validate` 校验器过
   schema / 严重度下限 / 越权字段检查，不依赖人工目检；违规条目以文本形式
   回传。
5. **工具白名单**：L1/L2 只给只读能力（`read_findings` /
   `read_production_files` / `read_project_file` / `read_policy` /
   `read_verdict`），任何改工程 / 生产文件的能力一律不给。
6. **Reviewer 不输出 verdict**：复核角色只给 `pass` / `revise` 与理由，
   不做等价性判定；判定权仍只归 L0，避免复核层变相投票。
7. **契约前置（V1）**：动手取数前先声明输入契约（文件 / 哈希 / Mode A/B）、
   输出契约（产物 + schema + 可写字段）与退出码表；任一不满足即失败，不许
   继续出结论。
8. **取证强制（V2）**：每条 L1/L2 结论必须挂 `finding_id` 并带坐标 / 焊盘 /
   文件行号；拿不到证据的判断不写入定级，单列进报告「未取证项」。

## 参考的外部框架思路（未引入其依赖）

### DSPy / GEPA 一类的提示优化方法

- **metric 文本反馈**：用自然语言指出“哪里不达标”并回传生成侧指导修订。
  我们在 reviewer 的 `reason` 与校验器的 `VIOLATION[...]` 条目里保留了同类
  文本反馈，而不是只给一个通过 / 不通过布尔值。
- **Reflection（回看反思）**：产出后回看检查、再修订。对应 V3 的 revise
  循环；受收敛纪律约束，单任务最多 3 轮，超轮次停下交人工。
- **Pareto 式权衡**：候选方案按成本与约束一起权衡，而不是单指标最优。我们
  同时记录 `tokens`（估算）与 `elapsed_s` 作为成本维度，供后续在契约达标
  的变体之间权衡。
- **Train / validation 分离**：优化调参不碰留出集。本仓库把离线变体评测
  （`eval/skill/`）与真实盲测（`eval/blind/`）分开；E04 的结果不回流去调
  L0 判定规则。

## 明确不做（边界）

- **不引入第三方提示优化框架依赖**：评测器与路由纯标准库，不装 DSPy /
  GEPA 等包。
- **不训练 / 微调模型**：本实验没有任何模型权重更新，也不收集训练数据。
- **不把离线契约测试说成模型能力评测**：`sim_agent.py` 是确定性规则模拟，
  输出只依赖输入产物与写死规则；它的通过率不代表真实 LLM 的定级 / 归因
  质量。
- **不改 L0 判定**：变体不能否决 `verdict`、不能降级 blocker、不能改写
  `evidence`；这条由校验器机器强制。
- **不在 E04 做真模型跑分**：真模型对照留作后续可选项；未跑的项标未跑，
  不补零、不假设结果。

## 对后续变体设计的启示

- 先定可机器核对的 acceptance criteria，再写角色说明与 prompt 文本。
- 复核角色与产出角色解耦，且复核角色不握判定权（不出 verdict）。
- 成本（tokens / 耗时）与契约指标一起记录，避免只看通过率。
- 所有“通过”都要能回溯到 L0 证据（坐标 / 焊盘 / 文件）或输入哈希。

## 参考来源

- DSPy：https://github.com/stanfordnlp/dspy
- GEPA（Reflection-Guided Evolutionary Prompt Optimization）：公开论文与
  配套仓库，按公开资料参考其 reflection / metric 反馈思路。
- 本仓库内部：`docs/architecture.md`、`docs/v1-plan.md`、
  `agents/validate.py`、`agents/whitelist.yaml`、`policy/verify-policy.yml`
