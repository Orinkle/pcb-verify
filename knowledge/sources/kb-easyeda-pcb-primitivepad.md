---
id: kb-easyeda-pcb-primitivepad
title: EasyEDA Pro `PCB_PrimitivePad` 焊盘原语 API 文档
url: https://prodocs.easyeda.com/en/api/reference/pro-api.pcb_primitivepad.html
retrieved_at: 2026-12-07
publisher: 嘉立创EDA专业版（EasyEDA Pro）官方 API 文档
scope: PCB/封装焊盘原语类的方法签名与参数说明。
confidence: high
verification: verified
applies_to: []
---

## 关键事实

- `PCB_PrimitivePad` 是 PCB/封装焊盘原语类，实现 `IPCB_PrimitiveAPI` 接口。
- `create(layer, padNumber, x, y, rotation, pad, net, hole, holeOffsetX, holeOffsetY, holeRotation, metallization, padType, specialPad, solderMaskAndPasteMaskExpansion, heatWelding, primitiveLock)` 用于创建焊盘。
- 另有 `delete(primitiveIds)`、`get(primitiveIds)`、`getAll(...)`、`modify(primitiveId, property)`；多数读/写方法标注 BETA。

## 适用边界

- 方法签名以英文版 API 文档为准；BETA 方法的参数与行为可能随版本调整。
- 文档只描述 API 形态，不构成焊盘尺寸或工艺合规依据。

## 与规则的关系

- 不直接对应 L1 规则；供后续从 `.eprj3` 读取焊盘几何/网络属性的工具层参考。
