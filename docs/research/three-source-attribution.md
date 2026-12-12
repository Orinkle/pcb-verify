# 三源对齐归因与口径纠正（B2-04，Wave 2）

> 调研日期：2026-12-12（Asia/Shanghai）
> 仓库：`/home/user/WorkBuddy/JLC/pcb-verify`，分支 `main`，HEAD `4794ef5`
> 配套代码：`tools/jlc/three_source.py`；门禁测试：`tools/jlc/tests/test_three_source.py`
> 数据副本（只读）：`fixtures/real/kicad/out/`（K 组）、`fixtures/official/rev3-4layer-out/`（J 组）

## 0. 结论

K 组不是嘉立创原生，出自 fixtures/real/kicad/out/，是 KiCad 转换器产物。

嘉立创原生生产包只有 J 组（`fixtures/official/rev3-4layer-out/`）。K 组的
`166/141/28/125` 全部出自 KiCad 转换器产物，不能当作嘉立创原生包的对齐预期；
两组数字禁止混标。

## 1. 两组来源定性（不混标）

| 组 | 路径 | 来源定性 | 四数 |
|---|---|---|---|
| K 组 | `fixtures/real/kicad/out/` | KiCad 转换器产物，非嘉立创原生 | `fp_pins=166 / pad_truth=141 / with_net=28 / unique_coord_layer=125` |
| J 组 | `fixtures/official/rev3-4layer-out/` | 嘉立创原生生产包 | `fp_rows=727 / unique=717 / padCount=719 / pad_array=8` |

三源 = 飞针表（`FlyingProbeTesting.json`）、焊盘真值（`pad-truth.json`）、
PNP / 网表（`pnp.csv`、`pcb_netlist.txt`、`netlist.net`）。

## 2. 复算口径（与测试断言逐字一致）

### 2.1 K 组（KiCad 转换器产物）

```python
import json
fp = json.load(open("fixtures/real/kicad/out/gerber/FlyingProbeTesting.json"))
pt = json.load(open("fixtures/real/kicad/out/pad-truth.json"))["pads"]

fp_pins = len(fp["pins"]["rows"])            # 166
pad_truth = len(pt)                          # 141
with_net = len([p for p in pt if p.get("net")])          # 28
unique_coord_layer = len({(p["x"], p["y"], p.get("layer")) for p in pt})  # 125
```

实测：`fp_pins=166`、`pad_truth=141`、`with_net=28`、`unique_coord_layer=125`。

层粒度：PT 层号分布 `{1: 113, 2: 3, 12: 25}`（内层 25 条）；FP 侧面分布
`{T: 163, B: 3}`。FP 只有 T/B，内层记录被折成重复行。

网名体系：FP 自动名 3 个 ∩ PT 实名 15 个 = **3** 个：`+3.3V`、`GND`、
`Net-(U2--)`。

### 2.2 J 组（嘉立创原生）

```python
import json
fp = json.load(open("fixtures/official/rev3-4layer-out/gerber/FlyingProbeTesting.json"))
pt = json.load(open("fixtures/official/rev3-4layer-out/pad-truth.json"))

fp_rows = len(fp["pins"]["rows"])                       # 727
unique = len({r[1] for r in fp["pins"]["rows"]})       # 717
padCount = pt["padCount"]                               # 719（声明值）
pad_array = len(pt["pads"])                              # 8
```

实测：`fp_rows=727`、`unique=717`、`padCount=719`、`pad_array=8`。

- PNP 引脚合计 `719`（295 行）；PNP 元件 `295`，FP 元件 `294`。
- `719 − 717 = 2`，归因 **J1 合并焊盘**：PNP 16 脚 → FP/pcb 14 条目；
  不是定位孔，不是过孔，不是 PNP 产物。
- `295 − 294 = 1`，归因 **U6**：嘉立创二维码 5x5 工艺标记件，本体 0 引脚、
  无可接触焊盘。
- 空网脚 `24` 个：pcb 717 脚中 693 有网、24 空网；24 脚在 `netlist.net`
  网络块中全部缺席，状态 `unknown`，不入成员对称差域。

### 2.3 `pad-truth.json` 的 8 条焊盘（禁止另作解释）

`pad_array=8` 是 `pad-truth.json` 的 `pads` 数组条数（USB-C，`layer=1`，
单位 mil，`y=-1693.5` 为负）：

`A1B12`、`A4B9`、`B8`、`A5`、`B7`、`A6`、`A7`、`B6`。

覆盖率 `PAD_TRUTH_COVERAGE = 8/719 = 0.011127`（即 registry E03 的
`PAD_TRUTH_COVERAGE` blocker）。**8 不得解释成过孔数、定位孔数、层数或
PNP 产物。**

