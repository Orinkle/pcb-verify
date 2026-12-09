# JLCEDA 专业版 CLI 可用性侦察（2026-12-09）

> 只读：未安装/更新软件、未改 PATH/注册表/仓库代码、未 push。未跑通的分支标 `blocked_pending_update`；
> 不把「升级后可能可用」写成 verified；结论只表述当前包未观察到桥接证据，不作绝对可用性断言。

## 1. 环境

- Windows 10.0.26300.0，PowerShell 5.1；CLI 成败以 **Windows native** 实测为准。
- WSL2 Ubuntu 26.04（内核 6.18.58.1-microsoft-standard-WSL2，用户 `zjk`，发行版 `Ubuntu`）；WSL 侧结果仅作记录，不作为最终结论。
- 仓库：`/home/user/WorkBuddy/JLC/pcb-verify`（UNC `\\wsl.localhost\Ubuntu\home\zjk\WorkBuddy\JLC\pcb-verify`）。
- 两侧均无 `ELECTRON_RUN_AS_NODE` / `LCEDA_RUN_AS_NODE` / `LCEDA_CLI_CTX` / `NODE_OPTIONS` / `LCEDA_PRO_HOME`。

## 2. 结论（双栏，最终判定以 Windows native 为准）

**最终判定：`blocked_pending_update`（Windows native）。** 当前安装的产品版本低于官方 CLI 门槛，现有包内未观察到命令桥接证据；待更新到达标版本后按第 5 节判据复测。

| 侧 | 判定 | 说明 |
|---|---|---|
| WSL | `no-cli（仅记录）` | `which lceda-pro` / `which lceda` / `which easyeda-pro` 无结果，`command -v` 同名四个均 rc=1；WSL 侧不作为最终结论，也不用 WSL interop 跑 Electron GUI 当判定依据。 |
| Windows native | `blocked_pending_update` | 完整路径 `D:\EDA\JLC-EDA\lceda-pro.exe` 实测 `--help` / `doctor` / `open --headless true` 均按 GUI 启动，超时 kill；未出现六命令帮助、JSON 信封或 `sessionId`。倾向根因：产品版本 `3.2.186` < 门槛 `4.1.70`。 |

## 3. 分侧实测记录

### 3.1 WSL（仅记录，非最终结论）

- `which lceda-pro` / `which lceda` / `which easyeda-pro`：均无输出（not found）。
- `command -v lceda-pro` / `lceda` / `easyeda-pro` / `easyeda`：退出码 1。
- 已查目录：`/opt`（仅 WorkBuddy）、`~/.local/bin`、`/usr/local/bin`、`~/bin`；`find -maxdepth 5` 名称含 `lceda`/`easyeda`/`lcpro`：0 命中。

### 3.2 Windows native（最终结论依据）

