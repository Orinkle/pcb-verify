---
id: kb-ipc-7351-land-pattern
title: IPC-7351B 表面贴装焊盘图形标准（公开 PDF）
url: https://www.electronics.org/TOC/IPC-7351B.pdf
retrieved_at: 2026-12-07
publisher: IPC（electronics.org 公开 PDF）
scope: 表面贴装焊盘图形的尺寸、形状、公差及阻焊/钢网/庭院边界等安装条件要求。
confidence: high
verification: verified
applies_to: []
---

## 关键事实

- 标准规定表面贴装焊盘图形的通用尺寸、形状与公差要求，目标是保证合适焊角面积以满足 IPC J-STD-001 焊点要求，并便于检验、测试与返修。
- 焊盘图形需同时考虑阻焊开窗、钢网开孔、相邻器件间距、器件底部与板面间距、keep-out 区与粘接等安装条件。
- 器件具体封装尺寸以厂商 datasheet 为准；标准提示厂商 datasheet 可能不满足 JEDEC 标准外形。

## 适用边界

- 这是 land pattern 设计标准，不是板厂 DFM 能力表；实际开窗/间距仍需结合板厂 profile。
- 庭院（courtyard）等要素主要按回流焊工艺给出，波峰焊等工艺需用户自行调整。

## 与规则的关系

- 不直接映射规则 ID；为焊盘图形合理性检查提供标准背景，避免把 EDA 库默认封装直接当作合规结论。
