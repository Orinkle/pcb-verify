# 实验登记表（2026-12-07 优化轮）

> 生成时间：2026-12-07T17:34:17+08:00｜快照生成时 HEAD：`ba2657a`
> 状态口径：`pending` 未开工；`running` 进行中；`blocked` 受阻（如实记录原因，不伪造通过）；`done` 收口。
> 本表由 P0 数据/骨架包初始化；各包开工 / 收口时回填 commit 与结果路径。

## 基线产物

| 产物 | 路径 | 状态 | 备注 |
| --- | --- | --- | --- |
| 只读快照 | `data/snapshots/2026-12-07/` | done | 96 个文件；`manifest.json` SHA256 `68887a2ef612e732fcd924f56205ac1d1f96da8fee94dbc3a37ed91a035d6feb`；之后不得修改 |
| 294 基线复跑 | `runs/2026-12-07/P0/baseline-294/` | done | 7 findings（DANGLING_TRACK×4 / MULTI_PIN_NET_COUNT_MISMATCH×1 / NET_SIZE_DISTRIBUTION_MISMATCH×1 / PAD_COUNT_MISMATCH×1），18.19s / 52.875MB；主树 unittest 红见 `experiments/2026-12-07/README.md` 基线一节 |

## 实验登记

| 实验号 | owner | 状态 | commit before | commit after | 结果路径 | 备注 |
| --- | --- | --- | --- | --- | --- | --- |
| E01 | P1 | done（mock 闭环；真实 CLI `blocked`） | `ba2657a` | `61fb066`、`c21e945`、`d571280`、`0f6d530`、`74806c5` | `experiments/2026-12-07/E01-jlc-adapter/` | 适配层契约在 mock 信封下闭环：12/12 单测通过，缺件 / invoke 失败 / 超时三类分支非 0 退出，会话在 finally 关闭；真实 `lceda-pro` 未安装 / 不在 PATH，**未从 `.eprj3` 真实导出过**。 |
| E02 | P2 | done | `ba2657a` | `106299f`、`e5e663b`、`5d440fe` | `experiments/2026-12-07/E02-kernel-p0/` | 修复 `%AM` 多行宏与 Gerber 形式钻孔后：Ucamco 4 铜层 / 2656 pads / 523 drills，`MISSING_VIA` 526→3；294 仍 7 条不回退；当时单测 188 OK。 |
| E03 | P3 | done | `ba2657a` | `f474a53`、`624b170`、`86b198a`、`14a6605` | `experiments/2026-12-07/E03-truth-coverage/` | 覆盖率不足独立产出 `PAD_TRUTH_COVERAGE` blocker（declared 719 / actual 8 / ratio 0.011127）；无真值场景三项计数降级 `unverified`，消除 0 vs N 误报。 |
| E04 | P4 | done | `0f6d530` | `0bd94b4`、`0ef572e`、`36e0a96`、`d684348` | `experiments/2026-12-07/E04-skill-variants/` | 2 case × 5 变体离线契约符合性全过（schema 过 / 越权率 0 / 降级拒绝 / rubric 5）；属模拟 agent 契约测试，不是模型评测。 |
| E05 | P5 | done | `14a6605` | `00c5f78`、`ee901d1` | `experiments/2026-12-07/E05-parallel-blind/` | 3 case × 5 变体 × 2 轮 30/30 通过；v4 最省（tokens 948.50）、v1 最贵（2902.43）、v0=v2（2679.17）、v3 略高（2689.67）；两轮确定性产物字节一致。 |

## Agent 清理

> 本轮 6 个执行 subagent 任务均已完成，产物已入库（本地 commit，未 push）；终止会话不影响已落盘文件。

| 包 / 角色 | 职责 | 保留产物 |
| --- | --- | --- |
| P0 数据 / 骨架 | 只读快照、E01–E05 骨架、registry 初始化、294 基线复跑 | `data/snapshots/2026-12-07/`、`experiments/2026-12-07/` 骨架、`runs/2026-12-07/P0/baseline-294/`、`docs/registry.md` |
| P1 adapter | `tools/jlc/` 适配层骨架、mock 信封测试、jlc-cli 研究笔记 | `tools/jlc/`、`docs/research/jlc-cli.md`、E01 实验记录 |
| P2 kernel P0 | `%AM` 多行宏解析、Gerber 形式钻孔消费 | `kernel/gerber.py`、`kernel/gerber_drill.py`、`kernel/package.py`、相关 `tests/test_gerber*.py`；E02 实验记录 |
| P3 真值 / 语义 | pad-truth 覆盖率留痕与 coverage finding、Mode B 无真值计数降级 | `kernel/equivalence.py`、`kernel/model.py`、`tests/test_coverage.py`；E03 实验记录 |
| P4 skill 变体 | v0–v4 变体与 router、`eval/skill/` 评测器、研究笔记 | `skills/pcb-verify-v0..v4/`、`skills/router.py`、`eval/skill/`、E04 实验记录 |
| P5 并行盲测 | case × 变体 × 2 轮隔离盲测、长表指标与对比报告 | `runs/2026-12-07/E05/`、`experiments/2026-12-07/E05-parallel-blind/`、`docs/blind-variants-report.md` |

