# v1 验收报告（2026-12-04）

> 依据：`docs/v1-plan.md` §5 DoD 1–9。本文件只记录**实际跑过的命令与输出**，
> 没跑过的写「未验证」，不把推断当实测。

## 0. 环境

| 项 | 值 |
|---|---|
| 仓库 | `pcb-verify`，`main`，基线 `38e367a`，本次共 25 个本地 commit（**未 push**） |
| 运行环境 | WSL Ubuntu，Python 3.14.4，`kernel/` 纯标准库 |
| 客户端 | LCEDA Pro 4.1.123.e61f456f，`doctor` 返回 `connected: true` |
| 策略 | `policy/verify-policy.yml` 1.1.2（sha256 `fdbbc73c…`） |
| 单测 | `python3 -m unittest discover -s tests` → **Ran 146 tests, OK** |
| 回归 | `python3 eval/run_all.py` → **PASS 5/5** |

## 1. DoD 逐条

| # | 条目 | 结论 | 证据 |
|---|---|---|---|
| 1 | 基线五项 PASS + `verdict: equivalent`，退出码 0 | 通过 | `python3 -m kernel.cli --package fixtures/blink/out --truth fixtures/blink/out/netlist.net --pad-truth fixtures/blink/pad-truth.json --out /tmp/run-base` → `verdict: equivalent`、`exit_code 0`、五项 `pass`、`findings: none`；`tests/test_cli.py::test_baseline_equivalent_and_outputs_valid` 锁定 |
| 2 | 4 个变异体命中**期望 code** | 通过 | `eval/run_all.py` 表：M1 `OPEN_CIRCUIT` @(1.270,3.810)/(5.343,3.810)、M2 `SHORT_CIRCUIT` @(1.270,3.810)/(6.849,3.810)、M3 `MISSING_VIA` @(3.810,2.032)、M4 `MISSING_PAD` @(1.270,3.810) |
| 3 | 全部 finding 过 `finding.schema.json`，无坐标视为失败 | 通过 | `kernel/findings.py` 内置 stdlib 校验器；每次 CLI 产出后自校验；`eval` 额外断言目标 code 带 `coordinates_mm`；`tests/test_findings.py` |
| 4 | `eval/run_all.py` 一条命令出通过表 | 通过 | `PASS 5/5`，exit 0；`--verbose` 打坐标；`--include-official` 跑官方板 informational |
| 5 | `SKILL.md` 七步流程跑通 Mode A；`run-case.sh` 一条命令复现 | 通过 | `scripts/export-production.sh fixtures/blink/blink.eprj3 /tmp/blink-export` → 13 条目、padCount=6；再跑内核 → `equivalent`；`session list` 无残留；`scripts/run-case.sh fixtures/blink/out` 摘要正常 |
| 6 | L1 把 blocker 降成 nit 被拒绝并报错 | 通过 | `agents/validate.py` 实跑：`VIOLATION[SEVERITY_DOWNGRADE] F000001: severity 'nit' 低于 code OPEN_CIRCUIT 的下限 'blocker'`；另 6 类越权（改 code / 改 evidence / 输出 verdict / 无 rationale / round=4 / 裸模型名）逐条拒绝；`tests/test_agent_guard.py` 22 例 |
| 7 | 294 板解析完成、出 findings、<60 s、<1 GB | 通过（不要求全绿） | `verdict: unsupported`、exit 3、checks 5 项、**17 findings**、**17.92 s**、**峰值 52.34 MB**；按 code：MISSING_VIA 8 / DANGLING_TRACK 4 / DRILL_HIT_UNMATCHED 2 / DRILL_FEATURE_UNSUPPORTED 1 / NET_SIZE_DISTRIBUTION_MISMATCH 1 / PAD_COUNT_MISMATCH 1；详见 `docs/official-board.md` §7 |
| 8 | 契约变更各自独立 commit 并写理由 | 通过 | 见 §2 |
| 9 | 每个角色按协议写六栏日志；不 push | 通过 | `docs/devlog/` 下 main / kernel / docs / fixture / provider / review 六个角色文件均有条目；`git status -sb` 显示 `## main`（无 upstream 推送记录），25 个 commit 全在本地 |

