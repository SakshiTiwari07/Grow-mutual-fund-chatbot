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
    chunk_total = len(json.loads(chunks_path.read_text(encoding="utf-8")))

    print("Artifact check: OK")
    print(f"Chroma vectors: {count} (chunks.json records: {chunk_total})")
    if count == 0:
        raise SystemExit("Chroma is empty — run scripts/ingest.py")
    if count != chunk_total:
        print(f"WARNING: vector count ({count}) != chunk count ({chunk_total})")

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