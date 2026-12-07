---
id: kb-kicad-assistant
title: kicad-assistant — KiCad AI 设计审查与修复工具（PyPI）
url: https://pypi.org/project/kicad-assistant/
retrieved_at: 2026-12-07
publisher: PyPI 项目页（kicad-assistant）
scope: 面向 KiCad 工程的 DFM/ERC 审查与自动修复，内置多家板厂 DFM 预设。
confidence: high
verification: verified
applies_to: []
---

## 关键事实

- 可分析 PCB 与原理图，按 JLCPCB/PCBWay/OSHPark 预设做 DFM 校验，并提供 ERC 检查与 DFM 违规自动修复（线宽、过孔尺寸、孔环等）。
- 工具集还包括电源平面、缝合过孔、散热过孔建议、叠层推荐、BOM 导出等 MCP 工具。
- 内置 DFM 预设给出最小走线、最小过孔钻等参数（如 jlcpcb_standard：0.127 mm 走线、0.3 mm 过孔钻）。

## 适用边界

- 依赖 KiCad 工程文件；预设参数是工具内置默认值，不等同板厂最新能力表，下单前需以板厂 profile 复核。
- 工具定位审查辅助，其自动修复结果仍需人工复核。

## 与规则的关系

- 不直接映射规则 ID；作为同类 DFM 工具对照，说明 L1 独立复核与 EDA/第三方 DRC 的分工。
