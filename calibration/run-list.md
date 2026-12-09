# 跑板清单（D03-calib）

## 1. 通用说明

- 输出根目录：`runs/2026-12-09/D03-calib/<board_id>/`。
- 引擎入口：仓库根目录下执行 `python3 -m design_review`。
- 参数：`--package <生产包目录> --profile <profile JSON> --truth <网表> --placement <坐标文件> --out <输出目录>`。
- profile 默认 `profiles/jlc-2026-11.json`；需对照另一板厂时可换 `profiles/pcbway-2026-11.json`。
- 引擎只读消费生产包，不回写包目录。

### 已知引擎限制（本轮不改代码）

- 无 `--bom` 参数，`has_bom` 当前恒为 False（`design_review/engine.py` 上下文装配）；依赖 BOM 的规则（PWR-01/02/03、PROT-01、THM-01、TEST-01）在 BOM 输入接入前会按缺数据记 unknown。
- placement 自动发现 `FlyingProbeTesting.json`；X3 pnp `.gbr`（Ucamco 样本）尚未解析为 placement。
- `runs/2026-12-09/D03-baseline/` 是既有基线冒烟产物，**不是**本批校准跑板结果，不作为真值引用。

## 2. 逐板参数

### 2.1 blink（good-synthetic）

- package：`fixtures/blink/out`
- truth：`fixtures/blink/out/netlist.net`
- placement：`fixtures/blink/out/gerber/FlyingProbeTesting.json`
- bom：无文件（且引擎 BOM 输入未接）
- profile：`profiles/jlc-2026-11.json`
- 缺失：BOM；无独立 pnp 坐标文件
- out：`runs/2026-12-09/D03-calib/blink/`

```
python3 -m design_review \
  --package fixtures/blink/out \
  --truth fixtures/blink/out/netlist.net \
  --placement fixtures/blink/out/gerber/FlyingProbeTesting.json \
  --profile profiles/jlc-2026-11.json \
  --out runs/2026-12-09/D03-calib/blink/
```

### 2.2 M1_open_circuit（bad-mutant）

- package：`fixtures/mutants/M1_open_circuit`
- truth：`fixtures/mutants/M1_open_circuit/netlist.net`
- placement：`fixtures/mutants/M1_open_circuit/gerber/FlyingProbeTesting.json`
- bom：无文件（且引擎 BOM 输入未接）
- profile：`profiles/jlc-2026-11.json`
- 缺失：BOM
- out：`runs/2026-12-09/D03-calib/M1_open_circuit/`

```
python3 -m design_review \
  --package fixtures/mutants/M1_open_circuit \
  --truth fixtures/mutants/M1_open_circuit/netlist.net \
  --placement fixtures/mutants/M1_open_circuit/gerber/FlyingProbeTesting.json \
  --profile profiles/jlc-2026-11.json \
  --out runs/2026-12-09/D03-calib/M1_open_circuit/
```

### 2.3 M2_short（bad-mutant）

- package：`fixtures/mutants/M2_short`
- truth：`fixtures/mutants/M2_short/netlist.net`
- placement：`fixtures/mutants/M2_short/gerber/FlyingProbeTesting.json`
- bom：无文件（且引擎 BOM 输入未接）
- profile：`profiles/jlc-2026-11.json`
- 缺失：BOM
- out：`runs/2026-12-09/D03-calib/M2_short/`

```
python3 -m design_review \
  --package fixtures/mutants/M2_short \
  --truth fixtures/mutants/M2_short/netlist.net \
  --placement fixtures/mutants/M2_short/gerber/FlyingProbeTesting.json \
  --profile profiles/jlc-2026-11.json \
  --out runs/2026-12-09/D03-calib/M2_short/
```

### 2.4 M3_missing_via（bad-mutant）

- package：`fixtures/mutants/M3_missing_via`
- truth：`fixtures/mutants/M3_missing_via/netlist.net`
- placement：`fixtures/mutants/M3_missing_via/gerber/FlyingProbeTesting.json`
- bom：无文件（且引擎 BOM 输入未接）
- profile：`profiles/jlc-2026-11.json`
- 缺失：BOM
- out：`runs/2026-12-09/D03-calib/M3_missing_via/`

```
python3 -m design_review \
  --package fixtures/mutants/M3_missing_via \
  --truth fixtures/mutants/M3_missing_via/netlist.net \
  --placement fixtures/mutants/M3_missing_via/gerber/FlyingProbeTesting.json \
  --profile profiles/jlc-2026-11.json \
  --out runs/2026-12-09/D03-calib/M3_missing_via/
```

### 2.5 M4_missing_pad（bad-mutant）

