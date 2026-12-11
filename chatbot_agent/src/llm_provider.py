"""Provider adapters that expose one tool-calling contract to the Agent."""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

import httpx

from src.config import (
    GEMINI_API_KEY,
    GEMINI_CHAT_FALLBACK_MODELS,
    GEMINI_CHAT_MODEL,
    LLM_FALLBACK_PROVIDER,
    LLM_PROVIDER,
    MODEL_TIMEOUT_SECONDS,
    OLLAMA_BASE_URL,
    OLLAMA_CHAT_FALLBACK_MODELS,
    OLLAMA_CHAT_MODEL,
    OLLAMA_KEEP_ALIVE,
    OLLAMA_NUM_CTX,
    OLLAMA_THINK,
)

logger = logging.getLogger(__name__)
TextCallback = Callable[[str], Awaitable[None]]


class LLMProviderError(RuntimeError):
    """A provider failure with a safe, user-facing explanation."""

    def __init__(self, message: str, *, code: str = "provider_error") -> None:
        super().__init__(message)
        self.code = code


@dataclass(slots=True)
class ToolCall:
    name: str
    args: dict[str, Any]
    call_id: str


@dataclass(slots=True)
class LLMResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    assistant_message: dict[str, Any] = field(default_factory=dict)
    blocked_message: str | None = None
    provider: str = ""
    model: str = ""


class ChatProvider(Protocol):
    name: str
    model: str

    async def generate(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        temperature: float,
        max_output_tokens: int,
        on_text: TextCallback | None = None,
    ) -> LLMResponse: ...


def _tool_schema(declaration: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": declaration["name"],
            "description": declaration.get("description", ""),
            "parameters": declaration.get("parameters", {"type": "object"}),
        },
    }


