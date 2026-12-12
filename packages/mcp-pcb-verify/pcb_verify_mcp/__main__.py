"""支持 ``python3 -m pcb_verify_mcp`` 启动服务端。"""

from .server import main

if __name__ == "__main__":
    raise SystemExit(main())
