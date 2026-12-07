"""kernel/model.py —— W1 冻结的共享数据模型（唯一类型来源）。

单位约定（铁律，上层模块不得违反）：
- 所有几何坐标、尺寸一律 **毫米（mm）**，坐标原点沿用 Gerber 原生坐标系。
- 解析层在读取文件时完成单位换算（Excellon/Gerber 的 IN -> mm），
  上层（geometry / connectivity / equivalence）拿到的已经是 mm，
  不允许再做单位转换，也不允许混入 mil / 0.01 inch。
- 本模块及整个 ``kernel/`` 只允许标准库；禁止 import openai / anthropic /
  requests / yaml / numpy 等任何第三方或 LLM 客户端。

变更纪律：字段定稿后 **只读不改**；W2–W4 直接按本文件与
``docs/kernel-model.md`` 编码。需要增删字段必须走 PR 说明理由，
不允许在实现里顺手改契约。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

POLARITY_DARK = "DARK"
POLARITY_CLEAR = "CLEAR"
POLARITIES = (POLARITY_DARK, POLARITY_CLEAR)

# 光圈形状：C 圆 / R 方 / O 腰圆 / P 多边形 / MACRO 宏光圈（几何展开留 W2）
APERTURE_CIRCLE = "C"
APERTURE_RECT = "R"
APERTURE_OBROUND = "O"
APERTURE_POLYGON = "P"
APERTURE_MACRO = "MACRO"

# 1 inch = 25.4 mm（单位换算只允许出现在解析层）
INCH_TO_MM = 25.4

XY = Tuple[float, float]


# ---------------------------------------------------------------------------
# 异常类型
# ---------------------------------------------------------------------------


class KernelError(Exception):
    """kernel 所有异常的基类。"""


class ParseError(KernelError):
    """文件结构无法解析：语法错误、坐标缺失、光圈未定义、坐标模式不支持等。

    参数：
        message: 人类可读的错误描述。
        file:    来源生产文件名（相对生产包根目录），可空。
        line:    来源行号（1-based），可空。

    上层据此映射 finding：
    - 光圈未定义            -> ``UNRESOLVED_APERTURE``
    - 其余结构解析失败      -> ``INTERNAL_ERROR``
    """

    def __init__(self, message: str, file: Optional[str] = None,
                 line: Optional[int] = None) -> None:
        self.message = message
        self.file = file
        self.line = line
        super().__init__(self._format())

    def _format(self) -> str:
        loc = ""
        if self.file is not None:
            loc = f"[{self.file}"
            if self.line is not None:
                loc += f":{self.line}"
            loc += "] "
        return f"{loc}{self.message}"


class UnsupportedFeature(KernelError):
    """命中当前内核未实现的 EDA 特性。

    解析层必须 **显式抛出**，不允许静默跳过或降级。

    参数：
        feature: 特性标识（短横线串，如 ``macro-primitive-22`` / ``slot-drill``）。
        file:    来源生产文件名，可空。
        line:    来源行号（1-based），可空。
        detail:  补充细节（宏名、刀具号、原文片段等），可空。

    上层据此映射 finding：
    - 铺铜 / 负片 / 异形光圈几何无法处理 -> ``POUR_GEOMETRY_UNSUPPORTED``
    - 其余未支持解析特性                  -> 对应 blocker finding
    """

    def __init__(self, feature: str, file: Optional[str] = None,
                 line: Optional[int] = None, detail: Optional[str] = None) -> None:
        self.feature = feature
        self.file = file
        self.line = line
        self.detail = detail
        super().__init__(self._format())

    def _format(self) -> str:
        loc = ""
        if self.file is not None:
            loc = f"[{self.file}"
            if self.line is not None:
                loc += f":{self.line}"
            loc += "] "
        msg = f"unsupported feature: {self.feature}"
        if self.detail:
            msg += f" ({self.detail})"
        return f"{loc}{msg}"


@dataclass
class ParseWarning:
    """解析期告警：不中断解析，带文件名 + 行号定位，供上层归类 finding。

    字段：
        kind:    告警标识（如 ``legacy-ipneg``）。
        message: 人类可读说明。
        file:    来源生产文件名，可空。
        line:    来源行号（1-based），可空。
    """

    kind: str
    message: str
    file: Optional[str] = None
    line: Optional[int] = None


# ---------------------------------------------------------------------------
# 几何元素
# ---------------------------------------------------------------------------


@dataclass
class Aperture:
    """D 码光圈定义。

    字段：
        code:        原始 D 码（整数，如 10）。
        kind:        ``C`` / ``R`` / ``O`` / ``P`` / ``MACRO``。
        params:      形状参数，单位 mm：
                       C: (直径,)
                       R: (宽 X, 高 Y)
                       O: (宽 X, 高 Y)
                       P: (外接圆直径, 顶点数, 旋转角 deg, ...)
                       MACRO: ADD 行传入的实参列表（可能为空）。
        macro_name:  kind == MACRO 时的宏名（如 ``RoundRect``），否则 None。
        macro_body:  宏定义原文（``%AM...%`` 去掉首尾 ``%AM`` 与结尾 ``%``），
                     W1 只留存不展开；几何展开是 W2 geometry 的职责。
        source_line: 定义所在行号（1-based），可空。
    """

    code: int
    kind: str
    params: Tuple[float, ...] = field(default_factory=tuple)
    macro_name: Optional[str] = None
    macro_body: Optional[str] = None
    source_line: Optional[int] = None

    @property
    def diameter(self) -> Optional[float]:
        """C 光圈直径（mm）；其他形状返回 None。"""
        if self.kind == APERTURE_CIRCLE and self.params:
            return self.params[0]
        return None


@dataclass
class Pad:
    """D03 flash 命中的焊盘（含表层贴片焊盘、通孔焊盘、表层过孔闪片）。

    过孔与钻孔的匹配由上层（W2）完成：本层不区分「焊盘 / 过孔闪片」，
    只记录 flash 位置与所用光圈。

    字段：
        x, y:        中心点坐标，mm。
        aperture:    所用光圈（引用解析层建立的 :class:`Aperture`）。
        layer:       物理层名（如 TopLayer / BottomLayer）。
        polarity:    ``DARK`` / ``CLEAR``（``%LPC`` 挖孔闪片为 CLEAR）。
        designator:  位号（如 R1），由上层坐标匹配焊盘表后回填；解析层留 None。
        pin:         引脚号（如 1），同上，上层回填。
        source_file: 来源生产文件名。
        source_line: 来源行号（1-based）。
    """

    x: float
    y: float
    aperture: Aperture
    layer: str
    polarity: str = POLARITY_DARK
    designator: Optional[str] = None
    pin: Optional[str] = None
    source_file: Optional[str] = None
    source_line: Optional[int] = None

    def __post_init__(self) -> None:
        if self.polarity not in POLARITIES:
            raise ValueError(f"invalid polarity: {self.polarity!r}")


@dataclass
class Track:
    """走线：直线段或圆弧。

    几何表示二选一（W1 采用解析表示，不做点列离散）：
    - 直线（``is_arc == False``）：``start`` -> ``end``，``center`` /
      ``clockwise`` 必须为 None。
    - 圆弧（``is_arc == True``）：``start`` -> ``end``，``center`` 为圆心，
      ``clockwise`` 为转向（True = G02 顺时针，False = G03 逆时针）。
      圆弧在 W1 **不允许被降级成斜线**；离散成折线是 W2 geometry 的职责。

    字段：
        start, end:  端点坐标，mm。
        width:       线宽，mm，必须 > 0。
        layer:       物理层名。
        polarity:    ``DARK`` / ``CLEAR``。
        is_arc:      是否圆弧。
        center:      圆弧圆心，mm；直线为 None。
        clockwise:   圆弧转向；直线为 None。
        source_file: 来源生产文件名。
        source_line: 来源行号（1-based）。
    """

    start: XY
    end: XY
    width: float
    layer: str
    polarity: str = POLARITY_DARK
    is_arc: bool = False
    center: Optional[XY] = None
    clockwise: Optional[bool] = None
    source_file: Optional[str] = None
    source_line: Optional[int] = None

    def __post_init__(self) -> None:
        if self.width <= 0:
            raise ValueError(f"track width must be > 0 mm, got {self.width}")
        if self.polarity not in POLARITIES:
            raise ValueError(f"invalid polarity: {self.polarity!r}")
        if self.is_arc:
            if self.center is None or self.clockwise is None:
                raise ValueError("arc track requires center and clockwise")
        else:
            if self.center is not None or self.clockwise is not None:
                raise ValueError("line track must not carry arc fields")


@dataclass
class Via:
    """钻孔命中（通孔）或上层合成的跨层过孔。

    解析层（drill.py）从 Excellon 命中点生成：``top_layer`` /
    ``bottom_layer`` 留 None，由 W2 按铜层闪片与钻孔位置匹配后回填。

    字段：
        x, y:         孔位坐标，mm。
        diameter:     钻孔直径，mm，必须 > 0。
        top_layer:    起始层名，上层回填；解析层为 None。
        bottom_layer:  终止层名，上层回填；解析层为 None。
        source_file:  来源钻孔文件名。
        source_line:  来源行号（1-based）。
    """

    x: float
    y: float
    diameter: float
    top_layer: Optional[str] = None
    bottom_layer: Optional[str] = None
    source_file: Optional[str] = None
    source_line: Optional[int] = None
    plated: bool = True

    def __post_init__(self) -> None:
        if self.diameter <= 0:
            raise ValueError(f"via diameter must be > 0 mm, got {self.diameter}")


@dataclass
class Slot:
    """G85 直线槽孔（长圆孔 / 胶囊形通孔）。

    解析层从 Excellon ``X..Y..G85X..Y..`` 两端点 + 当前刀具直径生成；
    弧形槽（G85 带 G02/G03）不在 v1 子集内，解析层仍抛
    :class:`UnsupportedFeature`，不构造本对象。

    字段：
        start, end:   槽轴线两端点，mm。
        diameter:     槽宽（刀具直径），mm，必须 > 0。
        top_layer:    起始层名，上层回填；解析层为 None。
        bottom_layer: 终止层名，上层回填；解析层为 None。
        source_file:  来源钻孔文件名。
        source_line:  来源行号（1-based）。
    """

    start: XY
    end: XY
    diameter: float
    top_layer: Optional[str] = None
    bottom_layer: Optional[str] = None
    source_file: Optional[str] = None
    source_line: Optional[int] = None

    def __post_init__(self) -> None:
        if self.diameter <= 0:
            raise ValueError(f"slot diameter must be > 0 mm, got {self.diameter}")


@dataclass
class Region:
    """G36/G37 区域填充轮廓。

    字段：
        vertices:    轮廓顶点序列（含首尾闭合点），mm；至少 3 个顶点。
                     解析层按文件顺序记录，不做布尔几何运算。
        polarity:    ``DARK`` 铜皮 / ``CLEAR`` 挖孔（``%LPC`` 区段）。
        source_file: 来源生产文件名。
        source_line: G36 所在行号（1-based）。

    Invariant：顶点序列首尾闭合（``vertices[0] == vertices[-1]``）；
    是否真正落在铜区内、anti-pad 是否挖开，由 W2 几何层判定。
    """

    vertices: List[XY]
    polarity: str = POLARITY_DARK
    source_file: Optional[str] = None
    source_line: Optional[int] = None

    def __post_init__(self) -> None:
        if len(self.vertices) < 3:
            raise ValueError(f"region needs >= 3 vertices, got {len(self.vertices)}")
        if self.polarity not in POLARITIES:
            raise ValueError(f"invalid polarity: {self.polarity!r}")


@dataclass
class Layer:
    """一张物理层（铜层 / 阻焊 / 丝印 / outline 等）的全部图元。

    字段：
        name:        层名（优先取 Gerber ``G04 Layer: ...`` 注释，
                     否则取文件名主干）。
        polarity:    层默认极性（``%LPD`` / ``%LPC`` 块作用于图元级；
                     本字段记录文件级默认）。
        is_negative: ``%IPNEG`` 整层负片标记。
        pads:        flash 焊盘列表。
        tracks:      直线 / 圆弧走线列表。
        regions:     G36/G37 区域列表。
        source_file: 来源生产文件名。
    """

    name: str
    polarity: str = POLARITY_DARK
    is_negative: bool = False
    file_function: Optional[str] = None
    file_polarity: Optional[str] = None
    legacy_ipneg: bool = False
    pads: List[Pad] = field(default_factory=list)
    tracks: List[Track] = field(default_factory=list)
    regions: List[Region] = field(default_factory=list)
    warnings: List[ParseWarning] = field(default_factory=list)
    source_file: Optional[str] = None

    def counts(self) -> Dict[str, int]:
        """每层图元计数，供人工核对与日志统计。"""
        return {
            "pads": len(self.pads),
            "tracks": len(self.tracks),
            "regions": len(self.regions),
        }


@dataclass
class Package:
    """一次核验输入的全部生产文件解析结果。

    字段：
        layers:       层名 -> :class:`Layer`。
        drills:       钻孔命中列表（:class:`Via`）。
        unit:         原始文件声明单位（``MM`` / ``IN``）；坐标已统一换算 mm。
        source_files: 参与解析的生产文件名列表（相对生产包根目录）。
        metadata:     文件级属性（X2 ``%TF``、注释里提取的层名等），自由键值。
    """

    layers: Dict[str, Layer]
    drills: List[Via] = field(default_factory=list)
    slots: List[Slot] = field(default_factory=list)
    unit: str = "MM"
    source_files: List[str] = field(default_factory=list)
    metadata: Dict[str, str] = field(default_factory=dict)
    warnings: List[ParseWarning] = field(default_factory=list)

    def summary_lines(self) -> List[str]:
        """人读统计：每层 pad/track/region 数 + 钻孔命中数。"""
        lines = [f"unit={self.unit} layers={len(self.layers)} drills={len(self.drills)} "
                 f"slots={len(self.slots)}"]
        for name, layer in self.layers.items():
            c = layer.counts()
            neg = " IPNEG" if layer.is_negative else ""
            lines.append(
                f"  {name}: pads={c['pads']} tracks={c['tracks']} "
                f"regions={c['regions']}{neg} ({layer.source_file or '?'})"
            )
        return lines


# ---------------------------------------------------------------------------
# 重建结果（W2/W3 消费，W1 只冻结字段，不实现算法）
# ---------------------------------------------------------------------------


@dataclass
class PadRef:
    """重建分组里定位一个焊盘的引用键。

    ``pad_index`` 是它在所属 :class:`Layer.pads` 列表里的下标，
    供上层回填 ``designator`` / ``pin`` 与做逐 pad 归属判定。
    """

    layer: str
    x: float
    y: float
    aperture_code: Optional[int] = None
    pad_index: Optional[int] = None


@dataclass
class NetGroup:
    """一个重建出的物理网络分组（若干连通焊盘）。"""

    root: str
    pads: List[PadRef] = field(default_factory=list)


@dataclass
class BuildResult:
    """连通性重建结果，供 W3 equivalence 消费。

    W1 不实现 ``connectivity.build``；这里只冻结字段形状：

    - ``groups``:        重建出的网络分组列表。
    - ``pad_assignment``: ``f"{layer}:{pad_index}"`` -> 所属分组 ``root``；
                         无法归属的焊盘键不存在于本字典（W2 填）。
    - ``stats``:         统计自由字典（分组数、焊盘数、过孔数、未归属焊盘数等），
                         键由 W2 约定，W1 不约束取值。
    """

    groups: List[NetGroup] = field(default_factory=list)
    pad_assignment: Dict[str, str] = field(default_factory=dict)
    stats: Dict[str, int] = field(default_factory=dict)
