# E03 E03-truth-coverage

> 状态：pending｜owner: P3｜快照基线 `data/snapshots/2026-12-07/`（只读，不得修改）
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

待填（owner: P3）

## 命令

```bash
# 占位：P3 开工时补 coverage 开关前后的 294 与 blink 复跑命令
```

## 结果

待填（owner: P3）

## 结论

待填（owner: P3）
