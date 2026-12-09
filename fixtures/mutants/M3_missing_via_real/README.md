# M3_missing_via_real —— 真实导出包上的 M3 缺钻孔变异体

## 一句话
在 git 跟踪的真实导出包 `runs/2026-12-09/D03-cli/blink` 上移植 M3「缺钻孔」变异：
删除 (3.810, 2.032) mm 处的钻孔命中，保留双面过孔闪片。实测两条入口均命中
`MISSING_VIA` @ (3.810, 2.032)，verdict `not_equivalent`，pipeline `defect`。

## 目录
- `gerber/`：改后铜层图与钻孔；`gerber.zip` 按改后目录重打包，二者字节一致。
- `netlist.net` / `pad-truth.json` / `bom.csv` / `pnp.csv` / `alignment-report.json`：
  随包原样复制，未重新生成。
- `notes.md`：已核实事实与口径。
- `verify.sh`：两个入口的复现命令；输出与 verdict/findings 快照落 `evidence/`。
- `evidence/`：最近一次复跑的命令转录与产物快照。

## 复现

```
bash fixtures/mutants/M3_missing_via_real/verify.sh
```

脚本内命令（仓库相对路径）：

```
python3 -m cli.pcb_verify run --package fixtures/mutants/M3_missing_via_real \
  --truth fixtures/blink/out/netlist.net --pad-truth fixtures/blink/pad-truth.json \
  --out out/p0-real-M3

python3 -m kernel.cli --package fixtures/mutants/M3_missing_via_real \
  --truth fixtures/blink/out/netlist.net --pad-truth fixtures/blink/pad-truth.json \
  --eprj3 fixtures/blink/blink.eprj3 --out out/p0-real-M3-kernel
```

## 边界
- 核验真值复用 `fixtures/blink/`，不随包改动。
- `alignment-report.json` 为导出阶段静态报告，L0 内核不解析。
- 本包不参与 case 矩阵维护；case 映射由合并后统一登记。
