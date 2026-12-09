# PWR-01 / PWR-02 / PWR-03 / CLK-01 handler 实现记录（2026-12-09 D03-power）

- 时间：2026-12-09 10:16–14:30（Asia/Shanghai）
- 仓库：`/home/user/WorkBuddy/JLC/pcb-verify`
- 起点 HEAD：`939e0e3`（handler 按域拆模块）；复工基线 `d15d846`；未 push。
- 独占文件：`design_review/checks_power_clock.py`、
  `tests/test_design_review_power_clock.py`、
  `docs/research/power-clock-handlers-2026-12-09.md`、
  `runs/2026-12-09/D03-power/`。
- 边界：未改 `design_review/checks.py`（S1）、`design_review/checks_prot_thermal_test.py`
  （S3）、`engine.py`、`rules.json`、`profiles/`、`kernel/`、`fixtures/`、`eval/`；
  未覆盖 `runs/2026-12-07/`；未删除已有 finding / 测试数据；CLK-02 不在本包范围。

## 1. 范围与交付

把四条规则的占位 handler（原 `_not_implemented`，永远 unknown）替换为可判定实现，
注册进 `HANDLERS`（`engine.py` 已按 `_HANDLERS.update(checks_power_clock.HANDLERS)`
合并，本包未改 engine）：

| 规则 | check 名 | 判定内容 | 本版状态 |
| --- | --- | --- | --- |
| PWR-01 | `ldo_cap_distance` | LDO 输入/输出电容就近距离 | 已实现（拓扑/BOM 可识别 LDO 时） |
| PWR-02 | `ldo_thermal` | LDO 散热铜/过孔是否超限 | **未实现超限判定**，按缺参 unknown |
| PWR-03 | `decoupling_presence` | 电源网络去耦电容存在性 + 就近距离 | 已实现（无角色信息时网络级粗判） |
| CLK-01 | `crystal_distance` | 晶振到 IC 距离 + 两腿对称性 | 已实现（晶振候选可判定时） |

handler 签名与 `design_review.checks` 一致：`handler(ctx, rule) -> List[dict]`；
severity 沿用 `rules.json` 默认值（important），handler 不升 blocker。
finding 必带 `rule_id / evidence（坐标、距离、net）/ observed / expected / source`；
缺输入或角色不可判定时调用 `ctx.record_unknown(rule, reason)`，reason 具体写明缺什么
（缺 bom / 缺 stackup / 角色不可判定）；不为让规则「ran」而放宽到无证据判定。

## 2. 判据实现

### 2.1 PWR-03 `decoupling_presence`（电源引脚缺少就近去耦）

- 输入门控：缺 `netlist` 或 `placement` 时记 unknown。
- 电源网络识别：网络名 token 命中 `VCC/VDD/VIN/VOUT/AVCC/DVCC/VBUS/VSYS/VBAT/VREG/
  3V3/3.3V/5V/1V8/1.8V/2V5/2.5V/1V2/1.2V/12V` 且非地网（`GND/AGND/DGND/PGND/
  VSS/EPAD/EP/GND_EP/GNDA/GNDQ`）。
- 电容候选：位号前缀 `C*`；有 BOM 时另按 BOM 文本角色补充。去耦目标按 IC 位号 `U*`
  限定；网络上无 IC 负载时跳过该网络。
- 两类 finding：
  1. 电源网络上无任何 `C*` 电容（存在性缺失）；
  2. 有电容但最近电容到 IC 元件中心距离 > 经验阈值（就近不足）。
- **无角色信息时只做网络级粗判**：不区分 bulk 电容与本地去耦，不按位号猜器件型号；
  evidence 写明阈值来源与「坐标按元件中心估算，无引脚级坐标」。
- evidence 字段：`net / load / caps / nearest_cap / coordinates_mm /
  metric / value / limit / threshold_source`。

### 2.2 PWR-01 `ldo_cap_distance`（LDO CIN/COUT 距离）

