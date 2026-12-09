"""checks_power_clock.py —— PWR-01/02/03、CLK-01/02 的 handler。

本文件由 Power/Clock 包独占写入；其它包只读 import。
handler 签名与 `design_review.checks` 一致：``handler(ctx, rule) -> List[dict]``。
缺 BOM / 叠层 / placement 或器件角色不可判定时必须记 unknown（`ctx.add_unknown`），不得猜值。
"""

from __future__ import annotations

from typing import Any, Dict, List

from design_review.checks import _build_finding  # noqa: F401  (供实现使用)

HANDLERS: Dict[str, Any] = {}
