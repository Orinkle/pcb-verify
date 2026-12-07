---
id: kb-jlc-capabilities
title: 嘉立创制程能力表
url: https://jlcpcb.com/capabilities/Capabilities_Blank
retrieved_at: 2026-12-07
publisher: JLCPCB
scope: 1-32 层刚性板在线下单能力；不含软板、金属基板、HDI 专项细节
confidence: high
verification: verified
applies_to: [DFM-01, DFM-02, DFM-03, DFM-05]
---

## 关键事实

- 1-2 层 1oz 最小线宽/线距 0.10/0.10 mm；多层 0.09/0.09 mm；BGA fan-out 局部可接受 3mil。
- PTH 孔环：2 层 1oz 推荐 ≥0.25 mm、绝对最小 0.18 mm；多层 1oz 推荐 ≥0.20 mm、绝对最小 0.15 mm。
- NPTH 焊盘环推荐 ≥0.45 mm，用于在孔周留出封膜所需铜环。
- 最小过孔 0.15 mm 孔 / 0.25 mm 外径；0.1 mm 孔仅限板厚 ≤1 mm 且 ENIG/OSP 表面处理。
- 字符到焊盘最小距离 0.15 mm；最小可识别字符线宽 0.15 mm。
- 2oz 及更厚铜的线宽/线距另见页面表格，本卡不复制。

## 适用边界 / 不适用

- 能力值随工艺版本变化，profile 必须记录取值日期与来源，不能写死为永久真值。
- 本表为英文在线能力表；软板、FPC、铝基板、铜基板、HDI 等需单独确认。
- 板边铜间距、槽孔规则不在本卡主表，见 kb-jlc-ordering-guide 与 kb-jlc-via-slot。

## 与规则的关系

- DFM-01 -> 孔环阈值取本卡推荐值；绝对最小值仅作下限参考，低于推荐值应提示风险。
- DFM-02 -> 线宽/线距按层数与铜厚取页面对应值。
- DFM-03 -> 板边间距不在本卡，引用 ordering-guide 卡。
- DFM-05 -> SMD 焊盘不同网络间距 0.15 mm；阻焊开窗能力见 ordering-guide 卡。
