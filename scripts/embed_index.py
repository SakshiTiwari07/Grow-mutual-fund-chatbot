#!/usr/bin/env python3
"""Phases 3-4: embed chunks, write embeddings and rebuild the Chroma index.

Usage:
    .venv/bin/python scripts/embed_index.py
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
    print(f"[1/2] Loaded {len(chunks)} chunks from {chunks_path.relative_to(ROOT)}")

    store = VectorStore(settings)
    count = store.rebuild(chunks)
    print(f"[2/2] Embedded with {settings.embedding.model_name}")
    print(f"      embeddings: {settings.paths.embeddings_npy}")
    print(f"      metadata: {settings.paths.embedding_metadata}")
    print(f"      Chroma collection '{store.collection_name}': {count} vectors")
    print(f"      Chroma path: {settings.paths.chroma_dir}")


if __name__ == "__main__":
    main()
