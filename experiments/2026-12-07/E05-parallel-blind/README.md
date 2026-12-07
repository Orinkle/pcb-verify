# E05 E05-parallel-blind

> 状态：pending｜owner: P5｜快照基线 `data/snapshots/2026-12-07/`（只读，不得修改）
> 本骨架由 P0 数据/骨架包于 2026-12-07T17:34:17+08:00 生成；结果与结论均为待填，不得编造。

## 假设

同一 case 上各变体表现排序稳定（2 轮内不自相矛盾）。

## 自变量

变体 × case × 轮次（2 轮，轮次目录分开）

## 因变量（判据）

每轮 metrics、轮间一致性、失败模式。

## 输入（快照路径与 SHA256）

| 快照路径（相对仓库根） | 类型 | SHA256 / 定位 | 说明 |
| --- | --- | --- | --- |
| `data/snapshots/2026-12-07/eval-cases/` | dir | `目录整体只读基线；逐文件哈希见 data/snapshots/2026-12-07/manifest.json` | 用例清单基线 |
| `data/snapshots/2026-12-07/blind-case-b4-run/` | dir | `目录整体只读基线；逐文件哈希见 data/snapshots/2026-12-07/manifest.json` | 既有盲测 run 基线 |
| `data/snapshots/2026-12-07/docs/blind-test.md` | file | `28e713b27b0fd7611ad74361797bee54544526803a2c4ef2e9ac8eea4d5a82ab` | 隔离冻结与评分协议 |

- 快照清单：`data/snapshots/2026-12-07/manifest.json`（manifest 自身 SHA256 见顶层 README）
- 校验命令（在快照根目录执行）：`sha256sum -c sha256sum.txt`

## commit before

`ba2657a`（快照生成时 HEAD；开工前若有新基线 commit，在此回填）

## commit after

待填（owner: P5）

## 命令

```bash
# 占位：P5 开工时补 case × 变体 × 2 轮的隔离盲测命令（依赖 P1–P4 冻结）
```

## 结果

待填（owner: P5）

## 结论

待填（owner: P5）
