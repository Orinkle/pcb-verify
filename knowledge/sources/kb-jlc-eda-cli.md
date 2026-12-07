---
id: kb-jlc-eda-cli
title: 嘉立创EDA专业版命令行客户端（lceda-pro）官方文档
url: https://prodocs.easyeda.com/cn/api/guide/cli.html
retrieved_at: 2026-12-07
publisher: 嘉立创EDA专业版（EasyEDA Pro）官方文档
scope: lceda-pro 命令族、会话管理、JS 脚本执行与 MCP 暴露方式的文档口径。
confidence: high
verification: verified
applies_to: []
---

## 关键事实

- 命令族含 `activate/open/stop/doctor`、会话管理（`session list/close/abort`）与运行模式切换（`mode query/switch`）。
- `open --path <工程> [--headless <bool>]` 打开工程并返回 session id；`.eprj3` 文件夹工程与编辑器双向同步。
- `invoke --session <id> --code/--code-file [--args <json>] [--timeout <ms>]` 在工程上下文执行 JS；`doc api` 列出可用方法，`format validate --file` 校验生成文件。
- 顶层 `--mcp stdio|http` 可把桥接暴露为 MCP 服务。

## 适用边界

- 文档为 Pro 4.1.x 口径；浏览器版不支持 CLI，命令参数随版本可能变化。
- 本仓库本机未安装该客户端，命令族来自官方文档、未在本机实测；详见 `kb-eda-cli-notes.md`。

## 与规则的关系

- 不直接对应 L1 规则；属于工具/数据获取层背景，支撑 `.eprj3` 导出与 API 取数路径判断。
