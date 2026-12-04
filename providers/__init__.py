"""providers/ —— 多厂商模型适配层骨架。

``get_provider(name)`` 工厂按名返回 provider 实例：

- ``mock``：``MockProvider``，规则回放，供测试与无 Key 环境；
- ``deepseek``：DeepSeek 兼容接口，Key 取 ``DEEPSEEK_API_KEY``；
- ``openai_compat``：通用 OpenAI 兼容接口，Key 取 ``OPENAI_API_KEY``。

真实调用只发生在宿主环境配置了 Key 之后；本仓库测试一律走 ``mock`` 或注入
假 transport，不触网、不写 Key。
"""

from providers.base import MockProvider, Provider, ProviderError
from providers.openai_compat import OpenAICompatProvider
from providers.deepseek import DeepSeekProvider

__all__ = [
    "Provider",
    "ProviderError",
    "MockProvider",
    "OpenAICompatProvider",
    "DeepSeekProvider",
    "get_provider",
]


def get_provider(name: str, **kwargs: object) -> Provider:
    """按名构造 provider；未知名抛 :class:`ProviderError`。"""
    if name == "mock":
        return MockProvider(**kwargs)  # type: ignore[arg-type]
    if name == "deepseek":
        return DeepSeekProvider(**kwargs)  # type: ignore[arg-type]
    if name == "openai_compat":
        return OpenAICompatProvider(**kwargs)  # type: ignore[arg-type]
    raise ProviderError(
        f"未知 provider: {name!r}（支持 mock / deepseek / openai_compat）")
