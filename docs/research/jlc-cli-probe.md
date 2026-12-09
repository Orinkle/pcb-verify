# JLCEDA 专业版 CLI 可用性侦察（2026-12-09）

> 只读：未安装软件、未改 PATH/注册表/仓库代码、未 push。结论均为当日实测；未跑通标 `blocked`，不把 mock 写成 verified。

## 1. 环境

- Windows 10.0.26300.0，PowerShell 5.1；WSL2 Ubuntu 26.04（内核 6.18.58.1-microsoft-standard-WSL2，用户 `zjk`，发行版 `Ubuntu`）。
- 仓库：`/home/user/WorkBuddy/JLC/pcb-verify`（UNC `\\wsl.localhost\Ubuntu\home\zjk\WorkBuddy\JLC\pcb-verify`）。
- 两侧均无 `ELECTRON_RUN_AS_NODE` / `LCEDA_RUN_AS_NODE` / `LCEDA_CLI_CTX` / `NODE_OPTIONS` / `LCEDA_PRO_HOME`。

## 2. 结论

**判定：`blocked` —— 本机没有可用的 lceda-pro CLI。**

- `blocked: cli-not-found`：WSL/Windows PATH 均无 `lceda-pro` / `lceda` / `easyeda-pro` / `easyeda`，也无独立 CLI 包装器。
- `blocked: requires-gui`：盘内有桌面客户端 `D:\EDA\JLC-EDA\lceda-pro.exe`（Electron），实测只拉起 GUI：不解析子命令、不出 JSON 信封、不回 `sessionId`、`--headless` 被忽略。
- 代码核查：`app.js` 无 `headless` / `sessionId` / `doctor` / `--version` / `--help` / commander/yargs；无 `listen` / `createServer` / `WebSocket`；`resources/app/cli.js` 为 46B 空 stub。
- 适配层自证：`python3 tools/jlc/cli.py probe` → `{"ok":false,"reason":"cli-not-found","available":false,...}`，退出码 1。
- 客户端有本地激活记录（`HALF_OFFLINE`，`https://pro.lceda.cn`），登录态不等于 CLI 桥接；本 build 内未发现命令桥接。与 2026-12-07 旧结论方向一致，今日新增实测 GUI 客户端在 `D:\EDA\JLC-EDA`，但同样不提供命令面。

## 3. 实测记录

### 3.1 PATH 查找

| 侧 | 命令 | 结果 | 退出码 |
|---|---|---|---|
| WSL | `command -v lceda-pro/lceda/easyeda-pro/easyeda` | 均 NOTFOUND | 1 |
| Windows | `Get-Command` 同名四个 | 均 NOTFOUND | — |

### 3.2 安装路径清点

