"""Retrieval from ChromaDB for user queries."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .text_utils import query_hash
from .config import Settings, load_source_registry
from .models import RetrievedChunk


class IndexNotReadyError(RuntimeError):
    pass


class Retriever:
    def __init__(self, settings: Settings):
        self.settings = settings
        if settings.retrieval.backend == "export":
            from .serverless_index import ExportedVectorStore

            self.store = ExportedVectorStore(settings)
        else:
            from .vector_store import VectorStore

            self.store = VectorStore(settings)
        self.sources = load_source_registry(settings)

    def _embed_query(self, query: str) -> list[float]:
        # Use same embedding model as index
        vec = self.store._encode([query])[0]
        return vec.astype(float).tolist()

    def retrieve(self, query: str, *, top_k: int | None = None, where: dict[str, Any] | None = None) -> list[RetrievedChunk]:
        count = self.store.count()
        if count == 0:
            raise IndexNotReadyError("Chroma collection is empty. Run ingestion first.")

        k = top_k or self.settings.retrieval.top_k
        q_emb = self._embed_query(query)
        kwargs: dict[str, Any] = {
            "query_embeddings": [q_emb],
            "n_results": min(k, count),
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where
        res = self.store.collection.query(**kwargs)

        ids = (res.get("ids") or [[]])[0]
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]

        out: list[RetrievedChunk] = []
        for i, cid in enumerate(ids):
            dist = float(dists[i]) if i < len(dists) and dists[i] is not None else 1.0
            score = 1.0 - dist  # cosine distance -> similarity score
            out.append(
                RetrievedChunk(
                    chunk_id=str(cid),
                    text=str(docs[i]) if i < len(docs) else "",
                    score=score,
                    metadata=dict(metas[i]) if i < len(metas) and metas[i] else {},
                    rank=i + 1,
                )
            )
        return out

    def filter_by_threshold(self, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
        min_score = float(self.settings.retrieval.min_score)
        return [c for c in chunks if c.score >= min_score]

    def count(self) -> int:
        return self.store.count()

    def log_retrieval(self, query: str, query_type: str, chunks: list[RetrievedChunk], decision: str) -> Path:
        log_dir = self.settings.resolve(self.settings.paths.retrieval_logs_dir)
        ts = datetime.now(timezone.utc)
        payload = {
            "timestamp_utc": ts.isoformat(),
            "query_hash": query_hash(query),
            "query_type": query_type,
            "top_k": self.settings.retrieval.top_k,
            "min_score": self.settings.retrieval.min_score,
            "decision": decision,
            "results": [
                {
                    "rank": c.rank,
                    "chunk_id": c.chunk_id,
                    "score": round(c.score, 6),
                    "source_id": c.metadata.get("source_id"),
                    "source_url": c.metadata.get("url"),
                    "scheme_key": c.metadata.get("scheme_key"),
                    "section_heading": c.metadata.get("section_heading"),
                    "page_number": c.metadata.get("page_number"),
                }
                for c in chunks
            ],
        }
        if self.settings.privacy.log_raw_questions:
            payload["query"] = query
        name = f"retrieval_{ts.strftime('%Y%m%dT%H%M%S%fZ')}.json"
        path = log_dir / name
        try:  # logging must never break an answer (e.g. read-only serverless filesystem)
            log_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        except OSError:
            pass
        return path
