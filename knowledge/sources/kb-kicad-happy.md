---
id: kb-kicad-happy
title: kicad-happy — KiCad 设计审查/SPICE/EMC 技能集（仓库镜像）
url: https://topairepos.com/repos/aklofas/kicad-happy
retrieved_at: 2026-12-07
publisher: Top AI Repos 镜像（aklofas/kicad-happy）
scope: KiCad 原理图/PCB/Gerber 分析、SPICE 测试台、EMC 预合规、热与保护器件审计。
confidence: medium
verification: verified
applies_to: []
---

## 关键事实

- 可解析原理图、PCB 布局、Gerber 与参考设计；EMC 预合规检查覆盖接地平面空洞、去耦、I/O 滤波、时钟走线、差分对偏斜、板边辐射、PDN 阻抗、ESD 路径等。
- 保护审计逐个连接器检查 ESD 钳位/保险丝覆盖，标出外露无保护信号；热域估算 LDO、开关稳压器、采样电阻结温并查封装 RθJA。
- 配套 datasheets 技能从器件 PDF 抽取结构化规格，按 MPN 缓存并带质量评分。

## 适用边界

- 条目来自仓库镜像页；检测器数量与规则明细以上游仓库为准，镜像快照可能滞后。
- 热与 EMC 为预合规估算，不替代实测或场仿真。

## 与规则的关系

- 不直接映射规则 ID；其保护/热/EMC 检查分类与本仓库 PWR/PROT/THM 域划分可对照。
