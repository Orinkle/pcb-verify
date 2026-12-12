# 词表与契约冲突验证（v2 loop 契约 vs 仓库现状）

- 验证时间：2026-12-09 17:39（CST, UTC+8）；契约一致性复核 2026-12-09 傍晚补做
- 仓库：`/home/user/WorkBuddy/JLC/pcb-verify`
- commit before：`4794ef56e88e8eca85bedd1dcec4214f6aa02535`（HEAD 4794ef5，工作区干净）
- commit after：未提交（本包只做验证与结论，不落生产实现）
- 验证性质：临时副本实测，主仓库未改源码；三方案基线数字均为真实跑出，未估算。

## 1. 冲突点

- v2 loop 契约（外部口径，见 §7 原文）：finding 主键叫 `id`；L0 记录承严重度的字段是 `severity_l0`，取值四档枚举 `blocker / major / minor / info`；L0 记录**没有 `severity` 字段**（`severity` 只出现在 L1 review.out 的建议定级上）。
- 仓库现状：
  - `schemas/finding.schema.json`：主键 `finding_id`（pattern `^F[0-9]{6}$`），`severity` 枚举 `blocker / important / nit / pre_existing`，另有布尔字段 `pre_existing`。
  - `agents/validate.py`：v1 形态，`SEVERITY_RANK = {pre_existing:0, nit:1, important:2, blocker:3}`，不可变字段含 `finding_id`，L1 可写字段含 `severity / pre_existing`。
  - 仓内既有消费点全部按 v1 词表读写（见第 2 节）。

## 2. 消费点清单（文件 + 行号 + 字段）

逐行完整 dump 见 `runs/2026-12-09/wordlist-verify/consumers.txt`。下表按层汇总；行号对应当前 HEAD。

### 2.1 Schema

| 文件 | 行号 | 字段 / 取值 | 读/写 |
|---|---|---|---|
| schemas/finding.schema.json | 7 | `finding_id`（required） | 契约定义 |
| schemas/finding.schema.json | 14 | `finding_id`（pattern `^F[0-9]{6}$`） | 契约定义 |
| schemas/finding.schema.json | 112 | `severity` | 契约定义 |
| schemas/finding.schema.json | 114 | 枚举 `blocker/important/nit/pre_existing` | 契约定义 |
| schemas/finding.schema.json | 117 | `pre_existing`（boolean） | 契约定义 |
| schemas/verdict.schema.json | 71 | `finding_ids`（数组） | 契约定义 |
| schemas/verdict.schema.json | 82, 85 | `by_severity` | 契约定义 |
| schemas/verdict.schema.json | 88, 90–93 | `by_severity` 键 `blocker/important/nit/pre_existing` | 契约定义 |
| schemas/verdict.schema.json | 117 | `blocker` 计数 | 契约定义 |

### 2.2 Kernel

| 文件 | 行号 | 字段 / 取值 | 读/写 |
|---|---|---|---|
| kernel/findings.py | 162, 193–194 | `severity` | 写（构造 finding） |
| kernel/findings.py | 186, 215 | `finding_id`（空串占位 / 分配 `F000001`） | 写 |
| kernel/equivalence.py | 76–77, 130, 190 | `severity_floor` / `severity`（下限填充） | 读 policy / 写 finding |
| kernel/equivalence.py | 652 | `severity == "blocker"` | 读 |
| kernel/equivalence.py | 286, 321, 357, 394, 425, 430, 453, 492 | `finding_ids` | 写（verdict 列表） |
| kernel/cli.py | 87 | `by_severity` 键 `blocker/important/nit/pre_existing` | 写 |
| kernel/cli.py | 90–91, 104 | `severity`（默认 `important`，计数） | 读 |
| kernel/cli.py | 177 | `finding_id` | 读（打印） |
| kernel/policy.py | 140, 158, 193–194, 202 | `severity_floor` | 读 policy 配置 |

### 2.3 Agents

