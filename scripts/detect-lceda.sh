#!/usr/bin/env bash
# detect-lceda.sh —— 只读探测嘉立创EDA专业版 CLI（包装器优先，不硬编码本机路径）。
#
# 探测顺序：
#   1. 环境变量 $LCEDA_PRO_HOME 下的包装器 / 二进制；
#   2. PATH 上的 lceda / lceda-pro / easyeda-pro；
#   3. 通用常见安装目录（不含任何本机专属绝对路径）。
#
# 本脚本只读：不安装、不启动、不关闭编辑器。探测不到退出码 3 并给下载指引。
#
# 输出（默认）：一行机器可读记录
#   LCEDA_CLI=<path> ok=true|false version=<ver> connected=<true|false>
#
# 用法：
#   detect-lceda.sh [--json]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

emit_json=0
for arg in "$@"; do
  case "$arg" in
    --json) emit_json=1 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

# 收集候选（去重，保序）。
candidates=()
seen=""

add_candidate() {
  local bin="$1"
  [[ -z "$bin" || ! -e "$bin" ]] && return 0
  local resolved
  resolved="$(readlink -f "$bin" 2>/dev/null || printf '%s' "$bin")"
  case "$seen" in
    *"|$resolved|"*) return 0 ;;
  esac
  seen+="|$resolved|"
  candidates+=("$bin")
}

# 1) LCEDA_PRO_HOME
if [[ -n "${LCEDA_PRO_HOME:-}" ]]; then
  for name in lceda lceda-pro easyeda-pro; do
    add_candidate "${LCEDA_PRO_HOME}/${name}"
    add_candidate "${LCEDA_PRO_HOME}/bin/${name}"
  done
fi

# 2) PATH
for name in lceda lceda-pro easyeda-pro; do
  if command -v "$name" >/dev/null 2>&1; then
    add_candidate "$(command -v "$name")"
  fi
done

# 3) 通用常见安装目录（跨平台，不含本机路径）
common_bases=(
  "${HOME}/.local/bin"
  "/usr/local/bin"
  "/opt/lceda-pro/bin"
  "/opt/easyeda-pro/bin"
  "/opt/lceda-pro"
  "/opt/easyeda-pro"
  "${HOME}/Applications"
  "/Applications"
  "${HOME}/.local/share/lceda-pro"
)
for base in "${common_bases[@]}"; do
  for name in lceda lceda-pro easyeda-pro; do
    add_candidate "${base}/${name}"
  done
done

# 清掉会让 Electron 误当 Node 启动的环境变量（与官方包装器同口径），
# 避免直跑二进制时 doctor 报 "Cannot find module .../doctor"。
clean_env=(env -u ELECTRON_RUN_AS_NODE -u LCEDA_RUN_AS_NODE -u LCEDA_CLI_CTX -u NODE_OPTIONS)

probe() {
  local cli="$1"
  # doctor：不要求编辑器已打开，只探测 CLI 本体与桥接身份。
  local envelope
  if ! envelope="$("${clean_env[@]}" "$cli" doctor 2>/dev/null)"; then
    return 1
  fi
  [[ -n "$envelope" ]] || return 1
  printf '%s' "$envelope"
}

extract() {
  # 从 doctor 信封 / --help 头里提取字段；python3 标准库解析 JSON。
  local envelope="$1" cli="$2"
  local help_head=""
  if help_head="$("${clean_env[@]}" "$cli" --help 2>/dev/null | head -1)"; then
    :
  fi
  HELP_HEAD="$help_head" ENVELOPE="$envelope" python3 - <<'PY'
import json, os, re, sys

envelope = os.environ.get("ENVELOPE", "")
help_head = os.environ.get("HELP_HEAD", "")
ok = False
connected = None
bridge = None
try:
    data = json.loads(envelope)
    ok = bool(data.get("ok"))
    value = data.get("value") or {}
    connected = value.get("connected")
    bridge = value.get("bridgeVersion")
except Exception:
    ok = False

version = bridge or ""
m = re.search(r"(\d+\.\d+\.\d+(?:\.[0-9a-zA-Z]+)?)", help_head)
if m:
    version = m.group(1)

print("ok=%s" % ("true" if ok else "false"))
print("connected=%s" % ("true" if connected is True else ("false" if connected is False else "null")))
print("version=%s" % (version or "unknown"))
PY
}

for cli in "${candidates[@]:-}"; do
  [[ -n "$cli" ]] || continue
  envelope="$(probe "$cli")" || continue
  fields="$(extract "$envelope" "$cli")"
  ok="$(printf '%s' "$fields" | sed -n 's/^ok=\(.*\)$/\1/p')"
  connected="$(printf '%s' "$fields" | sed -n 's/^connected=\(.*\)$/\1/p')"
  version="$(printf '%s' "$fields" | sed -n 's/^version=\(.*\)$/\1/p')"
  if [[ "$ok" == "true" ]]; then
    if [[ "$emit_json" -eq 1 ]]; then
      python3 -c 'import json,os; print(json.dumps({"cli":os.environ["CLI"],"ok":True,"version":os.environ["VER"],"connected":os.environ["CONN"]}))' \
        CLI="$cli" VER="$version" CONN="$connected"
    else
      printf 'LCEDA_CLI=%s ok=true version=%s connected=%s\n' "$cli" "$version" "$connected"
    fi
    exit 0
  fi
  # 候选存在但 doctor 信封 ok=false：记录后继续试下一个。
  last_error="$envelope"
done

# 未找到可用 CLI。
cat >&2 <<'GUIDE'
lceda CLI 未探测到可用安装。

处置：
  1. 安装嘉立创EDA专业版桌面客户端 v4.1.70+（国内版 lceda.cn，国际版 easyeda.com）；
     浏览器版不支持 CLI。本脚本不自动安装客户端。
  2. 若已安装但不在 PATH：把安装目录写入环境变量 LCEDA_PRO_HOME 后重试。
  3. 直跑二进制若报 "Cannot find module .../doctor"，请使用清掉
     ELECTRON_RUN_AS_NODE / LCEDA_RUN_AS_NODE / LCEDA_CLI_CTX / NODE_OPTIONS 的包装器。
GUIDE

if [[ "${emit_json}" -eq 1 ]]; then
  printf '{"ok":false,"reason":"cli-not-found"}\n'
else
  printf 'LCEDA_CLI= ok=false reason=cli-not-found\n'
fi
exit 3
