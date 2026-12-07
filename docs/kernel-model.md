# kernel 数据模型接口冻结（W1）

> 本文件是 W2–W4（geometry / connectivity / equivalence / findings / package）的
> 编码依据。字段定稿后 **只读不改**；需要增删字段或改语义，必须走 PR 说明理由，
> 不允许在实现里顺手改契约。
>
> 实现位置：`kernel/model.py`。本文件与代码不一致时，以代码 + PR 记录为准，
> 并回补本文件。

## 0. 全局约定

- **单位**：所有几何坐标、尺寸、直径、线宽一律 **毫米（mm）**。解析层在读取
  Gerber / Excellon 时完成 `IN → mm` 换算；上层拿到的已经是 mm，禁止再做单位
  转换，也不允许混入 mil / 0.01 inch。
- **坐标原点**：沿用 Gerber 原生坐标系（左下角为正方向约定，不做镜像/旋转）。
- **依赖**：`kernel/` 只允许标准库；禁止 import `openai` / `anthropic` /
  `requests` / `yaml` / `numpy` 及任何 LLM 客户端。
- **来源追溯**：每个图元带 `source_file`（相对生产包根目录的文件名）与
  `source_line`（1-based 行号），供 finding 的 `evidence.source_files` 与
  坐标复核使用。
- **极性**：`DARK`（铜）/ `CLEAR`（挖孔），常量见 `model.POLARITY_DARK` /
  `POLARITY_CLEAR`。

## 1. 异常类型

| 类型 | 构造 | 用途 | 上层映射 finding |
|---|---|---|---|
| `KernelError` | 基类 | kernel 所有异常的父类 | — |
| `ParseError(message, file=None, line=None)` | 结构无法解析：语法错、坐标缺失、光圈未定义、无起始点等 | 光圈未定义 → `UNRESOLVED_APERTURE`；其余 → `INTERNAL_ERROR` |
| `UnsupportedFeature(feature, file=None, line=None, detail=None)` | 命中当前内核未实现的 EDA 特性，**必须显式抛出，不许静默跳过** | 铺铜/负片/异形光圈几何无法处理 → `POUR_GEOMETRY_UNSUPPORTED`；其余按特性归类 |
| `ParseWarning(kind, message, file=None, line=None)` | 解析期告警：不中断解析，带定位供上层归类 finding | 遗留 `%IPNEG` 等；W3 据此产 `POUR_GEOMETRY_UNSUPPORTED` |

`feature` 为短横线标识（如 `macro-primitive-22`、`slot-drill`、
`coordinate-incremental`、`gerber-parameter-block`、`excellon-command`）。
`detail` 记录宏名 / 刀具号 / 原文片段。

## 2. 数据类型

### 2.1 `Aperture`（D 码光圈）

| 字段 | 类型 | 说明 |
|---|---|---|
| `code` | `int` | 原始 D 码（如 10）。 |
| `kind` | `str` | `C` 圆 / `R` 方 / `O` 腰圆 / `P` 多边形 / `MACRO` 宏。 |
| `params` | `Tuple[float, ...]` | 形状参数，mm：`C`=(直径,)；`R`/`O`=(宽 X, 高 Y)；`P`=(外接圆直径, 顶点数, 旋转角°, …)；`MACRO`=ADD 行实参（可能为空）。 |
| `macro_name` | `Optional[str]` | `kind == MACRO` 时的宏名，否则 `None`。 |
| `macro_body` | `Optional[str]` | 宏定义原文；W1 只留存不展开，几何展开是 W2 geometry 的职责。 |
| `source_line` | `Optional[int]` | 定义行号。 |

派生属性：`diameter -> Optional[float]`，仅 `C` 返回直径，其余 `None`。

### 2.2 `Pad`（D03 flash 焊盘）

| 字段 | 类型 | 说明 |
|---|---|---|
| `x`, `y` | `float` | 中心点，mm。 |
| `aperture` | `Aperture` | 所用光圈引用。 |
| `layer` | `str` | 物理层名（如 `TopLayer`）。 |
| `polarity` | `str` | 默认 `DARK`；`%LPC` 区段为 `CLEAR`。 |
| `designator` | `Optional[str]` | 位号（R1），**解析层留 None，由上层坐标匹配焊盘表后回填**。 |
| `pin` | `Optional[str]` | 引脚号，同上，上层回填。 |
| `source_file` | `Optional[str]` | 来源文件名。 |
| `source_line` | `Optional[int]` | 来源行号。 |

