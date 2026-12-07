# 知识库索引（L1 设计评估）

生成时间：2026-12-07；来源卡 31 张；规则条目 14 条。

字段约定：`confidence` 是证据强度自评（high/medium/low），不是概率；`verification: unverified` 表示未抓到正文，只能作线索。所有数值在使用前必须回原始来源核对。

## 规则 → 卡片覆盖

| 规则 | 级别 | 可阻塞 | 关联卡片数 |
|---|---|---|---|
| [DFM-01](rules/DFM-01.md) | blocker | 是 | 7 |
| [DFM-02](rules/DFM-02.md) | blocker | 是 | 4 |
| [DFM-03](rules/DFM-03.md) | blocker | 是 | 5 |
| [DFM-04](rules/DFM-04.md) | important | 是 | 3 |
| [DFM-05](rules/DFM-05.md) | important | 否 | 5 |
| [DFM-06](rules/DFM-06.md) | important | 否 | 5 |
| [PWR-01](rules/PWR-01.md) | important | 否 | 4 |
| [PWR-02](rules/PWR-02.md) | important | 否 | 5 |
| [PWR-03](rules/PWR-03.md) | important | 否 | 2 |
| [CLK-01](rules/CLK-01.md) | important | 否 | 3 |
| [CLK-02](rules/CLK-02.md) | advisory | 否 | 4 |
| [PROT-01](rules/PROT-01.md) | important | 否 | 3 |
| [THM-01](rules/THM-01.md) | important | 否 | 4 |
| [TEST-01](rules/TEST-01.md) | advisory | 否 | 4 |

## 来源卡

