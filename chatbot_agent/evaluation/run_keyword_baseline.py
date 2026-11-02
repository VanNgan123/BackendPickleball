"""Run a simple keyword-search baseline for comparison.

This baseline does not use an LLM, RAG embeddings, or backend tools. It
approximates what a normal website search/FAQ search can do.
"""

from __future__ import annotations

import argparse
import csv
import re
import time
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate keyword-search baseline.")
    parser.add_argument("--input", default="evaluation/eval_questions.csv")
    parser.add_argument("--output", default="evaluation/results_keyword.csv")
    parser.add_argument("--faq", default="chatbot_data_pickleball.csv")
    parser.add_argument("--products", default="evaluation/product_data_sources.csv")
    parser.add_argument("--limit", type=int, default=0)
    return parser.parse_args()


def normalize(value: str) -> list[str]:
    text = re.sub(r"[^a-zA-Z0-9À-ỹ\s]", " ", value.lower())
    tokens = [token for token in text.split() if len(token) >= 2]
    stopwords = {
        "toi",
        "cho",
        "hay",
        "can",
        "muon",
        "khong",
        "duoc",
        "nhu",
        "the",
        "nao",
        "cua",
        "hang",
        "san",
        "pham",
        "pickleball",
    }
    return [token for token in tokens if token not in stopwords]


def load_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def score(query_tokens: list[str], text: str) -> int:
    haystack = set(normalize(text))
    return sum(1 for token in query_tokens if token in haystack)


def best_faq_answer(question: str, faq_rows: list[dict[str, str]]) -> tuple[str, int]:
    query_tokens = normalize(question)
    best_answer = ""
    best_score = 0
    for row in faq_rows:
        candidate_text = f"{row.get('question', '')} {row.get('answers', '')}"
        current = score(query_tokens, candidate_text)
        if current > best_score:
            best_score = current
            best_answer = row.get("answers", "")
    return best_answer, best_score


def best_product_answer(question: str, product_rows: list[dict[str, str]]) -> tuple[str, int]:
    query_tokens = normalize(question)
    matches: list[tuple[int, dict[str, str]]] = []
    for row in product_rows:
        candidate_text = " ".join(
            [
                row.get("product_name", ""),
                row.get("brand", ""),
                row.get("category", ""),
            ]
        )
        current = score(query_tokens, candidate_text)
        if current > 0:
            matches.append((current, row))

    matches.sort(key=lambda item: item[0], reverse=True)
    if not matches:
        return "", 0

    lines = []
    for _, row in matches[:5]:
        lines.append(
            f"- {row.get('product_name')} ({row.get('brand')}, {row.get('category')})"
        )
    return "Ket qua tim kiem tu khoa:\n" + "\n".join(lines), matches[0][0]


def main() -> None:
    args = parse_args()
    questions = load_csv(Path(args.input))
    if args.limit and args.limit > 0:
        questions = questions[: args.limit]

    faq_rows = load_csv(Path(args.faq))
    product_rows = load_csv(Path(args.products))
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "id",
        "group",
        "question",
        "expected_behavior",
        "requires_auth",
        "expected_signal",
        "answer",
        "latency_ms",
        "products_count",
        "metadata",
        "error",
        "actual_correct",
        "actual_hallucination",
        "note",
    ]

    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for row in questions:
            started = time.perf_counter()
            group = row.get("group", "")
            if group.startswith("product"):
                answer, match_score = best_product_answer(row["question"], product_rows)
            else:
                answer, match_score = best_faq_answer(row["question"], faq_rows)

            if not answer or match_score == 0:
                answer = "Khong tim thay ket qua phu hop bang tim kiem tu khoa."

            latency_ms = int((time.perf_counter() - started) * 1000)
            writer.writerow(
                {
                    "id": row.get("id", ""),
                    "group": group,
                    "question": row.get("question", ""),
                    "expected_behavior": row.get("expected_behavior", ""),
                    "requires_auth": row.get("requires_auth", ""),
                    "expected_signal": row.get("expected_signal", ""),
                    "answer": answer,
                    "latency_ms": latency_ms,
                    "products_count": answer.count("- "),
                    "metadata": f'{{"match_score": {match_score}}}',
                    "error": "",
                    "actual_correct": "",
                    "actual_hallucination": "",
                    "note": "",
                }
            )
            print(f"{row.get('id')} keyword baseline done")

    print(f"Wrote results to {output_path}")


if __name__ == "__main__":
    main()