| 文件 | 行号 | 字段 / 取值 | 读/写 |
|---|---|---|---|
| agents/validate.py | 64 | `finding_id`（IMMUTABLE_FIELDS） | 读（不可变校验） |
| agents/validate.py | 71 | `severity / pre_existing`（L1_WRITABLE） | 读（白名单） |
| agents/validate.py | 57–60 | `SEVERITY_RANK`：`pre_existing/nit/important/blocker` | 读（升降级判定） |
| agents/validate.py | 143 | `finding_id`（prev 索引） | 读 |
| agents/validate.py | 169, 174, 181, 184 | `finding_id` | 读 |
| agents/validate.py | 205–207 | `severity` + `SEVERITY_RANK`（降级校验） | 读 |
| agents/validate.py | 217, 219 | `severity` 比对；`pre_existing is True` | 读 |
| agents/whitelist.yaml | 21–22 | `blocker/nit/pre_existing/severity` | 白名单提示（prose） |
| agents/attributor.md / ranker.md / fixer.md | 见 consumers.txt | `finding_id` / `severity` / `pre_existing` | 提示词示例与约束（prose） |

### 2.4 CLI

| 文件 | 行号 | 字段 / 取值 | 读/写 |
|---|---|---|---|
| cli/explain.py | 28–31 | `SEVERITY_RANK`：`nit/important/blocker` | 读（本地副本） |
| cli/explain.py | 137 | `severity_floor` | 读 policy |
| cli/explain.py | 228, 232 | `severity`（下限提升后写回） | 读 / 写 |
| cli/explain.py | 233 | `pre_existing = False` | 写 |
| cli/explain.py | 252, 265, 341, 346, 348 | `finding_id` | 读 |
| cli/explain.py | 290, 293 | `finding_id` / `severity` | 写（追加输出） |
| cli/pipeline.py | 175, 178, 584 | `finding_id` | 读 / 写 |
| cli/pipeline.py | 585 | `severity` | 读（打印） |
| cli/pipeline.py | 764 | `finding_id`（CLI help） | prose |
| cli/pcb_verify.py | 62 | `finding_id` / `severity` | 读（打印） |

### 2.5 Eval / 工具

| 文件 | 行号 | 字段 / 取值 | 读/写 |
|---|---|---|---|
| eval/run_all.py | 120 | `severity == "blocker"`（排序优先） | 读 |
| eval/run_all.py | 277, 278 | `finding_id` / `severity` | 读（打印） |
| eval/skill/score.py | 38 | L1_FIELDS `severity/pre_existing` | 读（白名单） |
| eval/skill/score.py | 99, 103, 182 | `severity` `blocker→nit` 坏例 | 读 / 构造 |
| eval/skill/score.py | 101, 138 | `finding_id` | 读 |
| eval/skill/sim_agent.py | 33 | L1_FIELDS `severity/pre_existing` | 读（白名单） |
| eval/skill/sim_agent.py | 73, 184–185 | `severity_floor` / `severity` 秩 | 读 |
| eval/skill/sim_agent.py | 87, 103, 109, 174, 177, 256, 295, 297 | `finding_id` / `severity` | 读 / 写 |
| eval/skill/run_variants.py | 64, 66, 86 | `finding_id` | 读 |
| eval/skill/run_variants.py | 67 | `severity` | 读 |
| eval/skill/tests/test_sim_agent.py | 22, 35, 48, 179, 190, 192 | `finding_id` | 构造 / 读 |
| eval/skill/tests/test_sim_agent.py | 31, 44, 68, 133, 143, 185 | `severity` / `severity_floor` | 构造 / 读 |
| eval/blind/sanitize.py | 229, 232 | `severity`（默认 `important`；`blocker/important` 集合） | 读 |
| eval/blind/score.py | 102, 104, 138, 162 | `severity` `blocker/important/nit` | 读 / 计数 |

### 2.6 Tests（构造 / 断言旧词表，行号见 consumers.txt）

