"""Summarize manually scored evaluation CSV files."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Summarize benchmark result CSV files.")
    parser.add_argument(
        "--results",
        nargs="+",
        default=[
            "evaluation/results_keyword.csv",
            "evaluation/results_llm_only.csv",
            "evaluation/results_agent.csv",
        ],
    )
    parser.add_argument("--output-csv", default="evaluation/summary_metrics.csv")
    parser.add_argument("--output-md", default="evaluation/summary_metrics.md")
    return parser.parse_args()


def load_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def as_int(value: str) -> int | None:
    text = (value or "").strip()
    if text == "":
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def metric_percent(numerator: int, denominator: int) -> str:
    if denominator == 0:
        return ""
    return f"{(numerator / denominator) * 100:.1f}%"


def summarize(path: Path) -> dict[str, str]:
    rows = load_rows(path)
    scored = [row for row in rows if as_int(row.get("actual_correct", "")) is not None]
    hallucination_scored = [
        row for row in rows if as_int(row.get("actual_hallucination", "")) is not None
    ]
    latencies = [
        as_int(row.get("latency_ms", "")) for row in rows if as_int(row.get("latency_ms", "")) is not None
    ]

    correct = sum(as_int(row.get("actual_correct", "")) or 0 for row in scored)
    hallucinated = sum(
        as_int(row.get("actual_hallucination", "")) or 0
        for row in hallucination_scored
    )
    task_rows = [
        row for row in scored if row.get("group", "") in {"cart", "order", "payment", "coupon", "multi_step"}
    ]
    task_success = sum(as_int(row.get("actual_correct", "")) or 0 for row in task_rows)

    return {
        "configuration": path.stem.replace("results_", ""),
        "rows": str(len(rows)),
        "scored_rows": str(len(scored)),
        "accuracy": metric_percent(correct, len(scored)),
        "hallucination_rate": metric_percent(hallucinated, len(hallucination_scored)),
        "task_success_rate": metric_percent(task_success, len(task_rows)),
        "avg_latency_ms": f"{sum(latencies) / len(latencies):.0f}" if latencies else "",
        "source_file": str(path),
    }


def write_csv(path: Path, summaries: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "configuration",
        "rows",
        "scored_rows",
        "accuracy",
        "hallucination_rate",
        "task_success_rate",
        "avg_latency_ms",
        "source_file",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(summaries)


def write_markdown(path: Path, summaries: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Bang tong hop ket qua danh gia",
        "",
        "| Cau hinh | So cau | Da cham | Ty le dung | Ty le bia | Task success | Latency TB |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for item in summaries:
        lines.append(
            "| {configuration} | {rows} | {scored_rows} | {accuracy} | {hallucination_rate} | {task_success_rate} | {avg_latency_ms} ms |".format(
                **item
            )
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    summaries = [summarize(Path(path)) for path in args.results]
    write_csv(Path(args.output_csv), summaries)
    write_markdown(Path(args.output_md), summaries)
    print(f"Wrote {args.output_csv} and {args.output_md}")


if __name__ == "__main__":
    main()
