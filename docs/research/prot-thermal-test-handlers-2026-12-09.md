# PROT-01 / THM-01 / TEST-01 handler 实现记录（2026-12-09 D03-prot）

- 时间：2026-12-09 10:17–14:30（Asia/Shanghai）
- 仓库：`/home/user/WorkBuddy/JLC/pcb-verify`
- 起点 HEAD：`939e0e3`（`refactor(design_review): handler 按域拆模块，供并行包独占写入`）；未 push。
- 独占文件：`design_review/checks_prot_thermal_test.py`、`tests/test_design_review_prot_thermal_test.py`。
- 边界：未改 `design_review/checks.py`（S1）、`design_review/checks_power_clock.py`（S2）、
  `engine.py`、`rules.json`、`profiles/`、`kernel/`、`fixtures/`、`eval/`；
  未覆盖 `runs/2026-12-07/`；未删除已有 finding / 测试数据。

## 1. 范围与交付

把 PROT-01（外部连接器 ESD/TVS 保护）、THM-01（非 LDO 功率器件散热过孔 / 铜面积）、
TEST-01（fiducial / 测试点候选）三条规则的占位 handler（原 `_not_implemented`，
永远 unknown）替换为可判定实现。handler 签名与 `design_review.checks` 一致：
`handler(ctx, rule) -> List[dict]`；severity 沿用 `rules.json` 默认值，handler 不升级。

## 2. 判据实现

### 2.1 PROT-01 `esd_protection`（外部连接器无 ESD/TVS 或距离过远）

- 输入门控：缺 `netlist` 或 `placement` 时记 unknown，不做核对。
- 连接器候选：位号前缀 `J* / CN* / P*`（前缀只作候选筛选，不作角色判定）；
  候选集合来自 placement 与网表引脚键的并集。
- 保护器件候选：位号前缀 `D* / U*`；**角色必须由 BOM 文本关键词确认**
  （`tvs / esd / surge / transient / diode array / 压敏 / 防雷 / 保护管 / 保护二极管` 等）。
  缺 BOM 时记 unknown：候选角色（TVS/ESD、普通二极管或 IC）无法确认，
  **不得按位号前缀硬判型号**；unknown 理由中写明已枚举的连接器及其网络。
- 并联判定：已确认角色的保护器件与连接器信号网同网，视为并联到该信号口。
- 距离核对：placement 齐备时计算连接器与保护器件间距；参考口径
  `PROT_REF_DISTANCE_MM = 10.0 mm`（profile 未公布对应限值，该值仅作布局参考，
  不回写 profile）。
- 电源 / 地网络（`GND / VCC / VDD / VSS / VBAT / VBUS / VS` 等）不按信号口核对 ESD。
- finding 两类：
  1. 连接器信号网未见并联 TVS/ESD 器件；
  2. 保护器件距连接器超过参考距离。
- 口径边界：只判「有无保护器件且位置是否合理」，**不判 ESD 等级是否达标**；
  等级需回器件规格书。
- evidence 字段：`connector / net / protection_candidates / protection_confirmed /
  metric / value / coordinates_mm`。

### 2.2 THM-01 `thermal_vias`（功率器件散热过孔 / 铜面积不足）

- 输入门控：缺 `gerber_copper` 或 `placement` 时记 unknown。
- LDO 排除（归 PWR-02）：满足任一即判 LDO / 线性稳压器相关，本规则跳过并在 note 写
  「归 PWR-02」：
  - BOM 文本命中 LDO 关键词（`ldo / 稳压器 / 稳压 / 1117 / 317 / me6211 /
    ams1117 / linear regulator / vreg`）；
  - `U*` 且所属网络名含 `VIN / VOUT / VCC_IN / VDD_IN / VINn / VOUTn` 等。
- 非 LDO 功率器件候选：BOM 文本命中功率关键词（`mosfet / mos 管 / 三极管 / 功率管 /
  开关管 / driver / 驱动器 / 整流 / 桥堆 / 可控硅 / igbt`）；关键词不命中不统计，不臆断。
- 几何统计：以器件放置中心为圆心、`THM_SCAN_RADIUS_MM = 3.0 mm` 半径内：
  - 散热过孔数（`package.drills` 命中数）；
  - 铜盘面积（半径内各 flash 焊盘光圈面积求和：圆 `πr²`、方 `w·h`、腰圆近似、
    多边形外接圆 ×0.82）。
- 缺 BOM（器件角色 / 功耗）或叠层（stackup / 热阻路径）时记 unknown；已统计的过孔数 /
  铜面积只作 evidence，并在 note 逐器件留痕测量值，**不据此判定散热充分性**。
