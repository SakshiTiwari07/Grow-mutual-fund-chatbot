"""Controlled fetching of the explicitly allow-listed source URLs.

The fetcher never follows links discovered in HTML. Redirects are validated
against the same domain allow-list before any response body is stored.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import requests

from .config import Settings, SourceRegistry
from .text_utils import normalize_text

CONTENT_TYPE_EXTENSIONS = {
    "application/pdf": ".pdf",
    "text/html": ".html",
    "application/xhtml+xml": ".html",
    "text/plain": ".txt",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extension(source_id: str, content_type: str, url: str) -> str:
    content_type = (content_type or "").split(";")[0].strip().lower()
    if content_type in CONTENT_TYPE_EXTENSIONS:
        return CONTENT_TYPE_EXTENSIONS[content_type]
    path_suffix = Path(urlsplit(url).path).suffix.lower()
    if path_suffix in {".pdf", ".html", ".htm", ".txt"}:
        return ".html" if path_suffix == ".htm" else path_suffix
    if "pdf" in content_type:
        return ".pdf"
    if "html" in content_type:
        return ".html"
    return ".bin"


def _domain_allowed(url: str, settings: Settings) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return host in settings.source_policy.allowed_domains


def fetch_registry(registry: SourceRegistry, settings: Settings, *, refresh: bool = True) -> list[dict]:
    """Fetch every approved URL once and return manifest entries.

    A previously downloaded raw file is reused when ``refresh`` is false. If a
    refresh fails but a prior snapshot exists, the snapshot is retained and the
    failure is recorded instead of silently dropping the source.
    """

    raw_dir = settings.resolve(settings.paths.raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": settings.source_policy.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/pdf,text/plain;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-IN,en;q=0.9",
        }
    )

    entries: list[dict] = []
    for source in registry.sources:
        started = datetime.now(timezone.utc)
        existing = sorted(raw_dir.glob(f"{source.id}.*"))
        existing = [path for path in existing if path.suffix in {".pdf", ".html", ".txt", ".bin"}]
        entry: dict = {
            "id": source.id,
            "url": source.url,
            "domain": source.domain,
            "title": source.title,
            "publisher": source.publisher,
            "source_type": source.source_type,
            "schemes": list(source.schemes),
            "publication_date": source.as_of,
            "last_verified": source.last_verified,
            "retrieval_date": _utc_now(),
            "status": "pending",
            "http_status": None,
            "content_type": "",
            "path": str(existing[0]) if existing else "",
            "bytes": existing[0].stat().st_size if existing else 0,
            "sha256": hashlib.sha256(existing[0].read_bytes()).hexdigest() if existing else "",
            "final_url": source.url,
            "duration_seconds": 0.0,
            "error": "",
        }

        if not refresh and existing:
            entry["status"] = "cached"
            entry["content_type"] = "application/pdf" if existing[0].suffix == ".pdf" else "text/html"
            entries.append(entry)
            continue

        try:
            with session.get(
                source.url,
                timeout=settings.source_policy.request_timeout_seconds,
                allow_redirects=True,
                stream=True,
            ) as response:
                entry["http_status"] = response.status_code
                entry["final_url"] = response.url
                response.raise_for_status()
                if not _domain_allowed(response.url, settings):
                    raise ValueError(f"redirected outside allow-listed domains: {response.url}")

                content_type = (response.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                entry["content_type"] = content_type
                extension = _extension(source.id, content_type, source.url)
                target = raw_dir / f"{source.id}{extension}"

                blocks: list[bytes] = []
                total = 0
                for block in response.iter_content(chunk_size=64 * 1024):
                    if not block:
                        continue
                    total += len(block)
                    if total > settings.source_policy.max_bytes:
                        raise ValueError(
                            f"source exceeds max_bytes ({settings.source_policy.max_bytes})"
                        )
                    blocks.append(block)
                payload = b"".join(blocks)
                if not payload:
                    raise ValueError("empty response body")
                target.write_bytes(payload)
                entry.update(
                    {
                        "status": "success",
                        "path": str(target),
                        "bytes": len(payload),
                        "sha256": hashlib.sha256(payload).hexdigest(),
                    }
                )
        except Exception as exc:  # Record per-source failure; do not hide it.
            entry["error"] = f"{type(exc).__name__}: {normalize_text(str(exc))[:500]}"
            if existing:
                entry["status"] = "cached_after_error"
                entry["path"] = str(existing[0])
                entry["bytes"] = existing[0].stat().st_size
                entry["sha256"] = hashlib.sha256(existing[0].read_bytes()).hexdigest()
                entry["content_type"] = "application/pdf" if existing[0].suffix == ".pdf" else "text/html"
            else:
                entry["status"] = "failed"
        finally:
            entry["duration_seconds"] = round(
                (datetime.now(timezone.utc) - started).total_seconds(), 3
            )
        entries.append(entry)

    session.close()
    return entries


def write_manifest(entries: list[dict], settings: Settings, registry: SourceRegistry) -> Path:
    path = settings.resolve(settings.paths.manifest)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at_utc": _utc_now(),
        "reviewed_on": registry.reviewed_on,
        "approved_source_count": len(registry.sources),
        "successful": sum(
            1 for entry in entries if entry["status"] in {"success", "cached", "cached_after_error"}
        ),
        "failed": sum(1 for entry in entries if entry["status"] == "failed"),
        "sources": entries,
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
