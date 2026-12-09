#!/usr/bin/env bash
# run-pipeline.sh —— 一条命令跑六步流水线（project → export → L0 → 解释 → 校验 → 报告）。
#
# 用法：
#   bash scripts/run-pipeline.sh --case cases/M3_missing_via.yaml --out out/pipeline/M3
#   bash scripts/run-pipeline.sh --package fixtures/blink/out \
#        --truth fixtures/blink/out/netlist.net \
#        --pad-truth fixtures/blink/pad-truth.json --out out/pipeline/adhoc
#
# 判定仍在 kernel，本脚本只串流程；退出码语义见 cli/pipeline.py 头注释。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

cd "$REPO_ROOT"
exec python3 -m cli.pcb_verify run "$@"
