"""tools.jlc —— JLCEDA 专业版 CLI（``lceda-pro``）适配层。

只依赖 Python 标准库 + ``subprocess``；所有子命令输出单行 JSON 信封，
错误同样走 JSON 并以非 0 退出码结束。

子命令见 :mod:`tools.jlc.cli`：``probe / open / export / close /
inspect-eprj3 / coverage``。
"""

__version__ = "0.1.0"
