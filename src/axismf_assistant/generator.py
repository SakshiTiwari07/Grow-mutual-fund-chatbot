"""Answer generation with guardrails, retrieval, and configurable LLM."""

from __future__ import annotations

import json
import os
import logging
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from .config import SCHEME_LABELS, Settings, load_source_registry
from .models import AssistantResponse, Citation, QueryAnalysis, ResponseMeta, RetrievedChunk
from .query_classifier import classify_query, detect_schemes
from .retriever import Retriever
from .text_utils import query_hash


EDUCATIONAL_SOURCE = {
    "title": "SEBI Investor Education - Mutual Funds",
    "url": "https://investor.sebi.gov.in/ssis/investing-through-mutual-funds-01.html",
    "publisher": "SEBI Investor Education",
    "source_id": "sebi-investing-mf",
    "as_of": "2026-12-05",
    "last_verified": "2026-12-05",
}


def _sentence_split(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", (text or "").strip())
    if not text:
        return []
    # simple sentence split
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(])", text)
    return [p.strip() for p in parts if p.strip()]


def _limit_sentences(text: str, max_sentences: int = 3) -> str:
    sents = _sentence_split(text)
    if not sents:
        return text.strip()
    return " ".join(sents[:max_sentences]).strip()


logger = logging.getLogger(__name__)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


def _post_with_retry(url: str, *, timeout: int, retries: int = 3, **kwargs: Any) -> requests.Response:
    """POST with bounded retry on rate limits / transient server errors (honours Retry-After)."""
    for attempt in range(retries + 1):
        resp = requests.post(url, timeout=timeout, **kwargs)
        if resp.status_code not in RETRYABLE_STATUS or attempt == retries:
            resp.raise_for_status()
            return resp
        try:
            delay = float(resp.headers.get("retry-after", ""))
        except ValueError:
            delay = 2.0 * (attempt + 1)
        time.sleep(min(max(delay, 0.5), 15.0))
    raise RuntimeError("unreachable")


def _safe_json_log(path: Path, payload: dict[str, Any]) -> None:
    # Logging must never break an answer (e.g. read-only serverless filesystem).
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except OSError as exc:
        logger.warning("Could not write answer log (%s)", type(exc).__name__)


