"""checks_prot_thermal_test.py —— PROT-01、THM-01、TEST-01 的 handler。

本文件由 Protection/Thermal/Test 包独占写入；其它包只读 import。
handler 签名与 `design_review.checks` 一致：``handler(ctx, rule) -> List[dict]``。
与 PWR-02（LDO 散热）划界：本文件只判「功率器件/散热焊盘」的过孔与铜面积，
不重复产出 LDO 相关 finding；缺功耗/叠层数据记 unknown。
"""

from __future__ import annotations

from typing import Any, Dict, List

from design_review.checks import _build_finding  # noqa: F401  (供实现使用)

HANDLERS: Dict[str, Any] = {}