- 输入门控：缺 `netlist` 或 `placement` 时记 unknown。
- LDO 识别（双路，先 BOM 后拓扑）：
  - BOM 路径：Comment/Value/Footprint 文本命中 LDO 关键词
    （`LDO/REGULATOR/ME6211/AMS1117/HT73/RT9193/XC6206/LP5907/AP2112/LM1117/
    78Lxx/AP2117`）；
  - 拓扑路径（无 BOM 时）：`U*` 挂地网 + 同时具备输入电源网与输出电源网
    （输入 token `VIN/IN/VCC/VDD/VBUS/VSYS/VBAT/VREG/5V/12V/9V/6V/…`；
    输出 token `VOUT/OUT/VO/3V3/3.3V/1V8/…`）。
  - 两路都判不定 → 记 unknown：「角色不可判定：缺 BOM 且网表拓扑未识别到 LDO；
    未按位号猜型号」。**BOM 缺失时不得按 refdes 猜型号**。
- CIN/COUT 槽位：分别挂 LDO 输入网、输出网；某槽位网络缺失则跳过该槽位，不臆造。
- 两类 finding：
  1. 该电源网上无电容（CIN/COUT 缺失）；
  2. 最近电容距 LDO 元件中心 > 经验阈值。
- evidence 字段：`ldo / net / slot(CIN|COUT) / caps / nearest_cap /
  coordinates_mm / metric / value / limit / threshold_source`。

### 2.3 PWR-02 `ldo_thermal`（LDO 散热铜/过孔）——本版未实现超限判定

- 现状：直接 `record_unknown`，原因拆分到具体缺项：
  - 缺 `bom`：器件功耗、封装热阻未知；
  - 缺 `stackup`：叠层铜厚、热阻路径未知；
  - profile 无 `ldo_max_power / thermal_via / thermal_pad_copper_mm2` 限值字段。
- 口径：无器件功耗、热阻、叠层铜厚参数时，**无法判定散热铜/过孔是否超限**；
  散热过孔数 / 铜面积等可观测量本版**未计算**，也不单独作为超限依据。
- 后续接线条件：BOM（功耗/封装热阻）+ 叠层（铜厚/层数）+ profile 限值字段齐备后，
  再实现可观测量统计与对照；已统计的过孔数/铜面积只作 evidence，不下超限结论。

### 2.4 CLK-01 `crystal_distance`（晶振距离与两腿对称性）

- 输入门控：缺 `netlist` 或 `placement` 时记 unknown。
- 晶振识别：位号前缀 `Y*/X*`（或 BOM 文本命中 `CRYSTAL/OSCILLATOR/XTAL/MHZ/KHZ`）；
  挂在两条时钟网络（`OSC/OSCIN/OSCOUT/OSCI/OSCO/XTAL/XTAL1/XTAL2/XIN/XOUT/XI/XO/
  CLKIN/CLKOUT`）上，两腿对端均为 `U*` IC。候选判不定不猜器件角色。
- 距离核对：晶振中心到各对端 IC 中心的欧氏距离；最近一段 > 经验阈值出 finding。
- 对称性核对：两腿（≥2 段）中心距差 > 经验容差出 finding。
- **不判定「必须 PI 滤波」等 advisory 经验项**；负载电容值匹配、频偏/阻抗核对不在本规则。
- 板上无晶振候选（无 `Y*/X*` 且无 OSC/XTAL 双网络）时记 note 留痕、规则计 ran
  （无核对对象，对齐 PROT-01 既有约定），不记 unknown。
- evidence 字段：`crystal / ic / nets / coordinates_mm / metric / value / limit /
  threshold_source`；不对称 finding 附 `segments`（逐段 net/ic/distance_mm）。

## 3. 阈值与来源

profile `profiles/jlc-2026-11.json` 未提供去耦距离、LDO 电容距离、晶振距离等设计侧
字段；下列上界均为厂商布局卡建议值折算的**工程经验值，非板厂能力**，evidence 的
`threshold_source` 逐条注明，severity 保持 important，不升 blocker。

