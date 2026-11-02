"""CLI: rebuild the active RAG index with the configured embedding provider."""

from __future__ import annotations

import argparse
import json

from src.rag_index import build_rag_index


def main() -> None:
    parser = argparse.ArgumentParser(description="Tạo lại RAG index cho AI Agent")
    parser.add_argument("--source", help="Đường dẫn CSV nguồn (tùy chọn)")
    parser.add_argument("--output", help="Đường dẫn Parquet đầu ra (tùy chọn)")
    args = parser.parse_args()

    kwargs = {}
    if args.source:
        kwargs["source_path"] = args.source
    if args.output:
        kwargs["output_path"] = args.output
    result = build_rag_index(**kwargs)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
