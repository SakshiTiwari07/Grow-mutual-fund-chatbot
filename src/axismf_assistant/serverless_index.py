"""Serverless retrieval: ONNX query embedding + exported ChromaDB collection.

The full pipeline (ingestion, ChromaDB, sentence-transformers/PyTorch) is too large
for a serverless function. At query time this module provides the same retrieval
with a small footprint:

* ``NumpyQueryEmbedder`` runs the *same* embedding model used for ingestion
  (sentence-transformers/all-MiniLM-L6-v2: 6-layer BERT) as a plain numpy forward
  pass over the model's own weights, exported by ``scripts/export_index.py`` to
  ``data/index/query_model/`` (float16 storage, float32 compute). Same
  post-processing as sentence-transformers: mean pooling over the attention mask,
  L2 normalisation, max 256 tokens.
* ``ExportedVectorStore`` loads ``data/index/`` — an export of the persistent
  ChromaDB collection (ids, embeddings, documents, metadata) written by
  ``scripts/export_index.py`` — and answers queries with exact cosine search,
  returning results in ChromaDB's ``collection.query`` shape.

Only numpy and tokenizers are needed; nothing is downloaded at runtime.
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any

import numpy as np

from .config import Settings

EXPORT_VECTORS = "vectors.npy"
EXPORT_RECORDS = "collection.json"
EXPORT_MANIFEST = "manifest.json"

QUERY_MODEL_WEIGHTS = "weights.npz"
QUERY_MODEL_TOKENIZER = "tokenizer.json"
QUERY_MODEL_CONFIG = "config.json"


def _erf(x: np.ndarray) -> np.ndarray:
    """Vectorised erf (Abramowitz & Stegun 7.1.26, |error| < 1.5e-7)."""
    sign = np.sign(x)
    a = np.abs(x)
    t = 1.0 / (1.0 + 0.3275911 * a)
    poly = t * (0.254829592 + t * (-0.284496736 + t * (1.421413741 + t * (-1.453152027 + t * 1.061405429))))
    return sign * (1.0 - poly * np.exp(-a * a))


def _gelu(x: np.ndarray) -> np.ndarray:
    return 0.5 * x * (1.0 + _erf(x / np.sqrt(2.0)))


def _layer_norm(x: np.ndarray, weight: np.ndarray, bias: np.ndarray, eps: float) -> np.ndarray:
    mean = x.mean(axis=-1, keepdims=True)
    var = ((x - mean) ** 2).mean(axis=-1, keepdims=True)
    return (x - mean) / np.sqrt(var + eps) * weight + bias


class NumpyQueryEmbedder:
    """Query-time embedder equivalent to SentenceTransformer(model).encode(normalize=True)."""

    def __init__(self, settings: Settings):
        self.model_dir = settings.resolve(settings.paths.query_model_dir)
        self.max_seq_length = settings.embedding.max_seq_length
        self.normalize = settings.embedding.normalize
        self._lock = threading.Lock()
        self._w: dict[str, np.ndarray] | None = None
        self._tokenizer = None
        self.config: dict[str, Any] = {}

    def _load(self) -> None:
        if self._w is not None:
            return
        with self._lock:
            if self._w is not None:
                return
            from tokenizers import Tokenizer

            weights_path = self.model_dir / QUERY_MODEL_WEIGHTS
            if not weights_path.exists():
                raise RuntimeError(f"Query model not found at {self.model_dir}; run scripts/export_index.py")
            self.config = json.loads((self.model_dir / QUERY_MODEL_CONFIG).read_text(encoding="utf-8"))
            tokenizer = Tokenizer.from_file(str(self.model_dir / QUERY_MODEL_TOKENIZER))
            tokenizer.enable_truncation(max_length=self.max_seq_length)
            tokenizer.enable_padding()
            with np.load(weights_path) as data:
                weights = {key: data[key].astype(np.float32) for key in data.files}
            self._tokenizer = tokenizer
            self._w = weights

    def _forward(self, input_ids: np.ndarray, type_ids: np.ndarray, attention: np.ndarray) -> np.ndarray:
        w = self._w
        assert w is not None
        cfg = self.config
        heads = int(cfg["num_attention_heads"])
        eps = float(cfg["layer_norm_eps"])
        batch, seq = input_ids.shape
        positions = np.arange(seq)[None, :]
        x = (
            w["embeddings.word_embeddings.weight"][input_ids]
            + w["embeddings.position_embeddings.weight"][positions]
            + w["embeddings.token_type_embeddings.weight"][type_ids]
        )
        x = _layer_norm(x, w["embeddings.LayerNorm.weight"], w["embeddings.LayerNorm.bias"], eps)
        hidden = x.shape[-1]
        head_dim = hidden // heads
        mask_bias = (1.0 - attention[:, None, None, :].astype(np.float32)) * np.float32(-1e9)

        def linear(t: np.ndarray, name: str) -> np.ndarray:
            return t @ w[f"{name}.weight"].T + w[f"{name}.bias"]

        def split(t: np.ndarray) -> np.ndarray:
            return t.reshape(batch, seq, heads, head_dim).transpose(0, 2, 1, 3)

        for i in range(int(cfg["num_hidden_layers"])):
            p = f"encoder.layer.{i}"
            q = split(linear(x, f"{p}.attention.self.query"))
            k = split(linear(x, f"{p}.attention.self.key"))
            v = split(linear(x, f"{p}.attention.self.value"))
            scores = q @ k.transpose(0, 1, 3, 2) / np.sqrt(head_dim) + mask_bias
            scores = scores - scores.max(axis=-1, keepdims=True)
            probs = np.exp(scores)
            probs = probs / probs.sum(axis=-1, keepdims=True)
            context = (probs @ v).transpose(0, 2, 1, 3).reshape(batch, seq, hidden)
            x = _layer_norm(
                linear(context, f"{p}.attention.output.dense") + x,
                w[f"{p}.attention.output.LayerNorm.weight"],
                w[f"{p}.attention.output.LayerNorm.bias"],
                eps,
            )
            ffn = linear(_gelu(linear(x, f"{p}.intermediate.dense")), f"{p}.output.dense")
            x = _layer_norm(ffn + x, w[f"{p}.output.LayerNorm.weight"], w[f"{p}.output.LayerNorm.bias"], eps)
        return x

    def encode(self, texts: list[str]) -> np.ndarray:
        self._load()
        assert self._tokenizer is not None
        encodings = self._tokenizer.encode_batch(list(texts))
        input_ids = np.asarray([e.ids for e in encodings], dtype=np.int64)
        type_ids = np.asarray([e.type_ids for e in encodings], dtype=np.int64)
        attention = np.asarray([e.attention_mask for e in encodings], dtype=np.int64)
        # errstate: macOS Accelerate BLAS can raise spurious FP flags in matmul (numpy>=2).
        with np.errstate(all="ignore"):
            token_embeddings = self._forward(input_ids, type_ids, attention)
        if not np.isfinite(token_embeddings).all():
            raise RuntimeError("Query embedding produced non-finite values")
        mask = attention[..., None].astype(np.float32)
        pooled = (token_embeddings * mask).sum(axis=1) / np.clip(mask.sum(axis=1), 1e-9, None)
        if self.normalize:
            pooled = pooled / np.clip(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12, None)
        return pooled.astype(np.float32)


def _matches(metadata: dict[str, Any], where: dict[str, Any] | None) -> bool:
    """Subset of Chroma's ``where`` filter: equality, $eq, $ne, $in, $nin, $and, $or."""
    if not where:
        return True
    for key, condition in where.items():
        if key == "$and":
            if not all(_matches(metadata, item) for item in condition):
                return False
            continue
        if key == "$or":
            if not any(_matches(metadata, item) for item in condition):
                return False
            continue
        value = metadata.get(key)
        if isinstance(condition, dict):
            for op, expected in condition.items():
                ok = {
                    "$eq": lambda: value == expected,
                    "$ne": lambda: value != expected,
                    "$in": lambda: value in expected,
                    "$nin": lambda: value not in expected,
                }.get(op)
                if ok is None:
                    raise ValueError(f"Unsupported where operator for exported index: {op}")
                if not ok():
                    return False
        elif value != condition:
            return False
    return True


