# eprj3 摄取库口径（2026-12-09）

> 实现：`tools/jlc/eprj3.py`；自测：`tests/test_jlc_eprj3.py`。纯标准库，
> 全程只读（不写、不改工程目录）。上游结构见 `jlc-cli.md` §3。

## 1. 支持的两种形态

`load(path)` 自动识别：

- **(a) 索引 JSON 文件**：路径指向 `<name>.eprj3` 索引文件，`pcb/`、`sch/`
  子目录位于索引文件旁（`fixtures/blink/blink.eprj3` 即此形态）。
- **(b) 文件夹化目录**：路径指向 `<name>.eprj3/` 目录，内含索引 JSON 与
  `pcb/`、`sch/` 子目录。

路径不存在、目录内找不到索引文件、索引不是合法 JSON 对象时抛
`Eprj3Error`；消息带路径 + 缺什么 + 支持哪种形态。

## 2. 文档行格式

`.epcb2` / `.esch2` 每行一条：`<header-json>||<body-json>|`。`header.type`
决定语义；`DOCHEAD` 行把文件切成嵌入文档段，`head.docType` 区分
`PCB` / `FOOTPRINT` / `SYMBOL` / `DEVICE`。只有 `PCB` 段贡献
`COMPONENT` / `ATTR` / `PAD_NET` / `NET`；`FOOTPRINT` 段只提供焊盘坐标库。

## 3. 字段映射

| 输出 | 来源 | 备注 |
|---|---|---|
| `pads[].x_mm / y_mm` | 元件放置坐标 + footprint `PAD.centerX/Y`，按 `angle` 旋转后 mil→mm（×0.0254） | 任一项缺失填 `None` 并记 warning |
| `pads[].net` | `PAD_NET.body.padNet` | 空串 → `None` |
| `pads[].layer` | footprint `PAD.layerId`（字符串化） | 缺失 → `None` |
| `pads[].refdes / num / pad_id` | `ATTR` Designator / `PAD_NET.id[2] / id[3]` | 辅助定位，缺失 → `None` |
| `nets[].name` | `NET.id[1]`（`["NET", name]`） | 空名网络不进 `nets` |
| `nets[].pad_count` | 命中该网络的 `PAD_NET` 条数 | 未被引用的网络计 0 |
| `components[].refdes` | `ATTR` key=`Designator`，parentId=元件 uuid | 缺失 → `None` |
| `components[].value` | 元件 `attrs.DeviceName` JSON 串的 `name` | 缺失/解析失败 → `None` |
| `components[].x_mm / y_mm` | 元件 `body.x / body.y`，mil→mm | 缺失 → `None` |
| `counts.sheets` | 索引 `profile.sheets` 条数 | 缺 profile/sheets 记 warning，计 0 |

## 4. fixture 实测（`fixtures/blink/blink.eprj3`）

| count | 值 |
|---|---|
| pads | 6 |
| nets | 3（CTRL、GND、LED_A，各 2 焊盘） |
| components | 3（J1、R1、D1） |
| sheets | 1 |

焊盘坐标与 `pad-truth.json`（mil）换算一致：J1-1 = (50, 150) mil
= (1.27, 3.81) mm / CTRL；R1-2 相对 (29.66, 0) → 6.849364 mm / LED_A。

## 5. 已知缺口（本层不解析）

- **钻孔 / 槽孔**：`PAD.hole`、槽形焊盘、`%AM` 类孔径/槽口定义不在本层；
  钻削核验走 Gerber/钻孔文件路径（kernel 侧）。
- 铜箔 `POLY`、走线 `LINE`、`VIA`、丝印、设计规则、层叠表未抽取。
- 元件 `value` 取器件/封装名，**不是**原理图 `PARTTYPE`（R1：封装 R0603，
  网表 PARTTYPE 为 RES）；BOM 级取值需回原理图侧核对。
- 多板 / 拼板（`panel/*.epan2`）未单独建模；原理图页（`.esch2`）内容未解析，
  `sheets` 仅按索引计数；索引登记但落盘缺失的条目只记 warning。
- 坐标单位按 EDA 专业版 mil 口径固定换算；遇 mm 原生坐标需复核换算。

## 6. 给 S3 的消费说明

```python
from tools.jlc.eprj3 import load, Eprj3Error
doc = load(project_path)   # 索引级失败抛 Eprj3Error，消息含路径与支持形态
doc["counts"]             # {"pads", "nets", "components", "sheets"}
doc["pads"]               # x_mm/y_mm 可能为 None，使用前判空
doc["nets"]               # name + pad_count
doc["components"]         # refdes/value/x_mm/y_mm，字段可能为 None
doc["warnings"]           # 缺件/未解析线索，非致命，不要静默丢弃
```

下游不得把 `None` 当 0 或空串参与几何计算；`warnings` 应随结果留痕。
`load` 为纯只读，可在核验流程里重复调用。
