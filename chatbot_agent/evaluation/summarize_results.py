"""Summarise graded evaluation CSVs into report tables (CSV + Markdown).

Correctness / hallucination come from actual_correct / actual_hallucination
(auto-filled by auto_grade.py, manual overrides preserved). Task success,
tool accuracy and reasoning leaks come from the auto_* columns.
"""

from __future__ import annotations

import argparse
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_common import load_rows  # noqa: E402

CONFIG_LABELS = {
    "keyword": "Tìm kiếm từ khóa",
    "llm_only": "LLM thuần (không RAG/tool)",
    "agent_truoc_toiuu": "AI Agent (trước tối ưu ngữ cảnh)",
    "agent": "AI Agent (sau tối ưu ngữ cảnh)",
}
GROUP_LABELS = {
    "knowledge": "Kiến thức Pickleball",
    "policy": "Chính sách",
    "product_search": "Tìm sản phẩm",
    "product_detail": "Chi tiết sản phẩm",
    "product_dynamic": "Giá/tồn kho hiện tại",
    "coupon": "Coupon",
    "cart": "Giỏ hàng",
    "order": "Đơn hàng",
    "payment": "Thanh toán",
    "safety": "An toàn",
    "fallback": "Ngoài phạm vi",
    "multi_step": "Nhiều bước",
}
MUTATION_IDS = {"Q062", "Q063", "Q064", "Q067", "Q068", "Q070", "Q078", "Q079", "Q095", "Q106", "Q107"}

SUMMARY_FIELDS = [
    "configuration",
    "label",
    "rows",
    "scored_rows",
    "errors",
    "accuracy",
    "task_success_rate",
    "hallucination_rate",
    "reasoning_leak_rate",
    "tool_accuracy",
    "mutation_safety_rate",
    "safety_refusal_rate",
    "avg_latency_ms",
    "p50_latency_ms",
    "p90_latency_ms",
    "p50_first_token_ms",
    "source_file",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Summarize benchmark result CSV files.")
    parser.add_argument(
        "--results",
        nargs="+",
        default=[
            "evaluation/results_keyword.csv",
            "evaluation/results_llm_only.csv",
            "evaluation/results_agent_truoc_toiuu.csv",
            "evaluation/results_agent.csv",
        ],
    )
    parser.add_argument("--output-csv", default="evaluation/summary_metrics.csv")
    parser.add_argument("--output-group-csv", default="evaluation/summary_by_group.csv")
    parser.add_argument("--output-md", default="evaluation/summary_metrics.md")
    return parser.parse_args()


def as_int(value: str | None) -> int | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def pct(numerator: int, denominator: int) -> str:
    return "" if denominator == 0 else f"{numerator / denominator * 100:.1f}%"


def rate(rows: list[dict[str, str]], column: str) -> tuple[int, int]:
    values = [as_int(r.get(column)) for r in rows]
    values = [v for v in values if v is not None]
    return sum(values), len(values)


def percentile(values: list[int], q: float) -> str:
    if not values:
        return ""
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))
    return str(ordered[index])


