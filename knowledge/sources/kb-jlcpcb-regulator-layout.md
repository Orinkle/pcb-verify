---
id: kb-jlcpcb-regulator-layout
title: JLCPCB 稳压器 PCB 布局实践指南（博客）
url: https://jlcpcb.com/blog/voltage-regulator-pcb-practical-design-guide
retrieved_at: 2026-12-07
publisher: JLCPCB 技术博客
scope: 线性/开关稳压器的电容就近放置、回流路径、热设计与电容取值边界等通用实践。
confidence: high
verification: verified
applies_to: [PWR-01, PWR-03]
---

## 关键事实

- 输入电容靠近 VIN 与地引脚、输出电容靠近 VOUT 与地引脚，缩短电流路径、降低走线电阻与寄生电感；关键是电气距离而非视觉对称。
- 小陶瓷电容负责高频低阻抗，大电解/聚合物电容提供 bulk 能量；电容值、介质、耐压与 ESR 必须符合稳压器 datasheet，不能用通用值替代。
- 输出电容影响环路稳定性，“容量越大越好”不成立；部分稳压器规定最小值或 ESR 范围。
- 布线前先算功耗：电气正确的设计若稳压器无法散热仍会失效；大压差/大电流场景需评估散热片或 buck 方案。

## 适用边界

- 博客为通用实践综述，不针对具体料号；取值与稳定性判据以器件 datasheet 为准。
- 线性稳压器压差转化为热，开关稳压器在大压差/大电流下更合适；器件选型不在本卡规则范围。

## 与规则的关系

- PWR-01：电容就近与回流路径检查依据。
- PWR-03：去耦电容角色划分的背景。
