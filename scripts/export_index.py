#!/usr/bin/env python3
"""Export the persistent ChromaDB collection for the serverless (Vercel) API.

Writes data/index/{vectors.npy, collection.json, manifest.json}: the exact ids,
embeddings, documents and metadata stored in ChromaDB. Ingestion runs this
automatically; run it manually after changing chroma_db/ by other means.

    .venv/bin/python scripts/export_index.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from axismf_assistant.config import Settings  # noqa: E402
from axismf_assistant.vector_store import export_collection  # noqa: E402


def main() -> None:
    manifest = export_collection(Settings.load(ROOT))
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
