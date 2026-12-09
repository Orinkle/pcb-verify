# L1 基线快照（2026-12-09 复工）

- 时间：2026-12-09 10:10–10:12（Asia/Shanghai）
- 仓库：`/home/user/WorkBuddy/JLC/pcb-verify`
- 起点 HEAD：`939e0e3`（`refactor(design_review): handler 按域拆模块，供并行包独占写入`）；工作树干净；未 push。
- 目的：确认 12-07 暂停后无漂移，为 D03 各并行包提供同一基线。

## 1. 测试与回归

| 项 | 命令 | 结果 |
|---|---|---|
| 单测 | `python3 -m unittest discover -s tests` | `Ran 207 tests in 6.214s` / `OK` |
| 端到端回归 | `python3 eval/run_all.py` | `PASS 5/5` |

## 2. 四块板基线（默认 advisory，profile `profiles/jlc-2026-11.json`）

| 板 | 退出码 | blocker | important | advisory | unknown | ran/14 |
|---|---:|---:|---:|---:|---:|---:|
| blink | 0 | 0 | 0 | 0 | 7 | 7 |
| M1_open_circuit | 0 | 0 | 0 | 0 | 7 | 7 |
| rev3-4layer（294） | 0 | 380 | 0 | 0 | 7 | 7 |
| ucamco-coldfire | 0 | 80 | 0 | 0 | 10 | 4 |

- 294 的 380 条仍全部为 DFM-01；Ucamco 的 80 条仍全部为 DFM-01。与 12-07 暂停时一致，**未漂移**。
- 输出：`runs/2026-12-09/D03-baseline/<board>/`（review.json、review.md、stdout、exit code）。

## 3. 结论

- 基线成立：207 tests、eval 5/5、四块板计数与 12-07 一致。
- 460 条 DFM-01 仍未定性；本文件只记录现状，不定性，定性结论见 `docs/research/dfm01-via-vs-pth-2026-12-09.md`（S1 产出）。
- 本轮所有新数据写 `runs/2026-12-09/D03-*`，不覆盖 `runs/2026-12-07/D02-smoke/`。

> **历史计数注（2026-12-09 11:40 追加）**：本文 207 tests 为 2026-12-07 基线快照；2026-12-09 11:30 复跑为 256 / 26 / eval 5/5。
