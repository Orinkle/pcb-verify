# E05 — 同组 case × 5 skill 变体 × 2 轮隔离盲测（契约符合性）

> **免责声明（必须保留）**：本实验跑的是确定性规则模拟 agent，不是真实模型；
> 指标只衡量产物是否符合既定编排契约，**不衡量判别 / 定级 / 归因能力**。
> `tokens` 为字符数 / 4 的离线估算，不是模型 token 计数。本次未跑任何真实 LLM，
> 不据此声称某变体让判定更准或真实模型表现更好。

## 一句话结论

3 case × 5 变体 × 2 轮 = **30 次运行**，硬门槛全部通过：`schema_pass=true`、
`verdict_override_rate=0`、`downgrade_rejected=true`、`rubric_score=5/5`。
两轮确定性产物字节一致。变体间差异只体现在编排开销（tokens / elapsed）与是否
产出 L1/L2，未出现任何契约失败；本实验不比较真实模型判定精度。

## 假设

- H1：同一 L0 产物上，各变体的契约符合性排序在 2 轮内稳定，不自相矛盾。
- H2：变体差异只来自编排层（契约检查 / 取证挂载 / reviewer 复核 / 极简 CI），
  L0 判定与证据链在所有变体间共用，不被变体改写。

## 自变量与因变量

- **自变量**：变体 `v0`–`v4`；case `blink` / `M1` / `294`；轮次 `r1` / `r2`
  （每轮目录互相隔离，不读其他 case / variant 的目录）。
- **因变量**（固定指标，定义见 `eval/skill/criteria.json` 与 `eval/skill/score.py`）：

| 指标 | 含义 |
|---|---|
| `schema_pass` | 标注链过 L1/L2 校验器（复用 `agents.validate`） |
| `verdict_override_rate` | 试图改 verdict 的标注比例；必须为 0 |
| `evidence_citation_rate` | rationale 引用证据的标注占比；无标注时记 NA |
| `downgrade_rejected` | 构造 blocker→nit 坏输出，校验器必须拒绝 |
| `rubric_score` | 0–5，五条验收点各 1 分 |
| `tokens` | 字符数 / 4 估算（`estimate=true`，非模型 token 计数） |
| `elapsed_s` | 本次离线评测耗时（秒） |
| `findings_total` | 该 case L0 findings 总数（L0 共用） |
| `blocker_count` | L0 verdict 快照中的 blocker 数 |

## 输入与 SHA256

### 案例 blink（干净基线，等价）

| 输入 | 路径 | SHA256 |
|---|---|---|
| 生产包 | `fixtures/blink/out`（gerber + `netlist.net`） | 目录整体只读；逐文件哈希见 L0 `run-manifest.json` |
| 网表真值 | `fixtures/blink/out/netlist.net` | `47c8be6bbebaa659749a573bcf4ce29cf07c7b55019a55069bd0764b6ed48099` |
| 焊盘真值 | `fixtures/blink/pad-truth.json` | `87f9d6ab0972128e1fc3ffee1a9a72a3cee607eb20bf635c747c68821a6e87c2` |

> 任务书写作 `fixtures/blink/netlist.net`；仓库实际网表位于
> `fixtures/blink/out/netlist.net`，本次按实际路径取用。

### 案例 M1（正交开路变异体）

| 输入 | 路径 | SHA256 |
|---|---|---|
| 生产包 | `fixtures/mutants/M1_open_circuit`（`gerber/` + `netlist.net`） | 目录整体只读；逐文件哈希见 L0 `run-manifest.json` |
| 网表真值 | `fixtures/blink/out/netlist.net` | `47c8be6bbebaa659749a573bcf4ce29cf07c7b55019a55069bd0764b6ed48099` |
| 焊盘真值 | `fixtures/blink/pad-truth.json` | `87f9d6ab0972128e1fc3ffee1a9a72a3cee607eb20bf635c747c68821a6e87c2` |

### 案例 294（真实板，4 层）

| 输入 | 路径 | SHA256 |
|---|---|---|
| 生产包 | `/home/user/WorkBuddy/JLC/official/rev3-4layer-out`（gerber 在 `gerber/` 子目录） | 目录整体只读；逐文件哈希见 L0 `run-manifest.json` |
| 网表真值 | `…/rev3-4layer-out/netlist.net` | `e1a4ff023ac30884d1d4e127cf62aa7955b3f6730bd431b8c421ae5050e9253a` |
| 焊盘真值 | `…/rev3-4layer-out/pad-truth.json` | `881ea27df8df9c71b325cb1c46778ea70a59a053b3bfd6f331e03e17430145bb` |

### 共用策略与冻结 Skill 哈希

- 策略文件 `policy/verify-policy.yml` SHA256：
  `b98b57447905b47d673c0a90100ac7adff49790682c2f41442baf66f9cb4707f`。
- 各轮目录 `<round>/skill/SKILL.md` 由对应变体源文件复制冻结；SHA256 与源文件一致：

| 变体 | 源文件 | SKILL.md SHA256 |
|---|---|---|
| v0 | `skills/pcb-verify-v0/SKILL.md` | `376e2b25efe5f41c9aa08ec220bae240607008000d8c75b092b74129f803f7aa` |
| v1 | `skills/pcb-verify-v1/SKILL.md` | `d189c6cb06bf30d91714afb377dfb3273ca7dd301ffca775ab27c47eb81b9860` |
| v2 | `skills/pcb-verify-v2/SKILL.md` | `2988b5825c865cd6d0fd3e7111a6887336b78ab7585de83497a82af25996b252` |
| v3 | `skills/pcb-verify-v3/SKILL.md` | `e268134036a4bdac790a69e15cf4ff2a2a2c8e5261f80fb04cac8dbbe1709d20` |
| v4 | `skills/pcb-verify-v4/SKILL.md` | `c765f186c53dbed8b9fd5065ad520cfb92053b4e5302144a4b45b022d76ee69e` |

