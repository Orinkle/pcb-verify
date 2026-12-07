---
id: kb-jlc-panel-rail
title: 嘉立创 V-CUT 拼板与工艺边制作规范（帮助文档）
url: https://www.jlc.com/portal/server_guide_4067.html
retrieved_at: 2026-12-07
publisher: 嘉立创帮助文档
scope: SMT 拼板时光学点到板边距离、伸出器件挖空、连接边宽度等工艺边规范。
confidence: high
verification: verified
applies_to: [DFM-03, TEST-01]
---

## 关键事实

- SMT 拼板时光点中心到板边至少 3.85 mm，避免贴片机导轨遮挡导致光学点无法识别。
- 有器件伸出板外时，需在工艺边上做 CNC 挖空处理；板内锣空备注 “CNC”、V 割备注 “V-CUT”，与外形放在同一层。
- 板边圆弧/突出边不能 V 割；凹槽边尽量不做 V 割、采用锣空避免夹角；板内承重连接边最小宽度 3 mm。

## 适用边界

- 该规范为嘉立创 SMT 拼板口径；其他板厂导轨/光学点距离要求可能不同，需按对应 profile。
- 拼板方式（V-CUT/邮票孔/桥连）与板间距受单板外形与产线条件限制，不能脱离实际套用。

## 与规则的关系

- DFM-03：器件/铜到板边与工艺边间距判断的补充背景。
- TEST-01：Mark 点/定位孔与可测性检查参照。
