---
id: kb-ti-ldo-pmic-layout
title: TI LDO/PMIC 布局指南（SLVSGA0C，TPS65219 参考设计）
url: https://www.ti.com/document-viewer/lit/html/SLVSGA0C/GUID-421850F3-0F3B-4389-9D55-06CB14A63C87
retrieved_at: 2026-12-07
publisher: Texas Instruments (TI)
scope: PMIC/DCDC/LDO 输入输出电容、电感、FB 走线与地过孔的布局要求。
confidence: high
verification: verified
applies_to: [PWR-01, PWR-02, PWR-03, THM-01]
---

## 关键事实

- 输入电容尽量靠近 IC 引脚；输入节点存在高频开关电流，敏感信号不要靠近；GND 焊盘建议每安培配置 3–4 个地过孔。
- 电感靠近 PMIC 并与 IC 同层放置，缩短 SW 节点走线；SW 节点电压摆幅大、是主要 EMI 源，必要时可加 RC 吸收。
- FB 引脚以走线接到本地输出电容，走线电阻 <1 Ω；该器件不支持远端采样，FB 应远离噪声节点与电感下方。
- LDO 输入电容靠近 PVIN_LDOx 引脚；局部输出电容尽量靠近电感以降低电磁辐射。

## 适用边界

- 指南以 TPS65219 PMIC/DCDC 参考设计为背景；纯 LDO 板上的电感、SW 节点条目不适用。
- 过孔数量、走线电阻阈值是该器件建议值；其他器件须回各自 datasheet，不可照抄。

## 与规则的关系

- PWR-01：CIN/COUT 就近检查依据。
- PWR-02：地过孔与散热布局参考。
- PWR-03：电源引脚就近去耦的旁证。
- THM-01：功率器件地过孔阵列思路参照。