## 2. 契约变更清单（各自独立 commit）

| commit | 变更 | 理由摘要 |
|---|---|---|
| `74e8a27` | 新增 `schemas/verdict.schema.json` | 判定结果原来只有人读文本，DoD 1 无法机器验收；observe/enforce 退出码语义需唯一出处 |
| `1ff9189` | 新增 `schemas/run-manifest.schema.json` | 「可复现」需要工具 commit、policy 哈希、逐输入哈希；铁律四靠 policy.sha256 落地 |
| `87faed2` | policy 1.1.0：非正交默认关闭、负片移入可判定子集、`no_net` 单列 | 真实板 45°/圆弧会被整片误标；机械孔/测试点会让好板判 PAD_COUNT_MISMATCH |
| `db78f4c` | policy 1.1.1：X2 头属性读取范围、遗留 `%IPNEG` 处置 | 复核发现 `%IPNEG` 自 2013 起废弃（spec §8.1），极性来源改为 `%TF.FilePolarity` |
| `9365b78` | schema：新增 `DRILL_FEATURE_UNSUPPORTED` | 294 板有 G85 槽孔；旧 15 码没有一个能如实表达「钻孔特性未支持」 |
| `6416147` | policy 1.1.2：槽孔列为阻塞级未支持 | 与上一条配套；命中即 blocker、verdict=unsupported，其余检查照跑 |

## 3. 与 v1 计划的偏差（已处理）

1. **`%IPNEG` → `%TF.FilePolarity`**：按联网复核结论修正 v1-plan §1、W1 实现与 policy，三处一致。
2. **非铜层（GDD/GTO/GBS/…）不参与核验**：294 板图例层宏光圈会让整包解析中断；改为只加载铜层 + 钻孔，跳过清单写入 `run-manifest.notes` 与 stdout，不静默。
3. **M1/M2 变异体重做**：旧 M1 靠「删线段产生斜线」误触发，旧 M2 几何上其实是开路；新夹具分别为「正交留隙断开」与「跨网加线短路」，按 code 命中。
4. **`MISSING_VIA` 精确化**：旧口径在四层板上报 4392 条（跨层对齐即算缺孔）；改为「缺孔必须解释一次真实断网」+「同点多层闪片无钻孔」，降到 8 条。

## 4. 未验证 / 已知缺口（诚实边界）

| 项 | 状态 | 说明 |
|---|---|---|
| Mode B（只有生产包 + 网表，缺 pad-truth） | **未端到端验证** | 内核已实现降级为 `unverified` / `AMBIGUOUS_NET_MAPPING`，但没有无 pad-truth 的真实案例；SKILL.md 与日志已注明 |
| 294 板 8 条 `MISSING_VIA` | 未逐条标定 | 属「多层闪片无钻孔」形态，需人工对照 Gerber/DRL 确认是否封装叠层正常结构 |
| 槽孔钻（G85） | 不支持（显式阻塞） | 契约已给错误码与 policy 级别；支持需补槽孔几何模型 |
| 宏光圈几何展开 | 部分 | 支持 primitive 1/2/4/20/21；其余显式 `UnsupportedFeature` |
| 铺铜孤岛 / 热焊盘 relief | 不支持（显式阻塞） | 按决策二只做可判定子集 |
| 多厂商实测 | 只到骨架 | `providers/` 无 Key、未联调；L1/L2 归因质量未测 |
| 官方板端到端 | 需设环境变量 | `eval/run_all.py --include-official` 依赖 `PCB_VERIFY_OFFICIAL`；仓库内不写本机路径 |
