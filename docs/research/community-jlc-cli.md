# 嘉立创 EDA 专业版 CLI / `.eprj3` 社区与官方线索侦察

> **状态注（2026-12-09 11:40 追加）**：本卡撰写时本机为 3.2.186（V3.2 线，无 CLI 面），故部分段落按「本机 blocked」表述。11:14 已静默升级到 **4.1.126.e878aa07**，原生 Windows 实测 --help/doctor/open/session/close 与真实 invoke 导出均已跑通（见 jlc-cli-probe.md §3.3）。下文 3.2.186 / blocked 段落为**历史时点快照**，不代表当前状态。

> 侦察日期：2026-12-09（Asia/Shanghai）。方式：官方文档 / 更新日志 / API 参考 / 第三方仓库只读检索 + 本机只读核查。
> 纪律：社区与第三方结论不作为规则或事实；推断项标 `hypothesis`；本机未跑通的能力不写「已验证」。前序本地结论见 `docs/research/jlc-cli-probe.md`、`docs/research/jlc-cli.md`。

## 官方版本门槛

- 门槛 1：CLI 内置于桌面 Pro 客户端，要求 **V4.1.70 及以上**；浏览器 / 在线版不支持会话与桥接。
  - URL: https://prodocs.lceda.cn/cn/api/guide/cli.html ；英文镜像 https://prodocs.easyeda.com/en/api/guide/cli.html
  - 访问日期: 2026-12-09 ｜ 版本/环境: Pro V4.1.70+（文档示例头 `JLCEDA Pro 4.1.x.abcdef01`）
  - 原话摘要: 「命令行客户端内置于嘉立创 EDA 专业版客户端中（版本 V4.1.70 及以上），无需单独安装」；「浏览器/在线版本不支持本文档描述的会话与桥接功能」。
  - 置信度: 官方
- 门槛 2：CLI 列入 V4.1.105 系统功能项；截至最新 V4.1.126（2026.12.04）无 CLI 移除或破坏性变更条目。
  - URL: https://pro.easyeda.com/page/update-record ；https://prodocs.lceda.cn/cn/faq/update-record/
  - 访问日期: 2026-12-09 ｜ 版本/环境: V4.1.105（2026.11.17/18）→ V4.1.126（2026.12.04，最新）
  - 原话摘要: 「The client supports CLI. EasyEDA CLI」；4.1.123 / 4.1.117 条目均为修复项。4.1.126 仍支持属 `hypothesis`（文档在线 + 无移除公告，未真机复测）。
  - 置信度: 官方（存在性）；最新版保留为 hypothesis
- 门槛 3：本机 3.2.186 属 V3.2 线，与 V4.1.x 分列，低于 4.1.70 门槛。
  - URL: https://prodocs.lceda.cn/cn/faq/client-version/
  - 访问日期: 2026-12-09 ｜ 版本/环境: 本机 build 3.2.186（2026-08-21）；历史版本页分 V3.2 / V2.2 / V2.1
  - 原话摘要: 本机 `version.txt` = `3.2.186.b52e3e87.3e236c, 08/21/2026`；历史版本页 V3.2.x 与 V4.1.x 分组并列。
  - 置信度: 官方谱系 + 本机可复现

## 线索卡

### C1-01：官方 CLI 命令族、JSON 信封；`--mcp`/`session`/`invoke` 出自官方文档
- URL: https://prodocs.lceda.cn/cn/api/guide/cli.html ；https://prodocs.easyeda.com/storage/texts/api/guide/cli-for-ai.md
- 访问日期: 2026-12-09 ｜ 版本/环境: Pro 桌面 ≥4.1.70，文档口径 4.1.x
- 原话摘要: 命令含 `activate/open/stop/doctor/session(list,close,abort)/mode(query,switch)/invoke/functions/doc(api,external,format)/format validate`；全局 `--help/--search/--mcp stdio|http`；信封 `{ok,value,logs,durationMs}`。`--mcp`、session、invoke 均为官方文档条目，非社区推测或反编译。
- 置信度: 官方
- 本地可验证命令: 无法本地验证（升级后 `lceda-pro --help` 比对）
- 对生态对齐链路的含义: 能推进——官方确认存在 CLI 面；本机当前不可达。

