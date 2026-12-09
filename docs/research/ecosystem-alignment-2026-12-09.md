# 嘉立创生态对齐端到端收口（2026-12-09 D03-e2e / D03-cli）

> 仓库：`/home/user/WorkBuddy/JLC/pcb-verify`，HEAD `ea6e7cc`（本文档提交前；后续提交见 `git log`）。只读运行，未改 `tools/ design_review/ kernel/ tests/ profiles/ fixtures/`，未 push，未覆盖 `runs/2026-12-07/`。
> 证据：CLI 入口与真实导出 `runs/2026-12-09/D03-cli/`；CLI-free 对齐报告与单测 / eval 日志 `runs/2026-12-09/D03-e2e/`。真实导出走原生 Windows Python 3.13 + `tools/jlc/cli.py` + 4.1.126，非假 CLI。

## 1. 链路状态表

| 环节 | 状态 | 证据（命令 / 文件 / 退出码） |
| --- | --- | --- |
| `.eprj3` 解析 | verified | `inspect-eprj3` rc=0，`ok:true`；对齐报告 `eprj3_parse` pass（pads=6, nets=3, components=3, sheets=1） |
| CLI entry（probe / doctor / help） | verified | `D03-cli/probe.json`：`ok:true, available:true, cli:lceda-pro.exe, version:4.1.126.e878aa07, connected:true`；原生 `--help` 含 `open/stop/doctor/session/invoke/functions/doc/format`；`doctor` `ok:true`（无编辑器时 `connected:false`） |
| open / session / close | verified | `open3.json`：`ok:true, sessionId=891d8e13-…, elapsed_s=1.442`；两次真实导出 `session list` 在位，`session close --destroy` `session_close_ok=true`（`export-native.json`） |
| invoke 真实导出 | verified | `export-native.json`：blink 导出 `ok:true, elapsed_s=10.443, files_count=18, session_close_ok=true`；产物在 `D03-cli/blink/`（netlist.net、pad-truth.json、bom.csv、pnp.csv、gerber/ 9 层 + 2 DRL + FlyingProbeTesting.json、gerber.zip） |
| 落盘校验 | verified | 18 个产物落盘且非空；对齐报告 `required_files` pass 4/4；适配器复核 `value` 与磁盘字节 / 焊盘数一致，无缺件清除记录 |
| 五类产物 | verified | blink 真实导出五类齐备（netlist / BOM / Gerber / PNP / pad-truth）；294 五类仍为历史既有包样本，未用 CLI 重导 |
| 计数对齐 | partial | blink 真实导出对齐 `status=partial`，pass 4 / unknown 4 / fail 0；4 个 unknown 均有口径原因（§3.1），非链路失败 |
| alignment-report | verified | 报告 JSON 落盘并过 schema 自检；退出码映射 `aligned=0 / partial=0 / blocked=3 / blocked_by_truth=3` |

> 判定口径：CLI 成败以 **Windows 原生 PowerShell / 原生 Python** 实测为准；WSL 的 `cli-not-found` 只作环境记录，不作最终结论。

## 2. 五类产物清单

| 产物 | blink（真实导出 `D03-cli/blink/`） | 294（历史既有包） | 产生方 | 校验状态 | sha256 稳定性 |
| --- | --- | --- | --- | --- | --- |
| netlist | `netlist.net`，1112 B | `netlist.net`，489483 B | blink 为 4.1.126 真实导出；294 为历史官方包样本 | blink 3 网络 vs eprj3 nets=3（pass）；294 74 网络无 eprj3 对照（unknown） | 两次导出 stable（`47c8be6b…`） |
| BOM | `bom.csv`，172 B，3 行 | `bom.csv`，3360 B，18 聚合行 | 同上 | blink 3 行 vs PNP 3 行，行口径不可比（unknown）；294 聚合 vs 逐位号不可比 | stable（`ae8019e7…`） |
| Gerber | `gerber/` 9 层 + 2 DRL + 飞针测试 JSON，`gerber.zip` 13519 B | `gerber/` 17 文件；`gerber.zip` 513011 B | 同上 | 0 处 `%TF.FileFunction`，层身份按文件名 / G04；blink 真值 6 vs flash 10，口径不可比 | **非字节稳定**：GTL 差异为 G04 时间戳 + 未使用光圈 `%ADD15C` 0.0671 vs 0.1100（无 `D15*` 选中，几何一致）；DRL 仅时间戳行不同 |
| pick-and-place | `pnp.csv`，477 B，3 行 | `pnp.csv`，64115 B，295 逐位号行 | 同上 | 逐位号口径，不可与 BOM 聚合行直接相等 | stable（`5217b3c5…`） |
| pad-truth | `pad-truth.json`，881 B，6 条，`padCount=6` | `pad-truth.json`，1042 B，声明 719 / 数组 8 条 | 同上 | blink 6/6=1.0（ok）；294 覆盖 `8/719≈0.011127`，真值不可用 | blink stable（`332f2673…`）；294 为历史样本 |

