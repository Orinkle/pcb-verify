#!/usr/bin/env bash
# export-production.sh —— Mode A 入口：headless 打开 .eprj3 工程 → invoke 导出脚本 →
# 解包 Gerber 并校验关键生产文件。
#
# 用法（两位置参数的既有用法不变）：
#   export-production.sh [--timeout N] [--json] <工程.eprj3|工程目录> <输出目录>
#
# 可选参数：
#   --timeout N   导出 invoke 超时（秒），默认 300；open / close 沿用默认口径。
#   --json        结尾把「缺件清单」与「session 关闭结果」打成一行 JSON 写到 stdout；
#                 不传则保持原有人类可读输出。
#
# 约定：
#   - 自己开的 session 用完必须 `session close --destroy`；trap 保证异常路径也关闭。
#   - invoke 的 args.dir 必须带尾斜杠，否则 saveFileToFileSystem 会把 uri 当成完整文件名，
#     文本文件静默不落盘（官方 294 板实测踩过）。
#   - 任何一步失败：打印原始信封 / 错误，退出非零；不产出空包。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

TIMEOUT=300
EMIT_JSON=0
POSITIONAL=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --timeout) TIMEOUT="${2:?--timeout 需要一个秒数}"; shift 2 ;;
    --json)    EMIT_JSON=1; shift ;;
    *)         POSITIONAL+=("$1"); shift ;;
  esac
done

PROJECT="${POSITIONAL[0]:-}"
OUT_DIR="${POSITIONAL[1]:-}"

if [[ -z "$PROJECT" || -z "$OUT_DIR" ]]; then
  echo "usage: $0 [--timeout N] [--json] <工程.eprj3|工程目录> <输出目录>" >&2
  exit 2
fi
if [[ ! -e "$PROJECT" ]]; then
  echo "ERROR: 工程路径不存在: $PROJECT" >&2
  exit 2
fi

mkdir -p "$OUT_DIR"
PROJECT="$(cd "$(dirname "$PROJECT")" && pwd)/$(basename "$PROJECT")"
OUT_DIR="$(cd "$OUT_DIR" && pwd)"

MISSING=()
CLOSE_OUT=""
CLOSE_OK="false"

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
    CLOSE_OUT="$("$CLI" session close --session "$SESSION_ID" --destroy 2>&1 || true)"
    # 幂等口径：已关闭 / 不存在都算清理完成；关闭原始输出留在 CLOSE_OUT 供 JSON 复核。
    CLOSE_OK="true"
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
echo "invoke: export.js dir=${OUT_DIR}/ timeout=${TIMEOUT}s"
invoke_out="$("$CLI" invoke --session "$SESSION_ID" --ext-uuid eda \
  --code-file "${SCRIPT_DIR}/export.js" \
  --args "$args_json" --timeout "$((TIMEOUT * 1000))")"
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
  MISSING+=("gerber.zip")
else
  mkdir -p "$gerber_dir"
  python3 - "$gerber_zip" "$gerber_dir" <<'PY'
import sys, zipfile
zpath, dest = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(zpath) as zf:
    zf.extractall(dest)
    print("gerber zip entries:", len(zf.namelist()))
PY
fi

# ---------- 5. 关键文件存在性 / 非空校验 ----------
require_file() {
  local rel="$1"
  local full="${OUT_DIR}/${rel}"
  if [[ ! -s "$full" ]]; then
    echo "ERROR: 缺少或为空的生产包文件: $rel" >&2
    MISSING+=("$rel")
  fi
}

require_file "netlist.net"
require_file "pad-truth.json"
require_file "gerber/Gerber_TopLayer.GTL"
require_file "gerber/Drill_PTH_Through.DRL"

emit_json_line() {
  local reason="$1"
  local missing_json close_tail
  missing_json="$(printf '%s\n' "${MISSING[@]:-}" | python3 -c 'import json,sys
items=[l for l in (x.strip() for x in sys.stdin) if l]
print(json.dumps(items, ensure_ascii=False))')"
  close_tail="$(printf '%s' "${CLOSE_OUT:-}" | tail -c 4096)"
  REASON="$reason" MISSING_JSON="$missing_json" CLOSE_TAIL="$close_tail" \
  CLOSE_OK="$CLOSE_OK" OUT_BNAME="$(basename "$OUT_DIR")" \
  python3 -c 'import json,os
print(json.dumps({
  "ok": False,
  "reason": os.environ["REASON"],
  "missing": json.loads(os.environ["MISSING_JSON"]),
  "session_close": {"closed": os.environ["CLOSE_OK"] == "true",
                    "tail": os.environ["CLOSE_TAIL"]},
}, ensure_ascii=False, separators=(",", ":")))'
}

if [[ ${#MISSING[@]} -ne 0 ]]; then
  echo "ERROR: 生产包校验未通过，缺件: ${MISSING[*]}" >&2
  if [[ "$EMIT_JSON" -eq 1 ]]; then
    emit_json_line "missing-files"
  fi
  exit 1
fi

if [[ "$EMIT_JSON" -eq 1 ]]; then
  close_tail="$(printf '%s' "${CLOSE_OUT:-}" | tail -c 4096)"
  CLOSE_TAIL="$close_tail" CLOSE_OK="$CLOSE_OK" OUT_BNAME="$(basename "$OUT_DIR")" \
  python3 -c 'import json,os
print(json.dumps({
  "ok": True,
  "out": os.environ["OUT_BNAME"],
  "session_close": {"closed": os.environ["CLOSE_OK"] == "true",
                    "tail": os.environ["CLOSE_TAIL"]},
}, ensure_ascii=False, separators=(",", ":")))'
else
  echo "export-production: OK -> $OUT_DIR"
fi
