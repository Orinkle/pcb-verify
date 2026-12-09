# notes.md — M3_missing_via_real 已核实事实（2026-12-09）

## 变异体来源
- 源包：`runs/2026-12-09/D03-cli/blink`（git 跟踪的真实导出包；复制后原地字节级未改）。
- 本目录为独立副本，仅一处最小篡改。

## 变异动作（坐标单位 mm）
- 目标坐标：(3.810, 2.032)。
- `gerber/Drill_PTH_Through.DRL`：删去钻孔行 `X3.81Y2.032`。
- `gerber/Drill_PTH_Through_Via.DRL`：删去钻孔行 `X3.81Y2.032`。
- GTL / GBL 过孔闪片保留：`Gerber_TopLayer.GTL`、`Gerber_BottomLayer.GBL` 的
  `G01X381000Y203200D03*` 仍在；形态为「同点多层闪片但无钻孔」。

## 打包自洽性
- `gerber.zip` 由改后 `gerber/` 目录用 python `zipfile` 重新打包；条目为裸文件名，
  顺序对齐原包；zip 内每条目与 `gerber/` 对应文件字节一致（无矛盾旧 zip）。

## 随包保留、未重新生成的静态产物
- `netlist.net`、`pad-truth.json`、`bom.csv`、`pnp.csv`、`alignment-report.json`、
  `gerber/FlyingProbeTesting.json`、`gerber/PCB下单必读.txt` 按源包原样复制。
- `alignment-report.json` 为导出阶段静态报告，未随变异重新生成；L0 内核不解析该文件。

## 核验真值（复用 fixtures/blink/，不随包改动）
- truth：`fixtures/blink/out/netlist.net`（与真包自带 `netlist.net` 内容一致，
  sha256 前 12 位 `47c8be6bbeba`）。
- pad-truth：`fixtures/blink/pad-truth.json`（真包自带 `pad-truth.json` 多
  `lengthUnit` / `padCount=6`，pads 数组相同）。

## 实测结果（两个入口均跑，命令见 `verify.sh`，转录与快照见 `evidence/`）
- verdict：`not_equivalent`；pipeline 状态：`defect`。
- 命中 code：`MISSING_VIA` @ (3.810, 2.032)（`evidence.coordinates_mm` 带坐标）。
- 伴随 code：`OPEN_CIRCUIT`、`PAD_COUNT_MISMATCH`、
  `MULTI_PIN_NET_COUNT_MISMATCH`、`NET_SIZE_DISTRIBUTION_MISMATCH`。
- runner 步骤留痕：project skipped / export skipped / l0 ok / explain ok /
  validate ok / report ok。

## 架构口径（本任务不越界）
- L0 为确定性真值，不参与投票；投票只用于「是否升级 severity」「规则命中是否成立」。
- 不引入 `confidence` 字段；不新建 `reviewers/` 或 `aggregate` 模块。
