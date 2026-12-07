# 2026-12-07 优化轮实验骨架

> 生成时间：2026-12-07T17:34:17+08:00｜快照生成时 HEAD：`ba2657a`
> 只读基线：`data/snapshots/2026-12-07/`；`manifest.json` SHA256 见下。
> 硬约束：实验只追加新产物到 `runs/2026-12-07/E0x/`，不改 `fixtures/`、快照、`kernel/`、`tests/`、`eval/`、`scripts/`、`skills/`；不 push。

## 实验总表

| 编号 | 假设 | owner | 状态 | 产物路径 |
| --- | --- | --- | --- | --- |
| E01 | 用统一 JSON 契约封装 CLI 后，导出失败能被提前拒绝，而不是产出空包。 | P1 | pending | `experiments/2026-12-07/E01-jlc-adapter/` |
| E02 | 修复 `%AM` 多行宏与 Gerber 形式钻孔后，Ucamco 铜层覆盖与 `MISSING_VIA` 恢复合理，且 294 findings 与 mutant 命中不回退。 | P2 | blocked | `experiments/2026-12-07/E02-kernel-p0/` |
| E03 | 显式真值 coverage 之后，Mode A 不再对“只核 8 盘”保持沉默。 | P3 | pending | `experiments/2026-12-07/E03-truth-coverage/` |
| E04 | contract-first / evidence-first / reviewer / CI 极简各自改善不同指标，而不是全面更好。 | P4 | pending | `experiments/2026-12-07/E04-skill-variants/` |
| E05 | 同一 case 上各变体表现排序稳定（2 轮内不自相矛盾）。 | P5 | pending | `experiments/2026-12-07/E05-parallel-blind/` |

## 快照定位

- 快照根目录：`data/snapshots/2026-12-07/`
- 文件清单：`data/snapshots/2026-12-07/manifest.json`（96 个文件，含 bytes / sha256 / mtime）
- 校验：`cd data/snapshots/2026-12-07 && sha256sum -c sha256sum.txt`
- `manifest.json` 自身 SHA256：`68887a2ef612e732fcd924f56205ac1d1f96da8fee94dbc3a37ed91a035d6feb`

## 基线复跑（只记录，不改代码）

<!-- BASELINE-BEGIN -->
### 复跑环境与口径

- 复跑时间：2026-12-07（Asia/Shanghai）；快照生成时 HEAD：`ba2657a`。
- 口径：只记录、不改业务代码；命令在仓库根目录执行，Python 3.14.4 仅标准库。
- 注意：复跑时主工作树存在并行包在途改动（`kernel/gerber.py` 已修改、未跟踪 `skills/`、`tools/`，均非本 P0 包产物）；下列主树实测数字对应当时工作树。另在干净 HEAD `ba2657a` 的临时 worktree 复核了单元测试（见下），复核后已删除该 worktree。

### 1. 单元测试：`python3 -m unittest discover -s tests`

- 主工作树实测：**Ran 180 tests in 7.112s — FAILED (errors=2)**，退出码 1。
- 2 个 ERROR（均 `kernel.model.UnsupportedFeature`，宏表达式解析失败）：
  - `test_gerber.TestBaselineParse.test_all_baseline_layers_parse`（`Gerber_DrillDrawingLayer.GDD:13`，macro IconRect: unsupported token '' in '1'）
  - `test_gerber.TestBaselineParse.test_solder_mask_macro_pads`（`Gerber_TopSolderMaskLayer.GTS:13`，macro RoundRect: unsupported token '' in '1'）
- 干净 HEAD 复核（临时 worktree，`ba2657a`）：**Ran 180 tests in 7.981s — OK**，退出码 0；主树 2 个 ERROR 来自并行在途的 `kernel/gerber.py` 改动，非 HEAD 既有。
- 关联实验：E02 标 `blocked`（待在途改动收口后复跑确认）。

### 2. 回归用例：`python3 eval/run_all.py`

- **PASS 5/5**，退出码 0。
- 明细：M1_open_circuit PASS / M2_short PASS / M3_missing_via PASS / M4_missing_pad PASS / baseline PASS。

### 3. 294 生产包 `--diagnostic`

- 命令：

```bash
python3 -m kernel.cli --package /home/user/WorkBuddy/JLC/official/rev3-4layer-out --truth /home/user/WorkBuddy/JLC/official/rev3-4layer-out/netlist.net --pad-truth /home/user/WorkBuddy/JLC/official/rev3-4layer-out/pad-truth.json --out runs/2026-12-07/P0/baseline-294 --diagnostic
```

- 产物：`runs/2026-12-07/P0/baseline-294/`（`verdict.json`、`findings.json`、`run-manifest.json`）。
- verdict：`not_equivalent`；exit_code=0（observe）；blockers=3；input_mode=A；diagnostic=true；未支持特性 `(none)`。
- findings 总数：**7**；按 code 计数：
  - `DANGLING_TRACK` ×4
  - `MULTI_PIN_NET_COUNT_MISMATCH` ×1
  - `NET_SIZE_DISTRIBUTION_MISMATCH` ×1
  - `PAD_COUNT_MISMATCH` ×1
- 耗时：duration_ms 18189.961（≈18.19 s）；peak_rss_mb 52.875。
- 口径备注：7 条均为「待定」，未被证明为真（沿用 DoD L1 口径）。

<!-- BASELINE-END -->
