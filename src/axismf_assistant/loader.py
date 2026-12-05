"""Clean HTML/PDF extraction and loading-stage artifacts."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pymupdf
from bs4 import BeautifulSoup

from .config import SCHEME_LABELS, Settings
from .models import DocumentSection, Source
from .text_utils import compact_text, dedupe_preserve, normalize_text

NOISE_TAGS = (
    "script",
    "style",
    "noscript",
    "svg",
    "nav",
    "footer",
    "header",
    "form",
    "iframe",
    "aside",
    "button",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean_html(raw: bytes) -> tuple[str, str, list[DocumentSection], int]:
    soup = BeautifulSoup(raw, "lxml")
    page_title = compact_text(soup.title.get_text(" ", strip=True)) if soup.title else ""
    for tag in soup.find_all(NOISE_TAGS):
        tag.decompose()
    for element in soup.select(
        '[class*="cookie" i], [id*="cookie" i], [aria-label*="cookie" i], '
        '[class*="consent" i], [id*="consent" i]'
    ):
        element.decompose()
    if soup.body is None:
        return page_title, "", [], 0

    lines = [
        compact_text(line)
        for line in soup.body.get_text("\n", strip=True).splitlines()
    ]
    lines = [line for line in lines if line and line != "\u200b"]
    lines = dedupe_preserve(lines)

    heading_tags = soup.find_all(["h1", "h2", "h3", "h4"])
    headings = {
        compact_text(tag.get_text(" ", strip=True))
        for tag in heading_tags
        if compact_text(tag.get_text(" ", strip=True))
    }

    sections: list[DocumentSection] = []
    current_heading = page_title or "Document"
    current_lines: list[str] = []
    section_index = 0

    def flush() -> None:
        nonlocal section_index, current_lines
        text = "\n".join(current_lines).strip()
        if text:
            sections.append(
                DocumentSection(
                    source_id="",
                    heading=current_heading[:180],
                    text=text,
                    page_number=None,
                    section_index=section_index,
                    content_type="html",
                )
            )
            section_index += 1
        current_lines = []

    for line in lines:
        if line in headings and len(line) <= 180:
            flush()
            current_heading = line
        else:
            current_lines.append(line)
    flush()

    if not sections:
        text = "\n".join(lines)
        if text:
            sections.append(
                DocumentSection(
                    source_id="",
                    heading=current_heading[:180],
                    text=text,
                    page_number=None,
                    section_index=0,
                    content_type="html",
                )
            )
    content = "\n\n".join(
        f"{section.heading}\n{section.text}" if section.heading else section.text
        for section in sections
    ).strip()
    return page_title, content, sections, 0


def _clean_pdf(path: Path, settings: Settings) -> tuple[str, str, list[DocumentSection], int]:
    sections: list[DocumentSection] = []
    page_texts: list[str] = []
    with pymupdf.open(path) as document:
        page_count = min(document.page_count, settings.ingestion.pdf_max_pages)
        metadata_title = compact_text(str(document.metadata.get("title") or ""))
        for index in range(page_count):
            page = document.load_page(index)
            text = normalize_text(page.get_text("text"))
            if not text:
                continue
            lines = [compact_text(line) for line in text.splitlines() if compact_text(line)]
            heading = ""
            for line in lines[:4]:
                if 3 <= len(line) <= 160 and not line.lower().startswith(("page ", "axis mutual fund")):
                    heading = line
                    break
            if not heading:
                heading = f"Page {index + 1}"
            page_text = "\n".join(lines)
            sections.append(
                DocumentSection(
                    source_id="",
                    heading=heading[:180],
                    text=page_text,
                    page_number=index + 1,
                    section_index=len(sections),
                    content_type="pdf",
                )
            )
            page_texts.append(page_text)
    content = "\n\n".join(page_texts).strip()
    return metadata_title, content, sections, page_count


def _infer_content_type(path: Path) -> str:
    return "pdf" if path.suffix.lower() == ".pdf" else "html"


def load_source_sections(
    source: Source,
    path: Path,
    settings: Settings,
) -> tuple[str, str, list[DocumentSection], int]:
    """Return document title, clean content, sections and page count."""

    if not path.exists() or path.stat().st_size == 0:
        raise FileNotFoundError(f"raw file missing for {source.id}: {path}")
    content_type = _infer_content_type(path)
    if content_type == "pdf":
        title, content, sections, pages = _clean_pdf(path, settings)
    else:
        raw = path.read_bytes()
        try:
            title, content, sections, pages = _clean_html(raw)
        except Exception as exc:
            raise ValueError(f"HTML extraction failed for {source.id}: {exc}") from exc
    title = title or source.title
    content = content[: settings.ingestion.html_max_chars]
    hydrated = [
        DocumentSection(
            source_id=source.id,
            heading=section.heading,
            text=section.text,
            page_number=section.page_number,
            section_index=section.section_index,
            content_type=section.content_type,
        )
        for section in sections
    ]
    return title, content, hydrated, pages


def load_documents(
    registry,
    entries: list[dict],
    settings: Settings,
) -> tuple[list[dict], dict[str, Any]]:
    """Load every fetched source and write processed + loading report artifacts."""

    entry_by_id = {entry["id"]: entry for entry in entries}
    records: list[dict] = []
    report_sources: list[dict] = []
    started = datetime.now(timezone.utc)

    for source in registry.sources:
        entry = entry_by_id.get(source.id, {})
        started_source = datetime.now(timezone.utc)
        row: dict[str, Any] = {
            "source_id": source.id,
            "title": source.title,
            "url": source.url,
            "publisher": source.publisher,
            "source_type": source.source_type,
            "scheme_name": ", ".join(SCHEME_LABELS[item] for item in source.schemes),
            "plan_type": "Direct Plan – Growth" if source.schemes else "Not applicable",
            "publication_date": source.as_of,
            "last_verified": source.last_verified,
            "retrieval_date": _utc_now(),
            "content_type": _infer_content_type(Path(entry.get("path", ""))),
            "status": "failed",
            "sections": 0,
            "pages": 0,
            "characters": 0,
            "duration_seconds": 0.0,
            "error": entry.get("error", ""),
        }
        path_value = entry.get("path")
        try:
            if not path_value:
                raise FileNotFoundError("source was not fetched")
            path = Path(path_value)
            title, content, sections, pages = load_source_sections(source, path, settings)
            if not sections or not content:
                raise ValueError("no readable text extracted")
            record = {
                "source_id": source.id,
                "title": title or source.title,
                "url": source.url,
                "publisher": source.publisher,
                "source_type": source.source_type,
                "schemes": list(source.schemes),
                "scheme_name": ", ".join(SCHEME_LABELS[item] for item in source.schemes),
                "plan_type": "Direct Plan – Growth" if source.schemes else "Not applicable",
                "topics": list(source.topics),
                "publication_date": source.as_of,
                "last_verified": source.last_verified,
                "retrieval_date": row["retrieval_date"],
                "content_type": row["content_type"],
                "raw_path": str(path),
                "content": content,
                "sections": [section.to_dict() for section in sections],
            }
            records.append(record)
            row.update(
                {
                    "status": "success",
                    "sections": len(sections),
                    "pages": pages,
                    "characters": len(content),
                }
            )
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {normalize_text(str(exc))[:500]}"
        finally:
            row["duration_seconds"] = round(
                (datetime.now(timezone.utc) - started_source).total_seconds(), 3
            )
            report_sources.append(row)

    loaded_path = settings.resolve(settings.paths.loaded_pages)
    loaded_path.parent.mkdir(parents=True, exist_ok=True)
    loaded_path.write_text(
        json.dumps(
            {
                "generated_at_utc": _utc_now(),
                "reviewed_on": registry.reviewed_on,
                "document_count": len(records),
                "documents": records,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    report = {
        "generated_at_utc": _utc_now(),
        "duration_seconds": round((datetime.now(timezone.utc) - started).total_seconds(), 3),
        "approved_source_count": len(registry.sources),
        "loaded_source_count": len(records),
        "failed_source_count": sum(1 for row in report_sources if row["status"] == "failed"),
        "html_sources": sum(1 for row in report_sources if row["content_type"] == "html"),
        "pdf_sources": sum(1 for row in report_sources if row["content_type"] == "pdf"),
        "total_characters": sum(row["characters"] for row in report_sources),
        "sources": report_sources,
    }
    report_path = settings.resolve(settings.paths.loading_report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return records, report
