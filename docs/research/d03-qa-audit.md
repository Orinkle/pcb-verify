# D03「嘉立创生态对齐」只读 QA 审计

- 审计时间：2026-12-09 11:25（Asia/Shanghai）
- 仓库：`/home/user/WorkBuddy/JLC/pcb-verify`（UNC `\\wsl.localhost\Ubuntu\home\zjk\WorkBuddy\JLC\pcb-verify`）
- 方式：只读实跑 + 读报告/schema/文档/日志；未改代码、未改其他文档、未 commit、未 push。
- 审计时 HEAD：`ea6e7cc`（基线备忘 `f12bfcb`；审计期间主控又推进 `9cd4993`→`ffe18db`→`ea6e7cc`）。

## 1. 逐项结论

| # | 审计项 | 结论 | 证据 |
|---|---|---|---|
| 1 | 测试计数 | PASS（附 WARN） | 实跑：`discover -s tests` **Ran 256 tests / OK / RC=0**；`discover -s tools/jlc/tests -t .` **Ran 26 tests / OK / RC=0**；`eval/run_all.py` **PASS 5/5 / RC=0**。当前口径与 `ecosystem-alignment-2026-12-09.md:74,78,81,89`（256 / 26 / 5-of-5）一致。 |
| 2 | 对齐状态 | PASS（附 WARN） | 见 §2；294=`blocked_by_truth`，非 `mismatch`；缺真值检查记 `unknown/blocked`，未记 fail。 |
| 3 | schema / 校验 | PASS | `schemas/alignment-report.schema.json` status 枚举含 `aligned/partial/blocked/blocked_by_truth/mismatch`；`tools/jlc/alignment.py:627 validate_report` 对 blink、294 两份报告均返回 `errors: []`。 |
| 4 | `.eprj3` / probe | PASS | `eprj3.load(fixtures/blink/blink.eprj3)` counts=`{pads:6,nets:3,components:3,sheets:1}`；WSL `cli.py probe` → `{"ok":false,"reason":"cli-not-found",...,"available":false}`，**rc=1**（与 `D03-e2e/probe.stdout`、`probe.exit=1` 一致）。 |
| 5 | CLI 侦察卡 | WARN | `jlc-cli-probe.md` 五字段齐全（`desktop_required/min_version/local_version/web_supported/next_action`，行 19–23），三条判据齐全（§5 表 3/3）。但结论为 `cli_available`（非 `blocked_pending_update`），`local_version=4.1.126`（非 3.2.186），`next_action=verify_294_export`；旧 3.2.186 证据仅存档于 §4。 |
| 6 | 社区卡 | WARN | `community-jlc-cli.md`：门槛 4.1.70（行 8）与「CLI 列入 4.1.105 系统功能项」（行 13）口径不同、不冲突；最新版保留已标 `hypothesis`（行 16–17）。但行 18/108/115 仍按本机 3.2.186 / 当前 `blocked` 表述，滞后于升级后 4.1.126 / `cli_available`。`community-dfm-cases.md` 未发现「仓库未挂载到本机」类表述（行 7 明确本卡已入库）。 |
| 7 | registry | WARN | `docs/registry.md` 已含 D03 Agent ID 对照表（行 72–93）与 `S1-legacy` 别名（行 75、79）。遗留问题：行 83 S0 结论仍记 `blocked_pending_update`，与现状 `cli_available` 不符。`S1` 指代清单见 §4。 |
| 8 | 工作树 / 提交 | PASS（附 WARN） | `git status --short` 为空，工作树干净；HEAD=`ea6e7cc`。`ecosystem-alignment-2026-12-09.md:3` 记录 HEAD `9cd4993`（该提交存在，为 `ea6e7cc` 祖先），属文档快照后漂移。 |
| 9 | 日志 §14 | PASS（附 WARN） | worklog §14.2 封存提交 `939e0e3/d15d846/917b310` 均在历史中；终止 S1–S4 与 registry legacy 行一致；§14.3 六条 backlog 与仓库现状吻合。WARN：§14.2/§14 提示词记基线 **247 tests**，HEAD 实跑已为 256。 |
| 10 | 交付完整性 | PASS | `ecosystem-alignment-2026-12-09.md` 133 行（≤140）；含 `verified/mock/blocked` 三态（§1、§4、行 68）；含复现步骤（§6）。`runs/2026-12-09/D03-e2e/` 含 `.cmd/.exit/.stdout/.stderr` 与 blink/294 对齐报告；tests-all / tests-jlc / eval-all 退出码均 0。 |

