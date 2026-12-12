#!/usr/bin/env python3
"""MCP stdio 冒烟测试。

启动 server 子进程，依次走：

1. ``initialize``：校验 JSON-RPC 信封合法（``jsonrpc=2.0``、id 回显、无 error）；
2. ``notifications/initialized``：通知，无响应；
3. ``tools/list``：返回 ≥3 个工具，工具名集合与 ``packages/capabilities.json``
   完全一致；
4. ``tools/call`` 调 ``pcb_verify_doctor``：返回可解析 JSON 且含 ``ok`` 字段。

任一断言失败即非零退出。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
# packages/mcp-pcb-verify/tests/mcp_smoke.py -> 仓库根。
REPO_ROOT = HERE.parents[3]
MCP_PKG_DIR = REPO_ROOT / "packages" / "mcp-pcb-verify"


def _read_message(proc: subprocess.Popen) -> dict:
    line = proc.stdout.readline()
    if not line:
        raise AssertionError("服务端提前关闭了 stdout（无响应）。")
    return json.loads(line)


def _assert_envelope(resp: dict, expected_id: int) -> None:
    assert resp.get("jsonrpc") == "2.0", f"非法 jsonrpc 字段：{resp}"
    assert resp.get("id") == expected_id, f"id 未回显：{resp}"
    assert "error" not in resp, f"响应带 error：{resp}"
    assert "result" in resp, f"响应缺 result：{resp}"


def main() -> int:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(REPO_ROOT), str(MCP_PKG_DIR), env.get("PYTHONPATH", "")]
    )

    proc = subprocess.Popen(
        [sys.executable, "-m", "pcb_verify_mcp"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )

    def send(obj: dict) -> None:
        proc.stdin.write(json.dumps(obj) + "\n")
        proc.stdin.flush()

    # 1. initialize
    send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    resp = _read_message(proc)
    _assert_envelope(resp, 1)
    assert resp["result"].get("protocolVersion"), f"缺 protocolVersion：{resp}"
    assert "serverInfo" in resp["result"], f"缺 serverInfo：{resp}"

    # 2. notifications/initialized（通知，不回包）。
    send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    # 3. tools/list
    send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    resp = _read_message(proc)
    _assert_envelope(resp, 2)
    tools = resp["result"]["tools"]
    assert len(tools) >= 3, f"工具数量不足：{tools}"

    caps = json.loads(
        (REPO_ROOT / "packages" / "capabilities.json").read_text(encoding="utf-8")
    )
    expected_names = {t["name"] for t in caps["tools"]}
    actual_names = {t["name"] for t in tools}
    assert actual_names == expected_names, (
        f"工具名集合不一致：actual={actual_names} expected={expected_names}"
    )

    # 4. tools/call -> doctor
    send(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "pcb_verify_doctor", "arguments": {}},
        }
    )
    resp = _read_message(proc)
    _assert_envelope(resp, 3)
    assert resp["result"].get("isError") is False, f"doctor 返回 isError：{resp}"
    text = resp["result"]["content"][0]["text"]
    doc = json.loads(text)
    assert "ok" in doc, f"doctor 返回缺 ok 字段：{doc}"

    proc.terminate()
    print(f"MCP smoke OK: tools={len(tools)} doctor.ok={doc['ok']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
