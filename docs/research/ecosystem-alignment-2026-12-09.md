# 嘉立创生态对齐端到端收口（2026-12-09 D03-e2e）

> 仓库：`/home/user/WorkBuddy/JLC/pcb-verify`，起点 HEAD `c6d676a`。只读运行，未改 `tools/ design_review/ kernel/ tests/ profiles/ fixtures/`，未 push，未覆盖 `runs/2026-12-07/`。
> 纪律：`blocked` 不写成 `verified`；假 CLI 测试不等于真实客户端导出；真实导出分支本会话未执行，不伪造成功。证据目录 `runs/2026-12-09/D03-e2e/`（`.cmd` / `.stdout` / `.stderr` / `.exit` / `alignment-report.json` / `artifacts-manifest.json`）。

## 1. 链路状态表

| 环节 | 状态 | 证据（命令 / 文件 / 退出码） |
| --- | --- | --- |
| `.eprj3` 解析 | verified | `python3 -m tools.jlc inspect-eprj3 --project fixtures/blink` → `inspect-eprj3.exit=0`，`ok:true`；对齐报告 `eprj3_parse` pass（pads=6, nets=3, components=3, sheets=1），见 `blink/alignment-report.json` |
| CLI probe | blocked_pending_update | `python3 -m tools.jlc.cli probe` → `probe.exit=1`，stdout `{"ok":false,"reason":"cli-not-found","cli":null,"available":false,"connected":false,"version":""}`；Windows native GUI 直连不出 JSON 信封（`jlc-cli-probe.md` §3.2） |
| open / session | blocked_pending_update | 本会话未取得 `sessionId`；S0 完整路径 `open --headless true` 60s 超时 kill，无 sessionId |
| invoke 导出 | blocked_pending_update | 真实导出分支（open→invoke `scripts/export.js`→解包 Gerber→核对必需文件）未对真实 CLI 执行；无本会话真实重导产物 |
| 落盘校验 | partial | 适配层具备 `value` 与磁盘一致性复核（存在性 / 非空 / 字节数 / 焊盘数），仅在假 CLI 单测中回放；真实导出后的磁盘复核未做 |
| 五类产物 | partial | 本机有既有样本（blink 缺 BOM/PNP；294 五类齐全），均非本会话经真实 CLI 重导；清单 §2，sha256 两次复算一致 |
| 计数对齐 | partial | 对齐报告可本地生成：blink `blocked`（缺真值）；294 `blocked_by_truth`（真值覆盖不足），`mismatches` 为空，无确实不等项 |
| alignment-report | verified | 报告 JSON 落盘并过 schema 自检；退出码 `aligned=0 / partial=0 / blocked=3 / blocked_by_truth=3`：blink `blink.exit=3`，294 `rev294.exit=3` |

> 判定口径：CLI 成败以 **Windows 原生 PowerShell** 完整路径实测为准；WSL 的 `cli-not-found` 只作环境记录，不作最终结论。

## 2. 五类产物清单

| 产物 | blink 样本 | 294 样本 | 产生方 | 校验状态 | sha256 |
| --- | --- | --- | --- | --- | --- |
| netlist | `out/netlist.net`，1112 B | `netlist.net`，489483 B | 既有包 / 官方导出包；本会话未由真实 CLI 重导 | blink 3 网络 vs eprj3 nets=3（pass）；294 74 网络无 eprj3 对照（unknown） | 两次复算一致 |
| BOM | 无样本 | `bom.csv`，3360 B，18 聚合行 | 官方导出包既有样本 | 与 PNP 口径不同（聚合 vs 逐位号），不判 mismatch；BOM 数量合计 294 vs PNP 位号 295，组件级差 1 待核 | 稳定 |
| Gerber | `out/gerber/`，13 文件 | `gerber/`，17 文件；`gerber.zip` 513011 B | 既有包样本 | kernel 解析 294 铜层 flash 2263（Top 1099 / Inner1 388 / Inner2 388 / Bottom 388）；0 处 `%TF.FileFunction`，层身份按文件名 / G04 识别 | 逐文件复算一致 |
| pick-and-place | 无样本 | `pnp.csv`，64115 B，295 逐位号行 | 官方导出包既有样本 | 逐位号口径，不可与 BOM 聚合行直接相等 | 稳定 |
| pad-truth | `fixtures/blink/pad-truth.json`，841 B，6 条（工程目录，不在 `out/`） | `pad-truth.json`，1042 B，声明 `padCount=719`、数组 **8** 条 | 既有包样本 | blink 6 条 vs eprj3 pads=6 一致；294 覆盖 `8/719≈0.011127`（1.11%），真值不可用 | 文件哈希稳定；重复导出稳定性未覆盖 |

## 3. 八项对齐检查结果

