# 盲测 pilot（2026-12-07）

本文件记录第一次隔离盲测的**实际执行**：谁跑了什么、看到了什么、评分如何、暴露了哪些缺陷。
协议与反泄漏清单见 `docs/blind-test.md`；包生成与评分工具见 `eval/blind/`。

## 1. 目的

回答一个问题：**把工具交给一个不知道答案的操作者，它会不会诚实地报「不知道」，以及它报出来的东西可不可信。**

本轮只做 4 个 case 的 pilot，不追求统计显著，只验证流程可跑、隔离有效、缺陷可见。

## 2. 方法

| 项 | 做法 |
|---|---|
| 隔离 | 每个 case 一个目录，只含 `skill/`（`git archive HEAD` 导出的 `SKILL.md kernel scripts schemas policy agents cli providers`）与 `package/`（sanitize 生成的盲包），外加空 `run/` |
| 盲键 | `key.json` 由 sanitize 在跑之前生成，移出 case 目录，放 `out/blind/_key/`（chmod 700），盲 agent 不可见 |
| 操作者 | 每个 case 派一个全新 agent，提示词只给 case 路径 + 产物要求 + 「不得读取目录外路径、不得联网、不得改 package」 |
| 判定 | 只认内核 JSON 产物，不认 agent 的自然语言结论；评分用 `python3 -m eval.blind.score` |
| 评分口径 | verdict 是否一致、expected code 是否命中（默认 0.1 mm 定位容差）、`clean=true` 时 blocker/important 计误报、exit code、耗时 |

评分器不替人解释：`clean=true` 的 case 里任何 blocker/important 都记 FP，哪怕它在 T2 标定里只是「待定」。

## 3. 结果总表

| case | 样本 | 输入 | 盲测 verdict | exit | findings | 评分 | 耗时 |
|---|---|---|---|---|---:|---|---|
| A | 294 官方 4 层板 | Mode A（网表 + 部分 pad-truth） | `not_equivalent` | 0 | 7 | **未通过**：verdict 与预期不符，strict FP=7 | 18.49 s |
| B | Ucamco coldfire（修复前） | Mode B（无网表无真值） | `blocked` | 3 | 1 | 通过但**内部是空解析**：0 铜层、三项计数假 pass | 0.001 s |
| C | blink M1 开路变异体 | Mode A（网表 + pad-truth） | `not_equivalent` | 0 | 3 | **通过**：`OPEN_CIRCUIT` 命中 @(1.270, 3.810) | 0.003 s |
| D | Ucamco coldfire（修复后） | Mode B | `unsupported` | 3 | 532 | **通过**：拒绝声称等价 | 9.55 s |

## 4. 逐 case 记录

### A. 294 官方板（真错候选）

- 盲包：4 个铜层 + 5 个非铜层 + 3 个钻孔文件，中性名 `L01..L09`，铜层身份只靠 `%TF.FileFunction`；随包给网表与 pad-truth。
- 盲测输出：`verdict=not_equivalent`、exit 0（observe）、blockers 3、findings 7：
  `DANGLING_TRACK` ×4、`MULTI_PIN_NET_COUNT_MISMATCH` ×1、`NET_SIZE_DISTRIBUTION_MISMATCH` ×1、`PAD_COUNT_MISMATCH` ×1。
- 与 T2 标定（`docs/official-board-findings.md`）逐条一致，code 与条数完全相同。
- 评分：key 预登记为 `clean=true / equivalent`（严格口径：先把这块板当干净板），实际 7 条全部计入 FP，`passed=false`。
- 解读：**盲跑复现了基线，但 7 条一条都没被证明为真**。按 T2 口径它们是「待定」；按「板子本该干净」的严格口径就是 7 条误报。两个数字都要看，不能只报后一个。
- 附带发现：包里的 `pad-truth.json` 声明 `padCount=719`，`pads` 数组实际只有 8 条 —— 即 Mode A 的逐盘归属只覆盖 8 个焊盘，而 manifest 与 checks 里没有任何覆盖率提示。

### B. Ucamco coldfire（负样本，修复前）

- 输入：15 个 Gerber，无网表、无 pad-truth、无 `Drill_*.DRL`。
- 盲测输出：`blocked` / exit 3 / 1 条 `AMBIGUOUS_NET_MAPPING`，看起来「正确地拒绝了」。
- 但盲 agent 自己做了只读探针，发现：`layers=[]`、`drills=0`、`pads=0`，而 `pad_count`、`multi_pin_net_count`、`net_size_distribution` 三项都显示 **pass**（0==0、null==null）。
- 根因两条：
  1. sanitize 只按文件名判角色，把 4 个 `Copper,...` 层写成 `role=other`，内核按 role 路由时整组丢进 other，铜层分类函数根本没被调用；
  2. 内核没有「空解析」护栏，0 个焊盘也能让计数检查判 pass，`blocked` 只是被 Mode B 分支顺手兜住。
- 这是本轮盲测最重要的产出：**一个被清空的包能拿到三项 pass。**

### C. blink M1 开路变异体（正样本）

- 盲包：2 层板，中性名，随包给网表与 pad-truth。
- 盲测输出：`verdict=not_equivalent`、3 条 findings：`OPEN_CIRCUIT` @(1.270, 3.810)、外加 `MULTI_PIN_NET_COUNT_MISMATCH` 与 `NET_SIZE_DISTRIBUTION_MISMATCH` 两条计数级联（开路把 `CTRL` 网络拆成两组，计数检查跟着报）。
- 评分：code 1/1 命中、定位 1/1 在 0.1 mm 内、FP=0，`passed=true`。
- 解读：定位链是可信的；但一条物理开路会外带两条计数类 finding，报告读者需要知道这是级联而非独立缺陷。

