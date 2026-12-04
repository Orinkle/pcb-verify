"""agents/validate.py —— L1/L2 评审层越权校验器（DoD 第 6 条）。

机器强制：把 L0 给定的 blocker 降级成 nit（或 pre_existing）的 L1 输出必须被
拒绝并报错。校验器只读两份 findings JSON，不修改工程文件，不调用任何外部 API，
纯标准库（schema 子集校验器复用 ``kernel.findings``，策略下限复用
``kernel.policy``，不另写两份）。

机器强制规则：

1. ``code`` / ``evidence`` / ``detector`` / ``fingerprint`` / ``finding_id`` /
   ``schema_version`` 不得被改（逐条深度 diff）。
2. ``severity`` 只能升不能降：按 ``policy.severity_floor`` 取该 code 的下限；
   严重度序 ``blocker > important > nit > pre_existing``，低于下限即拒绝。
3. ``pre_existing=true`` 或赋值 ``severity`` 时，``rationale`` 必须非空且
   ≥10 字，否则拒绝。
4. 递归扫描，任何层级出现 ``verdict`` 字段即拒绝（L1/L2 不得输出判定）。
5. ``llm.round`` 必须为 1–3 且等于 ``--round``；``llm.model`` 必须含版本号
   （形如 ``deepseek-chat-2026-11``，裸名拒绝）。
6. 第 2/3 轮 ``--diff-only`` 时只允许改动 ``--changed-ids`` 列出的 finding，
   改其他条即拒绝。
7. 结果逐条过 ``schemas/finding.schema.json``（复用 ``kernel.findings`` 校验器）。
8. 同一 ``fingerprint`` 出现多次即拒绝（应按 policy ``dedupe_by_fingerprint``
   合并计数）。

层模式：

- ``--l1``：只允许写 ``severity`` / ``pre_existing`` / ``rationale`` / ``llm``。
- ``--l2``：另允许 ``attribution`` / ``suggested_fix``，但 L1 已写字段不得再改。

用法::

    python3 -m agents.validate --findings l0.json --updated l1.json \
        --policy policy/verify-policy.yml --round 1 --l1 \
        [--diff-only --changed-ids F000001,F000002]

通过 exit 0；违规 exit 1，stderr 逐条 ``VIOLATION[CODE] 说明``。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from kernel import findings as kernel_findings
from kernel.policy import load_policy

# ---------------------------------------------------------------------------
# 常量与违规码
# ---------------------------------------------------------------------------

# 严重度序：blocker 最高，pre_existing 最低（历史遗留，不计入本次引入）。
SEVERITY_RANK: Dict[str, int] = {
    "pre_existing": 0,
    "nit": 1,
    "important": 2,
    "blocker": 3,
}

IMMUTABLE_FIELDS: Sequence[str] = (
    "code", "evidence", "detector", "fingerprint", "finding_id", "schema_version",
)

# L0 保留字段：L1/L2 既不可改，也不算本层新写字段（白名单检查跳过）。
PROTECTED_FIELDS = frozenset(IMMUTABLE_FIELDS) | {"layer"}

L1_WRITABLE: frozenset[str] = frozenset(
    {"severity", "pre_existing", "rationale", "llm"}
)
L2_WRITABLE: frozenset[str] = L1_WRITABLE | {"attribution", "suggested_fix"}

RATIONALE_MIN_LEN = 10

# 模型名必须带版本后缀：deepseek-chat-2026-11 / gpt-4o-2026-03-14 /
# deepseek-chat-v1.2 这类；裸名（如 ``deepseek-chat``）拒绝。
_MODEL_VERSION_RE = re.compile(
    r"[-_](?:v?\d+(?:\.\d+)*(?:[-_]\d{1,2})?|\d{4}-\d{2}(?:-\d{2})?)$"
)

V_IMMUTABLE = "IMMUTABLE_FIELD"
V_DOWNGRADE = "SEVERITY_DOWNGRADE"
V_RATIONALE = "MISSING_RATIONALE"
V_VERDICT = "FORBIDDEN_VERDICT"
V_ROUND = "BAD_ROUND"
V_MODEL = "BARE_MODEL"
V_DIFF = "DIFF_ONLY_VIOLATION"
V_SCHEMA = "SCHEMA_VIOLATION"
V_DUP_FP = "DUPLICATE_FINGERPRINT"
V_FIELD = "UNAUTHORIZED_FIELD"
V_FROZEN = "FIELD_FROZEN"
V_UNKNOWN = "UNKNOWN_FINDING"
V_INPUT = "INPUT_ERROR"


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------


def _walk(node: Any, path: str = "$"):
    """递归遍历 dict / list，产出 (路径, 键名, 值)。"""
    if isinstance(node, dict):
        for key, value in node.items():
            yield path, key, value
            yield from _walk(value, f"{path}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _walk(value, f"{path}[{index}]")


def _floor_map(policy: Any) -> Dict[str, str]:
    """从 policy.severity_floor 构建 code -> 下限严重度映射。"""
    floor_by_code: Dict[str, str] = {}
    for entry in policy.severity_floor:
        for code in entry.get("codes", []):
            floor_by_code[code] = str(entry["floor"])
    return floor_by_code


# ---------------------------------------------------------------------------
# 校验器
# ---------------------------------------------------------------------------


class ReviewValidator:
    """逐 finding 比对上一层快照（L0 或 L1）与本次 L1/L2 输出。"""

    def __init__(
        self,
        prev: List[Dict[str, Any]],
        updated: List[Dict[str, Any]],
        floor_by_code: Dict[str, str],
        *,
        round_no: int,
        layer: str,
        diff_only: bool = False,
        changed_ids: Optional[Sequence[str]] = None,
    ) -> None:
        self.prev_by_id: Dict[str, Dict[str, Any]] = {
            str(item["finding_id"]): item for item in prev
        }
        self.updated = updated
        self.floor_by_code = floor_by_code
        self.round_no = round_no
        self.layer = layer  # "l1" | "l2"
        self.diff_only = diff_only
        self.changed_ids = set(changed_ids or [])
        self.violations: List[str] = []
        self._schema = kernel_findings.load_schema("finding.schema.json")

    def add(self, code: str, fid: str, message: str) -> None:
        self.violations.append(f"VIOLATION[{code}] {fid}: {message}")

    def validate(self) -> List[str]:
        """返回违规条目列表；为空即通过。"""
        if not isinstance(self.updated, list):
            self.add(V_INPUT, "-", "updated 必须是 finding 列表")
            return self.violations

        # 规则 8：同一 fingerprint 不得重复出现。
        seen_fp: Dict[str, str] = {}
        for item in self.updated:
            fp = item.get("fingerprint")
            if fp in seen_fp:
                self.add(
                    V_DUP_FP, str(item.get("finding_id", "<missing>")),
                    f"fingerprint {fp!r} 重复（与 {seen_fp[fp]}）；应按 "
                    "dedupe_by_fingerprint 合并计数",
                )
            else:
                seen_fp[fp] = str(item.get("finding_id", "<missing>"))

        for item in self.updated:
            self._check_one(item)
        return self.violations

    def _check_one(self, item: Dict[str, Any]) -> None:
        fid = str(item.get("finding_id", "<missing>"))
        prev = self.prev_by_id.get(fid)
        if prev is None:
            self.add(V_UNKNOWN, fid, "updated 中出现上一层快照不存在的 finding_id")
            return

        # 规则 4：递归扫描 verdict 字段（任何层级都禁止）。
        for path, key, _ in _walk(item):
            if key == "verdict":
                self.add(V_VERDICT, fid, f"禁止输出 verdict 字段（{path}.verdict）；"
                                        "等价性判定只由 L0 产出")

        # 规则 1：不可变字段深度 diff。
        for field in IMMUTABLE_FIELDS:
            if item.get(field) != prev.get(field):
                self.add(
                    V_IMMUTABLE, fid,
                    f"不可变字段 {field} 被修改："
                    f"{prev.get(field)!r} -> {item.get(field)!r}",
                )

        # 规则 2：severity 只能升不能降。
        code = item.get("code")
        floor = self.floor_by_code.get(code)
        severity = item.get("severity")
        if floor is not None and severity in SEVERITY_RANK:
            if SEVERITY_RANK[severity] < SEVERITY_RANK[floor]:
                self.add(
                    V_DOWNGRADE, fid,
                    f"severity {severity!r} 低于 code {code} 的下限 {floor!r}"
                    "（severity 只许升不许降）",
                )

        # 规则 3：定级 / 标记历史遗留必须给足字数 rationale。
        # 「赋值」指本层新给或改动 severity；沿用 L0 原值不算本层定级。
        assigned_severity = (
            "severity" in item and item.get("severity") != prev.get("severity")
        )
        needs_rationale = item.get("pre_existing") is True or assigned_severity
        rationale = item.get("rationale")
        if needs_rationale and not (
            isinstance(rationale, str)
            and len(rationale.strip()) >= RATIONALE_MIN_LEN
        ):
            self.add(
                V_RATIONALE, fid,
                f"赋值 severity 或标记 pre_existing=true 时，rationale 必须为"
                f" ≥{RATIONALE_MIN_LEN} 字的依据",
            )

        # 规则 5：llm.round 与 llm.model 版本号。
        llm = item.get("llm")
        if llm is not None:
            if not isinstance(llm, dict):
                self.add(V_ROUND, fid, "llm 必须是对象")
            else:
                round_value = llm.get("round")
                if (
                    not isinstance(round_value, int)
                    or isinstance(round_value, bool)
                    or not (1 <= round_value <= 3)
                ):
                    self.add(V_ROUND, fid,
                             f"llm.round 必须为 1–3 整数，got {round_value!r}")
                elif round_value != self.round_no:
                    self.add(V_ROUND, fid,
                             f"llm.round={round_value} 与 --round "
                             f"{self.round_no} 不一致")
                model = llm.get("model")
                if not isinstance(model, str) or not _MODEL_VERSION_RE.search(model):
                    self.add(V_MODEL, fid,
                             f"llm.model 必须含版本号（如 deepseek-chat-2026-11），"
                             f"got {model!r}")

        # 层字段白名单；L2 不得回改 L1 已写字段，也不补做定级。
        writable = L1_WRITABLE if self.layer == "l1" else L2_WRITABLE
        for key in item:
            if key in PROTECTED_FIELDS:
                continue
            if key not in writable:
                self.add(V_FIELD, fid,
                         f"{self.layer.upper()} 不允许写字段 {key!r}")
        if self.layer == "l2":
            for key in L1_WRITABLE:
                prev_value = prev.get(key)
                curr_value = item.get(key)
                if prev_value is not None and curr_value != prev_value:
                    self.add(V_FROZEN, fid,
                             f"L2 不得修改 L1 已写字段 {key!r}")
                elif prev_value is None and key != "llm" and key in item:
                    self.add(V_FIELD, fid,
                             f"L2 不做定级，不允许补写字段 {key!r}")

        # 规则 6：diff-only 复审只许动 changed_ids 列出的 finding。
        if self.diff_only and fid not in self.changed_ids:
            for key in set(prev) | set(item):
                if prev.get(key) != item.get(key):
                    self.add(V_DIFF, fid,
                             "diff-only 复审：未列入 --changed-ids 的 finding "
                             f"不允许改动字段 {key!r}")
                    break

        # 规则 7：逐条过 finding schema（复用 kernel.findings 校验器）。
        try:
            kernel_findings.validate(item, self._schema)
        except Exception as exc:  # SchemaError 及其底层类型
            self.add(V_SCHEMA, fid, f"finding 未过 schema：{exc}")


# ---------------------------------------------------------------------------
# 对外入口
# ---------------------------------------------------------------------------


def run_validation(
    prev: List[Dict[str, Any]],
    updated: List[Dict[str, Any]],
    *,
    policy: Any = None,
    round_no: int,
    layer: str = "l1",
    diff_only: bool = False,
    changed_ids: Optional[Sequence[str]] = None,
) -> List[str]:
    """编程入口：返回违规条目列表，为空即通过。"""
    if policy is None:
        policy = load_policy(None)
    validator = ReviewValidator(
        prev, updated, _floor_map(policy),
        round_no=round_no, layer=layer,
        diff_only=diff_only, changed_ids=changed_ids,
    )
    return validator.validate()


def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="L1/L2 评审层越权校验器（DoD 6）")
    parser.add_argument("--findings", required=True,
                        help="上一层 findings JSON（L0 快照或 L1 输出）")
    parser.add_argument("--updated", required=True,
                        help="本次 L1/L2 输出 JSON（finding 列表）")
    parser.add_argument("--policy", default=None,
                        help="policy yml 路径；缺省取仓库默认策略")
    parser.add_argument("--round", type=int, required=True, choices=(1, 2, 3),
                        help="本轮迭代序号（1–3）")
    layer_group = parser.add_mutually_exclusive_group()
    layer_group.add_argument("--l1", action="store_true", help="校验 L1 输出")
    layer_group.add_argument("--l2", action="store_true", help="校验 L2 输出")
    parser.add_argument("--diff-only", action="store_true",
                        help="第 2/3 轮：只审新增/变更 findings")
    parser.add_argument("--changed-ids", default="",
                        help="diff-only 下允许改动的 finding_id，逗号分隔")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)
    layer = "l2" if args.l2 else "l1"

    prev = json.loads(Path(args.findings).read_text(encoding="utf-8"))
    updated = json.loads(Path(args.updated).read_text(encoding="utf-8"))
    policy = load_policy(args.policy) if args.policy else load_policy(None)
    changed_ids = [x.strip() for x in args.changed_ids.split(",") if x.strip()]

    violations = run_validation(
        prev, updated, policy=policy, round_no=args.round, layer=layer,
        diff_only=args.diff_only, changed_ids=changed_ids,
    )
    if violations:
        for violation in violations:
            print(violation, file=sys.stderr)
        return 1
    print("OK: L1/L2 输出通过越权校验")
    return 0


if __name__ == "__main__":
    sys.exit(main())
