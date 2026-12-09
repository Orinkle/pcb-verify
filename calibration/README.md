# L1 设计评估校准集（calibration/）

## 1. 目的

本目录为 pcb-verify L1 设计审查（design review）建「校准集」选板清单与标注台账，配套
`docs/research/design-review-validation.md` 的验证计划：目标 **10 块已知良好板 + 10 块已知有问题板 + 5 块实际打样翻车板**。
本轮只做本地盘底、选板与标注骨架，**不改引擎代码**。

## 2. 三类板定义

| 类别 | 定义 | 在库标记与边界 |
| --- | --- | --- |
| good（已知良好板） | 人工确认无已知设计缺陷的板 | 当前在库 `blink` 标为 `good-synthetic`，是无已知缺陷的合成 fixture 基线；**不等于真实量产好板**，不能顶替真实 good 样本。 |
| bad（已知有问题板） | 人工确认存在设计缺陷的板 | 当前 M1–M4 标为 `bad-mutant`，由基线整包复制后做单点最小篡改；**只能验证规则检测能力，不能当实际翻车板**。 |
| field-failure（实际翻车板） | 有真实打样/量产翻车记录、且缺陷经人工标注的板 | 当前在库数量为 **0**。 |
| real-unknown（分类待定真实板） | 真实板或公开样本，但未经双人标注，归类未定 | 在完成标注前**不得计入 good / bad / field-failure**，也不得据引擎 findings 下好坏结论。 |

## 3. 双人标注流程

1. 候选板先登记进 `boards.csv`，路径必须可在文件系统核对；不存在于磁盘的板不写入已有清单（见 `gaps.md`）。
2. 两名工程师**独立**在 `labels.csv` 逐规则标注：`violation`（违反）/ `ok`（未违反）/ `unknown`（证据不足或缺数据）；填写证据（坐标、测量值、网络名、datasheet / profile 引用）、标注人、日期、置信度。
3. 两人标注不一致时进入仲裁，仲裁结论与分歧理由留痕在 `notes`；`annotator` 留空表示该行尚未标注。
4. 真值以人工标注为准；引擎 findings 只是待复核线索，不构成规则自证。
5. 标注口径对齐 `design_review/rules.json` 的 14 条规则与 `unknown_policy`：缺任一 `required_inputs` 记 unknown，不默认 pass，不用默认值补。

## 4. 禁止事项（硬约束）

- **未完成双人标注，不得报 precision / recall / per-rule 命中率 / false blocker rate / 任何准确率数字**；冒烟结果与旧跑批结果不构成评测结论。
- 变异体（M1–M4）只能用于检测能力验证，**不得冒充 field-failure 或真实坏板**。
- 294 与 Ucamco 样本在人工标注前只是 real-unknown，不得预先归为好板或坏板。
- 不在 `labels.csv` 预填任何 violation / ok；占位行一律 `unknown`、`annotator` 留空。
- 不修改 `design_review/`、`tests/`、`profiles/`、`kernel/`；本目录之外的既有跑批（`runs/2026-12-07/`、`runs/2026-12-09/D03-baseline/`）不作为标注真值，不覆盖。
- 解析通过 ≠ 可投产；L1 输出为 advisory first-pass，不替代 SI/PI/EMC/热仿真，不出投产签字。

## 5. 当前完成度（2026-12-09）

- 已盘点在库板：**9 块** = good-synthetic 1 / bad-mutant 4 / real-unknown 4。
- 双人标注：**0 块**完成双标；`labels.csv` 126 行（9 板 × 14 规则）均为 unknown 占位。
- 指标：precision / recall / false blocker rate 均未计算；指标口径见 `docs/research/design-review-validation.md` §1.2。
- 缺口与补板计划见 `gaps.md`；跑板命令模板见 `run-list.md`。

## 6. 文件说明

| 文件 | 内容 |
| --- | --- |
| `boards.csv` | 在库板清单与输入数据存在性（gerber / netlist / placement / bom）。 |
| `labels.csv` | 标注表骨架（板 × 14 规则，unknown 占位）。 |
| `run-list.md` | 跑板清单、参数与输出路径模板。 |
| `gaps.md` | 缺口盘点、差额与补板优先级。 |
