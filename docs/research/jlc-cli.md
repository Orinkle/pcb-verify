# JLCEDA 专业版 CLI（lceda-pro）研究笔记

> 适用范围：嘉立创EDA专业版桌面客户端 v4.1.70+ 内置的命令行桥接。浏览器版不支持 CLI。
> 本笔记只记录已核实的命令族 / 信封契约 / 工程结构；未在本机真实跑通过的分支一律标
> `blocked`，不写「已验证」。适配层代码见 `tools/jlc/`。

## 1. CLI 命令族

| 命令 | 用途 | 关键参数 |
|---|---|---|
| `doctor` | 探测 CLI 本体与桥接身份；不要求编辑器已打开 | 无 |
| `open --path <工程> --headless` | headless 打开工程，返回会话标识 | `--path` 工程路径；`--headless true` |
| `session list` | 列出当前活跃会话 | 无 |
| `session close --session <id> [--destroy]` | 关闭会话；适配层按幂等口径处理 | `--session`；`--destroy` 一并销毁资源 |
| `invoke --session <id> --code-file <js>` | 在已打开工程上下文里执行 JS 脚本 | `--session`、`--ext-uuid eda`、`--code-file`、`--args '<json>'`、`--timeout <ms>` |
| `doc api` | 导出 / 查看可用 API 清单 | 无 |
| `doc format` | 导出文件格式说明 | 无 |
| `format validate --file <path>` | 落盘前校验文件格式 | `--file` |
| `--mcp stdio|http` | 以 MCP 方式暴露桥接 | 顶层选项 |

包装器注意：直跑 Electron 二进制时若报 `Cannot find module .../doctor`，先清掉
`ELECTRON_RUN_AS_NODE`、`LCEDA_RUN_AS_NODE`、`LCEDA_CLI_CTX`、`NODE_OPTIONS`
（与 `scripts/detect-lceda.sh` 同口径），再走官方包装器。

## 2. 统一 JSON 信封

所有命令向 stdout 输出 JSON 信封（可能夹杂前置日志行，解析时取最后一个可解析的 JSON 段）。

顶层字段：

| 字段 | 含义 |
|---|---|
| `ok` | 布尔；**先查顶层 `ok`**，为 `false` 时看 `error.message` |
| `value` | 业务结果对象；`invoke` 场景除 `ok` 外还必须复核 `value` 与磁盘落盘 |
| `error.message` | 失败原因原文 |

常见 `value` 字段：

- `open`：`value.sessionId`（会话标识；缺失即视为打开失败）。
- `doctor`：`value.connected`（桥接是否连通）、`value.bridgeVersion`（桥接 / 客户端版本）。
- `invoke`：`value.files`（各产物字节数 / 条数）等脚本返回值。

错误处理口径：

1. 顶层 `ok=false` → 非 0 退出，信封原文保留在错误尾部（适配层截断 4KB）。
2. `ok=true` 但 `value` 缺字段 / 磁盘缺产物 → 仍判失败，不允许静默产出空包。
3. 子进程超时必须 `kill` 并回收管道；自己开的 session 在正常 / 异常路径下都要关闭。

## 3. `.eprj3` 文件夹化工程结构

`.eprj3` 是文件夹化工程（老 `.eprj2` 才是 SQLite）。典型布局：

```
MyBoard.eprj3/                  # 或工程目录下的 MyBoard.eprj3 索引文件
├── MyBoard.eprj3               # 索引 JSON：profile.schematics / sheets / pcbs / panels
├── sch/
│   └── <图名>/
│       ├── <页>.esch2          # 原理图页面（每行一条 JSON，type 决定语义）
│       ├── <图名>.ecfg         # 原理图配置
│       └── <图名>.evar         # 变量
├── pcb/
│   └── <PCB>.epcb2             # PCB 文档
└── panel/
    └── <拼板>.epan2            # 拼板
```

- 各文档文件**每行一条 JSON**，记录里的 `type` 字段决定语义。
- 索引 `profile` 下登记的原理图 / PCB / 拼板，应与落盘文件互相对得上；
  登记了但磁盘缺失的，适配层记入 `warnings`，不改动工程文件。
- 只读解析用 `python3 -m tools.jlc inspect-eprj3 --project <路径>`，不写任何文件。