def _normalize_arguments(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            logger.warning("Model returned invalid JSON tool arguments.")
    return {}


def tool_result_message(call: ToolCall, result: Any) -> dict[str, Any]:
    return {
        "role": "tool",
        "name": call.name,
        "tool_call_id": call.call_id,
        "content": json.dumps(result, ensure_ascii=False, default=str),
    }


class OllamaChatProvider:
    name = "ollama"

    def __init__(self, model: str = OLLAMA_CHAT_MODEL) -> None:
        if not model:
            raise LLMProviderError("OLLAMA_CHAT_MODEL không được để trống.", code="config")
        self.model = model

    async def warm_up(self) -> None:
        # Phai cung num_ctx voi luc chat. Thieu num_ctx thi Ollama nap model voi
        # ngu canh mac dinh (4096), roi cau hoi dau tien phai nap lai voi 8192
        # (do duoc ~11s). Voi --reload, moi lan sua file .py la mat them lan nay.
        payload = {
            "model": self.model,
            "keep_alive": OLLAMA_KEEP_ALIVE,
            "stream": False,
            "options": {"num_ctx": OLLAMA_NUM_CTX},
        }
        try:
            async with httpx.AsyncClient(timeout=MODEL_TIMEOUT_SECONDS) as client:
                response = await client.post(
                    f"{OLLAMA_BASE_URL}/api/generate", json=payload
                )
                response.raise_for_status()
        except httpx.RequestError as exc:
            raise LLMProviderError(
                f"Không thể nạp trước model Ollama: {exc}",
                code="ollama_unavailable",
            ) from exc

    async def _generate_model(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        temperature: float,
        max_output_tokens: int,
        on_text: TextCallback | None = None,
    ) -> LLMResponse:
        payload = {
            "model": model,
            "messages": messages,
            "tools": [_tool_schema(tool) for tool in tools],
            "stream": on_text is not None,
            "think": OLLAMA_THINK,
            "keep_alive": OLLAMA_KEEP_ALIVE,
            "options": {
                "temperature": temperature,
                "num_predict": max_output_tokens,
                "num_ctx": OLLAMA_NUM_CTX,
            },
        }

        try:
            async with httpx.AsyncClient(timeout=MODEL_TIMEOUT_SECONDS) as client:
                if on_text is None:
                    response = await client.post(f"{OLLAMA_BASE_URL}/api/chat", json=payload)
                    response.raise_for_status()
                    payload_out = response.json()
                else:
                    payload_out = {"message": {"content": "", "tool_calls": []}}
                    async with client.stream(
                        "POST", f"{OLLAMA_BASE_URL}/api/chat", json=payload
                    ) as response:
                        response.raise_for_status()
                        async for line in response.aiter_lines():
                            if not line.strip():
                                continue
                            chunk = json.loads(line)
                            chunk_message = chunk.get("message") or {}
                            text = str(chunk_message.get("content") or "")
                            if text:
                                payload_out["message"]["content"] += text
                                await on_text(text)
                            tool_calls = chunk_message.get("tool_calls") or []
                            if tool_calls:
                                payload_out["message"]["tool_calls"].extend(tool_calls)
        except httpx.TimeoutException as exc:
            raise asyncio.TimeoutError from exc
        except httpx.ConnectError as exc:
            raise LLMProviderError(
                "Không kết nối được Ollama. Hãy mở Ollama rồi chạy `ollama serve` nếu dịch vụ chưa hoạt động.",
                code="ollama_unavailable",
            ) from exc
        except httpx.RequestError as exc:
            raise LLMProviderError(
                f"Lỗi kết nối Ollama: {exc}", code="ollama_unavailable"
            ) from exc
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:500]
            if exc.response.status_code == 404 or "not found" in detail.lower():
                raise LLMProviderError(
                    f"Ollama chưa có model {model}. Hãy chạy `ollama pull {model}`.",
                    code="model_missing",
                ) from exc
            raise LLMProviderError(
                f"Ollama từ chối yêu cầu ({exc.response.status_code}): {detail}",
                code="ollama_http_error",
            ) from exc
        except (json.JSONDecodeError, ValueError) as exc:
            raise LLMProviderError(
                "Ollama trả về dữ liệu stream không hợp lệ.", code="invalid_response"
            ) from exc

        try:
            message = payload_out.get("message") or {}
        except (ValueError, AttributeError) as exc:
            raise LLMProviderError(
                "Ollama trả về dữ liệu không hợp lệ.", code="invalid_response"
            ) from exc

        tool_calls: list[ToolCall] = []
        for index, raw_call in enumerate(message.get("tool_calls") or []):
            function = raw_call.get("function") or {}
            name = str(function.get("name") or "").strip()
            if not name:
                continue
            tool_calls.append(
                ToolCall(
                    name=name,
                    args=_normalize_arguments(function.get("arguments")),
                    call_id=str(raw_call.get("id") or f"ollama-{index}"),
                )
            )

        assistant_message = {
            "role": "assistant",
            "content": str(message.get("content") or ""),
        }
        if tool_calls:
            assistant_message["tool_calls"] = [
                {
                    "id": call.call_id,
                    "type": "function",
                    "function": {"name": call.name, "arguments": call.args},
                }
                for call in tool_calls
            ]

        return LLMResponse(
            text=assistant_message["content"],
            tool_calls=tool_calls,
            assistant_message=assistant_message,
            provider=self.name,
            model=model,
        )

    async def generate(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        temperature: float,
        max_output_tokens: int,
        on_text: TextCallback | None = None,
    ) -> LLMResponse:
        last_error: Exception | None = None
        models = list(dict.fromkeys([self.model, *OLLAMA_CHAT_FALLBACK_MODELS]))
        for model in models:
            try:
                return await self._generate_model(
                    model=model,
                    messages=messages,
                    tools=tools,
                    temperature=temperature,
                    max_output_tokens=max_output_tokens,
                    on_text=on_text,
                )
            except (LLMProviderError, asyncio.TimeoutError) as exc:
                last_error = exc
                logger.warning("Ollama model %s failed: %s", model, exc)
        if last_error:
            raise last_error
        raise LLMProviderError("Không có model Ollama để gọi.", code="config")