### C1-02：本机 `cli.js` 46B 空桩、app.js 无 CLI 面；未检索到他人公开报告
- URL: 无公开 URL；本地 `D:\EDA\JLC-EDA\resources\app\cli.js`；前序记录 `docs/research/jlc-cli-probe.md` §3.3–3.4
- 访问日期: 2026-12-09 ｜ 版本/环境: 本机 V3.2.186 / Electron 41.2.1-jlc-sa-win-x64.2，Windows 10.0.26300
- 原话摘要: `cli.js` 仅 `"use strict";` + sourcemap 注释（46B）；`app.js` 计数无 `headless/sessionId/doctor/--version/--help/commander/yargs/listen/createServer/WebSocket`。公开 GitHub / 社区未检索到同版本空桩报告；`hypothesis`：低版本裁剪桥接，非 4.1.70+ 客户端缺陷。
- 置信度: 可复现（本地计数）；传闻部分无公开信号
- 本地可验证命令: `(Get-Item "D:\EDA\JLC-EDA\resources\app\cli.js").Length`；`Select-String -Path "D:\EDA\JLC-EDA\resources\app\app.js" -Pattern "headless|sessionId|doctor|commander|WebSocket"`
- 对生态对齐链路的含义: 阻塞——本机链路当前只能 `blocked`；不要把空桩归因于官方 CLI 损坏。

### C1-03：CLI 入口为同一桌面二进制；包装器在安装目录并入 PATH；`--headless` 属 `open` 选项
- URL: https://prodocs.easyeda.com/storage/texts/api/guide/cli-for-ai.md §4.1 ；https://prodocs.lceda.cn/cn/api/guide/cli.html
- 访问日期: 2026-12-09 ｜ 版本/环境: Pro 桌面 ≥4.1.70，Windows x64 示例
- 原话摘要: 「The same binary starts the GUI and serves the CLI」；国内版名 `lceda-pro`、海外版 `easyeda-pro`；默认 `C:\Program Files\lceda-pro\lceda-pro.exe`，安装器加入 PATH，找不到时补 PATH 或用完整路径；`open [--path <value>] [--headless <boolean>]`，`--headless` 是 open 子命令选项而非全局参数。
- 置信度: 官方
- 本地可验证命令: 无法本地验证
- 对生态对齐链路的含义: 升级后正确入口是安装目录包装器 / PATH 命令；本机已证 GUI exe 直连只拉窗口，不能当 CLI。

### C1-04：Shell/排障口径：PowerShell stdout、doctor/versionMatch；env 变量清理为本地 hypothesis
- URL: https://prodocs.easyeda.com/storage/texts/api/guide/cli-for-ai.md §13 ；https://prodocs.lceda.cn/cn/api/guide/cli.html
- 访问日期: 2026-12-09 ｜ 版本/环境: Pro 桌面 ≥4.1.70，Windows
- 原话摘要: PowerShell 无法捕获该程序 stdout，建议 bash（Git Bash）或 `| Out-String` / `Start-Process -Wait -RedirectStandardOutput`；`doctor` `connected:false`=无编辑器，`versionMatch:false`→重启编辑器、持续则升级；invoke `ok:true` 仅表示代码跑完，须复核 value 与磁盘产物。
- 置信度: 官方
- 本地可验证命令: 无法本地验证（待 CLI 可用后复核）
- 对生态对齐链路的含义: 旧笔记「清掉 `ELECTRON_RUN_AS_NODE`/`LCEDA_RUN_AS_NODE`/`NODE_OPTIONS`」属本地 `hypothesis`，官方排障表未列，不得写成官方要求。