- 实际安装路径：`D:\EDA\JLC-EDA\lceda-pro.exe`（223,314,544B）；注册表 `InstallLocation=D:\JLC_EDA\` 为陈旧路径（探测前不存在）。开始菜单快捷方式裸启该 exe，无参数。
- 已查无 CLI 命令/目录：`C:\Program Files`、`C:\Program Files (x86)`、`%LOCALAPPDATA%\Programs`、`%LOCALAPPDATA%\Microsoft\WindowsApps`、`D:\toolbox`、`D:\Program Files`、`D:\Applications`、`D:\Program Files (x86)`；`%LOCALAPPDATA%\LCEDA-Pro` 仅 Electron 缓存。

完整路径限时探测（超时 kill 进程树）。三次启动横幅一致（乱码边框不影响字段）：`app 3.2.186.b52e3e87`、`electron 41.2.1-jlc-sa-win-x64.2`、`node 24.14.1`、`chrome 146.0.7680.188`、`win32/x64`、`libDirs=[D:\JLC_EDA\LCEDA-Pro\libraries]`（陈旧）。

| 调用（`& "D:\EDA\JLC-EDA\lceda-pro.exe" <args>`） | 时限 | 结果 | stdout | stderr | 六命令 | JSON | sessionId |
|---|---|---|---|---|---|---|---|
| `--help` | 30s | TIMEOUT-KILLED pid 12556 | 仅启动横幅；无 help 文本 | 空 | none | no | no |
| `doctor` | 30s | TIMEOUT-KILLED pid 19132 | 仅启动横幅；无 connected/bridgeVersion | 空 | none | no | no |
| `open --headless true --path \\wsl.localhost\Ubuntu\...\fixtures\blink` | 60s | TIMEOUT-KILLED pid 7404 | 仅启动横幅；headless 被忽略 | 空 | none | no | no |

- 三次均未输出 `{"ok":...}` 信封，未出现 `sessionId`，进程均未自行退出；三项均由 `taskkill /PID <pid> /T /F` 结束，无自行退出码（被 kill 前未回传 exit code）。
- 副作用：首次启动在陈旧路径 `D:\JLC_EDA\LCEDA-Pro\` 重建 5 个空骨架子目录；fixture md5 复核未变（`9e92967f…`），未修改任何工程文件；探测后无残留进程。

### 3.3 产品版本与版本类型实测（产品版本 ≠ Electron 版本）

| 来源 | 字段 | 原始值 |
|---|---|---|
| `resources/app/package.json` | `name` / `productName` / `version` | `client.pro.lceda.cn` / `JLCEDA_Pro` / `3.2.186.b52e3e87` |
| `resources/app/version.txt` | 产品构建 | `3.2.186.b52e3e87.3e236c, 08/21/2026` |
| 注册表 Uninstall | `DisplayName` / `DisplayVersion` / `Publisher` | `嘉立创EDA(专业版) 3.2.186` / `3.2.186` / `嘉立创EDA` |
| `resources/app/assets/pro-versions/` | 构建目录名 | `3.2.186.b52e3e87` |
| 安装根目录 `version` | Electron/框架版本（**非**产品版本） | `v41.2.1-jlc-sa-win-x64.2` |

- 版本类型：**Pro（专业版）**。依据：`productName=JLCEDA_Pro`、`name=client.pro.lceda.cn`、`homepage=https://pro.lceda.cn/`、DisplayName「专业版」；未发现 Std 标识。
- 产品版本判定为 **`3.2.186`**（build `b52e3e87`）；`v41.2.1-jlc-sa-win-x64.2` 是 Electron/Chromium 框架版本（启动横幅 `electron` 字段同值，与 `node 24.14.1` / `chrome 146.0.7680.188` 并列），不得当作 EDA 产品版本。

### 3.4 包内代码证据（只读扫描 `app.js` / `cli.js`）

- 计数：`process.argv`=9；`headless` / `sessionId` / `doctor` / `--version` / `--help` / `commander` / `yargs` / `--open` / `--export` / `listen(` / `createServer` / `WebSocket` 均为 0。
- argv 用途：单实例 relaunch；open-file 路径入 argv；日志打印 ARGV；唯一开关 `--edaDebug`。远程模块由 `editor.ini` 从 `modules.lceda.cn` 加载；`mcp`/`stdio` 命中在 base64 串与 spawn 选项，非桥接。
- `resources/app/cli.js` 为 **46 字节空桩**，原文：`"use strict"; //# sourceMappingURL=cli.js.map`。

## 4. 官方约束与门槛字段

| 字段 | 值 |
|---|---|
| `desktop_required` | `true` —— CLI / 本地桥接只随桌面客户端提供；浏览器/在线版不支持 `session`/`bridge`；`SYS_FileSystem` 仅客户端有效，浏览器调用直接 throw。 |
| `min_version` | `4.1.70`（桌面客户端 V4.1.70 及以上） |
| `local_version` | `3.2.186`（build `b52e3e87`，Pro），低于 `4.1.70` |
| `web_supported` | `false` |
| `next_action` | `update_or_reinstall`（`local_version < min_version`；复测达标后改为 `retest_cli`） |

- 官方最新版：**V4.1.126（2026-12-04）**。

## 5. 验收判据（三条缺一，仍记 `blocked_pending_update`）

1. `lceda-pro --help` 必须出现 `open` / `invoke` / `session` / `doctor` / `doc` / `format` 子命令；
2. `lceda-pro doctor` 必须返回 JSON 信封；
3. `lceda-pro open --headless true` 必须返回 `sessionId`。

任一条不满足（无输出 / 超时 / 非 JSON / 无 `sessionId`）仍记 `blocked_pending_update`。

## 6. 更新 / 重装建议（需用户确认，本阶段不自动执行）

