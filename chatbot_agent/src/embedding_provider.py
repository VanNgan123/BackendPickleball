"""Embedding adapters for the local RAG index."""

from __future__ import annotations

import logging
from typing import Protocol, Sequence

import httpx

from src.config import (
    EMBEDDING_PROVIDER,
    GEMINI_API_KEY,
    GEMINI_EMBEDDING_MODEL,
    MODEL_TIMEOUT_SECONDS,
    OLLAMA_BASE_URL,
    OLLAMA_EMBEDDING_KEEP_ALIVE,
    OLLAMA_EMBEDDING_MODEL,
    OLLAMA_EMBEDDING_NUM_GPU,
)

logger = logging.getLogger(__name__)


class EmbeddingProviderError(RuntimeError):
    pass


class EmbeddingClient(Protocol):
    provider: str
    model: str

    def embed_query(self, text: str) -> list[float]: ...

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...


class OllamaEmbeddingClient:
    provider = "ollama"

    def __init__(self, model: str = OLLAMA_EMBEDDING_MODEL) -> None:
        self.model = model

    def _embed(self, inputs: list[str]) -> list[list[float]]:
        payload: dict = {
            "model": self.model,
            "input": inputs,
            "truncate": True,
            "keep_alive": OLLAMA_EMBEDDING_KEEP_ALIVE,
        }
        if OLLAMA_EMBEDDING_NUM_GPU >= 0:
            payload["options"] = {"num_gpu": OLLAMA_EMBEDDING_NUM_GPU}
        try:
            with httpx.Client(timeout=MODEL_TIMEOUT_SECONDS) as client:
                response = client.post(f"{OLLAMA_BASE_URL}/api/embed", json=payload)
        except httpx.TimeoutException as exc:
            raise EmbeddingProviderError(
                "Ollama embedding bị timeout. Hãy kiểm tra model và tài nguyên máy."
            ) from exc
        except httpx.ConnectError as exc:
            raise EmbeddingProviderError(
                "Không kết nối được Ollama để tạo embedding. Hãy mở Ollama hoặc chạy `ollama serve`."
            ) from exc
        except httpx.RequestError as exc:
            raise EmbeddingProviderError(f"Lỗi kết nối Ollama embedding: {exc}") from exc

        if response.status_code >= 400:
            detail = response.text[:500]
            if response.status_code == 404 or "not found" in detail.lower():
                raise EmbeddingProviderError(
                    f"Chưa có model embedding {self.model}. Hãy chạy `ollama pull {self.model}`."
                )
            raise EmbeddingProviderError(
                f"Ollama embedding lỗi ({response.status_code}): {detail}"
            )

        try:
            embeddings = response.json().get("embeddings") or []
            return [[float(value) for value in vector] for vector in embeddings]
        except (ValueError, TypeError, AttributeError) as exc:
            raise EmbeddingProviderError("Ollama trả về embedding không hợp lệ.") from exc

    def embed_query(self, text: str) -> list[float]:
        instruction = (
            "Instruct: Tìm câu trả lời phù hợp trong kho kiến thức Pickleball tiếng Việt.\n"
            f"Query: {text.strip()}"
        )
        embeddings = self._embed([instruction])
        if len(embeddings) != 1:
            raise EmbeddingProviderError("Ollama không trả về embedding cho câu hỏi.")
        return embeddings[0]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._embed([str(text) for text in texts])


class GeminiEmbeddingClient:
    provider = "gemini"

    def __init__(self, model: str = GEMINI_EMBEDDING_MODEL) -> None:
        if not GEMINI_API_KEY:
            raise EmbeddingProviderError(
                "Muốn dùng Gemini embedding, hãy cấu hình API_KEY_CHAT trong chatbot_agent/.env."
            )
        try:
            from google import genai
        except ImportError as exc:
            raise EmbeddingProviderError(
                "Thiếu google-genai. Hãy chạy `pip install -r requirements.txt`."
            ) from exc
        self.model = model
        self._client = genai.Client(api_key=GEMINI_API_KEY)

    def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        try:
            result = self._client.models.embed_content(
                model=self.model,
                contents=texts,
                config={"task_type": task_type},
            )
            return [[float(value) for value in item.values] for item in result.embeddings]
        except Exception as exc:
            raise EmbeddingProviderError(f"Gemini embedding lỗi: {exc}") from exc

    def embed_query(self, text: str) -> list[float]:
        vectors = self._embed([text.strip()], "RETRIEVAL_QUERY")
        if len(vectors) != 1:
            raise EmbeddingProviderError("Gemini không trả về embedding cho câu hỏi.")
        return vectors[0]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._embed([str(text) for text in texts], "RETRIEVAL_DOCUMENT")


def create_embedding_client() -> EmbeddingClient:
    if EMBEDDING_PROVIDER == "ollama":
        return OllamaEmbeddingClient()
    if EMBEDDING_PROVIDER == "gemini":
        return GeminiEmbeddingClient()
    raise EmbeddingProviderError(
        f"EMBEDDING_PROVIDER không hợp lệ: {EMBEDDING_PROVIDER!r}. Chỉ hỗ trợ ollama hoặc gemini."
    )


def document_text(question: str, answer: str) -> str:
    return f"Câu hỏi: {question.strip()}\nTrả lời: {answer.strip()}"
