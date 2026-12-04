"""providers/base.py —— 模型适配层抽象与无 Key 环境可用的 MockProvider。

``Provider`` 只暴露一个 ``complete`` 接口；具体厂商（DeepSeek / OpenAI 兼容）
在 ``providers/`` 下实现。``MockProvider`` 按规则回放，供单测与无 Key 环境使用，
不触网、不读环境变量。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class ProviderError(Exception):
    """厂商适配层错误：缺 Key / 请求失败 / 响应缺字段 / 重试耗尽。

    异常消息不携带 API Key（Key 只留在请求头，不落日志、不进报错文本）。
    """


class Provider(ABC):
    """模型厂商抽象基类。"""

    name: str = "base"

    @abstractmethod
    def complete(
        self,
        messages: List[Dict[str, str]],
        model: str,
        **kwargs: Any,
    ) -> str:
        """发送对话消息，返回模型文本。

        ``messages`` 形如 ``[{"role": "user", "content": "..."}]``；
        ``kwargs`` 透传采样参数（temperature 等），不写死在接口里。
        """


class MockProvider(Provider):
    """按规则回放的假厂商：供测试与无 Key 环境使用。

    - ``replies`` 为列表时逐次弹出，耗尽后重复最后一条；
    - 否则固定返回 ``reply`` 文本；
    - 每次调用记入 ``calls``，便于断言请求形状（messages / model / kwargs）。
    """

    name = "mock"

    def __init__(
        self,
        reply: str = "mock ok",
        replies: Optional[List[str]] = None,
    ) -> None:
        self._replies: Optional[List[str]] = list(replies) if replies else None
        self._reply = reply
        self.calls: List[Dict[str, Any]] = []

    def complete(
        self,
        messages: List[Dict[str, str]],
        model: str,
        **kwargs: Any,
    ) -> str:
        self.calls.append({
            "messages": list(messages),
            "model": model,
            "kwargs": dict(kwargs),
        })
        if self._replies:
            if len(self._replies) > 1:
                return self._replies.pop(0)
            return self._replies[0]
        return self._reply