清理口径：本轮未删除任何文件；各 subagent 会话结束后，以上产物与 commit 仍保留在本地仓库，后续收口由主线程统一核对，不依赖会话存活。

## Agent 清理（2026-12-07 D02）

> D02 L1 设计评估轮次的 subagent 清理记录；本节为末尾追加，未改动上方既有段落。
> 状态口径沿用表头：`done` 收口；`running` 进行中（结果回填并核对后由主控改 done）。

| agent 名 | 角色 | 状态 | 清理原因 | 保留产物 |
| --- | --- | --- | --- | --- |
| KB-A | 厂商 / DFM 来源卡 | done | 已完成并入库，产物在 git，subagent 终止后可由 commit 复现 | `knowledge/sources/`：11 张厂商 / DFM / IPC 卡（commit `02f62d5`）+ 补卡 3 张（commit `7e0fddb`） |
| KB-B | 器件 / EDA / 工具来源卡 | done | 已完成并入库，产物在 git，subagent 终止后可由 commit 复现 | `knowledge/sources/`：17 张器件 / EDA / 工具卡（commit `92d45a3`）；规则映射 `knowledge/rules/` 与索引 `knowledge/index.md` 在工作区待随后续 commit 入库 |
| Profiles | 板厂能力 profile | done | 已完成并入库，产物在 git，subagent 终止后可由 commit 复现 | `profiles/README.md`、`profiles/jlc-2026-11.json`、`profiles/pcbway-2026-11.json`（commit `7878ef6`） |
| Engine | L1 设计审查引擎 | done | 已完成并入库，产物在 git，subagent 终止后可由 commit 复现 | `design_review/`：5 个 py（commit `e59ea2a`、补丁 `b561137`）；规则契约 `design_review/rules.json`、`design_review/profile.schema.json`（commit `1806c65`）；L1 单测 `tests/test_design_review_rules.py` 在工作区待入库 |
| Docs | 范围与验证文档 | done | 已完成并入库，产物在 git，subagent 终止后可由 commit 复现 | `docs/research/design-review-scope.md`、`docs/research/design-review-validation.md`（commit `fb6c2a2`）；本轮日志 `docs/devlog/2026-12-07-D02.md` |
| D02测试与跑板 | 四块板冒烟与跑板记录 | running | 并行测试包进行中；产物路径已预留，结果回填并核对后由主控改 done | `runs/2026-12-07/D02-smoke/<name>/review.json`、`docs/research/design-review-runs-2026-12-07.md`（待测试包写入） |

清理口径：本轮未删除任何文件；除标注「工作区待入库」的条目外，以上产物与 commit 均保留在本地仓库（未 push），subagent 终止后可由 commit 复现，不依赖会话存活。
## Agent 终止（2026-12-07 20:22 暂停）

> 用户 20:22 要求立即暂停本批次，不再等 21:45；以下 subagent 全部终止。产物已入库（未 push），终止后可由 commit 复现。

| agent 名 | 角色 | 终止时状态 | 清理原因 | 保留产物 |
| --- | --- | --- | --- | --- |
| KB-A 厂商DFM卡 | 厂商 / DFM / IPC 来源卡 | done → terminated | 已完成入库，暂停时统一清理 | `knowledge/sources/` 11 张（`02f62d5`）+ 补卡 3 张（`7e0fddb`） |
| KB-B 器件EDA卡 | 器件 / EDA / 工具来源卡 | done → terminated | 同上 | `knowledge/sources/` 17 张（`92d45a3`） |
| Profiles 板厂能力 | JLC / PCBWay profile | done → terminated | 同上 | `profiles/` 3 文件（`7878ef6`） |
| Engine 设计审查 | `design_review/` 引擎 | done → terminated | 同上 | `design_review/` 5 个 py（`e59ea2a` + `b561137`） |
| Docs 范围与验证 | 范围 / 验证文档 | done → terminated | 同上 | `docs/research/design-review-scope.md`、`design-review-validation.md`（`fb6c2a2`） |
| D02测试与跑板 | 14 条规则单测 + 四块板冒烟 | running → cancelled | 用户要求暂停；文件已落盘并核对（207 tests OK、eval 5/5） | `tests/test_design_review_rules.py`、`runs/2026-12-07/D02-smoke/`、`docs/research/design-review-runs-2026-12-07.md`（`6abccac`） |
| D02开发日志与registry | devlog 六栏 + 清理记录 | running → cancelled | 提交 `4fd9ee0` 已完成，暂停时终止 | `docs/devlog/2026-12-07-D02.md`、见本文件末尾「Agent 终止」节 |

补充说明：
- 上表第 6 行在原表中状态为 `running`；实际产物在终止前已全部写入并核对，故以 `6abccac` 入库，状态更新为 `cancelled（产物已入库）`。
- 本轮共终止 7 个 subagent；未删除任何文件；未 push。

## Agent ID 对照（2026-12-09 D03）

> 因跨批次出现重名（L1 批次的 `S1` 与生态批次的 `S1` 不是同一个包），本节固定唯一 ID。
> **别名规则**：生态对齐批次里 `S1` 只指 `.eprj3` 摄取；L1/DFM 的旧 `S1` 记作 `S1-legacy`。以后新包用 `E1/E2…` 或 `S1A/S1B`，不复用 `S1`。

