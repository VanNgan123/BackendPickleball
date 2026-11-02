"""Generate a dependency-free HTML chart from summary_metrics.csv."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate summary chart HTML.")
    parser.add_argument("--input", default="evaluation/summary_metrics.csv")
    parser.add_argument("--output", default="evaluation/summary_chart.html")
    return parser.parse_args()


def pct_to_float(value: str) -> float:
    text = (value or "").strip().replace("%", "")
    if not text:
        return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def load_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def bar(label: str, value: float, color: str) -> str:
    width = max(0.0, min(value, 100.0))
    return f"""
      <div class="bar-row">
        <div class="label">{label}</div>
        <div class="track"><div class="bar" style="width:{width:.1f}%;background:{color}"></div></div>
        <div class="value">{value:.1f}%</div>
      </div>
    """


def main() -> None:
    args = parse_args()
    rows = load_rows(Path(args.input))
    colors = ["#2563eb", "#9333ea", "#16a34a"]

    sections = []
    for index, row in enumerate(rows):
        color = colors[index % len(colors)]
        sections.append(
            f"""
            <section>
              <h2>{row.get('configuration', '')}</h2>
              {bar('Accuracy', pct_to_float(row.get('accuracy', '')), color)}
              {bar('Task success', pct_to_float(row.get('task_success_rate', '')), color)}
              {bar('Hallucination', pct_to_float(row.get('hallucination_rate', '')), '#dc2626')}
              <p>Rows: {row.get('rows', '0')} | Scored: {row.get('scored_rows', '0')} | Avg latency: {row.get('avg_latency_ms', '')} ms</p>
            </section>
            """
        )

    html = f"""<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <title>Benchmark Summary Chart</title>
  <style>
    body {{
      font-family: Arial, sans-serif;
      margin: 32px;
      color: #111827;
      background: #f8fafc;
    }}
    h1 {{ margin-bottom: 20px; }}
    section {{
      background: #ffffff;
      border: 1px solid #e5e7eb;
      border-radius: 8px;
      padding: 20px;
      margin-bottom: 16px;
      max-width: 900px;
    }}
    h2 {{ margin: 0 0 14px; font-size: 20px; }}
    .bar-row {{
      display: grid;
      grid-template-columns: 140px 1fr 72px;
      gap: 12px;
      align-items: center;
      margin: 10px 0;
    }}
    .track {{
      height: 18px;
      background: #e5e7eb;
      border-radius: 999px;
      overflow: hidden;
    }}
    .bar {{ height: 100%; }}
    .value {{ text-align: right; font-variant-numeric: tabular-nums; }}
    p {{ color: #4b5563; margin-bottom: 0; }}
  </style>
</head>
<body>
  <h1>Bang bieu do ket qua benchmark</h1>
  {''.join(sections) if sections else '<p>Chua co du lieu summary.</p>'}
</body>
</html>
"""

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
