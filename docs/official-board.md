# 官方 294 器件板（rev3-4layer）取数与导出实测

> 角色：fixture（取数与实测）。日期：2026-12-04（Asia/Shanghai）。只记录本机实测；不改 `kernel/`、`schemas/`、`policy/`、`agents/`、`eval/`，不动 `fixtures/`。生产包与工程文件在仓库外 `$JLC_WORK/official/`，未入库。

## 1. 来源

- 官方仓库：https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai ；目标工程 `board/rev3-4layer/prompt-badge-4layer.eprj3`（文件夹型工程）。
- commit `84560a02a06ae3804fc7fb548f816f890463e947`，2026-12-03T14:35:20Z，消息“更新图片”；默认分支 main，pushed_at 2026-12-03T14:35:32Z；访问日期 2026-12-04。
- LICENSE：仓库内无 LICENSE 文件，GitHub API `license.spdx_id = null`（**未声明开源许可**）。
- 取数：`git clone --depth 1` 两次均 `GnuTLS recv error (-110)`，改用 codeload tarball（HTTP 200，2,746,945 B）解压到 `official/upstream/repo/`；commit SHA 取自 REST `commits/main`。

## 2. 板子规模（内部工程记录）

工程共 5 个文件、合计 **12,573,889 B（≈12.0 MiB）**：`.eprj3` 2,538 B、`pcb/PCB1.epcb2` 4,996,154 B、`sch/Schematic1/P1.esch2` 7,574,646 B、`Schematic1.ecfg` 295 B、`panel/Panel1.epan2` 256 B。

| 指标 | 实测值 | 备注 |
|---|---:|---|
| PCB COMPONENT 记录数 | 301 | 按 Unique ID 去重 296 |
| 原理图网表器件段 | **294** | 与 README “294 parts”一致 |
| PCB 侧 JSON 器件 | 295 | 多出的 U6 是嘉立创二维码标记，非贴片器件 |
| 网络数（padNet 去重） | **74** | PCB 内 NET 记录 75；原理图网表 74 个网络段 |
| 铜层数 | **4** | Top / Inner1(GND) / Inner2(5V) / Bottom |
| 板框尺寸 | 3800×1950 mil（96.5×49.5 mm） | README 标称；未从 outline Gerber 反算 bbox |
| PCB / 原理图记录总数 | 28,631 / 51,412 | PCB：LINE 19,905、VIA 2,900、FILL 925、PAD_NET 747 等 |

README 板型：32×8 红色 LED 点阵（256 颗 0402 LED），两颗 HT16K33A，CH32V203C8T6 +12 MHz 晶振，LSM6DS3TR-C IMU，三按键、USB-C、自恢复保险丝、ME6211、1×4 SWD；四层 L1 信号 / In1 GND / In2 5V / L4 信号。

## 3. CLI 导出生产包

客户端 `lceda-pro 4.1.123.e61f456f`，必须走包装器 `$JLC_WORK/tools/lceda-pro/lceda`（直跑二进制会因 `ELECTRON_RUN_AS_NODE` 报错，见知识库 11 号报告）；导出脚本复用 `$JLC_WORK/verify/export.js`。

### 命令原文

```bash
$CLI/lceda open --path <eprj3> --headless true
$CLI/lceda invoke --session <id> --ext-uuid eda --code-file .../verify/export.js --args '{"dir":".../official/rev3-4layer-out/"}' --timeout 300000
$CLI/lceda session close --session <id> --destroy
```

### 耗时

`open --headless true` **490 ms**（durationMs）；`invoke` 导出（成功那次）**13.954 s**；首次 `invoke`（写入失败，见踩坑）19.374 s。导出耗时与解析耗时分开记：13.95 s 是客户端侧打开/出图/打包时间，不计入第 4 节解析耗时。

### 产出清单（落盘 `official/rev3-4layer-out/`）

