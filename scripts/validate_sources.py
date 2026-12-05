#!/usr/bin/env python3
"""Phase 0: validate the approved source registry and write validation evidence.

Usage:
    .venv/bin/python scripts/validate_sources.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from axismf_assistant.config import (  # noqa: E402
    SCHEME_LABELS,
    Settings,
    load_fact_registry,
    load_source_registry,
)


def main() -> None:
    settings = Settings.load(root=ROOT)
    registry = load_source_registry(settings)
    facts = load_fact_registry(settings, registry)

    by_type = Counter(source.source_type for source in registry.sources)
    by_domain = Counter(source.domain for source in registry.sources)
    by_scheme = Counter(
        scheme for source in registry.sources for scheme in (source.schemes or ("general",))
    )
    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "reviewed_on": registry.reviewed_on,
        "allowed_domains": list(settings.source_policy.allowed_domains),
        "require_https": settings.source_policy.require_https,
        "crawled_internal_links": False,
        "source_count": len(registry.sources),
        "fact_count": len(facts.facts),
        "schemes": {key: SCHEME_LABELS[key] for key in settings.project.scheme_keys},
        "source_types": dict(sorted(by_type.items())),
        "domains": dict(sorted(by_domain.items())),
        "scheme_coverage": dict(sorted(by_scheme.items())),
        "sources": [
            {
                "source_id": source.id,
                "url": source.url,
                "domain": source.domain,
                "host_path": urlsplit(source.url).path,
                "publisher": source.publisher,
                "source_type": source.source_type,
                "schemes": list(source.schemes),
                "topics": list(source.topics),
                "as_of": source.as_of,
                "last_verified": source.last_verified,
            }
            for source in registry.sources
        ],
    }

    output = ROOT / "docs" / "source_validation.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"Validated {len(registry.sources)} approved sources across {len(by_domain)} domains")
    print(f"Verified fact cards: {len(facts.facts)}")
    print(f"Source types: {dict(sorted(by_type.items()))}")
    print(f"Wrote {output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
