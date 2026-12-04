"""kernel/findings.py —— W3 finding 构造、指纹、ID 分配与 schema 子集校验。

只依赖标准库。校验器是内置的 JSON-Schema 子集实现，独立于产出方：
支持 ``type``（含数组多类型）/ ``required`` / ``enum`` / ``const`` /
``pattern`` / ``additionalProperties`` / ``minItems`` / ``items`` /
``properties`` / ``minimum`` / ``maximum``。校验失败抛 :class:`SchemaError`，
不允许降级成 warning。

finding 单条 dict 必须通过 ``schemas/finding.schema.json``；verdict 与
run-manifest 分别过各自 schema。
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from kernel.model import KernelError

SCHEMA_DIR = Path(__file__).resolve().parent.parent / "schemas"

SCHEMA_VERSION = "1.0.0"

# 校验器识别的基础类型。
_SCALAR_TYPES = {
    "object", "array", "string", "number", "integer", "boolean", "null",
}


class SchemaError(KernelError):
    """schema 校验失败：消息带 JSON 指针路径，不做静默放宽。"""


# ---------------------------------------------------------------------------
# schema 加载与子集校验
# ---------------------------------------------------------------------------


def load_schema(name: str) -> Dict[str, Any]:
    """按文件名加载 ``schemas/`` 下的 schema（如 ``finding.schema.json``）。"""
    import json

    path = SCHEMA_DIR / name
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _is_type(value: Any, type_name: str) -> bool:
    if type_name == "null":
        return value is None
    if type_name == "boolean":
        return isinstance(value, bool)
    if type_name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if type_name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if type_name == "string":
        return isinstance(value, str)
    if type_name == "object":
        return isinstance(value, dict)
    if type_name == "array":
        return isinstance(value, list)
    raise SchemaError(f"unsupported schema type: {type_name}")


def _check_type(value: Any, type_spec: Any, path: str) -> None:
    if isinstance(type_spec, list):
        if not any(_is_type(value, t) for t in type_spec):
            raise SchemaError(f"{path}: expected one of {type_spec}, "
                              f"got {type(value).__name__}")
        return
    if not _is_type(value, type_spec):
        raise SchemaError(f"{path}: expected {type_spec}, "
                          f"got {type(value).__name__}")


def validate(instance: Any, schema: Dict[str, Any], path: str = "$") -> None:
    """递归校验实例是否符合 schema 子集；失败抛 :class:`SchemaError`。"""
    if "const" in schema and instance != schema["const"]:
        raise SchemaError(f"{path}: const mismatch, expected "
                          f"{schema['const']!r}, got {instance!r}")

    if "enum" in schema and instance not in schema["enum"]:
        raise SchemaError(f"{path}: {instance!r} not in enum {schema['enum']}")

    if "type" in schema:
        _check_type(instance, schema["type"], path)

    if isinstance(instance, dict):
        props = schema.get("properties", {})
        for req in schema.get("required", []):
            if req not in instance:
                raise SchemaError(f"{path}: missing required property {req!r}")
        if schema.get("additionalProperties") is False:
            extra = sorted(set(instance) - set(props))
            if extra:
                raise SchemaError(f"{path}: additional properties not allowed: {extra}")
        for key, sub_schema in props.items():
            if key in instance:
                validate(instance[key], sub_schema, f"{path}.{key}")

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            raise SchemaError(f"{path}: minItems {schema['minItems']} not met")
        if "items" in schema:
            for i, item in enumerate(instance):
                validate(item, schema["items"], f"{path}[{i}]")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            raise SchemaError(f"{path}: {instance} < minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            raise SchemaError(f"{path}: {instance} > maximum {schema['maximum']}")

    if isinstance(instance, str):
        if "pattern" in schema and not re.fullmatch(schema["pattern"], instance):
            raise SchemaError(f"{path}: {instance!r} does not match "
                              f"pattern {schema['pattern']}")


# ---------------------------------------------------------------------------
# 指纹与 finding 构造
# ---------------------------------------------------------------------------


def _norm_coord(value: float) -> str:
    """坐标归一化到 0.001 mm 取整，避免浮点尾差造成指纹漂移。"""
    return f"{round(float(value), 3):.3f}"


def compute_fingerprint(
    code: str,
    layer: str,
    coordinates: Optional[Sequence[Dict[str, Any]]] = None,
    nets: Optional[Sequence[str]] = None,
) -> str:
    """稳定指纹：code + 归一化坐标 + 层 + 排序后 nets 的 sha256 前 16 hex。"""
    coord_str = ";".join(
        f"{_norm_coord(c['x'])},{_norm_coord(c['y'])}"
        for c in (coordinates or [])
    )
    net_str = ";".join(sorted(nets or []))
    digest = hashlib.sha256(
        f"{code}|{layer}|{coord_str}|{net_str}".encode("utf-8")
    ).hexdigest()
    return digest[:16]


def make_finding(
    *,
    code: str,
    detector: str,
    layer: str,
    source_files: Sequence[str],
    coordinates: Optional[Sequence[Dict[str, Any]]] = None,
    pads: Optional[Sequence[Dict[str, Any]]] = None,
    nets: Optional[Sequence[str]] = None,
    counts: Optional[Dict[str, Any]] = None,
    note: Optional[str] = None,
    severity: Optional[str] = None,
) -> Dict[str, Any]:
    """构造一条 L0 finding dict（尚未分配 finding_id）。

    ``coordinates`` 每项 ``{x, y, role?}``；``pads`` 每项
    ``{designator, pin, net_expected, net_rebuilt?}``。
    """
    evidence: Dict[str, Any] = {"source_files": list(source_files)}
    if coordinates:
        evidence["coordinates_mm"] = [
            {"x": float(c["x"]), "y": float(c["y"]), **({"role": c["role"]} if c.get("role") else {})}
            for c in coordinates
        ]
    if pads:
        evidence["pads"] = list(pads)
    if nets:
        evidence["nets"] = list(nets)
    if counts:
        evidence["counts"] = dict(counts)
    if note:
        evidence["note"] = note

    finding: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "finding_id": "",
        "fingerprint": compute_fingerprint(code, layer, coordinates, nets),
        "code": code,
        "detector": detector,
        "layer": layer,
        "evidence": evidence,
    }
    if severity:
        finding["severity"] = severity
    return finding


def _sort_key(finding: Dict[str, Any]) -> tuple:
    coords = finding["evidence"].get("coordinates_mm") or []
    coord_key = tuple(
        (_norm_coord(c["x"]), _norm_coord(c["y"])) for c in coords
    )
    nets = tuple(sorted(finding["evidence"].get("nets") or []))
    return (finding["code"], finding["layer"], coord_key, nets)


def finalize_findings(findings: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """确定性排序并分配 ``F000001`` 顺序 ID；返回新列表。

    排序键：code → layer → 归一化坐标 → nets。指纹与 ID 无关，重复运行
    同一物理缺陷得到同一指纹。
    """
    ordered = sorted(findings, key=_sort_key)
    for i, finding in enumerate(ordered, start=1):
        finding["finding_id"] = f"F{i:06d}"
    return ordered


def validate_findings(findings: List[Dict[str, Any]]) -> None:
    """逐条过 ``finding.schema.json``；失败抛 :class:`SchemaError`。"""
    schema = load_schema("finding.schema.json")
    for finding in findings:
        validate(finding, schema)