### C1-05：官方导出 API：网表/BOM/Gerber/坐标片/测试点等方法集
- URL: https://prodocs.lceda.cn/cn/api/reference/pro-api.pcb_manufacturedata.html ；https://prodocs.lceda.cn/cn/api/guide/cli.html §VIII–IX
- 访问日期: 2026-12-09 ｜ 版本/环境: Pro 桌面 ≥4.1.70；API 参考页多标 BETA
- 原话摘要: `PCB_ManufactureData` 有 `getGerberFile/getPickAndPlaceFile/getNetlistFile/getBomFile/getTestPointFile/getPcbInfoFile/getDxfFile/get3DFile/getOpenDatabaseDoublePlusFile(ODB++)/getDsnFile`；原理图侧 `SCH_ManufactureData.getNetlistFile/getBomFile/getPngFile`。
- 置信度: 官方（API 形态）；产物行为未本机实测
- 本地可验证命令: 无法本地验证
- 对生态对齐链路的含义: 能推进——升级后五类产物有官方 API 路径；BETA 签名可能变，调用前以 `doc api --class-name` 复核。

### C1-06：`PCB_PrimitivePad` 焊盘原语 API 形态
- URL: https://prodocs.easyeda.com/en/api/reference/pro-api.pcb_primitivepad.html
- 访问日期: 2026-12-09 ｜ 版本/环境: Pro 桌面 ≥4.1.70
- 原话摘要: 类实现 `IPCB_PrimitiveAPI`；`create(layer,padNumber,x,y,rotation,pad,net,hole,...)`；另有 `delete/get/getAll/getAllPrimitiveId/modify`，多数标 BETA。
- 置信度: 官方
- 本地可验证命令: 无法本地验证
- 对生态对齐链路的含义: 焊盘几何/网络读取可走文档层 API；pad 级真值不能靠单侧反解 `.eprj3` 保证。

### C1-07：`.eprj3` 结构与记录格式（官方格式章节 + `doc format`）
- URL: https://prodocs.lceda.cn/cn/api/guide/cli.html §直接生成工程文件
- 访问日期: 2026-12-09 ｜ 版本/环境: Pro 桌面 ≥4.1.70；`.eprj3` 文件夹化工程
- 原话摘要: 索引 JSON + `sch/ pcb/ panel/`；记录行 `{"type":...,"ticket":...,"id":...}||{body}|`；PCB 类型含 `DOCHEAD/META/COMPONENT/ATTR/PAD_NET/NET/POLY/LINE/LAYER/RULE`；`PAD_NET` id=`["PAD_NET",<元件id>,<焊盘号>,<局部id>]`；`doc format --class-name` 查字段。
- 置信度: 官方
- 本地可验证命令: `python3 -m tools.jlc inspect-eprj3 --project <工程路径>`（只读，见 `tools/jlc/eprj3.py`）
- 对生态对齐链路的含义: 能推进——仓库摄取口径与官方格式一致；字段歧义以 `doc format` 为准。

### C1-08：pad-truth 719/8 异常：未检索到公开已知 bug
- URL: 无公开 URL；本机观察 `runs/2026-12-09/D03-align/294/alignment-report.json`、`docs/research/ecosystem-alignment-checks-2026-12-09.md` §719/8
- 访问日期: 2026-12-09 ｜ 版本/环境: 294 真实板（rev3-4layer），本机导出包
- 原话摘要: FAQ/更新日志/GitHub/社区均未检索到「`padCount` 与焊盘数组条数不符/截断」同类报告或修复条目。`hypothesis`：导出脚本取数范围/API 过滤所致，或旧版客户端缺陷；≥4.1.70 复测前不能定性为官方 bug。
- 置信度: 传闻（无公开信号）；本地计数可复现
- 本地可验证命令: `python3 -m tools.jlc.alignment --project <工程> --export <生产包> [--out report.json]`（复现 `pads_truth_vs_gerber` fail 与 719/8 留痕）
- 对生态对齐链路的含义: 阻塞——pad-truth 覆盖不可作焊盘真值；需升级后用 API 重导并复核计数。

