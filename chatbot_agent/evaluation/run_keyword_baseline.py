"""Keyword-search baseline: what a normal website search + FAQ lookup can do.

No LLM, no embeddings, no personal data. Product-like questions are sent to the
real website search API (/api/products/search?search=...); other questions get
the FAQ entry with the highest keyword overlap from the RAG source CSV.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_common import RESULT_FIELDS, base_row, load_rows, norm, write_rows  # noqa: E402

STOPWORDS = {
    "toi", "ban", "cua", "cho", "co", "khong", "la", "gi", "nao", "va", "the", "nhu",
    "mot", "cac", "nhung", "hay", "minh", "duoc", "can", "muon", "nen", "thi", "o",
    "trong", "voi", "de", "bao", "nhieu", "hien", "tai", "dang", "ve",
}
PRODUCT_HINTS = {
    "vot", "bong", "giay", "phu", "kien", "san", "pham", "gia", "kamito", "joola",
    "prova", "adidas", "nike", "asics", "franklin", "leopard", "haso", "ton", "kho",
    "hang", "re", "dat", "giam",
}


def tokens(text: str) -> list[str]:
    return [t for t in norm(text).replace("?", " ").replace(",", " ").split() if t not in STOPWORDS]


def best_faq_answer(question: str, faq_rows: list[dict[str, str]]) -> tuple[str, int]:
    query = set(tokens(question))
    best_answer, best_score = "", 0
    for row in faq_rows:
        candidate = set(tokens(row.get("question", "")))
        current = len(query & candidate)
        if current > best_score:
            best_score, best_answer = current, row.get("answer", "")
    return best_answer, best_score


BRANDS = ["kamito", "joola", "prova", "adidas", "nike", "asics", "franklin", "leopard", "haso", "selkirk"]
PRODUCT_TYPES = {"vot": "Vợt", "bong": "bóng", "giay": "giày", "phu kien": "phụ kiện"}


def search_keyword(question: str) -> str:
    """What a shopper would type in the search box: the brand, else the product type."""
    text = norm(question)
    for brand in BRANDS:
        if brand in text.split():
            return brand
    for raw, accented in PRODUCT_TYPES.items():
        if raw in text:
            return accented
    return ""


def product_search(client: httpx.Client, backend_url: str, question: str) -> tuple[str, list[dict]]:
    keyword = search_keyword(question)
    if not keyword:
        return "", []
    response = client.get(
        f"{backend_url.rstrip('/')}/api/products/search",
        params={"search": keyword, "limit": 5},
        timeout=30.0,
    )
    response.raise_for_status()
    products = response.json().get("data", []) or []
    if not products:
        return "", []
    lines = [
        f"- {p.get('name')} | {int(p.get('salePrice') or p.get('price') or 0):,}đ | còn {p.get('stock')}"
        for p in products
    ]
    return "Kết quả tìm kiếm:\n" + "\n".join(lines), products


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Evaluate keyword-search baseline.")
    parser.add_argument("--input", default="evaluation/eval_questions.csv")
    parser.add_argument("--output", default="evaluation/results_keyword.csv")
    parser.add_argument("--faq", default="chatbot_data_pickleball.csv")
    parser.add_argument("--backend-url", default=os.getenv("EVAL_BACKEND_URL", "http://localhost:3001"))
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    questions = load_rows(Path(args.input))
    if args.limit > 0:
        questions = questions[: args.limit]
    faq_rows = load_rows(Path(args.faq))

    results: list[dict[str, str]] = []
    with httpx.Client() as client:
        for question in questions:
            started = time.perf_counter()
            answer, products, error = "", [], ""
            try:
                if set(tokens(question["question"])) & PRODUCT_HINTS:
                    answer, products = product_search(client, args.backend_url, question["question"])
                if not answer:
                    answer, score = best_faq_answer(question["question"], faq_rows)
                    if score == 0:
                        answer = ""
            except Exception as exc:  # noqa: BLE001
                error = str(exc)
            if not answer and not error:
                answer = "Không tìm thấy kết quả phù hợp."

            row = base_row(question)
            row.update(
                {
                    "answer": answer,
                    "latency_ms": str(int((time.perf_counter() - started) * 1000)),
                    "products_count": str(len(products)),
                    "products_json": json.dumps(
                        [
                            {"name": p.get("name"), "price": p.get("price"),
                             "sale_price": p.get("salePrice"), "stock": p.get("stock")}
                            for p in products
                        ],
                        ensure_ascii=False,
                    ),
                    "error": error,
                }
            )
            results.append(row)

    write_rows(Path(args.output), results, RESULT_FIELDS)
    print(f"Wrote {len(results)} rows to {args.output}")


if __name__ == "__main__":
    main()