## 2. 两份对齐报告核对

**blink**（`D03-align/blink/alignment-report.json`）
- `status=blocked`；`truth_coverage` 全 null、`status=unknown`；`mismatches=[]`。
- summary：pass 3 / fail 1 / unknown 4 / blocked 0。
- `eprj3_parse` reason 记录 `pads=6, nets=3, components=3, sheets=1`；缺 `pad-truth.json` 的检查记 `unknown`（`pads_truth_vs_gerber`），BOM 缺失记 `unknown`。
- WARN：`required_files` 因 out/ 内缺 `pad-truth.json` 记 `fail`（summary fail=1）；缺真值被计入 fail 口径，与「真值不可用不计 fail」原则存在边界张力。真值本体在 `fixtures/blink/pad-truth.json`，未随 `out/` 携带（`ecosystem-alignment…md:50` 已留痕说明）。

**294**（`D03-align/294/alignment-report.json`）
- `status=blocked_by_truth`（**非** `mismatch`）；`truth_coverage`：declared=719、actual=8、ratio=0.011127、status=insufficient。
- `mismatches=[]`；summary：pass 2 / fail 0 / unknown 5 / blocked 1。
- 缺真值/口径不可比项均为 `unknown` 或 `blocked`：`pads_truth_vs_gerber` blocked；`bom_vs_placement` unknown（18 聚合行 vs 295 位号行）；其余 unknown。无缺真值项被误记 fail。

## 3. 不一致清单（只报告，未改动）

| 文件:行 | 事实 | 期望 | 建议 |
|---|---|---|---|
| `docs/registry.md:83` | S0 结论记 `blocked_pending_update` | 与 `jlc-cli-probe.md`/ecosystem 现状一致：`cli_available` / verified | 主控收口时回写该行结论标签 |
| `docs/research/community-jlc-cli.md:18,108,115` | 仍表述本机 3.2.186、当前 `blocked` | 反映升级后 4.1.126 / `cli_available`，旧 3.2.186 仅存档 | 补一段「升级后已可用」，旧结论移入历史段 |
| `docs/research/cli-adapter-hardening-2026-12-09.md:97` | 记「273 tests OK」 | HEAD 实跑 256 OK | 标注为该时点快照，或更正为当前数 |
| `docs/research/dfm01-via-vs-pth-2026-12-09.md:159` | 记「Ran 247 tests」 | HEAD 实跑 256 OK | 同上 |
| `docs/registry.md:65`、`design-review-baseline-2026-12-09.md:12,29`、`design-review-runs-2026-12-07.md:216` | 记 207 tests | HEAD 实跑 256 OK | 历史基线快照，加注日期口径即可 |
| `docs/research/ecosystem-alignment-2026-12-09.md:3` | 记 HEAD `9cd4993` | 与审计时 HEAD `ea6e7cc` 对齐 | 收口时刷新 HEAD 引用 |
| `runs/2026-12-09/D03-align/blink/alignment-report.json` | `required_files` 缺真值记 `fail`（fail=1） | 缺真值倾向记 `unknown/blocked`，不计 fail | 架构/规则阶段复核该检查口径 |

## 4. `S1` 指代清单

- 生态批次 `S1`（`.eprj3` 摄取）：`registry.md:84`；`cli-adapter-hardening-2026-12-09.md:30`。
- 遗留 L1 `S1`（DFM-01/02 handler，别名 `S1-legacy`）：`design-review-baseline-2026-12-09.md:30`；`prot-thermal-test-handlers-2026-12-09.md:7,154,155`；`power-clock-handlers-2026-12-09.md:10,138`。
- 文献编号 `[S1]`（与 agent ID 无关）：`2026-12-04-三项决策复核.md:11,28,37,40,197`。
- 别名规则：`registry.md:75`；legacy 对照行 `registry.md:79`。

