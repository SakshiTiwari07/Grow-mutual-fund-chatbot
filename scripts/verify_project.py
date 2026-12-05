#!/usr/bin/env python3
"""Verify implementation phases: artifacts, index health, and evaluation."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from axismf_assistant.config import Settings  # noqa: E402
from axismf_assistant.retriever import Retriever  # noqa: E402

REQUIRED_PATHS = [
    "sources.csv",
    "config/sources.yaml",
    "config/facts.yaml",
    "config/config.yaml",
    "data/processed/loaded_pages.json",
    "data/chunks/chunks.json",
    "data/embeddings/embeddings.npy",
    "data/embeddings/embedding_metadata.json",
    "docs/pipeline_evidence.json",
    "docs/disclaimer_snippet.txt",
    "evaluation/test_questions.json",
    "evaluation/sample_qa.md",
    "README.md",
]


def verify_serverless_export(settings: Settings) -> None:
    """The serverless index (data/index) must be an exact export of ChromaDB, and the
    numpy query embedder must reproduce the sentence-transformers embeddings."""
    import numpy as np

    from axismf_assistant.serverless_index import ExportedVectorStore
    from axismf_assistant.vector_store import VectorStore

    chroma = VectorStore(settings)
    exported = ExportedVectorStore(settings)
    if exported.count() == 0:
        raise SystemExit("Serverless export missing — run scripts/export_index.py")
    data = chroma.collection.get(include=["embeddings"])
    order = sorted(range(len(data["ids"])), key=lambda i: data["ids"][i])
    chroma_ids = [data["ids"][i] for i in order]
    chroma_vecs = np.asarray([data["embeddings"][i] for i in order], dtype=np.float32)
    exp_vecs = np.load(settings.resolve(settings.paths.vector_export_dir) / "vectors.npy")
    if exported._ids != chroma_ids or not np.array_equal(exp_vecs, chroma_vecs):
        raise SystemExit("Serverless export is stale vs ChromaDB — run scripts/export_index.py")

    probes = [
        "What is the expense ratio of Axis Large Cap Fund Direct Plan?",
        "How can I download my capital-gains statement?",
    ]
    cos = (chroma._encode(probes) * exported._encode(probes)).sum(axis=1)
    if float(cos.min()) < 0.9999:
        raise SystemExit(f"Numpy query embedder diverges from sentence-transformers (cosine {cos.min():.6f})")
    print(f"Serverless export: OK ({len(chroma_ids)} vectors identical to ChromaDB; "
          f"query-embedding cosine vs torch {cos.min():.6f})")


def main() -> None:
    settings = Settings.load(root=ROOT)
    missing = [p for p in REQUIRED_PATHS if not (ROOT / p).is_file()]
    if missing:
        print("MISSING artifacts:")
        for p in missing:
            print(f"  - {p}")
        raise SystemExit(1)

    retriever = Retriever(settings)
    count = retriever.count()
    chunks_path = settings.resolve(settings.paths.chunks_json)
    chunks_data = json.loads(chunks_path.read_text(encoding="utf-8"))
    chunk_total = len(chunks_data["chunks"] if isinstance(chunks_data, dict) else chunks_data)

    print("Artifact check: OK")
    print(f"Chroma vectors: {count} (chunks.json records: {chunk_total})")
    if count == 0:
        raise SystemExit("Chroma is empty — run scripts/ingest.py")
    if count != chunk_total:
        print(f"WARNING: vector count ({count}) != chunk count ({chunk_total})")

    verify_serverless_export(settings)

    print("\nRunning evaluation (scripts/evaluate.py)...")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/evaluate.py")],
        cwd=ROOT,
        check=False,
    )
    if proc.returncode != 0:
        raise SystemExit(proc.returncode)

    results_path = settings.resolve(settings.paths.evaluation_results)
    summary = json.loads(results_path.read_text(encoding="utf-8"))["summary"]
    print("\nEvaluation:", json.dumps(summary, indent=2))
    if summary.get("passed") != summary.get("total_questions"):
        raise SystemExit("Evaluation did not pass all questions.")
    print("\nProject verification: PASSED")


if __name__ == "__main__":
    main()