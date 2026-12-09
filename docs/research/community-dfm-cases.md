# 社区 DFM 翻车案例线索卡（S4 backlog / 校准集候选）

> 用途：给 L1 设计评审规则补真实世界证据，供 backlog 与未来校准集选板。**本批不改规则 severity、不改代码/测试/规则文件。**
> **社区结论是 hypothesis，不直接改规则 severity**；只摘要不复制原文，不记录用户名；无高置信案例处写「无有效信号」，不硬凑。
> 检索范围：嘉立创社区/帮助中心、PCBWay 帮助中心、EEVblog、Reddit r/PrintedCircuitBoard、TI/ST/Cadence 社区、Altium 资料、Hackaday、厂刊案例。检索日期 2026-12-09（Asia/Shanghai）。
> 置信度：**官方**=板厂/器件厂正式文档、帮助中心或工作人员书面回复；**可复现**=有回板/实测样本且记录根因与验证动作；**传闻**=论坛经验、二手转述或厂刊案例，无回板闭环；**无有效信号**=未检索到高置信案例。
> 本地验证：仓库 `/home/user/WorkBuddy/JLC/pcb-verify` 未挂载到本机（本机 `D:\Personal\JLC` 仅见 worklog）；远端可对照 `runs/2026-12-07/D02-smoke/{blink,M1_open_circuit,rev3-4layer,ucamco-coldfire}`。下列卡片本机均无法复现。
> 规则口径：DFM-01 孔环；DFM-02 线宽/线距；DFM-03 铜到板边/槽边；DFM-04 槽孔宽/长宽比；DFM-05 阻焊桥/开窗；DFM-06 via-in-pad 未填/未盖；PWR-01 LDO 电容距离；PWR-02 LDO 散热；PROT-01 连接器 ESD；THM-01 散热过孔；CLK-01 晶振距离/对称；TEST-01 fiducial/测试点。

## C2-01 DFM-01：via 孔环被判零环，板厂评审要求加大盘或减钻
- URL: https://community.cadence.com/cadence_technology_forums/pcb-design/f/pcb-design/40054/how-do-i-change-drill-hole-size-for-via-on-orcad-layout-16 | 访问日期: 2026-12-09 | 板厂/工艺: 未注明（Cadence 论坛，转述板厂 DFM 评审）
- 失败现象: 板厂回评 via 焊盘环 0 mil，会 breakout；要求增大 via pad 或减小 drill，使环宽至少约 6 mil。
- 可能根因: 帖内：库内 via 盘径与钻孔不匹配，偏位后无剩余铜环；判断：未区分 via/元件孔口径，帖内未给板层与公差。
- 对应规则: DFM-01 | 官方文档支持: 部分（Altium 制造规则文档、Sierra 环宽教程给通用表；帖本身非官方）| 置信度: 传闻
- 本地如何验证: 无法本地验证；远端对照 `runs/2026-12-07/D02-smoke/` 294/ucamco-coldfire 待定性 DFM-01 条目（worklog §13.4：380/80 条未判定真违规还是口径误报）| 对规则的启示: 不据此上调 severity；DFM-01 须分 via/PTH/NPTH 口径走 profile 分支。

## C2-02 DFM-01：焊环偏小致偏孔/孔壁铜不足，2oz 需更大间隙（JLC 官方文档+后台回复）
- URL: https://www.jlc.com/portal/q6i48279.html ；https://www.jlc.com/portal/server_guide_4110.html | 访问日期: 2026-12-09 | 板厂/工艺: JLC 机械钻孔，评论区含官方工作人员回复（2025–2026）
- 失败现象: 焊环偏小时，钻孔偏差与对位公差导致偏孔，有效焊盘面积下降，甚至电气连接失败；2oz 铜厚下过孔间隙由 0.2mm 提到 0.4mm。
- 可能根因: 厂方：孔环未计入钻孔/对位公差；判断：环宽阈值随铜厚、层别、表面 finish 变化（同文槽孔环宽 ≥0.3mm、极限 0.2mm）。
- 对应规则: DFM-01 | 官方文档支持: 是（JLC 避坑指南正文 + 评论区后台回复 + 门户孔径/孔环表）| 置信度: 官方
- 本地如何验证: 无法本地验证 | 对规则的启示: 环宽检查方向成立；阈值走 profile（铜厚/层别/孔类型），Via 与 Pad 属性不可混用。