## 5. 结论

未发现代码 / 对齐报告 / schema 的硬错误：主树 256 OK、`tools/jlc` 26 OK、eval 5/5；两份报告通过 `validate_report`；294 正确改判 `blocked_by_truth`，缺真值未误记 fail。现存问题均为文档状态标签与历史计数的滞后（§3）。

**可进入架构图阶段**，前提：收口前回写 registry S0 与社区卡的陈旧状态标签，并在文档中注明 247/273/207 为历史时点快照。本轮审计未新增/修改除本文件外的任何仓库内容。

## 复核（第二轮）

- 复核时间：2026-12-09（接第一轮回写后）；HEAD `f114cf7`，`git status --short` 干净。
- 范围：仅核对反馈回写与残留自相矛盾；未改代码/测试/其他文档。

### A. 回写项核对

| 反馈项 | 状态 | 证据 |
|---|---|---|
| registry S0 → cli_available | PASS | `registry.md:83` 结论已更新为 `cli_available`（4.1.126 实测）；行内 `blocked_pending_update` 仅出现在「由…更新为…」说明中，非现行结论。 |
| registry S4 verified_export / 132 行 / 唯一保留 | PASS | `registry.md:87`：`verified_export`、132 行、`ea6e7cc`，标注用户指定唯一保留。 |
| registry S5 等待 S4+S6 后重启 | PASS | `registry.md:90`：cancelled（11:01 暂停，待 S4+S6 完成后重启）。 |
| registry S6 → done | PASS | `registry.md:91`：done，产物 `d03-qa-audit.md`（59 行，`bdd2096`）。 |
| registry 现行计数口径 256/26/5 + 历史快照注 | PASS | `registry.md:95–103`：256 OK / 26 OK / 5/5；注记 207/247/273 为历史时点。 |
| community-jlc-cli 状态注 | PASS | `community-jlc-cli.md:3` 追加状态注，声明 3.2.186/blocked 段落为历史快照。 |
| dfm01 / hardening 历史计数注 | PASS | `dfm01…md:174`、`cli-adapter-hardening…md:100` 均附历史计数注（现 256/26/5）。 |
| ecosystem HEAD 9cd4993 → ea6e7cc | PASS | `ecosystem-alignment…md:3` 记 HEAD `ea6e7cc`（提交前）。 |
| 新增提交 | PASS | `git log` 含 `9cd4993`、`ea6e7cc`、`bdd2096`、`f114cf7`。 |

### B. 残留问题（第二轮仍存，只报告）

| 位置 | 事实 | 判断 |
|---|---|---|
| `docs/research/jlc-cli.md:141,147` | 「2026-12-09 实测状态」仍写 `状态：blocked_pending_update`、本机 3.2.186；未见历史快照注。 | WARN：与现行 `cli_available`/4.1.126 不一致；建议加注或回写。 |
| `docs/research/jlc-cli-retest-runbook.md:56–60` | §5「当前状态」仍记 3.2.186 / `blocked_pending_update`，未标历史；§1、§33 的门槛条件句为规则口径，保留无误。 | WARN：同 `jlc-cli.md`，属升级前快照未加注。 |
| `registry.md:65`、`design-review-baseline-2026-12-09.md:12,29`、`design-review-runs-2026-12-07.md:216` | 仍记 207 tests（D02 / 晨间基线快照）。 | 可接受为历史基线；上述文件内未附现行计数注，建议同 dfm01/hardening 补时点注。 |

### C. 复核实跑

- `discover -s tests`：rc=0，**Ran 256 tests / OK**。
- `discover -s tools/jlc/tests -t .`：rc=0，**Ran 26 tests / OK**。
- `eval/run_all.py`：rc=0，**PASS 5/5**。
- `ecosystem-alignment…md` 132 行（≤140）；294 仍 `blocked_by_truth`、ratio `0.011127`；计数 256/26/5 一致。

### D. 第二轮结论

回写项基本到位，未引入新的代码/报告/schema 矛盾；残留仅为 `jlc-cli.md`、retest-runbook §5 两处升级前快照未加注，以及若干 207 历史基线未补时点注。核心链路状态与计数可继续支撑进入架构图阶段。
