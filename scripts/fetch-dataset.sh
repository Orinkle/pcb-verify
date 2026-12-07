#!/usr/bin/env bash
# fetch-dataset.sh —— PCB 核验数据集取数与清单登记脚本。
#
# 只下载「可直链」样本到缓存目录；需登录 / 受出口合规约束的样本打印手动步骤后正常退出（0），
# 绝不读取或保存任何凭据。下载文件逐个算 sha256，摘要写入缓存目录 manifest.json；
# 大文件与 manifest 本体均留在仓库外/缓存目录，不进 git。
#
# 用法：
#   fetch-dataset.sh [--list] [--only <id>] [--verify] [--cache <dir>]
#
# 选项：
#   --list          列出全部样本与可得性，不下载。
#   --only <id>     只处理指定样本 id。
#   --verify        校验缓存中已有文件的 sha256 与 manifest 记录是否一致。
#   --cache <dir>   缓存目录；默认 $PCB_VERIFY_DATASET_CACHE，否则仓库内 .dataset-cache/。
#
# 退出码：0 成功（含需登录样本的手动提示）；1 哈希不匹配 / 网络重试后仍失败；2 参数错误。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

CACHE="${PCB_VERIFY_DATASET_CACHE:-$REPO_ROOT/.dataset-cache}"
ONLY=""
LIST=0
VERIFY=0

usage() {
  sed -n '2,18p' "$0" >&2
}

# ---------------------------------------------------------------------------
# 样本注册表（TSV）：id <TAB> availability <TAB> url <TAB> license <TAB> manual
# availability: direct（可直链下载）/ cached（本机缓存，环境变量指向）/
#               login（需登录，脚本不代取）/ blocked（合规受限，仅手动步骤）
# ---------------------------------------------------------------------------
REGISTRY=$(cat <<'EOF'
official-294-rev3-4layer	cached	https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai	仓库未声明开源许可（GitHub license=null）；上游工程 commit 84560a02a06ae3804fc7fb548f816f890463e947	生产包在仓库外，由 PCB_VERIFY_OFFICIAL 指向；上游源码可用 codeload tarball 兜底
ai-debugger	login	https://oshwhub.com/course-examples/project_ddnrazxm	平台工程条款以 oshwhub 项目页为准	AI 生成样本；网表可能本身有错，等价性结论需人工复核
gamebox	direct	https://image.lceda.cn/oshwhub/project/attachments/7d3e83c0336d4578828ed050308c2140.zip	课程示例资源包；包内若附 LICENSE 以包内为准	—
ucamco-coldfire	direct	https://www.ucamco.com/files/downloads/file_en/513/gerber-layer-format-x3-kit-dev-coldfire-xilinx_en.zip	Ucamco 官方 Gerber X3 测试文件，供实现验证使用	—
ucamco-stickhub	direct	https://www.ucamco.com/files/downloads/file_en/514/gerber-layer-format-x3-stickhub_en.zip	Ucamco 官方 Gerber X3 测试文件，供实现验证使用	—
ucamco-liion	direct	https://www.ucamco.com/files/downloads/file_en/515/gerber-layer-format-x3-li-ion-charger_en.zip	Ucamco 官方 Gerber X3 测试文件，供实现验证使用	—
beaglebone-black	direct	https://codeload.github.com/beagleboard/BeagleBone-Black/tar.gz/refs/heads/master	仓库无 LICENSE 文件；SRM 标注设计材料 CC-BY-SA 4.0，使用前复核 BeagleBoard 官方条款	—
jetson-tk1	blocked	https://developer.nvidia.com/embedded/downloads	NVIDIA 文档与设计文件受登录与出口合规约束	仅手动步骤；不镜像、不绕过登录
EOF
)

log() { echo "$*"; }
warn() { echo "warn: $*" >&2; }

manifest_load_entry() { # id -> 条目 JSON（无则空串）
  local id="$1"
  [[ -f "$manifest_path" ]] || return 0
  jq -r --arg id "$id" '.[$id] // empty' "$manifest_path" 2>/dev/null || true
}