> 契约 `schemas/alignment-report.schema.json`（schema_version 1.0.0）；报告分三块：`truth_coverage`（真值覆盖）、`alignment_checks`（可判定检查）、`mismatches`（双方可信且口径可比、确实不等的项）。下列为当前代码（HEAD `c6d676a`）实跑。

### 3.1 blink（`blink/alignment-report.json`）——顶层 **blocked**，pass 3 / fail 1 / unknown 4，rc=3

| 检查 | 左 | 右 | 状态 | 原因摘要 |
| --- | --- | --- | --- | --- |
| `eprj3_parse` | 4（counts 键） | usable=1 | pass | 可解析；pads=6, nets=3, components=3, sheets=1，PAD_NET 归属可用 |
| `netlist_nets` | 3 | 3 | pass | 网表网络数与工程 nets 数一致 |
| `netlist_vs_gerber_nets` | — | — | unknown | RS-274X 无网络语义，不能由焊盘数推导网络数 |
| `pads_truth_vs_gerber` | — | — | unknown | 导出目录 `out/` 缺 `pad-truth.json`；真值在工程目录 `fixtures/blink/pad-truth.json`，未随包携带 |
| `bom_vs_placement` | — | — | unknown | 缺 `bom.csv` / `pnp.csv` |
| `layers_vs_files` | — | 9 | unknown | 0 处 `%TF.FileFunction`，层身份按文件名识别，不下结论 |
| `required_files` | 3 | 4 | fail | 缺失或为空：`pad-truth.json` |
| `sha256_stability` | 1 | 1 | pass | 同目录两次哈希一致；重复导出稳定性不在覆盖范围 |

说明：blink 真值放在工程目录、未进导出目录，故 `--export fixtures/blink/out` 单独判 blocked；是包携带不完整，不是工程解析失败。`mismatches=[]`。

### 3.2 294（`294/alignment-report.json`）——顶层 **blocked_by_truth**，pass 2 / fail 0 / unknown 5 / blocked 1，rc=3

真值覆盖：`declared=719`，`actual=8`，`ratio=0.011127`，`status=insufficient`（下限 0.95）。

| 检查 | 左 | 右 | 状态 | 原因摘要 |
| --- | --- | --- | --- | --- |
| `eprj3_parse` | — | — | unknown | 包内无 `.eprj3` 索引，工程侧未解析 |
| `netlist_nets` | 74 | — | unknown | 无工程计数对照，仅记录网表侧 74 网络 |
| `netlist_vs_gerber_nets` | — | — | unknown | RS-274X 无网络语义 |
| `pads_truth_vs_gerber` | 8 | — | blocked | 真值覆盖不足：实际 8 / 声明 719 = 0.011127，低于 0.95；焊盘级对照被阻断，属真值不可用，**不是对齐失败** |
| `bom_vs_placement` | 18 | 295 | unknown | BOM 聚合行 vs PNP 逐位号行口径不可比，不判 mismatch；组件级参考：BOM 数量合计 294，PNP 位号 295，差异待核 |
| `layers_vs_files` | — | 12 | unknown | 0 处 `%TF.FileFunction`，层数对照仅参考 |
| `required_files` | 4 | 4 | pass | 必需文件齐备且非空 |
| `sha256_stability` | 1 | 1 | pass | 同目录两次哈希一致；重复导出需真实 CLI 复测 |

**719/8 留痕**：`pad-truth.json` 1042 B，`padCount` 声明 **719**，`pads` 数组实际 **8** 条（USB-C 脚位片段）；四层铜层 flash **2263**，钻孔命中 766（PTH 384 + Via 380 + NPTH 2）。`mismatches=[]`：阻塞点在真值侧不全，覆盖不可用的 pad-truth 不能作焊盘真值，待升级后用官方 API 重导并复核计数。

## 4. 结论

**verified（本地可复现）**：`.eprj3` 只读解析（索引 / 侧车识别，pads/nets/components/sheets 计数可用，`inspect-eprj3` rc=0）；alignment 报告生成、三块拆分与 schema 自检，退出码映射正确（blink rc=3 blocked，294 rc=3 blocked_by_truth）；既有样本 sha256 两次复算一致；全量单测 256 OK、`tools/jlc` 26 OK、eval 5/5（§5）。

**mock（假 CLI 测试，不等于真实客户端）**：适配层 17 个场景用例（probe 成功 / 缺件 / 超时 / `ok:false` / close；open 缺 sessionId；export 成功 / 缺件 / 超时 / 字节不符 / 焊盘不符 / 预置目录标记 / close 失败不掩盖原始错误）仅在临时目录假二进制上回放信封与落盘行为；不验证真实桥接，真实链路打通后须回测矩阵。

