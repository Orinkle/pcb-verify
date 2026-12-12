# D1 | 真实 KiCad 工程获取与 ipcd356 实测

> 可行性实测（非格式走查）。实测时间 2026-12-09（Asia/Shanghai）；环境 WSL2 Ubuntu，Linux 6.18 x86_64；
> `kicad-cli` 10.0.7，路径 `~/.local/bin/kicad-cli`；仓库 HEAD（before）`4794ef56e88e8eca85bedd1dcec4214f6aa02535`。
> 下载的工程与原始产物只放在仓库外暂存区 `/mnt/d/Temp/d1/staging/`；仓库内只落本文件与 `runs/2026-12-09/kicad-source/` 下的记录。

## 1. 来源清单

### 1.1 被测板（真实开源 KiCad 工程）

| 项 | 值 |
|---|---|
| 仓库 | `esp-rs/esp-rust-board`（Rust ESP Board，ESP32-C3 开发板） |
| URL | https://github.com/esp-rs/esp-rust-board |
| 分支 | `master` |
| commit SHA | `efe1e8ad5c6dbc23b4365fef35af27545bc1381d` |
| 下载方式 | codeload tarball：`https://codeload.github.com/esp-rs/esp-rust-board/tar.gz/refs/heads/master`（`raw.githubusercontent.com` 本机不通，未使用） |
| tarball 大小 | 3,386,693 字节；解压后约 10 MB |
| 板文件 | `hardware/esp-rust-board/esp-rust-board.kicad_pcb`（1,837,017 字节，KiCad 格式 `version 20211014`，附带同名 `.kicad_pro`） |
| 许可证 | CERN-OHL-P v2（CERN Open Hardware Licence Version 2 - Permissive），文件 `LICENSE-CERN-OHL` |
| 暂存路径 | `/mnt/d/Temp/d1/staging/esp-rust-board/` |

### 1.2 写出器源码参照（用于核对字段/单位，非被测板）

| 项 | 值 |
|---|---|
| 仓库 | `KiCad/kicad-source-mirror`，分支 `master`，commit `246163e0b4651f85708de5f50aeabc7cf3bae340` |
| 写出器 | `pcbnew/exporters/export_d356.cpp`（`IPC356D_WRITER`）；CLI 接入 `kicad/cli/command_pcb_export_ipcd356.cpp`；QA 测试 `qa/tests/pcbnew/test_d356_export.cpp` |
| 本地副本 | `/mnt/d/Temp/d1/staging/kicad-src/ref/` |

### 1.3 候选评估记录

通过 GitHub API 树接口核查过带 `.kicad_pcb` 的候选（均未下载进仓库）：
`esp-rs/esp-rust-board`（选用，板文件 1.84 MB、带 `.kicad_pro`）、`tjhorner/upsy-desky`、`im-tomu/tomu-hardware`、`SimonMerrett/SOICbite`、`Hanqaqa/PCB_Business_Card`、`Open-Smartwatch/open-smartwatch-light`、`Neotron-Compute/Neotron-Pico`。
选用理由：板上有足够数量焊盘（源板 240 个组件焊盘 + 216 个过孔），网络完整，且工程自带 `.kicad_pro`；KiCad 主仓库体积过大，未整体下载。

## 2. 实跑记录

### 2.1 主跑命令与退出码

脚本首行显式 `export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"`（login shell 外 `kicad-cli` 不在 PATH）。

```
kicad-cli pcb export ipcd356 -o /mnt/d/Temp/d1/staging/esp-rust-board.ipc-d-356 \
  /mnt/d/Temp/d1/staging/esp-rust-board/hardware/esp-rust-board/esp-rust-board.kicad_pcb
```

- 退出码：`0`（`runs/2026-12-09/kicad-source/exit-code.txt`）
- stdout：`Successfully created IPC-D-356 file`（`stdout.txt`）
- stderr：空（`stderr.txt`，0 字节）
- 原始产物：`esp-rust-board.ipc-d-356`，39,771 字节，491 行（`runs/2026-12-09/kicad-source/esp-rust-board.ipc-d-356`）

### 2.2 裸工程（无 `.kicad_pro`、无原理图）探针

把板文件单独复制到暂存目录 `bare/`（同目录无 `.kicad_pro` / `.kicad_sch`）后再跑同一命令：