manifest_update() { # id entry_json
  local id="$1" entry="$2" tmp
  tmp="$(mktemp)"
  if [[ -f "$manifest_path" ]]; then
    jq --arg id "$id" --argjson entry "$entry" '.[$id] = $entry' "$manifest_path" > "$tmp"
  else
    jq -n --arg id "$id" --argjson entry "$entry" '{($id): $entry}' > "$tmp"
  fi
  mv "$tmp" "$manifest_path"
}

# 下载：首次失败后重试 2 次（共 3 次尝试），仍失败如实报错。
http_get() { # url out
  local url="$1" out="$2" attempt
  for attempt in 1 2 3; do
    if curl -fSL --connect-timeout 20 --retry 0 -o "$out" "$url"; then
      return 0
    fi
    warn "下载失败（第 $attempt/3 次）: $url"
    rm -f "$out"
    [[ "$attempt" -lt 3 ]] && sleep 1
  done
  return 1
}

fetch_direct() { # id url license
  local id="$1" url="$2" license="$3"
  local dir target fname recorded existing_hash
  dir="$CACHE/$id"
  mkdir -p "$dir"
  fname="${url##*/}"
  fname="${fname%%\?*}"
  target="$dir/$fname"

  if [[ -f "$target" ]]; then
    existing_hash="$(sha256sum "$target" | awk '{print $1}')"
    recorded="$(jq -r --arg id "$id" --arg name "$fname" \
      '.[$id].files[]? | select(.name==$name) | .sha256' "$manifest_path" 2>/dev/null || true)"
    if [[ -n "$recorded" && "$recorded" == "$existing_hash" ]]; then
      log "skip $id: 已存在且哈希匹配 ($fname)"
      return 0
    fi
    if [[ -n "$recorded" && "$recorded" != "$existing_hash" ]]; then
      echo "ERROR: $id 哈希不匹配: $fname 记录=$recorded 实际=$existing_hash" >&2
      return 1
    fi
  fi

  log "fetch $id: $url"
  http_get "$url" "$target" || { echo "ERROR: 网络失败，已重试 2 次: $url" >&2; return 1; }

  local bytes hash fetched_at entry
  bytes="$(stat -c '%s' "$target")"
  hash="$(sha256sum "$target" | awk '{print $1}')"
  fetched_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  entry="$(jq -n \
    --arg url "$url" --arg license "$license" --arg avail "direct" \
    --arg name "$fname" --argjson bytes "$bytes" --arg sha256 "$hash" \
    --arg fetched_at "$fetched_at" \
    '{url:$url, license:$license, availability:$avail,
      files:[{name:$name, bytes:$bytes, sha256:$sha256, fetched_at:$fetched_at}]}')"
  manifest_update "$id" "$entry"
  log "done $id: ${bytes} B sha256=$hash"
}

verify_cached() { # id
  local id="$1"
  local dir="${PCB_VERIFY_OFFICIAL:-}"
  if [[ -z "$dir" || ! -d "$dir" ]]; then
    log "[$id] cached: 未设置 PCB_VERIFY_OFFICIAL 或目录不存在；生产包在仓库外，"
    log "      需先按 docs/official-board.md 用 lceda-pro 导出，脚本不复制大文件。"
    return 0
  fi
  log "[$id] cached: $dir"
  local entry
  entry="$(jq -n --arg dir "$dir" --arg avail "cached" \
    '{url:"https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai",
      local_path:$dir, availability:$avail,
      note:"生产包与工程在仓库外；清单哈希见 docs/dataset.md 对缓存文件的登记"}')"
  manifest_update "$id" "$entry"
}

