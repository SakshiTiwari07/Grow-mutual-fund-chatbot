"""Embedding generation for chunked documents."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from .config import Settings


def load_chunks(settings: Settings) -> list[dict[str, Any]]:
    path = settings.resolve(settings.paths.chunks_json)
    if not path.exists():
        raise FileNotFoundError(f"Missing chunks file: {path}. Run phase 3 first.")
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("chunks"), list):
        return data["chunks"]
    if isinstance(data, list):
        return data
    raise ValueError("chunks.json must contain a list of chunks or a dict with a 'chunks' list")


def _model_cache_name(model_name: str) -> str:
    # sentence-transformers accepts model name or local path
    return model_name


def embed_texts(texts: list[str], settings: Settings) -> np.ndarray:
    from sentence_transformers import SentenceTransformer

    model_name = _model_cache_name(settings.embedding.model_name)
    model = SentenceTransformer(model_name)
    embeddings = model.encode(
        texts,
        batch_size=settings.embedding.batch_size,
        show_progress_bar=True,
        normalize_embeddings=settings.embedding.normalize,
        convert_to_numpy=True,
    )
    if not isinstance(embeddings, np.ndarray):
        embeddings = np.asarray(embeddings)
    return embeddings.astype("float32")


def build_embedding_metadata(chunks: list[dict[str, Any]], embeddings: np.ndarray, settings: Settings) -> dict[str, Any]:
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "embedding_provider": "sentence-transformers",
        "embedding_model": settings.embedding.model_name,
        "dimensions": int(embeddings.shape[1]) if embeddings.ndim == 2 else 0,
        "chunk_count": len(chunks),
        "normalized": bool(settings.embedding.normalize),
        "batch_size": settings.embedding.batch_size,
        "chunks_file": settings.paths.chunks_json,
        "embeddings_file": settings.paths.embeddings_npy,
        "chunk_ids": [c.get("chunk_id") for c in chunks],
        "source_ids": [c.get("source_id") for c in chunks],
    }


def save_embeddings(embeddings: np.ndarray, metadata: dict[str, Any], settings: Settings) -> tuple[Path, Path]:
    emb_path = settings.resolve(settings.paths.embeddings_npy)
    meta_path = settings.resolve(settings.paths.embedding_metadata)
    emb_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    np.save(emb_path, embeddings)
    meta_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return emb_path, meta_path
