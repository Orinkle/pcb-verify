---
id: kb-pcbway-capabilities
title: PCBWay 标准制程能力表
url: https://m.pcbway.com/capabilities.html
retrieved_at: 2026-12-07
publisher: PCBWay
scope: 标准在线打样 1-10 层刚性 FR-4 能力；软板、HDI、金属基需联系销售，不在本表
confidence: high
verification: verified
applies_to: [DFM-01, DFM-02, DFM-03]
---

## 关键事实

- 标准层数 1-10 层；板厚 0.4-2.4 mm；最大板尺寸 500×1100 mm。
- 最小线宽/线距 0.10/0.10 mm（4mil）；建议设计 ≥0.15 mm 以控制成本。
- CNC 钻孔 0.2-6.3 mm；成品孔径 0.2-6.2 mm；成品孔公差 ±0.08 mm。
- 最小孔环 0.15 mm（6mil），指中间带过孔的焊盘环宽。
- 阻焊为 LPI；最小字符宽 0.15 mm、字符高 0.8 mm，字符宽高比 1:5。
- 金属化半孔最小直径 0.6 mm；break-routing 拼版板间留 1.6 mm 间距。

## 适用边界 / 不适用

- 移动版能力页；超出层数、尺寸或特殊材料需邮件确认销售。
- 本表为标准档，先进/HDI 能力见 kb-pcbway-advanced。

## 与规则的关系

- DFM-01 -> 孔环下限 0.15 mm；成品孔径与公差用于钻孔余量复核。
- DFM-02 -> 线宽/线距下限 0.10 mm，推荐设计 ≥0.15 mm。
- DFM-03 -> 板边/拼版间距以半孔直径与 break-routing 间距为旁证；板边铜距阈值需向厂方确认。
