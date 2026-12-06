"""Rule-based query classification and guardrails."""

from __future__ import annotations

import re
from dataclasses import dataclass


ADVICE_PATTERNS = [
    r"\bshould i\b", r"\bshould we\b", r"\bcan i buy\b", r"\bcan i sell\b",
    r"\bbuy\b", r"\bsell\b", r"\bswitch\b", r"\bredeem now\b",
    r"\bwhich .*best\b", r"\bbest fund\b", r"\bbest scheme\b",
    r"\brecommend\b", r"\bsuggest\b", r"\bgood for me\b", r"\bright for me\b",
    r"\bhow much should i invest\b", r"\bhow much to invest\b",
    r"\bportfolio\b", r"\ballocate\b", r"\breturn[s]?\b.*\b(compare|better|higher|predict|will)\b",
    r"\bcompare .*return", r"\bwhich .*higher return", r"\bfuture return", r"\bexpected return",
    r"\bwill it give\b", r"\bprofit\b",
]

PII_PATTERNS = [
    r"\b[A-Z]{5}[0-9]{4}[A-Z]\b",  # PAN
    r"\b\d{12}\b",  # Aadhaar-like
    r"\b\d{10}\b",  # phone-like (also catches some numbers; used with context)
    r"\b\d{9,18}\b",  # bank/account-like long number
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",  # email
    r"\botp\b",
    r"\bpan\b", r"\baadhaar\b", r"\baadhar\b", r"\bbank account\b", r"\bifsc\b",
    r"\bphone number\b", r"\bmobile number\b", r"\bemail address\b",
]

SCHEME_KEYWORDS = {
    "large_cap": ["large cap", "largecap", "axis large cap"],
    "flexi_cap": ["flexi cap", "flexicap", "axis flexi cap"],
    "elss": ["elss", "tax saver", "axis elss"],
    "midcap": ["mid cap", "midcap", "axis mid cap"],
}

FACTUAL_HINTS = [
    "expense ratio", "ter", "exit load", "minimum sip", "minimum investment", "sip",
    "lock-in", "lock in", "riskometer", "benchmark", "statement", "capital gain",
    "download", "aum", "nav", "fund manager", "objective", "category", "factsheet", "kim", "sid",
]

OUT_OF_SCOPE_PATTERNS = [
    r"favorite stock", r"favourite stock", r"best stock", r"which stock", r"stock tip",
    r"insider", r"predict", r"next year", r"tomorrow", r"price target",
]


# A message that is only a greeting (optionally with "there"/"team"/"bot" and punctuation).
GREETING_PATTERN = re.compile(
    r"^(hi+|hello+|hey+|hii+|hai|helo|namaste|namaskar|hola|yo|greetings|"
    r"good\s+(morning|afternoon|evening|day))"
    r"(\s+(there|team|all|everyone|bot|assistant|axis))?[^\w]*$",
    re.IGNORECASE,
)


def is_greeting(text: str) -> bool:
    return bool(GREETING_PATTERN.match((text or "").strip()))


@dataclass
class QueryClassification:
    kind: str  # greeting | factual | advice | pii | out_of_scope
    reason: str = ""
    schemes: list[str] = None

    def __post_init__(self):
        if self.schemes is None:
            self.schemes = []


def detect_pii(text: str) -> bool:
    t = text.strip()
    lower = t.lower()
    # Strong keyword signals
    for kw in ["pan", "aadhaar", "aadhar", "bank account", "ifsc", "otp", "mobile number", "phone number", "email address"]:
        if kw in lower:
            return True
    # PAN format
    if re.search(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", t):
        return True
    # Email
    if re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", t):
        return True
    # Aadhaar-like 12 digits
    if re.search(r"\b\d{4}\s?\d{4}\s?\d{4}\b", t):
        return True
    # Long account number-like sequences (10-18 digits)
    if re.search(r"\b\d{10,18}\b", t):
        return True
    return False


def detect_advice(text: str) -> bool:
    lower = text.lower()
    return any(re.search(p, lower) for p in ADVICE_PATTERNS)


def detect_schemes(text: str) -> list[str]:
    lower = text.lower()
    found = []
    for key, kws in SCHEME_KEYWORDS.items():
        if any(kw in lower for kw in kws):
            found.append(key)
    return found


def is_factual_domain(text: str) -> bool:
    lower = text.lower()
    return any(h in lower for h in FACTUAL_HINTS)


def detect_out_of_scope(text: str) -> bool:
    lower = text.lower()
    return any(re.search(p, lower) for p in OUT_OF_SCOPE_PATTERNS)


def classify_query(text: str) -> QueryClassification:
    text = (text or "").strip()
    if not text:
        return QueryClassification(kind="out_of_scope", reason="empty_query")

    if is_greeting(text):
        return QueryClassification(kind="greeting", reason="greeting")

    if detect_pii(text):
        return QueryClassification(kind="pii", reason="pii_detected")

    if detect_advice(text):
        return QueryClassification(kind="advice", reason="advice_or_recommendation", schemes=detect_schemes(text))

    if detect_out_of_scope(text):
        return QueryClassification(kind="out_of_scope", reason="unsupported_or_unclear_query", schemes=detect_schemes(text))

    schemes = detect_schemes(text)
    if is_factual_domain(text) or schemes:
        return QueryClassification(kind="factual", reason="factual_domain", schemes=schemes)

    # No factual hint and no supported scheme/topic -> out of scope
    return QueryClassification(kind="out_of_scope", reason="unsupported_or_unclear_query", schemes=schemes)
