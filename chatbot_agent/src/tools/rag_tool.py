"""RAG search tool backed by a provider-specific local index."""

from __future__ import annotations

import asyncio
import logging
import threading

import numpy as np
import pandas as pd
from sklearn.metrics.pairwise import cosine_similarity

from src.config import RAG_THRESHOLD, RAG_TOP_K
from src.embedding_provider import EmbeddingClient, create_embedding_client
from src.rag_index import RAGIndexError, load_or_build_rag_index

logger = logging.getLogger(__name__)

_cache_lock = threading.Lock()
_embedding_client: EmbeddingClient | None = None
_df: pd.DataFrame | None = None


def _resources() -> tuple[EmbeddingClient, pd.DataFrame]:
    global _embedding_client, _df
    with _cache_lock:
        if _embedding_client is None:
            _embedding_client = create_embedding_client()
        if _df is None:
            _df = load_or_build_rag_index(client=_embedding_client)
            logger.info(
                "RAG index ready: %s documents with %s:%s",
                len(_df),
                _embedding_client.provider,
                _embedding_client.model,
            )
        return _embedding_client, _df


def _search_similar(data: pd.DataFrame, query_embedding: list[float]) -> pd.DataFrame:
    if data.empty:
        return pd.DataFrame()

    query_vector = np.array(query_embedding, dtype=np.float32).reshape(1, -1)
    embedding_matrix = np.array(data["embedding"].tolist(), dtype=np.float32)
    if query_vector.shape[1] != embedding_matrix.shape[1]:
        raise RAGIndexError(
            "Embedding size mismatch: "
            f"query={query_vector.shape[1]}, documents={embedding_matrix.shape[1]}. "
            "Hãy chạy lại `python -m embedding.rebuild_rag`."
        )

    similarities = cosine_similarity(query_vector, embedding_matrix)[0]
    result = data[["question", "answers"]].copy()
    result["similarity"] = similarities
    return (
        result[result["similarity"] >= RAG_THRESHOLD]
        .sort_values(by="similarity", ascending=False)
        .head(RAG_TOP_K)
    )


def _run_search(query: str) -> pd.DataFrame:
    client, data = _resources()
    query_embedding = client.embed_query(query)
    return _search_similar(data, query_embedding)


async def execute_search_knowledge_base(query: str, **_kwargs) -> dict:
    if not query or not query.strip():
        return {"error": "Tham số query không được để trống."}

    try:
        docs = await asyncio.to_thread(_run_search, query.strip())
        if docs.empty:
            return {
                "found": False,
                "message": "Không tìm thấy thông tin phù hợp trong kho tri thức.",
            }
        results = [
            {
                "question": row["question"],
                "answer": row["answers"],
                "relevance_score": round(float(row["similarity"]), 3),
            }
            for _, row in docs.iterrows()
        ]
        return {"found": True, "results": results}
    except Exception as exc:  # Return a safe tool error; never fabricate RAG facts.
        logger.exception("RAG search error: %s", exc)
        return {"error": f"Không dùng được RAG local: {exc}"}


KNOWLEDGE_TOOL_DECLARATION = {
    "name": "search_knowledge_base",
    "description": (
        "Tim kiem thong tin trong kho tri thuc (knowledge base) bang RAG. "
        "CHI su dung cho kien thuc tuong doi tinh: chinh sach, huong dan, FAQ, "
        "luat va ky thuat Pickleball. KHONG dung de lay gia, salePrice, ton kho, "
        "gio hang, don hang, trang thai thanh toan, tinh hop le coupon hoac phi ship hien tai. "
        "Cac du lieu dong nay phai den tu backend/Checkout."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Cau truy van tim kiem bang ngon ngu tu nhien",
            }
        },
        "required": ["query"],
    },
}
