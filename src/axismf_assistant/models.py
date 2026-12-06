"""Shared dataclasses and API schemas.

The API deliberately exposes no session identifier and stores no conversation
state. A client receives the answer for its current request only.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


@dataclass(frozen=True)
class Source:
    """An approved official source from ``config/sources.yaml``."""

    id: str
    title: str
    url: str
    publisher: str
    source_type: str
    schemes: tuple[str, ...]
    topics: tuple[str, ...]
    as_of: str
    last_verified: str
    domain: str = ""

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "url": self.url,
            "publisher": self.publisher,
            "source_type": self.source_type,
            "schemes": list(self.schemes),
            "topics": list(self.topics),
            "as_of": self.as_of,
            "last_verified": self.last_verified,
            "domain": self.domain,
        }


@dataclass(frozen=True)
class Fact:
    """A verified fact card derived from one approved official source."""

    id: str
    scheme: str
    topic: str
    answer: str
    source_id: str
    as_of: str
    keywords: tuple[str, ...] = ()
    question_patterns: tuple[str, ...] = ()


@dataclass(frozen=True)
class DocumentSection:
    """A cleaned section from an HTML page or a single PDF page."""

    source_id: str
    heading: str
    text: str
    page_number: int | None
    section_index: int
    content_type: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DocumentChunk:
    """A retrieval unit with source and scope metadata."""

    chunk_id: str
    source_id: str
    url: str
    title: str
    publisher: str
    scheme_key: str
    scheme_name: str
    plan_type: str
    section_heading: str
    page_number: int | None
    text: str
    chunk_type: str
    topic: str
    topics: tuple[str, ...]
    as_of: str
    last_verified: str
    source_type: str
    fact_id: str = ""
    ordinal: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def chroma_metadata(self) -> dict[str, str | int | float | bool]:
        """Flatten metadata to primitive Chroma-supported values."""

        return {
            "chunk_id": self.chunk_id,
            "source_id": self.source_id,
            "url": self.url,
            "title": self.title,
            "publisher": self.publisher,
            "scheme_key": self.scheme_key,
            "scheme_name": self.scheme_name,
            "plan_type": self.plan_type,
            "section_heading": self.section_heading,
            "page_number": self.page_number if self.page_number is not None else -1,
            "chunk_type": self.chunk_type,
            "topic": self.topic,
            "topics": ", ".join(self.topics),
            "as_of": self.as_of,
            "last_verified": self.last_verified,
            "source_type": self.source_type,
            "fact_id": self.fact_id,
            "ordinal": self.ordinal,
        }


@dataclass
class RetrievedChunk:
    chunk_id: str
    text: str
    score: float
    metadata: dict[str, Any]
    rank: int = 0

    @property
    def source_id(self) -> str:
        return str(self.metadata.get("source_id", ""))

    @property
    def chunk_type(self) -> str:
        return str(self.metadata.get("chunk_type", ""))

    def to_trace_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "score": round(float(self.score), 6),
            "source_id": self.source_id,
            "chunk_type": self.chunk_type,
            "topic": self.metadata.get("topic", ""),
            "scheme_key": self.metadata.get("scheme_key", ""),
            "source_type": self.metadata.get("source_type", ""),
        }


class ChatRequest(BaseModel):
    """A single stateless question."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=2000)


class Citation(BaseModel):
    source_id: str
    title: str
    url: str
    publisher: str
    as_of: str
    last_verified: str


class ResponseMeta(BaseModel):
    request_id: str
    generation_mode: Literal["guardrail", "extractive", "llm"]
    provider: str | None = None
    model: str | None = None
    retrieved_count: int = 0
    top_score: float | None = None
    query_hash: str
    scheme: str | None = None
    topic: str | None = None


class AssistantResponse(BaseModel):
    answer: str
    response_type: Literal["factual", "greeting", "refusal", "abstention", "error"]
    source_url: str | None = None
    source_title: str | None = None
    citation: Citation | None = None
    last_updated_from_sources: str | None = None
    disclaimer: str = "Facts-only. No investment advice."
    supporting_chunk_ids: list[str] = Field(default_factory=list)
    meta: ResponseMeta


@dataclass(frozen=True)
class QueryAnalysis:
    kind: str
    topics: tuple[str, ...] = ()
    schemes: tuple[str, ...] = ()
    reason: str = ""
    unsupported_scheme: str = ""
    wants_regular_plan: bool = False
