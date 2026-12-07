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
| E01 | P1 | pending | `ba2657a` | 待填 | `experiments/2026-12-07/E01-jlc-adapter/` | 初始骨架；结果待填，不得编造 |
| E02 | P2 | blocked | `ba2657a` | 待填 | `experiments/2026-12-07/E02-kernel-p0/` | 主树 unittest 2 ERROR（并行在途 `kernel/gerber.py` 改动）；干净 HEAD 复核 180 tests OK；待 P2 收口后复跑 |
| E03 | P3 | pending | `ba2657a` | 待填 | `experiments/2026-12-07/E03-truth-coverage/` | 初始骨架；结果待填，不得编造 |
| E04 | P4 | pending | `ba2657a` | 待填 | `experiments/2026-12-07/E04-skill-variants/` | 初始骨架；结果待填，不得编造 |
| E05 | P5 | pending | `ba2657a` | 待填 | `experiments/2026-12-07/E05-parallel-blind/` | 初始骨架；结果待填，不得编造 |