| 常量 | 值 | 依据 | 备注 |
| --- | --- | --- | --- |
| `LDO_CAP_DISTANCE_LIMIT_MM` | 5.0 mm | ROHM LDO 布局卡：旁路电容距 VCC 引脚 ≤5 mm；输出电容卡建议 ≤20 mm，取较严的 5.0 mm（`kb-rohm-ldo-layout`） | 不同 LDO 的稳定性/ESR 要求须回各自 datasheet |
| `DECOUP_DISTANCE_LIMIT_MM` | 3.0 mm | TI PMIC/LDO 布局卡「输入电容靠近 IC 引脚」原则；卡片未给毫米值，3.0 mm 为工程经验值（`kb-ti-ldo-pmic-layout`） | 本地去耦就近上界，非 bulk 电容口径 |
| `CRYSTAL_DISTANCE_LIMIT_MM` | 5.0 mm | TI 晶振布局卡：走线 ≤200 mil（≈5.0 mm）（`kb-ti-crystal-layout`） | 保守口径 |
| `CRYSTAL_ASYMMETRY_LIMIT_MM` | 1.0 mm | NextPCB/TI 卡：XTAL1/XTAL2 短、直、对称（`kb-nextpcb-crystal-layout`）；卡片无毫米值，1.0 mm 为经验容差 | 以中心距差代理走线长度差 |

容差比较使用 `design_review.checks.COMPARE_EPS_MM`，与既有规则口径一致。

## 4. 输入门控现状（engine 接线前）

`design_review.engine` 的 `inputs` 中 `has_bom`、`has_stackup` 当前恒为 False
（BOM/叠层尚未接线）；`dispatch` 先按 `rules.json` 的 `required_inputs` 门控：缺输入
即在 handler 之前记 unknown 并跳过。因此管线内：

- PWR-01、PWR-03：门控 unknown（缺 bom）；
- PWR-02：门控 unknown（缺 bom、stackup）；
- CLK-01：门控放行（netlist + placement）。

handler 内置了目录 BOM 扫描（`bom.csv / bom.tsv / bom*.csv`，逗号/制表符自适应，
列名 `designator/refdes/ref`、`comment/comment/value/description`、`value/partvalue/
part`、`footprint/package/footprint/package`），engine 后续接线 BOM 后可直接消费；
扫描失败/无文件返回空字典，handler 据此区分「有角色信息」与「无角色信息」。

## 5. 四块板结果（profile `jlc-2026-11.json`，advisory 模式）

产物：`runs/2026-12-09/D03-power/<board>/{review.json, review.md, command.txt,
stdout.log, exit_code.txt}`，汇总见 `summary.json`。

| 板 | rc | blocker | important | unknown | PWR-01 | PWR-02 | PWR-03 | CLK-01 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| blink（`fixtures/blink/out`） | 0 | 0 | 0 | 8 | unknown 缺 bom | unknown 缺 bom/stackup | unknown 缺 bom | ran，0 finding（无晶振候选，note） |
| M1_open_circuit（`fixtures/mutants/M1_open_circuit`） | 0 | 0 | 0 | 8 | unknown 缺 bom | unknown 缺 bom/stackup | unknown 缺 bom | ran，0 finding（无晶振候选，note） |
| rev3-4layer（294，`official/rev3-4layer-out`） | 0 | 171 | 1 | 8 | unknown 缺 bom | unknown 缺 bom/stackup | unknown 缺 bom | ran，1 finding（important） |
| ucamco-coldfire（`datasets/ucamco-coldfire/extracted`） | 0 | 16 | 0 | 11 | unknown 缺 netlist/placement/bom | unknown 缺 placement/bom/stackup | unknown 缺 netlist/placement/bom | unknown 缺 netlist/placement |

- blink / M1：**0 blocker**。
- 294 的 171 blocker 全部为 DFM-02（S1/S3 侧基线既有，非本轮 PWR/CLK 产出）；
  本包唯一 finding 为 CLK-01 important ×1。
- ucamco-coldfire 16 blocker 同为 DFM-02 基线；本包规则因缺 netlist/placement 全 unknown。

### 5.1 294 直调 handler 复核（绕过管线 BOM 门控，读取板目录 `bom.csv`）

板目录存在 `bom.csv`、`pnp.csv`、`pad-truth.json`、`gerber/FlyingProbeTesting.json`；
BOM 解析 294 个位号：

- U1 `CH32V203C8T6` MCU；U2/U3 `HT16K33A-28SOP` LED 驱动；U4 `ME6211C33M5G-N`
  LDO（SOT-23-5）；U5 `LSM6DS3TR-C` IMU；Y1 12 MHz 4 脚晶振；C7/C8 20 pF 负载电容。
