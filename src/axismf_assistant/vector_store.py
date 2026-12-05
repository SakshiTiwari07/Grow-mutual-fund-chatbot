"""Embedding generation and persistent ChromaDB storage."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

import chromadb
import numpy as np
from sentence_transformers import SentenceTransformer

from .config import Settings
from .models import DocumentChunk, RetrievedChunk
from .text_utils import normalize_text


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_chunks(chunks: Sequence[DocumentChunk], settings: Settings) -> Path:
    from .chunker import chunking_report

    ids = [chunk.chunk_id for chunk in chunks]
    if len(ids) != len(set(ids)):
        raise ValueError("Chunk IDs are not unique; refusing to write duplicates")

    path = settings.resolve(settings.paths.chunks_json)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "generated_at_utc": _utc_now(),
                "chunk_count": len(chunks),
                "strategy": "section-aware",
                "chunks": [chunk.to_dict() for chunk in chunks],
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    jsonl_path = settings.resolve(settings.paths.chunks_jsonl)
    jsonl_path.parent.mkdir(parents=True, exist_ok=True)
    with jsonl_path.open("w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(json.dumps(chunk.to_dict(), ensure_ascii=False) + "\n")

    report_path = settings.resolve(settings.paths.chunk_report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report = chunking_report(list(chunks), settings)
    report["generated_at_utc"] = _utc_now()
    report["chunks_file"] = str(path)
    report["chunks_jsonl"] = str(jsonl_path)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


class VectorStore:
    """Thin Chroma wrapper that always uses the configured embedding model."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.persist_dir = settings.resolve(settings.paths.chroma_dir)
        self.collection_name = settings.embedding.collection_name
        self._model: SentenceTransformer | None = None
        self._client = None
        self._collection = None

    @property
    def model(self) -> SentenceTransformer:
        if self._model is None:
            self._model = SentenceTransformer(self.settings.embedding.model_name)
        return self._model

    @property
    def client(self):
        if self._client is None:
            self.persist_dir.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=str(self.persist_dir))
        return self._client

    @property
    def collection(self):
        if self._collection is None:
            self._collection = self.client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    def count(self) -> int:
        return int(self.collection.count())

    def _encode(self, texts: list[str]) -> np.ndarray:
        vectors = self.model.encode(
            texts,
            batch_size=self.settings.embedding.batch_size,
            show_progress_bar=len(texts) > 64,
            normalize_embeddings=self.settings.embedding.normalize,
            convert_to_numpy=True,
        )
        return np.asarray(vectors, dtype=np.float32)

    def rebuild(self, chunks: Sequence[DocumentChunk]) -> int:
        if not chunks:
            raise ValueError("Cannot build an index from zero chunks")
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        try:
            self.client.delete_collection(self.collection_name)
        except Exception:
            pass
        self._collection = self.client.create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

        texts = [chunk.text for chunk in chunks]
        embeddings = self._encode(texts)
        if embeddings.shape[0] != len(chunks):
            raise RuntimeError("Embedding count does not match chunk count")

        embedding_path = self.settings.resolve(self.settings.paths.embeddings_npy)
        embedding_path.parent.mkdir(parents=True, exist_ok=True)
        np.save(embedding_path, embeddings)
        metadata_path = self.settings.resolve(self.settings.paths.embedding_metadata)
        metadata_path.parent.mkdir(parents=True, exist_ok=True)
        metadata = {
            "embedding_provider": "sentence-transformers",
            "embedding_model": self.settings.embedding.model_name,
            "dimensions": int(embeddings.shape[1]),
            "chunk_count": len(chunks),
            "normalized": self.settings.embedding.normalize,
            "dtype": str(embeddings.dtype),
            "batch_size": self.settings.embedding.batch_size,
            "collection_name": self.collection_name,
            "created_at_utc": _utc_now(),
            "embedding_shape": list(embeddings.shape),
            "chunk_ids": [chunk.chunk_id for chunk in chunks],
            "embeddings_file": str(embedding_path),
        }
        metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")

        batch_size = 256
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start : start + batch_size]
            self.collection.upsert(
                ids=[chunk.chunk_id for chunk in batch],
                embeddings=embeddings[start : start + len(batch)],
                documents=[chunk.text for chunk in batch],
                metadatas=[chunk.chroma_metadata() for chunk in batch],
            )
        return self.count()

    def query(
        self,
        text: str,
        *,
        n_results: int,
        where: dict | None = None,
    ) -> list[RetrievedChunk]:
        count = self.count()
        if count == 0:
            return []
        n_results = max(1, min(int(n_results), count))
        vector = self._encode([normalize_text(text)])[0]
        result = self.collection.query(
            query_embeddings=[vector],
            n_results=n_results,
            where=where,
            include=["documents", "metadatas", "distances"],
        )
        ids = (result.get("ids") or [[]])[0]
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        chunks: list[RetrievedChunk] = []
        for index, chunk_id in enumerate(ids):
            distance = float(distances[index]) if index < len(distances) else 1.0
            score = 1.0 - distance
            chunks.append(
                RetrievedChunk(
                    chunk_id=str(chunk_id),
                    text=str(documents[index]) if index < len(documents) else "",
                    score=score,
                    metadata=dict(metadatas[index] or {}) if index < len(metadatas) else {},
                    rank=index + 1,
                )
            )
        return chunks

    def clear(self) -> None:
        try:
            self.client.delete_collection(self.collection_name)
        except Exception:
            pass
        self._collection = None


def remove_index(settings: Settings) -> None:
    """Optional maintenance helper used by tests, not by normal ingestion."""

    path = settings.resolve(settings.paths.chroma_dir)
    if path.exists():
        shutil.rmtree(path)
