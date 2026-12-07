# L1 设计审查：范围与边界（design-review-scope）

> 状态：research-only。规则清单与契约对齐 `design_review/rules.json`、`design_review/profile.schema.json`（2026-12-07）。本文不改代码，不改 `design_review/`、`profiles/`、`knowledge/`。
> 上游依据：调研日志 §6–§11（`/mnt/d/Personal/JLC/worklog/2026-12-07-design-review-research.md`）；L0 口径见 `docs/kernel-model.md` §10、`docs/2026-12-07-optimization-dod.md`。

## 1. 三层定位与边界

| 层 | 回答的问题 | 性质 | 判定权 | 层间关系 |
| --- | --- | --- | --- | --- |
| L0 等价性 | 生产文件是否忠实表达设计 | blocking、确定性、无 LLM | 唯一真值：verdict / code / evidence | L1、L2 只读引用，不得改判 |
| L1 设计合理性 | 设计本身是不是一块好板 | advisory，规则 + profile，默认不阻塞 | 规则引擎按 profile 出 finding；LLM 不参与定级 | 不改 L0 的 verdict / code / evidence；L0 结果原样保留 |
| L2 解释 | finding 是什么、建议怎么修 | LLM 只读解释 | 不输出终局 verdict，不改 severity | 只解释 L1 已生成的 finding，并引用其证据 |

- 两扇门不能合并：L0 回答「有没有把设计表达清楚」，L1 回答「设计本身是否合理」（调研 §6）。
- L1 默认不阻塞流水线：仅当规则 `blocking_allowed=true` 且客观违反当前 profile 的板厂能力时，才允许升级为 blocker；其余默认 important / advisory。
- L0 的空解析护栏、manifest 路由、verdict 口径（kernel-model §10）不受 L1 影响；L1 产物进独立 `review.json` / `review.md`，不回写 L0 产物。

## 2. 首批 14 条规则

下表与 `design_review/rules.json` 逐条对齐（ID、类别、默认级别、可阻塞标志、输入一致）。缺数据行为统一遵循 rules.json `unknown_policy`：`required_inputs` 任一缺失 → `status=unknown`，skipped 写明缺失项；不得用默认值补，不默认 pass。profile 字段为 `null`（未公布/未核实）时，对应比较同样记 unknown，不许猜值。

| ID | 类别 | 检查（check） | 默认级别 | 可阻塞 | 需要的数据 | 缺数据行为 |
| --- | --- | --- | --- | --- | --- | --- |
| DFM-01 | 制造 | annular_ring：PTH/NPTH 孔环小于板厂最小值 | blocker | 是 | drill、gerber_copper、profile | 缺任一 → unknown |
| DFM-02 | 制造 | trace_width_space：线宽/线距小于板厂最小值 | blocker | 是 | gerber_copper、profile | 缺任一 → unknown |
| DFM-03 | 制造 | copper_to_edge：铜到板边/槽边小于板厂最小值 | blocker | 是 | gerber_copper、outline、profile | 缺任一 → unknown |
| DFM-04 | 制造 | slot_geometry：金属化/非金属化槽宽或长宽比不达标 | important | 是 | slots、drill、profile | 缺任一 → unknown |
| DFM-05 | 制造 | solder_mask_bridge：阻焊桥过窄或开窗错误 | important | 否 | gerber_mask、gerber_copper、profile | 缺任一 → unknown |
| DFM-06 | 制造 | via_in_pad：via-in-pad 未填/未盖 | important | 否 | drill、gerber_copper、gerber_mask | 缺任一 → unknown |
| PWR-01 | 电源 | ldo_cap_distance：LDO CIN/COUT 距引脚过远 | important | 否 | netlist、placement、bom | 缺任一 → unknown |
| PWR-02 | 电源 | ldo_thermal：LDO 散热铜/过孔不足或功耗超限 | important | 否 | placement、bom、stackup、gerber_copper | 缺任一 → unknown |
| PWR-03 | 电源 | decoupling_presence：电源引脚缺少就近去耦 | important | 否 | netlist、placement、bom | 缺任一 → unknown |
| CLK-01 | 时钟 | crystal_distance：晶振到 IC 距离过远或走线不对称 | important | 否 | netlist、placement | 缺任一 → unknown |
| CLK-02 | 时钟 | crystal_ground_keepout：晶振下方走线/地不完整/无包地 | advisory | 否 | gerber_copper、placement | 缺任一 → unknown |
| PROT-01 | 保护 | esd_protection：外部连接器无 ESD/TVS 或距离过远 | important | 否 | netlist、placement、bom | 缺任一 → unknown |
| THM-01 | 热 | thermal_vias：功率器件散热过孔/铜面积不足 | important | 否 | placement、bom、stackup、gerber_copper | 缺任一 → unknown |
| TEST-01 | 可测 | fiducial_testpoints：缺少 fiducial/测试点/调试接口 | advisory | 否 | gerber_copper、gerber_mask、placement、bom | 缺任一 → unknown |

