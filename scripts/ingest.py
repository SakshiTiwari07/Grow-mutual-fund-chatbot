#!/usr/bin/env python3
"""Build the official-source index.

Usage:
    .venv/bin/python scripts/ingest.py
    .venv/bin/python scripts/ingest.py --offline   # reuse downloaded raws
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from axismf_assistant.config import Settings  # noqa: E402
from axismf_assistant.ingest import ingest  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest approved Axis/SEBI/AMFI sources")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Reuse raw files already present under data/raw instead of re-fetching.",
    )
    parser.add_argument(
        "--no-rebuild",
        action="store_true",
        help="Keep an existing non-empty collection instead of rebuilding it.",
    )
    args = parser.parse_args()
    settings = Settings.load(root=ROOT)
    result = ingest(settings, refresh=not args.offline, rebuild=not args.no_rebuild)
    print("\nIngestion complete:")
    for key, value in result.items():
        print(f"  {key}: {value}")


if __name__ == "__main__":
    main()
