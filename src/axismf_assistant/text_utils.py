"""Text cleaning, hashing and answer-format helpers."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from urllib.parse import urlsplit

_WHITESPACE_RE = re.compile(r"[ \t\f\v]+")
_NEWLINE_RE = re.compile(r"\s*\n\s*")
_SPACE_RE = re.compile(r"\s+")
_ABBREVIATIONS = {
    "mr.",
    "ms.",
    "mrs.",
    "dr.",
    "rs.",
    "no.",
    "vs.",
    "etc.",
    "e.g.",
    "i.e.",
    "p.m.",
    "a.m.",
    "asst.",
}
_SENTENCE_BOUNDARY_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9₹“\"'])")
_NUMBER_RE = re.compile(r"(?<!\w)[₹$]?\d[\d,]*(?:\.\d+)?%?")


def normalize_text(value: str) -> str:
    """Normalize unicode and collapse whitespace without losing rupee symbols."""

    text = unicodedata.normalize("NFKC", value or "")
    text = text.replace("\u00a0", " ").replace("\u200b", "")
    text = _NEWLINE_RE.sub("\n", text)
    text = _WHITESPACE_RE.sub(" ", text)
    lines = [line.strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line).strip()


def compact_text(value: str) -> str:
    return _SPACE_RE.sub(" ", normalize_text(value).replace("\n", " ")).strip()


def split_sentences(text: str) -> list[str]:
    """Small, dependency-free sentence splitter tuned for financial copy."""

    cleaned = compact_text(text)
    if not cleaned:
        return []
    protected = cleaned
    for abbreviation in _ABBREVIATIONS:
        pattern = re.compile(re.escape(abbreviation), re.IGNORECASE)
        protected = pattern.sub(lambda match: match.group(0).replace(".", "<DOT>"), protected)
    parts = _SENTENCE_BOUNDARY_RE.split(protected)
    sentences: list[str] = []
    for part in parts:
        sentence = part.replace("<DOT>", ".").strip()
        if sentence:
            sentences.append(sentence)
    return sentences


def sentence_count(text: str) -> int:
    return len(split_sentences(text))


def truncate_sentences(text: str, max_sentences: int = 3) -> str:
    sentences = split_sentences(text)
    if len(sentences) <= max_sentences:
        return compact_text(text)
    return " ".join(sentences[:max_sentences]).strip()


def has_url(text: str) -> bool:
    return bool(re.search(r"https?://|www\.", text, re.IGNORECASE))


def strip_links_and_markdown(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\((?:https?://|www\.)[^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[*_#>`]+", "", text)
    return compact_text(text)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def query_hash(question: str) -> str:
    normalized = compact_text(question).lower()
    return sha256_text(f"axis-mf-assistant\n{normalized}")


def numeric_tokens(text: str) -> set[str]:
    """Return normalized number-like tokens for grounded-output validation."""

    tokens: set[str] = set()
    for match in _NUMBER_RE.findall(text):
        token = match.replace(",", "").replace("₹", "").replace("$", "")
        tokens.add(token)
    return tokens


def domain_from_url(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def dedupe_preserve(items: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for item in items:
        key = compact_text(item).lower()
        if key and key not in seen:
            seen.add(key)
            output.append(item)
    return output
