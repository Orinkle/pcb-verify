---
id: kb-ti-via-current-thermal
title: TI 电机驱动板布局：散热过孔与过孔载流（SLVA959B）
url: https://www.ti.com/lit/an/slva959b/slva959b.pdf
retrieved_at: 2026-12-07
publisher: Texas Instruments
scope: 散热过孔连接方式、过孔阵列与单孔载流参考值；面向电机驱动/功率板
confidence: high
verification: verified
applies_to: [PWR-02, THM-01]
---

## 关键事实

- 散热过孔应直连铜层，不用热焊盘（thermal relief）连接；孔周整圈接接地平面，阻焊不要盖住过孔以免空洞。
- 散热焊盘下方布过孔阵列；指南建议 20mil 外径 / 8mil 孔，分组阵列以降低层间热阻。
- 过孔载流：过孔直径一般不小于走线宽度；以平面载流时，多过孔靠近电流进出引脚布置。
- 按 IPC-2152、10°C 温升、1oz 铜（表 3-1）：6mil 0.2A、8mil 0.55A、10mil 0.81A、12mil 0.84A、16mil 1.1A。

## 适用边界 / 不适用

- 数值为该电机驱动参考设计条件下的指南值；换铜厚、板厚、温升目标需重算，不可照抄。
- 属功率板布局经验，不替代 IPC-2152 图表或厂方载流确认。

## 与规则的关系

- PWR-02 -> LDO/功率器件散热过孔直连与阵列布置的依据。
- THM-01 -> 功率器件过孔数量/直径与载流-温升复核的参考。