### 2.1 为什么 blocker 只给客观违反板厂能力的项

- blocker 的判定必须可在制造包上直接测量：孔环、线宽线距、铜到边等几何量有确定数值，对照版本化 profile 的硬工艺下限即可闭环，不依赖板子用途或主观判断。
- 电气/布局经验（LDO 距离、去耦、晶振、ESD、散热、可测性）与功耗、晶振类型、电源噪声、接口场景强相关，默认 important 或 advisory；即使命中也不写成 universal blocker。
- 板厂能力是硬差异：同一套几何量按 JLC 能过、按另一家可能不过，反之亦然；因此阈值必须绑定 profile，不写死一套「PCB 通用规则」（调研 §4.1）。

### 2.2 为什么晶振 PI 滤波不能写成 universal blocker

- 是否需要 PI 型滤波取决于电源噪声、晶振类型、系统 ppm/EMC 要求；有源晶振与 MCU 无源晶振处理也不同（调研 §4.3）。
- 因此规则止步于「距离/对称」（CLK-01，important）与「下方地/包地」（CLK-02，advisory）；「无 PI 滤波」只能输出「需结合电源噪声/晶振类型判断」，必要时标 `requires_simulation=true`，不升 blocker。
- 晶振靠近 IC、负载电容紧贴、下方完整地等普遍建议来自厂商布局指南；条件性部分不编码成硬规则（来源见 §7）。

## 3. 数据需求矩阵

| 数据源 | 能支撑的规则 | 支撑不了 / 需补充 |
| --- | --- | --- |
| 制造包（Gerber 铜/阻焊/轮廓、钻孔、槽） | DFM-01/02/03/04/05/06、CLK-02、TEST-01 的几何测量 | 网络归属、器件选型、功耗与参数值判断 |
| 网表 netlist | PWR-01、PWR-03、CLK-01、PROT-01 的网络归属 | 物理距离需坐标；选型需 BOM |
| BOM | PWR-01/02/03、PROT-01、THM-01、TEST-01 的器件识别 | 电容值/ESR/介质、功耗、TVS 选型需回 datasheet |
| 坐标 placement | PWR-01/02/03、CLK-01/02、PROT-01、THM-01、TEST-01 的距离/间距 | — |
| 叠层 stackup | PWR-02、THM-01 的散热铜/过孔判断 | 阻抗、层叠细节需叠层文件或 profile |
| datasheet | 电容值/ESR/介质、LDO 稳定性与功耗、TVS 选型、晶振负载电容 | 缺 datasheet 时相关阈值记 unknown，不凭规则猜 |

- 任一规则缺其 `required_inputs` 中的数据，按 §2 表记 unknown；unknown 计入 coverage 的跳过项及原因，不计入 pass。

## 4. finding 字段定义与取值规则

| 字段 | 定义 | 取值规则 |
| --- | --- | --- |
| severity | 问题级别 | 取值 `advisory` < `important` < `blocker`（对齐 rules.json `severity_order`）；blocker 仅用于客观违反 profile 能力且 `blocking_allowed=true` 的规则；默认不阻塞 |
| confidence | 证据强度自评 | 取值 `high` / `medium` / `low`（对齐 profile.schema.json `field_sources.confidence`）；按测量直接性、证据完整度、来源可靠度自评。**confidence 不是概率校准值**：不代表命中真值的概率，不做 0–1 概率分数；未经标注集校准前不得对外称准确率 |
| coverage | 本板规则覆盖情况 | 分域统计已跑规则数、因缺数据跳过数及原因；声明覆盖与实际覆盖分开记（口径对齐 L0 `PAD_TRUTH_COVERAGE`）；覆盖不足不得包装成「板子很好」 |
| requires_simulation | 是否需仿真/实测定论 | `true`：结论需 SI/PI/EMC/热仿真或实测才能定论，规则只给启发式提示；`false`：当前证据可在制造包/规则层面闭环 |