## 3. 对齐检查结果

> 契约 `schemas/alignment-report.schema.json`；报告分 `truth_coverage / alignment_checks / mismatches` 三块。

### 3.1 blink 真实 CLI 导出（`D03-cli/blink/alignment-report.json`）——**partial**，pass 4 / unknown 4 / fail 0

真值覆盖：`declared=6, actual=6, ratio=1.0, status=ok`；`mismatches=[]`。

| 检查 | 左 | 右 | 状态 | 原因摘要 |
| --- | --- | --- | --- | --- |
| `eprj3_parse` | 4（counts 键） | usable=1 | pass | 可解析；pads=6, nets=3, components=3, sheets=1，PAD_NET 归属可用 |
| `netlist_nets` | 3 | 3 | pass | 网表网络数与工程 nets 数一致 |
| `netlist_vs_gerber_nets` | — | — | unknown | RS-274X 无网络语义，不能由焊盘数推导网络数 |
| `pads_truth_vs_gerber` | 6 | 10 | unknown | 真值按唯一 ref.pin 计数 6，Gerber 按层 flash 计数 10；口径不可比，不判 mismatch，需坐标级匹配复核 |
| `bom_vs_placement` | 3 | 3 | unknown | BOM 聚合行 vs PNP 逐位号行口径不可比；组件级 3 vs 3 待核 |
| `layers_vs_files` | — | 9 | unknown | 0 处 `%TF.FileFunction`，层身份按文件名 / G04 识别，不下结论 |
| `required_files` | 4 | 4 | pass | 必需文件齐备且非空 |
| `sha256_stability` | 1 | 1 | pass | 同目录两次哈希一致；跨次导出字节稳定性见 §2 限制 |

> 留痕：早前 CLI-free fixture 跑（`D03-e2e/blink/`）因真值在工程目录、未随 `out/` 包携带而单独判 blocked；该包携带不完整问题已由真实导出包取代，不代表工程解析失败。

### 3.2 294 历史既有包（`D03-e2e/294/alignment-report.json`）——**blocked_by_truth**，pass 2 / fail 0 / unknown 5 / blocked 1

真值覆盖：`declared=719, actual=8, ratio=0.011127, status=insufficient`。`pads_truth_vs_gerber` blocked（真值不可用，不是对齐失败）；`bom_vs_placement` unknown（18 聚合行 vs 295 逐位号行，口径不可比）；`required_files` pass 4/4；`mismatches=[]`。

**719/8 留痕**：`pad-truth.json` 1042 B，`padCount` 声明 **719**，`pads` 数组实际 **8** 条；四层铜层 flash **2263**（Top 1099 / Inner1 388 / Inner2 388 / Bottom 388），钻孔命中 766（PTH 384 + Via 380 + NPTH 2）。

**限制**：294 尚未用 CLI 重导，其 pad-truth 仍是历史 719/8 截断样本；待按 blink 同链路重导后再复核计数。

## 4. 结论

**verified（4.1.126 上入口 + 真实导出已跑通）**：`.eprj3` 只读解析；CLI probe / doctor / open / session / close；`invoke scripts/export.js` 真实导出 blink 五类共 18 个产物；落盘存在性 / 非空 / 字节与焊盘数复核；alignment 报告生成与 schema 自检；既有样本 sha256 复算；全量单测 256 OK、`tools/jlc` 26 OK、eval 5/5（§5）。

