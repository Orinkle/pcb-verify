---
id: kb-eda-cli-notes
title: 嘉立创EDA专业版 CLI 命令族与 .eprj3 工程结构（内部笔记）
url: https://prodocs.easyeda.com/cn/api/guide/cli.html
retrieved_at: 2026-12-07
publisher: 嘉立创EDA专业版（EasyEDA Pro）官方文档 + 仓库研究笔记
scope: lceda-pro 命令族、会话/执行/校验口径与 `.eprj3` 文件夹化工程目录结构。
confidence: medium
verification: unverified
applies_to: []
---

> **实测状态：本机未安装 `lceda-pro` / EasyEDA Pro 客户端，未实测；以下命令族与工程结构均来自官方文档与仓库既有研究笔记（`docs/research/jlc-cli.md`），未在本机跑通；所有命令行为标记为 `unverified-on-host`，不得当作已验证结论引用。**

## 1. CLI 命令族（文档口径，Pro 4.1.x）

| 命令 | 用途 | 关键参数/备注 |
| --- | --- | --- |
| `lceda-pro doctor` | 探测 CLI 端点与桥接身份，不要求编辑器已打开 | 返回连通性与桥接/客户端版本 |
| `lceda-pro open --path <工程> [--headless <bool>]` | 打开工程并返回 session id；`.eprj3` 文件夹工程与编辑器双向同步 | 不带 `--path` 打开裸编辑器 |
| `lceda-pro session list` | 列出当前活跃会话 | 每个编辑器窗口对应一个会话 |
| `lceda-pro session close --session <id> [--destroy]` | 关闭会话；`--destroy` 一并关闭窗口/销毁资源 | 适配层按幂等口径处理 |
| `lceda-pro session abort` | 强制结束会话（最后手段，未保存编辑会丢失） | — |
| `lceda-pro mode query` / `mode switch --target <offline\|half_offline>` | 查询/切换离线运行模式 | online 模式不可由此切换 |
| `lceda-pro doc api [--class-name <类>] [--method-name <方法>]` | 列出/查看可用 API 方法 | — |
| `lceda-pro format validate --file <文件> [--lenient]` | 落盘前校验生成文件格式 | — |
| `lceda-pro invoke --session <id> --code/--code-file <js> [--args '<json>'] [--timeout <ms>]` | 在已打开工程上下文执行 JS 脚本 | 返回值需与磁盘落盘复核 |
| `lceda-pro --mcp stdio` / `--mcp http --port 3030 [--host <addr>] [--token <t>]` | 以 MCP 方式暴露桥接 | 顶层选项 |

统一 JSON 信封（既有研究笔记口径）：顶层先查 `ok`；`ok=false` 看 `error.message`；`ok=true` 仍需复核 `value` 字段与磁盘产物存在性，不允许静默产出空包。

## 2. `.eprj3` 文件夹化工程结构

`.eprj3` 为文件夹化工程（老 `.eprj2` 才是 SQLite）。典型布局：

```
MyBoard.eprj3/                  # 或工程目录下的 MyBoard.eprj3 索引文件
├── MyBoard.eprj3               # 索引 JSON：profile.schematics / sheets / pcbs / panels
├── sch/
│   └── <图名>/
│       ├── <页>.esch2          # 原理图页面（每行一条 JSON，type 决定语义）
│       ├── <图名>.ecfg         # 原理图配置
│       └── <图名>.evar         # 变量
├── pcb/
│   └── <PCB>.epcb2             # PCB 文档
└── panel/
    └── <拼板>.epan2            # 拼板
```

- 各文档文件每行一条 JSON，记录里的 `type` 字段决定语义。
- 索引 `profile` 下登记的原理图/PCB/拼板应与落盘文件互相对得上；登记了但磁盘缺失的，记入 `warnings`，不改动工程文件。

## 3. 边界与未决项

- 浏览器版不支持 CLI；命令参数随 Pro 版本可能变化，引用前需对应当前客户端版本。
- WSL 内 CLI 无法直连 Windows 桌面客户端桥接；驱动 GUI、起 MCP server 不在本仓库适配层范围内。
- 仓库本机探测结论（2026-12-07）：WSL 与 Windows 侧均未命中 `lceda-pro` / `lceda` / `easyeda-pro`，真实导出分支 `blocked`；本笔记不伪造任何真实导出成功记录。
