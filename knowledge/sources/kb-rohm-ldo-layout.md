---
id: kb-rohm-ldo-layout
title: ROHM 线性稳压器（LDO）PCB 布局应用笔记
url: https://fscdn.rohm.com/en/products/databook/applinote/ic/power/linear_regulator/bdxxfa1_ldo_pcb-e.pdf
retrieved_at: 2026-12-07
publisher: ROHM
scope: LDO 输入/输出电容位置、布线宽度与裸露散热焊盘/过孔布局要求。
confidence: high
verification: verified
applies_to: [PWR-01, PWR-02]
---

## 关键事实

- VCC 旁路电容用低 ESR 陶瓷电容，建议同面放置在距 VCC 引脚 5 mm 内；输入 bulk 电容受空间限制可放反面，但须先满足旁路电容要求。
- 输出电容是误差放大器相位补偿元件之一，距 IC 2 cm 以内；额外 bulk 电容可放置更远。
- VIN/VO/GND 走线优先同层，线宽满足载流能力；必须换层时加多个过孔保证电流容量。
- 带裸露散热焊盘的器件须将焊盘接地；大功耗时表层地铜不足可借用内层/底层地平面，并在 IC 正下方或附近布多个散热过孔。

## 适用边界

- 5 mm、2 cm 等数值为 ROHM 该笔记建议；不同 LDO 的稳定性/ESR 要求不同，不可照抄。
- 电解电容高温寿命受限，靠近 IC 时走线宽度按允许电流取最小宽度。

## 与规则的关系

- PWR-01：输入/输出电容距离检查依据。
- PWR-02：散热铜面积与散热过孔检查依据。