**剩余 unknown 是数据语义 / 真值口径，不是链路失败**：网表↔Gerber 网络归属（RS-274X 无网络语义）、真值 ref.pin ↔ Gerber 层 flash 计数口径、BOM 聚合行 ↔ PNP 逐位号行口径、层身份缺 `%TF.FileFunction`；这些需坐标级匹配 / 官方格式属性，不阻塞导出链路本身。

**保留限制**：① 跨次导出非字节稳定——GTL 含 G04 时间戳与未使用光圈差异（几何一致），DRL 仅时间戳行不同；netlist / pad-truth / BOM / PNP 稳定。② 294 未用 CLI 重导，其 pad-truth 仍是历史 719/8 样本。③ 导出在 Windows 侧复制目录执行（UNC cwd 会触发 CMD 回退；WSL 直跑会把 WSL 路径当 Windows 路径解析）。

**mock 边界（仍成立）**：适配层 17 个场景用例只在临时目录假二进制上回放信封与落盘，不代表真实桥接；真实链路现已在 blink 上打通，后续改动须回测该矩阵。

**历史口径（留痕，不代表当前状态）**：11:14 前本机为 3.2.186（V3.2 线）、`cli.js` 46 B 空桩，记 `blocked_pending_update`；其后入口一度标 `verified_entry`、导出 `unverified`，本轮导出跑通后升级为 `verified`。官方约束不变：CLI 只随桌面 Pro ≥ V4.1.70 提供，浏览器 / 在线版不支持 session/bridge，Web 版不进适配成功路径，只能标注「人工设计 / 手动导出」。

## 5. 最终验收

证据：`runs/2026-12-09/D03-e2e/tests-all.*`、`tests-jlc.*`、`eval-all.*`；本轮复跑 `tests` 256 / `tools/jlc` 26 / eval 5-of-5。

```text
$ python3 -m unittest discover -s tests
Ran 256 tests in 6.580s
OK
$ python3 -m unittest discover -s tools/jlc/tests -t .
Ran 26 tests in 1.840s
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

### 6.1 CLI entry（已通，原生 Windows PowerShell）

```powershell
$exe = "D:\EDA\JLC-EDA\lceda-pro.exe"
& $exe --help     # 含 open/stop/doctor/session/invoke/functions/doc/format
& $exe doctor     # JSON 信封；ok:true，无编辑器时 connected:false
& $exe open --path "<工程.eprj3>" --headless true   # 回 sessionId
& $exe session list
& $exe session close --session <id> --destroy
```

### 6.2 CLI export（已通，原生 Windows Python 3.13）

```powershell
# 在 Windows 侧复制目录执行（避免 UNC cwd 回退）；open → invoke scripts/export.js → 落盘复核 → close
python3 -m tools.jlc.cli export --project "<工程.eprj3>" --out "<生产包目录>"
# 两次导出后比对 sha256：netlist/pad-truth/bom/pnp stable；GTL/DRL 时间戳与未使用光圈差异见 §2
```

### 6.3 CLI-free 对齐与验收（已通，WSL / 仓库内）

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

## 7. 社区线索

- `docs/research/community-jlc-cli.md`（C1-01 ~ C1-10）：官方确认桌面 Pro ≥ V4.1.70 内置 CLI 与本地桥接，命令族 / session / invoke / `--mcp` 有官方依据；浏览器 / 在线版不支持会话与桥接；最新 V4.1.126（2026-12-04）；未检索到独立于桌面客户端分发的官方 CLI 包装器；第三方 MCP 桥 / 导出插件仅列备选，不计入已验证链路。
- `docs/research/community-dfm-cases.md`（C2-01 ~ C2-15）：DFM / 电源 / 防护 / 时钟 / 测试点社区案例 15 卡（3 条无有效信号 / 占位），可本地验证 0；样本量与闭环不足，不据此批材料改规则 severity，阈值须走 profile 分支。
