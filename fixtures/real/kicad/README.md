# real/kicad 真实配对夹具

第二组真实配对：一个合格的第三方 `.eprj3` 工程 + 由它在客户端导出的生产包。
与 `fixtures/blink/`（第一组基线）相互独立，工程与生产包同出一源，不混用。

## 来源

- 工程：官方转换器仓库 `easyeda/kicad-to-easyeda-eprj3`（codeload `main`，
  340452 B）自带的 KiCad 示例 `example/kicad/kicad-project`，经
  `node scripts/convert-kicad.js convert` 转为 `.eprj3`。
- 生产包：Windows 侧嘉立创EDA专业版 `lceda-pro` 4.1.126（build `e878aa07`）
  真实导出，适配器 `tools.jlc.cli export` 信封 `ok:true`，session 已关闭，
  耗时约 10.9s。

## 完整性 gate（tools.jlc.eprj3.load）

- `degraded: false`
- COMPONENT：total 6，empty 0，ratio 1.0
- PAD_NET：total 28，empty 0，ratio 1.0
- warnings：无

## 目录

- `kicad-project.eprj3` / `pcb/` / `sch/`：转换产出的工程原件。
- `out/netlist.net`：Protel2 原理图网表（ground truth）。
- `out/pad-truth.json`：焊盘级真值（padCount 141，pads 141）。
- `out/bom.csv` / `out/pnp.csv`：BOM 与坐标贴片表。
- `out/gerber/`：各层 Gerber + 钻孔文件；`out/gerber.zip` 为客户端原始打包。

## 核验口径（2026-12-09 实跑）

L0 状态 `blocked_by_truth`：pad-truth 覆盖 81/141 = 0.5745 < 0.99。
其余发现（PAD_COUNT_MISMATCH / MULTI_PIN_NET_COUNT_MISMATCH /
NET_SIZE_DISTRIBUTION_MISMATCH / OPEN_CIRCUIT）是转换演示板网表与焊盘
未完全对齐的线索；真值补齐前不外推板级缺陷结论。
