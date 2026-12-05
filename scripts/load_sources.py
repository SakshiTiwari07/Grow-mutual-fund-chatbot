#!/usr/bin/env python3
"""Phase 1: fetch approved sources and extract/load documents.

Usage:
    .venv/bin/python scripts/load_sources.py
    .venv/bin/python scripts/load_sources.py --offline   # reuse files in data/raw
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from axismf_assistant.config import Settings, load_source_registry  # noqa: E402
from axismf_assistant.fetcher import fetch_registry, write_manifest  # noqa: E402
from axismf_assistant.loader import load_documents  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 1 - load approved Axis/SEBI/AMFI sources")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Reuse raw files already present under data/raw instead of re-fetching.",
    )
    args = parser.parse_args()

    settings = Settings.load(root=ROOT)
    settings.ensure_dirs()
    registry = load_source_registry(settings)

    print(f"[1/3] Validated {len(registry.sources)} approved sources from config/sources.yaml")
    entries = fetch_registry(registry, settings, refresh=not args.offline)
    manifest_path = write_manifest(entries, settings, registry)
    print(f"[2/3] Fetched/cached {len(entries)} sources. Manifest: {manifest_path.relative_to(ROOT)}")

    records, report = load_documents(registry, entries, settings)
    print(f"[3/3] Loaded {len(records)} documents")
    print(f"      loaded_pages: {settings.paths.loaded_pages}")
    print(f"      loading_report: {settings.paths.loading_report}")
    print("\nSummary:")
    print(f"  loaded_sources: {report['loaded_source_count']}/{report['approved_source_count']}")
    print(f"  failed_sources: {report['failed_source_count']}")
    print(f"  total_characters: {report['total_characters']}")


if __name__ == "__main__":
    main()
