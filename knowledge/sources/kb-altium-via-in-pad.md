---
id: kb-altium-via-in-pad
title: Altium 资源：Via-in-Pad / VIPPO 填孔盖平工艺
url: https://resources.altium.com/p/increase-your-component-and-trace-high-density-pad-technology
retrieved_at: 2026-12-07
publisher: Altium Resources
scope: 焊盘内过孔的吸锡风险、填充盖平整平工艺与 IPC-4761 类型标注要求。
confidence: high
verification: verified
applies_to: [DFM-06]
---

## 关键事实

- 过孔置于 SMD 焊盘内以节省周边空间；开放过孔 barrel 在回流时会吸锡，造成单侧/双侧焊点凹陷或缺锡。
- 真正 VIPPO 工艺通常需要填孔、固化、铜盖平并整平焊盘；细间距 BGA 的盲埋微孔过孔在焊盘内必须填充、盖平、整平以避免焊接缺陷。
- 制造备注中应明确 via-in-pad 类型并引用 IPC-4761 过孔保护类型（如 Type VII），避免 “filled/plugged/capped/plated over” 用语歧义。

## 适用边界

- 是否支持填孔盖平取决于板厂工艺与加价选项，需在 profile/询价阶段确认。
- 规则检查只能从 drill/copper/mask 证据判断“未填/未盖”迹象，不能替代工厂工艺确认。

## 与规则的关系

- DFM-06：via-in-pad 未填/未盖检查的依据，解释吸锡风险与备注标注要求。
