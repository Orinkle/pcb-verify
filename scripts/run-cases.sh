#!/usr/bin/env bash
# run-cases.sh —— 跑完 cases/*.yaml 并出一张通过表。
#
# 用法：
#   bash scripts/run-cases.sh              # 产物落 out/pipeline/<case>/
#   PCB_VERIFY_OUT=runs/2026-12-09/pipeline bash scripts/run-cases.sh
#
# 结果口径：rc 0 = PASS（符合 case 期望）；rc 1 = FAIL；rc 3 且打 SKIP = 缺环境变量跳过。
# 期望值是"应得结论"，不是"必须全绿"：基线 equivalent、M3 defect、294 blocked_by_truth。
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "$REPO_ROOT"

OUT_BASE="${PCB_VERIFY_OUT:-out/pipeline}"
mkdir -p "$OUT_BASE"

rows=()
passed=0
failed=0
skipped=0

for case_file in cases/*.yaml; do
  case_id="$(basename "$case_file" .yaml)"
  out_dir="${OUT_BASE}/${case_id}"
  log="${out_dir}.log"
  mkdir -p "$out_dir"

  python3 -m cli.pcb_verify run --case "$case_file" --out "$out_dir" >"$log" 2>&1
  rc=$?

  status="-"
  if [[ -s "${out_dir}/run.json" ]]; then
    status="$(python3 - "${out_dir}/run.json" <<'PY'
import json, sys
try:
    print(json.load(open(sys.argv[1], encoding="utf-8")).get("status", "-"))
except Exception:
    print("-")
PY
)"
  fi

  if [[ $rc -eq 0 ]]; then
    result="PASS"; passed=$((passed + 1))
  elif [[ $rc -eq 3 ]] && grep -q "^SKIP:" "$log"; then
    result="SKIP"; skipped=$((skipped + 1))
  else
    result="FAIL"; failed=$((failed + 1))
  fi
  rows+=("${case_id}|${status}|${result}")
done

printf '%-24s %-18s %s\n' "case" "pipeline status" "result"
printf '%s\n' "----------------------------------------------------------"
for row in "${rows[@]}"; do
  IFS='|' read -r case_id status result <<<"$row"
  printf '%-24s %-18s %s\n' "$case_id" "$status" "$result"
done

echo
echo "PASS ${passed}  FAIL ${failed}  SKIP ${skipped}  (out: ${OUT_BASE})"
[[ $failed -eq 0 ]]
