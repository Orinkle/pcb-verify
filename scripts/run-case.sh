#!/usr/bin/env bash
# run-case.sh —— 一条命令跑 L0 内核核验：自动发现网表 / 焊盘真值，调用 kernel CLI，
# 打印 verdict 摘要并把内核退出码透传给调用方。
#
# 用法：
#   run-case.sh <案例目录|生产包目录>
#
# 退出码（与 kernel.cli 一致）：
#   0  通过（或 observe 下有发现）；2  enforce 下存在 blocker；3 未支持 / 无法判定 / 内部错误。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

CASE_DIR="${1:-}"
if [[ -z "$CASE_DIR" ]]; then
  echo "usage: $0 <案例目录|生产包目录>" >&2
  exit 2
fi
if [[ ! -d "$CASE_DIR" ]]; then
  echo "ERROR: 不是目录: $CASE_DIR" >&2
  exit 2
fi
CASE_DIR="$(cd "$CASE_DIR" && pwd)"
PARENT_DIR="$(dirname "$CASE_DIR")"

# 在候选位置里找首个非空文件。
find_file() {
  local name="$1"
  local cand
  for cand in \
    "${CASE_DIR}/${name}" \
    "${CASE_DIR}/gerber/${name}" \
    "${PARENT_DIR}/${name}" \
    "${PARENT_DIR}/gerber/${name}"; do
    if [[ -s "$cand" ]]; then
      printf '%s' "$cand"
      return 0
    fi
  done
  return 1
}

TRUTH=""
if cand="$(find_file netlist.net)"; then
  TRUTH="$cand"
else
  # 回退：任意 *.net（Protel2 网表）。
  for cand in "${CASE_DIR}"/*.net "${CASE_DIR}/gerber"/*.net "${PARENT_DIR}"/*.net; do
    if [[ -s "$cand" ]]; then TRUTH="$cand"; break; fi
  done
fi

PAD_TRUTH=""
if cand="$(find_file pad-truth.json)"; then
  PAD_TRUTH="$cand"
fi

STAMP="$(date +%Y%m%d-%H%M%S)-$$"
OUT_BASE="${PCB_VERIFY_OUT:-/tmp/pcb-verify}"
OUT_DIR="${OUT_BASE}/${STAMP}"
mkdir -p "$OUT_DIR"

args=(--package "$CASE_DIR")
[[ -n "$TRUTH" ]] && args+=(--truth "$TRUTH")
[[ -n "$PAD_TRUTH" ]] && args+=(--pad-truth "$PAD_TRUTH")
args+=(--out "$OUT_DIR")

echo "run-case: package=$CASE_DIR"
echo "run-case: truth=${TRUTH:-<无，Mode B 降级 unverified>}"
echo "run-case: pad-truth=${PAD_TRUTH:-<无>}"
echo "run-case: out=$OUT_DIR"

cd "$REPO_ROOT"
set +e
python3 -m kernel.cli "${args[@]}"
rc=$?
set -e

verdict_json="${OUT_DIR}/verdict.json"
if [[ -s "$verdict_json" ]]; then
  python3 - "$verdict_json" <<'PY'
import json, sys
with open(sys.argv[1], encoding="utf-8") as fh:
    v = json.load(fh)
findings = v.get("findings", {})
print("summary: verdict=%s mode=%s input_mode=%s blockers=%s findings=%s exit_code=%s" % (
    v.get("verdict"), v.get("mode"), v.get("input_mode"), v.get("blockers"),
    findings.get("total"), v.get("exit_code")))
PY
fi

echo "run-case: exit=$rc"
exit "$rc"