- 注册表：`嘉立创EDA(专业版) 3.2.186`，`InstallLocation=D:\JLC_EDA\`（陈旧，探测前不存在）；另有 `嘉立创下单助手 5.1.25`（非 EDA CLI）。
- 实际目录 `D:\EDA\JLC-EDA\`：`lceda-pro.exe` 223,314,544B；`resources/app/` 含 `app.js` 2,655,511B、`cli.js` 46B、`package.json`（`main: ./app.js`）、`version.txt`、`editor.ini`；`node_modules` 仅 `sqlite3`。
- 版本：`version`=`v41.2.1-jlc-sa-win-x64.2`；`version.txt`=`3.2.186.b52e3e87.3e236c, 08/21/2026`。开始菜单快捷方式裸启 exe，无参数。
- 已查无 EDA 命令/目录：`C:\Program Files`、`C:\Program Files (x86)`、`%LOCALAPPDATA%\Programs`、`%LOCALAPPDATA%\Microsoft\WindowsApps`、`D:\toolbox`、`D:\Program Files`、`D:\Applications`、`D:\Program Files (x86)`；WSL `/opt`（仅 WorkBuddy）、`~/.local/bin`、`/usr/local/bin`、`~/bin`。`%LOCALAPPDATA%\LCEDA-Pro` 仅 Electron 缓存（`cache.x64.3`/`cache.model.2`/`updater`）；WSL `find -maxdepth 5` 名称含 `lceda`/`easyeda`/`lcpro`：0 命中。

### 3.3 二进制限时探测（超时 kill 进程树）

四次横幅一致（乱码边框不影响字段）：`app 3.2.186.b52e3e87`、`electron 41.2.1-jlc-sa-win-x64.2`、`node 24.14.1`、`chrome 146.0.7680.188`、`win32/x64`、`libDirs=[D:\JLC_EDA\LCEDA-Pro\libraries]`（陈旧）。

| 调用 | 时限 | 结果 | stdout | stderr |
|---|---|---|---|---|
| `--version` | 30s | TIMEOUT-KILLED pid 7088 | 仅横幅；无版本行/信封 | 空 |
| `--help` | 30s | TIMEOUT-KILLED pid 12556 | 仅横幅；无 help | 空 |
| `doctor` | 30s | TIMEOUT-KILLED pid 19132 | 仅横幅；无 connected/bridgeVersion | 空 |
| `open --path \\wsl.localhost\Ubuntu\...\fixtures\blink --headless true` | 60s | TIMEOUT-KILLED pid 7404 | 仅横幅；无 sessionId；headless 被忽略 | 空 |

- 四次均无 `{"ok":...}` 信封、无 `sessionId`，进程均未自行退出。副作用：首次启动在陈旧路径 `D:\JLC_EDA\LCEDA-Pro\` 重建 5 个空骨架子目录；fixture md5 复核未变（`9e92967f…`），未改工程文件。

### 3.4 包内代码核查（只读扫描 `app.js`）

- 计数：`process.argv`=9；`headless` / `sessionId` / `doctor` / `--version` / `--help` / `commander` / `yargs` / `--open` / `--export` / `listen(` / `createServer` / `WebSocket` 均为 0。
- argv 用途：单实例 relaunch；open-file 路径入 argv；日志打印 ARGV；唯一开关 `--edaDebug`。远程模块由 `editor.ini` 从 `modules.lceda.cn` 加载；`mcp`/`stdio` 命中在 base64 串与 spawn 选项，非桥接。`cli.js` 仅 `"use strict";` + sourcemap 注释。

## 4. `.eprj3` 样例判定

工具：`file`、`head -c`、`zipfile.is_zipfile` + `json.loads`。五个样例**均为 JSON 文本索引（非 zip）、可解析**；文件夹化工程，板图/页面/面板在侧车。

| 样例（相对 JLC 根） | 大小 | zip | JSON | 备注 |
|---|---|---|---|---|
| `pcb-verify/fixtures/blink/blink.eprj3` | 1698 | False | ok | md5 `9e92967f…`；`content=""`；侧车 `pcb/PCB1.epcb2`、`sch/Schematic1/{P1.esch2,.ecfg,.evar}` |
| `verify/blink/blink.eprj3` | 1698 | False | ok | 与上一条 md5 相同 |
| `pcb-verify/data/snapshots/2026-12-07/fixtures/blink/blink.eprj3` | 1698 | False | ok | 仓库快照副本 |
| `tools/easyeda-eprj3-skill/templates/project-index.eprj3` | 1825 | False | ok | md5 `2e8a3075…`；同级 `.epcb2/.esch2/.epan2/.ecfg/.evar` |
| `official/upstream/repo/board/rev3-4layer/prompt-badge-4layer.eprj3` | 2538 | False | ok | `content` 为描述；侧车 `PCB1.epcb2` 4.99MB、`P1.esch2` 7.57MB、`Panel1.epan2` |

顶层键（一致）：`name, owner_uuid, creator_uuid, created_at, updated_at, modifier_uuid, content, archive, cbb_project, thumb, ticket, g_ticket`；`profile.boards/schematics` 引用侧车。仓库外 `D:\EDA\Projects`、`Documents\LCEDA-Pro\projects` 无 `.eprj3`。

## 5. 下一步建议（不代执行）

1. 对照官方文档/下载页确认：本机桌面包 app=`3.2.186`，而研究笔记假设「v4.1.70+ 内置命令行桥接」；确认该版本是否含桥接，或另有独立 CLI/包装器分发包。
2. 若有独立 CLI：装入 PATH 或设 `LCEDA_PRO_HOME` 指向其 `bin/`，再跑 `doctor` 验信封；`tools/jlc/cli.py` 只认 PATH / `LCEDA_PRO_HOME` / 标准目录，不会自动发现 GUI exe。
3. 验证口径：`doctor` 须 `ok=true` 且 `value.connected=true`；`open` 须回 `value.sessionId`；超时/无信封仍判 `available=false`，不产空包。
4. 不要把 `lceda-pro.exe` 当 CLI 直连；拿到官方 CLI 前，自动化链路保持 mock / `blocked` 标注。

## 6. 可复现命令

```powershell
foreach ($c in "lceda-pro","lceda","easyeda-pro","easyeda") {
  $f = Get-Command $c -ErrorAction SilentlyContinue
  if ($f) { "$c => $($f.Source)" } else { "$c => NOTFOUND" }
}
# 注册表安装记录
Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*",
  "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*",
  "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*" |
  Where-Object { $_.DisplayName -match "LCEDA|EasyEDA|嘉立创|JLC" } |
  Select-Object DisplayName, InstallLocation, DisplayVersion
# 安装目录清点：Get-ChildItem "D:\EDA\JLC-EDA" -Force
# 限时探测：30s 超时强杀进程树（--help / doctor 同口径替换参数）
$exe = "D:\EDA\JLC-EDA\lceda-pro.exe"
foreach ($a in @("--version"), @("--help"), @("doctor")) {
  $p = Start-Process $exe -ArgumentList $a -WorkingDirectory "D:\EDA\JLC-EDA" -PassThru `
       -RedirectStandardOutput "$env:TEMP\l.out" -RedirectStandardError "$env:TEMP\l.err"
  if (-not $p.WaitForExit(30000)) { taskkill /PID $p.Id /T /F; "TIMEOUT-KILLED $a" } else { "EXITED $($p.ExitCode) $a" }
}
# open --headless（60s）
$p = Start-Process $exe -ArgumentList "open","--path","\\wsl.localhost\Ubuntu\home\zjk\WorkBuddy\JLC\pcb-verify\fixtures\blink","--headless","true" `
     -WorkingDirectory "D:\EDA\JLC-EDA" -PassThru `
     -RedirectStandardOutput "$env:TEMP\l.out" -RedirectStandardError "$env:TEMP\l.err"
if (-not $p.WaitForExit(60000)) { taskkill /PID $p.Id /T /F; "TIMEOUT-KILLED open" } else { "EXITED $($p.ExitCode) open" }
```

```bash
# WSL PATH 与目录查找
for c in lceda-pro lceda easyeda-pro easyeda; do command -v "$c" || echo "$c NOTFOUND"; done
ls /opt; ls ~/.local/bin; ls /usr/local/bin
find /opt ~/.local /usr/local/bin ~/bin -maxdepth 5 \
  \( -iname '*lceda*' -o -iname '*easyeda*' -o -iname '*lcpro*' \)
# eprj3 判定（zip / JSON / magic）
python3 - <<'PY'
import zipfile, json, sys
for p in sys.argv[1:]:
    b = open(p, "rb").read()
    print(p, "size=", len(b), "zip=", zipfile.is_zipfile(p), "magic=", b[:8].hex())
    json.loads(b.decode("utf-8")); print("  json-ok")
PY
# 适配层自证
cd /home/user/WorkBuddy/JLC/pcb-verify && python3 tools/jlc/cli.py probe
```