- 输入齐备时对照几何参考下限（`THM_MIN_VIAS = 1`、
  `THM_MIN_COPPER_AREA_MM2 = 6.0`，参考口径非 profile 限值）出 finding，置信度 0.5；
  finding 建议中注明具体数量 / 面积仍需按 datasheet 热阻与叠层复核。

### 2.3 TEST-01 `fiducial_testpoints`（缺少 fiducial / 测试点 / 调试接口）

- 输入门控：缺 `gerber_copper` 或 `gerber_mask` 时记 unknown。
- `placement / BOM` 缺失不阻塞：handler 仍做几何扫描，置信度降为 0.6
  （placement+BOM 齐备为 0.9），evidence 写明判据与漏检风险。
- fiducial 候选判据：表层（Top/Bottom）圆形铜盘，直径 `0.8–3.0 mm`，有阻焊开窗，
  周围 `1.5 mm` 净空环内无其它铜盘。
- 测试点候选判据：表层独立开窗铜盘；有 placement 时排除已归属器件的焊盘；
  邻盘 ≤1 视为独立。
- 两类候选均为 0 时各产一条 **advisory** finding（不阻塞）：
  - `candidate_kind: fiducial / testpoint`，`candidate_count: 0`；
  - `criteria` 写明判据；`miss_risk` 写明漏检风险；
    `placement_bom_available` 标记输入是否齐备。
- 漏检风险（缺 placement/BOM 时）：无法按位号 / 器件名确认专用测试点与 fiducial；
  可能漏检异形盘、拼版工艺边 fiducial、丝印标记或未导出的测试层。

## 3. 与 PWR-02 的边界

| 对象 | 归属规则 | 说明 |
| --- | --- | --- |
| LDO / 线性稳压器（BOM 稳压器关键词，或 `U*` 网络含 VIN/VOUT） | PWR-02 | 输入 / 输出电容距离、散热铜 / 过孔、功耗超限全部归 PWR-02；THM-01 跳过并 note 留痕 |
| 非 LDO 功率器件（MOSFET / 三极管 / 功率开关 / 驱动器 / 整流桥等） | THM-01 | 统计散热过孔数与铜面积；充分性需叠层 / 热阻 / 功耗复核 |
| 散热焊盘（器件下方覆铜 / 过孔阵列） | THM-01 | 几何口径统计；不重复产出 LDO 散热 finding |

交叉归类保持保守：LED 驱动等未命中功率关键词的器件不纳入 THM-01 统计；
LDO 判定同时看 BOM 文本与网络名，任一命中即归 PWR-02，避免两边重复报。

## 4. 输入门控现状（重要留痕）

- `engine.py` 本版 `has_bom / has_stackup` 恒为 `False`（未接 BOM / 叠层装载）；
  规则 `required_inputs` 含 `bom / stackup` 时，门控在 handler 之前记 unknown 并跳过。
- 因此本轮四块板实跑中，PROT-01 / THM-01 / TEST-01 均为**门控 unknown**；
  handler 内部的正例 / 负例 / 角色判定分支由 `tests/test_design_review_prot_thermal_test.py`
  直接构造 `ReviewContext` 覆盖。
- handler 自带 BOM 扫描（`package_dir` 下 `bom.csv / bom.tsv / bom.txt`）；
  待 engine 接入 BOM / 叠层装载后，现有 handler 可直接参与判定，无需改 handler 契约。

## 5. 四块板结果（`runs/2026-12-09/D03-prot/<board>/`）

profile `profiles/jlc-2026-11.json`，默认 advisory 模式。

| 板 | 退出码 | blocker | important | advisory | unknown | PROT-01 | THM-01 | TEST-01 |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |
| blink | 0 | 0 | 0 | 0 | 7 | unknown（缺 bom） | unknown（缺 bom/stackup） | unknown（缺 bom） |
| M1_open_circuit | 0 | 0 | 0 | 0 | 7 | unknown（缺 bom） | unknown（缺 bom/stackup） | unknown（缺 bom） |
| rev3-4layer（294） | 0 | 380 | 0 | 0 | 7 | unknown（缺 bom） | unknown（缺 bom/stackup） | unknown（缺 bom） |
| ucamco-coldfire | 0 | 80 | 0 | 0 | 10 | unknown（缺 netlist/placement/bom） | unknown（缺 placement/bom/stackup） | unknown（缺 placement/bom） |

