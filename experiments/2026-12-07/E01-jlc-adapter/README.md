# E01 E01-jlc-adapter

> 状态：mock 闭环 / 真实分支 blocked｜owner: P1｜快照基线 `data/snapshots/2026-12-07/`（只读，不得修改）
> 本实验只追加 `tools/jlc/`、`scripts/export-production.sh` 加固与本目录产物；不改
> `kernel/`、`tests/`、`eval/`、`fixtures/`、`SKILL.md`、`policy/`。

## 假设

用统一 JSON 契约封装 CLI 后，导出失败能被提前拒绝，而不是产出空包：
`ok:true` 但磁盘缺件、invoke 失败、子进程超时三类路径都必须非 0 退出，
且自己开的 session 在正常 / 异常路径下都被关闭。

## 自变量

- mock 信封场景：probe 成功 / doctor 失败、open 缺 sessionId、invoke 成功但缺文件、
  invoke 顶层失败、invoke 超时、close 幂等。
- 真实 CLI 探测：WSL PATH 与 Windows `Get-Command` 只读探测。

## 因变量（判据）

退出码是否符合契约、缺件清单是否完整、session 是否残留、空包是否被拒绝、
coverage 声明 / 实际计数是否正确、`.eprj3` 目录只读解析是否无误。

## 输入（快照路径与 SHA256）

| 快照路径（相对仓库根） | 类型 | SHA256 / 定位 | 说明 |
| --- | --- | --- | --- |
| `fixtures/blink/` | dir | 只读基线；逐文件哈希见 `data/snapshots/2026-12-07/manifest.json` | inspect-eprj3 解析对象 |
| `scripts/export.js` | file | 复用既有导出逻辑，不重写 | invoke 执行的 JS 脚本 |

- 快照清单：`data/snapshots/2026-12-07/manifest.json`
- 校验命令（在快照根目录执行）：`sha256sum -c sha256sum.txt`

## commit before

`ba2657a`（快照生成时 HEAD；开工前基线）

## commit after

- `61fb066`（feat(jlc)：adapter 骨架）
- `c21e945`（test(jlc)：mock CLI 信封）
- `d571280`（docs：jlc-cli 研究笔记）
- `0f6d530`（experiments：E01 记录）
- `74806c5`（docs(experiments)：回填 Windows 探测事实与 blocked 口径）

## 命令

```bash
# mock 单测
python3 -m unittest discover -s tools/jlc/tests

# 适配轮子命令族（示例）
python3 -m tools.jlc probe --cli auto
python3 -m tools.jlc open --project <工程.eprj3>
python3 -m tools.jlc export --project <工程.eprj3> --out <输出目录>
python3 -m tools.jlc close --session <id>
python3 -m tools.jlc inspect-eprj3 --project <工程.eprj3>
python3 -m tools.jlc coverage --pad-truth <pad-truth.json>

# 真实 CLI 只读探测
command -v lceda-pro lceda easyeda-pro
powershell.exe -NoProfile -Command "Get-Command lceda-pro -ErrorAction SilentlyContinue"
```

## 结果

- mock 单测：**12 / 12 通过**，0 失败 0 错误
  （`python3 -m unittest discover -s tools/jlc/tests`）。
- mock 导出 happy 路径：**1 / 1** 通过；缺件、invoke 失败、超时三类失败分支均非 0
  退出，session 在 finally 中关闭；缺件场景下本次新建的空包目录已清理，不产出空包。
- 覆盖率口径（pad-truth 声明 / 实际）：**declared 719 / actual 8 / ratio 0.011127**
  （对应官方板「声明 719 盘、数组仅 8 条样本」的已知缺口）。
- 夹具工程 `fixtures/blink` 只读解析：原理图 1、页面 1、PCB 1、拼板 0，无解析告警。
- 真实 CLI 探测：
  - WSL：`lceda-pro / lceda / easyeda-pro` 在 PATH 均无命中，`/opt/lceda-pro*`
    不存在 → `blocked`（`cli-not-found`）。
  - Windows：`Get-Command lceda-pro` 无命中；`C:\Program Files`、
    `C:\Program Files (x86)`、`%LOCALAPPDATA%\LCEDA-Pro` 下均未找到 `*.exe`，
    该 AppData 目录只有 `cache.model.*` / `cache.x64.*` / `updater` 缓存目录
    → 客户端本体未装或装在别处，`blocked`（`exe-not-found`）。
- 逐条记录见 `results.jsonl`，汇总指标见 `score.json`。

## 结论

- 适配层契约在 mock 信封下闭环：成功 / 失败 / 超时 / 缺件都有确定退出码与单行 JSON，
  会话清理在异常路径不遗漏；既有 `scripts/export.js` 的导出逻辑被复用，未重写。
- 真实导出分支本轮 **blocked**：两端均未探测到可用 CLI 可执行文件，因此只交付 mock
  证据，**没有伪造任何真实导出成功记录**。待桌面客户端 v4.1.70+ 安装并暴露
  `lceda-pro` 后，优先补真实工程的 open → invoke → 落盘复核链路，再回填本实验。
- 已知风险沿用研究笔记：`ok:true` 不等于产物落盘；`args.dir` 必须带尾斜杠；
  落盘后需等 10–15 秒再复核；GUI 同步期间不直接写工程文件。
