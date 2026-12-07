---
id: kb-ti-crystal-layout
title: TI 晶振布局应用笔记（sdaa503）
url: https://www.ti.com/lit/an/sdaa503/sdaa503.pdf
retrieved_at: 2026-12-07
publisher: Texas Instruments (TI)
scope: MCU/ASM RTC 无源晶振在 PCB 上的放置、负载电容与走线、地平面及屏蔽建议。
confidence: high
verification: verified
applies_to: [CLK-01, CLK-02]
---

## 关键事实

- 晶振尽量靠近 X1/X2 引脚，走线最长 200 mil（5 mm）；每增加约 1 mm 走线引入 0.3–0.5 pF 杂散电容，抬高有效负载电容、降低负阻。
- 晶振与负载电容放在 PCB 同一面；CL1/CL2 分别紧邻 X1/X2，各自接地过孔，两个电容不共用同一个地过孔。
- X1/X2 走线只走一层、不换层、不加过孔；负载电容选用 C0G/NP0 介质。
- 晶振周围全层 keepout，下方保持完整本地地平面；禁止 VDD 电源平面直接位于晶振下方；高噪声环境可加接地保护环。

## 适用边界

- 笔记面向 ASM/MCU 无源晶振；有源晶振的输出端匹配与滤波不直接套用本卡结论。
- 5 mm 是布局建议上限而非电气保证；实际 ppm、起振裕量仍需按晶振与 MCU datasheet 复核。
- 保护环、金属外壳屏蔽属于可选增强，不是所有板型的强制项。

## 与规则的关系

- CLK-01：晶振到 IC 距离上限与走线对称性检查的距离参考。
- CLK-02：晶振下方走线、地完整性、keepout 与包地建议的依据。