| agent_id | 编号 | 任务 | 状态 | 产物 | 终止/保留原因 |
|---|---|---|---|---|---|
| `s_000x3Bnpxvf` | S1-legacy | L1 DFM-01 口径 + DFM-02 线距 | cancelled（12:20 重新收敛） | `design_review/checks.py`、`tests/test_design_review_dfm.py`、`docs/research/dfm01-via-vs-pth-2026-12-09.md`、`runs/2026-12-09/D03-dfm*`（`917b310`） | L1 暂停，WIP 封存；口径未收口 |
| `s_000x3BnpPr0` | S2-legacy | L1 PWR/CLK handler | done | `checks_power_clock.py`、`tests/test_design_review_power_clock.py`、`runs/2026-12-09/D03-power`（`917b310`） | 完成入库，统一清理 |
| `s_000x3Bn3eqo` | S3-legacy | L1 PROT/THM/TEST handler | done | `checks_prot_thermal_test.py`、`tests/test_design_review_prot_thermal_test.py`、`runs/2026-12-09/D03-prot`（`917b310`） | 完成入库，统一清理 |
| `s_000x3BneRZx` | S4-legacy | L1 校准集盘点 | done | `calibration/`（`917b310`） | 完成入库，统一清理 |
| `s_000xedX5biF` | S0 | 生态 CLI 侦察 | done | `docs/research/jlc-cli-probe.md`（`f12bfcb` + `ea6e7cc` 改 `cli_available`/真实导出 smoke） | 结论已由 `blocked_pending_update` 更新为 `cli_available`（4.1.126 实测）；保留待命 |
| `s_000xedXgsQO` | S1 | `.eprj3` 摄取 | done | `tools/jlc/eprj3.py`、`tests/test_jlc_eprj3.py`、`docs/research/eprj3-ingest-2026-12-09.md`（`c6d676a`） | 完成入库，统一清理 |
| `s_000xedXteep` | S2 | CLI adapter 硬化 | done | `tools/jlc/cli.py`、`tools/jlc/tests/test_jlc.py`、`docs/research/cli-adapter-hardening-2026-12-09.md`（`c6d676a`） | 完成入库，统一清理 |
| `s_000xedX71Ok` | S3 | 对齐契约与报告 | done | `tools/jlc/alignment.py`、`schemas/alignment-report.schema.json`、`runs/2026-12-09/D03-align`（`f12bfcb`） | 已改判 `blocked_by_truth`，完成 |
| `s_000xG5Ji8Io` | S4 | 端到端与文档 | done | `docs/research/ecosystem-alignment-2026-12-09.md`（132 行，`ea6e7cc` verified_export）、`runs/2026-12-09/D03-e2e`、`runs/2026-12-09/D03-cli` | 完成入库；用户指定**唯一保留**的 subagent |
| `s_000xG5Jglgb` | C1 | CLI 社区线索 | done | `docs/research/community-jlc-cli.md`（`f12bfcb`） | 60 分钟收口，完成 |
| `s_000xG5Jt0oj` | C2 | DFM 翻车案例 | done | `docs/research/community-dfm-cases.md`（`f12bfcb`） | 60 分钟收口，完成 |
| `s_000xGsukvVX` | S5 | 架构可视化 | cancelled（11:01 暂停） | 首批草稿未入库，作废 | 提前画会画未验证内容，按令重做 |
| `s_000xrHrrJyX` | S5（重派） | 真实状态架构图 | done | `docs/diagrams/pcb-verify-architecture.html`（212 行）、`docs/diagrams/pcb-verify-architecture.png`、`D:\Personal\JLC\pcb-verify-architecture.png`（1600×835，sha256 `a96e5588…c54f4`） | S4+S6 完成后启动；已按 verified/partial/mock/blocked/backlog 标注 |
| `s_000xGsuZqTB` | S6 | 只读 QA 审计 | done | `docs/research/d03-qa-audit.md`（59 行，`bdd2096`） | 只读审计完成：代码/报告/schema 无硬错误，仅文档标签与历史计数滞后；保留待命 |

补充：D02 的 subagent（`s_000M5Oy*`）已在 2026-12-07 的「Agent 终止」节登记，本节不重复。

### 测试计数（唯一现行口径，2026-12-09 11:30 实跑）

| 命令 | 结果 |
| --- | --- |
| `python3 -m unittest discover -s tests` | **256 OK** |
| `python3 -m unittest discover -s tools/jlc/tests -t .` | **26 OK** |
| `python3 eval/run_all.py` | **PASS 5/5** |

> 历史快照：207（D02 基线）、247（`917b310` L1 封存）、273（`c6d676a` CLI 硬化文档）、24→26（`tools/jlc/tests` 本次新增 9 个对齐用例后的复核）。引用旧数字时须注明时点，不得作为当前计数。

### 收口清理（2026-12-09 12:35，最终）

- **结果：活跃 subagent = 0**，只保留 organizer 本体；产物一个未删，均在库内。
- 终止调用全部返回 `no_task` / `already_done`（任务早已结束、无运行中 task 可拆），即已无执行占用；下表按编号记录 agent_id / 状态 / 产物 / 终止原因。

