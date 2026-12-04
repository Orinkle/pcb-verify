# 变异体夹具（单点最小篡改）

每个变异体是一个**完整可跑的生产包目录**：从 `fixtures/blink/out/` 原样复制后，
只对一处铜层图元 / 钻孔做最小篡改；真值（`netlist.net`、`pad-truth.json`）
仍复用 `fixtures/blink/`，不随包改动。

生成方式：复制基线生产包 → 按下表改一行（或删一行 / 加两行）→ 用 kernel CLI
逐个实测，确认命中**期望 code**（不是“任意 FAIL”）。下表“实测”列为
`python3 -m kernel.cli` 实跑结果；坐标单位 mm，容差 ±0.05 mm。

## 篡改清单

### M1_open_circuit —— 正交开路（OPEN_CIRCUIT）

- 改动文件：`gerber/Gerber_TopLayer.GTL`
- 原始行：`G01X534264Y381000D01*`
  （R1.1 焊盘中心 (5.34264, 3.81000) 向上的垂直走线，终点落在焊盘中心）
- 改后行：`G01X534264Y450000D01*`
  （走线裁短到 y=4.50000，与焊盘顶边间隙约 0.258 mm，大于 0.02 mm 吸附容差；
  段保持垂直，**不产生任何斜线**，避免触发默认关闭的 `NON_ORTHOGONAL_TRACK`）
- 期望 code：`OPEN_CIRCUIT`
- 期望坐标：(1.270, 3.810)、(5.343, 3.810)
- 实测：`OPEN_CIRCUIT` @ (1.270, 3.810)、(5.343, 3.810)，
  指纹 `ee85603baa3d81fa`；verdict `not_equivalent`。
- 伴随出现的判定项（已在 `allowed_extra` 列明）：
  `MULTI_PIN_NET_COUNT_MISMATCH`、`NET_SIZE_DISTRIBUTION_MISMATCH`。

### M2_short —— 真短路（SHORT_CIRCUIT）

- 改动文件：`gerber/Gerber_TopLayer.GTL`
- 原始：无（在顶层走线段末尾新增两段）
- 新增行：
  ```
  G01X534264Y381000D02*
  G01X684936Y381000D01*
  ```
  （D02 抬笔到 R1.1 中心 (5.34264, 3.81000)，D01 水平走线到 R1.2 中心
  (6.84936, 3.81000)；把 **CTRL** 与 **LED_A** 两个不同网络的焊盘连起来，
  重建结果并入同一组）
- 期望 code：`SHORT_CIRCUIT`
- 期望坐标：(1.270, 3.810)、(6.849, 3.810)
- 实测：`SHORT_CIRCUIT` @ (1.270, 3.810)、(6.849, 3.810)，
  指纹 `3dc4d3d802554d02`；verdict `not_equivalent`。
- 伴随出现的判定项（已在 `allowed_extra` 列明）：
  `AMBIGUOUS_NET_MAPPING`、`MULTI_PIN_NET_COUNT_MISMATCH`、
  `NET_SIZE_DISTRIBUTION_MISMATCH`。

### M3_missing_via —— 缺钻孔（MISSING_VIA）

- 改动文件：`gerber/Drill_PTH_Through.DRL`、`gerber/Drill_PTH_Through_Via.DRL`
- 原始行（两份钻孔文件各一行）：`X3.81Y2.032`
- 改后：删除该行；顶层 / 底层过孔闪片保留不动
  （GTL、GBL 的 `G01X381000Y203200D03*` 仍在），构成
  「同点多层闪片但无钻孔」形态。
- 期望 code：`MISSING_VIA`
- 期望坐标：(3.810, 2.032)
- 实测：`MISSING_VIA` @ (3.810, 2.032)，指纹 `169783f1ba15253c`；
  verdict `not_equivalent`。
- 伴随出现的判定项（已在 `allowed_extra` 列明）：
  `OPEN_CIRCUIT`、`PAD_COUNT_MISMATCH`、`MULTI_PIN_NET_COUNT_MISMATCH`、
  `NET_SIZE_DISTRIBUTION_MISMATCH`。

### M4_missing_pad —— 缺焊盘（MISSING_PAD）

- 改动文件：`gerber/Gerber_TopLayer.GTL`
- 原始行：`G01X127000Y381000D03*`（J1.1 顶层闪片）
- 改后：删除该行；`pad-truth.json` 仍登记 J1.1 (1.270, 3.810)。
- 期望 code：`MISSING_PAD`
- 期望坐标：(1.270, 3.810)
- 实测：`MISSING_PAD` @ (1.270, 3.810)，指纹 `4a4f252db4c47d92`；
  verdict `not_equivalent`。
- 伴随出现的判定项（已在 `allowed_extra` 列明）：
  `PAD_COUNT_MISMATCH`、`MULTI_PIN_NET_COUNT_MISMATCH`、
  `NET_SIZE_DISTRIBUTION_MISMATCH`。

## 复核命令

```
python3 -m kernel.cli --package fixtures/mutants/<M目录> \
  --truth fixtures/blink/out/netlist.net \
  --pad-truth fixtures/blink/pad-truth.json --out <临时目录>
```

回归总入口见 `eval/run_all.py`；用例期望映射见 `eval/cases/*.yaml`。
