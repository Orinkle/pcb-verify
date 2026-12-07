"""kernel —— L0 确定性内核（W1：数据模型 + Gerber/Drill 解析层）。

铁律：
- 只允许标准库，零第三方依赖、零 LLM 依赖（见 docs/architecture.md 铁律一）。
- 坐标单位一律 mm；解析层负责单位换算。
- 数据类型唯一来源：``kernel.model``；其他模块只读，不改契约。
"""

from kernel.model import (  # noqa: F401   re-export 供上层使用
    APERTURE_CIRCLE,
    APERTURE_MACRO,
    APERTURE_OBROUND,
    APERTURE_POLYGON,
    APERTURE_RECT,
    BuildResult,
    KernelError,
    Layer,
    NetGroup,
    Package,
    Pad,
    PadRef,
    ParseError,
    ParseWarning,
    POLARITY_CLEAR,
    POLARITY_DARK,
    Region,
    Slot,
    Track,
    UnsupportedFeature,
    Via,
    XY,
    Aperture,
)

__all__ = [
    "APERTURE_CIRCLE",
    "APERTURE_MACRO",
    "APERTURE_OBROUND",
    "APERTURE_POLYGON",
    "APERTURE_RECT",
    "Aperture",
    "BuildResult",
    "KernelError",
    "Layer",
    "NetGroup",
    "Package",
    "Pad",
    "PadRef",
    "ParseError",
    "ParseWarning",
    "POLARITY_CLEAR",
    "POLARITY_DARK",
    "Region",
    "Slot",
    "Track",
    "UnsupportedFeature",
    "Via",
    "XY",
]
