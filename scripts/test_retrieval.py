#!/usr/bin/env python3
"""Interactive retrieval smoke test (Chroma semantic search only).

Usage:
    .venv/bin/python scripts/test_retrieval.py "What is the ELSS lock-in period?"
    .venv/bin/python scripts/test_retrieval.py   # prompts for a query
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from axismf_assistant.config import Settings  # noqa: E402
from axismf_assistant.retriever import IndexNotReadyError, Retriever  # noqa: E402


def main() -> None:
    query = " ".join(sys.argv[1:]).strip()
    if not query:
        query = input("Query: ").strip()
    if not query:
        raise SystemExit("Provide a query as an argument or at the prompt.")

    settings = Settings.load(root=ROOT)
    retriever = Retriever(settings)
    try:
        count = retriever.count()
    except Exception as exc:  # pragma: no cover - defensive CLI
        raise SystemExit(f"Vector store error: {exc}") from exc

    if count == 0:
        raise SystemExit("Chroma index is empty. Run: .venv/bin/python scripts/ingest.py --offline")

    chunks = retriever.retrieve(query)
    relevant = retriever.filter_by_threshold(chunks)

    print(f"Collection: {settings.embedding.collection_name} ({count} vectors)")
    print(f"top_k={settings.retrieval.top_k}  min_score={settings.retrieval.min_score}")
    print(f"Query: {query}")
    print(f"Retrieved {len(chunks)} chunks; {len(relevant)} above threshold\n")

    for chunk in chunks:
        flag = "" if chunk.score >= settings.retrieval.min_score else " (below min_score)"
        print(f"{chunk.rank}. score={chunk.score:.4f}{flag}")
        print(f"   chunk_id: {chunk.chunk_id}")
        print(f"   source_id: {chunk.metadata.get('source_id')}  scheme: {chunk.metadata.get('scheme_key')}")
        preview = chunk.text.replace("\n", " ").strip()
        if len(preview) > 160:
            preview = preview[:157] + "..."
        print(f"   text: {preview}\n")


if __name__ == "__main__":
    try:
        main()
    except IndexNotReadyError as exc:
        raise SystemExit(str(exc)) from exc