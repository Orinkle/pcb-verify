#!/usr/bin/env bash
# export-production.sh —— Mode A 入口：headless 打开 .eprj3 工程 → invoke 导出脚本 →
# 解包 Gerber 并校验关键生产文件。
#
# 用法：
#   export-production.sh <工程.eprj3|工程目录> <输出目录>
#
# 约定：
#   - 自己开的 session 用完必须 `session close --destroy`；trap 保证异常路径也关闭。
#   - invoke 的 args.dir 必须带尾斜杠，否则 saveFileToFileSystem 会把 uri 当成完整文件名，
#     文本文件静默不落盘（官方 294 板实测踩过）。
#   - 任何一步失败：打印原始信封 / 错误，退出非零；不产出空包。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

PROJECT="${1:-}"
OUT_DIR="${2:-}"

if [[ -z "$PROJECT" || -z "$OUT_DIR" ]]; then
  echo "usage: $0 <工程.eprj3|工程目录> <输出目录>" >&2
  exit 2
fi
if [[ ! -e "$PROJECT" ]]; then
  echo "ERROR: 工程路径不存在: $PROJECT" >&2
  exit 2
fi

mkdir -p "$OUT_DIR"
PROJECT="$(cd "$(dirname "$PROJECT")" && pwd)/$(basename "$PROJECT")"
OUT_DIR="$(cd "$OUT_DIR" && pwd)"

# ---------- 1. 探测 CLI ----------
detect_output="$("${SCRIPT_DIR}/detect-lceda.sh" 2>/dev/null || true)"
printf '%s\n' "$detect_output"
CLI="$(printf '%s' "$detect_output" | sed -n 's/^LCEDA_CLI=\(.*\) ok=.*/\1/p')"
detect_ok="$(printf '%s' "$detect_output" | sed -n 's/.* ok=\(true\|false\).*/\1/p')"
if [[ "$detect_ok" != "true" || -z "$CLI" ]]; then
  echo "ERROR: lceda CLI 不可用，已停止（见上方探测输出与下载指引）。" >&2
  exit 3
fi

SESSION_ID=""
cleanup() {
  if [[ -n "$SESSION_ID" ]]; then
    echo "cleanup: session close --session ${SESSION_ID} --destroy"
    "$CLI" session close --session "$SESSION_ID" --destroy >/dev/null 2>&1 || true
    SESSION_ID=""
  fi
}
trap cleanup EXIT

# ---------- 2. headless 打开工程 ----------
echo "open: $PROJECT"
open_out="$("$CLI" open --path "$PROJECT" --headless true)"
printf '%s\n' "$open_out"

open_ok="$(printf '%s' "$open_out" | python3 -c 'import json,sys; d=json.load(sys.stdin); print("true" if d.get("ok") else "false")')"
if [[ "$open_ok" != "true" ]]; then
  echo "ERROR: open 失败：$(printf '%s' "$open_out" | python3 -c 'import json,sys; d=json.load(sys.stdin); e=d.get("error") or {}; print(e.get("message") or d)')" >&2
  exit 3
fi

SESSION_ID="$(printf '%s' "$open_out" | python3 -c 'import json,sys; d=json.load(sys.stdin); print((d.get("value") or {}).get("sessionId") or "")')"
if [[ -z "$SESSION_ID" ]]; then
  echo "ERROR: open 成功但未返回 sessionId" >&2
  exit 3
fi

# ---------- 3. invoke 导出脚本（dir 强制带尾斜杠）----------
args_json="$(python3 -c 'import json,sys; print(json.dumps({"dir": sys.argv[1].rstrip("/") + "/"}))' "$OUT_DIR")"
echo "invoke: export.js dir=${OUT_DIR}/"
invoke_out="$("$CLI" invoke --session "$SESSION_ID" --ext-uuid eda \
  --code-file "${SCRIPT_DIR}/export.js" \
  --args "$args_json" --timeout 300000)"
printf '%s\n' "$invoke_out"

invoke_ok="$(printf '%s' "$invoke_out" | python3 -c 'import json,sys; d=json.load(sys.stdin); print("true" if d.get("ok") else "false")')"
if [[ "$invoke_ok" != "true" ]]; then
  echo "ERROR: invoke 顶层 ok=false（详见上方信封 error 段）" >&2
  exit 3
fi

# 业务结果核对：export.js 内部缺产物会 throw；这里再从落盘文件复核一遍。

# ---------- 4. 解包 Gerber zip ----------
gerber_zip="${OUT_DIR}/gerber.zip"
gerber_dir="${OUT_DIR}/gerber"
if [[ ! -f "$gerber_zip" ]]; then
  echo "ERROR: 未找到 gerber.zip（Gerber 包未导出）" >&2
  exit 1
fi
mkdir -p "$gerber_dir"
python3 - "$gerber_zip" "$gerber_dir" <<'PY'
import sys, zipfile
zpath, dest = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(zpath) as zf:
    zf.extractall(dest)
    print("gerber zip entries:", len(zf.namelist()))
PY

# ---------- 5. 关键文件存在性 / 非空校验 ----------
missing=0
require_file() {
  local rel="$1"
  local full="${OUT_DIR}/${rel}"
  if [[ ! -s "$full" ]]; then
    echo "ERROR: 缺少或为空的生产包文件: $rel" >&2
    missing=1
  fi
}

require_file "netlist.net"
require_file "pad-truth.json"
require_file "gerber/Gerber_TopLayer.GTL"
require_file "gerber/Drill_PTH_Through.DRL"

if [[ "$missing" -ne 0 ]]; then
  echo "ERROR: 生产包校验未通过，见上方缺失清单。" >&2
  exit 1
fi

echo "export-production: OK -> $OUT_DIR"
