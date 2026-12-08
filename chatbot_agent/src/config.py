"""Cấu hình môi trường cho AI Agent chạy local hoặc Gemini."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


PROJECT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=PROJECT_DIR / ".env")


def _csv_values(name: str, default: str = "") -> list[str]:
    return [value.strip() for value in os.getenv(name, default).split(",") if value.strip()]


def _bool_value(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _project_path(value: str) -> Path:
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    if path.parts and path.parts[0] == PROJECT_DIR.name:
        return PROJECT_DIR.parent / path
    return PROJECT_DIR / path


# Chat model. Ollama là mặc định và không cần API key.
LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "ollama").strip().lower()
LLM_FALLBACK_PROVIDER: str = os.getenv("LLM_FALLBACK_PROVIDER", "").strip().lower()

OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_CHAT_MODEL: str = os.getenv("OLLAMA_CHAT_MODEL", "qwen3.5:4b").strip()
OLLAMA_CHAT_FALLBACK_MODELS: list[str] = _csv_values("OLLAMA_CHAT_FALLBACK_MODELS")
OLLAMA_THINK: bool = _bool_value("OLLAMA_THINK", False)
OLLAMA_NUM_CTX: int = int(os.getenv("OLLAMA_NUM_CTX", "8192"))
OLLAMA_KEEP_ALIVE: str = os.getenv("OLLAMA_KEEP_ALIVE", "1h").strip()
# Giữ model embedding thường trú: nạp lại mất khoảng 8-10s, còn khi đã nạp thì
# mỗi lần embed chỉ tốn ~0.15s.
OLLAMA_EMBEDDING_KEEP_ALIVE: str = os.getenv(
    "OLLAMA_EMBEDDING_KEEP_ALIVE", "30m"
).strip()
# Chạy embedding trên CPU (num_gpu=0) để không giành VRAM với model chat. Trên
# GPU nhỏ, việc nạp embedding lên GPU sẽ đẩy model chat ra và phải nạp lại.
# Đặt -1 nếu muốn Ollama tự quyết định.
OLLAMA_EMBEDDING_NUM_GPU: int = int(os.getenv("OLLAMA_EMBEDDING_NUM_GPU", "0"))

# Gemini chỉ được dùng khi người vận hành chủ động chọn hoặc bật fallback.
GEMINI_API_KEY: str = os.getenv("API_KEY_CHAT", "").strip()
GEMINI_CHAT_MODEL: str = os.getenv(
    "GEMINI_CHAT_MODEL",
    os.getenv("AGENT_MODEL", "models/gemini-2.5-flash"),
).strip()
_default_gemini_fallbacks = "models/gemini-2.5-pro,models/gemini-flash-latest"
GEMINI_CHAT_FALLBACK_MODELS: list[str] = _csv_values(
    "GEMINI_CHAT_FALLBACK_MODELS",
    os.getenv("AGENT_FALLBACK_MODELS", _default_gemini_fallbacks),
)

# Embedding cho RAG. Model embedding tách riêng với model chat.
EMBEDDING_PROVIDER: str = os.getenv("EMBEDDING_PROVIDER", "ollama").strip().lower()
OLLAMA_EMBEDDING_MODEL: str = os.getenv(
    "OLLAMA_EMBEDDING_MODEL", "qwen3-embedding:0.6b"
).strip()
GEMINI_EMBEDDING_MODEL: str = os.getenv(
    "GEMINI_EMBEDDING_MODEL",
    os.getenv("EMBEDDING_MODEL", "models/gemini-embedding-2"),
).strip()

# Backend API
BACKEND_URL: str = os.getenv("BACKEND_URL", "http://localhost:3001").rstrip("/")

# RAG data
_default_rag_file = (
    "qa_with_embeddings_qwen3.parquet"
    if EMBEDDING_PROVIDER == "ollama"
    else "qa_with_embeddings_pickleball.parquet"
)
_rag_path_setting = os.getenv(
    "RAG_PARQUET_PATH", str(PROJECT_DIR / "embedding" / _default_rag_file)
)
# Cấu hình v4 có thể đang trỏ vào file vector Gemini cũ. Không ghi đè file đó.
if (
    EMBEDDING_PROVIDER == "ollama"
    and Path(_rag_path_setting).name == "qa_with_embeddings_pickleball.parquet"
):
    _rag_path_setting = str(
        Path(_rag_path_setting).with_name("qa_with_embeddings_qwen3.parquet")
    )
RAG_PARQUET_PATH: str = str(_project_path(_rag_path_setting))
RAG_SOURCE_CSV_PATH: str = str(
    _project_path(os.getenv("RAG_SOURCE_CSV_PATH", "chatbot_data_pickleball.csv"))
)
RAG_AUTO_REBUILD: bool = _bool_value("RAG_AUTO_REBUILD", True)
RAG_EMBED_BATCH_SIZE: int = int(os.getenv("RAG_EMBED_BATCH_SIZE", "32"))

# Agent settings
MAX_TOOL_ITERATIONS: int = int(os.getenv("MAX_TOOL_ITERATIONS", "3"))
MAX_HISTORY_TURNS: int = int(os.getenv("MAX_HISTORY_TURNS", "8"))
MAX_OUTPUT_TOKENS: int = int(os.getenv("MAX_OUTPUT_TOKENS", "640"))
MODEL_TIMEOUT_SECONDS: float = float(os.getenv("MODEL_TIMEOUT_SECONDS", "120"))
MODEL_WARMUP: bool = _bool_value("MODEL_WARMUP", True)
RAG_TOP_K: int = int(os.getenv("RAG_TOP_K", "5"))
_default_threshold = "0.35" if EMBEDDING_PROVIDER == "ollama" else "0.55"
RAG_THRESHOLD: float = float(os.getenv("RAG_THRESHOLD", _default_threshold))


def public_ai_config() -> dict[str, str | int | bool]:
    """Thông tin không nhạy cảm dùng cho health check và log."""
    chat_model = OLLAMA_CHAT_MODEL if LLM_PROVIDER == "ollama" else GEMINI_CHAT_MODEL
    embedding_model = (
        OLLAMA_EMBEDDING_MODEL
        if EMBEDDING_PROVIDER == "ollama"
        else GEMINI_EMBEDDING_MODEL
    )
    return {
        "provider": LLM_PROVIDER,
        "model": chat_model,
        "fallback_provider": LLM_FALLBACK_PROVIDER or "disabled",
        "embedding_provider": EMBEDDING_PROVIDER,
        "embedding_model": embedding_model,
        "ollama_num_ctx": OLLAMA_NUM_CTX,
        "rag_auto_rebuild": RAG_AUTO_REBUILD,
        "model_warmup": MODEL_WARMUP,
    }
