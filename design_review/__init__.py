"""design_review —— L1 设计审查引擎（advisory）。

定位（对齐 docs/research/design-review-scope.md）：
- 只读消费 L0 内核解析结果（``kernel.package.load_package`` / ``kernel.model``），
  不回写包目录，不调用 ``kernel.equivalence`` 出 verdict。
- 纯标准库，零第三方依赖、零联网。
- 默认 advisory 不阻塞流水线；仅 ``--blocking`` 且命中 ``blocking_allowed=true``
  且 severity=blocker 的规则时退出码 2。

本包内除 ``rules.json`` / ``profile.schema.json``（契约文件，禁止改动）外均可演进。
"""

from __future__ import annotations

__version__ = "0.1.0"

__all__ = ["__version__"]
