---
id: kb-eda-agent
title: eda-agent — Altium Designer 开源 MCP 服务器（Salitronic）
url: https://salitronic.com/eda-agent/
retrieved_at: 2026-12-07
publisher: Salitronic（eda-agent 项目页）
scope: 接入实时 Altium 会话的 MCP 桥接、31 项 audit 检查套件与离线 CI 输出。
confidence: high
verification: verified
applies_to: [PROT-01]
---

## 关键事实

- 通过 DelphiScript 轮询桥接接入实时 Altium Designer 会话；Python 侧经文件 IPC 发命令，暴露 600+ 工具，覆盖原理图、PCB、库、项目、audit、渲染、SPICE。
- `design_lint_report` 一次 IPC 跑 31 项规则检查：原理图侧含参数可见性、电源端口方向、浮空端口、无驱动网络、位号重复等；PCB 侧含 DNP 变体、盖油过孔比例、近失配走线端点、无回流信号过孔、过孔天线、板外器件、焊盘靠边等。
- 支持离线读取 `.SchDoc`/`.PrjPcb`，输出 SARIF 与 `--fail-on` 退出码，可进入硬件 CI。

## 适用边界

- 主后端为 Altium；项目页未列其他 EDA 后端支持情况，不据此推断 KiCad/EasyEDA 兼容度。
- 31 项 audit 不等于完整 DFM/SI/PI 验证；检查范围以工具自报为准。

## 与规则的关系

- PROT-01：其 PCB 侧 audit 含保护/回流相关检查，可作为连接器 ESD 审查的同类参照。
