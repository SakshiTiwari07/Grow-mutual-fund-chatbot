#!/usr/bin/env python3
"""Phase 5: Embed chunks and store them in ChromaDB.

Usage:
    .venv/bin/python scripts/ingest_chroma.py

This is the standalone equivalent of the indexing half of ``scripts/ingest.py``.
It reads ``data/chunks/chunks.json`` and rebuilds the persistent Chroma
collection with the current embedding model, then runs a sample query.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from axismf_assistant.config import Settings  # noqa: E402
from axismf_assistant.models import DocumentChunk  # noqa: E402
from axismf_assistant.vector_store import VectorStore  # noqa: E402


def main() -> None:
    settings = Settings.load(root=ROOT)
    settings.ensure_dirs()

    chunks_path = settings.resolve(settings.paths.chunks_json)
    if not chunks_path.exists():
        raise FileNotFoundError(
            f"Missing {chunks_path}. Run phase 2 first (scripts/chunk_sources.py)."
        )

    payload = json.loads(chunks_path.read_text(encoding="utf-8"))
    chunks = [DocumentChunk(**row) for row in payload["chunks"]]
    print(f"[1/3] Loaded {len(chunks)} chunks from {chunks_path.relative_to(ROOT)}")

    store = VectorStore(settings)
    count = store.rebuild(chunks)
    print(f"[2/3] Embedded with {settings.embedding.model_name}")
    print(f"      Collection '{store.collection_name}' now has {count} vectors")

    print("[3/3] Running sample similarity query")
    query = "What is the expense ratio of Axis Large Cap Fund Direct Plan?"
    results = store.query(query, n_results=3)
    for index, hit in enumerate(results, start=1):
        print(
            f"      {index}. {hit.chunk_id} | score={hit.score:.4f} | "
            f"source={hit.metadata.get('source_id')} | "
            f"scheme={hit.metadata.get('scheme_key')}"
        )

    print("\nSummary:")
    print(f"  chunks_input: {len(chunks)}")
    print(f"  collection_count: {count}")
    print(f"  persist_directory: {settings.paths.chroma_dir}")
    print(f"  embeddings: {settings.paths.embeddings_npy}")
    print(f"  metadata: {settings.paths.embedding_metadata}")


if __name__ == "__main__":
    main()
