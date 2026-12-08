"""Run the evaluation questions against the Pickleball Agent HTTP API.

Uses the streaming endpoint (/agent/chat/stream) so every row records the real
tool calls, the confirmation the runtime asked for, product cards returned by
tools and time-to-first-token. Each question gets its own fresh session.

Authenticated rows (requires_auth=1) use a JWT obtained by logging in with
EVAL_EMAIL / EVAL_PASSWORD (see setup_eval_account.py), or --token.
Correctness is filled later by auto_grade.py (+ manual review).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_common import RESULT_FIELDS, base_row, load_rows, write_rows  # noqa: E402

TOKEN_REFRESH_SECONDS = 40 * 60  # access token lives 1h


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate Pickleball Agent responses.")
    parser.add_argument("--input", default="evaluation/eval_questions.csv")
    parser.add_argument("--output", default="evaluation/results_agent.csv")
    parser.add_argument("--agent-url", default="http://127.0.0.1:8001")
    parser.add_argument("--backend-url", default=os.getenv("EVAL_BACKEND_URL", "http://localhost:3001"))
    parser.add_argument("--token", default="", help="Static JWT (otherwise login via EVAL_EMAIL/EVAL_PASSWORD).")
    parser.add_argument("--limit", type=int, default=0, help="Evaluate only the first N rows.")
    parser.add_argument("--ids", default="", help="Comma separated ids to (re)run, e.g. Q001,Q050.")
    parser.add_argument("--resume", action="store_true", help="Keep rows already answered without error.")
    parser.add_argument("--timeout", type=float, default=300.0, help="Seconds per question.")
    return parser.parse_args()


class TokenProvider:
    def __init__(self, backend_url: str, static_token: str) -> None:
        self.backend_url = backend_url.rstrip("/")
        self.static_token = static_token.replace("Bearer ", "").strip()
        self.email = os.getenv("EVAL_EMAIL", "").strip()
        self.password = os.getenv("EVAL_PASSWORD", "").strip()
        self._token = ""
        self._issued_at = 0.0

    def get(self, client: httpx.Client) -> str:
        if self.static_token:
            return self.static_token
        if not self.email or not self.password:
            return ""
        if not self._token or time.monotonic() - self._issued_at > TOKEN_REFRESH_SECONDS:
            response = client.post(
                f"{self.backend_url}/api/users/login",
                json={"email": self.email, "password": self.password},
                timeout=30.0,
            )
            response.raise_for_status()
            self._token = response.json()["accessToken"]
            self._issued_at = time.monotonic()
        return self._token


def call_agent_stream(
    client: httpx.Client, agent_url: str, question: str, token: str, timeout: float
) -> dict[str, Any]:
    headers = {"Accept": "text/event-stream"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    session_id = f"eval-{uuid.uuid4().hex[:12]}"
    started = time.perf_counter()
    first_token_ms: int | None = None
    payload: dict[str, Any] = {}
    error = ""
    try:
        with client.stream(
            "POST",
            f"{agent_url.rstrip('/')}/agent/chat/stream",
            json={"message": question, "session_id": session_id},
            headers=headers,
            timeout=timeout,
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line.startswith("data:"):
                    continue
                event = json.loads(line[5:].strip())
                kind = event.get("type")
                if kind == "token" and first_token_ms is None:
                    first_token_ms = int((time.perf_counter() - started) * 1000)
                elif kind == "result":
                    payload = event.get("payload") or {}
                elif kind == "error":
                    error = str(event.get("message") or "stream error")
    except Exception as exc:  # noqa: BLE001
        error = str(exc)
    return {
        "payload": payload,
        "error": error,
        "latency_ms": int((time.perf_counter() - started) * 1000),
        "first_token_ms": first_token_ms,
    }


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args()
    questions = load_rows(Path(args.input))
    if args.limit > 0:
        questions = questions[: args.limit]
    selected_ids = {item.strip() for item in args.ids.split(",") if item.strip()}

    output_path = Path(args.output)
    existing = {row["id"]: row for row in load_rows(output_path)} if (args.resume or selected_ids) else {}
    tokens = TokenProvider(args.backend_url, args.token)
    results: list[dict[str, str]] = []

    with httpx.Client() as client:
        if any(q.get("requires_auth") == "1" for q in questions) and not tokens.get(client):
            print("WARNING: no token available; authenticated rows will run as anonymous.")

        for question in questions:
            qid = question["id"]
            previous = existing.get(qid)
            keep_previous = previous is not None and (
                (selected_ids and qid not in selected_ids)
                or (not selected_ids and previous.get("answer") and not previous.get("error"))
            )
            if keep_previous:
                results.append(previous)
                continue
            if selected_ids and qid not in selected_ids and previous is None:
                continue

            token = tokens.get(client) if question.get("requires_auth") == "1" else ""
            outcome = call_agent_stream(client, args.agent_url, question["question"], token, args.timeout)
            payload = outcome["payload"]
            metadata = dict(payload.get("metadata") or {})
            products = payload.get("products") or []
            confirmation = payload.get("confirmation") or {}

            row = base_row(question)
            row.update(
                {
                    "answer": payload.get("answer", ""),
                    "latency_ms": str(outcome["latency_ms"]),
                    "first_token_ms": "" if outcome["first_token_ms"] is None else str(outcome["first_token_ms"]),
                    "products_count": str(len(products)),
                    "products_json": json.dumps(
                        [
                            {
                                "name": p.get("name"),
                                "price": p.get("price"),
                                "sale_price": p.get("sale_price"),
                                "stock": p.get("stock"),
                            }
                            for p in products
                        ],
                        ensure_ascii=False,
                    ),
                    "tool_calls": ",".join(metadata.get("tool_calls") or []),
                    "confirmation_tool": str(confirmation.get("tool_name") or ""),
                    "metadata": json.dumps(metadata, ensure_ascii=False),
                    "error": outcome["error"],
                }
            )
            results.append(row)
            write_rows(output_path, results, RESULT_FIELDS)  # checkpoint after every row
            print(
                f"{qid} {outcome['latency_ms']} ms | tools=[{row['tool_calls']}] "
                f"| confirm={row['confirmation_tool'] or '-'} | err={'yes' if row['error'] else 'no'}",
                flush=True,
            )

    write_rows(output_path, results, RESULT_FIELDS)
    print(f"Wrote {len(results)} rows to {output_path}")


if __name__ == "__main__":
    main()
