---
id: kb-ti-esd-layout
title: TI ESD 防护布局应用笔记（SLVA680A）
url: https://www.ti.com/lit/an/slva680a/slva680a.pdf
retrieved_at: 2026-12-07
publisher: Texas Instruments (TI)
scope: 板级 ESD 防护中 TVS 就近放置、受保护 IC 位置与接地低阻抗路径布局。
confidence: high
verification: verified
applies_to: [PROT-01]
---

## 关键事实

- TVS 尽量靠近 ESD 源/连接器放置；受保护 IC 距 TVS 的距离应明显大于 TVS 距连接器的距离，引导 ESD 电流经 TVS 入地。
- ESD 源到 TVS 之间不走未保护电路；走线尽量平直，必须转角时优先曲线、最大 45°；TVS 到地路径的电感最小化很关键。
- 尽量不在 ESD 源与 TVS 间换层打过孔；TVS 接地引脚接到同层地平面，并与相邻层地平面缝合，接地引脚旁就近打过孔。

## 适用边界

- 笔记聚焦板级 ESD 布局；器件选型（TVS 反向工作电压、钳位功率、结电容）需按接口标准与系统要求另选。
- 布局建议不能替代 ESD 等级测试。

## 与规则的关系

- PROT-01：连接器 TVS 就近与距离检查的直接依据。
