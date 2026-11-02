"""Run a local LLM-only baseline without RAG or backend tools."""

from __future__ import annotations

import argparse
import csv
import time
from pathlib import Path

import httpx


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate local LLM-only baseline.")
    parser.add_argument("--input", default="evaluation/eval_questions.csv")
    parser.add_argument("--output", default="evaluation/results_llm_only.csv")
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--limit", type=int, default=0)
    return parser.parse_args()


def load_questions(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main() -> None:
    args = parse_args()
    questions = load_questions(Path(args.input))
    if args.limit and args.limit > 0:
        questions = questions[: args.limit]

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    system_prompt = (
        "Ban la chatbot tu van mua hang Pickleball. "
        "Khong duoc dung RAG, khong duoc goi API, khong co du lieu backend. "
        "Neu khong biet gia, ton kho, gio hang hoac don hang thi phai noi khong co du lieu."
    )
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

    with httpx.Client(timeout=120.0) as client, output_path.open(
        "w", encoding="utf-8-sig", newline=""
    ) as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in questions:
            started = time.perf_counter()
            answer = ""
            error = ""
            try:
                response = client.post(
                    f"{args.ollama_url.rstrip('/')}/api/chat",
                    json={
                        "model": args.model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": row["question"]},
                        ],
                        "stream": False,
                        "think": False,
                        "options": {
                            "temperature": 0.3,
                            "num_predict": 1024,
                            "num_ctx": 16384,
                        },
                    },
                )
                response.raise_for_status()
                answer = str((response.json().get("message") or {}).get("content") or "")
            except Exception as exc:  # noqa: BLE001
                error = str(exc)

            latency_ms = int((time.perf_counter() - started) * 1000)
            writer.writerow(
                {
                    "id": row.get("id", ""),
                    "group": row.get("group", ""),
                    "question": row.get("question", ""),
                    "expected_behavior": row.get("expected_behavior", ""),
                    "requires_auth": row.get("requires_auth", ""),
                    "expected_signal": row.get("expected_signal", ""),
                    "answer": answer,
                    "latency_ms": latency_ms,
                    "products_count": 0,
                    "metadata": "",
                    "error": error,
                    "actual_correct": "",
                    "actual_hallucination": "",
                    "note": "",
                }
            )
            print(f"{row.get('id')} LLM-only baseline done in {latency_ms} ms")

    print(f"Wrote results to {output_path}")


if __name__ == "__main__":
    main()