## C2-03 DFM-02：线宽/线距——无有效社区翻车案例（仅能力数值）
- URL: （无案例帖；对照 https://www.jlc.com/portal/server_guide_4110.html 与 q6i48279 评论区）| 访问日期: 2026-12-09 | 板厂/工艺: JLC 1oz / 多层板
- 失败现象: 无回板案例；能力值：1oz 线宽/线距 0.10/0.10mm，多层 0.09/0.09mm；评论区官方答复 1oz 可按 0.1/0.1mm 设计。
- 可能根因: 无帖子根因；判断：线距 clearance 本地仍为 partial（worklog §13.5），案例库需补真实板。
- 对应规则: DFM-02 | 官方文档支持: 是（仅能力数值，无失效案例）| 置信度: 无有效信号
- 本地如何验证: 无法本地验证；远端 `eval/run_all.py` 基线可复现，但无线距真值板 | 对规则的启示: 保留 blocker 定位，本批证据不支撑调参；校准集需补线距违规真实板。

## C2-04 DFM-03：板边铜距 outline 过近，铣切后露铜（厂方 CAM 评审案例）
- URL: https://www.aivon.com/blog/engineering-cases/preventing-exposed-copper-from-copper-to-outline-clearance-issues/ | 访问日期: 2026-12-09 | 板厂/工艺: 6 层 FR4，厂方 CAM 评审案例
- 失败现象: 板边铜特征离轮廓过近，CNC 铣切后边缘露铜；氧化/受潮/与机壳短路风险，ENIG 板在 IPC-A-600 边缘条件下有拒收可能；处置为轮廓中心线内缩约 8 mil（plated edge 例外除外）。
- 可能根因: 厂方：未给铣切公差留缓冲，内层平面未随外层内缩；判断：routed 边与 V-cut 边公差不同，阈值应分开。
- 对应规则: DFM-03 | 官方文档支持: 是（JLC 门户：锣边 ≥0.2mm、V-CUT ≥0.4mm；https://jlcpcb.com/blog/technical-guidance-v-cut-panelization-standards 前后对比图）| 置信度: 可复现（厂方 CAM 记录，无回板失效细节）
- 本地如何验证: 无法本地验证 | 对规则的启示: routed/V-cut/槽边三类间距分 profile 分支；V-cut 阈值大于 routed（JLC 0.4 vs 0.2mm）。

## C2-05 DFM-04：槽孔宽、长宽比与槽环宽能力边界（无社区失效闭环）
- URL: https://www.jlc.com/portal/server_guide_4110.html ；https://www.jlc.com/portal/q6i48279.html | 访问日期: 2026-12-09 | 板厂/工艺: JLC 金属化槽（钻孔）/非金属化槽（锣孔）
- 失败现象: 无回板失效帖；越界后果：槽宽低于下限被直接加大；槽长 <2×槽宽时钻刀悬空、槽钻歪或变形；槽环宽 <0.3mm（极限 0.2mm）喷锡易爆孔，单边环槽也易爆；密集槽排建议沉金。
- 可能根因: 厂方：短槽最难加工；长槽喷锡热应力超焊环附着；判断：长宽比与环宽是两类独立检查，表面 finish 改变风险等级。
- 对应规则: DFM-04 | 官方文档支持: 是（JLC：金属化槽 ≥0.5mm、NPTH 槽 ≥1.0mm、槽长 >2×槽宽，建议 ≥2.5；对照华秋 NPTH 0.8mm、AIVON plated AR ≤5:1 / NPTH ≤10:1，数值随厂而异）| 置信度: 官方（能力条款）；社区失效：无有效信号
- 本地如何验证: 无法本地验证；worklog §2.2 三条槽孔描边未展开成孔，属已知缺口 | 对规则的启示: plated/NPTH 两套阈值 profile 分支；爆孔属工艺+finish 条件性问题，不一刀切 blocker。

