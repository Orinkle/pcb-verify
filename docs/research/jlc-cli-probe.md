# JLCEDA 专业版 CLI 可用性侦察（2026-12-09）

> 只读侦察：未改 PATH/注册表/仓库代码、未 push。报告分「升级后实测」与「升级前历史证据」两段；
> blink 导出 smoke 已跑通一次；294 工程复测与坐标级几何复核仍待完成，不把全量结果记为 verified。

## 1. 环境

- Windows 10.0.26300.0，PowerShell 5.1；CLI 成败以 **Windows native** 实测为准。
- WSL2 Ubuntu 26.04（内核 6.18.58.1-microsoft-standard-WSL2，用户 `zjk`，发行版 `Ubuntu`）；WSL 侧结果仅作环境记录，不作为最终结论。
- 仓库：`/home/user/WorkBuddy/JLC/pcb-verify`（UNC `\\wsl.localhost\Ubuntu\home\zjk\WorkBuddy\JLC\pcb-verify`）。
- 两侧均无 `ELECTRON_RUN_AS_NODE` / `LCEDA_RUN_AS_NODE` / `LCEDA_CLI_CTX` / `NODE_OPTIONS` / `LCEDA_PRO_HOME`。

## 2. 结论（双栏，最终判定以 Windows native 为准）

**最终判定：`cli_available`（Windows native，产品 4.1.126）。** 三条验收判据已满足 **3/3**；blink 导出 smoke 已跑通一次；`next_action=verify_294_export`（294 工程复测）。

| 字段 | 值 |
|---|---|
| `desktop_required` | `true` —— CLI / 本地桥接只随桌面客户端提供；浏览器/在线版不支持 `session`/`bridge`，`SYS_FileSystem` 仅客户端有效，浏览器调用直接 throw。 |
| `min_version` | `4.1.70` |
| `local_version` | `4.1.126`（build `e878aa07`，Pro），≥ `4.1.70` |
| `web_supported` | `false` |
| `next_action` | `verify_294_export`（用 294 工程复测导出链路、产物落盘与对齐复核） |

| 侧 | 判定 | 说明 |
|---|---|---|
| WSL | `no-cli（仅记录，不作结论）` | `which lceda-pro` / `which lceda` / `which easyeda-pro` 无结果，`command -v` 同名四个 rc=1；不用 WSL interop 跑 Electron 当判定依据。 |
| Windows native | `cli_available` | 4.1.126 完整路径实测 `--help` / `doctor` / `open --headless true` / `session list` / `session close` 均按 CLI 响应（详见第 3 节）。 |

## 3. 2026-12-09 11:14 环境更新（升级后实测，原生 Windows）

### 3.1 安装包与安装路径

- 安装包：`D:\toolbox\downloads\lceda-pro-windows-x64-4.1.126.exe`，**238,076,248 字节（227 MiB）**；SHA256 `37D7AAF239CDB4397309C20D21AEAA0D5E214973B941AA384FC35FC5883FCE36`。
- 安装路径：`D:\EDA\JLC-EDA\`；注册表 `DisplayName=嘉立创EDA(专业版) 4.1.126`、`DisplayVersion=4.1.126`、`InstallLocation=D:\EDA\JLC-EDA\`（陈旧的 `D:\JLC_EDA\` 指向已更正）。
- 产品版本实测：`resources/app/package.json` `version=4.1.126.e878aa07`；`version.txt=4.1.126.e878aa07.837f8b, 12/04/2026`；类型 **Pro**（`productName=JLCEDA_Pro`、`name=client.pro.lceda.cn`、`homepage=https://pro.lceda.cn/`）。根目录 `version=v41.2.1-jlc-sa-win-x64.6` 为 Electron/框架版本，非产品版本。
- CLI 入口：`resources/app/cli-node.js`（2,467,835B，CLI bundle；`doctor`/`sessionId`/`headless`/`invoke`/`--mcp`/`stop`/`functions` 均有命中）；`preload.js` 暴露 `__CLI_PUSH__` / `__EDA_SESSION_ID__` IPC。PATH 上无 `lceda-pro` shim，调用走完整路径 `D:\EDA\JLC-EDA\lceda-pro.exe`。

