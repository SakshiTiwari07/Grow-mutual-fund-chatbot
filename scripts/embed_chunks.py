#!/usr/bin/env python3
"""Phase 4: Generate embeddings for chunks.

Usage:
    .venv/bin/python scripts/embed_chunks.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from axismf_assistant.config import Settings  # noqa: E402
from axismf_assistant.embedder import (  # noqa: E402
    build_embedding_metadata,
    embed_texts,
    load_chunks,
    save_embeddings,
)


def main() -> None:
    settings = Settings.load(root=ROOT)
    settings.ensure_dirs()

    chunks = load_chunks(settings)
    texts = [str(c.get("text", "")) for c in chunks]
    if not texts:
        raise ValueError("No chunk texts found to embed.")

    print(f"[1/2] Embedding {len(texts)} chunks with {settings.embedding.model_name}")
    embeddings = embed_texts(texts, settings)

    if embeddings.shape[0] != len(chunks):
        raise ValueError(f"Embedding count mismatch: {embeddings.shape[0]} != {len(chunks)}")

    metadata = build_embedding_metadata(chunks, embeddings, settings)
    emb_path, meta_path = save_embeddings(embeddings, metadata, settings)

    print(f"[2/2] Saved embeddings: {emb_path.relative_to(ROOT)}")
    print(f"      Saved metadata:   {meta_path.relative_to(ROOT)}")
    print("\nSummary:")
    print(f"  chunks: {metadata['chunk_count']}")
    print(f"  dimensions: {metadata['dimensions']}")
    print(f"  model: {metadata['embedding_model']}")
    print(f"  normalized: {metadata['normalized']}")


if __name__ == "__main__":
    main()