- 首批不做综合评分（design_readiness A–F）；只有经过足够板数校准后再考虑，且必须标注「heuristic, not sign-off」（调研 §9）。

## 5. 与现有工具的关系

| 工具 | 公开定位 | 与本项目的边界 |
| --- | --- | --- |
| kicad-assistant | 面向 KiCad，内置板厂 DFM preset，可做 DFM/ERC/自动修，依赖 KiCad 工程与 kiutils | 同为 first-pass；我们不重复 EDA 内 DRC |
| KiCad MCP Pro | ERC/DRC/DFM/制造导出，自述 first-pass review assistant，非自动 sign-off；SI/PI/EMC/热仅一阶估算 | 边界参照：我们也不做 sign-off，不替代仿真 |
| eda-agent | Altium 为主，31 项 audit，datasheet-first，不凭模型记忆填值 | 借鉴其 datasheet-first 口径 |
| kicad-happy | 40 个检测器跨电源/模拟/保护/数字/热/EMC/DFM，先抓真 bug，不替代工程判断 | 同为 advisory；我们在制造包上独立复核 |

- 差异点：在制造包（Gerber/drill/mask/outline + 网表/BOM/坐标/叠层）上做独立复核，不依赖 EDA 工程文件，也不替 EDA 的 DRC 背书；行业共识是 advisory/first-pass，终局判断归工程师（调研 §4.5）。

## 6. 明确不做

- 不做「AI 一眼看板」的审美评审；好看/整齐/丝印漂亮不编码成规则。
- 不做「能/不能投产」的终局签字；不出综合好坏总分。
- 不做自动改板、自动布线；L1/L2 只读。
- 不用 LLM 决定 verdict、severity 或真值；LLM 只能解释已生成的 finding。
- 不替代 SI/PI/EMC/热仿真；需要仿真的标 `requires_simulation`。
- 不在编辑器同步时直接读写 `.eprj3`。
- 不把厂商网页数字写死进代码；能力值进版本化 profile，未公布/未核实写 `null`。

## 7. 来源（调研日志 §12）

- 嘉立创能力表：https://jlcpcb.com/capabilities/Capabilities_Blank
- 嘉立创下单前技术指导：https://www.jlc.com/portal/server_guide_4110.html
- 嘉立创过孔/槽孔避坑：https://www.jlc.com/portal/q6i48279.html
- PCBWay 能力表：https://m.pcbway.com/capabilities.html
- PCBWay 先进能力：https://www.pcbway.com/advanced-pcb-capabilities.html
- Altium 常见 DFM 问题：https://resources.altium.com.cn/p/common-dfm-problems
- Ucamco Gerber 规范：https://www.ucamco.com/files/downloads/file_en/436/gerber-layer-format-specification-revision-2021-04_en.pdf
- TI 晶振布局：https://www.ti.com/lit/an/sdaa503/sdaa503.pdf
- Epson 晶振外围电路：https://www.epsondevice.com/crystal/en/techinfo/pdf/OUT-22-0948_ER3.pdf
- NextPCB 晶振布局：https://www.nextpcb.com/blog/crystal-oscillator-pcb-layout-load-capacitor-routing
- TI LDO/PMIC 布局：https://www.ti.com/document-viewer/lit/html/SLVSGA0C/GUID-421850F3-0F3B-4389-9D55-06CB14A63C87
- ROHM LDO 布局：https://fscdn.rohm.com/en/products/databook/applinote/ic/power/linear_regulator/bdxxfa1_ldo_pcb-e.pdf
- JLCPCB 稳压器布局：https://jlcpcb.com/blog/voltage-regulator-pcb-practical-design-guide
- kicad-assistant：https://pypi.org/project/kicad-assistant/
- KiCad MCP Pro：https://pypi.org/project/kicad-mcp-pro/
- eda-agent：https://salitronic.com/eda-agent/
- kicad-happy：https://topairepos.com/repos/aklofas/kicad-happy
