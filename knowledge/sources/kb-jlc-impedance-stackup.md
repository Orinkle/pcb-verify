---
id: kb-jlc-impedance-stackup
title: 嘉立创阻抗控制叠层能力
url: https://jlcpcb.com/impedance
retrieved_at: 2026-12-07
publisher: JLCPCB
scope: 阻抗控制多层板叠层结构与工艺参数；不含高频/Rogers 材料专项选型
confidence: high
verification: verified
applies_to: [PWR-02, CLK-02]
---

## 关键事实

- 阻抗控制板最小线宽/线距 3.5mil；最小过孔 0.2 mm；最小 BGA 焊盘 0.25 mm。
- 页面给出 4 层/6 层标准叠层（无特殊要求与多种 Prepreg 组合），板厚 0.8-2.0 mm，外层铜厚 1/2oz，内层 0.5/1/2oz。
- 列出 Prepreg 介电常数（7628 4.4、3313 4.1、1080 3.91、2116 4.16）、Core Dk 4.6 与阻焊参数；页面附阻抗计算器。

## 适用边界 / 不适用

- 叠层与 Dk/Df 为厂方给定结构；阻抗公差、高频材料（如 Rogers）需报价确认，不在本卡。
- 本卡是 profile 叠层字段的背景来源，不构成线宽/间距 DFM 阈值。

## 与规则的关系

- PWR-02 -> 散热/载流判断需结合叠层铜厚与平面距离；叠层缺失时相关检查标 unknown。
- CLK-02 -> 晶振下方地平面完整性判断以叠层相邻层定义为背景。