class LLMClient:
    def __init__(self, settings: Settings):
        self.settings = settings

    def provider_config(self) -> dict[str, Any]:
        provider = (self.settings.llm.provider or "groq").lower()
        providers = self.settings.llm.providers or {}
        cfg = providers.get(provider, {}) or {}
        if isinstance(cfg, dict):
            return dict(cfg)
        # dataclass or object with attributes
        return {
            "base_url": getattr(cfg, "base_url", ""),
            "api_key_env": getattr(cfg, "api_key_env", ""),
            "style": getattr(cfg, "style", "openai"),
        }

    def is_configured(self) -> bool:
        cfg = self.provider_config()
        env_name = cfg.get("api_key_env")
        if not env_name:
            return False
        return bool(os.getenv(str(env_name)))

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        provider = (self.settings.llm.provider or "groq").lower()
        cfg = self.provider_config()
        style = (cfg.get("style") or "openai").lower()
        env_name = cfg.get("api_key_env")
        api_key = os.getenv(str(env_name)) if env_name else None
        if not api_key:
            raise RuntimeError(f"Missing API key env var: {env_name}")

        model = self.settings.llm.model
        temperature = float(self.settings.llm.temperature)
        max_tokens = int(self.settings.llm.max_tokens)
        timeout = int(self.settings.llm.timeout_seconds)

        if style == "openai":
            base_url = str(cfg.get("base_url", "")).rstrip("/")
            url = f"{base_url}/chat/completions"
            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            payload = {
                "model": model,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            resp = _post_with_retry(url, headers=headers, json=payload, timeout=timeout)
            data = resp.json()
            return (
                data.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
                .strip()
            )

        if style == "anthropic":
            base_url = str(cfg.get("base_url", "https://api.anthropic.com/v1")).rstrip("/")
            url = f"{base_url}/messages"
            headers = {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            }
            payload = {
                "model": model,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
            }
            resp = _post_with_retry(url, headers=headers, json=payload, timeout=timeout)
            data = resp.json()
            parts = data.get("content", [])
            return "\n".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()

        if style == "gemini":
            base_url = str(cfg.get("base_url", "https://generativelanguage.googleapis.com/v1beta")).rstrip("/")
            url = f"{base_url}/models/{model}:generateContent?key={api_key}"
            payload = {
                "contents": [{"parts": [{"text": system_prompt + "\n\n" + user_prompt}]}],
                "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
            }
            resp = _post_with_retry(url, json=payload, timeout=timeout)
            data = resp.json()
            candidates = data.get("candidates", [])
            if not candidates:
                return ""
            parts = candidates[0].get("content", {}).get("parts", [])
            return "\n".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()

        raise RuntimeError(f"Unsupported LLM provider style: {style}")


class Assistant:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.retriever = Retriever(settings)
        self.llm = LLMClient(settings)
        self.sources = load_source_registry(settings)

    def _last_updated(self) -> str:
        # Use latest last_verified/retrieval date from approved sources; fallback to today
        dates = []
        for s in self.sources.sources:
            for v in (s.last_verified, s.as_of):
                if v:
                    dates.append(str(v))
        if dates:
            return sorted(dates)[-1]
        return datetime.now(timezone.utc).date().isoformat()

    def _log_answer(self, payload: dict[str, Any]) -> None:
        log_dir = self.settings.resolve(self.settings.paths.answer_logs_dir)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        _safe_json_log(log_dir / f"answer_{ts}.json", payload)

    def _response(self, *, answer: str, response_type: str, source_url: str | None, source_title: str | None,
                  citation: Citation | None, supporting_chunk_ids: list[str], generation_mode: str,
                  query: str, top_score: float | None = None, retrieved_count: int = 0,
                  scheme: str | None = None, topic: str | None = None) -> AssistantResponse:
        last_updated = self._last_updated()
        resp = AssistantResponse(
            answer=answer,
            response_type=response_type,  # type: ignore[arg-type]
            source_url=source_url,
            source_title=source_title,
            citation=citation,
            last_updated_from_sources=last_updated,
            disclaimer=self.settings.project.disclaimer,
            supporting_chunk_ids=supporting_chunk_ids,
            meta=ResponseMeta(
                request_id=str(uuid.uuid4()),
                generation_mode=generation_mode,  # type: ignore[arg-type]
                provider=self.settings.llm.provider,
                model=self.settings.llm.model,
                retrieved_count=retrieved_count,
                top_score=top_score,
                query_hash=query_hash(query),
                scheme=scheme,
                topic=topic,
            ),
        )
        log_payload: dict[str, Any] = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            # Privacy: store only a stable hash of the question unless raw logging is enabled.
            "query_hash": query_hash(query),
            "response_type": response_type,
            "answer": answer,
            "source_url": source_url,
            "source_title": source_title,
            "supporting_chunk_ids": supporting_chunk_ids,
            "generation_mode": generation_mode,
            "provider": self.settings.llm.provider,
            "model": self.settings.llm.model,
            "last_updated_from_sources": last_updated,
        }
        if self.settings.privacy.log_raw_questions:
            log_payload["query"] = query
        self._log_answer(log_payload)
        return resp

    def _greeting(self, query: str) -> AssistantResponse:
        answer = (
            "Hi, welcome to Axis Mutual Fund! We are here to answer your questions based only on facts. "
            f"{self.settings.project.disclaimer}"
        )
        return self._response(
            answer=answer,
            response_type="greeting",
            source_url=None,
            source_title=None,
            citation=None,
            supporting_chunk_ids=[],
            generation_mode="guardrail",
            query=query,
            topic="greeting",
        )

    def _refusal(self, query: str, reason: str) -> AssistantResponse:
        answer = (
            "I can only provide factual information about the selected Axis Mutual Fund schemes and cannot give investment advice or recommendations. "
            "Please ask a factual question such as expense ratio, exit load, minimum SIP, lock-in, riskometer, or benchmark."
        )
        answer = _limit_sentences(answer, 3)
        citation = Citation(
            source_id=EDUCATIONAL_SOURCE["source_id"],
            title=EDUCATIONAL_SOURCE["title"],
            url=EDUCATIONAL_SOURCE["url"],
            publisher=EDUCATIONAL_SOURCE["publisher"],
            as_of=EDUCATIONAL_SOURCE["as_of"],
            last_verified=EDUCATIONAL_SOURCE["last_verified"],
        )
        return self._response(
            answer=answer,
            response_type="refusal",
            source_url=citation.url,
            source_title=citation.title,
            citation=citation,
            supporting_chunk_ids=[],
            generation_mode="guardrail",
            query=query,
            topic=reason,
        )

    def _pii_response(self, query: str) -> AssistantResponse:
        answer = (
            "Please do not share personal information such as PAN, Aadhaar, bank account details, OTP, email, or phone number. "
            "I can only answer factual questions about the selected Axis Mutual Fund schemes using official public sources."
        )
        answer = _limit_sentences(answer, 3)
        citation = Citation(
            source_id=EDUCATIONAL_SOURCE["source_id"],
            title=EDUCATIONAL_SOURCE["title"],
            url=EDUCATIONAL_SOURCE["url"],
            publisher=EDUCATIONAL_SOURCE["publisher"],
            as_of=EDUCATIONAL_SOURCE["as_of"],
            last_verified=EDUCATIONAL_SOURCE["last_verified"],
        )
        return self._response(
            answer=answer,
            response_type="refusal",
            source_url=citation.url,
            source_title=citation.title,
            citation=citation,
            supporting_chunk_ids=[],
            generation_mode="guardrail",
            query=query,
            topic="pii_detected",
        )

    def _abstain(self, query: str, chunks: list[RetrievedChunk], reason: str = "insufficient_evidence") -> AssistantResponse:
        # Use top source if available, else educational source
        if chunks:
            top = chunks[0]
            source_url = str(top.metadata.get("url") or EDUCATIONAL_SOURCE["url"])
            source_title = str(top.metadata.get("title") or EDUCATIONAL_SOURCE["title"])
            citation = Citation(
                source_id=str(top.metadata.get("source_id") or "unknown"),
                title=source_title,
                url=source_url,
                publisher=str(top.metadata.get("publisher") or ""),
                as_of=str(top.metadata.get("as_of") or self._last_updated()),
                last_verified=str(top.metadata.get("last_verified") or self._last_updated()),
            )
            supporting = [c.chunk_id for c in chunks[:3]]
        else:
            citation = Citation(
                source_id=EDUCATIONAL_SOURCE["source_id"],
                title=EDUCATIONAL_SOURCE["title"],
                url=EDUCATIONAL_SOURCE["url"],
                publisher=EDUCATIONAL_SOURCE["publisher"],
                as_of=EDUCATIONAL_SOURCE["as_of"],
                last_verified=EDUCATIONAL_SOURCE["last_verified"],
            )
            source_url = citation.url
            source_title = citation.title
            supporting = []

        answer = (
            "I could not find this information in the current approved knowledge base for the selected Axis Mutual Fund schemes. "
            "Please ask a factual question covered by the official sources, or check the cited official page."
        )
        answer = _limit_sentences(answer, 3)
        return self._response(
            answer=answer,
            response_type="abstention",
            source_url=source_url,
            source_title=source_title,
            citation=citation,
            supporting_chunk_ids=supporting,
            generation_mode="guardrail",
            query=query,
            top_score=chunks[0].score if chunks else None,
            retrieved_count=len(chunks),
            topic=reason,
        )

    def _build_context(self, chunks: list[RetrievedChunk]) -> str:
        blocks = []
        for c in chunks:
            meta = c.metadata
            blocks.append(
                f"[chunk_id={c.chunk_id} | source_id={meta.get('source_id')} | title={meta.get('title')} | "
                f"url={meta.get('url')} | scheme={meta.get('scheme_name')} | plan={meta.get('plan_type')} | "
                f"section={meta.get('section_heading')} | page={meta.get('page_number')}]\n{c.text}"
            )
        return "\n\n---\n\n".join(blocks)

    def _extractive_answer(self, query: str, chunks: list[RetrievedChunk]) -> str:
        # Simple fallback: use the most relevant chunk text, trimmed.
        top = chunks[0]
        text = top.text or ""
        # Clean common fact-chunk artifacts
        text = re.sub(r"(?im)^question topic:.*$", "", text)
        text = re.sub(r"(?im)^answer:\s*", "", text)
        text = re.sub(r"(?is)\bquestion examples?:.*$", "", text)
        text = re.sub(r"(?im)^tell me .*?$", "", text)
        text = re.sub(r"\s+", " ", text).strip()
        return _limit_sentences(text, 3)

    def _call_llm(self, query: str, chunks: list[RetrievedChunk]) -> str:
        context = self._build_context(chunks[:5])
        system_prompt = (
            "You are Axis MF Assistant, a facts-only FAQ assistant for selected Axis Mutual Fund schemes (Direct Plan Growth only). "
            "Answer using ONLY the provided context. Do not guess. Do not give investment advice, recommendations, or return predictions. "
            "Do not mix Direct and Regular plans or different schemes. "
            "Keep the answer to at most 3 sentences. "
            "If the context does not contain the answer, reply exactly with: ABSTAIN"
        )
        user_prompt = (
            f"User question: {query}\n\n"
            f"Approved source context:\n{context}\n\n"
            "Return only the answer text (max 3 sentences). No markdown links, no extra citations."
        )
        text = self.llm.generate(system_prompt, user_prompt)
        # Reasoning models (e.g. Qwen3) may emit <think>...</think>; never surface it.
        text = re.sub(r"(?is)<think>.*?(</think>|$)", "", text or "").strip()
        return text

    def _is_unsupported_scheme_query(self, query: str) -> bool:
        lower = query.lower()
        supported = ["large cap", "largecap", "flexi cap", "flexicap", "elss", "tax saver", "mid cap", "midcap"]
        # mentions axis fund-like name but not one of supported schemes
        if "small cap" in lower or "smallcap" in lower:
            return True
        # If user mentions "regular plan" explicitly, we don't support it
        if "regular plan" in lower or "regular growth" in lower:
            return True
        # Generic "axis ... fund" mention that is not a supported one
        if re.search(r"axis\s+[a-z][a-z\s\-]{2,40}fund", lower):
            if not any(s in lower for s in supported):
                # allow generic "axis mutual fund" service questions
                if "axis mutual fund" in lower and not re.search(r"axis\s+(?!mutual\s+fund)[a-z]+\s+cap\s+fund", lower):
                    return False
                return True
        return False

    def answer(self, question: str) -> AssistantResponse:
        query = (question or "").strip()
        classification = classify_query(query)

        if classification.kind == "greeting":
            return self._greeting(query)

        if classification.kind == "pii":
            self.retriever.log_retrieval(query, "pii", [], "refused_pii")
            return self._pii_response(query)

        if classification.kind == "advice":
            self.retriever.log_retrieval(query, "advice", [], "refused_advice")
            return self._refusal(query, classification.reason)

        if classification.kind == "out_of_scope":
            self.retriever.log_retrieval(query, "out_of_scope", [], "out_of_scope")
            return self._abstain(query, [], reason=classification.reason or "out_of_scope")

        if self._is_unsupported_scheme_query(query):
            self.retriever.log_retrieval(query, "factual", [], "unsupported_scheme")
            return self._abstain(query, [], reason="unsupported_scheme_or_plan")

        # factual path
        retrieved = self.retriever.retrieve(query)
        self.retriever.log_retrieval(
            query,
            "factual",
            retrieved,
            "retrieved",
        )
        relevant = self.retriever.filter_by_threshold(retrieved)
        if not relevant:
            return self._abstain(query, retrieved, reason="below_threshold")

        # Prefer chunks matching the scheme mentioned in query (if any)
        asked_schemes = detect_schemes(query)
        if asked_schemes:
            scheme_matched = [c for c in relevant if str(c.metadata.get("scheme_key")) in asked_schemes]
            if scheme_matched:
                relevant = scheme_matched
            else:
                # Retrieved evidence doesn't match asked scheme
                return self._abstain(query, retrieved, reason="scheme_mismatch")

        top = relevant[0]
        supporting = [c.chunk_id for c in relevant[:3]]
        generation_mode = "extractive"
        answer_text = ""

        if self.llm.is_configured():
            try:
                llm_text = self._call_llm(query, relevant)
                if llm_text and llm_text.strip().upper() != "ABSTAIN":
                    answer_text = _limit_sentences(llm_text.strip(), 3)
                    generation_mode = "llm"
                elif llm_text.strip().upper() == "ABSTAIN":
                    return self._abstain(query, relevant, reason="llm_abstain")
            except Exception as exc:
                # Fall back to extractive. Log only the error type/status, never the query or key.
                status = getattr(getattr(exc, "response", None), "status_code", None)
                logger.warning("LLM generation failed (%s%s); using extractive fallback",
                               type(exc).__name__, f" {status}" if status else "")
                answer_text = ""

        if not answer_text:
            answer_text = self._extractive_answer(query, relevant)
            generation_mode = "extractive"

        # Final safety/format enforcement
        answer_text = _limit_sentences(answer_text, 3)
        # Ensure no multiple URLs in text; keep answer text clean (UI shows clickable citation separately)
        # but if model included URLs, remove extras.
        urls = re.findall(r"https?://\S+", answer_text)
        if len(urls) > 1:
            # keep first? better remove all URLs from text; citation shown separately
            for u in urls:
                answer_text = answer_text.replace(u, "").strip()
            answer_text = re.sub(r"\s+", " ", answer_text).strip()

        source_url = str(top.metadata.get("url") or "")
        source_title = str(top.metadata.get("title") or "")
        citation = Citation(
            source_id=str(top.metadata.get("source_id") or ""),
            title=source_title,
            url=source_url,
            publisher=str(top.metadata.get("publisher") or ""),
            as_of=str(top.metadata.get("as_of") or self._last_updated()),
            last_verified=str(top.metadata.get("last_verified") or self._last_updated()),
        )

        return self._response(
            answer=answer_text,
            response_type="factual",
            source_url=source_url,
            source_title=source_title,
            citation=citation,
            supporting_chunk_ids=supporting,
            generation_mode=generation_mode,
            query=query,
            top_score=top.score,
            retrieved_count=len(retrieved),
            scheme=str(top.metadata.get("scheme_key") or None),
            topic=str(top.metadata.get("topic") or None),
        )
