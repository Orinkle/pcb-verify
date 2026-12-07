"""skills/router.py —— skill 变体选择器（纯标准库，规则写死、可单测）。

输入::

    {"project": bool, "ci": bool, "report": bool, "mode_a": bool}

- ``project``：有无 .eprj3 工程 / 客户端工程文件；
- ``ci``：是否 CI 环境（gate 模式）；
- ``report``：是否需要 L2 人读长报告；
- ``mode_a``：是否 Mode A（有焊盘级真值）。

输出::

    {"variant": "v0" | "v1" | "v2" | "v3" | "v4", "reason": "..."}

选择规则（按优先级自上而下，命中即返回）：

1. ``ci=true`` → ``v4``：CI gate 只跑 L0 + schema 校验 + 退出码；
2. ``project=true && report=true`` → ``v2``：有工程且要报告，evidence-first；
3. ``project=false`` → ``v1``：无客户端 / 工程文件，contract-first 先锁契约；
4. ``mode_a=true && report=false`` → ``v3``：Mode A 短输出，独立 reviewer 复核；
5. 其余 → ``v0``：现状七步流程基线。

CLI::

    python3 skills/router.py --flags '{"ci": true}'
    python3 skills/router.py --flags-file flags.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict

VARIANTS = ("v0", "v1", "v2", "v3", "v4")

_FLAG_KEYS = ("project", "ci", "report", "mode_a")


def _as_bool(value: Any, key: str) -> bool:
    if isinstance(value, bool):
        return value
    raise ValueError(f"flags.{key} 必须是 bool，got {value!r}")


def select_variant(flags: Dict[str, Any]) -> Dict[str, str]:
    """按写死规则选变体，返回 ``{"variant", "reason"}``。"""
    missing = [key for key in _FLAG_KEYS if key not in flags]
    if missing:
        raise ValueError(f"flags 缺少字段: {', '.join(missing)}")

    project = _as_bool(flags["project"], "project")
    ci = _as_bool(flags["ci"], "ci")
    report = _as_bool(flags["report"], "report")
    mode_a = _as_bool(flags["mode_a"], "mode_a")

    if ci:
        return {
            "variant": "v4",
            "reason": "ci=true：CI gate 只跑 L0 + schema 校验 + 退出码，不做 L1/L2。",
        }
    if project and report:
        return {
            "variant": "v2",
            "reason": "有 .eprj3 工程且需要报告：evidence-first，每条结论必须挂 "
            "finding_id + 取证坐标 / 文件行号。",
        }
    if not project:
        return {
            "variant": "v1",
            "reason": "无客户端 / 工程文件：contract-first，先声明输入输出契约与"
            "退出码，缺件即失败。",
        }
    if mode_a and not report:
        return {
            "variant": "v3",
            "reason": "Mode A 且不出长报告：writer 产出后交独立 reviewer 只读复核，"
            "reviewer 不输出 verdict。",
        }
    return {
        "variant": "v0",
        "reason": "默认基线：现状七步流程，不额外加契约 / 取证 / 复核约束。",
    }


def _parse_args(argv: Any) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="skill 变体选择器（纯标准库）")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--flags", help="JSON 字符串，如 '{\"ci\": true}'")
    group.add_argument("--flags-file", type=Path, help="JSON 标志文件路径")
    return parser.parse_args(argv)


def main(argv: Any = None) -> int:
    args = _parse_args(argv)
    if args.flags_file:
        flags = json.loads(args.flags_file.read_text(encoding="utf-8"))
    else:
        flags = json.loads(args.flags)
    result = select_variant(flags)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