说明：表层贴片焊盘、通孔焊盘、表层过孔闪片在解析层**不区分**，统一记为 `Pad`；
过孔与钻孔的匹配由 W2 完成。

### 2.3 `Track`（直线段 / 圆弧）

| 字段 | 类型 | 说明 |
|---|---|---|
| `start` | `XY` = `Tuple[float, float]` | 起点，mm。 |
| `end` | `XY` | 终点，mm。 |
| `width` | `float` | 线宽，mm，**必须 > 0**。 |
| `layer` | `str` | 物理层名。 |
| `polarity` | `str` | 默认 `DARK`。 |
| `is_arc` | `bool` | 是否圆弧。 |
| `center` | `Optional[XY]` | 圆弧圆心，mm；直线必须为 `None`。 |
| `clockwise` | `Optional[bool]` | 圆弧转向：`True` = G02 顺时针，`False` = G03 逆时针；直线必须为 `None`。 |
| `source_file` / `source_line` | | 追溯信息。 |

**几何表示约定（二选一，W1 采用解析表示）**：
- 直线：`is_arc=False`，`center` / `clockwise` 为 `None`。
- 圆弧：`is_arc=True`，带 `center` 与 `clockwise`。W1 **不把圆弧降级成斜线**，
  也不做点列离散；圆弧离散成折线是 W2 geometry 的职责。
- R 模式（无 I/J）求圆心：取小于 180° 弧，CCW 取弦左侧、CW 取右侧；
  W2 几何层需按 G75 多象限语义复核。

不变量（构造时校验，违例抛 `ValueError`）：`width > 0`；圆弧必须带
`center` + `clockwise`；直线不得带圆弧字段；极性必须合法。

### 2.4 `Via`（钻孔命中 / 上层合成过孔）

| 字段 | 类型 | 说明 |
|---|---|---|
| `x`, `y` | `float` | 孔位，mm。 |
| `diameter` | `float` | 钻孔直径，mm，**必须 > 0**。 |
| `top_layer` | `Optional[str]` | 起始层名，**上层回填**；解析层为 `None`。 |
| `bottom_layer` | `Optional[str]` | 终止层名，**上层回填**；解析层为 `None`。 |
| `source_file` / `source_line` | | 追溯信息。 |

### 2.5 `Region`（G36/G37 区域轮廓）

| 字段 | 类型 | 说明 |
|---|---|---|
| `vertices` | `List[XY]` | 轮廓顶点序列（含首尾闭合点），mm；**至少 3 个顶点**。 |
| `polarity` | `str` | `DARK` 铜皮 / `CLEAR` 挖孔（`%LPC` 区段）。 |
| `source_file` | `Optional[str]` | 来源文件名。 |
| `source_line` | `Optional[int]` | G36 所在行号。 |

不变量：顶点序列首尾闭合（`vertices[0] == vertices[-1]`，解析层在 G37 时补
闭合点）。是否落在铜区内、anti-pad 是否挖开，由 W2 几何层做布尔判定；
W1 不做布尔几何运算。

### 2.6 `Layer`（一张物理层）

| 字段 | 类型 | 说明 |
|---|---|---|
| `name` | `str` | 层名（优先取 Gerber `G04 Layer: ...`，否则文件名主干）。 |
| `polarity` | `str` | 层默认极性（`DARK` / `CLEAR`），图元级极性以各图元字段为准。 |
| `is_negative` | `bool` | 整层负片标记，**来源 X2 头属性 `%TF.FilePolarity,Negative`**；不由遗留 `%IPNEG` 设置。 |
| `file_function` | `Optional[str]` | `%TF.FileFunction,...` 原值（如 `Copper,L1,Top`），未出现为 `None`。 |
| `file_polarity` | `Optional[str]` | `%TF.FilePolarity,...` 原值（`Positive` / `Negative`），未出现为 `None`。 |
| `legacy_ipneg` | `bool` | 命中遗留废弃指令 `%IPNEG*%` 时置 `True`；W3 据此报 `POUR_GEOMETRY_UNSUPPORTED` 并阻塞。 |
| `pads` | `List[Pad]` | flash 焊盘列表。 |
| `tracks` | `List[Track]` | 直线 / 圆弧列表。 |
| `regions` | `List[Region]` | 区域列表。 |
| `warnings` | `List[ParseWarning]` | 本文件解析期告警（含遗留 `%IPNEG`）；`package.py` 汇总到 `Package.warnings`。 |
| `source_file` | `Optional[str]` | 来源文件名。 |

