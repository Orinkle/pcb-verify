"""W7 providers 骨架单测。

- MockProvider：规则回放稳定、调用可追溯。
- 真实厂商：无 Key 构造即报错；请求体 / 头构造正确（假 transport 捕获）；
  重试 2 次后抛 ProviderError。不发真实网络请求，不写 Key。
"""

import json
import os
import unittest
from typing import Any, Dict

from providers import MockProvider, ProviderError, get_provider
from providers.deepseek import DeepSeekProvider
from providers.openai_compat import OpenAICompatProvider


class TestMockProvider(unittest.TestCase):
    def test_stable_reply_and_call_record(self) -> None:
        p = MockProvider(reply="ok")
        out = p.complete([{"role": "user", "content": "hi"}], "m-2026-01")
        self.assertEqual(out, "ok")
        self.assertEqual(len(p.calls), 1)
        self.assertEqual(p.calls[0]["model"], "m-2026-01")
        self.assertEqual(p.calls[0]["messages"],
                         [{"role": "user", "content": "hi"}])

    def test_replies_queue_then_repeats_last(self) -> None:
        p = MockProvider(replies=["a", "b"])
        self.assertEqual(p.complete([], "m"), "a")
        self.assertEqual(p.complete([], "m"), "b")
        self.assertEqual(p.complete([], "m"), "b")


class TestMissingKey(unittest.TestCase):
    def setUp(self) -> None:
        self._saved = {
            k: os.environ.pop(k, None)
            for k in ("OPENAI_API_KEY", "DEEPSEEK_API_KEY")
        }

    def tearDown(self) -> None:
        for key, value in self._saved.items():
            if value is not None:
                os.environ[key] = value

    def test_openai_compat_raises_without_key(self) -> None:
        with self.assertRaises(ProviderError):
            OpenAICompatProvider()

    def test_deepseek_raises_without_key(self) -> None:
        with self.assertRaises(ProviderError):
            DeepSeekProvider()

    def test_missing_key_error_does_not_carry_secret(self) -> None:
        try:
            OpenAICompatProvider()
        except ProviderError as exc:
            self.assertNotIn("sk-", str(exc))
        else:
            self.fail("应当抛 ProviderError")


def _fake_transport(captured: Dict[str, Any]) -> Any:
    def transport(url: str, body: bytes, headers: Dict[str, str],
                  timeout: float) -> Dict[str, Any]:
        captured["url"] = url
        captured["body"] = body
        captured["headers"] = headers
        captured["timeout"] = timeout
        return {"choices": [{"message": {"content": "hello"}}]}
    return transport


class TestRequestBuild(unittest.TestCase):
    def test_payload_headers_and_content_extract(self) -> None:
        captured: Dict[str, Any] = {}
        p = OpenAICompatProvider(
            api_key="sk-test-123", transport=_fake_transport(captured))
        out = p.complete(
            [{"role": "user", "content": "hi"}],
            "gpt-x-2026-01", temperature=0.3)
        self.assertEqual(out, "hello")
        self.assertEqual(
            captured["url"],
            "https://api.openai.com/v1/chat/completions")
        payload = json.loads(captured["body"])
        self.assertEqual(payload["model"], "gpt-x-2026-01")
        self.assertEqual(payload["messages"],
                         [{"role": "user", "content": "hi"}])
        self.assertEqual(payload["temperature"], 0.3)
        # Key 不进请求体，不落到序列化文本里。
        self.assertNotIn("api_key", payload)
        self.assertNotIn("sk-test-123", captured["body"].decode("utf-8"))
        self.assertTrue(
            captured["headers"]["Authorization"].startswith("Bearer "))

    def test_deepseek_endpoint_uses_env_key(self) -> None:
        captured: Dict[str, Any] = {}
        os.environ["DEEPSEEK_API_KEY"] = "sk-ds-test"
        try:
            p = DeepSeekProvider(transport=_fake_transport(captured))
            p.complete([], "deepseek-chat-2026-11")
        finally:
            os.environ.pop("DEEPSEEK_API_KEY", None)
        self.assertEqual(
            captured["url"], "https://api.deepseek.com/chat/completions")
        self.assertTrue(
            captured["headers"]["Authorization"].startswith("Bearer sk-ds"))

    def test_retry_then_provider_error(self) -> None:
        calls = {"n": 0}

        def transport(url: str, body: bytes, headers: Dict[str, str],
                      timeout: float) -> Dict[str, Any]:
            calls["n"] += 1
            raise OSError("boom")

        p = OpenAICompatProvider(
            api_key="sk-x", transport=transport, max_retries=2)
        with self.assertRaises(ProviderError):
            p.complete([], "m-2026-01")
        # 首次 + 重试 2 次 = 3 次尝试。
        self.assertEqual(calls["n"], 3)

    def test_malformed_response_raises_provider_error(self) -> None:
        def transport(url: str, body: bytes, headers: Dict[str, str],
                      timeout: float) -> Dict[str, Any]:
            return {"unexpected": True}

        p = OpenAICompatProvider(api_key="sk-x", transport=transport)
        with self.assertRaises(ProviderError):
            p.complete([], "m-2026-01")


class TestFactory(unittest.TestCase):
    def test_mock_factory(self) -> None:
        self.assertIsInstance(get_provider("mock"), MockProvider)

    def test_unknown_provider_raises(self) -> None:
        with self.assertRaises(ProviderError):
            get_provider("nope")


if __name__ == "__main__":
    unittest.main()