### 3.2 命令实测（原始输出存于 `D:\toolbox\downloads\lceda-*.txt`）

1. **`lceda-pro --help`** —— 命令列表：`activate`、`open`、`stop`、`doctor`、`session/{list,close,abort}`、`mode/{switch,query}`、`invoke`、`functions`、`doc/{api,external,format}`、`format/validate`；全局 flags `--help` / `--search` / `--mcp stdio|http`。判据六命令 `open/invoke/session/doctor/doc/format` 全部出现（另含 `stop`/`functions`）。
2. **`lceda-pro doctor`** —— 原始 JSON：
   `{"ok":true,"value":{"endpoint":"JLCEDAPro916f4a3f","connected":false,"bridgeVersion":null,"versionMatch":null,"resultChannel":null},"logs":[],"durationMs":3}`
   `connected:false` 为未打开编辑器时的正常态，不判失败。
3. **`lceda-pro open --headless true`** —— 原始 JSON：
   `{"ok":true,"value":{"sessionId":"4fa58b7d-4f55-4c69-a51f-cb5989114ab7","renderId":1,"path":"","headless":true},"logs":[],"durationMs":1206}`
   `session list` 见该会话 alive；`session close --destroy` 返回 closed；随后 `session list` → `{"ok":true,"value":[],"logs":[],"durationMs":0}`。

- stderr 四次均为 crashpad `TransactNamedPipe ... (0xEA)` 非致命告警，不影响信封。
- help 原文备注：PowerShell 不捕获该程序 stdout；不要用 `$x = & lceda-pro --help` 或 `> out.txt`，需用管道 `| Out-String` 或 `Start-Process -Wait -RedirectStandardOutput`。

### 3.3 真实导出 smoke（2026-12-09 11:16，原生 Windows）

- 运行方式：原生 Windows Python + 4.1.126；`tools/jlc/cli.py` 复制到 D 盘执行，非 mock CLI。
- **probe**（仓库落盘 `runs/2026-12-09/D03-cli/probe.json`）：
  `{"ok":true,"available":true,"cli":"lceda-pro.exe","version":"4.1.126.e878aa07","connected":true,"reason":"ok"}`
- **export**（操作机实录信封，仓库未留存该 JSON）：
  `{"ok":true,"files":[...18 个...],"sessionId":"a77ab97b-…","elapsed_s":10.443,"session_close":{"ok":true,"closed":true}}`
- 产物目录 `runs/2026-12-09/D03-cli/blink/`：`netlist.net`、`pad-truth.json`、`bom.csv`、`pnp.csv`、`gerber.zip`；`gerber/` 含 GTL/GBL/GTS/GBS/GTO/GBO/GKO/GTP/GDD 九层、两个 DRL（PTH/Via）、`FlyingProbeTesting.json`（另有 `PCB下单必读.txt` 说明件）。
- 重复导出稳定性（`blink/` 与 `blink2/` 两次产物哈希比对）：`netlist.net`、`pad-truth.json`、`bom.csv`、`pnp.csv` **stable**；`GTL/GBL/DRL` **DIFF**。差异明细：仅 `G04` 时间戳（`11:16:32` vs `11:16:49`）与未使用光圈 `%ADD15C,0.0671` vs `0.1100`（D15 在两侧均无 `D15*` 选中）。**重复导出非字节稳定**，原因是时间戳 + 未使用光圈；几何等价待坐标级复核。
- **alignment**（`blink/alignment-report.json`）：`status=partial`，`pass 4 / unknown 4 / fail 0 / blocked 0`，`truth_coverage 6/6=1.0`；`mismatches` 为空。

## 4. 升级前历史证据（3.2.186，仅存档；不代表当前状态）

> 以下为升级前旧包的实测与扫描结果，保留用于追溯；旧包已被 4.1.126 覆盖，当前结论以第 3 节为准。