`tests/test_agent_guard.py`、`tests/test_blind.py`、`tests/test_coverage.py`、`tests/test_design_review_power_clock.py`、`tests/test_design_review_prot_thermal_test.py`、`tests/test_design_review_rules.py`、`tests/test_equivalence.py`、`tests/test_findings.py`、`tests/test_pipeline.py`、`tests/test_pipeline_loop.py`、`tests/test_policy.py` 共 11 个文件构造或断言 `finding_id` / `severity` 旧枚举。

### 2.7 listed 目录之外的活体消费面（检索补充）

词边界全仓检索（排除 fixtures / runs / out / .tmp / data / experiments / .git）发现，除上述目录外只有 `design_review/` 仍在产旧枚举：

- `design_review/rules.json`：`default_severity` 用 `blocker / important / advisory`（行 7–20），`severity_order` 含 `advisory`（行 22）。
- `design_review/engine.py`：计数字典 `blocker / important / advisory`（行 295），`severity == "blocker"`（行 430）。
- `design_review/checks.py`、`checks_power_clock.py`、`report.py`：`severity` 沿用规则默认值。

> 注：`advisory` 既不在 v1 枚举（blocker/important/nit/pre_existing），也不在 v2 枚举（blocker/major/minor/info），是既有契约外第三档。

### 2.8 词表命中计数（listed 目录，词边界，排除 `__pycache__`）

| 词 | 命中数 |
|---|---|
| `finding_id` | 78 |
| `severity` | 134 |
| `blocker` | 78 |
| `important` | 29 |
| `nit` | 26 |
| `pre_existing` | 38 |

> 计数含提示词 prose / 注释 / 测试构造；纯代码运行期读点已在 2.2–2.5 逐行列出。子串 `nit` 在 `unit/init/kit` 等中的假命中已用词边界剔除。

## 3. 基线（主仓库 HEAD 4794ef5）

标准口径三条命令，原始输出存 `runs/2026-12-09/wordlist-verify/baseline/`：

| 命令 | 退出码 | 结果 |
|---|---|---|
| `python3 -m unittest discover -s tests -t .` | 0 | Ran 284 tests，OK |
| `python3 -m unittest discover -s tools/jlc/tests -t .` | 0 | Ran 43 tests，OK |
| `python3 eval/run_all.py` | 0 | PASS 6/6 |

## 4. 四方案实测（回归面）

