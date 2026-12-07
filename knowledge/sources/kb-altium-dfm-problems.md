---
id: kb-altium-dfm-problems
title: Altium 常见 8 类 DFM 问题
url: https://resources.altium.com.cn/p/common-dfm-problems
retrieved_at: 2026-12-07
publisher: Altium 官方资源站（中文）
scope: 制造前可在 EDA 规则中拦截的典型 DFM 失效模式；阈值仍以板厂 profile 为准
confidence: high
verification: verified
applies_to: [DFM-01, DFM-05, DFM-06, PROT-01, THM-01, TEST-01]
---

## 关键事实

- 焊环破裂：最常见于内层；需设 Minimum Annular Ring，外层与内层分别按厂公差取值。
- 铜特征尺寸不足：用 Width 最小值与 Clearance 规则控制铜特征及其间距。
- 酸陷阱：锐角铜特征滞留蚀刻液；Acute Angle 规则引导走线以 45°/90° 接入焊盘。
- 钻孔到铜间距不足：内层风险在布局评审中不可见；用 Clearance 矩阵孔行复核。
- 阻焊细缝/开窗错误：细间距引脚间阻焊桥过薄会脱落，缺桥会导致焊料桥连。
- SMD 焊盘连接不均（立碑风险）：小 SMD 宜用热焊盘连接并保证封装对称。
- 未填/未封帽的盘内过孔：焊料会沿孔壁流走造成缺锡；需在制造说明标注填孔封帽。
- 元件间距干涉与丝印压焊盘：分别用 Component Clearance、Silk to Solder Mask Clearance 拦截。

## 适用边界 / 不适用

- 视角来自 Altium Designer 规则体系；问题清单可映射到制造包独立复核，不代表厂方强制阈值。
- 立碑、元件间距等为装配/布局风险，不按制造 blocker 处理。

## 与规则的关系

- DFM-01 -> 内层焊环破裂风险对应孔环余量复核。
- DFM-05 -> 阻焊桥厚度与开窗 Expansion 对应阻焊桥检查。
- DFM-06 -> via-in-pad 未填/未盖的失效模式与标注要求。
- THM-01 -> 小器件热焊盘连接对称性作为散热/焊接旁证。
- PROT-01 / TEST-01 -> 元件间距、丝印与标记完整性作为布局/可测性旁证。
