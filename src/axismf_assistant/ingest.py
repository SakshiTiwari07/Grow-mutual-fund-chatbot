"""End-to-end ingestion: validate, fetch, extract, chunk, embed and index."""

from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .chunker import document_chunks, fact_chunks, chunking_report
from .config import SCHEME_LABELS, Settings, load_fact_registry, load_source_registry
from .fetcher import fetch_registry, write_manifest
from .loader import load_documents
from .models import DocumentChunk, DocumentSection, Source
from .vector_store import VectorStore, write_chunks


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _plan_type(source: Source) -> str:
    if source.source_type in {"scheme_page", "fund_leaflet"}:
        return "Direct Plan – Growth"
    if source.source_type in {"kim", "sid", "factsheet"}:
        return "All plans (KIM/SID)"
    return "Not applicable"


def write_sources_csv(settings: Settings, registry, report_by_id: dict[str, dict]) -> Path:
    path = settings.resolve(settings.paths.source_csv)
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "source_id",
        "url",
        "domain",
        "publisher",
        "document_title",
        "scheme_name",
        "plan_type",
        "source_type",
        "content_type",
        "publication_date",
        "retrieval_date",
        "last_verified",
        "status",
        "notes",
        "topics",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for source in registry.sources:
            row = report_by_id.get(source.id, {})
            status = "success" if row.get("status") == "success" else "failed"
            notes = "Loaded and extracted" if status == "success" else str(row.get("error", "load failed"))
            writer.writerow(
                {
                    "source_id": source.id,
                    "url": source.url,
                    "domain": source.domain,
                    "publisher": source.publisher,
                    "document_title": source.title,
                    "scheme_name": "; ".join(SCHEME_LABELS[item] for item in source.schemes),
                    "plan_type": _plan_type(source),
                    "source_type": source.source_type,
                    "content_type": row.get("content_type", ""),
                    "publication_date": source.as_of,
                    "retrieval_date": str(row.get("retrieval_date", ""))[:10],
                    "last_verified": source.last_verified,
                    "status": status,
                    "notes": notes,
                    "topics": "; ".join(source.topics),
                }
            )
    return path


