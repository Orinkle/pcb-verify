# E02 E02-kernel-p0

> 状态：pending｜owner: P2｜快照基线 `data/snapshots/2026-12-07/`（只读，不得修改）
> 本骨架由 P0 数据/骨架包于 2026-12-07T17:34:17+08:00 生成；结果与结论均为待填，不得编造。

## 假设

修复 `%AM` 多行宏与 Gerber 形式钻孔后，Ucamco 铜层覆盖与 `MISSING_VIA` 恢复合理，且 294 findings 与 mutant 命中不回退。

## 自变量

修复前 / 修复后（同一快照输入，仅内核版本不同）

## 因变量（判据）

铜层数（期望 4）、pads、`MISSING_VIA` 数、294 findings 不回退、mutant 命中不回退。

## 输入（快照路径与 SHA256）

| 快照路径（相对仓库根） | 类型 | SHA256 / 定位 | 说明 |
| --- | --- | --- | --- |
| `data/snapshots/2026-12-07/fixtures/` | dir | `目录整体只读基线；逐文件哈希见 data/snapshots/2026-12-07/manifest.json` | mutant 与 blink 基线 |
| `data/snapshots/2026-12-07/eval-cases/` | dir | `目录整体只读基线；逐文件哈希见 data/snapshots/2026-12-07/manifest.json` | 回归用例定义基线 |
| `data/snapshots/2026-12-07/blind-case-b4-run/` | dir | `目录整体只读基线；逐文件哈希见 data/snapshots/2026-12-07/manifest.json` | 盲测 pilot D case 既有 run 基线 |
| `data/snapshots/2026-12-07/docs/kernel-model.md` | file | `1cb654ac0b538260228570cf045b9d4f1aa95a3a28bba439881a3a65e39cb1b7` | 冻结接口与模型口径 |
| `data/snapshots/2026-12-07/docs/2026-12-07-dod.md` | file | `c9799f6f1badee6802c1ddb23328d5f97e3771843503752c9de052b5da893a96` | 上一轮 L2/L3 P0 留痕 |

- 快照清单：`data/snapshots/2026-12-07/manifest.json`（manifest 自身 SHA256 见顶层 README）
- 校验命令（在快照根目录执行）：`sha256sum -c sha256sum.txt`

## commit before

`ba2657a`（快照生成时 HEAD；开工前若有新基线 commit，在此回填）

## commit after

待填（owner: P2）

## 命令

```bash
# 占位：P2 开工时补 修复前/后 对比命令（unittest、mutant 命中、294 diagnostic、Ucamco 铜层计数）
```

## 结果

待填（owner: P2）。基线备注：主工作树 `python3 -m unittest discover -s tests` 实测 FAILED errors=2（`test_gerber` 两项宏表达式 `UnsupportedFeature`）；干净 HEAD `ba2657a` 复核 180 tests OK，主树红来自并行在途的 `kernel/gerber.py` 改动。详见 `experiments/2026-12-07/README.md` 基线一节。

## 结论

待填（owner: P2）
