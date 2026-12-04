"""kernel/policy.py —— 核验策略加载（标准库 YAML 子集读取，不依赖 PyYAML）。

只覆盖 ``policy/verify-policy.yml`` 实际用到的子集：缩进映射、列表、布尔、
整数 / 浮点、字符串、注释。读不到文件或缺关键字段一律抛
:class:`PolicyError`，不允许默认放行。

策略来源必须是仓库默认分支那份；``--policy`` 只是显式覆盖路径，
绝不从被审工程目录里读策略（铁律四）。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from kernel.model import KernelError

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_POLICY = REPO_ROOT / "policy" / "verify-policy.yml"


class PolicyError(KernelError):
    """策略文件缺失 / 语法无法解析 / 必需字段缺失。"""


# ---------------------------------------------------------------------------
# YAML 子集解析
# ---------------------------------------------------------------------------


def _scalar(text: str) -> Any:
    t = text.strip()
    if (t.startswith('"') and t.endswith('"')) or (
        t.startswith("'") and t.endswith("'")
    ):
        return t[1:-1]
    if t.lower() == "true":
        return True
    if t.lower() == "false":
        return False
    if t.lower() in ("null", "~", ""):
        return None
    try:
        if "." in t:
            return float(t)
        return int(t)
    except ValueError:
        return t


def _split_comment(line: str) -> str:
    stripped = line.strip()
    if stripped.startswith("#"):
        return ""
    if " #" in line:
        line = line[: line.index(" #")]
    return line.rstrip()


def _assemble(tokens: List[tuple], i: int, indent: int
              ) -> tuple[Any, int]:
    n = len(tokens)
    if tokens[i][1].startswith("- "):
        lst: List[Any] = []
        while i < n and tokens[i][0] == indent and tokens[i][1].startswith("- "):
            item_text = tokens[i][1][2:].strip()
            if ":" in item_text:
                d: Dict[str, Any] = {}
                key, _, raw_val = item_text.partition(":")
                key = key.strip()
                raw_val = raw_val.strip()
                pending: Optional[str] = None
                if raw_val:
                    d[key] = _scalar(raw_val)
                else:
                    d[key] = {}
                    pending = key
                i += 1
                while i < n and tokens[i][0] > indent:
                    child_indent = tokens[i][0]
                    sub, i = _assemble(tokens, i, child_indent)
                    if pending is not None:
                        d[pending] = sub
                        pending = None
                    elif isinstance(sub, dict):
                        d.update(sub)
                    else:
                        d[key] = sub
                lst.append(d)
            else:
                lst.append(_scalar(item_text))
                i += 1
        return lst, i

    d: Dict[str, Any] = {}
    while i < n and tokens[i][0] == indent:
        key, _, raw_val = tokens[i][1].partition(":")
        key = key.strip()
        raw_val = raw_val.strip()
        if raw_val:
            d[key] = _scalar(raw_val)
            i += 1
        elif i + 1 < n and tokens[i + 1][0] > indent:
            child, i = _assemble(tokens, i + 1, tokens[i + 1][0])
            d[key] = child
        else:
            d[key] = {}
            i += 1
    return d, i


def parse_yaml_subset(text: str) -> Dict[str, Any]:
    """解析策略 YAML 子集为嵌套 dict / list。"""
    tokens: List[tuple] = []
    for raw_line in text.splitlines():
        line = _split_comment(raw_line)
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        tokens.append((indent, line.strip()))
    if not tokens:
        return {}
    node, _ = _assemble(tokens, 0, tokens[0][0])
    if not isinstance(node, dict):
        raise PolicyError("policy root must be a mapping")
    return node


# ---------------------------------------------------------------------------
# Policy 对象
# ---------------------------------------------------------------------------


@dataclass
class Policy:
    schema_version: str
    mode: str
    severity_floor: List[Dict[str, Any]]
    tolerance: Dict[str, float]
    checks: List[str]
    require_unique_mapping: bool
    no_net: Dict[str, Any]
    non_orthogonal_enabled: bool
    raw: Dict[str, Any] = field(default_factory=dict)
    path: str = ""
    sha256: str = ""

    def view(self) -> Dict[str, Any]:
        """供 equivalence 消费的只读视图。"""
        return {
            "mode": self.mode,
            "tolerance": self.tolerance,
            "checks": self.checks,
            "require_unique_mapping": self.require_unique_mapping,
            "non_orthogonal_enabled": self.non_orthogonal_enabled,
            "severity_floor": self.severity_floor,
        }


def _require(data: Dict[str, Any], key: str) -> Any:
    if key not in data:
        raise PolicyError(f"policy missing required field: {key}")
    return data[key]


def load_policy(path: Optional[str] = None) -> Policy:
    """加载策略；``path`` 为空时取仓库默认 ``policy/verify-policy.yml``。"""
    policy_path = Path(path) if path else DEFAULT_POLICY
    if not policy_path.exists():
        raise PolicyError(f"policy file not found: {policy_path}")
    raw_bytes = policy_path.read_bytes()
    text = raw_bytes.decode("utf-8")
    data = parse_yaml_subset(text)

    schema_version = str(_require(data, "schema_version"))
    mode = str(_require(data, "mode"))
    if mode not in ("observe", "enforce"):
        raise PolicyError(f"policy.mode invalid: {mode!r}")

    tol_raw = _require(data, "tolerance")
    tolerance = {k: float(v) for k, v in tol_raw.items()}

    eq = _require(data, "equivalence")
    checks = list(_require(eq, "checks"))
    require_unique = bool(eq.get("require_unique_mapping", True))
    no_net = dict(eq.get("no_net", {}))

    geo = data.get("geometry", {})
    non_orth = bool(geo.get("non_orthogonal", {}).get("enabled", False))

    floor_raw = _require(data, "severity_floor")
    severity_floor = [
        {"codes": list(entry.get("codes", [])), "floor": str(entry["floor"])}
        for entry in floor_raw
    ]

    return Policy(
        schema_version=schema_version,
        mode=mode,
        severity_floor=severity_floor,
        tolerance=tolerance,
        checks=checks,
        require_unique_mapping=require_unique,
        no_net=no_net,
        non_orthogonal_enabled=non_orth,
        raw=data,
        path=str(policy_path),
        sha256=hashlib.sha256(raw_bytes).hexdigest(),
    )