方法：`counts() -> Dict[str, int]`，返回 `pads / tracks / regions` 计数，
供人工核对与日志统计。

### 2.7 `Package`（一次核验输入的全部生产文件）

| 字段 | 类型 | 说明 |
|---|---|---|
| `layers` | `Dict[str, Layer]` | 层名 -> `Layer`。 |
| `drills` | `List[Via]` | 钻孔命中列表。 |
| `unit` | `str` | 原始文件声明单位（`MM` / `IN`）；坐标已统一 mm。 |
| `source_files` | `List[str]` | 参与解析的文件名列表。 |
| `metadata` | `Dict[str, str]` | 文件级自由键值（X2 属性、注释提取信息等）。 |
| `warnings` | `List[ParseWarning]` | 各层告警汇总（遗留指令、降级提示等），带文件名 + 行号。 |

方法：`summary_lines() -> List[str]`，人读统计（每层计数 + 钻孔命中数）。

### 2.8 重建结果（W2/W3 消费，W1 不实现算法）

#### `PadRef`
| 字段 | 类型 | 说明 |
|---|---|---|
| `layer` | `str` | 所属层名。 |
| `x`, `y` | `float` | 焊盘坐标，mm。 |
| `aperture_code` | `Optional[int]` | 光圈 D 码。 |
| `pad_index` | `Optional[int]` | 在所属 `Layer.pads` 列表中的下标，供回填位号 / 引脚与逐焊盘归属判定。 |

#### `NetGroup`
| 字段 | 类型 | 说明 |
|---|---|---|
| `root` | `str` | 分组标识（并查集根，W2 约定）。 |
| `pads` | `List[PadRef]` | 组内焊盘引用。 |

#### `BuildResult`
| 字段 | 类型 | 说明 |
|---|---|---|
| `groups` | `List[NetGroup]` | 重建出的网络分组列表。 |
| `pad_assignment` | `Dict[str, str]` | 键 `f"{layer}:{pad_index}"` -> 所属分组 `root`；无法归属的焊盘键不在字典中（W2 填）。 |
| `stats` | `Dict[str, int]` | 统计自由字典（分组数、焊盘数、过孔数、未归属焊盘数等），键由 W2 约定。 |

## 3. 解析层覆盖与边界（W1 现状）

**已覆盖**
- Gerber：`%FS`（省前导/后导零、绝对坐标）、`%MO MM/IN`、`%ADD`（C/R/O/P）、
  `%AM`（primitive 1 圆 / 2 矢量线 / 4 多边形 / 20 连接矢量线 / 21 圆弧；
  其余 primitive 抛 `UnsupportedFeature`）、`D01/D02/D03`、`G01/G02/G03`、
  `G36/G37`、`%LPD/%LPC`、`G75`、`M02`；X2 头属性
  `%TF.FileFunction` / `%TF.FilePolarity` 解析入层，`%TA/%TO/%TD` 与
  `G04` 注释安全跳过。
- 遗留 `%IPNEG*%`（Gerber 2013 起废弃）：不静默忽略、也不抛异常中断；记一条
  `ParseWarning(kind="legacy-ipneg")` 并置 `Layer.legacy_ipneg=True`，
  `is_negative` 不置位；由 W3 据此报 `POUR_GEOMETRY_UNSUPPORTED` 阻塞。
- Drill：`M48`/`%`/`M30`、`METRIC/INCH` 头、`TxxC` 刀具、`X..Y..` 命中、
  重复坐标保留；`G85` 槽孔等抛 `UnsupportedFeature`。

**未覆盖（命中即显式报错，不猜几何）**
- 增量坐标（`%FS...I`）、未知参数块、未支持宏 primitive、槽孔钻、未知
  Excellon 命令。
- 宏光圈几何展开、多边形焊盘外形、圆弧离散、铺铜孤岛 / 热焊盘 / 网格填充：
  属 W2 及后续，W1 只留存引用。
- 盲埋孔 / 盘中孔、钢网匹配、贴片旋转角：不在 v1 范围。

## 4. 给 W2–W4 的衔接提示

- `connectivity.py` 只吃 `Package`，不直接读文件；`equivalence.py` 只吃
  `BuildResult`（见 `docs/v1-plan.md` §2 接口冻结）。
- 过孔匹配：`Package.drills` 的命中与各层 `Pad`（表层闪片）按位置容差对齐后，
  回填 `Via.top_layer` / `bottom_layer`。
