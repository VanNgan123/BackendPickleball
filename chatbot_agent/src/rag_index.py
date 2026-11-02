"""Build and validate a provider-specific local RAG index."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from src.config import (
    RAG_AUTO_REBUILD,
    RAG_EMBED_BATCH_SIZE,
    RAG_PARQUET_PATH,
    RAG_SOURCE_CSV_PATH,
)
from src.embedding_provider import (
    EmbeddingClient,
    EmbeddingProviderError,
    create_embedding_client,
    document_text,
)

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = {
    "question",
    "answers",
    "embedding",
    "embedding_provider",
    "embedding_model",
    "embedding_dimension",
}


class RAGIndexError(RuntimeError):
    pass


def _read_source(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise RAGIndexError(f"Không tìm thấy dữ liệu nguồn RAG: {path}")
    data = pd.read_csv(path, encoding="utf-8-sig")
    answer_column = "answers" if "answers" in data.columns else "answer"
    if "question" not in data.columns or answer_column not in data.columns:
        raise RAGIndexError("CSV RAG phải có cột question và answer/answers.")
    cleaned = data[["question", answer_column]].dropna().copy()
    cleaned.columns = ["question", "answers"]
    cleaned["question"] = cleaned["question"].astype(str).str.strip()
    cleaned["answers"] = cleaned["answers"].astype(str).str.strip()
    return cleaned[(cleaned["question"] != "") & (cleaned["answers"] != "")].reset_index(drop=True)


def build_rag_index(
    *,
    source_path: str | Path = RAG_SOURCE_CSV_PATH,
    output_path: str | Path = RAG_PARQUET_PATH,
    client: EmbeddingClient | None = None,
) -> dict[str, str | int]:
    embedding_client = client or create_embedding_client()
    source = Path(source_path)
    output = Path(output_path)
    data = _read_source(source)
    texts = [
        document_text(row.question, row.answers)
        for row in data.itertuples(index=False)
    ]

    vectors: list[list[float]] = []
    batch_size = max(1, RAG_EMBED_BATCH_SIZE)
    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        logger.info(
            "Embedding RAG rows %s-%s/%s with %s:%s",
            start + 1,
            start + len(batch),
            len(texts),
            embedding_client.provider,
            embedding_client.model,
        )
        vectors.extend(embedding_client.embed_documents(batch))

    if len(vectors) != len(data):
        raise RAGIndexError(
            f"Số embedding không khớp dữ liệu: vectors={len(vectors)} rows={len(data)}"
        )
    dimensions = {len(vector) for vector in vectors}
    if len(dimensions) != 1 or 0 in dimensions:
        raise RAGIndexError("Embedding RAG có số chiều không đồng nhất hoặc bằng 0.")

    dimension = dimensions.pop()
    generated_at = datetime.now(timezone.utc).isoformat()
    data["embedding"] = vectors
    data["embedding_provider"] = embedding_client.provider
    data["embedding_model"] = embedding_client.model
    data["embedding_dimension"] = dimension
    data["generated_at_utc"] = generated_at

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    try:
        data.to_parquet(temporary, index=False)
        temporary.replace(output)
    except ImportError as exc:
        raise RAGIndexError(
            "Thiếu pyarrow để ghi Parquet. Hãy chạy `pip install -r requirements.txt`."
        ) from exc
    finally:
        if temporary.exists():
            temporary.unlink()

    return {
        "rows": len(data),
        "dimension": dimension,
        "provider": embedding_client.provider,
        "model": embedding_client.model,
        "output": str(output),
    }


def _is_compatible(data: pd.DataFrame, client: EmbeddingClient) -> bool:
    if data.empty or not REQUIRED_COLUMNS.issubset(data.columns):
        return False
    provider_values = set(data["embedding_provider"].dropna().astype(str))
    model_values = set(data["embedding_model"].dropna().astype(str))
    dimensions = set(data["embedding_dimension"].dropna().astype(int))
    if provider_values != {client.provider} or model_values != {client.model}:
        return False
    if len(dimensions) != 1:
        return False
    expected_dimension = next(iter(dimensions))
    return all(len(vector) == expected_dimension for vector in data["embedding"])


def load_or_build_rag_index(
    *,
    client: EmbeddingClient | None = None,
    auto_rebuild: bool = RAG_AUTO_REBUILD,
) -> pd.DataFrame:
    embedding_client = client or create_embedding_client()
    path = Path(RAG_PARQUET_PATH)
    data: pd.DataFrame | None = None
    if path.exists():
        try:
            data = pd.read_parquet(path)
        except ImportError as exc:
            raise RAGIndexError(
                "Thiếu pyarrow để đọc RAG Parquet. Hãy chạy `pip install -r requirements.txt`."
            ) from exc
        except Exception as exc:
            logger.warning("Cannot read RAG index %s: %s", path, exc)

    if data is not None and _is_compatible(data, embedding_client):
        return data

    if not auto_rebuild:
        raise RAGIndexError(
            "RAG index không tồn tại hoặc không đúng model embedding. "
            "Chạy `python -m embedding.rebuild_rag` trong thư mục chatbot_agent."
        )

    logger.info("RAG index missing or incompatible; rebuilding locally.")
    try:
        build_rag_index(client=embedding_client)
    except EmbeddingProviderError as exc:
        raise RAGIndexError(str(exc)) from exc
    try:
        return pd.read_parquet(path)
    except Exception as exc:
        raise RAGIndexError(f"Không đọc được RAG index sau khi tạo: {exc}") from exc