- 退出码：`0`，stdout 同样为 `Successfully created IPC-D-356 file`；记录数 456，与完整工程跑一致。
- 副作用：CLI 在裸板旁写了一个 sidecar `board.kicad_prl`。
- 结论：该导出**不要求** `.kicad_pro`，只读取板文件；工程文件缺失不阻塞导出。命令记录见 `command.txt` 第二节。

### 2.3 CLI 可用选项

`kicad-cli pcb export ipcd356 --help` 仅提供位置参数 `INPUT_FILE` 与 `-o/--output`；没有「不导出未连接焊盘」「单位选择」之类开关。

## 3. 产物字段核对

### 3.1 总体格式

- 格式声明：`P  VER   IPC-D-356A`；每记录定宽 80 列；属性记录以 `P  ` 开头，结束记录 `999`。
- 单位记录：`P  UNITS CUST 0`。按写出器源码注释，`CUST 0` 为 **decimils / 角度**（1 decimil = 0.1 mil = 0.00254 mm）；坐标与尺寸均为 decimil，旋转角为度。
- 记录按网络名排序（写出器 `stable_sort` by net）。

### 3.2 记录类型（opcode，列 1–3）

| opcode | 含义（源码判定） | 本板数量 |
|---|---|---:|
| `317` | 通孔焊盘或通孔过孔（非 SMD、非机械孔、非盲埋孔） | 250（216 过孔 + 34 通孔焊盘） |
| `327` | SMD / 连接器 / 非组件焊盘 | 204 |
| `367` | 机械孔（NPTH） | 2 |
| `307` | 盲孔/埋孔（带 `027` 表面焊盘续行） | 0 |
| `027` | 盲埋孔表面焊盘续行（不是独立焊盘） | 0 |

### 3.3 列布局（写出器 `fprintf` 格式串与 QA 测试双重核对）

`%03d%-14.14s   %-6.6s%c%-4.4s%c` 后接孔位/几何字段。

| 列（1-based） | 宽度 | 字段 | 产物示例 |
|---|---:|---|---|
| 1–3 | 3 | opcode | `327` |
| 4–17 | 14 | netname（或 `Mxxxx` 别名） | `+3V3` / `M0000` |
| 18–20 | 3 | 填充空格 | — |
| 21–26 | 6 | refdes | `C3`、`VIA`、`J1` |
| 27 | 1 | 引脚分隔符：有引脚为 `-`，无引脚（过孔）为空格 | `-` |
| 28–31 | 4 | pin（焊盘编号） | `1`、`A8`、`10` |
| 32 | 1 | 中点标记：`M` = 网中访问点（过孔/无名铜皮），空格 = 器件端脚 | `M` / 空格 |
| 33–38 | 6 | 钻孔：`DddddP/U`（孔径 decimil，P 金属化 / U 非金属化）；无孔为 6 空格 | `D0300P` |
| 39–40 | 2 | 访问层码 `Axx` | `A01` |
| 41–47 | 7 | X 坐标 `X+07d`（decimil） | `X+059200` |
| 48–54 | 7 | Y 坐标 `Y+07d`（decimil，Y 轴相对 KiCad 翻转） | `Y-035869` |
| 55–58 | 4 | X 焊盘尺寸 `X04d` | `X0220` |
| 59–62 | 4 | Y 焊盘尺寸（圆焊盘写 0） | `Y0244` |
| 63–65 | 3 | 旋转角 `R03d`（度） | `R270` |
| 70–71 | 2 | 阻焊标记 `Sx`（列 69 留空） | `S2` |
| 75–80 | 6 | 盲埋孔层续行 `LxxLxx`；否则 6 空格 | — |

### 3.4 netname / refdes / pin / x / y 实测证据

已连接 SMD 焊盘（netname 内联、refdes `C3`、pin `1`、X/Y 齐全）：

```
327+3V3             C3    -1          A01X+059200Y-035869X0220Y0244R270 S2
```

已连接通孔焊盘（refdes `U4`、pin `2`、钻孔 `D0300P`）：

```
317+3V3             U4    -2    D0300PA00X+054300Y-031100X0600Y0600R000 S0
```

已连接过孔（refdes `VIA`、pin 为空、中点标记 `M`）：

```
317+3V3             VIA        MD0157PA00X+056700Y-040000X0315Y0000R000 S3
```

**结论：逐焊盘给出 netname / refdes / pin / x / y。** netname 为内联原名或 `Mxxxx` 别名；别名必须回查 `P  NNAME` 字典才能还原源网络名。

### 3.5 未连接 / 无网络焊盘的标注方式