def write_ingestion_report(
    settings: Settings,
    *,
    registry,
    entries: list[dict],
    load_report: dict,
    chunks: list[DocumentChunk],
    fact_count: int,
    collection_count: int,
    duration_seconds: float,
) -> Path:
    path = settings.resolve(settings.paths.ingestion_report)
    path.parent.mkdir(parents=True, exist_ok=True)
    ids = [chunk.chunk_id for chunk in chunks]
    payload = {
        "generated_at_utc": _utc_now(),
        "duration_seconds": round(duration_seconds, 3),
        "source_count": len(registry.sources),
        "fetched_source_count": sum(
            1 for entry in entries if entry["status"] in {"success", "cached", "cached_after_error"}
        ),
        "loaded_source_count": load_report["loaded_source_count"],
        "failed_source_count": load_report["failed_source_count"],
        "chunk_count": len(chunks),
        "unique_chunk_ids": len(set(ids)),
        "duplicate_chunk_ids": len(ids) - len(set(ids)),
        "official_document_chunks": sum(
            1 for chunk in chunks if chunk.chunk_type == "official_document"
        ),
        "verified_fact_chunks": fact_count,
        "collection_name": settings.embedding.collection_name,
        "vector_count": collection_count,
        "embedding_model": settings.embedding.model_name,
        "vector_db": "ChromaDB persistent client",
        "chroma_path": str(settings.resolve(settings.paths.chroma_dir)),
        "chunking": chunking_report(chunks, settings),
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def write_pipeline_evidence(
    settings: Settings,
    *,
    source_entries: list[dict],
    load_report: dict,
    chunks: list[DocumentChunk],
    collection_count: int,
    duration_seconds: float,
) -> Path:
    chunks_path = settings.resolve(settings.paths.chunks_json)
    embeddings_path = settings.resolve(settings.paths.embeddings_npy)
    embedding_meta = settings.resolve(settings.paths.embedding_metadata)
    payload = {
        "generated_at_utc": _utc_now(),
        "duration_seconds": round(duration_seconds, 2),
        "source_validation": {
            "approved_source_count": len(source_entries),
            "allowed_domains": list(settings.source_policy.allowed_domains),
            "https_required": settings.source_policy.require_https,
            "crawled_internal_links": False,
            "source_registry": str(settings.resolve(settings.paths.sources)),
            "sources_csv": str(settings.resolve(settings.paths.source_csv)),
        },
        "stages": {
            "fetch": {
                "fetched": len(source_entries),
                "successful": sum(
                    1 for entry in source_entries
                    if entry["status"] in {"success", "cached", "cached_after_error"}
                ),
                "failed": sum(1 for entry in source_entries if entry["status"] == "failed"),
                "pdf_sources": sum(
                    1 for entry in source_entries if "pdf" in entry.get("content_type", "").lower()
                ),
                "html_sources": sum(
                    1 for entry in source_entries if "html" in entry.get("content_type", "").lower()
                ),
                "manifest": str(settings.resolve(settings.paths.manifest)),
            },
            "load": {
                "loaded_sources": load_report["loaded_source_count"],
                "failed_sources": load_report["failed_source_count"],
                "total_characters": load_report["total_characters"],
                "loaded_pages": str(settings.resolve(settings.paths.loaded_pages)),
                "loading_report": str(settings.resolve(settings.paths.loading_report)),
            },
            "chunk": {
                "chunk_size": settings.ingestion.chunk_size,
                "chunk_overlap": settings.ingestion.chunk_overlap,
                "official_document_chunks": sum(
                    1 for chunk in chunks if chunk.chunk_type == "official_document"
                ),
                "verified_fact_chunks": sum(
                    1 for chunk in chunks if chunk.chunk_type == "verified_fact"
                ),
                "total_chunks": len(chunks),
                "chunks_json": str(chunks_path),
                "chunking_report": str(settings.resolve(settings.paths.chunk_report)),
            },
            "embed": {
                "model": settings.embedding.model_name,
                "dimensions": 384,
                "normalised": settings.embedding.normalize,
                "batch_size": settings.embedding.batch_size,
                "embeddings_npy": str(embeddings_path),
                "embedding_metadata": str(embedding_meta),
            },
            "index": {
                "backend": "ChromaDB persistent client",
                "collection": settings.embedding.collection_name,
                "vectors": collection_count,
                "path": str(settings.resolve(settings.paths.chroma_dir)),
                "ingestion_report": str(settings.resolve(settings.paths.ingestion_report)),
            },
        },
        "hashes": {
            "chunks_sha256": hashlib.sha256(chunks_path.read_bytes()).hexdigest(),
            "embeddings_sha256": hashlib.sha256(embeddings_path.read_bytes()).hexdigest()
            if embeddings_path.exists()
            else None,
        },
    }
    path = settings.root / "docs" / "pipeline_evidence.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def ingest(settings: Settings, *, refresh: bool = True, rebuild: bool = True) -> dict:
    started = datetime.now(timezone.utc)
    registry = load_source_registry(settings)
    facts = load_fact_registry(settings, registry)

    print(
        f"[1/6] Validated {len(registry.sources)} approved sources from "
        f"{', '.join(settings.source_policy.allowed_domains)}"
    )
    entries = fetch_registry(registry, settings, refresh=refresh)
    manifest_path = write_manifest(entries, settings, registry)
    print(f"      Wrote {manifest_path.relative_to(settings.root)}")

    print("[2/6] Loading approved HTML and PDF documents")
    records, load_report = load_documents(registry, entries, settings)
    print(
        f"      Loaded {len(records)}/{len(registry.sources)} sources; "
        f"failed {load_report['failed_source_count']}"
    )
    if len(records) < settings.source_policy.min_sources:
        raise RuntimeError(
            f"Only {len(records)} sources loaded; policy requires at least "
            f"{settings.source_policy.min_sources}. See the loading report."
        )

    report_by_id = {row["source_id"]: row for row in load_report["sources"]}
    chunks: list[DocumentChunk] = []
    print("[3/6] Chunking sections")
    for record in records:
        source = registry.by_id()[record["source_id"]]
        sections = [DocumentSection(**section) for section in record["sections"]]
        source_chunks = document_chunks(sections, source, settings)
        chunks.extend(source_chunks)
        print(f"      {source.id}: {len(sections)} section(s), {len(source_chunks)} chunks")

    print("[4/6] Adding verified fact cards")
    fact_units = fact_chunks(facts.facts, registry.by_id(), settings)
    chunks.extend(fact_units)
    chunks_path = write_chunks(chunks, settings)
    source_csv = write_sources_csv(settings, registry, report_by_id)
    print(
        f"      {len(chunks)} total chunks ({len(fact_units)} verified facts); "
        f"wrote {chunks_path.relative_to(settings.root)} and {source_csv.relative_to(settings.root)}"
    )

    print(f"[5/6] Embedding with {settings.embedding.model_name}")
    store = VectorStore(settings)
    if rebuild:
        count = store.rebuild(chunks)
    else:
        if store.count() == 0:
            count = store.rebuild(chunks)
        else:
            count = store.count()
            from .vector_store import export_collection

            export_collection(settings, store=store)
    print(f"      Chroma collection '{store.collection_name}' now has {count} vectors")

    duration = (datetime.now(timezone.utc) - started).total_seconds()
    ingestion_report = write_ingestion_report(
        settings,
        registry=registry,
        entries=entries,
        load_report=load_report,
        chunks=chunks,
        fact_count=len(fact_units),
        collection_count=count,
        duration_seconds=duration,
    )
    evidence = write_pipeline_evidence(
        settings,
        source_entries=entries,
        load_report=load_report,
        chunks=chunks,
        collection_count=count,
        duration_seconds=duration,
    )
    print(
        f"[6/6] Wrote {ingestion_report.relative_to(settings.root)} and "
        f"{evidence.relative_to(settings.root)}"
    )
    return {
        "sources": len(registry.sources),
        "loaded_sources": len(records),
        "chunks": len(chunks),
        "facts": len(fact_units),
        "vectors": count,
        "manifest": str(manifest_path),
        "duration_seconds": round(duration, 2),
    }
