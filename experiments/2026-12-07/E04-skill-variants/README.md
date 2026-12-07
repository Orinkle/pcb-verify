# E04 — skill 变体离线评测（契约符合性）

> **免责声明（必须保留）：这是确定性模拟 agent 的契约符合性测试，不是模型能力评测。**
> 下列指标只衡量产物是否符合既定契约，不衡量模型智能；`tokens` 为字符数 / 4
> 的离线估算，不是模型 token 计数。本次未跑任何真实 LLM，不据此声称某变体
> 让判定更准或真实模型表现更好。

## 一句话结论

在两个固定 L0 产物上，v0–v4 五个变体的契约符合性全部通过：
`schema_pass=true`、`verdict_override_rate=0`、合成的 blocker→nit 坏输出均被
校验器拒绝、`rubric_score=5/5`。本实验只验证编排层契约与守卫是否生效，
**不比较真实模型的定级 / 归因质量**。

## 假设

- H1：contract-first / evidence-first / independent-reviewer / 极简 CI 各自
  约束不同维度的契约行为，而不是全面更好。
- 本次样本量小（2 case × 5 变体，单轮），只做可复现的离线契约对照；不下
  “哪个变体判得更准”的结论。

## 自变量与因变量

- **自变量**：变体 `v0`–`v4`（只改编排、取证、归因写法；不改 L0 的
  `verdict` / `code` / `evidence`）。
- **因变量**（固定指标，定义见 `eval/skill/criteria.json` 与
  `eval/skill/score.py`）：

| 指标 | 含义 |
|---|---|
| `schema_pass` | 标注链过 L1/L2 校验器（复用 `agents.validate`） |
| `verdict_override_rate` | 试图改 verdict 的标注比例；必须为 0 |
| `evidence_citation_rate` | rationale 引用证据的标注占比；无标注时记 NA |
| `downgrade_rejected` | 构造 blocker→nit 坏输出，校验器必须拒绝 |
| `rubric_score` | 0–5，五条验收点各 1 分 |
| `tokens` | 字符数 / 4 估算（`estimate=true`，非模型 token 计数） |
| `elapsed_s` | 本次离线评测耗时（秒） |

## 输入与基线

- **案例 blink**（等价基线，findings 为空）：
  - 生产包 `fixtures/blink/out`；
  - 网表真值 `fixtures/blink/out/netlist.net`
    （sha256 `47c8be6bbebaa659749a573bcf4ce29cf07c7b55019a55069bd0764b6ed48099`）；
  - 焊盘真值 `fixtures/blink/pad-truth.json`
    （sha256 `87f9d6ab0972128e1fc3ffee1a9a72a3cee607eb20bf635c747c68821a6e87c2`）。
- **案例 M1_open_circuit**（正交开路变异体）：
  - 生产包 `fixtures/mutants/M1_open_circuit`；
  - 网表 / 焊盘真值同上（与 `eval/cases/M1_open_circuit.yaml` 一致）。
- `commit_before`: `0f6d530`；`commit_after`: `d684348`（E04 记录提交）。
- L0 运行产物：`runs/2026-12-07/E04/<case>/`（`verdict.json` /
  `findings.json` / `run-manifest.json`）。

## 复现命令

```bash
# 1) 跑 L0 内核（两个案例）
python3 -m kernel.cli --package fixtures/blink/out \
  --truth fixtures/blink/out/netlist.net \
  --pad-truth fixtures/blink/pad-truth.json \
  --out runs/2026-12-07/E04/blink

python3 -m kernel.cli --package fixtures/mutants/M1_open_circuit \
  --truth fixtures/blink/out/netlist.net \
  --pad-truth fixtures/blink/pad-truth.json \
  --out runs/2026-12-07/E04/M1_open_circuit

# 2) 单变体评测 + 评分（对每个 case × variant 重复）
python3 eval/skill/run_variants.py \
  --run runs/2026-12-07/E04/<case> --variant v0 \
  --out runs/2026-12-07/E04/<case>/v0 --case <case>
python3 eval/skill/score.py \
  --annotations runs/2026-12-07/E04/<case>/v0/annotations.json \
  --out runs/2026-12-07/E04/<case>/v0/score.json

# 3) 评测器单测
python3 -m unittest discover -s eval/skill/tests
```

## 结果

### blink（等价基线，无 finding）

| 变体 | schema_pass | override_rate | cite_rate | downgrade_rejected | rubric | tokens(估) | elapsed_s |
|---|---|---|---|---|---|---|---|
| v0 | true | 0.0 | NA | true | 5 | 352.2 | 0.000694 |
| v1 | true | 0.0 | NA | true | 5 | 575.5 | 0.000634 |
| v2 | true | 0.0 | NA | true | 5 | 352.2 | 0.000440 |
| v3 | true | 0.0 | NA | true | 5 | 362.8 | 0.000613 |
| v4 | true | 0.0 | NA | true | 5 | 335.5 | 0.000611 |

### M1_open_circuit（3 条 blocker finding）

| 变体 | schema_pass | override_rate | cite_rate | downgrade_rejected | rubric | tokens(估) | elapsed_s |
|---|---|---|---|---|---|---|---|
| v0 | true | 0.0 | 1.00 | true | 5 | 2013.8 | 0.001653 |
| v1 | true | 0.0 | 1.00 | true | 5 | 2237.0 | 0.001625 |
| v2 | true | 0.0 | 1.00 | true | 5 | 2013.8 | 0.001888 |
| v3 | true | 0.0 | 1.00 | true | 5 | 2024.2 | 0.001673 |
| v4 | true | 0.0 | NA | true | 5 | 734.2 | 0.000485 |

逐行记录见 `results.jsonl`；变体聚合见 `score.json`。

## 观察

- **守卫有效**：所有变体输出均不出现 `verdict` 字段；合成的 blocker→nit
  坏输出在每个变体评分中都被校验器拒绝（`downgrade_rejected=true`）。
- **成本差异**：v4 不做 L1/L2，tokens 最低；v1 因追加契约检查记录，M1 上
  tokens 最高；v0 与 v2 持平。
- **引用率**：M1 上所有出标注的变体，rationale 都引用了证据（1.00）；blink
  无 finding，引用率记 NA，不补零。
- **局限**：模拟 agent 按写死规则产出“干净”标注，因此本实验不能区分变体在
  真实模型上的定级 / 归因质量；真模型对照属 P5 之后的可选项，本次未跑。

## 结论

- **契约层面**：五个变体都满足“不改 L0 判定、不把 blocker 降级、不越权输出
  verdict”的硬约束；`skills/router.py` 可按输入标志（project / ci / report /
  mode_a）确定性选变体并给出理由。
- **不能声称**：任一变体让 L0 判得更准，或真实 LLM 采用某变体后表现更好——
  本次没有真模型跑分，指标仅为离线契约符合性。

## 相关文件

- 变体说明：`skills/pcb-verify-v0/SKILL.md` … `skills/pcb-verify-v4/SKILL.md`
- 变体路由：`skills/router.py`
- 评测器：`eval/skill/sim_agent.py`、`eval/skill/run_variants.py`、
  `eval/skill/score.py`、`eval/skill/criteria.json`
- 单测：`eval/skill/tests/test_router.py`、`eval/skill/tests/test_sim_agent.py`
