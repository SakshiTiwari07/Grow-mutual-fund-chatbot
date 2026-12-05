#!/usr/bin/env python3
"""Phase 2: chunk loaded documents and verified fact cards.

Usage:
    .venv/bin/python scripts/chunk_sources.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from axismf_assistant.chunker import chunking_report, document_chunks, fact_chunks  # noqa: E402
from axismf_assistant.config import (  # noqa: E402
    Settings,
    load_fact_registry,
    load_source_registry,
)
from axismf_assistant.models import DocumentSection  # noqa: E402
from axismf_assistant.vector_store import write_chunks  # noqa: E402


def main() -> None:
    settings = Settings.load(root=ROOT)
    settings.ensure_dirs()

    loaded_path = settings.resolve(settings.paths.loaded_pages)
    if not loaded_path.exists():
        raise FileNotFoundError(
            f"Missing {loaded_path}. Run phase 1 first (scripts/load_sources.py)."
        )

    registry = load_source_registry(settings)
    facts = load_fact_registry(settings, registry)
    loaded_pages = json.loads(loaded_path.read_text(encoding="utf-8"))
    documents = loaded_pages.get("documents", [])

    print(f"[1/2] Loaded {len(documents)} processed documents from {loaded_path.relative_to(ROOT)}")

    chunks = []
    for record in documents:
        source = registry.by_id()[record["source_id"]]
        sections = [DocumentSection(**section) for section in record["sections"]]
        chunks.extend(document_chunks(sections, source, settings))
    chunks.extend(fact_chunks(facts.facts, registry.by_id(), settings))

    chunks_path = write_chunks(chunks, settings)
    report = chunking_report(chunks, settings)
    print(f"[2/2] Wrote chunks: {chunks_path.relative_to(ROOT)}")
    print(f"      Wrote chunk report: {settings.paths.chunk_report}")
    print("\nSummary:")
    print(f"  total_chunks: {report['total_chunks']}")
    print(f"  official_document_chunks: {report['official_document_chunks']}")
    print(f"  verified_fact_chunks: {report['verified_fact_chunks']}")
    print(f"  average_characters: {report['average_characters']}")


if __name__ == "__main__":
    main()