class ExportedVectorStore:
    """Read-only, in-memory view of the exported ChromaDB collection.

    Duck-types the parts of ``VectorStore`` the retriever uses: ``count()``,
    ``_encode()`` and ``collection.query(...)``.
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        self.export_dir = settings.resolve(settings.paths.vector_export_dir)
        self.collection_name = settings.embedding.collection_name
        self.embedder = NumpyQueryEmbedder(settings)
        self._vectors: np.ndarray | None = None
        self._ids: list[str] = []
        self._documents: list[str] = []
        self._metadatas: list[dict[str, Any]] = []
        self.manifest: dict[str, Any] = {}

    def _load(self) -> None:
        if self._vectors is not None:
            return
        vectors_path = self.export_dir / EXPORT_VECTORS
        records_path = self.export_dir / EXPORT_RECORDS
        if not vectors_path.exists() or not records_path.exists():
            self._vectors = np.zeros((0, 0), dtype=np.float32)
            return
        manifest_path = self.export_dir / EXPORT_MANIFEST
        self.manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
        if self.manifest.get("embedding_model") not in (None, self.settings.embedding.model_name):
            raise RuntimeError(
                "Exported index was built with a different embedding model "
                f"({self.manifest.get('embedding_model')}); re-run scripts/export_index.py"
            )
        records = json.loads(records_path.read_text(encoding="utf-8"))
        vectors = np.load(vectors_path).astype(np.float32)
        if vectors.shape[0] != len(records["ids"]):
            raise RuntimeError("Exported index is inconsistent: vector and record counts differ")
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        self._vectors = vectors / np.clip(norms, 1e-12, None)
        self._ids = [str(i) for i in records["ids"]]
        self._documents = [str(d or "") for d in records["documents"]]
        self._metadatas = [dict(m or {}) for m in records["metadatas"]]

    @property
    def collection(self) -> "ExportedVectorStore":
        return self

    def count(self) -> int:
        self._load()
        assert self._vectors is not None
        return int(self._vectors.shape[0])

    def _encode(self, texts: list[str]) -> np.ndarray:
        return self.embedder.encode(texts)

    def query(
        self,
        query_embeddings: list[list[float]],
        n_results: int,
        include: list[str] | None = None,
        where: dict[str, Any] | None = None,
    ) -> dict[str, list[list[Any]]]:
        self._load()
        assert self._vectors is not None
        out: dict[str, list[list[Any]]] = {"ids": [], "documents": [], "metadatas": [], "distances": []}
        candidates = np.asarray(
            [i for i, meta in enumerate(self._metadatas) if _matches(meta, where)], dtype=np.int64
        )
        for embedding in query_embeddings:
            q = np.asarray(embedding, dtype=np.float32)
            q = q / max(float(np.linalg.norm(q)), 1e-12)
            if candidates.size == 0:
                for key in out:
                    out[key].append([])
                continue
            with np.errstate(all="ignore"):
                sims = self._vectors[candidates] @ q
            k = max(1, min(int(n_results), candidates.size))
            order = np.argsort(-sims, kind="stable")[:k]
            picked = candidates[order]
            out["ids"].append([self._ids[i] for i in picked])
            out["documents"].append([self._documents[i] for i in picked])
            out["metadatas"].append([self._metadatas[i] for i in picked])
            # Chroma "cosine" space distance = 1 - cosine similarity.
            out["distances"].append([float(1.0 - s) for s in sims[order]])
        return out


def vectors_sha256(vectors: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(vectors, dtype=np.float32).tobytes()).hexdigest()