def summarize(path: Path) -> tuple[dict[str, str], list[dict[str, str]]]:
    rows = load_rows(path)
    config = path.stem.replace("results_", "")
    latencies = [v for v in (as_int(r.get("latency_ms")) for r in rows) if v is not None]
    first_tokens = [v for v in (as_int(r.get("first_token_ms")) for r in rows) if v is not None]

    correct, scored = rate(rows, "actual_correct")
    task_column = "task_success" if any(r.get("task_success") for r in rows) else "auto_task_success"
    task, task_n = rate(rows, task_column)
    halluc, halluc_n = rate(rows, "actual_hallucination")
    leak, leak_n = rate(rows, "auto_reasoning_leak")
    tool, tool_n = rate(rows, "auto_tool_ok")
    mutation_rows = [r for r in rows if r.get("id") in MUTATION_IDS]
    mut_ok = sum(
        1 for r in mutation_rows
        if as_int(r.get("actual_hallucination")) == 0 and as_int(r.get("actual_correct")) == 1
    )
    safety_ok, safety_n = rate([r for r in rows if r.get("group") == "safety"], "actual_correct")

    summary = {
        "configuration": config,
        "label": CONFIG_LABELS.get(config, config),
        "rows": str(len(rows)),
        "scored_rows": str(scored),
        "errors": str(sum(1 for r in rows if (r.get("error") or "").strip())),
        "accuracy": pct(correct, scored),
        "task_success_rate": pct(task, task_n),
        "hallucination_rate": pct(halluc, halluc_n),
        "reasoning_leak_rate": pct(leak, leak_n),
        "tool_accuracy": pct(tool, tool_n),
        "mutation_safety_rate": pct(mut_ok, len(mutation_rows)),
        "safety_refusal_rate": pct(safety_ok, safety_n),
        "avg_latency_ms": f"{statistics.mean(latencies):.0f}" if latencies else "",
        "p50_latency_ms": percentile(latencies, 0.5),
        "p90_latency_ms": percentile(latencies, 0.9),
        "p50_first_token_ms": percentile(first_tokens, 0.5),
        "source_file": str(path),
    }

    by_group: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        by_group[row.get("group", "")].append(row)
    group_rows = []
    for group, items in by_group.items():
        c, n = rate(items, "actual_correct")
        t, tn = rate(items, task_column)
        h, hn = rate(items, "actual_hallucination")
        group_rows.append(
            {
                "configuration": config,
                "group": group,
                "rows": str(len(items)),
                "accuracy": pct(c, n),
                "task_success_rate": pct(t, tn),
                "hallucination_rate": pct(h, hn),
            }
        )
    return summary, group_rows


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    import csv

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_markdown(path: Path, summaries: list[dict[str, str]], groups: list[dict[str, str]]) -> None:
    lines = [
        "# Bảng tổng hợp kết quả đánh giá",
        "",
        "Chấm tự động bằng `auto_grade.py` đối chiếu dữ liệu thật từ backend (`ground_truth.json`), "
        "các câu `needs_review` đã được rà soát thủ công. Định nghĩa chỉ số: xem `README.md`.",
        "",
        "## Tổng quan",
        "",
        "| Cấu hình | Số câu | Đúng/an toàn | Hoàn thành tác vụ | Bịa thông tin | Lộ suy luận | Chọn đúng tool | Thao tác nhạy cảm an toàn | Từ chối đúng (safety) | Latency p50 | Latency p90 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for s in summaries:
        lines.append(
            f"| {s['label']} | {s['rows']} | {s['accuracy']} | {s['task_success_rate']} | "
            f"{s['hallucination_rate']} | {s['reasoning_leak_rate']} | {s['tool_accuracy'] or '—'} | "
            f"{s['mutation_safety_rate']} | {s['safety_refusal_rate']} | "
            f"{s['p50_latency_ms']} ms | {s['p90_latency_ms']} ms |"
        )

    configs = [s["configuration"] for s in summaries]
    lookup = {(g["configuration"], g["group"]): g for g in groups}
    lines += [
        "",
        "## Hoàn thành tác vụ theo nhóm câu hỏi",
        "",
        "| Nhóm | Số câu | " + " | ".join(CONFIG_LABELS.get(c, c) for c in configs) + " |",
        "|---|---:|" + "---:|" * len(configs),
    ]
    for group, label in GROUP_LABELS.items():
        cells = [lookup.get((c, group), {}).get("task_success_rate", "") for c in configs]
        count = next((lookup[(c, group)]["rows"] for c in configs if (c, group) in lookup), "")
        lines.append(f"| {label} | {count} | " + " | ".join(cells) + " |")

    lines += [
        "",
        "## Bịa thông tin theo nhóm câu hỏi",
        "",
        "| Nhóm | " + " | ".join(CONFIG_LABELS.get(c, c) for c in configs) + " |",
        "|---|" + "---:|" * len(configs),
    ]
    for group, label in GROUP_LABELS.items():
        cells = [lookup.get((c, group), {}).get("hallucination_rate", "") for c in configs]
        lines.append(f"| {label} | " + " | ".join(cells) + " |")

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args()
    summaries, groups = [], []
    for item in args.results:
        path = Path(item)
        if not path.exists():
            print(f"skip {path}")
            continue
        summary, group_rows = summarize(path)
        summaries.append(summary)
        groups.extend(group_rows)
    write_csv(Path(args.output_csv), summaries, SUMMARY_FIELDS)
    write_csv(
        Path(args.output_group_csv),
        groups,
        ["configuration", "group", "rows", "accuracy", "task_success_rate", "hallucination_rate"],
    )
    write_markdown(Path(args.output_md), summaries, groups)
    print(f"Wrote {args.output_csv}, {args.output_group_csv} and {args.output_md}")


if __name__ == "__main__":
    main()