## C2-06 DFM-05：PCBWay 阻焊桥按油墨色/铜厚分档，间距不足则不做桥
- URL: https://www.pcbway.es/helpcenter/soldermask_issues/Soldermask_bridge.html | 访问日期: 2026-12-09 | 板厂/工艺: PCBWay 帮助中心；1/2/3oz 与 3–10oz，绿油及彩色油墨
- 失败现象: 绿油桥 IC 焊盘间距 ≥0.2mm；蓝/红/白/黄/黑/哑光黑 ≥0.22mm；3oz–10oz 焊盘宽/距须达对应线宽线距（例 3oz 间距 ≥0.23mm）；否则选项为加宽或接受无阻焊桥。
- 可能根因: 厂方：阻焊补偿后剩余桥宽低于可靠加工阈值；判断：桥宽阈值随油墨色与铜厚变化，不能用一套通用数。
- 对应规则: DFM-05 | 官方文档支持: 是（PCBWay helpcenter，更新 2024-03-12）| 置信度: 官方
- 本地如何验证: 无法本地验证 | 对规则的启示: 桥宽规则需 profile（铜厚×油墨色）；「无桥」是厂方可选放行项，不应自动判死。

## C2-07 DFM-05：6 层板间距 5.5–6mil 补偿后桥宽不足，露铜/短路风险（厂方案例+论坛轶事）
- URL: https://www.aivon.com/blog/engineering-cases/6-layer-fr-4-pcb-engineering-case-study-solder-mask-bridge-and-via-plugging-conflicts-in-cam-review/ ；https://www.pulsonix.com/forum/topic.asp?TOPIC_ID=334 | 访问日期: 2026-12-09 | 板厂/工艺: 6 层 FR4 CAM 评审；Pulsonix 论坛讨论
- 失败现象: 外层多处焊盘-焊盘/焊盘-走线间距 5.5–6mil，1oz 绿油补偿后桥宽低于厂方 7.5mil 可靠阈值；风险为阻焊覆盖不全、露铜、组装桥连。论坛轶事：薄桥脱落到引线下造成回流不良/虚焊。
- 可能根因: 厂方：间距未计入阻焊补偿；判断：细间距 QFN/QFP 应在设计侧先合并开窗或减扩张；论坛说法为个人经验，缺批量统计。
- 对应规则: DFM-05 | 官方文档支持: 部分（IPC-A-600 可接受性线索；无 JLC/PCBWay 同数值条款对照）| 置信度: 可复现（厂方案例）；轶事条目标传闻
- 本地如何验证: 无法本地验证 | 对规则的启示: 桥宽检查方向成立；「碎屑致虚焊」仅传闻，标 hypothesis，不进 blocker。

## C2-08 DFM-06：TPS63070 焊盘内开口过孔回流吸锡，移除过孔后失效消失（回板验证）
- URL: https://e2e.ti.com/support/power-management-group/power-management/f/power-management-forum/1572581/tps63070-solder-failures-solder-wicking-into-vias-on-pads | 访问日期: 2026-12-09 | 板厂/工艺: 未注明（TI E2E，QFN 类封装散热焊盘区）
- 失败现象: 按参考设计布板后，回流时焊盘 9/10/11 内过孔吸锡，锡量不足，回流后或轻机械冲击后失效；移除焊盘下过孔后问题解决。
- 可能根因: 帖内：开口 via 在焊盘内充当毛细吸管；判断：照抄 datasheet/评估板布局且未塞孔/盖油。旁证：https://www.edaboard.com/threads/via-in-pad-the-good-the-bad-and-how-we-handle-it.418372/ （吸锡立碑、塞孔未密封致水汽爆米花）。
- 对应规则: DFM-06 | 官方文档支持: 是（JLC POFV 指南 https://jlcpcb.com/help/article/via-in-pad-pofv-guide ；Circuits Assembly via-in-pad 指南；TI SNVA839）| 置信度: 可复现（作者回板改动并验证）
- 本地如何验证: 无法本地验证 | 对规则的启示: 「焊盘内开口且未塞/未盖」检查合理；强制填孔涉及成本，定 important/advisory 非 blocker；区分信号过孔与散热盘过孔。