- **PWR-01 直调**：LDO 识别为 U4；CIN 电容 C5（5V 网）距 U4 3.44 mm，COUT 就近电容
  在 5.0 mm 内；0 finding。
- **PWR-03 直调**（管线门控未放行，不进 review.json）网络级粗判 4 条观察：
  - 3V3 网：C10 → U1 6.49 mm；
  - 5V 网：C2 → U2 10.16 mm；C4 → U3 9.40 mm；C5 → U4 3.44 mm。
- **CLK-01 直调**：Y1(40.894, -33.02) → U1(48.26, -33.782) 7.4053 mm > 5.0 mm，
  出 1 条 important finding；两腿对端同为 U1 中心，不对称量 0。实测坐标：
  C7(40.043, -29.718)、C8(40.64, -35.941)、U4(57.658, -32.766)。

## 6. 已知误报 / 漏检风险

1. **中心坐标代理引脚级距离**：placement 只有元件中心坐标，无引脚坐标；所有距离为
   中心欧氏距离，不等于引脚-引脚走线长度，约束偏严。evidence 已注明「坐标按元件
   中心估算」。
2. **3.0 mm 去耦阈值偏紧**：卡片只给「靠近引脚」原则；无角色/容值分类时，bulk 电容
   与本地去耦未区分。294 上 U2/U3 的 5V 网电容可能是 bulk 就近布置，存在误报可能；
   该批观察在管线内被 BOM 门控拦在 review.json 之外，直调仅作复核记录。
3. **候选识别依赖位号前缀与网络名正则**：BOM 关键词词典不全，非标准 rail 名/时钟名
   会漏识别；漏识别时 PWR-01 记 unknown（角色不可判定），不硬判型号。
4. **CLK-01 距离为中心距，非走线长**；12 MHz 晶振 7.41 mm 在部分厂家口径下可接受，
   5.0 mm 取自 TI 保守卡，存在误报可能。对称性以中心距差代理走线长度差，未展开铺铜/
   走线布尔。
5. **未覆盖项**：PI 滤波（advisory 经验，非本规则）、负载电容值匹配、阻抗/频偏核对、
   功耗与温升仿真，均不在本版判定范围。
6. **PWR-02 可观测量未统计**：散热过孔数/铜面积本版未计算；接线 BOM/叠层/限值字段后
   再补。

## 7. 未实现项与原因

- **PWR-02 散热超限判定（未实现）**：profile 无 `ldo_max_power/thermal_via/
  thermal_pad_copper_mm2` 限值字段，engine 未接 BOM 与 stackup；缺器件功耗、封装
  热阻、叠层铜厚，无法判定超限。无板上实测数据可引用，未编造限值。待 BOM/叠层/限值
  字段齐备后实现；可观测量（过孔数、铜面积）届时只作 evidence，不单独下超限结论。
- **管线内 PWR-01/03 未跑判定**：engine `has_bom` 恒 False，管线门控 unknown；
  handler 的 BOM 扫描与角色识别已实现，接线后可直接生效。
- **CLK-02 不在本包**（S3/主控另定），未写。

## 8. 验收记录

- 新增测试 `tests/test_design_review_power_clock.py`：18 个用例，覆盖 PWR-03
  （就近正例 / 距离超限负例 / 缺电容负例 / 缺数据 unknown）、PWR-01（LDO 就近正例 /
  距离超限负例 / 缺电容负例 / 无 LDO 角色 unknown）、PWR-02（缺参 unknown）、CLK-01
  （就近对称正例 / 距离超限负例 / 不对称负例 / 无候选 note ran / 缺数据 unknown），
  另含 3 个引擎集成用例（门控、BOM 扫描、无候选计 ran）。合成最小 netlist + placement，
  网表引脚键用横线格式 `Y1-1`（kernel 解析口径）。
- `python3 -m unittest discover -s tests`：**238 tests OK**（本包 18 tests OK）。
- `python3 eval/run_all.py`：**PASS 5/5**。
- blink / M1：0 blocker；294 仅 1 条 CLK-01 important，其余 PWR/CLK 为门控 unknown，
  理由见 `summary.json`。