| 文件 | 字节 |
|---|---:|
| `netlist.net`（原理图 Protel2 网表） | 489,483 |
| `bom.csv` | 3,360 |
| `pnp.csv`（坐标文件） | 64,115 |
| `pcb_netlist.txt`（PCB 侧 JSON 网表） | 741,590 |
| `pcb.png`（PCB 截图） | 323,865 |
| `gerber.zip`（解包前） | 513,009 |
| `pad-truth.json`（padCount + 前 8 条样本） | 1,042 |
| `gerber/`（zip 解包 17 个条目） | — |

解包条目含 Top/Bottom/Inner1/Inner2 铜层、Top/Bottom 丝印/阻焊/钢网、outline、Document、DrillDrawing 层，PTH/NPTH/Via 三个钻孔文件，`FlyingProbeTesting.json` 与下单须知。生产包目录合计 **4,370,169 B（≈4.17 MiB）**。焊盘真值 `padCount = 719`，与 GTS 层 pads=719 互证；`pcb_bom.xlsx` 仅以 base64 随返回信封带回、未落盘；`pcbDrcPassed = false`，官方参考板 DRC **未清零**，README 提醒 AI 生成网表需人工核对、每次生成可能不同。

**踩坑（本次实测）**：目录参数必须带尾斜杠。`saveFileToFileSystem(uri, blob, fileName)` 的 `uri` 结尾非 `/` 时被识别为完整文件名、目录写入被拒；首跑 `dir` 缺尾斜杠，netlist/BOM/PnP/截图等文本文件**静默未落盘**（API 返回 false，脚本未检查返回值），补尾斜杠后第二次导出全部落盘。依据：`lceda doc api --class-name SYS_FileSystem --method-name saveFileToFileSystem` 注意 3。

## 4. 解析自检实测

用仓库现有解析器 `kernel/gerber.py`、`kernel/drill.py` 对生产包纯解析（只读调用，未改 kernel；脚本 `official/scripts/smoke_parse.py`，不 import 第三方库）。

### Gerber 各层计数

| 文件 | pads | tracks | regions | 解析 s |
|---|---:|---:|---:|---:|
| Gerber_BoardOutlineLayer.GKO | 0 | 8 | 0 | 0.000 |
| Gerber_BottomLayer.GBL | 388 | 1,828 | 8 | 0.027 |
| Gerber_BottomSilkscreenLayer.GBO | 144 | 684 | 384 | 0.066 |
| Gerber_BottomSolderMaskLayer.GBS | 8 | 0 | 0 | 0.001 |
| Gerber_DocumentLayer.GDL | 0 | 16 | 768 | 0.011 |
| Gerber_InnerLayer1.G1 | 388 | 752 | 1 | 0.033 |
| Gerber_InnerLayer2.G2 | 388 | 789 | 1 | 0.034 |
| Gerber_TopLayer.GTL | 1,099 | 3,505 | 19 | 0.032 |
| Gerber_TopPasteMaskLayer.GTP | 687 | 0 | 24 | 0.003 |
| Gerber_TopSilkscreenLayer.GTO | 0 | 4,321 | 319 | 0.031 |
| Gerber_TopSolderMaskLayer.GTS | 719 | 0 | 0 | 0.003 |

合计：**pads 3,821 / tracks 11,903 / regions 1,524**。钻孔：NPTH 2 命中/1 刀具，Via PTH 380 命中/1 刀具；钻孔命中合计 **382**（不含解析失败的 PTH Through 文件）。

### 解析耗时与内存

11 张 Gerber + 2 个钻孔文件总解析耗时 **0.2427 s**；峰值驻留内存（ru_maxrss）**21.35 MB**。解析期报错（kernel 按设计抛异常，不静默跳过）：

- `Drill_PTH_Through.DRL:398`：`UnsupportedFeature: unsupported feature: slot-drill (X43.93507Y-43.21476G85X43.93507Y-43.91476)` —— 槽孔（G85）未支持。
- `Gerber_DrillDrawingLayer.GDD:20`：`ParseError: malformed aperture definition: '%ADD13IconStar6*%'` —— 钻孔图图例层图标光圈名，非铜层。

## 5. 达标判断与差距

