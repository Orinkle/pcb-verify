---
id: TEST-01
category: testability
default_severity: advisory
blocking_allowed: false
required_inputs: [gerber_copper, gerber_mask, placement, bom]
check: fiducial_testpoints
source_keys: [altium, jlc]
source_card_count: 4
generated_from: design_review/rules.json
---

# TEST-01 缺少 fiducial/测试点/调试接口

## 判定口径

- 默认级别：`advisory`；允许阻塞：`否`。
- 检查入口：`fiducial_testpoints`；所需输入：`gerber_copper`、`gerber_mask`、`placement`、`bom`。
- 证据要求：无网络焊盘、阻焊开窗、测试点候选。
- 缺任一 required_input 时输出 `unknown`，不得用默认值补，不得默认 pass。
- 本规则 `blocking_allowed=false`：在任何 profile 下都不得阻塞，只做 advisory/important 提示。

## 适用边界

- 可测性建议属 advisory，板厂拼版/工艺边能力差异大，需结合 profile notes。

## 来源卡

| 卡片 | 出版方 | 置信度 | 抓取日期 |
|---|---|---|---|
| `kb-altium-dfm-problems.md` | Altium 官方资源站（中文） | high | 2026-12-07 |
| `kb-jlc-ordering-guide.md` | JLCPCB | high | 2026-12-07 |
| `kb-jlc-panel-rail.md` | 嘉立创帮助文档 | high | 2026-12-07 |
| `kb-ucamco-gerber-spec.md` | Ucamco | low | 2026-12-07 |

契约键：`altium`、`jlc`。