## 3. 原因码与归因分布

原因码固定 7 个，**书写顺序即优先级**；每格只许一个码。两码都能闭合且
优先级定不出先后 → 记 `AMBIGUOUS`，按 `UNATTRIBUTED` 同等处理。

| 优先级 | 原因码 | 主体 | 计量 | 说明 |
|---|---|---|---|---|
| 1 | `DUP_NAME_SITE` | `J1_13`、`J1_14` | 6 | 同名双物理站点，各 4 行 2 站点，去重后多出 6 行 |
| 2 | `DUP_ROW_COORD` | `J2_1`、`J2_2`、`J2_3`、`J2_4` | 4 | 同坐标整行重复，各 2 行 1 站点，去重后多出 4 行 |
| 3 | `PNP_VS_FOOTPRINT_J1` | `J1` | 2 | `719−717=2`，J1 合并焊盘（PNP 16 → FP/pcb 14） |
| 4 | `NON_ELEC_MARK` | `U6` | 1 | 二维码 0 引脚非电气标记件（`295−294=1`） |
| 5 | `UNUSED_PIN` | `J1`、`U1`、`U4`、`U5` 下 24 脚 | 24 | 空网脚，netlist.net 网络块全部缺席 |
| 6 | `LAYER_GRANULARITY` | PT 层号 / FP 侧面 | 141 | K 组层粒度不齐：PT `1/2/12` vs FP `T/B` |
| 7 | `NET_NAME_SYSTEM` | `+3.3V`、`GND`、`Net-(U2--)` | 3 | K 组自动名 vs 实名，交集 3 |

J 组 FP 行数差 `727 − 717 = 10` = 双站点 6 + 同坐标重复 4，残差闭合为 0。

## 4. 三套分母守卫（不许混用）

| 口径 | 分母 | 取值 | 禁止当分母 |
|---|---|---|---|
| `PAD_TRUTH_COVERAGE` | `padCount` | `719` | 元件数 295/294、网名数 74、锚点 717 |
| 成员对称差 | `|A ∪ B|` | `693` | 引脚总数 717、元件数 295/294、网络块数 74 |

元件数 `295/294`、网名数 `74` 都不得当分母。分母越界由
`three_source.guard_denominator` 硬守卫抛 `AttributionError`。

## 5. 阻断规则

归因失败必须阻断，禁止沉默略过，禁止归到取值域外的码：

- 残差 ≠ 0；
- 成员对称差成员落不到任何原因码；
- 两码并列无法定序（`AMBIGUOUS`）。

任一触发 → 状态 `UNATTRIBUTED`（或 `AMBIGUOUS`），进程 **exit ≠ 0**，
stderr 输出 `UNATTRIBUTED`。`AMBIGUOUS` 与 `UNATTRIBUTED` 同等处理。

## 6. 可复跑命令

仓库根目录下：

```bash
# 本包门禁（八数真断言 + 原因码分布 + 阻断实证）
python3 -m unittest tools.jlc.tests.test_three_source -v

# 归因报告（完全归因 exit 0；阻断态 exit 1）
python3 -m tools.jlc.three_source
```

```python
# 独立复算两组八数（PYTHONPATH=$PWD）
from tools.jlc import three_source as ts

k = ts.load_kicad()
j = ts.load_official()
assert (k["fp_pins"], k["pad_truth"], k["with_net"],
        k["unique_coord_layer"]) == (166, 141, 28, 125)
assert (j["fp_rows"], j["unique"], j["padCount"],
        j["pad_array"]) == (727, 717, 719, 8)

report = ts.build_report()
assert report["status"] == "ATTRIBUTED"
assert report["pad_truth_coverage"]["ratio_text"] == "0.011127"
assert k["net_name_intersection_count"] == 3
```

## 7. 边界与禁解释口径

- K 组 `166/141/28/125` 是 KiCad 转换器产物，不是嘉立创原生；嘉立创原生
  只有 J 组 `727/717/719/8`。
- `8` = `pad-truth.json` 的 `pads` 数组条数；不是过孔数、定位孔数、层数或
  PNP 产物。
- `719` 是 PNP 物理引脚合计；`719−717=2` 归 J1 合并焊盘，不是定位孔。
- 24 空网脚状态 `unknown`，不判 `mismatch`，不入成员对称差域。
- 本包纯标准库；未 commit、未 push、未装第三方依赖；未改既有 `schemas`、
  `kernel`、`cli`、`eval`、`scripts`、`cases`、`fixtures` 原件。