临时副本位于 WSL `/mnt/d/Temp/v1/`（Windows `D:\Temp\v1\`）：`copyA`（方案 A）、`copyB`（方案 B）、`copyC`（方案 C）、`copyBprime`（方案 B′）、`copyPrist`（pristine 基准）。未建临时 git 分支；副本验完保留在上述位置，主仓库源码未被修改。

### 4.1 总览（回归面：既有基线红绿）

| 方案 | 改动文件 | 新增 / 删除行 | tests `-s tests` | tools/jlc/tests | eval | 契约一致性（见 §7） |
|---|---|---|---|---|---|---|
| A 全量迁移 v2 词表 | 38 | +178 / −178 | 首轮 282 绿 / 2 红（exit 1）；补第二轮后 284 绿（exit 0） | 43 绿（exit 0） | 6/6（exit 0） | 形式对齐，`advisory` 档悬空，未在本轮 schema 内复验 |
| B 旧词表 + 投影器 | 1（新增 `kernel/loop_export.py`） | +52 / −0 | 284 绿（exit 0） | 43 绿（exit 0） | 6/6（exit 0） | **不一致（FAIL）** |
| C 折中（旧词表 + flags + 派生字段） | 1（新增 `kernel/loop_export.py`） | +47 / −0 | 284 绿（exit 0） | 43 绿（exit 0） | 6/6（exit 0） | **不一致（FAIL），绿但契约不一致** |
| B′ 旧词表不动 + 契约投影器 | 1（新增 `kernel/loop_export.py`） | +51 / −0 | 284 绿（exit 0） | 43 绿（exit 0） | 6/6（exit 0） | **一致（PASS）** |

### 4.2 方案 A：全量迁移 v2 词表

改名映射：`finding_id → id`、`finding_ids → ids`；枚举 `important → major`、`nit → minor`、`pre_existing → info`；`blocker` 保持。

- 首轮覆盖目录：`schemas kernel agents cli tests eval cases tools/jlc policy`，共 33 文件，+149 / −149。
  - tests `-s tests`：Ran 284，FAILED（failures=2），exit 1；tools/jlc 43 OK；eval 6/6。
  - 失败用例全名：
    1. `tests.test_design_review_prot_thermal_test.TestProt01.test_negative_connector_without_protection_finding`
    2. `tests.test_design_review_prot_thermal_test.TestThm01.test_negative_power_device_no_vias_small_copper`
  - 两条报错同为 `AssertionError: 'important' != 'major'`：规则默认值在 `design_review/rules.json`，首轮未覆盖该目录，L1 产出仍是旧 `important`，而测试断言已被改名成 `major`。
- 第二轮把改名扩展到 `design_review/`（`checks.py`、`checks_power_clock.py`、`engine.py`、`report.py`、`rules.json`），总计 38 文件，+178 / −178；三基线全绿（284 OK / 43 OK / 6/6）。
- 残留问题：`design_review` 第三档 `advisory`（CLK-02、TEST-01、engine 计数字典）两套枚举都不收，方案 A 改名后仍悬空，需先定它到 v2 哪一档（或保留为契约外注释档）。
- 产物：`scheme-A.patch`、`scheme-A-files.txt`、`scheme-A-lines.txt`、`scheme-A/` 三条基线日志。

### 4.3 方案 B：旧词表 + 投影器（契约不一致）

旧 schema 一字不动；新增 `kernel/loop_export.py`，投影字段：`id`（←finding_id）、`severity_l0`（=旧原值）、`severity`（映射值 important→major / nit→minor / pre_existing→info / blocker→blocker）、`flags`（pre_existing 进 flags）。

实测回归：284 OK / 43 OK / 6/6，无既有测试破损；探针 `probe-b.log` 打印 v2 字段可读。

**契约判定（§7）：FAIL。** 两条硬伤：
1. 记录上出现 v2 L0 契约不允许的 `severity` 字段；
2. `severity_l0` 承的是旧原值（`important / nit / pre_existing`），不在 v2 四档枚举内。

### 4.4 方案 C：折中（旧词表 + flags + 派生字段，契约不一致）

旧 schema 一字不动；新增 `kernel/loop_export.py`，保留 `finding_id`，派生别名 `id`；`severity` 原值保留，另加 `severity_l0` 派生字段（同值）；`pre_existing` 既进 `flags` 也保留原布尔。

实测回归：284 OK / 43 OK / 6/6，无既有测试破损；探针 `probe-c.log` 打印旧枚举保留、别名可读。

**契约判定（§7）：FAIL。** 绿但契约不一致：记录上多出 `finding_id`、`severity`（pre_existing 条目还多出 `pre_existing` 布尔）；`severity_l0` 承旧原值越枚举；整条记录没有任何一个字段携带 v2 四档枚举值。

### 4.5 方案 B′：旧词表不动 + 契约投影器（契约一致）

旧 schema 一字不动；新增 `kernel/loop_export.py`，投影到 v2 findings.json 形态：

- `id` = `finding_id`
- `severity_l0` = 映射值：`blocker→blocker / important→major / nit→minor / pre_existing→info`
- `pre_existing`（布尔真或枚举值为 pre_existing）进 `flags: ["pre_existing"]`
- **不输出** `severity` 字段，也不保留 `finding_id` / `pre_existing` 布尔

实测回归：284 OK / 43 OK / 6/6，无既有测试破损；契约探针 `scheme-Bprime/contract-probe.log` 判定 **PASS**（§7）。新增模块 51 行，+51 / −0。

## 5. 下游到底读到哪套字段名（B / C / B′ 共同事实）

- B、C、B′ 三个方案都**没有改仓内任何既有消费点**：`kernel/cli.py`、`agents/validate.py`、`cli/explain.py`、`cli/pipeline.py`、`cli/pcb_verify.py`、`eval/run_all.py`、`eval/skill/*`、`eval/blind/*` 仍然按旧字段名 `finding_id` + 旧枚举 `severity`（blocker/important/nit/pre_existing）读写。
- 投影器是**新增 opt-in 模块**，当前没有任何既有调用方 import 它；只有主动调用 `project_findings` 的下游才能拿到投影形态。
- 能否让后面 7 个包（runner / 切片 / 投票 / 计票 / 越权 / 采样 / Rust 骨架）直读投影结果而不各自打补丁：
  - **B′：可以。** 投影结果字段集合就是 v2 允许集、`severity_l0` 承四档映射值；下游直读投影即可，映射规则只集中在 `kernel/loop_export.py` 一处，不需要各包自映射。
  - **B / C：不能。** 投影结果带契约外字段、`severity_l0` 越枚举；下游若直读会吃到不一致记录。若不换成共享契约投影，每个下游包仍需各自打映射补丁。

## 6. 推荐结论

**推荐方案 B′（旧词表不动 + 契约投影器）作为过渡处置；它是本轮唯一“契约一致 + 零回归”的方案。**

### 6.1 四方案横向对比（契约一致性 + 回归面 + 迁移成本）

| 方案 | 契约一致性 | 回归面（既有基线） | 迁移成本 | 下游 7 包直读 |
|---|---|---|---|---|
| A 全量迁移 | 形式对齐 v2 词表；`advisory` 第三档悬空，待决策 | 38 文件 +178/−178；首轮 2 红，补 `design_review/` 后全绿 | 高：schema / verdict / policy / design_review / tests / 旧快照全改，三处秩表需同步 | 可，但代价最大 |
| B | 不一致：多出 `severity`；`severity_l0` 承旧原值越枚举 | 零破损 284 / 43 / 6-6 | 低（+52） | 不能 |
| C | 不一致：多出 `finding_id` / `severity` / `pre_existing`；`severity_l0` 越枚举；无字段承 v2 枚举 | 零破损 284 / 43 / 6-6 | 低（+47） | 不能 |
| B′ | 一致：字段集合 = v2 允许集；`severity_l0` 承四档映射值；pre_existing 进 flags；无 `severity` / `finding_id` | 零破损 284 / 43 / 6-6 | 低（+51） | **能** |

### 6.2 依据（用实测数字）

1. 回归面：B / C / B′ 都是 1 个新模块（52 / 47 / 51 行），284 / 43 / 6-6 全绿，零既有测试破损；A 要动 38 文件、178/178，且首轮漏 `design_review/` 直接产生 2 条红。
2. 契约一致性：§7 探针下 B、C 均 FAIL（额外字段 + `severity_l0` 越枚举），只有 B′ PASS。284/43/6-6 全绿只证明“没回归”，不证明“契约一致”；B、C 属于绿但契约不一致，不能直接供 v2 下游消费。
3. 下游成本：B′ 把映射集中在一处共享投影，7 个包直读投影结果即可；B/C 不做共享契约投影，则每个包各需一个映射补丁。

### 6.3 遗留风险（B′）

- 投影器当前无既有调用方；需接入 L0 → 调度层的导出路径，否则仍是未使用模块。
- v2 §3.2 记录还要求 `view` 与 `loc {x_mm, y_mm, layer}`；B′ 暂保留 v1 的 `detector / layer / evidence`，`loc / view` 整形是后续跟进项。
- evidence 结构与 v2 示例不同（v1 `source_files / coordinates_mm` vs v2 `loc`）；本轮探针 schema 是手写最小子集，PASS 仅表示满足 §7 所列约束，不等于完整 v2 合规签发。
- `pre_existing` 只由 `flags` 承载；info 档在 v2 counts 里没有独立 flag 槽位。
- 长期若走 A（全量迁移），投影器退役；A 落地前仍需先决策 `advisory` 档归属、重基线旧 findings/verdict 快照、同步三处 `SEVERITY_RANK`。

## 7. 契约一致性验证

### 7.1 v2 契约原文（独立复核，未采信转述）

来源：`/mnt/d/Personal/JLC/pcb-verify-loop-plan-v2.md`（仓库外，只读未改）。

§3.2 findings.json（L0 → 调度层），行 338–349：

```json
"findings": [
  {
    "id": "F000001",
    "code": "MISSING_VIA",
    "view": "pwr",
    "severity_l0": "blocker",
    "loc": { "x_mm": 3.810, "y_mm": 2.032, "layer": "GTL" },
    "evidence": { "layer": "GTL", "net": "VCC", "nearest_via_mm": 1.28 },
    "fingerprint": "169783f1ba15253c"
  }
],
"counts": { "total": 1, "blocker": 1, "major": 0, "minor": 0, "info": 0 }
```

§3.3 review.packet（行 364–373）：

```json
"findings": [
  {
    "id": "F000001",
    "code": "MISSING_VIA",
    "severity_l0": "blocker",
    "loc": { "x_mm": 3.810, "y_mm": 2.032, "layer": "GTL" },
    "evidence": { "layer": "GTL", "net": "VCC", "nearest_via_mm": 1.28 }
  }
],
"allowed_severity": ["blocker", "major", "minor", "info"]
```

补充：`severity` 字段只出现在 L1 `review.out.<view>.json`（行 380：L1 单条只允许 `id / severity / rationale / fix / evidence_refs`；行 390 示例 `"severity": "blocker"`），是模型建议定级，不是 L0 记录字段。§4.1 越权表（行 535）：`SEVERITY_OUT_OF_ENUM` 判定 `severity` 不在 `blocker / major / minor / info` 四档内。

**复核结论：转述成立。** v2 L0 单条记录主键 `id`，承严重度的字段是 `severity_l0`（四档枚举），记录上没有 `severity`。

### 7.2 最小 v2 findings schema（探针用）

只用内置校验器（`kernel.findings.validate`）支持的关键字：`type / required / enum / pattern / additionalProperties / minItems / items / properties`；未使用 `$ref / allOf / oneOf / anyOf`。约束：

- `findings[].required` = `id / code / severity_l0 / evidence`；记录**不含** `severity`。
- `findings[].properties.severity_l0.enum` = `["blocker", "major", "minor", "info"]`。
- `findings[].properties.id.pattern` = `^F[0-9]{6}$`。
- `findings[].additionalProperties = false`（C 因多出 `severity / finding_id / pre_existing` 在此被拒，正是所需证据）。

### 7.3 探针结果（同一份 L0 findings，四种投影各校验一次）

L0 样本四条：`blocker / important / nit / pre_existing`（末条 `pre_existing=True`）。原始输出：`scheme-Bprime/contract-probe.log`。

| 投影 | schema 判定 | 首个 SchemaError（path + 原因） | 额外字段（additionalProperties 之外） | `severity_l0` 越枚举 |
|---|---|---|---|---|
| B | FAIL | `$.findings[0]: additional properties not allowed: ['severity']` | 四条均额外 `severity` | F000002=`important`、F000003=`nit`、F000004=`pre_existing` |
| C | FAIL | `$.findings[0]: additional properties not allowed: ['finding_id', 'severity']` | 四条额外 `finding_id`/`severity`；F000004 额外 `pre_existing` | F000002=`important`、F000003=`nit`、F000004=`pre_existing` |
| B′ | PASS | 无 | 无 | 无（`blocker / major / minor / info` 全部在枚举内） |

> 说明：探针 schema 是手写最小子集，仅覆盖 §7.2 所列约束；PASS 不等于完整 v2 合规签发，完整 v2 schema 仍待后续编写。
