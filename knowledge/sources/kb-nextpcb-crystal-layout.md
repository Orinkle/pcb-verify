---
id: kb-nextpcb-crystal-layout
title: NextPCB 晶振布局与负载电容走线指南
url: https://www.nextpcb.com/blog/crystal-oscillator-pcb-layout-load-capacitor-routing
retrieved_at: 2026-12-07
publisher: NextPCB
scope: 晶振电路布局、走线对称、包地与接地经验值；属 advisory 布局建议，非制造强制阈值
confidence: high
verification: verified
applies_to: [CLK-01, CLK-02]
---

## 关键事实

- 晶振到 IC 引脚走线尽量 <10 mm；20 MHz 以上电路始终 <20 mm。
- 负载电容紧贴晶振焊盘而非 IC 侧；介质用 C0G/NP0，容差 ±5% 或更紧。
- 远离开关稳压器、时钟缓冲器、大电流走线 5-8 mm 起；不可与连接器、天线、RF 段共走或相邻。
- XTAL1/XTAL2 短、直、对称；尽量不走过孔，必须换层时过孔靠电容焊盘侧。
- 包地环以 3-5 mm 间距缝合地过孔；多层板相邻层为完整地平面，下方不走其他信号。

## 适用边界 / 不适用

- 厂商博客经验值；距离/间距为起始参考，不构成制造 blocker。
- 电容取值需按晶振 datasheet 与实测频偏调整，本卡不给定值。

## 与规则的关系

- CLK-01 -> 晶振到 IC 距离与两腿走线对称性检查的经验阈值。
- CLK-02 -> 晶振下方走线、地平面完整性、包地过孔间距的检查依据。