- 无网络焊盘（机械孔 / 测试点 / 安装孔）由上层按 `policy.equivalence.no_net`
  单列，不计入等价性失败。


## 5. 2026-12-07 变更：Slot 与槽孔（T4）

> 本节为接口冻结后的**追加变更记录**；原文 §1–§4 不改。
> 变更理由：294 官方板含 4 条 G85 直线槽孔，v1 之前一律抛
> `UnsupportedFeature("slot-drill")` 并把整板判 `unsupported`、exit 3；本轮把
> **直线长圆孔**纳入可判定子集。弧形槽 / 铣槽仍不支持，见 §5.4。

### 5.1 `Slot`（G85 直线槽孔）

| 字段 | 类型 | 说明 |
|---|---|---|
| `start` | `XY` | 槽轴线起点，mm。 |
| `end` | `XY` | 槽轴线终点，mm。 |
| `diameter` | `float` | 槽宽（刀具直径），mm，**必须 > 0**。 |
| `top_layer` | `Optional[str]` | 起始层名，上层回填；解析层为 `None`。 |
| `bottom_layer` | `Optional[str]` | 终止层名，上层回填；解析层为 `None`。 |
| `source_file` | `Optional[str]` | 来源钻孔文件名。 |
| `source_line` | `Optional[int]` | 来源行号（1-based）。 |

不变量：`diameter > 0`（构造期校验，违例抛 `ValueError`）；坐标一律 mm，
单位换算只发生在解析层，上层不再换算。

### 5.2 `Package.slots`

`Package` 新增 `slots: List[Slot]`，与 `drills` 并列；`summary_lines()` 人读
计数含 `slots`。

### 5.3 连通口径

槽按**长圆孔（胶囊）**参与钻孔连通：落在胶囊内（轴线段 + 两端半圆头，半径
`diameter/2`，吸附余量取 `tolerance.endpoint_snap`）的焊盘 / 走线端点与槽并入
同一并查集。槽为通孔，跨层连接由槽节点并入各层闪片实现，与过孔同口径。
`BuildResult.slots`（实例属性绕过，同 `drill_matches` / `dangling` 等附加字段）
记录每条槽的 `{start, end, diameter, matched_layers}`；`stats.slots` 为槽孔数。

### 5.4 仍不支持的槽形

- **弧形槽**：G85 走向带 G02/G03 圆弧，解析层抛
  `UnsupportedFeature("slot-drill-arc")`，上层映射 `DRILL_FEATURE_UNSUPPORTED`。
- **铣槽 / routed slot**（布线式开槽）不在 v1 子集；未知 Excellon 命令同归
  `DRILL_FEATURE_UNSUPPORTED`。


## 6. 2026-12-07 变更：`--diagnostic` 标定模式（T4）

### 6.1 语义

- `--diagnostic` **不改变 verdict 判定规则与退出码**：命中未支持特性时
  verdict 仍为 `unsupported`、exit 仍 3。它只声明「即使遇未支持特性，也保证
  解析、连通、五项检查、findings 全部跑完（不提前 return）」，并在 stdout
  附加按 code 计数表与未支持特性清单，供标定 / 复核使用。
- 与 `--mode observe|enforce` 的区别：`mode` 只影响 blocker 的退出码；
  `diagnostic` 影响「遇未支持特性是否走完全流程」与附加报告，二者正交、
  可叠加。

### 6.2 manifest 记录口径

- `run-manifest.schema.json` 为 `additionalProperties: false`，本轮不新增顶层
  字段（避免 schema 契约随标定功能一起漂移）；diagnostic 开关写入
  `manifest.notes` 自由文本通道（`diagnostic: true/false`），与非铜层跳过、
  Mode B 降级原因同通道。后续若要机器消费该标记，再独立 commit 升 schema
  补 `diagnostic: boolean` 字段。
- `verdict.json` 不记录 diagnostic：判定结果与标定开关无关。


## 7. 2026-12-07 变更：Mode B 端到端降级（T4）

### 7.1 触发与口径

- 未给 `--pad-truth`（且无 `.eprj3` 工程标识）时自动进 Mode B：
  `input_mode="B"`。
- `net_name_unique_mapping` / `pad_net_assignment` 两项检查标 `unverified`，
  不等同于 pass。
- 产出一条 `AMBIGUOUS_NET_MAPPING` finding 说明缺真值；verdict 不得为
  `equivalent`，固定 `blocked`、exit 3。
- `run-manifest.notes` 记降级原因「Mode B: 缺 pad-truth，逐焊盘归属未验证」；
  stdout 同步打印同一提示。

