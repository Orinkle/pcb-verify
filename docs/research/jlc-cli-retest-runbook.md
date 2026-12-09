# lceda-pro CLI 升级后复测 Runbook（原生 Windows）

> 适用：用户确认升级嘉立创 EDA 专业版到桌面 Pro ≥ V4.1.70（实际建议直接装最新 V4.1.126）。
> 原则：**不使用 WSL interop 跑 Electron GUI 判定 CLI**；WSL 只作 `which` 记录。
> 更新包 4.1.x 约 250–260 MB，预留 ~300 MB 流量 / 1–2 GB 磁盘；官方不支持自动更新，需手动下载安装包；**不自动安装**。

## 0. 更新前记录（不覆盖安装）

1. 记录当前安装路径与产品版本：读 `<安装目录>/resources/app/package.json`、`version.txt`、卸载项 `DisplayName` / `DisplayVersion`。
2. 记录 `resources/app/cli.js` 大小（当前 v3.2.186 为 46B 空桩）。
3. 目标安装位置优先 `D:\toolbox`，与旧版并存；不要直接覆盖 `D:\EDA\JLC-EDA`。

## 1. 版本门槛（缺一即 blocked_pending_update）

- 产品版本 ≥ `4.1.70`（官方文档门槛；更新日志显示 CLI 在 4.1.105 条目出现，建议直接用 ≥4.1.126）。
- 版本类型为 **Pro 桌面版**；Web/在线版不支持 `session` / `bridge`，不得作为自动化桥。

## 2. 三条判据（原生 PowerShell，完整路径）

```powershell
$cli = "D:\toolbox\lceda-pro\lceda-pro.exe"   # 以实际安装路径为准

& $cli --help
# 必须出现：open / invoke / session / doctor / doc / format

& $cli doctor
# 必须返回 JSON 信封，ok:true，value.connected 可判定

& $cli open --path "D:\path\to\board.eprj3" --headless true
# 必须返回 JSON，value.sessionId 非空
```

任一不满足：仍记 `blocked_pending_update`，不要写“CLI 可用”。

## 3. 通过后跑适配层

```bash
python3 tools/jlc/cli.py probe
python3 tools/jlc/cli.py open --project <工程>
python3 tools/jlc/cli.py export --project <工程> --out runs/2026-12-09/D03-cli/<board>
python3 tools/jlc/alignment.py --project <工程> --export runs/2026-12-09/D03-cli/<board> --out runs/2026-12-09/D03-cli/<board>/alignment-report.json
```

验收：
- `probe` 返回 `available:true` 且 `connected:true`。
- `export` 产出 netlist / pad-truth / Gerber / pnp，且 `value` 与磁盘字节数/条数一致。
- 失败时保留 `.failed.json` 与 `stderr_tail`，不得产出“看似成功”的空包。
- `alignment-report.json` 的 `status` 只能是 `aligned|partial|blocked|blocked_by_truth|mismatch` 之一；缺真值记 `unknown/blocked`，不算 fail。

## 4. 复测记录要求

- 每条命令记录：命令、退出码、stdout/stderr 摘要、时间。
- 与 `runs/2026-12-09/D03-e2e/` 的 CLI-free 基线对比，写清差异。
- **假 CLI 单测（17 例）只验证适配层逻辑，不代表真实客户端。**

## 5. 当前状态（2026-12-09）

- 本机 `D:\EDA\JLC-EDA\lceda-pro.exe`，产品版本 `3.2.186`（Pro），低于 4.1.70。
- `--help` / `doctor` / `open --headless true` 均被当 GUI 拉起，超时强杀，无 JSON、无 sessionId。
- 结论：`blocked_pending_update`；等待用户确认下载与安装。

> **状态更新（2026-12-09 11:14 追加）**：用户已完成升级，`D:\EDA\JLC-EDA` 现为 **4.1.126**；本 §5 为升级前快照，不再代表当前状态。最新实测与复现命令见 `jlc-cli-probe.md` §3.3；§2–§4 的「如何复测」仍适用，结论须写成 `cli_available` 而非 `blocked_pending_update`。
