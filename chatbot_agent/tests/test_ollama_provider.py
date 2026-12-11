import unittest
import json
from unittest.mock import patch

from src.llm_provider import OllamaChatProvider


class FakeResponse:
    status_code = 200
    text = ""

    def raise_for_status(self):
        return None

    def json(self):
        return {
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "function": {
                            "name": "search_products",
                            "arguments": {"query": "vợt control"},
                        }
                    }
                ],
            }
        }


class RecordingAsyncClient:
    instances = []

    def __init__(self, *args, **kwargs):
        self.calls = []
        self.__class__.instances.append(self)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return FakeResponse()


class FakeStreamResponse:
    status_code = 200
    text = ""

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def raise_for_status(self):
        return None

    async def aiter_lines(self):
        for text in ("Xin ", "chào"):
            yield json.dumps(
                {"message": {"role": "assistant", "content": text}, "done": False},
                ensure_ascii=False,
            )
        yield json.dumps({"message": {"role": "assistant", "content": ""}, "done": True})


class StreamingAsyncClient:
    def __init__(self, *args, **kwargs):
        self.request = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def stream(self, method, url, **kwargs):
        self.request = (method, url, kwargs)
        return FakeStreamResponse()


class OllamaProviderTest(unittest.IsolatedAsyncioTestCase):
    async def test_native_tool_call_is_normalized(self):
        RecordingAsyncClient.instances.clear()
        provider = OllamaChatProvider(model="qwen3.5:9b")
        declaration = {
            "name": "search_products",
            "description": "Search",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        }

        with patch("src.llm_provider.httpx.AsyncClient", RecordingAsyncClient):
            response = await provider.generate(
                messages=[{"role": "user", "content": "Tìm vợt"}],
                tools=[declaration],
                temperature=0.3,
                max_output_tokens=256,
            )

        self.assertEqual(response.tool_calls[0].name, "search_products")
        self.assertEqual(response.tool_calls[0].args, {"query": "vợt control"})
        url, request = RecordingAsyncClient.instances[0].calls[0]
        self.assertTrue(url.endswith("/api/chat"))
        self.assertEqual(request["json"]["model"], "qwen3.5:9b")
        self.assertFalse(request["json"]["think"])
        self.assertEqual(
            request["json"]["tools"][0]["function"]["name"], "search_products"
        )

    async def test_streaming_emits_text_chunks_and_returns_complete_response(self):
        provider = OllamaChatProvider(model="qwen3.5:9b")
        chunks = []

        async def on_text(text):
            chunks.append(text)

        with patch("src.llm_provider.httpx.AsyncClient", StreamingAsyncClient):
            response = await provider.generate(
                messages=[{"role": "user", "content": "Xin chào"}],
                tools=[],
                temperature=0.3,
                max_output_tokens=32,
                on_text=on_text,
            )

        self.assertEqual(chunks, ["Xin ", "chào"])
        self.assertEqual(response.text, "Xin chào")


class OllamaWarmupTest(unittest.IsolatedAsyncioTestCase):
    async def test_warmup_uses_same_num_ctx_as_chat(self):
        # Warmup khac num_ctx thi Ollama nap model voi ngu canh khac, va cau hoi
        # dau tien phai nap lai toan bo model (do duoc ~11s tren GTX 1650).
        RecordingAsyncClient.instances.clear()
        provider = OllamaChatProvider(model="qwen3.5:4b")
        with patch("src.llm_provider.httpx.AsyncClient", RecordingAsyncClient):
            await provider.warm_up()
            await provider.generate(
                messages=[{"role": "user", "content": "chào"}],
                tools=[],
                temperature=0.3,
                max_output_tokens=16,
            )

        warm_url, warm = RecordingAsyncClient.instances[0].calls[0]
        _, chat = RecordingAsyncClient.instances[1].calls[0]
        self.assertTrue(warm_url.endswith("/api/generate"))
        self.assertEqual(warm["json"]["options"]["num_ctx"], chat["json"]["options"]["num_ctx"])
        self.assertEqual(warm["json"]["keep_alive"], chat["json"]["keep_alive"])


if __name__ == "__main__":
    unittest.main()