- 安装包体积：4.1.x 整包约 **250–260 MB**（第三方商店参考：4.1.117=257.37 MB、4.1.105=249.86 MB，非本机实测）；建议预留 **~300 MB 流量、1–2 GB 磁盘**。
- 官方客户端**不支持自动更新**，需手动下载安装包；**不要自动安装**，等用户确认后再操作。
- 安装路径优先 **`D:\toolbox`**，不覆盖现有安装；更新前先记录当前版本（`3.2.186.b52e3e87`）与路径（`D:\EDA\JLC-EDA\`），保留旧目录/配置以便回退。

## 7. `.eprj3` 样例判定

工具：`file`、`head -c`、`zipfile.is_zipfile` + `json.loads`。五个样例**均为 JSON 文本索引（非 zip）、可解析**；文件夹化工程，板图/页面/面板在侧车。

| 样例（相对 JLC 根） | 大小 | zip | JSON | 备注 |
|---|---|---|---|---|
| `pcb-verify/fixtures/blink/blink.eprj3` | 1698 | False | ok | md5 `9e92967f…`；`content=""`；侧车 `pcb/PCB1.epcb2`、`sch/Schematic1/{P1.esch2,.ecfg,.evar}` |
| `verify/blink/blink.eprj3` | 1698 | False | ok | 与上一条 md5 相同 |
| `pcb-verify/data/snapshots/2026-12-07/fixtures/blink/blink.eprj3` | 1698 | False | ok | 仓库快照副本 |
| `tools/easyeda-eprj3-skill/templates/project-index.eprj3` | 1825 | False | ok | md5 `2e8a3075…`；同级 `.epcb2/.esch2/.epan2/.ecfg/.evar` |
| `official/upstream/repo/board/rev3-4layer/prompt-badge-4layer.eprj3` | 2538 | False | ok | `content` 为描述；侧车 `PCB1.epcb2` 4.99MB、`P1.esch2` 7.57MB、`Panel1.epan2` |

顶层键（一致）：`name, owner_uuid, creator_uuid, created_at, updated_at, modifier_uuid, content, archive, cbb_project, thumb, ticket, g_ticket`；`profile.boards/schematics` 引用侧车。仓库外 `D:\EDA\Projects`、`Documents\LCEDA-Pro\projects` 无 `.eprj3`。

## 8. 可复现命令

```powershell
# Windows native（最终结论依据；完整路径，限时超时 kill 进程树）
$exe = "D:\EDA\JLC-EDA\lceda-pro.exe"
foreach ($a in @("--help"), @("doctor")) {
  $p = Start-Process $exe -ArgumentList $a -WorkingDirectory "D:\EDA\JLC-EDA" -PassThru `
       -RedirectStandardOutput "$env:TEMP\l.out" -RedirectStandardError "$env:TEMP\l.err"
  if (-not $p.WaitForExit(30000)) { taskkill /PID $p.Id /T /F; "TIMEOUT-KILLED $a" } else { "EXITED $($p.ExitCode) $a" }
}
$p = Start-Process $exe -ArgumentList "open","--headless","true","--path",`
     "\\wsl.localhost\Ubuntu\home\zjk\WorkBuddy\JLC\pcb-verify\fixtures\blink" `
     -WorkingDirectory "D:\EDA\JLC-EDA" -PassThru `
     -RedirectStandardOutput "$env:TEMP\l.out" -RedirectStandardError "$env:TEMP\l.err"
if (-not $p.WaitForExit(60000)) { taskkill /PID $p.Id /T /F; "TIMEOUT-KILLED open" } else { "EXITED $($p.ExitCode) open" }
# 版本原始字段
Get-Content "D:\EDA\JLC-EDA\resources\app\package.json" -Raw
Get-Content "D:\EDA\JLC-EDA\resources\app\version.txt" -Raw
Get-Content "D:\EDA\JLC-EDA\version" -Raw
Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*",
  "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*",
  "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*" |
  Where-Object { $_.DisplayName -match "LCEDA|EasyEDA|嘉立创|JLC" } |
  Select-Object DisplayName, DisplayVersion, InstallLocation, Publisher
```

```bash
# WSL（仅记录，不作为最终结论）
which lceda-pro lceda easyeda-pro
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