### 7.2 边界

- Mode B 只降级归属 / 映射核验；计数类检查（pad 总数、网络数、规模分布）
  仍照实跑，其 fail 不改变 blocked 结论。
- 有 netlist 无 pad-truth、与两者皆缺都走 blocked/3；区别仅在 finding 证据。


## 8. 2026-12-07 变更：缺孔对齐纳入槽孔 + NPTH 不计未匹配（T4 标定修复）

### 8.1 缺孔对齐口径

`_detect_missing_via_refs` 的「该处已有孔」判定除圆孔命中外，纳入
`Package.slots`：点到槽轴线段胶囊距离 ≤ `endpoint_snap` 即视为对齐槽体，不再
把槽上多层闪片误报 `MISSING_VIA`。判定阈值未改，仅扩大「已有孔」的几何集合。

### 8.2 NPTH 机械孔

- `Via.plated`（默认 `True`）：`False` 为非电镀孔。drill 解析识别头部注释
  `;TYPE=NON_PLATED` / `NPTH` 文件级标记，命中点置 `plated=False`。
- NPTH 不报 `DRILL_HIT_UNMATCHED`（设计上无铜）；数量与来源文件写入
  `Package.metadata`（`npth_drills` / `npth_files`），CLI 同步进 manifest
  notes，不静默丢。
- 弧形槽 / 铣槽仍不支持，口径同 §5.4。


## 9. 2026-12-07 变更：中性 manifest 包发现（T3 盲测隔离）

- 包根存在 ``manifest.json`` 时，``discover()`` 按 ``files[].role``（兼容
  ``kind``；磁盘名取 ``disk_name``、回退 ``name``）分组铜层 / 钻孔 / 网表 /
  pad-truth；文件名不参与判断。层身份仍以 ``%TF.FileFunction`` 为准。
- 无 manifest 时保持既有 ``Gerber_`` / ``Drill_`` 前缀与文件名回退逻辑，
  行为不变。
- manifest 引用缺失文件抛 :class:`PackageLoadError`（不静默跳过）；未知
  role 记入跳过清单，随 manifest notes 留痕。


## 10. 2026-12-07 变更：manifest 角色容错 + 空解析护栏（T5）

- manifest 路由：``kind=gerber``（或 Gerber 后缀）的文件一律进 gerber
  解析组；``role`` 为 ``other`` / ``paste`` / ``silkscreen`` 等非铜层角色
  不再在路由阶段排除，铜 / 非铜身份由 ``%TF.FileFunction`` 解析期判定。
- 空解析护栏：包内有层文件但解析出 0 铜层或 0 重建焊盘时，
  ``equivalence.check`` 置 ``result.guardrail``，verdict ``blocked``、
  exit 3；``pad_count`` / ``multi_pin_net_count`` /
  ``net_size_distribution`` 标 ``unverified``；产 ``INTERNAL_ERROR``
  blocker finding；CLI notes 记录 ``copper_layers`` / ``rebuilt_pads`` /
  ``gerber_files``。
- 空解析时抑制 0==0 的计数 mismatch finding；rebuilt 侧为空不判 pass。

## 11. 2026-12-07 变更：%AM 多行宏解析 + Gerber 形式钻孔（P0-1 / P0-2）

> 本节为接口冻结后的追加变更；原文 §1–§10 不改。模型字段不变，复用既有
> `Via` / `Package.drills` / `Package.metadata`。

### 11.1 `%AM` 多行宏解析

- 宏定义按 ``%AM...*%`` 块整体扫描（DOTALL），块内按 ``*`` 切 primitive；
  primitive ``0`` 为注释行（自由文本）跳过；1 / 2 / 4 / 20 / 21 校验口径不变，
  其余 primitive 仍抛 :class:`UnsupportedFeature`。
- 宏参数表达式最小求值子集：数字字面量、``$n`` 参数引用、``+ - * /`` 与括号；
  递归下降校验。子集外构造（函数调用、位运算、取模、关系运算、未知 token 等）
  抛 :class:`UnsupportedFeature("macro-expression")`，显式失败，不静默跳过或丢层。
- 含 ``$n`` 的符号表达式在 W1 不求值成数字（实参在 ``%ADD`` 调用处才给出，
  几何展开是 W2 职责）；单行宏行为与 §3 既有口径一致。

### 11.2 Gerber 形式钻孔

