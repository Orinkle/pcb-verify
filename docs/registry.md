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
