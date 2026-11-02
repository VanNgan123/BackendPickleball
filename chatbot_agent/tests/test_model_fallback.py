import asyncio
import unittest

from src.llm_provider import LLMProviderError, LLMResponse, ProviderRouter


class FakeProvider:
    def __init__(self, name, result=None, error=None):
        self.name = name
        self.model = f"{name}-model"
        self.result = result
        self.error = error
        self.calls = 0

    async def generate(self, **_kwargs):
        self.calls += 1
        if self.error:
            raise self.error
        return self.result


class ModelFallbackTest(unittest.IsolatedAsyncioTestCase):
    async def test_explicit_provider_fallback_is_used(self):
        primary = FakeProvider(
            "ollama", error=LLMProviderError("offline", code="ollama_unavailable")
        )
        expected = LLMResponse(text="ok", provider="gemini", model="gemini-model")
        fallback = FakeProvider("gemini", result=expected)
        router = ProviderRouter(primary=primary, fallback=fallback)

        response = await router.generate(
            messages=[], tools=[], temperature=0.3, max_output_tokens=128
        )

        self.assertIs(response, expected)
        self.assertEqual(primary.calls, 1)
        self.assertEqual(fallback.calls, 1)

    async def test_no_implicit_cloud_fallback(self):
        primary = FakeProvider(
            "ollama", error=LLMProviderError("offline", code="ollama_unavailable")
        )
        router = ProviderRouter(primary=primary)

        with self.assertRaises(LLMProviderError):
            await router.generate(
                messages=[], tools=[], temperature=0.3, max_output_tokens=128
            )

    async def test_timeout_can_use_explicit_fallback(self):
        primary = FakeProvider("ollama", error=asyncio.TimeoutError())
        fallback = FakeProvider(
            "gemini",
            result=LLMResponse(text="fallback", provider="gemini", model="g"),
        )
        router = ProviderRouter(primary=primary, fallback=fallback)

        response = await router.generate(
            messages=[], tools=[], temperature=0.3, max_output_tokens=128
        )

        self.assertEqual(response.text, "fallback")


if __name__ == "__main__":
    unittest.main()