- package：`fixtures/mutants/M4_missing_pad`
- truth：`fixtures/mutants/M4_missing_pad/netlist.net`
- placement：`fixtures/mutants/M4_missing_pad/gerber/FlyingProbeTesting.json`
- bom：无文件（且引擎 BOM 输入未接）
- profile：`profiles/jlc-2026-11.json`
- 缺失：BOM
- out：`runs/2026-12-09/D03-calib/M4_missing_pad/`

```
python3 -m design_review \
  --package fixtures/mutants/M4_missing_pad \
  --truth fixtures/mutants/M4_missing_pad/netlist.net \
  --placement fixtures/mutants/M4_missing_pad/gerber/FlyingProbeTesting.json \
  --profile profiles/jlc-2026-11.json \
  --out runs/2026-12-09/D03-calib/M4_missing_pad/
```

### 2.6 official-294-rev3-4layer（real-unknown）

- package：`/home/user/WorkBuddy/JLC/official/rev3-4layer-out`
- truth：`/home/user/WorkBuddy/JLC/official/rev3-4layer-out/netlist.net`
- placement：`/home/user/WorkBuddy/JLC/official/rev3-4layer-out/pnp.csv`
- bom：`/home/user/WorkBuddy/JLC/official/rev3-4layer-out/bom.csv`（文件存在；引擎 `has_bom` 未接，运行时依赖 BOM 的规则仍按缺 bom 记 unknown）
- profile：`profiles/jlc-2026-11.json`
- 缺失：引擎侧 BOM 输入未接；无独立 stackup 文件
- out：`runs/2026-12-09/D03-calib/official-294-rev3-4layer/`

```
python3 -m design_review \
  --package /home/user/WorkBuddy/JLC/official/rev3-4layer-out \
  --truth /home/user/WorkBuddy/JLC/official/rev3-4layer-out/netlist.net \
  --placement /home/user/WorkBuddy/JLC/official/rev3-4layer-out/pnp.csv \
  --profile profiles/jlc-2026-11.json \
  --out runs/2026-12-09/D03-calib/official-294-rev3-4layer/
```

### 2.7 ucamco-coldfire（real-unknown）

- package：`/home/user/WorkBuddy/JLC/datasets/ucamco-coldfire/extracted`
- truth：缺失（无网表）
- placement：缺失（坐标在 X3 pnp `.gbr`，引擎未接）
- bom：缺失
- profile：`profiles/jlc-2026-11.json`
- 备注：只能跑不依赖网表 / BOM / 坐标的几何规则；PWR / CLK / PROT / THM / TEST 多数规则会记 unknown。
- out：`runs/2026-12-09/D03-calib/ucamco-coldfire/`

```
python3 -m design_review \
  --package /home/user/WorkBuddy/JLC/datasets/ucamco-coldfire/extracted \
  --profile profiles/jlc-2026-11.json \
  --out runs/2026-12-09/D03-calib/ucamco-coldfire/
```

### 2.8 ucamco-liion（real-unknown）

- package：`/home/user/WorkBuddy/JLC/datasets/ucamco-liion/extracted`
- truth：缺失（无网表）
- placement：缺失（坐标在 X3 pnp `.gbr`，引擎未接）
- bom：缺失
- profile：`profiles/jlc-2026-11.json`
- 备注：同 2.7，仅几何规则可跑。
- out：`runs/2026-12-09/D03-calib/ucamco-liion/`

```
python3 -m design_review \
  --package /home/user/WorkBuddy/JLC/datasets/ucamco-liion/extracted \
  --profile profiles/jlc-2026-11.json \
  --out runs/2026-12-09/D03-calib/ucamco-liion/
```

### 2.9 ucamco-stickhub（real-unknown）

- package：`/home/user/WorkBuddy/JLC/datasets/ucamco-stickhub/extracted`
- truth：缺失（无网表）
- placement：缺失（坐标在 X3 pnp `.gbr`，引擎未接）
- bom：缺失
- profile：`profiles/jlc-2026-11.json`
- 备注：同 2.7，仅几何规则可跑。
- out：`runs/2026-12-09/D03-calib/ucamco-stickhub/`

```
python3 -m design_review \
  --package /home/user/WorkBuddy/JLC/datasets/ucamco-stickhub/extracted \
  --profile profiles/jlc-2026-11.json \
  --out runs/2026-12-09/D03-calib/ucamco-stickhub/
```

## 3. 跑板记录要求

- 每板产物落到对应 `runs/2026-12-09/D03-calib/<board_id>/`；不回写生产包目录。
- 跑完只登记 findings / blocker / unknown / coverage 台账；**在双人标注完成前不计算 precision / recall / false blocker rate**。
- 缺数据规则的 unknown 与缺失项按 `rules.json` `unknown_policy` 留痕，不得默认 pass。
