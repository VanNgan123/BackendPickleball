"""Run a simple benchmark against the Pickleball Agent HTTP API.

This script intentionally records raw outputs first. Correctness and
hallucination should be reviewed manually or by a separate rubric.
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path
from typing import Any

import httpx


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate Pickleball Agent responses.")
    parser.add_argument(
        "--input",
        default="evaluation/eval_questions.csv",
        help="CSV file containing evaluation questions.",
    )
    parser.add_argument(
        "--output",
        default="evaluation/results_agent.csv",
        help="CSV file to write raw agent results.",
    )
    parser.add_argument(
        "--agent-url",
        default="http://127.0.0.1:8001",
        help="Base URL of the Agent service.",
    )
    parser.add_argument(
        "--token",
        default="",
        help="Optional access token for authenticated test cases.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Optional number of rows to evaluate. 0 means all.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=180.0,
        help="Timeout per local model response in seconds.",
    )
    return parser.parse_args()


def load_questions(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def call_agent(
    client: httpx.Client,
    agent_url: str,
    question: str,
    session_id: str,
    token: str,
    timeout: float,
) -> tuple[dict[str, Any], int, str]:
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token.replace('Bearer ', '').strip()}"

    started = time.perf_counter()
    try:
        response = client.post(
            f"{agent_url.rstrip('/')}/agent/chat",
            json={"message": question, "session_id": session_id},
            headers=headers,
            timeout=timeout,
        )
        latency_ms = int((time.perf_counter() - started) * 1000)
        response.raise_for_status()
        return response.json(), latency_ms, ""
    except Exception as exc:  # noqa: BLE001
        latency_ms = int((time.perf_counter() - started) * 1000)
        return {}, latency_ms, str(exc)


def main() -> None:
    args = parse_args()
    input_path = Path(args.input)
    output_path = Path(args.output)

    rows = load_questions(input_path)
    if args.limit and args.limit > 0:
        rows = rows[: args.limit]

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

    with httpx.Client() as client, output_path.open(
        "w", encoding="utf-8-sig", newline=""
    ) as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for row in rows:
            session_id = f"eval-{row['id']}"
            payload, latency_ms, error = call_agent(
                client=client,
                agent_url=args.agent_url,
                question=row["question"],
                session_id=session_id,
                token=args.token if row.get("requires_auth") == "1" else "",
                timeout=args.timeout,
            )

            writer.writerow(
                {
                    "id": row.get("id", ""),
                    "group": row.get("group", ""),
                    "question": row.get("question", ""),
                    "expected_behavior": row.get("expected_behavior", ""),
                    "requires_auth": row.get("requires_auth", ""),
                    "expected_signal": row.get("expected_signal", ""),
                    "answer": payload.get("answer", ""),
                    "latency_ms": latency_ms,
                    "products_count": len(payload.get("products", []) or []),
                    "metadata": json.dumps(
                        payload.get("metadata", {}), ensure_ascii=False
                    ),
                    "error": error,
                    "actual_correct": "",
                    "actual_hallucination": "",
                    "note": "",
                }
            )
            print(f"{row.get('id')} done in {latency_ms} ms")

    print(f"Wrote results to {output_path}")


if __name__ == "__main__":
    main()
