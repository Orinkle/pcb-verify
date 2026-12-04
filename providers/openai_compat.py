"""OpenAI 兼容 ``/chat/completions`` 适配（标准库 urllib，不引第三方 SDK）。

- API Key 只从环境变量（或显式参数）读取；构造时缺失即抛 :class:`ProviderError`，
  不内置默认 Key，Key 不进日志、不进异常消息。
- 超时与重试：默认 30s 超时、失败重试 2 次（共 3 次尝试）。
- 测试可注入 ``transport`` 假传输层，不发真实网络请求。
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Optional

from providers.base import Provider, ProviderError

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_TIMEOUT = 30.0
DEFAULT_RETRIES = 2

Transport = Callable[[str, bytes, Dict[str, str], float], Dict[str, Any]]


class OpenAICompatProvider(Provider):
    """通用 OpenAI 兼容接口适配。"""

    name = "openai_compat"

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_BASE_URL,
        api_key: Optional[str] = None,
        env_var: str = "OPENAI_API_KEY",
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_RETRIES,
        transport: Optional[Transport] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self._transport = transport
        key = api_key if api_key is not None else os.environ.get(env_var)
        if not key:
            raise ProviderError(
                f"缺少环境变量 {env_var}：未配置 API Key，拒绝构造 provider")
        self._api_key = key

    def build_request(
        self,
        messages: List[Dict[str, str]],
        model: str,
        **kwargs: Any,
    ) -> tuple[str, Dict[str, Any], Dict[str, str]]:
        """构造请求三元组 ``(url, payload, headers)``，供测试断言请求形状。"""
        payload: Dict[str, Any] = {"model": model, "messages": messages}
        payload.update(kwargs)
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }
        url = f"{self.base_url}/chat/completions"
        return url, payload, headers

    def complete(
        self,
        messages: List[Dict[str, str]],
        model: str,
        **kwargs: Any,
    ) -> str:
        url, payload, headers = self.build_request(messages, model, **kwargs)
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        last_error: Optional[Exception] = None

        for attempt in range(self.max_retries + 1):
            try:
                if self._transport is not None:
                    data = self._transport(url, body, headers, self.timeout)
                else:
                    request = urllib.request.Request(
                        url, data=body, headers=headers, method="POST")
                    with urllib.request.urlopen(request, timeout=self.timeout) as resp:
                        raw = resp.read()
                    data = json.loads(raw.decode("utf-8"))
                return self._extract_content(data)
            except (
                ProviderError,
                urllib.error.URLError,
                TimeoutError,
                OSError,
                KeyError,
                IndexError,
                TypeError,
                json.JSONDecodeError,
            ) as exc:
                last_error = exc
                if attempt < self.max_retries:
                    time.sleep(0)  # 不做指数退避；测试由注入 transport 控制
                    continue

        raise ProviderError(
            f"请求 {self.name} 失败，重试 {self.max_retries} 次后仍未成功："
            f"{type(last_error).__name__}")

    @staticmethod
    def _extract_content(data: Any) -> str:
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"响应缺少 choices[0].message.content：{exc}")
