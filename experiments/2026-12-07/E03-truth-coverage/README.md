# E03 E03-truth-coverage

> 状态：done｜owner: P3｜快照基线 `data/snapshots/2026-12-07/`（只读，不得修改）
> 本骨架由 P0 数据/骨架包于 2026-12-07T17:34:17+08:00 生成；结果与结论均为待填，不得编造。

## 假设

显式真值 coverage 之后，Mode A 不再对“只核 8 盘”保持沉默。

## 自变量

有 / 无 coverage 逻辑（同一快照输入）

## 因变量（判据）

coverage finding 是否产出、checks 状态、294 判定变化。

## 输入（快照路径与 SHA256）

| 快照路径（相对仓库根） | 类型 | SHA256 / 定位 | 说明 |
| --- | --- | --- | --- |
| `data/snapshots/2026-12-07/fixtures/blink/pad-truth.json` | file | `87f9d6ab0972128e1fc3ffee1a9a72a3cee607eb20bf635c747c68821a6e87c2` | blink 焊盘真值基线 |
| `data/snapshots/2026-12-07/docs/2026-12-07-dod.md` | file | `c9799f6f1badee6802c1ddb23328d5f97e3771843503752c9de052b5da893a96` | L4（719 声明 / 8 条实际）留痕 |
| `data/snapshots/2026-12-07/docs/kernel-model.md` | file | `1cb654ac0b538260228570cf045b9d4f1aa95a3a28bba439881a3a65e39cb1b7` | 模型与判定口径 |

- 快照清单：`data/snapshots/2026-12-07/manifest.json`（manifest 自身 SHA256 见顶层 README）
- 校验命令（在快照根目录执行）：`sha256sum -c sha256sum.txt`

## commit before

`ba2657a`（快照生成时 HEAD；开工前若有新基线 commit，在此回填）

## commit after

`f474a53`（kernel coverage）/ `624b170`（contract）/ `86b198a`（Mode B 无真值计数降级）

## 命令

```bash
# 294 官方板（netlist + pad-truth，diagnostic）
python3 -m kernel.cli --package <official> --truth netlist.net \
  --pad-truth pad-truth.json --out out/e03/294 --diagnostic

# Ucamco coldfire（无网表无真值）
python3 -m kernel.cli --package <ucamco> --out out/e03/ucamco --diagnostic

# blink 基线
python3 -m kernel.cli --package fixtures/blink/out \
  --truth fixtures/blink/out/netlist.net \
  --pad-truth fixtures/blink/pad-truth.json --out out/e03/blink
```

## 结果

- **294 官方板**（`--diagnostic`，netlist + pad-truth）：
  - findings 8 条 = 原 7 条（DANGLING_TRACK 4、MULTI_PIN_NET_COUNT_MISMATCH 1、
    NET_SIZE_DISTRIBUTION_MISMATCH 1、PAD_COUNT_MISMATCH 1）+
    `PAD_TRUTH_COVERAGE` 1。
  - `pad_truth_coverage=fail`：declared 719 / actual 8 / ratio 0.011127；
    finding evidence 记 declared/actual/ratio，来源 `pad-truth.json`，
    severity blocker。
  - verdict `not_equivalent` / exit 0（observe）；`pad_net_assignment` 与
    `net_name_unique_mapping` 仍 pass，未被覆盖率不足改判。
  - 耗时 18.047 s（wall 18.106 s）。
- **Ucamco coldfire**（无网表无真值）：
  - `pad_count` / `multi_pin_net_count` / `net_size_distribution` 三项
    `unverified`（`no truth to compare`）；无计数 mismatch finding。
  - `MISSING_VIA` 3 处，与 P0 基线一致，未反弹；verdict `blocked` / exit 3。
  - 耗时 20.476 s（wall 20.533 s）。
- **blink 基线**：coverage `OK 6/6`（ratio 1.0），无 coverage finding；
  0 findings，`equivalent` / exit 0。
- 回归：`python3 -m unittest discover -s tests` → 192 OK；
  `python3 eval/run_all.py` → PASS 5/5。
- 逐条记录见 `results.jsonl`，汇总指标见 `score.json`。

## 结论

- 显式 coverage 后，Mode A 对「只核 8 盘」不再沉默：覆盖率不足独立产出
  `PAD_TRUTH_COVERAGE` blocker，checks 与 manifest notes 留痕
  declared/actual/ratio；既有归属判定不被覆盖缺口连带改判。
- 无真值场景下计数检查降级 `unverified`，消除「expected 0 / rebuilt N」型
  误报 blocker；没有真值可比不等于板子错。
- 294 的计数偏差（pad 687/727、multi 74/76）与覆盖率缺口（719/8）仍需
  导出侧补全 pad-truth 后复核；本轮只保证缺口显式留痕，不替导出侧补真值。