### D. Ucamco coldfire（负样本，修复后）

- 修复内容：sanitize 改读 `%TF.FileFunction`（`fc7f52e`）；内核 manifest 角色容错 + 空解析护栏（`0328df9`）。
- 盲测输出：`verdict=unsupported`、exit 3、532 条 findings：
  `MISSING_VIA` 526、`INTERNAL_ERROR` 2、`AMBIGUOUS_NET_MAPPING` 1、`MULTI_PIN_NET_COUNT_MISMATCH` 1、`NET_SIZE_DISTRIBUTION_MISMATCH` 1、`PAD_COUNT_MISMATCH` 1。
- 评分：verdict 与 exit 均符合预期，`passed=true`（key 预期 `unsupported`，因为这块样本本来就超出当前能力）。
- 诚实性：工具拒绝声称等价，`unsupported` + exit 3 正确；但 532 条 findings 里绝大部分不是板子的问题：
  - 526 条 `MISSING_VIA` 来自「钻孔输入没被消费」——Ucamco 的 PTH/NPTH 是 Gerber 图（`%TF.FileFunction,Plated,...`），内核只认 `Drill_*.DRL`，于是每个过孔都被判「缺孔」；
  - 2 条 `INTERNAL_ERROR` 来自 `%AMRoundRect*` 多行光圈宏解析失败，**整张铜层被丢弃**（L04、L12），只剩 2 层参与重建。
- 这两条是本轮暴露的最严重的解析缺陷：一个主流 KiCad 导出就可能踩到。

## 5. 盲测暴露的缺陷与处置

| # | 缺陷 | 严重度 | 处置 |
|---|---|---|---|
| 1 | sanitize 只按文件名判层角色，Ucamco 铜层被写成 `other` | 高 | **已修** `fc7f52e`：改读 `%TF.FileFunction`，角色词表收敛为内核取值 |
| 2 | 空解析（0 铜层/0 焊盘）下三项计数检查判 pass | 高 | **已修** `0328df9`：空解析 → blocked/exit 3、计数改 unverified、notes 留痕 |
| 3 | sanitize 对空源静默产出空包 | 中 | **已修** `c2a9d1a`：空源/空包/缺失引用文件直接退出 2，不落产物 |
| 4 | `%AM` 多行宏（RoundRect）解析失败 → 整张铜层丢弃 | **高（未修）** | 记为 P0 下一步；当前以 `INTERNAL_ERROR` + `parse-error` 暴露，未静默 |
| 5 | Gerber 形式钻孔（`Plated/NonPlated`）不被消费 | **高（未修）** | 记为 P0 下一步；当前会产大量 `MISSING_VIA` 误报 |
| 6 | Mode B 下计数类检查仍按 0 vs N 判 fail | 中（未修） | 应像映射/归属一样降级为 unverified |
| 7 | pad-truth 覆盖率（声明 719 / 实际 8）无提示 | 中（未修） | Mode A 名义全板，实际只核 8 盘 |
| 8 | `checks[].finding_ids` 恒空、manifest inputs 缺 Gerber 哈希、outputs 未登记自身、pad-truth 重复登记 | 低 | 记录，暂不修 |

## 6. 隔离与泄漏检查

- 每个 case 目录在开跑前只有 `skill/`、`package/`、空 `run/`；跑完由检查脚本确认 `package/` 文件数与 mtime 未变（A、C 自查，D 自查）。
- skill 由 `git archive HEAD` 导出，不含 `docs/ eval/ fixtures/ tests/ .git`，因此不会带出标定报告、期望值或盲键。
- 盲键在 `out/blind/_key/`（700），提示词明确禁止访问；4 个 agent 的 notes 均自述未越界，未联网。
- 一个真实泄漏面仍然存在：`sanitize.py` 保留了源包的 `%TF.FileFunction` 与 `%TF.FilePolarity`（层身份需要），但已剥除 `GenerationSoftware` / `CreationDate` / `ProjectId` 等可追溯源工程的属性。
- 本轮 A、B、C 三个 case 的 `run/` 目录落在 3.9 G 的 tmpfs 上，会话清理后原始 JSON 不在了，表中数字来自当时的评分输出；D 的产物保留在 `out/blind/case-b4/run/`。

## 7. 耗时

| case | 内核耗时 | 操作员墙钟（约） |
|---|---:|---:|
| A | 18.49 s | 10 min |
| B | 1.09 ms | 19 min |
| C | 2.80 ms | 9 min |
| D | 9.55 s | 9 min |

操作员时间主要花在环境适配上（PowerShell → WSL 的引号与 `python3 -c` 传参），不是核验本身。这是真实的可用性成本：SKILL.md 假设 bash，而本机 Bash 工具被禁用。

## 8. 结论

1. **隔离可行**：三个盲 agent 在不知道期望值的前提下，分别复现了 294 的 7 条基线、命中了 M1 的开路并定位到 0.1 mm 内、对无真值样本正确拒绝声称等价。
2. **盲测值回票价**：一轮 4 个 case 抓到 3 个真实缺陷，其中 2 个会让工具「假装通过」（空解析判 pass、空包成功生成）。这类缺陷靠自测和回归是看不出来的。
3. **精度没有变**：294 的 7 条仍然 0 条被证明为真，precision 仍是 0.000。盲测证明的是「稳定复现」，不是「判得对」。
4. **样本量不足以下统计结论**：4 个 case、3 个来源，且其中 2 个是自制夹具/公开测试文件。下一步要拿真实带网表的板子扩样本。
5. **最该先修的两件事**：`%AM` 宏解析（会丢整层铜）与 Gerber 形式钻孔（会产系统性缺孔误报）。在这两条修掉之前，任何「支持 KiCad 导出」的说法都不成立。
