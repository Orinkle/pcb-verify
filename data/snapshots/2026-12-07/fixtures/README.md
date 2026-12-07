# fixtures 夹具说明

## 基线来源

`blink/` 为官方 blink 示例导出的合法基线生产包，2026-12-04 从原型目录
`../verify/`（只读）`cp -a` 原样拷入，未修改任何原件：

- `blink/out/gerber/`：嘉立创导出的 Gerber 各层 + 钻孔文件；
- `blink/out/netlist.net`：Protel2 原理图网表（ground truth）；
- `blink/pad-truth.json`：焊盘级真值（客户端给 mil 坐标，按
  1 mil = 0.0254 mm 换算）。

基线实跑：`verdict: equivalent`，五项判定全 PASS，findings 为空。

## 变异体生成方式

`mutants/` 下 4 个变异体由基线 `blink/out/` 整包复制后做**单点最小篡改**得到，
只动一处铜层图元或钻孔，真值不改动；逐个经 kernel CLI 实测命中期望 code。
逐变异体的改前 / 改后行、期望坐标、实测 code 与指纹见 `mutants/README.md`。

| 变异体 | 篡改点 | 期望 code | 实测坐标 (mm) |
|---|---|---|---|
| `M1_open_circuit` | 裁短 CTRL 网络到 R1.1 的垂直走线，留 >0.02 mm 正交间隙 | `OPEN_CIRCUIT` | (1.270, 3.810) / (5.343, 3.810) |
| `M2_short` | 顶层新增水平走线连接 R1.1(CTRL) 与 R1.2(LED_A) | `SHORT_CIRCUIT` | (1.270, 3.810) / (6.849, 3.810) |
| `M3_missing_via` | 删 (3.810, 2.032) 钻孔命中，保留两层过孔闪片 | `MISSING_VIA` | (3.810, 2.032) |
| `M4_missing_pad` | 删 J1.1 顶层焊盘闪片，真值仍登记 | `MISSING_PAD` | (1.270, 3.810) |

用例矩阵：`eval/cases/*.yaml`；一条命令回归：`python3 eval/run_all.py`。