| 编号 | agent_id | 终止时状态 | 产物（均在库） | 终止原因 |
|---|---|---|---|---|
| S1-legacy | `s_000x3Bnpxvf` | done（WIP 封存） | `design_review/checks.py`、`test_design_review_dfm.py`、`dfm01-via-vs-pth-2026-12-09.md`（`917b310`） | L1 转 backlog，不再推进 |
| S2-legacy | `s_000x3BnpPr0` | done | `checks_power_clock.py`、`runs/2026-12-09/D03-power`（`917b310`） | 同上 |
| S3-legacy | `s_000x3Bn3eqo` | done | `checks_prot_thermal_test.py`、`runs/2026-12-09/D03-prot`（`917b310`） | 同上 |
| S4-legacy | `s_000x3BneRZx` | done | `calibration/`（`917b310`） | 同上 |
| S0 | `s_000xedX5biF` | done | `jlc-cli-probe.md`（`ea6e7cc` 改 `cli_available`） | 收口完成，清空 |
| S1 | `s_000xedXgsQO` | done | `tools/jlc/eprj3.py`、`test_jlc_eprj3.py`（`c6d676a`） | 收口完成，清空 |
| S2 | `s_000xedXteep` | done | `tools/jlc/cli.py`、`test_jlc.py`（`c6d676a`） | 收口完成，清空 |
| S3 | `s_000xedX71Ok` | done | `tools/jlc/alignment.py`、`schemas/alignment-report.schema.json`（`f12bfcb`） | 收口完成，清空 |
| S4 | `s_000xG5Ji8Io` | done | `ecosystem-alignment-2026-12-09.md`（132 行，`ea6e7cc`） | 收口完成，清空 |
| C1 | `s_000xG5Jglgb` | done | `community-jlc-cli.md`（`f12bfcb`，`f114cf7` 加状态注） | 线索收口，清空 |
| C2 | `s_000xG5Jt0oj` | done | `community-dfm-cases.md`（`ffe18db`） | 线索收口，清空 |
| S5-旧 | `s_000xGsukvVX` | cancelled（11:01） | 草稿未入库，作废 | 提前画会画未验证内容 |
| S5 | `s_000xrHrrJyX` | done | `docs/diagrams/pcb-verify-architecture.{html,png}`（`9df7229`） | 交付完成，清空 |
| S6 | `s_000xGsuZqTB` | done | `d03-qa-audit.md`（`bdd2096` + 二轮复核） | 审计完成，清空 |

- **环境收尾**：`lceda-pro` 无残留进程；`lceda-pro session list` → `{"ok":true,"value":[]}`，无 headless 会话需 close；下载与安装任务已结束，无后台任务挂起。

## 2026-12-09 第二轮：六步 runner 与 3 个验收 case

> 接续开发轮次，产物在本地，**未 push**。远端 `origin/main` 仍为 `8a42b0e`（2026-12-04），本地领先 99 个提交。

| 提交 | 内容 |
|---|---|
| `c65d248` | `feat(cli)`：`cli/pipeline.py` 六步 runner、`cli/explain.py` 解释层、`cli/pcb_verify.py` 加 `run` 子命令并修 `verify/run` 抓不到 `--package` 的既有 bug、`tests/test_pipeline.py` 19 例 |
| `fe3f13e` | `feat(cases)`：`cases/{baseline,M3_missing_via,294_blocked_by_truth}.yaml`、`cases/README.md`、`scripts/run-pipeline.sh`、`scripts/run-cases.sh` |
| `0c60bee` | `docs`：README 状态与「六步流水线」节、`docs/research/pipeline-runner-2026-12-09.md`、`docs/devlog/2026-12-09-main.md` |

- **基线复核**：`tests` 275 OK（256 + 19）、`tools/jlc/tests` 26 OK、`eval/run_all.py` 5/5。
- **case 实测**：设 `PCB_VERIFY_OFFICIAL` → `PASS 3 FAIL 0 SKIP 0`（`equivalent` / `defect` + `MISSING_VIA` / `blocked_by_truth`）；不设 → `PASS 2 FAIL 0 SKIP 1`。
- **真实导出证据**：客户端 4.1.126、`runs/2026-12-09/D03-cli/blink` 18 个产物、session 正常关闭；真实包原样过 L0 判 `equivalent`、findings 0。
- **未验证项**：`--explain model` 仅过 MockProvider，未接真实 DeepSeek；runner 只跑 round 1；变异体未在真实导出包上验证；294 未用 CLI 重导 pad-truth。
- **README 口径收口**：开头「多智能体 / 100% 等价 / 无条件阻塞」已改为「可判定子集 + 真值覆盖 + enforce 才阻断」，与 `policy.verify.mode: observe` 对齐。

### 本轮编排（进行中）

- 编排器 `o_000xgHmROjt`（「补齐核验证据链」），4 个 worktree 分包：`wt-p0-mut`（M3 移植真实导出包）、`wt-align`（alignment 三个 unknown）、`wt-loop`（round 2/3 + `--diff-only`）、`wt-294`（294 解析与性能基线）。
- 已下发约束：每包 40 轮内须交出可验收工件；L0 不参与投票；不加 confidence 字段；不新建 `reviewers/`、`aggregate`；不碰 README / registry / devlog / demo。
- 进度以提交与测试结果为准，不以编排器日志中的百分比为准。

## 2026-12-09 第三轮：loop 第一批（V1 词表验证 + D1 KiCad 实测）