- 新增 ``kernel/gerber_drill.py``：``%TF.FileFunction,Plated,...`` /
  ``NonPlated,...`` 的 Gerber 文件解析为钻孔命中。``D03`` flash 坐标 + 圆光圈
  直径成孔；``NonPlated`` 开头 -> :class:`Via.plated=False`，其余 ``plated=True``。
- 仅圆光圈（``C``）参与成孔；宏 / 方 / 腰圆 / 多边形光圈、G85 槽孔、未知参数块
  显式抛 :class:`UnsupportedFeature`。钻孔图里的 ``D01`` 描边（槽孔外轮廓）
  不计为孔，计入 ``GerberDrillResult.skipped_strokes`` 留痕，不中断整份解析。
- 路由：``package.discover`` / ``load_package`` 把这类文件进 drill 组、不进铜层组；
  与 Excellon ``.DRL`` 统一装配进 ``Package.drills``。
- 留痕：``Package.metadata`` 记 ``gerber_drills``（Gerber 钻孔命中数）与
  ``gerber_drill_files``（来源文件清单），与既有 ``npth_drills`` /
  ``npth_files`` 并列；不经过 ``Package.warnings`` 通道（该通道被连通层当作
  未支持特性阻塞，见 §11.3）。

### 11.3 边界与仍不支持项

- Gerber 钻孔图里的长圆孔以 ``D01`` 描边表示时，v1 不把描边转成孔；对应多层
  闪片仍可能报 ``MISSING_VIA``，留待槽孔几何展开（同 §5.3 槽胶囊口径）。
- 弧形槽 / 铣槽口径同 §5.4；增量坐标、未知参数块显式失败，不降级。

## 12. 2026-12-07 变更：pad-truth 覆盖率留痕 + Mode B 无真值计数降级（P3）

### 12.1 pad-truth 覆盖率记录

- 真值模型 :class:`Truth` 新增 ``pad_truth_declared``（pad-truth 文件
  ``padCount`` 声明总数；文件未声明时为 None）与 ``pad_truth_source``
  （来源文件名）。:class:`EquivalenceResult` 记 ``pad_truth_coverage``
  快照：``declared`` / ``actual``（``len(pad_truth)``）/ ``ratio``
  （actual/declared，declared>0 时；否则 None）/ ``source``。
- ``verdict.checks`` 新增 ``pad_truth_coverage`` 一项：
  - 无 pad-truth：``unverified``（``no pad-truth to compare``）；
  - ``ratio >= 0.99``：``pass``；``ratio < 0.99``：``fail``；
  - 文件未声明 ``padCount`` 时 ``declared`` 兜底为 ``actual``，ratio 记 1.0。
- 覆盖率不足（``ratio < 0.99`` 且带 pad-truth）产出
  ``PAD_TRUTH_COVERAGE`` finding：``evidence.counts`` 记
  declared / actual / ratio，``source_files`` 记 pad-truth 来源文件；
  severity 由 policy 映射为 blocker。理由：名义全板、实际样本覆盖率
  极低时，Mode A 逐盘归属结论不可当全板结论。
- ``run-manifest.notes`` 留痕 ``pad_truth_coverage=<actual>/<declared>``。
- 既有五项 checks 语义不变；``pad_net_assignment`` 不因覆盖率不足改判
  fail——覆盖不足是独立事实，不并入归属判定。

### 12.2 Mode B 无真值时计数检查降级

- 当 ``truth.nets`` 与 ``truth.pad_truth`` 皆空（无网表且无 pad-truth）时，
  ``pad_count`` / ``multi_pin_net_count`` / ``net_size_distribution`` 三项
  一律 ``unverified``（detail ``no truth to compare``），且不产出对应的
  ``PAD_COUNT_MISMATCH`` / ``MULTI_PIN_NET_COUNT_MISMATCH`` /
  ``NET_SIZE_DISTRIBUTION_MISMATCH`` finding。
- 口径：没有真值可比 ≠ 板子错；此前按 ``expected 0 / rebuilt N`` 判 fail
  并出 blocker 属误报。有网表（或 pad-truth）时行为不变，能比对就比对。
- 本条目细化 §7.2 第二句：两者皆缺时计数类检查不再「照实跑 fail」，
  降级 unverified；verdict 仍按既有口径 ``blocked`` / exit 3。

### 12.3 契约兼容

- 新增 finding code ``PAD_TRUTH_COVERAGE`` 与 check id
  ``pad_truth_coverage`` 属契约变更，单独成 commit；枚举为追加式，
  旧产物（不含新 code / 新 check id）仍可被旧版读取，既有 code 语义不变。
