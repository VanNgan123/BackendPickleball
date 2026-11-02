"""Compatibility entry point for rebuilding the active local RAG index.

The chatbot API itself runs from src.main. This file no longer starts a second
Gemini-based API, so the local setup has a single source of truth.
"""

try:
    from embedding.rebuild_rag import main
except ModuleNotFoundError:  # Support: python embedding/main.py
    from rebuild_rag import main


if __name__ == "__main__":
    main()