## C2-09 PWR-01：LDL1117 振荡，输入电容经窄走线接在输入脚「后方」，串入电感
- URL: https://community.st.com/power-management-53/ldl1117s50r-exhibiting-unstable-oscillations-166340?fid=121&tid=166340 | 访问日期: 2026-12-09 | 板厂/工艺: ST 社区，SOT-223 类 LDO，12V 输入
- 失败现象: 输出振荡/不稳定；输入 1µF，输出 100nF+1µF+4.7µF。ST 回复：输入电容经窄走线、从 12V 视角接在输入脚「后方」，串入电感削弱瞬态；输出电容网络可能不满足 ESR/容量条件。
- 可能根因: 厂方支持诊断：去耦回路路径长+走线细，输出电容 ESR/容量不在稳定区间；判断：帖内无负载阶跃复测闭环，属高概率根因，非定量证实。
- 对应规则: PWR-01 | 官方文档支持: 部分（TI SNVA167：小陶瓷旁路电容宜远离输出端解耦负载极点，但原文明确无通用安全距离，需实板负载阶跃测振铃；值/ESR 回 datasheet）| 置信度: 传闻（厂方诊断，未闭环复测）
- 本地如何验证: 无法本地验证；worklog §13.5：PWR handler 缺 BOM/叠层装载，管线内仍 unknown | 对规则的启示: CIN/COUT 距离检查合理；距离阈值不可写死，容量/ESR 回 datasheet；缺数据输出 unknown。

## C2-10 PWR-01：EEVblog AP1117 输出噪声，论坛建议电容距稳压器 ≤10mm
- URL: https://www.eevblog.com/forum/beginners/ldo-regulator-oscillation/ | 访问日期: 2026-12-09 | 板厂/工艺: 未注明（EEVblog 初学者帖，2014）
- 失败现象: 回板后电源线噪声大，输出侧见锯齿；输入 10µF 陶瓷、输出 22µF 陶瓷，模块去耦电容距稳压器 10–20mm。
- 可能根因: 回帖：输入输出电容须紧贴 IC，走线建议 ≤10mm；判断：单帖示波器截图，根因未闭环，10mm 为经验值，陶瓷 ESR/容量匹配问题未排除。
- 对应规则: PWR-01 | 官方文档支持: 否 | 置信度: 传闻
- 本地如何验证: 无法本地验证 | 对规则的启示: 10mm 经验值不得直接进 profile；仅作「距离偏大」advisory 线索，标 hypothesis。

## C2-11 PWR-02：LDO 散热——无有效社区失效案例
- URL: （无案例帖；参考 worklog 所列 JLC 稳压器布局指南、TI/ROHM LDO 布局 AN）| 访问日期: 2026-12-09 | 板厂/工艺: 无
- 失败现象: 无回板过热/热失效实帖；检索到的均为布局教程与 datasheet 散热建议。
- 可能根因: 无；判断：LDO 散热需耗散功率 (Vin−Vout)×I 与铜面积/过孔数据，本批材料不足。
- 对应规则: PWR-02 | 官方文档支持: 否（本批未逐条核对原文条款）| 置信度: 无有效信号
- 本地如何验证: 无法本地验证；handler 缺叠层/功耗数据即 unknown | 对规则的启示: 保留 advisory 占位；无功耗/结温数据不得报过热风险。

## C2-12 PROT-01：CC1310 在 SMA 口 4kV 接触放电下损坏，TVS 只放芯片旁、接口无钳位
- URL: https://e2e.ti.com/support/wireless-connectivity/sub-1-ghz-group/sub-1-ghz/f/sub-1-ghz-forum/715134/cc1310-dc-to-dc-converter-damaged-during-contact-esd-testing | 访问日期: 2026-12-09 | 板厂/工艺: TI E2E，7×7 CC1310 + 外置 SMA 天线座
- 失败现象: SMA 外壳 4kV 接触放电损坏 3 片：1 片完全不工作，2 片 DC-DC 停振、电流偏大，其余 I/O/射频正常；芯片电源脚旁已放两颗 ESD 二极管仍被打坏。
- 可能根因: TI 回复：ESD 二极管须靠近 SMA 连接器（放电路径第一节点），现方案钳位器件远离入侵点、路径电感大；判断：TVS 顺序错，与连接器是否外露强相关。旁证：ST 社区 USB ESD 两组方向/Stub 存疑、移除一组后工作（https://community.st.com/t5/stm32-mcus-products/esd-protection-for-2-usb-port-connectors/td-p/656351 ，自述存疑，传闻）。
- 对应规则: PROT-01 | 官方文档支持: 是（TI SLVA680A/SLVAEX9B：TVS 靠近连接器、被保护 IC 更远、禁 Stub；Toshiba TVS 布局；JLC ESD 博客 2mm vs 15mm 对比）| 置信度: 可复现（实测损坏样本+厂方诊断）
- 本地如何验证: 无法本地验证 | 对规则的启示: 「TVS 距外露连接器过远」检查合理；余量属经验/仿真，定 advisory；内部网络、无连接器引脚不判。