class GeminiChatProvider:
    name = "gemini"

    def __init__(self, model: str = GEMINI_CHAT_MODEL) -> None:
        if not GEMINI_API_KEY:
            raise LLMProviderError(
                "Muốn dùng Gemini, hãy cấu hình API_KEY_CHAT trong chatbot_agent/.env.",
                code="missing_api_key",
            )
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise LLMProviderError(
                "Thiếu google-genai. Hãy chạy `pip install -r requirements.txt`.",
                code="missing_dependency",
            ) from exc

        self.model = model
        self._types = types
        self._client = genai.Client(api_key=GEMINI_API_KEY)

    async def warm_up(self) -> None:
        return None

    def _contents(self, messages: list[dict[str, Any]]) -> list[Any]:
        types = self._types
        contents: list[Any] = []
        pending_tool_parts: list[Any] = []

        def flush_tools() -> None:
            nonlocal pending_tool_parts
            if pending_tool_parts:
                contents.append(types.Content(role="user", parts=pending_tool_parts))
                pending_tool_parts = []

        for message in messages:
            role = message.get("role")
            if role == "system":
                continue
            if role == "tool":
                try:
                    result = json.loads(message.get("content") or "{}")
                except json.JSONDecodeError:
                    result = {"result": message.get("content", "")}
                if not isinstance(result, dict):
                    result = {"result": result}
                pending_tool_parts.append(
                    types.Part(
                        function_response=types.FunctionResponse(
                            name=message.get("name", "tool"), response=result
                        )
                    )
                )
                continue

            flush_tools()
            gemini_role = "model" if role == "assistant" else "user"
            parts: list[Any] = []
            message_text = str(message.get("content") or "")
            if message_text:
                parts.append(types.Part(text=message_text))
            for raw_call in message.get("tool_calls") or []:
                function = raw_call.get("function") or {}
                parts.append(
                    types.Part(
                        function_call=types.FunctionCall(
                            name=function.get("name", ""),
                            args=_normalize_arguments(function.get("arguments")),
                        )
                    )
                )
            if parts:
                contents.append(types.Content(role=gemini_role, parts=parts))

        flush_tools()
        return contents

    def _blocked_message(self, response: Any) -> str | None:
        prompt_feedback = getattr(response, "prompt_feedback", None)
        if getattr(prompt_feedback, "block_reason", None):
            return (
                "Mình chưa thể trả lời nguyên văn yêu cầu này. Bạn hãy diễn đạt lại theo hướng "
                "tư vấn sản phẩm, kiến thức Pickleball, giỏ hàng hoặc đơn hàng của bạn."
            )
        candidates = getattr(response, "candidates", None) or []
        if candidates:
            finish_text = str(getattr(candidates[0], "finish_reason", "")).upper()
            if any(value in finish_text for value in ("SAFETY", "RECITATION", "PROHIBITED")):
                return "Mình chưa thể trả lời nội dung đó theo cách hiện tại. Bạn hãy hỏi lại cụ thể hơn."
        return None

    async def _generate_model(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        temperature: float,
        max_output_tokens: int,
        on_text: TextCallback | None = None,
    ) -> LLMResponse:
        types = self._types
        function_declarations = [
            types.FunctionDeclaration(
                name=tool["name"],
                description=tool.get("description", ""),
                parameters=tool.get("parameters"),
            )
            for tool in tools
        ]
        system_instruction = next(
            (
                str(message.get("content") or "")
                for message in messages
                if message.get("role") == "system"
            ),
            "",
        )
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=[types.Tool(function_declarations=function_declarations)],
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )
        try:
            response = await asyncio.wait_for(
                self._client.aio.models.generate_content(
                    model=model,
                    contents=self._contents(messages),
                    config=config,
                ),
                timeout=MODEL_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            raise
        except Exception as exc:  # google-genai is optional at import time
            error_text = str(exc).upper()
            code = (
                "quota"
                if any(key in error_text for key in ("429", "QUOTA", "RESOURCE_EXHAUSTED"))
                else "gemini_error"
            )
            raise LLMProviderError(f"Gemini không xử lý được yêu cầu: {exc}", code=code) from exc

        blocked = self._blocked_message(response)
        candidates = getattr(response, "candidates", None) or []
        if not candidates or not getattr(candidates[0], "content", None):
            return LLMResponse(
                blocked_message=blocked,
                provider=self.name,
                model=model,
                assistant_message={"role": "assistant", "content": ""},
            )

        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []
        for index, part in enumerate(candidates[0].content.parts or []):
            if getattr(part, "text", None):
                text_parts.append(part.text)
            function_call = getattr(part, "function_call", None)
            if function_call is not None:
                tool_calls.append(
                    ToolCall(
                        name=function_call.name,
                        args=dict(function_call.args or {}),
                        call_id=f"gemini-{index}",
                    )
                )

        final_text = "".join(text_parts)
        if on_text is not None and final_text:
            await on_text(final_text)
        assistant_message: dict[str, Any] = {"role": "assistant", "content": final_text}
        if tool_calls:
            assistant_message["tool_calls"] = [
                {
                    "id": call.call_id,
                    "type": "function",
                    "function": {"name": call.name, "arguments": call.args},
                }
                for call in tool_calls
            ]
        return LLMResponse(
            text=final_text,
            tool_calls=tool_calls,
            assistant_message=assistant_message,
            blocked_message=blocked,
            provider=self.name,
            model=model,
        )

    async def generate(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        temperature: float,
        max_output_tokens: int,
        on_text: TextCallback | None = None,
    ) -> LLMResponse:
        last_error: Exception | None = None
        models = list(dict.fromkeys([self.model, *GEMINI_CHAT_FALLBACK_MODELS]))
        for model in models:
            try:
                return await self._generate_model(
                    model=model,
                    messages=messages,
                    tools=tools,
                    temperature=temperature,
                    max_output_tokens=max_output_tokens,
                    on_text=on_text,
                )
            except (LLMProviderError, asyncio.TimeoutError) as exc:
                last_error = exc
                logger.warning("Gemini model %s failed: %s", model, exc)
        if last_error:
            raise last_error
        raise LLMProviderError("Không có model Gemini để gọi.", code="config")


class ProviderRouter:
    def __init__(self, primary: ChatProvider, fallback: ChatProvider | None = None) -> None:
        self.primary = primary
        self.fallback = fallback
        self.name = primary.name
        self.model = primary.model

    async def generate(self, **kwargs: Any) -> LLMResponse:
        try:
            return await self.primary.generate(**kwargs)
        except (LLMProviderError, asyncio.TimeoutError):
            if self.fallback is None:
                raise
            logger.warning(
                "Primary provider %s failed; trying explicit fallback %s.",
                self.primary.name,
                self.fallback.name,
            )
            return await self.fallback.generate(**kwargs)

    async def warm_up(self) -> None:
        warm_up = getattr(self.primary, "warm_up", None)
        if warm_up is not None:
            await warm_up()


def _make_provider(name: str) -> ChatProvider:
    normalized = name.strip().lower()
    if normalized == "ollama":
        return OllamaChatProvider()
    if normalized == "gemini":
        return GeminiChatProvider()
    raise LLMProviderError(
        f"LLM_PROVIDER không hợp lệ: {name!r}. Chỉ hỗ trợ ollama hoặc gemini.",
        code="config",
    )


def create_chat_provider() -> ProviderRouter:
    primary = _make_provider(LLM_PROVIDER)
    fallback = None
    if LLM_FALLBACK_PROVIDER and LLM_FALLBACK_PROVIDER != LLM_PROVIDER:
        fallback = _make_provider(LLM_FALLBACK_PROVIDER)
    return ProviderRouter(primary=primary, fallback=fallback)