**blocked_pending_update（缺真实 CLI 链路）**：阻塞环节 `probe / open / session / invoke 导出 / 真实落盘复核`。
- 官方约束：CLI / 本地桥接只随**桌面 Pro 客户端**提供，要求 **V4.1.70 及以上**；浏览器 / 在线版不支持 `session`/`bridge`（`SYS_FileSystem` 浏览器直接 throw），**Web 版不得进入适配成功路径**，只能标注「人工设计 / 手动导出」。
- 版本现状：官方最新 **V4.1.126（2026-12-04）**；本机 build `3.2.186.b52e3e87`（2026-08-21，V3.2 线）低于门槛，精确产品版本以 S0 更新后的 `jlc-cli-probe.md` 为准；`cli.js` 46 B 空桩、无 sessionId 与版本差一致，不归因于官方 CLI 损坏。

**解除条件（三条缺一，仍 `blocked_pending_update`）**：① 本地版本 ≥ V4.1.70，`--help` 出现 `open / invoke / session / doctor / doc / format`；② `doctor` 返回 JSON 信封（`ok:true`，`bridgeVersion / versionMatch` 非 null）；③ `open --headless true` 返回 `sessionId`。任一不满足（无输出 / 超时 / 非 JSON / 无 sessionId）仍记 blocked。

**更新 / 安装约束（需用户确认，本阶段不自动执行）**：官方不支持自动更新，需手动下载；4.1.x 整包约 250–260 MB，预留 ~300 MB 流量、1–2 GB 磁盘；**不要自动安装**，等用户确认；优先装 `D:\toolbox`，不覆盖现有安装，更新前记录旧版本与路径以便回退。

## 5. 最终验收

证据：`runs/2026-12-09/D03-e2e/tests-all.*`、`tests-jlc.*`、`eval-all.*`。

```text
$ python3 -m unittest discover -s tests
Ran 256 tests in 5.890s
OK
$ python3 -m unittest discover -s tools/jlc/tests -t .
Ran 26 tests in 1.743s
OK
$ python3 eval/run_all.py
M1_open_circuit  not_equivalent  OPEN_CIRCUIT     PASS
M2_short         not_equivalent  SHORT_CIRCUIT    PASS
M3_missing_via   not_equivalent  MISSING_VIA      PASS
M4_missing_pad   not_equivalent  MISSING_PAD      PASS
baseline         equivalent      —                PASS
PASS 5/5
```

## 6. 复现步骤

### 6.1 CLI-free（本机可跑）

```bash
git clone <repo-url> pcb-verify && cd pcb-verify
python3 -m tools.jlc inspect-eprj3 --project fixtures/blink
python3 -m tools.jlc.alignment --project fixtures/blink --export fixtures/blink/out \
  --out runs/2026-12-09/D03-e2e/blink/alignment-report.json
python3 -m tools.jlc.alignment \
  --project /home/user/WorkBuddy/JLC/official/rev3-4layer-out \
  --export  /home/user/WorkBuddy/JLC/official/rev3-4layer-out \
  --out runs/2026-12-09/D03-e2e/294/alignment-report.json
python3 -m unittest discover -s tests
python3 -m unittest discover -s tools/jlc/tests -t .
python3 eval/run_all.py
```

### 6.2 CLI-enabled（桌面 Pro 更新达标、用户确认后）

```powershell
# 前提：桌面 Pro ≥ V4.1.70；安装路径以本机实际为准（优先 D:\toolbox，不覆盖现有安装）
& "<安装路径>\lceda-pro.exe" --help     # 判据 1：须含 open/invoke/session/doctor/doc/format
& "<安装路径>\lceda-pro.exe" doctor     # 判据 2：须返回 JSON 信封
& "<安装路径>\lceda-pro.exe" open --path "<工程.eprj3>" --headless true  # 判据 3：须回 sessionId
python3 -m tools.jlc.cli export --project "<工程>" --out "<生产包目录>"
```

> WSL 内 `cli-not-found` 仅作环境记录；最终判定以 Windows 原生 PowerShell 完整路径复测为准。

## 7. 社区线索

- `docs/research/community-jlc-cli.md`（C1-01 ~ C1-10）：官方确认桌面 Pro ≥ V4.1.70 内置 CLI 与本地桥接，命令族 / session / invoke / `--mcp` 有官方依据；浏览器 / 在线版不支持会话与桥接；最新 V4.1.126（2026-12-04）；未检索到独立于桌面客户端分发的官方 CLI 包装器；719/8 截断无公开已知 bug；第三方 MCP 桥 / 导出插件仅列备选，不计入已验证链路。
- `docs/research/community-dfm-cases.md`（C2-01 ~ C2-15）：DFM / 电源 / 防护 / 时钟 / 测试点社区案例 15 卡（3 条无有效信号 / 占位），可本地验证 0；样本量与闭环不足，不据此批材料改规则 severity，阈值须走 profile 分支。