- 旧包产品版本 `3.2.186.b52e3e87`（Pro），安装目录同为 `D:\EDA\JLC-EDA\`；注册表 `InstallLocation=D:\JLC_EDA\` 为陈旧路径（探测前不存在）。
- 旧包 `--help` / `doctor` / `open --headless true` 实测均按 GUI 启动，30s/60s 超时 `taskkill /T /F` 结束，无 JSON 信封、无 `sessionId`，stderr 空。
- 旧包代码扫描：`app.js` 中 `headless`/`sessionId`/`doctor`/`--version`/`--help`/`commander`/`yargs`/`listen(`/`createServer`/`WebSocket` 计数均为 0；`resources/app/cli.js` 为 46 字节空桩（`"use strict"; //# sourceMappingURL=cli.js.map`）。**升级后未再检查旧 `cli.js`；该文件已被新包 `cli-node.js` 取代，空桩不能作为当前无入口的依据。**
- WSL `which` / `command -v` 无结果为环境记录，不作结论。

## 5. 验收判据（3/3 已满足）

| # | 判据 | 状态 | 证据 |
|---|---|---|---|
| 1 | `--help` 出现 `open` / `invoke` / `session` / `doctor` / `doc` / `format` | ✅ 满足 | 3.2 节命令列表，六命令齐备，另含 `stop`/`functions` |
| 2 | `doctor` 返回 JSON 信封 | ✅ 满足 | `ok:true`，`endpoint=JLCEDAPro916f4a3f`；`connected:false` 为未开编辑器正常态 |
| 3 | `open --headless true` 返回 `sessionId` | ✅ 满足 | `sessionId=4fa58b7d-4f55-4c69-a51f-cb5989114ab7`；`session close --destroy` 后 list 清空 |

- blink 工程导出 smoke 已跑通一次（见 3.3）：probe `connected=true`、export `ok`、18 个产物落盘、session 正常关闭；对齐 `partial`（pass 4 / unknown 4 / fail 0，coverage 6/6）。下一步用 294 工程复测导出链路，并完成 Gerber 坐标级几何复核。

## 6. 官方约束

- CLI / 本地桥接仅桌面客户端提供，最低 V4.1.70；本机 4.1.126 达标。官方最新版 V4.1.126（2026-12-04）。
- 浏览器 / 在线版不支持 `session` / `bridge`；`SYS_FileSystem` 仅客户端有效，浏览器调用直接 throw（`web_supported=false`）。
- 官方客户端不支持自动更新，需手动下载安装包；本次安装经用户确认，安装路径 `D:\EDA\JLC-EDA\`，未覆盖其他版本目录。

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
# Windows native（最终结论依据；PATH 无 shim，用完整路径）
$exe = "D:\EDA\JLC-EDA\lceda-pro.exe"
# 注意：PowerShell 不捕获该程序 stdout，用 Start-Process -Wait -RedirectStandardOutput
$so = "$env:TEMP\lceda.out"; $se = "$env:TEMP\lceda.err"
Start-Process $exe -ArgumentList "--help" -Wait -RedirectStandardOutput $so -RedirectStandardError $se
Get-Content $so -Raw
Start-Process $exe -ArgumentList "doctor" -Wait -RedirectStandardOutput $so -RedirectStandardError $se
Get-Content $so -Raw
Start-Process $exe -ArgumentList "open","--headless","true" -Wait -RedirectStandardOutput $so -RedirectStandardError $se
Get-Content $so -Raw
Start-Process $exe -ArgumentList "session","list" -Wait -RedirectStandardOutput $so -RedirectStandardError $se
Get-Content $so -Raw
# 会话清理：session close --destroy --session <sessionId>
# 版本原始字段
Get-Content "D:\EDA\JLC-EDA\resources\app\package.json" -Raw
Get-Content "D:\EDA\JLC-EDA\resources\app\version.txt" -Raw
Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*",
  "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*",
  "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*" |
  Where-Object { $_.DisplayName -match "LCEDA|EasyEDA|嘉立创|JLC" } |
  Select-Object DisplayName, DisplayVersion, InstallLocation
```

```bash
# WSL（仅记录，不作为最终结论）
which lceda-pro lceda easyeda-pro
for c in lceda-pro lceda easyeda-pro easyeda; do command -v "$c" || echo "$c NOTFOUND"; done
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