## C2-13 THM-01：QFN 散热盘过孔布置——论坛建议补中心过孔，无过热回板
- URL: https://www.eevblog.com/forum/beginners/my-first-pcb-design-tell-me-what-ive-done-wrong/ | 访问日期: 2026-12-09 | 板厂/工艺: EEVblog 初学者首板帖（2020），QFN
- 失败现象: 无过热失效记录；回帖建议散热盘中心补一颗地过孔，IPC 封装在散热盘内布多颗过孔兼顾机械稳定与导热。
- 可能根因: 回帖经验：散热盘缺过孔则热导不到内层；判断：过孔数量/位置需热仿真与封装 datasheet，帖内无测温数据。
- 对应规则: THM-01 | 官方文档支持: 部分（TI SLOA122：过孔 ≤0.3mm、间距约 1mm，勿盖阻焊、勿用热-relief；Toshiba 安装手册仿真：过孔均布边缘更利降 θja）| 置信度: 传闻（布局建议，无失效闭环）
- 本地如何验证: 无法本地验证 | 对规则的启示: 过孔/铜面积检查可作 important；数量布置标 requires_simulation，不做 blocker；缺叠层 unknown。

## C2-14 CLK-01：晶振离 MCU 远、走线长——论坛经验称影响起振/频偏/EMI，无回板验证
- URL: https://www.eevblog.com/forum/microcontrollers/how-close-does-a-clock-crystal-have-to-be-to-the-mcu/ ；https://forum.allaboutcircuits.com/threads/32-768khz-crystal-placement-in-the-board.172019/ | 访问日期: 2026-12-09 | 板厂/工艺: EEVblog/AAC 帖（2012、2020），无源晶振
- 失败现象: 无确认失效板；回帖共识：晶振应紧贴放大器引脚，长线引入寄生电感/电容、改变端阻抗，可能影响起振、频偏与 EMI 抗扰；AAC 帖明确「不回板测量无法预知」。
- 可能根因: 回帖：走线长+参考平面不完整+去耦不足；判断：条件性经验，起振失败还与负载电容值、晶振裕量、寄生电容相关，不能单归因距离。
- 对应规则: CLK-01 | 官方文档支持: 是（TI SLAA322D：回路最短对称、负载电容地就近、地环须干净；NXP AN1259：晶振回路按 RF 电路紧贴 MCU）| 置信度: 传闻（经验判断，无失效闭环）
- 本地如何验证: 无法本地验证 | 对规则的启示: 距离/对称定 important/advisory；「必须包地/必须 PI 滤波」是条件性经验，不写 universal blocker（worklog §4.3 一致）；负载电容值回晶振/datasheet。

## C2-15 TEST-01：缺/劣 fiducial 致印刷贴片偏位——工艺共识，无一手动失效帖
- URL: https://www.circuitsassembly.com/ca/features-itemid-fix/408-screen-printing/32846-screen-printing-hacks-alignment.html ；https://jlcpcb.com/blog/fiducial-marks | 访问日期: 2026-12-09 | 板厂/工艺: 装配工艺杂志 + JLC 博客；SMT 印刷/贴装线
- 失败现象: fiducial 识别分 <70% 即异常；标记偏小/不圆使对位偏心，锡膏偏位，细间距桥连/开路/立碑，BGA/QFN 偏位需 X-ray；缺有效 fiducial 自动线无法投产、挂起订单。
- 可能根因: 工艺资料：视觉系统无稳定参考点；判断：本批未检索到「某板因缺测试点/fiducial 返工」的一手社区帖。
- 对应规则: TEST-01 | 官方文档支持: 部分（厂刊/装配指南；未核对板厂强制 fiducial 数量/尺寸条款原文）| 置信度: 传闻（工艺共识，无一手动案例）
- 本地如何验证: 无法本地验证；缺坐标/BOM 时该项 unknown | 对规则的启示: 缺 fiducial/测试点属装配 DFM，定 advisory；检查需坐标文件与贴片坐标，缺数据不猜。