本板存在两类「无网络」焊盘，均被写出，未被丢弃：

1. **合成未连接网络**（板上网络名为 `unconnected-(<ref>-<pin>)`）：记录 net 字段写 `Mxxxx` 别名，原名在 `P  NNAME` 字典里。本板 28 个。
   记录样例（`M0000` → `unconnected-(D9-Pad2)`）：

   ```
   327M0000            D9    -2          A01X+058989Y-038056X0630Y0335R180 S2
   P  NNAMEM0000 unconnected-(D9-Pad2)
   ```

   字典条目共 28 条（`M0000`–`M000R`），全部以 `unconnected-` 开头；无其他别名网络。

2. **真空网络（net 0 / netname 为空）**：记录 net 字段直接写 `N/C`。本板 2 个，均为 NPTH 安装孔：

   ```
   367N/C              J1         MD0256UA00X+059438Y-048151X0256Y0000R000 S0
   367N/C              J1         MD0256UA00X+057162Y-048151X0256Y0000R000 S0
   ```

**是否丢弃**：CLI 路径默认不丢弃。写出器确有 `SetDoNotExportUnconnectedPads(bool)` 开关（源码 `appendPadRecords` 中：开关为真且 `m_netCode == UNCONNECTED` 时跳过），但该开关只在 GUI 导出对话框里暴露；CLI job（`JOB_EXPORT_PCB_IPCD356`）从不调用它，构造默认值为 `false`。本次 28 个合成未连接焊盘全部保留，即为实证。

### 3.6 名字清洗规则（源码 `sanitize_d356_name`）

- 非 ASCII / 不可打印字符替换为 `?`；内联名做大写化；超过 14 字符或 canonical 撞名时改用 `Mxxxx` 别名。
- 因此产物里的内联 netname 与源网表名字符串**不保证逐字相等**（大小写、`?` 替换、别名映射三处差异），比对时需按同一规则归一化。

## 4. 单板统计（本板实测）

口径：`runs/2026-12-09/kicad-source/analyze.py` 解析原始 `esp-rust-board.ipc-d-356`，中间结果 `parsed_ipc_records.json`，汇总 `stats.json`。

### 4.1 全量记录（含过孔）

| 类别 | 数量 | 占比 |
|---|---:|---:|
| 过孔（VIA） | 216 | 47.37% |
| SMD 焊盘 | 204 | 44.74% |
| 通孔焊盘 | 34 | 7.46% |
| NPTH 机械孔 | 2 | 0.44% |
| **记录总数** | **456** | 100% |

| 网络状态 | 数量 | 占全量比例 |
|---|---:|---:|
| 已连接（有真实网络） | 426 | 93.42% |
| 合成未连接（`unconnected-*` 别名） | 28 | 6.14% |
| 真空网络（`N/C`） | 2 | 0.44% |
| 有网络的不同网络数 | 35 | — |

### 4.2 仅组件焊盘（剔除 216 个过孔）

| 口径 | 数量 | 占比 |
|---|---:|---:|
| 组件焊盘总数 | 240 | 100% |
| 已连接 | 210 | 87.50% |
| 无网络（28 合成未连接 + 2 `N/C`） | 30 | 12.50% |

### 4.3 与源板 `.kicad_pcb` 的对账

- 源板：组件焊盘 240（204 SMD + 34 通孔 + 2 NPTH），过孔 216；IPC 记录 240 + 216 = 456，数量一一对应。
- 源板网络名为 `unconnected-(...)` 的焊盘 28 个，与 IPC 别名记录 28 个一致；源板无空网络名焊盘，IPC 的 2 条 `N/C` 对应 2 个 NPTH。
- 坐标单位以写出器源码为准（decimil，Y 翻转，辅助原点）。本包自写的源板侧坐标复算因封装旋转模型简化存在残余偏差（最大 |dx| 5.95 mm、|dy| 4.95 mm，集中在旋转 QFP U3 上），**未用于逐焊盘坐标核对**；单位换算另有 QA 测试佐证（0.3175 mm = 125 decimil）。

## 5. 与现有 pad-truth 的对照

> 重要声明：本次下载的 `esp-rust-board` **不是**本项目那块板。下列数字是「该板上的实测」，不能冒充项目板的覆盖率；与现有真值的形态对比仅作路线参考。

现有真值 `fixtures/real/kicad/out/pad-truth.json`（字段 `lengthUnit=mil`，`padCount=141`，数组 `pads` 字段 `num/net/layer/x/y/rot/ref`）：