### C1-09：第三方桥/MCP 与器件转换工具的边界
- URL: https://lobehub.com/mcp/sysoteile-easyeda-mcp ；https://odel.app/modules/biosshot/easyeda-copilot ；https://glama.ai/mcp/servers/anwarminarso/a2n-easyeda-mcp ；https://pypi.org/project/easyeda2kicad/
- 访问日期: 2026-12-09 ｜ 版本/环境: 第三方项目；README 前置 Pro desktop v2.3.0+
- 原话摘要: sysoteile/easyeda-mcp 为双组件（72 工具 MCP Server + 267 方法桥接扩展，WebSocket :18601），Manufacturing 含 `generate_bom/generate_netlist/export_document`；另有 easyeda-copilot、a2n-easyeda-mcp、easyeda-mcp-pro。`easyeda2kicad.py` 仅按 lcsc_id 转换 symbol/footprint/3D 到 KiCad 库，不导出工程级 netlist/BOM/Gerber/PNP。
- 置信度: 传闻（第三方，未本机复现）；PyPI 描述可复现
- 本地可验证命令: 无法本地验证
- 对生态对齐链路的含义: 需换路径（备选）——官方 CLI 不可用时再评估；仍依赖桌面客户端与 `eda.*` API；easyeda2kicad 不纳入对齐路径。

### C1-10：扩展广场第三方导出插件；官方 SDK 非独立 CLI 分发物
- URL: https://jlc-ext.com/item/fangs233/fangs-hyper-export ；https://github.com/easyeda/pro-api-sdk ；https://github.com/easyeda/easyeda-api-sdk
- 访问日期: 2026-12-09 ｜ 版本/环境: 插件 fangs233 v1.3.1；SDK Apache-2.0
- 原话摘要: 「超级导出」PCB 侧支持 Gerber/BOM/坐标/测试点/3D/PDF/网表/飞针/PCB 信息批量导出，自述测试阶段；官方 SDK 用于编译 `.eext` 扩展包，仓库不提供独立 CLI 二进制。
- 置信度: 传闻（插件未实测）；SDK 为官方
- 本地可验证命令: 无法本地验证
- 对生态对齐链路的含义: 插件为半自动备选，自动化链路不优先依赖；SDK 是自研桥的扩展侧起点。

## 结论

- **CLI 是否官方支持**：是。官方文档明确桌面 Pro 客户端内置 CLI + 本地桥接，是 AI 驱动编辑器的推荐路径；命令族、会话、`invoke`、`--mcp` 均有官方依据。**边界**：仅桌面 Pro ≥ V4.1.70（最新 V4.1.126，2026-12-04）；浏览器/在线标准版不支持 session/bridge；本机 V3.2.186 无 CLI 面属版本低于门槛的预期表现，不是 CLI 损坏。
- **最可能可用的入口**：升级桌面 Pro ≥4.1.70 → `doctor` 探活 → `open --path <.eprj3> [--headless true]` 取 sessionId → `invoke --code-file <导出脚本>` 调 `SCH_/PCB_ManufactureData` 导出 netlist/BOM/Gerber/PNP → 磁盘复核存在、非空、计数与 sha256 → `session close --destroy`；另可 `--mcp stdio|http` 暴露为 MCP 服务。
- **升级后需本地验证的 3 条命令与判据**：
  1. `lceda-pro --help` —— 帮助头打印产品名与版本；命令列表含 `activate/open/stop/doctor/session/mode/invoke/doc/format`，全局标志含 `--search/--mcp`。
  2. `lceda-pro doctor` —— 返回 JSON `ok:true`；`value.connected` 无编辑器时 false、打开后 true；`bridgeVersion/versionMatch` 不为 null。
  3. `lceda-pro open --path <工程.eprj3> --headless true` —— 回 `value.sessionId` 与 `renderId`；无超时残留会话，收尾 `session close --session <id> --destroy`。
- **无有效信号**：① 各版本 `resources/app/cli.js` 空桩的他人公开报告（Pro/Std 均未检索到）；② `.eprj3` `PAD_NET/padCount` 导出数量不符/截断的官方已知 bug 条目；③ 独立于桌面客户端分发的官方 CLI 包装器（未检索到）。
- **对齐链路判定**：当前本机 `blocked`（版本低于门槛）；升级 ≥4.1.70 后官方 CLI 路径可推进；复测前第三方桥与插件只列备选，不计入已验证链路。