> 依据：`D:\Personal\JLC\pcb-verify-dispatch-plan.md` 的 W1 批次，经用户三条拍板改动后执行——
> ① 不接受 C1 的默认裁决，改由 V1 先实测再定处置；② D1 不用 icebreaker，改为联网下载真实 `.kicad_pcb` 实跑；③ L1/L2/M1 只交接口、真实运行归首跑。
> commit before `4794ef5`，commit after 未提交（本轮不 push）。两个并发包写不同路径，`docs/devlog` 与 `docs/registry` 由组织者统一合并。

| 实验号 | owner | 状态 | commit before | commit after | 结果路径 | 备注 |
|---|---|---|---|---|---|---|
| V1 | organizer-V1 | 完成（推荐 B′） | `4794ef5` | 未提交 | `docs/research/wordlist-conflict-verify.md`；`runs/2026-12-09/wordlist-verify/` | 四方案实测：A 全量迁移 38 文件 +178/−178（首轮 2 红，补 `design_review/` 后全绿）；B +52、C +47、B′ +51；B/C/B′ 回归 284/43/6-6 全绿零破损。契约一致性探针（手写最小 v2 schema，内置校验器）：**B FAIL / C FAIL / B′ PASS**。结论：B′ 是唯一"契约一致 + 零回归"方案——旧词表不动，投影器把映射落在 `severity_l0` 四档、`pre_existing` 进 `flags`、不输出 `severity`。遗留：投影器尚无调用方，`view`/`loc` 整形未做。 |
| D1 | organizer-D1 | 完成（成立但有前提） | `4794ef5` | 未提交 | `docs/research/kicad-source-probe.md`；`runs/2026-12-09/kicad-source/`；暂存 `/mnt/d/Temp/d1/staging/` | 真实工程 `esp-rs/esp-rust-board` @ `efe1e8a`（CERN-OHL-P v2），`kicad-cli` 10.0.7 `pcb export ipcd356` 退出 0、stderr 空。本板 456 记录 = 240 组件焊盘 + 216 过孔；真实网络 426/456 = 93.42%（组件口径 210/240 = 87.50%）；无网 30 = 28 `unconnected-*` 别名 + 2 `N/C`，均显式写出不丢弃。对照现真值 141/28（19.86%）/113 空。前提：decimil 单位、Y 翻转、80 列定宽、net 名需先解析 `P NNAME` 别名；裸板不需 `.kicad_pro`。**本次板不是项目板，覆盖率不外推。** |

## 2026-12-09 第四轮：嘉立创生态对齐（四通道调研 + 多 agent 辩论 + 第二批方案）

> 依据：用户指令「嘉立创 CLI 和 eprj3 生态也要对齐，比赛主要是嘉立创的」，以及「第二批方案先继续集思广益、联网多通道调研、增设多 agent 辩论环节」。
> 本轮**只出调研 + 辩论 + 方案，不派发开发任务**；未改仓库任何代码文件，未执行 L0 代码，未碰 `C:\Users\Li0N\Documents\LCEDA-Pro`，未 push。
> 调研按用户约束「并行 2 个 subagent、最多 2 并发」分两批（A+B → C+D）；辩论为串行三轮（双方开场并行 → 交叉反驳并行 → 独立裁判）。
> 组织者另做独立实测，不复用子 agent 结论，底稿见 `D:\Personal\JLC\research\_channels\00-organizer-measured-facts.md`。