| 卡片 | 主题 | 出版方 | 抓取日期 | 置信度 | 核实 | 适用规则 |
|---|---|---|---|---|---|---|
| `kb-altium-dfm-problems.md` | Altium 常见 8 类 DFM 问题 | Altium 官方资源站（中文） | 2026-12-07 | high | verified | DFM-01, DFM-05, DFM-06, PROT-01, THM-01, TEST-01 |
| `kb-altium-via-in-pad.md` | Altium 资源：Via-in-Pad / VIPPO 填孔盖平工艺 | Altium Resources | 2026-12-07 | high | verified | DFM-06 |
| `kb-easyeda-pcb-primitivepad.md` | EasyEDA Pro `PCB_PrimitivePad` 焊盘原语 API 文档 | 嘉立创EDA专业版（EasyEDA Pro）官方 API 文档 | 2026-12-07 | high | verified | — |
| `kb-eda-agent.md` | eda-agent — Altium Designer 开源 MCP 服务器（Salitronic） | Salitronic（eda-agent 项目页） | 2026-12-07 | high | verified | PROT-01 |
| `kb-eda-cli-notes.md` | 嘉立创EDA专业版 CLI 命令族与 .eprj3 工程结构（内部笔记） | 嘉立创EDA专业版（EasyEDA Pro）官方文档 + 仓库研究笔记 | 2026-12-07 | medium | unverified | — |
| `kb-epson-crystal-circuit.md` | Epson 晶振外围电路应用资料（ER3 系列） | Epson Device | 2026-12-07 | high | verified | CLK-01, CLK-02 |
| `kb-excellon-g85-slot.md` | Excellon 钻孔格式与 G85 槽孔命令 | Vectree（第三方技术说明，非 Excellon 官方标准） | 2026-12-07 | medium | verified | DFM-04 |
| `kb-ipc-2152-current-carrying.md` | IPC-2152 印制板载流能力判定标准 | IPC | 2026-12-07 | high | verified | PWR-01, PWR-02, THM-01 |
| `kb-ipc-2221b.md` | IPC-2221B 印制板通用设计标准 | IPC | 2026-12-07 | high | verified | DFM-02, DFM-03, DFM-05 |
| `kb-ipc-7351-land-pattern.md` | IPC-7351B 表面贴装焊盘图形标准（公开 PDF） | IPC（electronics.org 公开 PDF） | 2026-12-07 | high | verified | — |
| `kb-ipc-a600-acceptability.md` | IPC-A-600M 裸印制板可接受性标准 | IPC | 2026-12-07 | high | verified | DFM-01, DFM-05, DFM-06 |
| `kb-jlc-capabilities.md` | 嘉立创制程能力表 | JLCPCB | 2026-12-07 | high | verified | DFM-01, DFM-02, DFM-03, DFM-05 |
| `kb-jlc-eda-cli.md` | 嘉立创EDA专业版命令行客户端（lceda-pro）官方文档 | 嘉立创EDA专业版（EasyEDA Pro）官方文档 | 2026-12-07 | high | verified | — |
| `kb-jlc-impedance-stackup.md` | 嘉立创阻抗控制叠层能力 | JLCPCB | 2026-12-07 | high | verified | PWR-02, CLK-02 |
| `kb-jlc-ordering-guide.md` | 嘉立创下单前技术指导 | JLCPCB | 2026-12-07 | high | verified | DFM-01, DFM-03, DFM-05, DFM-06, TEST-01 |
| `kb-jlc-panel-rail.md` | 嘉立创 V-CUT 拼板与工艺边制作规范（帮助文档） | 嘉立创帮助文档 | 2026-12-07 | high | verified | DFM-03, TEST-01 |
| `kb-jlc-via-slot.md` | 嘉立创过孔/槽孔避坑指南 | JLCPCB | 2026-12-07 | high | verified | DFM-01, DFM-04, DFM-06 |
| `kb-jlcpcb-regulator-layout.md` | JLCPCB 稳压器 PCB 布局实践指南（博客） | JLCPCB 技术博客 | 2026-12-07 | high | verified | PWR-01, PWR-03 |
| `kb-kicad-assistant.md` | kicad-assistant — KiCad AI 设计审查与修复工具（PyPI） | PyPI 项目页（kicad-assistant） | 2026-12-07 | high | verified | — |
| `kb-kicad-happy.md` | kicad-happy — KiCad 设计审查/SPICE/EMC 技能集（仓库镜像） | Top AI Repos 镜像（aklofas/kicad-happy） | 2026-12-07 | medium | verified | — |
| `kb-kicad-mcp-pro.md` | KiCad MCP Pro — KiCad 校验/DFM/制造导出 MCP 服务器（PyPI） | PyPI 项目页（kicad-mcp-pro） | 2026-12-07 | high | verified | — |
| `kb-nextpcb-crystal-layout.md` | NextPCB 晶振布局与负载电容走线指南 | NextPCB | 2026-12-07 | high | verified | CLK-01, CLK-02 |
| `kb-pcbway-advanced.md` | PCBWay 先进制程能力路线图 | PCBWay | 2026-12-07 | medium | verified | DFM-01, DFM-02 |
| `kb-pcbway-capabilities.md` | PCBWay 标准制程能力表 | PCBWay | 2026-12-07 | high | verified | DFM-01, DFM-02, DFM-03 |
| `kb-rohm-ldo-layout.md` | ROHM 线性稳压器（LDO）PCB 布局应用笔记 | ROHM | 2026-12-07 | high | verified | PWR-01, PWR-02 |
| `kb-saturn-pcb-toolkit.md` | Saturn PCB Toolkit — 免费 PCB 计算工具集 | Saturn PCB Design, Inc. | 2026-12-07 | high | verified | — |
| `kb-ti-crystal-layout.md` | TI 晶振布局应用笔记（sdaa503） | Texas Instruments (TI) | 2026-12-07 | high | verified | CLK-01, CLK-02 |
| `kb-ti-esd-layout.md` | TI ESD 防护布局应用笔记（SLVA680A） | Texas Instruments (TI) | 2026-12-07 | high | verified | PROT-01 |
| `kb-ti-ldo-pmic-layout.md` | TI LDO/PMIC 布局指南（SLVSGA0C，TPS65219 参考设计） | Texas Instruments (TI) | 2026-12-07 | high | verified | PWR-01, PWR-02, PWR-03, THM-01 |
| `kb-ti-via-current-thermal.md` | TI 电机驱动板布局：散热过孔与过孔载流（SLVA959B） | Texas Instruments | 2026-12-07 | high | verified | PWR-02, THM-01 |
| `kb-ucamco-gerber-spec.md` | Ucamco Gerber 层格式规范（Rev 2021.04） | Ucamco | 2026-12-07 | low | unverified | DFM-04, TEST-01 |

## 维护

- 新增卡片放 `knowledge/sources/kb-*.md`，frontmatter 至少含 id/title/url/retrieved_at/publisher/scope/confidence/applies_to。
- 改完卡片重跑本生成脚本刷新 `rules/*.md` 与索引；不要手改生成物里的表格。
- profile 季度复核时同步复核 jlc/pcbway 卡片，数字变动要更新 `retrieved_at`。