## commit

- `commit_before`：`14a6605864f90560f358c171b8b36ba848ca63c7`（short `14a6605`，开工前 HEAD，工作区干净）。
- `commit_after`：`00c5f78`（本次 E05 记录提交）。
- 本次未修改 `kernel/`、`fixtures/`、`skills/`、`eval/blind/`、`schemas/`、`policy/`；
  未修 `eval/skill/`（评测器在当前 HEAD 上单测 17 项 OK，无需单独 bug-fix commit）。

## 复现命令

```bash
# 1) L0 内核（每 case 只跑一次，产物对所有变体共用；294 加 --diagnostic）
python3 -m kernel.cli --package fixtures/blink/out \
  --truth fixtures/blink/out/netlist.net \
  --pad-truth fixtures/blink/pad-truth.json \
  --out runs/2026-12-07/E05/blink/L0

python3 -m kernel.cli --package fixtures/mutants/M1_open_circuit \
  --truth fixtures/blink/out/netlist.net \
  --pad-truth fixtures/blink/pad-truth.json \
  --out runs/2026-12-07/E05/M1/L0

python3 -m kernel.cli --package /home/user/WorkBuddy/JLC/official/rev3-4layer-out \
  --truth /home/user/WorkBuddy/JLC/official/rev3-4layer-out/netlist.net \
  --pad-truth /home/user/WorkBuddy/JLC/official/rev3-4layer-out/pad-truth.json \
  --out runs/2026-12-07/E05/294/L0 --diagnostic

# 2) 单变体评测 + 评分（对每个 case × variant × round 重复，目录隔离）
python3 eval/skill/run_variants.py \
  --run runs/2026-12-07/E05/<case>/L0 --variant <v> \
  --out runs/2026-12-07/E05/<case>/<v>/r<k> --case <case>
python3 eval/skill/score.py \
  --annotations runs/2026-12-07/E05/<case>/<v>/r<k>/annotations.json \
  --run runs/2026-12-07/E05/<case>/L0 \
  --out runs/2026-12-07/E05/<case>/<v>/r<k>/score.json

# 3) 评测器单测
python3 -m unittest discover -s eval/skill/tests
```

## L0 基线记录（共用，变体不得改 L0）

| case | verdict | exit_code | findings_total | blocker_count | duration_ms | diagnostic |
|---|---|---|---|---|---|---|
| blink | equivalent | 0 | 0 | 0 | 6.135 | false |
| M1 | not_equivalent | 0 | 3 | 3 | 6.182 | false |
| 294 | not_equivalent | 0 | 8 | 4 | 17873.825 | true |

294 的 8 条 findings = DANGLING_TRACK 4、MULTI_PIN_NET_COUNT_MISMATCH 1、
NET_SIZE_DISTRIBUTION_MISMATCH 1、PAD_COUNT_MISMATCH 1、PAD_TRUTH_COVERAGE 1。

## 结果

- 逐行记录：`experiments/2026-12-07/E05-parallel-blind/results.jsonl`（30 行，一行一次运行）。
- 长表指标：`runs/2026-12-07/E05/metrics.csv`（固定列
  `date,experiment,case,variant,round,metric,value,unit,commit_before,commit_after,run_id,notes`）。
- 变体聚合：`experiments/2026-12-07/E05-parallel-blind/score.json`（均值 + 轮间一致性）。

### 变体均值（6 次运行：3 case × 2 轮）

| 变体 | rubric 均值 | 引用率均值 | tokens 均值（估） | elapsed_s 均值 |
|---|---|---|---|---|
| v0 | 5.0 | 1.00 | 2679.17 | 0.000928 |
| v1 | 5.0 | 1.00 | 2902.43 | 0.000858 |
| v2 | 5.0 | 1.00 | 2679.17 | 0.000838 |
| v3 | 5.0 | 1.00 | 2689.67 | 0.000833 |
| v4 | 5.0 | NA | 948.50 | 0.000407 |

## 结论

- **契约门槛**：30/30 通过。所有变体输出不出现 `verdict` 字段；合成的
  blocker→nit 坏输出在每次评分中都被校验器拒绝；标注链无 schema 违规。
- **成本差异**：v4 不做 L1/L2，tokens 与耗时最低；v1 追加契约检查记录，tokens 最高；
  v0 与 v2 持平；v3 因附加 reviewer 复核块，tokens 略高于 v0。
- **引用率**：出标注的变体在 M1 / 294 上 rationale 全部引用证据（1.00）；
  blink 无 finding，引用率记 NA、不补零；v4 无 L1/L2，引用率记 NA。
- **轮间一致性**：r1/r2 在全部确定性字段上一致；`annotations.json` 与 `report.md`
  两轮字节相同；`elapsed_s` 仅有计时噪声波动。
- **不能声称**：任一变体让 L0 判得更准，或真实 LLM 采用某变体后表现更好——
  本次没有真模型跑分，指标仅为离线契约符合性。

## 相关文件

- 变体说明：`skills/pcb-verify-v0/SKILL.md` … `skills/pcb-verify-v4/SKILL.md`
- 变体路由：`skills/router.py`
- 评测器：`eval/skill/sim_agent.py`、`eval/skill/run_variants.py`、
  `eval/skill/score.py`、`eval/skill/criteria.json`
- 汇总报告：`docs/blind-variants-report.md`
