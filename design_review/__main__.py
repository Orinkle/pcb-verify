"""支持 ``python3 -m design_review`` 调用 L1 审查引擎。"""

from __future__ import annotations

from design_review.engine import main

if __name__ == "__main__":
    raise SystemExit(main())
