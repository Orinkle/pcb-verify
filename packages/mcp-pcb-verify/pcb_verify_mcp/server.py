"""MCP stdio 服务端（JSON-RPC 2.0，换行分隔，无 Content-Length 头）。

设计口径：

- 工具名、标签、参数 schema 全部从 ``capabilities.json``（契约单一来源）读取，
  本文件不另抄一份字面量；避免与 Pi 扩展 / DSH 插件漂移。
- 引擎调用优先进程内 ``cli.api.dispatch``（同仓库同环境）；import 失败时
  回落子进程 ``pcb-verify-api``（``stdin-json-v1``）。
- 传输：stdin 每行一个 JSON-RPC 请求；stdout 每行一个 JSON-RPC 响应；
  通知（``notifications/*``）不回包。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "pcb-verify-mcp"
SERVER_VERSION = "0.1.0"

# ---- 契约加载 -------------------------------------------------------------


def _capabilities_path() -> Path:
    """定位 capabilities.json。

    顺序：环境变量 -> 随包 bundled 副本 -> 仓库内 ``packages/capabilities.json``。
    """
    env = os.environ.get("PCB_VERIFY_CAPABILITIES")
    if env:
        return Path(env)
    bundled = Path(__file__).with_name("capabilities.json")
    if bundled.is_file():
        return bundled
    here = Path(__file__).resolve()
    for parent in here.parents:
        cand = parent / "packages" / "capabilities.json"
        if cand.is_file():
            return cand
    return bundled


def load_capabilities() -> Dict[str, Any]:
    path = _capabilities_path()
    return json.loads(path.read_text(encoding="utf-8"))


def _tool_index(caps: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    return {tool["name"]: tool for tool in caps["tools"]}


# ---- 引擎调用 -------------------------------------------------------------


class EngineError(Exception):
    """引擎调用失败（进程内异常或子进程非零退出）。"""


def _invoke_engine(tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    caps = load_capabilities()
    index = _tool_index(caps)
    if tool_name not in index:
        raise EngineError(f"未知工具：{tool_name}")
    subcommand = index[tool_name]["cli"]["subcommand"][0]

    try:
        from cli.api import dispatch
    except ImportError:
        dispatch = None

    if dispatch is not None:
        try:
            return dispatch(subcommand, arguments or {})
        except Exception as exc:  # noqa: BLE001 —— 汇总为引擎错误回包
            raise EngineError(
                f"{type(exc).__name__}: {exc}"
            ) from exc

    # 回落：子进程 ``pcb-verify-api <subcommand>``，stdin 传参数 JSON。
    timeout = (arguments or {}).get("timeout_s", 120)
    try:
        proc = subprocess.run(
            ["pcb-verify-api", subcommand],
            input=json.dumps(arguments or {}),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise EngineError(f"引擎子进程调用失败：{exc}") from exc

    payload: Dict[str, Any] = {}
    if proc.stdout.strip():
        try:
            payload = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise EngineError(f"引擎 stdout 不是合法 JSON：{exc}") from exc
    if proc.returncode != 0:
        err = payload.get("error") or {
            "code": "engine_error",
            "message": proc.stderr.strip() or "引擎子进程非零退出。",
        }
        raise EngineError(f"{err.get('code')}: {err.get('message')}")
    return payload


# ---- JSON-RPC 处理 ---------------------------------------------------------


class RpcError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _tools_list() -> Dict[str, Any]:
    caps = load_capabilities()
    tools: List[Dict[str, Any]] = []
    for tool in caps["tools"]:
        tools.append(
            {
                "name": tool["name"],
                "label": tool.get("label", tool["name"]),
                "description": tool.get("summary", ""),
                "inputSchema": tool["params"],
            }
        )
    return {"tools": tools}


def _handle_call(params: Dict[str, Any]) -> Dict[str, Any]:
    name = params.get("name")
    arguments = params.get("arguments") or {}
    try:
        result = _invoke_engine(name, arguments)
        return {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(result, ensure_ascii=False, indent=2),
                }
            ],
            "isError": False,
        }
    except EngineError as exc:
        return {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(
                        {"error": {"code": "engine_error", "message": str(exc)}},
                        ensure_ascii=False,
                    ),
                }
            ],
            "isError": True,
        }


def _handle(msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    method = msg.get("method")

    if method == "initialize":
        return {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        }
    if method == "notifications/initialized":
        return None
    if method == "ping":
        return {}
    if method == "tools/list":
        return _tools_list()
    if method == "tools/call":
        return _handle_call(msg.get("params") or {})

    raise RpcError(-32601, f"Method not found: {method}")


def _respond(msg: Dict[str, Any], result: Any = None,
             error: Optional[Dict[str, Any]] = None) -> None:
    body: Dict[str, Any] = {"jsonrpc": "2.0", "id": msg.get("id")}
    if error is not None:
        body["error"] = error
    else:
        body["result"] = result
    sys.stdout.write(json.dumps(body, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            sys.stdout.write(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32700, "message": "Parse error"},
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            sys.stdout.flush()
            continue
        if not isinstance(msg, dict):
            continue

        method = msg.get("method")
        # 通知没有 id，按协议不回包。
        if isinstance(method, str) and method.startswith("notifications/"):
            continue

        try:
            result = _handle(msg)
            if result is not None:
                _respond(msg, result=result)
        except RpcError as exc:
            _respond(msg, error={"code": exc.code, "message": exc.message})
        except Exception as exc:  # noqa: BLE001 —— 兜底 RPC 内部错误
            _respond(
                msg,
                error={
                    "code": -32603,
                    "message": f"Internal error: {type(exc).__name__}: {exc}",
                },
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
