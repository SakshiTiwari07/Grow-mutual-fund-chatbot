"""Section-aware chunking with stable IDs and provenance metadata."""

from __future__ import annotations

import hashlib
from collections import Counter
from typing import Iterable

from .config import SCHEME_LABELS, Settings
from .models import DocumentChunk, DocumentSection, Fact, Source
from .text_utils import compact_text, normalize_text


def _plan_type(source: Source) -> str:
    if source.source_type in {"scheme_page", "fund_leaflet"}:
        return "Direct Plan – Growth"
    if source.source_type in {"kim", "sid", "factsheet"}:
        return "All plans (Direct facts are sourced separately)"
    return "Not applicable"


def _split_piece(text: str, size: int, overlap: int) -> list[str]:
    """Split on paragraph, sentence or word boundaries with overlap."""

    text = normalize_text(text)
    if len(text) <= size:
        return [text] if text else []
    pieces: list[str] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(start + size, length)
        if end < length:
            window = text[start:end]
            candidates = [
                window.rfind("\n\n"),
                window.rfind("\n"),
                max(window.rfind(". "), window.rfind("? "), window.rfind("! ")),
                window.rfind(" "),
            ]
            split_at = max(candidates)
            if split_at > int(size * 0.55):
                end = start + split_at + 1
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= length:
            break
        next_start = max(end - overlap, start + 1)
        # Avoid starting in the middle of a word.
        if next_start < length and not text[next_start].isspace():
            space = text.find(" ", next_start, min(next_start + 40, length))
            if space != -1:
                next_start = space + 1
        start = next_start
    return pieces


def _chunk_id(source_id: str, page_number: int | None, section_index: int, ordinal: int) -> str:
    page = page_number if page_number is not None else 0
    return f"{source_id}-p{page:03d}-s{section_index:03d}-c{ordinal:03d}"


def document_chunks(
    sections: Iterable[DocumentSection],
    source: Source,
    settings: Settings,
) -> list[DocumentChunk]:
    scheme_key = source.schemes[0] if source.schemes else "general"
    scheme_name = SCHEME_LABELS.get(scheme_key, "General / educational")
    plan = _plan_type(source)
    topic = source.topics[0] if source.topics else "general"
    chunks: list[DocumentChunk] = []

    for section in sections:
        heading = compact_text(section.heading) or source.title
        raw_text = normalize_text(section.text)
        if not raw_text:
            continue
        pieces = _split_piece(raw_text, settings.ingestion.chunk_size, settings.ingestion.chunk_overlap)
        for ordinal, piece in enumerate(pieces):
            text = piece
            if heading.lower() not in piece[: max(80, len(heading) + 5)].lower():
                text = f"{heading}\n{piece}"
            if len(text) < settings.ingestion.min_chunk_chars:
                continue
            chunk_id = _chunk_id(source.id, section.page_number, section.section_index, ordinal)
            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    source_id=source.id,
                    url=source.url,
                    title=source.title,
                    publisher=source.publisher,
                    scheme_key=scheme_key,
                    scheme_name=scheme_name,
                    plan_type=plan,
                    section_heading=heading,
                    page_number=section.page_number,
                    text=text,
                    chunk_type="official_document",
                    topic=topic,
                    topics=source.topics,
                    as_of=source.as_of,
                    last_verified=source.last_verified,
                    source_type=source.source_type,
                    ordinal=ordinal,
                )
            )
    return chunks


def fact_chunks(
    facts: Iterable[Fact],
    sources_by_id: dict[str, Source],
    settings: Settings,
) -> list[DocumentChunk]:
    chunks: list[DocumentChunk] = []
    for fact in facts:
        source = sources_by_id[fact.source_id]
        text = (
            f"{fact.answer}\n"
            f"Question examples: {' '.join(fact.question_patterns[:2])}\n"
            f"Keywords: {' '.join(fact.keywords)}"
        ).strip()
        chunks.append(
            DocumentChunk(
                chunk_id=f"fact-{fact.id}",
                source_id=source.id,
                url=source.url,
                title=source.title,
                publisher=source.publisher,
                scheme_key=fact.scheme,
                scheme_name=SCHEME_LABELS.get(fact.scheme, "General / educational"),
                plan_type="Direct Plan – Growth" if fact.scheme != "general" else "Not applicable",
                section_heading=f"Verified fact: {fact.topic}",
                page_number=None,
                text=text,
                chunk_type="verified_fact",
                topic=fact.topic,
                topics=(fact.topic,),
                as_of=fact.as_of,
                last_verified=source.last_verified,
                source_type=source.source_type,
                fact_id=fact.id,
                ordinal=0,
            )
        )
    return chunks


def chunking_report(chunks: list[DocumentChunk], settings: Settings) -> dict:
    by_source = Counter(chunk.source_id for chunk in chunks)
    by_type = Counter(chunk.chunk_type for chunk in chunks)
    by_scheme = Counter(chunk.scheme_key for chunk in chunks)
    lengths = [len(chunk.text) for chunk in chunks]
    text_hashes = [hashlib.sha256(chunk.text.encode("utf-8")).hexdigest() for chunk in chunks]
    return {
        "strategy": "section-aware + recursive character windows with overlap",
        "chunk_size": settings.ingestion.chunk_size,
        "chunk_overlap": settings.ingestion.chunk_overlap,
        "min_chunk_chars": settings.ingestion.min_chunk_chars,
        "total_chunks": len(chunks),
        "official_document_chunks": by_type.get("official_document", 0),
        "verified_fact_chunks": by_type.get("verified_fact", 0),
        "unique_chunk_ids": len({chunk.chunk_id for chunk in chunks}),
        "duplicate_text_chunks": len(text_hashes) - len(set(text_hashes)),
        "average_characters": round(sum(lengths) / len(lengths), 2) if lengths else 0,
        "min_characters": min(lengths) if lengths else 0,
        "max_characters": max(lengths) if lengths else 0,
        "by_source": dict(sorted(by_source.items())),
        "by_chunk_type": dict(sorted(by_type.items())),
        "by_scheme": dict(sorted(by_scheme.items())),
        "note": (
            "Verified fact cards are included alongside official document chunks so a precise, "
            "source-backed answer can be selected without mixing plans or schemes."
        ),
    }
