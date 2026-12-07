# E02 E02-kernel-p0

> 状态：done｜owner: P2｜快照基线 `data/snapshots/2026-12-07/`（只读，不得修改）
> 本骨架由 P0 数据/骨架包于 2026-12-07T17:34:17+08:00 生成；结果与结论于 P2 收口后回填。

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

- `106299f`（kernel：`%AM` 多行宏解析）
- `e5e663b`（kernel：Gerber 形式钻孔消费）
- `5d440fe`（docs：12-07 kernel P0 条目哈希回填）

## 命令

```bash
# Ucamco coldfire（无网表无真值，diagnostic）
python3 -m kernel.cli --package <ucamco-pkg> --out <dir> --diagnostic

# 294 官方板（netlist + pad-truth，diagnostic）
python3 -m kernel.cli --package <official> --truth netlist.net \
  --pad-truth pad-truth.json --out <dir> --diagnostic

# 回归
python3 -m unittest discover -s tests
python3 eval/run_all.py
```

## 结果

- **Ucamco coldfire**（`--diagnostic`）：
  - `copper_layers=4`（修复前 2）、rebuilt pads=**2656**、drills=**523**；
    `MISSING_VIA` **3**（修复前 526）；unsupported 无；verdict `blocked` / exit 3
    （Mode B 缺 pad-truth，既有口径）。
  - 剩余 3 处 MISSING_VIA：(104.400,-67.900)、(104.500,-60.000)、(98.300,-63.100)，
    对应 PTH 钻孔图 3 条 D01 槽孔外轮廓描边（长圆孔），未落成圆孔 flash；
    v1 不把描边转成孔，留待槽孔几何展开。
- **294 官方板** Mode A `--diagnostic`：findings **7** 条，code 集合不变
  （DANGLING_TRACK 4、MULTI_PIN_NET_COUNT_MISMATCH 1、
  NET_SIZE_DISTRIBUTION_MISMATCH 1、PAD_COUNT_MISMATCH 1）；
  耗时 17.850 s、peak RSS 52.879 MB（见 `docs/devlog/2026-12-07-kernel.md`
  18:20 条目留痕）。
- 当次回归：`python3 -m unittest discover -s tests` → **188 OK**；
  `python3 eval/run_all.py` → **PASS 5/5**；M1–M4 mutant code
  `OPEN_CIRCUIT` / `SHORT_CIRCUIT` / `MISSING_VIA` / `MISSING_PAD` 命中不变。
- 基线备注：开工前主工作树曾实测 FAILED errors=2（`test_gerber` 两项宏表达式
  `UnsupportedFeature`）；干净 HEAD `ba2657a` 复核 180 tests OK，主树红来自
  并行在途的 `kernel/gerber.py` 改动；P2 收口后上述两处 ERROR 已随修复消除。

## 结论

- 两个 P0 解析缺陷修复后，Ucamco 铜层覆盖由 2 恢复到 4，缺孔误报由 526 降到 3
  （剩 3 条为槽孔描边，未展开）；294 findings 与 mutant 命中不回退。
- 边界（不在本轮展开）：`%AM` 宏表达式只覆盖数字、`$n`、`+ - * /` 与括号，
  其他表达式显式 `UnsupportedFeature`；Gerber 钻孔只认圆光圈，槽孔描边未展开；
  剩余 3 处缺孔复核与计数类偏差（pad 687/727、multi 74/76）仍属后续标定范围。