## 4. Windows 侧真实调用写法

本机为 WSL Ubuntu；桌面客户端是 Windows 程序，CLI 桥接也在 Windows 侧。只读探测：

```powershell
# 1. PATH 上是否有命令
Get-Command lceda-pro, lceda, easyeda-pro -ErrorAction SilentlyContinue

# 2. 常见安装目录（不含本机专属路径）
Get-ChildItem 'C:\Program Files','C:\Program Files (x86)',`
  "$env:LOCALAPPDATA\Programs" -Directory -ErrorAction SilentlyContinue |
  Where-Object { $_.Name -match 'lceda|easyeda' }
```

定位到可执行文件后，调用形态（路径含空格必须加引号）：

```powershell
# 方式一：直接按安装目录调用 exe（示例路径，按实际安装位置替换）
& "$env:LOCALAPPDATA\Programs\lceda-pro\lceda-pro.exe" doctor

# 方式二：把安装目录加入 PATH 后，直接用命令名
lceda-pro doctor

# headless 打开工程
& "$env:LOCALAPPDATA\Programs\lceda-pro\lceda-pro.exe" `
  open --path "D:\proj\MyBoard.eprj3" --headless true

# 执行导出脚本
& "$env:LOCALAPPDATA\Programs\lceda-pro\lceda-pro.exe" `
  invoke --session <id> --ext-uuid eda `
  --code-file "D:\repo\scripts\export.js" `
  --args '{\"dir\":\"D:\\out\\\"}' --timeout 300000
```

从 WSL 只读调用 Windows 侧探测：

```bash
powershell.exe -NoProfile -Command "Get-Command lceda-pro -ErrorAction SilentlyContinue"
```

边界：WSL 内的 CLI 无法直连 Windows 桌面客户端桥接；驱动 GUI / 起 MCP server 不在
本仓库适配层范围内（见计划停止条件）。

## 5. 已知坑与处置

| 坑 | 现象 | 处置 |
|---|---|---|
| `args.dir` 缺尾斜杠 | `saveFileToFileSystem` 把 uri 当成完整文件名，文本文件静默不落盘 | 导出目录一律 `rstrip("/") + "/"`；invoke 后从磁盘复核必需文件 |
| `ok:true` 但缺产物 | 信封成功，实际 `gerber.zip` / `pad-truth.json` 未落盘 | 不能只信信封；解包 Gerber 后逐项存在性 + 非空校验，缺件即非 0、不产出空包 |
| GUI 同步时直接写文件 | 编辑器尚未一致时写盘会读到半成品 / 覆盖工程状态 | 先等工程就绪屏障、等文档一致（`waitForAllDocsConsistent` 类），再导出；适配层不直接改写工程文件 |
| 未校验格式就落盘 | 导出内容格式不合法，下游解析失败 | 落盘前走 `format validate --file`；校验通过再写文件 |
| 落盘后立即复核 | 文件刚写完，文件系统 / 桥接尚未刷稳，复核读到空文件 | 落盘后等 10–15 秒再复核一次产物完整性 |
| 超时残留会话 | 子进程挂起被强杀后，会话仍挂在客户端 | 超时路径 `kill` 进程后，finally 里关闭自己开的 session；关闭结果记入信封 |
| 路径 / 信息泄露 | 错误信封带上本机绝对路径、环境密钥 | 结果只留 basename；目录线索需显式打开；错误尾部截断 4KB |

## 6. 本机探测结论（2026-12-07）

- WSL：`command -v lceda-pro / lceda / easyeda-pro` 均无命中，`/opt/lceda-pro*` 不存在 →
  真实导出分支 `blocked`（`cli-not-found`）。
- Windows：`Get-Command lceda-pro` 无命中；`C:\Program Files`、`C:\Program Files (x86)`、
  `%LOCALAPPDATA%\LCEDA-Pro` 下均未找到 `*.exe`；该 AppData 目录只有
  `cache.model.*` / `cache.x64.*` / `updater` 缓存目录 → 客户端本体未安装或装在别处，
  真实导出分支 `blocked`（`exe-not-found`）。
- 因此本仓库只交付 mock 信封证据；不安装客户端、不驱动 GUI，未伪造任何真实导出成功记录。