- blink / M1：**0 blocker**，与基线一致；三条规则的 unknown 全部为输入门控缺项，
  不是 handler 判定失败。
- 294（rev3-4layer）：380 条 blocker 全部为 DFM-01 孔环（基线既有结论，非本轮产出）；
  本轮三条规则均 unknown，理由见上表。
  - 板内观察（来自 `bom.csv` / `netlist.net`，供 BOM 接入后核对）：
    - 连接器：`J1`（USB-C 16PIN）、`J2`（2.54 mm 4P 排针）；
    - 无 `D*` 位号；`U1` CH32V203 MCU、`U2/U3` HT16K33 LED 驱动、
      `U4` ME6211 LDO、`U5` LSM6DS3 IMU；
    - BOM 文本未命中任何 TVS/ESD 关键词；`U4` 命中 LDO（归 PWR-02）；
      未命中非 LDO 功率关键词；
    - `J1` 信号网：`USB_DP / USB_DM / CC1 / CC2`（`VBUS / GND` 为电源地）；
      `J2` 信号网：`SWDIO / SWCLK`（`3V3 / GND` 为电源地）。
  - 若 BOM / 叠层接入，PROT-01 将对上述信号口核对并联保护器件；THM-01 将跳过 `U4`，
    且当前无纳入统计的非 LDO 功率器件。
- ucamco-coldfire：无网表、无可用 placement（pnp 为 Gerber 格式未接入），
  三条规则按缺项记 unknown；80 条 blocker 全部 DFM-01（基线既有）。

## 6. 误报 / 漏检风险

- PROT-01：
  - 位号前缀仅作候选筛选；关键词词典不全可能漏认 TVS/ESD（定制料号、中文别名、
    未收录的保护器件系列）；缺 BOM 时不出 finding，不会把普通二极管 / IC 误判为保护器件。
  - 10 mm 距离为布局参考口径，不代表 ESD 等级达标；等级结论必须回规格书。
- THM-01：
  - 铜面积只统计 flash 焊盘，未做铺铜区域（region / 走线）布尔展开，大面积覆铜可能低估；
    3.0 mm 统计半径为经验值，器件尺寸差异未逐脚建模。
  - 缺叠层 / 热阻 / 功耗时不判充分性；LDO 边界依赖网络名与 BOM 关键词，
    网络名不规范或料号缺失时可能误归并。
- TEST-01：
  - 几何扫描只认表层圆形 / 独立盘；异形 fiducial、拼版工艺边 fiducial、丝印标记、
    未导出的测试层可能漏检。
  - 无 placement 时，已贴装器件的外露焊盘可能被保守过滤为测试点候选；
    邻盘数 ≤1 的阈值可能把密集焊盘阵列误排。
- 总体：缺证据一律记 unknown，未为了 `ran` 放宽到无证据；不默认 pass。

## 7. 验收记录

| 项 | 命令 | 结果 |
| --- | --- | --- |
| 本包单测 | `python3 -m unittest tests.test_design_review_prot_thermal_test` | `Ran 13 tests` / `OK`（PROT-01 ×5、THM-01 ×4、TEST-01 ×4） |
| 端到端回归 | `python3 eval/run_all.py` | `PASS 5/5` |
| 四板冒烟 | `runs/2026-12-09/D03-prot/<board>/` | blink / M1 0 blocker；294 与 ucamco 的 blocker 全部为基线既有 DFM-01 |

全量 `python3 -m unittest discover -s tests` 说明：本包三条规则相关用例全部通过；
当前工作树同时含 S1（`checks.py`）/ S2（`checks_power_clock.py`）在途改动，
全量发现中有 4 条失败集中在 DFM-01（×2）与 CLK-01（×2），属 S1/S2 域、
不在本包独占文件内；按并行纪律未改动 `checks.py` / `checks_power_clock.py` /
`engine.py` / `rules.json` / `profiles/` / `kernel/` / `fixtures/` / `eval/`，
该 4 条失败由对应包自行闭环。

新增单测覆盖（每条规则正例 / 负例 / unknown 至少各 1）：

- PROT-01：保护器件就近无 finding；信号口无保护出 finding；保护器件过远出 finding；
  缺 BOM 角色不可确认 unknown；缺网表 unknown。
- THM-01：过孔 / 铜面积达标无 finding；零过孔小铜盘出 finding；缺 BOM/叠层 unknown；
  缺铜层 unknown；LDO 跳过并 note「归 PWR-02」。
- TEST-01：fiducial / 测试点齐备无 finding；两类候选为 0 出 advisory finding；
  缺铜层 unknown；缺阻焊 unknown。