| 口径 | 真值（项目板，EasyEDA 导出） | 本板 IPC-D-356 实测 |
|---|---:|---:|
| 焊盘总数 | 141 | 240（组件焊盘口径）/ 456（含过孔） |
| 有网络 | 28 | 210（87.50%）/ 426（93.42%） |
| 无网络 | 113（80.14%） | 30（12.50%）/ 30（6.58%，全量口径） |
| 有网络比例 | 28/141 ≈ **19.86%** | 组件口径 210/240 = **87.50%**；全量 426/456 = **93.42%** |

形态差距：现有真值是低网表覆盖率（约 80% 焊盘空网络）；本次被测板是高网表覆盖率板（约 12.5% 组件焊盘无网络）。两块板的无网络成因不同（真值侧多为 EasyEDA 导出未建网，本板侧为悬空脚 / 安装孔），IPC-D-356 路线给出的覆盖率形态**不能**直接外推到项目板。

## 6. 结论

**结论：`kicad-cli pcb export ipcd356` 这条路在本机成立（成立但有前提）。**

实测成立的部分：

- 10.0.7 本机可直接导出 IPC-D-356A，退出码 0，stderr 为空；
- 逐焊盘输出 netname / refdes / pin / x / y，未连接焊盘显式标注（`unconnected-*` 别名或 `N/C`），默认不丢弃；
- 不依赖 `.kicad_pro` 与原理图，裸板文件即可导出。

前提与限制：

1. **版本依赖**：结论基于本机 `kicad-cli` 10.0.7；写出器为 `pcbnew/exporters/export_d356.cpp`，其他 KiCad 版本是否带该 CLI 子命令、字段是否一致，本次未测。
2. **工程文件**：只需 `.kicad_pcb`；CLI 会在板文件旁写 `.kicad_prl` sidecar。
3. **定宽解析**：产物为 80 列定宽文本；net 名可能是 `Mxxxx` 别名，解析器必须先读 `P  NNAME` 字典还原；内联名经过大写化与 `?` 替换，不能直接与源网表字符串逐字比对。
4. **单位**：坐标/尺寸单位是 **decimil（0.1 mil = 0.00254 mm）**，不是 mm 也不是 mil；Y 轴相对 KiCad 翻转，原点为板辅助原点；角度为度。
5. **口径**：记录包含过孔（中点访问点）；与只数组件焊盘的真值比较时，必须写明分母（组件焊盘 240 / 全量 456）。
6. **未连接丢弃开关**：CLI 未暴露「不导出未连接焊盘」选项；该行为只在 GUI 写出器 API 上可配，默认保留。
7. **样本边界**：被测板不是项目板，本报告的覆盖率数字不外推到项目板；项目板真实覆盖率需在拿到项目板 `.kicad_pcb` 后按同一流程复测。
8. **坐标复核残留**：本包源板侧坐标复算的旋转模型有简化，未作为逐焊盘坐标证据；坐标正确性以写出器源码 + KiCad QA 测试为准。

## 7. 复算方法与产物清单

复算步骤（在 WSL 内，脚本首行 `export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"`）：

1. 下载源码包（见 §1.1 URL）解压到暂存区；
2. 跑导出命令（§2.1），得到 `esp-rust-board.ipc-d-356`；
3. `python3 analyze.py`（同目录）：解析 `P NNAME` 字典与 3xx/027 记录，按 §3.3 列布局切分字段，分类统计网络状态，输出 `stats.json` 与 `parsed_ipc_records.json`；
4. 对照 `fixtures/real/kicad/out/pad-truth.json` 复核真值口径（141 / 28 / 113）。

`runs/2026-12-09/kicad-source/` 目录：

| 文件 | 内容 |
|---|---|
| `command.txt` | 主跑命令、版本、裸工程探针记录 |
| `stdout.txt` / `stderr.txt` / `exit-code.txt` | 原始 stdout、stderr、退出码 |
| `esp-rust-board.ipc-d-356` | 原始 IPC-D-356 产物副本 |
| `analyze.py` | 解析/统计一次性脚本 |
| `parse_source.py` | 源板 `.kicad_pcb` 辅助解析脚本（坐标复算用，有 §4.3 所述残留） |
| `parsed_ipc_records.json` | 逐条记录的中间解析结果 |
| `stats.json` | §4 全部汇总数字与证据样例行 |
| `devlog-block.md` | 六栏开发日志块 |
| `registry-row.md` | 登记表单行 |