| 实验号 | owner | 状态 | commit before | commit after | 结果路径 | 备注 |
|---|---|---|---|---|---|---|
| A | organizer-A | 完成 | `4794ef5` | 未提交（只写 `D:\Personal\JLC` 与 `D:\Temp`） | `D:\Personal\JLC\research\_channels\A-lceda-cli-capability.md`；原始输出 `D:\Temp\chanA\raw\`、`D:\Temp\chanA\exportA\` | lceda-pro 4.1.126.e878aa07 真机实测。headless 打开 blink 成功（session `da37ccd5…`、`headless:true`、RC=0），复现导出 `ok:true` / 10.5 s / zip 14 条目含 `FlyingProbeTesting.json`，与 D03 产物比对文本类 SAME、GTL/DRL 差异仅时间戳与未使用光圈。**决定性否定：无 `.eprj3` 时 CLI 给不出逐焊盘+网络**（`open` 类型枚举、无会话 `NEED_SESSION` RC=2、导入枚举不含生产包、图元遍历只作用当前文档）。`format validate` 非 E/D 校验器且 RC 恒 0。`getPadsFile` 是 PADS CAD 格式，**不是**焊盘数据表。未测出：MCP 握手、IPC-D-356A/2581C/ODB++ 实跑字段。 |
| B | organizer-B | 完成 | `4794ef5` | 未提交 | `D:\Personal\JLC\research\_channels\B-eprj3-schema-and-validators.md`；篡改副本 `D:\Temp\chanB\` | 结论：**抄码表自实现**（不整包依赖、也不弃用）。`easyeda/easyeda-eprj3-skill` MIT / v2.2.11 / HEAD `acb1ed3` / **2026-11-22**（提示写 11-24 已纠正）/ 149 stars / Node≥18 / 零依赖；本地快照 `tools/easyeda-eprj3-skill`。E001–E008、D001–D014 三态判定：**19 条可离线复算、E003/E008 需工程上下文、D006 半上下文、0 条需官方运行时**。**关键反证**：`format validate` 对「padNet 指向未声明网 / 删 NET 声明 / 重复位号」三种错误全部静默。缺口：原理图导线、走线/过孔/覆铜、封装 BBox 均未抽 → 22 条码当前**一条都触发不了**。 |
| C | organizer-C | 完成 | `4794ef5` | 未提交 | `D:\Personal\JLC\research\_channels\C-flyingprobe-semantics.md`；复跑脚本 `D:\Temp\chanC\recheck.py`（**55 项全 PASS**） | 飞针表是**元件焊盘级**（非测试点）：727 行 / 717 唯一 / 727 全有 `NET_NAME` / mil / Y 可负 / `PIN_TYPE` 仅 SMD 711 + DIP 16 **无 VIA**。四个数全部归因闭合：727→717 因 6 组 10 行重复（`J1_13/14` 双站点、`J2_1…4` 同坐标）；`719` 是 **PNP 物理引脚合计**，差 2 在 **J1（16→14）**，**不是定位孔**；295→294 因 **U6 是二维码 5x5 工艺标记件（0 引脚）**；24 空网 = `J1-A8/B8` + `U1/U4/U5` 未用脚，飞针自动命名 `NET_1…24` 为占位名。**坐标实测：blink 6 对 mil 直等、残差 ≤0.04 mil、mm 假设 6/6 否决、Y 不取反**。`netlist.net` 与 `pcb_netlist` 网络名交集 74、双向差集 0、成员对称差 0。飞针表**380 个过孔 0 收录**。KiCad 组 166/141/28/125 全部复算吻合（**追认该组非嘉立创原生**）。 |
| D | organizer-D | 完成 | `4794ef5` | 未提交 | `D:\Personal\JLC\research\_channels\D-prior-art-and-ecosystem.md`（含 51 仓盘点表、97 条 URL） | `eprj3` 检索实测 **51 个**（与简报吻合）、`epcb2` 1、`easyeda` 1648、`lceda` 211、`jlceda` 204、`热身赛 嘉立创EDA` 61。**唯一生产文件侧先例 `For-Zer/circuit-rea`**（0 stars，2026-12-06）：铜皮几何+金属化孔重建物理网表，飞针 JSON 仅交叉验证，合成 `NET_<id>`，真值仍取自 CLI 导出的源工程网表，**未做双真值逐焊盘比对**；其余 50 仓 + 17 补充作品均以源工程为对象。**`FlyingProbeTesting.json` 全网无公开 schema**，公开样例/解析代码仅见该二仓，其余教程列为「可删文件」。gerbv/pcb-tools/Gerbonara/tracespace/FlatCAM/KiCad GerbView/IBOM **均不产出网表**；商业 CAM 可提几何连通但闭源且网名需回填。学术侧网表反推论文几乎都基于 X-ray CT/照片，**未检索到 Gerber 输入的同类论文**；专利 EP3916512 做设计网表↔版图连通比对。首创判断：**非完全首创**，但「私有飞针 JSON + `pcb_netlist.txt` 双真值逐焊盘对账」属**窄口径先例空白**。 |
| 辩·正 | organizer-PRO | 完成 | `4794ef5` | 未提交 | `D:\Personal\JLC\research\_debate\01-pro-opening.md`（3465 字）、`03-pro-rebuttal.md`（1961 字） | 主张飞针表为主真值 + B′/runner 先行。核心论据：生产包内**唯一同时齐备焊盘身份/网络/坐标**的产物；坐标 6/6 实证直等；与网表零冲突。以「主真值 ≠ 唯一权威真值」防守 6 条失效条件。反驳抓出反方「不依赖运行时」被偷换成「不依赖额外解析」。诚实承认「纯 Gerber 推不出网名」无法反驳。 |
| 辩·反 | organizer-CON | 完成 | `4794ef5` | 未提交 | `D:\Personal\JLC\research\_debate\02-con-opening.md`（3839 字）、`04-con-rebuttal.md`（2290 字） | 主张 `.eprj3` 直读 + 官方 E/D 码表为主 + 先打通链路。核心论据：工程源是唯一两侧完整落盘形态；19 条码离线可算即「锚定主办方语义」；客户端校验器三种错误静默。**定义级攻击**：「真值若需另一源补洞，它就只是校验器」。反驳轮**立场位移**：承认 CLI 会话风险，退到「纯 Python 离线 + 双源互证」，裁判定性为**诚实收缩但原立场已不成立**。 |
| 裁 | organizer-JUDGE | 完成 | `4794ef5` | 未提交 | `D:\Personal\JLC\research\_debate\05-verdict.md`（2387 字）；汇总 `D:\Personal\JLC\research\05-debate-record.md` | **辩题1 双方皆负**（真值资格=覆盖判定单元+可独立复算，两造在实际输入形态下皆破产）；**辩题2 正方窄胜**（反方要先打通的部分恰是实测不可用/未测出，且其自降 CLI 为可选适配器）。**第三选项：分级真值** —— 锚点/网络归属/几何连通/工程对照四维度各立唯一裁判源，冲突走 L0 状态机，不投票、不出综合总分。审计出 **5 处引用问题**（含反方编造比赛工期并错挂章节、正方「M6」编号底稿未载），并指出双方**都回避** 5 项关键事实。 |
| 方案 | organizer-PLAN | 完成 | `4794ef5` | 未提交 | `D:\Personal\JLC\pcb-verify-batch2-plan.md`；调研汇总 `D:\Personal\JLC\research\04-jlc-ecosystem-alignment.md` | **10 包 / 4 wave**：B2-01 真值分层契约、02 飞针清洗、03 双源仲裁、04 三源归因（含 K 组 166/141/125 与 J 组 727/719/717/8 双口径纠正）、05 几何连通、06 B′ opt-in 落地、07 runner 垂直切片、08 E/D 码表 phase 1、09 IPC-D-356A 探查、10 CLI 适配器。**比赛必需 6 个**（01/02/03/04/05/07），**工程加分 4 个**（06/08/09/10），砍包顺序 10→09→08→06。每包给互斥文件所有权、wave、并发度与可复算验收（含「改坏必红」反例硬要求）。风险 R1–R7 逐条给触发信号/缓解/回滚；总回滚原则「每包可单独关闭，关掉后基线回到 284/43/6-6/4」。 |

## 2026-12-12 W0 前置落库（不占包号）

| 项 | 状态 | 产物 | 备注 |
| --- | --- | --- | --- |
| W0 生产包落库 | done | `fixtures/official/rev3-4layer-out/`（24 文件 3.8 MB）、`fixtures/official/MANIFEST.sha256`（24/24 OK） | 四条判据全中；rev3 即 294 四层板，padCount 719 / pads 8 |
| R2 基线复跑 | done | `runs/2026-12-12/baseline/` | tests 284 OK / tools-jlc 43 OK / eval 6/6 / run-cases 3 PASS+1 SKIP（无 env）、4 PASS（env=rev3） |
| Wave 1 派发 | ready | 待 B2-01 + B2-02 | 并发上限 2，B2-03 排队 |
## 2026-12-12 Wave 1 B2-01 真值分层契约

| 实验号 | owner | 状态 | commit before | commit after | 结果路径 | 备注 |
|---|---|---|---|---|---|---|
| E06 | B2-01 | done | 4794ef5 | 未提交 | runs/2026-12-12/B2-01/ | 本包 16 tests OK（N=16）；决策矩阵 24 格；主回归 300 OK（284+16）；tools-jlc 53 OK（基线 43 + 并发包 10）；eval 6/6；run-cases 无 env 3P/0F/1S、env 4P/0F/0S；MANIFEST 24/24 OK。改坏必红：反例 A 多数票表决 → grep exit 0、11 失败；反例 B unknown 升级 mismatch → 单向性 4 失败；还原后 kernel 哈希 77f8deaf… 回 pristine、16 绿。 |

## 2026-12-12 Wave 1 B2-02 飞针表解析与清洗

| 实验号 | owner | 状态 | commit before | commit after | 结果路径 | 备注 |
|---|---|---|---|---|---|---|
| E07 | B2-02 | done | 4794ef5 | 未提交 | runs/2026-12-12/B2-02/ | rev3 飞针表 727 行 → 717 唯一锚点（dropped 10 / 6 组重复）：`J1_13`、`J1_14` 双物理站点展开保留，`J2_1…4` 同坐标重复整行剔除；assigned_net_count=693，空网 24（`NET_1…24` → unassigned），已分配网名 74；blink 6 对 mil 直等、Y 不取反、最大残差 0.04 mil。门禁 10 OK，tools-jlc 53 OK，tests 300 OK，eval 6/6，cases 3/0/1 与 4/0/0，MANIFEST 24/24；两条改坏反例真红后字节级还原。纯标准库，未 commit/push，未碰并发包与 fixture 原件。 |

## 2026-12-12 Wave 2 B2-03 网络归属双源仲裁

| 实验号 | owner | 状态 | commit before | commit after | 结果路径 | 备注 |
|---|---|---|---|---|---|---|
| E08 | B2-03 | done | 4794ef5 | 未提交 | runs/2026-12-12/B2-03/ | 双源仲裁 rev3：pcb `295/717/693/24`（J1/13=GND），net `294/74/693`；网名交集 74、only_a 0、only_b 0；成员 `union=693 / sd=0 / denominator=693 / sd_ratio=0.000000`，24 空网脚 `unknown` 不入比对域；飞针仅旁证不反覆盖，缺源退 partial。门禁 32 OK，tools-jlc 102 OK（基线 53 + 本包 32 + 并发 B2-05 17），tests 300 OK，eval 6/6，cases 3/0/1 与 4/0/0，MANIFEST 24/24；两条改坏反例真红（mismatch!=unknown、1386!=693）后字节级还原。纯标准库，未 commit/push，未碰并发包与 fixture 原件。 |

## 2026-12-12 Wave 2 B2-05 几何连通层（过孔 / 内层）

| 实验号 | owner | 状态 | commit before | commit after | 结果路径 | 备注 |
|---|---|---|---|---|---|---|
| E09 | B2-05 | done | 4794ef5 | 未提交 | runs/2026-12-12/B2-05/ | 从 4 铜层 + 3 DRL 重建连通分量骨架；VIA 过孔 380（独立复算一致）；NPTH 2、PTH 384（380×0.30480 + 4×1.10002）+4 槽；分量 568、跨层 112、锚点匹配 717、网络 75、NET_SPLIT 54；全部标 `reconstructed`，`derived_from` 写真实层；缺源 `blocked_by_truth`，改坏 `GeomFormatError` fail。门禁 17 OK，tests 300 OK，tools-jlc 102 OK，eval 6/6，cases 3/0/1 与 4/0/0，MANIFEST 24/24；改坏必红（379≠380）后字节还原复跑绿。纯标准库，未 commit/push，未碰并发包与 fixture 原件。 |


## 2026-12-12 Wave 2 B2-04 三源对齐归因与口径纠正

| 实验号 | owner | 状态 | commit before | commit after | 结果路径 | 备注 |
|---|---|---|---|---|---|---|
| E10 | B2-04 | done | 4794ef5 | 未提交 | runs/2026-12-12/B2-04/ | 三源归因与口径纠正：K 组（KiCad 转换器产物，非嘉立创原生）`166/141/28/125`，J 组（嘉立创原生）`727/717/719/8`，两组数字不混标。7 原因码按优先级：DUP_NAME_SITE（J1_13/14，6）、DUP_ROW_COORD（J2_1..4，4）、PNP_VS_FOOTPRINT_J1（719−717=2，J1 合并焊盘，非定位孔）、NON_ELEC_MARK（U6 二维码 0 引脚，1）、UNUSED_PIN（24 空网脚）、LAYER_GRANULARITY（K 组 PT `1/2/12` vs FP `T/B`）、NET_NAME_SYSTEM（K 组自动名 vs 实名，交集 3）。覆盖率 `8/719=0.011127`（E03 blocker）；分母守卫：覆盖率 719、成员 SD 693，拒绝 295/294/74；残差≠0/落码失败/并列不定序 -> `UNATTRIBUTED`/`AMBIGUOUS` exit≠0。门禁 17 OK，tools-jlc 119 OK（基线 102 + 本包 17），tests 309 OK（≥300），eval 6/6，cases 3/0/1 与 4/0/0，MANIFEST 24/24；三条改坏真红后字节还原（FINAL == PRISTINE）。纯标准库，未 commit/push，未碰并发包与 fixture 原件。 |

## 2026-12-12 Wave 2 B2-06 B′ 投影器落地（opt-in）

| 实验号 | owner | 状态 | commit before | commit after | 结果路径 | 备注 |
|---|---|---|---|---|---|---|
| E11 | B2-06 | done | 4794ef5 | 未提交 | runs/2026-12-12/B2-06/ | 新建 `kernel/loop_export.py`（opt-in 投影层，`emit_v2` 默认 False 不产出 v2 字段）+ `tests/test_loop_export_bprime.py`；四档枚举 `blocker/major/minor/info` 写死常量并测试钉死，未建 `schemas/loop/`；v2 记录无 `severity` 键，`pre_existing` 进 `flags`。**单条 `project_finding` 与批量 `project_findings` 两个入口各自有默认/开关用例**，并有两入口一致性用例。门禁 13 OK（含 `__file__` 仓库路径断言、全仓无其他模块 import 扫描），tests 313 OK（基线 300 + 本包 13），tools-jlc 119 OK，eval 6/6，cases 3/0/1 与 4/0/0，MANIFEST 24/24，禁区 diff 0 行。外部探针 `B: FAIL / C: FAIL / Bprime: PASS`（exit 恒 0 非门禁，Bprime PASS 为外部副本证据）；两个入口默认值改 True 各自真红（单条 :60、批量 :72）后字节级还原复绿，首轮三条契约反例同法还原。纯标准库，未 commit/push，未碰既有内核、既有 schema、cli/eval/scripts/cases/fixtures 与并发包文件；本轮仅补测试，模块行为未改。 |

## 2026-12-12 Wave 3 B2-07 runner 四维度垂直切片

| 实验号 | owner | 状态 | commit before | commit after | 结果路径 | 备注 |
|---|---|---|---|---|---|---|
| E12 | B2-07 | done | 4794ef5 | 未提交 | runs/2026-12-12/B2-07/ | rev3 四层板（294 元件 / 719 焊盘 / 717 飞针锚点）走 `kernel.runner` 四维度切片：anchor=aligned、net=partial、geometry=aligned、engineering=blocked_by_truth；五态计数 aligned=2 / partial=1 / blocked=0 / blocked_by_truth=1 / mismatch=0；汇总 `blocked_by_truth`（真值覆盖 8/719=0.011127 insufficient 优先于缺陷）；net unknown 24 条 `UNASSIGNED_PIN`；实测约 2.07s（<30s）。门禁 23 OK，主回归 336 OK（旧 313 零红），tools-jlc 119 OK，eval 6/6，MANIFEST 24/24；run-cases 无 env 4P/0F/1S、env 5P/0F/0S；`cli/pipeline.py` numstat 103/0（删除 0）。三条改坏必红（expect_status 五态值、run.json status 置空、报告塞 score）均真红后 `BYTE_RESTORE=IDENTICAL`。纯标准库，零会话依赖（不 import CLI/不调 subprocess），未改 `kernel/equivalence.py`，未 commit/push。 |
