"""DeepSeek 适配：OpenAI 兼容接口，Key 取自 ``DEEPSEEK_API_KEY``。"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional

from providers.openai_compat import OpenAICompatProvider, Transport

DEEPSEEK_BASE_URL = "https://api.deepseek.com"


class DeepSeekProvider(OpenAICompatProvider):
    """DeepSeek Chat / Reasoner 兼容接口。"""

    name = "deepseek"

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        timeout: float = 30.0,
        max_retries: int = 2,
        transport: Optional[Transport] = None,
    ) -> None:
        super().__init__(
            base_url=DEEPSEEK_BASE_URL,
            api_key=api_key,
            env_var="DEEPSEEK_API_KEY",
            timeout=timeout,
            max_retries=max_retries,
            transport=transport,
        )
