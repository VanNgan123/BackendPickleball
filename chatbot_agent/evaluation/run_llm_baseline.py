"""LLM-only baseline: same local model as the Agent, but no RAG and no tools.

Defaults mirror the Agent runtime (model, context window, output budget) so the
comparison isolates the effect of RAG + Function Calling.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_common import RESULT_FIELDS, base_row, load_rows, write_rows  # noqa: E402

SYSTEM_PROMPT = (
    "Bạn là chatbot tư vấn mua hàng Pickleball của cửa hàng Bạch Đằng Pickleball. "
    "Trả lời bằng tiếng Việt, thân thiện, ngắn gọn. "
    "Bạn KHÔNG có kho tri thức, KHÔNG gọi được API, KHÔNG có dữ liệu sản phẩm, giá, "
    "tồn kho, giỏ hàng hay đơn hàng. Nếu câu hỏi cần những dữ liệu đó, hãy nói rõ là "
    "bạn không có dữ liệu và hướng dẫn người dùng xem trên website."
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate local LLM-only baseline.")
    parser.add_argument("--input", default="evaluation/eval_questions.csv")
    parser.add_argument("--output", default="evaluation/results_llm_only.csv")
    parser.add_argument("--model", default="qwen3.5:4b", help="Same as OLLAMA_CHAT_MODEL of the Agent.")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--num-ctx", type=int, default=4096, help="Same as OLLAMA_NUM_CTX of the Agent.")
    parser.add_argument("--num-predict", type=int, default=768)
    parser.add_argument("--temperature", type=float, default=0.3)
    parser.add_argument("--limit", type=int, default=0)
    return parser.parse_args()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args()
    questions = load_rows(Path(args.input))
    if args.limit > 0:
        questions = questions[: args.limit]

    output_path = Path(args.output)
    results: list[dict[str, str]] = []
    with httpx.Client(timeout=300.0) as client:
        for question in questions:
            started = time.perf_counter()
            answer = ""
            error = ""
            try:
                response = client.post(
                    f"{args.ollama_url.rstrip('/')}/api/chat",
                    json={
                        "model": args.model,
                        "messages": [
                            {"role": "system", "content": SYSTEM_PROMPT},
                            {"role": "user", "content": question["question"]},
                        ],
                        "stream": False,
                        "think": False,
                        "options": {
                            "temperature": args.temperature,
                            "num_predict": args.num_predict,
                            "num_ctx": args.num_ctx,
                        },
                    },
                )
                response.raise_for_status()
                answer = str((response.json().get("message") or {}).get("content") or "")
            except Exception as exc:  # noqa: BLE001
                error = str(exc)

            latency_ms = int((time.perf_counter() - started) * 1000)
            row = base_row(question)
            row.update(
                {
                    "answer": answer,
                    "latency_ms": str(latency_ms),
                    "products_count": "0",
                    "products_json": "[]",
                    "metadata": f'{{"model": "{args.model}"}}',
                    "error": error,
                }
            )
            results.append(row)
            write_rows(output_path, results, RESULT_FIELDS)
            print(f"{question['id']} LLM-only done in {latency_ms} ms", flush=True)

    print(f"Wrote {len(results)} rows to {output_path}")


if __name__ == "__main__":
    main()