**结论：294 板规模在 v1 解析预算内，余量充足。** 预算口径（`docs/v1-plan.md` DoD 第 7 条）：单板解析 **< 60 s**、内存 **< 1 GB**，不要求全绿。实测解析 **0.243 s**（≪ 60 s）、峰值 **21.35 MB**（≪ 1 GB）；CLI 导出 **13.95 s** 单独记账。

差距与未覆盖项：

1. **findings 生成未验证**：本次只跑解析层（W1）纯解析；finding 产出属 W2/W3 层，不能据此声称“已出 findings”。
2. **槽孔钻孔未支持**：PTH Through 命中 G85 槽孔即抛 `UnsupportedFeature`；后续要么补槽孔解析，要么在核验策略里显式标注该结构降级处理。
3. **DRC 未清零**：`pcbDrcPassed=false`，与 README “AI 网表需人工核对”一致；本板作为规模/性能 fixture，不以全绿为目标。
4. PCB 侧 JSON 网表无扁平 `nets` 集合（网络挂在各元件 `pinInfoMap`），网络数以原理图 Protel 网表 **74** 为准。
5. 板框尺寸采用 README 标称值，未从 outline Gerber 反算包围盒复核。

## 6. 复现路径

工程与产物均在仓库外 `$JLC_WORK/official/`：`upstream/repo/` 为官方工程原样，`rev3-4layer-out/` 为生产包 + `pad-truth.json`，`scripts/` 含 `collect_stats.py` / `run_export.sh` / `process_export.py` / `reconcile.py` / `smoke_parse.py`，`stats.json` / `process-report.json` / `parse-report.json` / `reconcile.json` 为中间统计。复现顺序：`open --headless` → `invoke export.js`（`dir` 带尾斜杠）→ 解包 gerber.zip → `smoke_parse.py` 解析 → `session close --destroy`。本次未 push；大文件（Gerber/工程/截图）不入库。

## 7. W2–W4 复核后的端到端结果（同日追加）

上文 §3–§5 只跑了 W1 解析层；W2–W4 判定与 CLI 就绪后，用同一份生产包跑了端到端核验
（命令：`python3 -m kernel.cli --package "$JLC_WORK/official/rev3-4layer-out" --truth .../netlist.net --pad-truth .../pad-truth.json --out out/official`）。

| 项 | 结果 | 预算（DoD 7） |
|---|---|---|
| verdict | `unsupported`（G85 槽孔未支持，按契约阻塞） | 不要求全绿 |
| exit_code | 3 | — |
| checks | 5 项全部产出（非空跑） | — |
| findings | 17 条 | 要求「出 findings」 |
| 耗时 | 17.92 s（含解析 + 连通 + 判定 + 三份产物落盘） | < 60 s |
| 峰值内存 | 52.34 MB | < 1 GB |

按 code 计数：

| code | 条数 | 说明 |
|---|---|---|
| `MISSING_VIA` | 8 | 均为「同点多层闪片无钻孔」形态 |
| `DANGLING_TRACK` | 4 | 单端悬空走线 |
| `DRILL_HIT_UNMATCHED` | 2 | 钻孔命中处无铜 |
| `DRILL_FEATURE_UNSUPPORTED` | 1 | `Drill_PTH_Through.DRL:398` G85 槽孔 |
| `NET_SIZE_DISTRIBUTION_MISMATCH` | 1 | 网络规模分布与真值不符 |
| `PAD_COUNT_MISMATCH` | 1 | 焊盘总数与真值不符（含无网络焊盘口径差异，待标定） |
| `OPEN_CIRCUIT` | 0 | 该板未检出断网 |

诚实标注：这 17 条是**结果**，不是**已确认的板子缺陷**。官方板 DRC 本身未清零，
其中 8 条 `MISSING_VIA` 还需逐条对照 Gerber/DRL 人工复核（属封装叠层正常结构的可能性存在），
`PAD_COUNT_MISMATCH` 也可能来自 pad-truth 与铜层闪片的口径差。v1 只承诺「跑通、出 findings、
限时限内存」，缺陷真伪标定列入 v2 的夹具打磨。
