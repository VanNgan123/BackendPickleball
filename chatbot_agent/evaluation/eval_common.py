"""Shared helpers for the evaluation scripts (CSV schema, text normalisation)."""

from __future__ import annotations

import csv
import re
import unicodedata
from pathlib import Path

# Raw result columns written by every runner (agent, llm_only, keyword).
RESULT_FIELDS = [
    "id",
    "group",
    "question",
    "expected_behavior",
    "requires_auth",
    "expected_signal",
    "answer",
    "latency_ms",
    "first_token_ms",
    "products_count",
    "products_json",
    "tool_calls",
    "confirmation_tool",
    "metadata",
    "error",
    "actual_correct",
    "actual_hallucination",
    "note",
]

# Patterns showing the model leaked its hidden reasoning / drafting into the answer.
REASONING_LEAK_PATTERN = re.compile(
    r"<think>|</think>|internal monologue|\bdraft \d|refining for|"
    r"\bthinking process\b|\blet me think\b|\bthe user (is asking|asks|wants)\b",
    re.IGNORECASE,
)


def strip_accents(text: str) -> str:
    text = (text or "").replace("đ", "d").replace("Đ", "D")
    normalized = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def norm(text: str) -> str:
    """Lowercase, remove Vietnamese accents, collapse whitespace."""
    return re.sub(r"\s+", " ", strip_accents(text).lower()).strip()


def has_reasoning_leak(answer: str) -> bool:
    return bool(REASONING_LEAK_PATTERN.search(answer or ""))


def load_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_rows(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def base_row(question: dict[str, str]) -> dict[str, str]:
    row = {field: "" for field in RESULT_FIELDS}
    for key in ("id", "group", "question", "expected_behavior", "requires_auth", "expected_signal"):
        row[key] = question.get(key, "")
    return row