## 汇总表

| 规则 ID | 案例数 | 官方(是) | 部分支持 | 可本地验证 | 可复现 | 备注 |
|---|---:|---:|---:|---:|---:|---|
| DFM-01 孔环 | 2 | 1 | 1 | 0 | 0 | 1 论坛转述 + 1 JLC 官方 |
| DFM-02 线宽/线距 | 1（占位） | 1 | 0 | 0 | 0 | 无社区失效案例 |
| DFM-03 铜到板边 | 1 | 1 | 0 | 0 | 1 | 厂方 CAM 案例；routed/V-cut 分档 |
| DFM-04 槽孔 | 1（占位） | 1 | 0 | 0 | 0 | 仅厂方能力条款，无失效闭环 |
| DFM-05 阻焊桥 | 2 | 1 | 1 | 0 | 1 | 1 PCBWay 官方 + 1 厂方案例/轶事 |
| DFM-06 via-in-pad | 1 | 1 | 0 | 0 | 1 | TI E2E 回板验证；附通用讨论 |
| PWR-01 LDO 电容距离 | 2 | 0 | 1 | 0 | 0 | 1 社区实帖（未闭环）+ 1 传闻经验帖 |
| PWR-02 LDO 散热 | 1（占位） | 0 | 0 | 0 | 0 | 无有效信号 |
| PROT-01 连接器 ESD | 1 | 1 | 0 | 0 | 1 | TI E2E 实测损坏；附 1 传闻旁证 |
| THM-01 散热过孔 | 1 | 0 | 1 | 0 | 0 | 论坛建议，无过热回板 |
| CLK-01 晶振布局 | 1 | 1 | 0 | 0 | 0 | 论坛经验 + 官方 AN |
| TEST-01 fiducial/测试点 | 1 | 0 | 1 | 0 | 0 | 工艺共识，无一手动失效帖 |

合计：卡片 15（含 3 条「无有效信号/占位」）；官方(是) 8；部分支持 5；可复现 4；可本地验证 0。

## 不建议据此批材料改规则的 3 个理由

1. **样本量与闭环不足**：高置信回板/实测案例仅 4 条（C2-04、C2-07、C2-08、C2-12，其中 C2-04/C2-07 为厂方 CAM 记录而非终端回板失效），其余为厂刊、AN、论坛经验或二手转述；不足以校准任何条目的 severity 或阈值，precision/recall 更无从谈起。
2. **阈值强依赖 profile**：同一特征在不同板厂/铜厚/油墨色/表面 finish 下数值不同（PCBWay 桥宽 0.20/0.22/0.23mm；JLC 槽 0.5/1.0mm、2oz 间隙 0.4mm；华秋 NPTH 槽 0.8mm）。单条社区案例不能写进通用规则，必须走可替换 profile 分支；跨厂数字直接进规则会制造 false blocker。
3. **电气/布局类根因依赖 datasheet 与实测/仿真**：LDO 稳定性、ESD 余量、散热、晶振起振都受电容值/ESR、功耗、叠层、晶振裕量影响；社区帖常把条件性经验当通用规则。缺 BOM/叠层/坐标/实测数据时只能输出 unknown 或 advisory，不得据此提为 blocker，也不得把「包地/PI 滤波/填孔」默认成必选项。

## 检索但未采用的材料（留档）

- KiCad GitLab issue #13705（https://gitlab.com/kicad/code/kicad/-/issues/13705 ）：DRC 未尊重 Tent vias 选项，属 EDA 工具缺陷，非板厂制造失效，不计入案例。
- EEVblog「Solder mask peeling」（https://www.eevblog.com/forum/repair/solder-mask-peeling/ ）：二手购买板维修问题，非设计 DFM，不计入。
- Hackaday DFM 标签页与 MorePCB/KnownPCB/Titoma 等厂刊综述：通识内容，无可追溯单案根因，仅作背景。
