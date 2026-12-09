#!/usr/bin/env bash
# M3_missing_via_real 复核脚本。
# 用法：在仓库根目录执行 `bash fixtures/mutants/M3_missing_via_real/verify.sh`；
# 脚本自行定位仓库根。两个入口各跑一遍，输出与 verdict/findings 快照落本包 evidence/。
set -u

PKG_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${PKG_DIR}/../../.." && pwd)"
cd "${REPO_ROOT}"

PKG="fixtures/mutants/M3_missing_via_real"
TRUTH="fixtures/blink/out/netlist.net"
PADTRUTH="fixtures/blink/pad-truth.json"
EPRJ3="fixtures/blink/blink.eprj3"
EV="${PKG_DIR}/evidence"
mkdir -p "${EV}"

echo "== [1/2] six-step runner: python3 -m cli.pcb_verify run =="
python3 -m cli.pcb_verify run \
  --package "${PKG}" --truth "${TRUTH}" --pad-truth "${PADTRUTH}" \
  --out out/p0-real-M3 2>&1 | tee "${EV}/runner.txt"
RC1=${PIPESTATUS[0]}
echo "runner exit=${RC1}"

echo "== [2/2] kernel direct: python3 -m kernel.cli =="
python3 -m kernel.cli \
  --package "${PKG}" --truth "${TRUTH}" --pad-truth "${PADTRUTH}" \
  --eprj3 "${EPRJ3}" --out out/p0-real-M3-kernel 2>&1 | tee "${EV}/kernel.txt"
RC2=${PIPESTATUS[0]}
echo "kernel exit=${RC2}"

# 快照两份 verdict / findings 进 evidence，便于不重跑即可复核。
cp out/p0-real-M3/l0/verdict.json    "${EV}/runner-verdict.json"
cp out/p0-real-M3/l0/findings.json   "${EV}/runner-findings.json"
cp out/p0-real-M3-kernel/verdict.json "${EV}/kernel-verdict.json"
cp out/p0-real-M3-kernel/findings.json "${EV}/kernel-findings.json"

echo "runner exit=${RC1}; kernel exit=${RC2}"
exit "${RC2}"
