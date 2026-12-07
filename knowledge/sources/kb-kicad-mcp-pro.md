---
id: kb-kicad-mcp-pro
title: KiCad MCP Pro — KiCad 校验/DFM/制造导出 MCP 服务器（PyPI）
url: https://pypi.org/project/kicad-mcp-pro/
retrieved_at: 2026-12-07
publisher: PyPI 项目页（kicad-mcp-pro）
scope: KiCad 原理图/PCB/ERC/DRC/DFM/制造导出工具集，及其自我定位的能力边界。
confidence: high
verification: verified
applies_to: []
---

## 关键事实

- MCP 服务器暴露原理图、PCB、校验、DFM 与制造导出相关工具；默认 bounded `default` 剖面仅提供 24 个只读审查工具。
- 项目自我定位为专业 first-pass 设计与审查助手，不是自动签字授权机构；产出需合格人工复核后才能投产或装配。
- SI/PI/EMC/热工具为闭式一阶估算，典型精度约 5–10%，不替代 2D/3D 场求解器。

## 适用边界

- 上述精度区间为工具方自述，不是第三方评测数据。
- ERC/DRC 复用 KiCad 自身引擎；与本仓库在制造包上做独立复核的层次不同。

## 与规则的关系

- 不直接映射规则 ID；支撑“advisory/first-pass、不做终局签字”的定位，对应 finding 需带 confidence/requires_simulation 的口径。