print_manual() { # id availability
  local id="$1" avail="$2"
  log "[$id] 可得性=$avail：脚本不代下载、不读取/保存任何凭据。"
  case "$id" in
    ai-debugger)
      cat <<'STEPS'
  手动步骤：
  1. 浏览器打开 https://oshwhub.com/course-examples/project_ddnrazxm （【AI设计】AI远程调试器）。
  2. 如需下载工程/附件，按平台提示登录本人账号；不在脚本、命令行或提交记录中填写账号密码。
  3. 在嘉立创EDA专业版中打开工程，导出 BOM、网表（.enet/.net）、Gerber 与坐标文件，
     放入自建夹具目录后再跑 kernel CLI。该板原理图由 AI 生成，网表可能本身有错，
     等价性结论必须人工复核。
STEPS
      ;;
    jetson-tk1)
      cat <<'STEPS'
  手动步骤：
  1. 访问 https://developer.nvidia.com/embedded/downloads ，产品选择 Jetson TK1。
  2. 按 NVIDIA 要求注册/登录并接受条款；该平台资料可能受出口管制，不做镜像、不绕过登录。
  3. 按需下载原理图 PDF、BOM、RS274x Gerber / Allegro / ODB++ 等；本脚本不保存任何凭据。
  4. 注意：公开可访问的仅部分说明文档；板级生产文件以登录后门户为准。
STEPS
      ;;
    *)
      log "  该样本需人工从来源 URL 获取后登记。"
      ;;
  esac
}

list_samples() {
  printf '%-32s %-10s %s\n' "id" "可得性" "url"
  while IFS=$'\t' read -r id avail url license manual; do
    [[ -z "$id" || "$id" == \#* ]] && continue
    printf '%-32s %-10s %s\n' "$id" "$avail" "$url"
  done <<< "$REGISTRY"
}

verify_all() {
  local rc=0
  while IFS=$'\t' read -r id avail url license manual; do
    [[ -z "$id" || "$id" == \#* ]] && continue
    [[ -n "$ONLY" && "$id" != "$ONLY" ]] && continue
    [[ "$avail" != "direct" ]] && continue
    local entry fname recorded actual target
    entry="$(manifest_load_entry "$id")"
    [[ -z "$entry" ]] && { warn "$id: manifest 无记录，跳过"; continue; }
    fname="$(echo "$entry" | jq -r '.files[0].name')"
    recorded="$(echo "$entry" | jq -r '.files[0].sha256')"
    target="$CACHE/$id/$fname"
    if [[ ! -f "$target" ]]; then
      warn "$id: 缓存文件缺失 $target"; rc=1; continue
    fi
    actual="$(sha256sum "$target" | awk '{print $1}')"
    if [[ "$actual" == "$recorded" ]]; then
      log "OK $id: $fname 哈希一致"
    else
      echo "ERROR $id: 哈希不匹配 记录=$recorded 实际=$actual" >&2
      rc=1
    fi
  done <<< "$REGISTRY"
  return "$rc"
}

# ---- 参数解析 -------------------------------------------------------------
while [[ $# -gt 0 ]]; do
  case "$1" in
    --list) LIST=1 ;;
    --only) ONLY="${2:-}"; shift ;;
    --verify) VERIFY=1 ;;
    --cache) CACHE="${2:-}"; shift ;;
    --help | -h) usage; exit 0 ;;
    *) echo "unknown arg: $1" >&2; usage; exit 2 ;;
  esac
  shift
done

mkdir -p "$CACHE"
manifest_path="$CACHE/manifest.json"

if [[ "$LIST" -eq 1 ]]; then
  list_samples
  exit 0
fi

if [[ "$VERIFY" -eq 1 ]]; then
  verify_all
  exit $?
fi

while IFS=$'\t' read -r id avail url license manual; do
  [[ -z "$id" || "$id" == \#* ]] && continue
  [[ -n "$ONLY" && "$id" != "$ONLY" ]] && continue
  case "$avail" in
    direct) fetch_direct "$id" "$url" "$license" ;;
    cached) verify_cached "$id" ;;
    login | blocked) print_manual "$id" "$avail" ;;
    *) warn "$id: 未知可得性 '$avail'，跳过" ;;
  esac
done <<< "$REGISTRY"
