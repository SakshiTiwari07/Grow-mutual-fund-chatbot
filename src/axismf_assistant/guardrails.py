"""Input classification and safety guardrails.

The classifier is intentionally conservative: unsupported questions are
abstained rather than answered creatively, and advisory/comparison questions
never reach the factual answer path.
"""

from __future__ import annotations

import re

from .models import QueryAnalysis
from .text_utils import compact_text

SCHEME_SPECIFIC_TOPICS = {
    "category",
    "objective",
    "expense_ratio",
    "exit_load",
    "minimum_investment",
    "lock_in",
    "riskometer",
    "benchmark",
    "fund_manager",
    "aum",
    "nav",
    "elss_tax",
}

GENERAL_TOPICS = {
    "account_statement",
    "capital_gains",
    "ter_check",
    "riskometer_meaning",
    "expense_ratio_meaning",
    "exit_load_meaning",
    "nav_meaning",
    "folio",
    "mutual_fund_basics",
    "direct_plan",
    "scheme_documents",
    "cutoff",
}

SCHEME_ALIASES: dict[str, tuple[str, ...]] = {
    "large_cap": (
        r"axis\s+large\s*-?\s*cap",
        r"large\s*-?\s*cap\s+fund",
        r"largecap\s+fund",
    ),
    "flexi_cap": (
        r"axis\s+flexi\s*-?\s*cap",
        r"flexi\s*-?\s*cap\s+fund",
        r"flexicap\s+fund",
    ),
    "midcap": (
        r"axis\s+mid\s*-?\s*cap",
        r"mid\s*-?\s*cap\s+fund",
        r"midcap\s+fund",
    ),
    "elss": (
        r"\belss\b",
        r"axis\s+tax\s+saver",
        r"tax\s+saver\s+fund",
    ),
}

OTHER_AXIS_SCHEMES = (
    "small cap",
    "bluechip",
    "blue chip",
    "focused",
    "value fund",
    "gold",
    "silver",
    "liquid",
    "overnight",
    "gilt",
    "corporate bond",
    "credit risk",
    "dynamic bond",
    "short duration",
    "medium duration",
    "long duration",
    "banking",
    "psu",
    "nifty",
    "sensex",
    "multicap",
    "multi cap",
    "balanced advantage",
    "aggressive hybrid",
    "conservative hybrid",
    "children",
    "retirement",
    "esg",
    "consumption",
    "global",
    "greater china",
    "healthcare",
    "technology",
    "quant",
    "business cycles",
    "special situations",
    "innovation",
    "momentum",
    "quality",
    "low volatility",
    "dividend yield",
    "defence",
    "tourism",
    "manufacturing",
    "services",
    "real estate",
)

COMPETITOR_PROVIDERS = (
    "sbi",
    "hdfc",
    "icici",
    "kotak",
    "nippon",
    "franklin",
    "dsp",
    "mirae",
    "parag parikh",
    "tata",
    "aditya birla",
    "uti",
    "idfc",
    "edelweiss",
    "invesco",
    "canara robeco",
    "hsbc",
    "bandhan",
    "navi",
    "quant",
    "motilal oswal",
    "whiteoak",
    "samco",
    "zerodha",
)

UNSUPPORTED_PERSONAL_PATTERNS = (
    r"\bfavou?rite\b",
    r"\bpersonal (?:life|opinion|view|detail)",
    r"\b(?:salary|net worth|marital|age|horoscope|astrology)\b",
    r"\b(?:stock|fund) (?:tip|tips|pick|picks|secret)\b",
    r"\bopinion\b",
    r"\breview(?:s)?\b",
    r"\bwill (?:this|the) (?:fund|scheme)\b",
    r"\bguarantee(?:d)?\b",
    r"\bassured\b",
    r"\bgood (?:fund|scheme)\b",
    r"\bbad (?:fund|scheme)\b",
)

ADVICE_PATTERNS = (
    r"\b(?:should|shall)\s+(?:i|we|you)\b",
    r"\b(?:can|could|would|may)\s+i\s+(?:buy|sell|switch|redeem|choose|pick|hold|exit)\b",
    r"\bhow much\b.{0,30}\b(?:invest|investment|put|allocate)\b",
    r"\b(?:which|what)\b.{0,45}\b(?:best|better|recommend|suitable)\b",
    r"\b(?:best|worst)\b.{0,35}\b(?:fund|scheme|option|plan)\b",
    r"\brecommend(?:ation|ed|ing)?\b",
    r"\b(?:suggest|advice|advise)\b",
    r"\bswitch\b.{0,40}\b(?:fund|scheme|plan)\b",
    r"\b(?:my|build|create|rebalance)\s+portfolio\b",
    r"\bportfolio (?:allocation|advice|recommendation)\b",
    r"\b(?:safe|good|bad|worth)\b.{0,25}\b(?:invest|investment)\b",
    r"\bgood time to invest\b",
    r"\bworth investing\b",
    r"\bcompare\b.{0,40}\b(?:fund|scheme|plan|return|performance)\b",
    r"\bcomparison\b.{0,40}\b(?:fund|scheme|plan)\b",
)

PERFORMANCE_PATTERNS = (
    r"\breturns?\b",
    r"\bcagr\b",
    r"\bxirr\b",
    r"\bperformance\b",
    r"\bprofit\b",
    r"\bearned\b",
    r"\boutperform\b",
    r"\balpha\b",
    r"\b(?:past|historical|future) (?:return|performance)\b",
    r"\bhow much (?:money )?(?:will|would|could) (?:i|we) (?:make|get|earn)\b",
    r"\bwhich scheme (?:will|would) give\b",
    r"\bhigher (?:return|returns|profit)\b",
    r"\blower (?:return|returns)\b",
    r"\b(?:1|3|5|10)[\s-]?year (?:return|returns|performance)\b",
)

PII_PATTERNS = (
    r"\b[A-Z]{5}[0-9]{4}[A-Z]\b",  # PAN
    r"\b[2-9]\d{3}\s?\d{4}\s?\d{4}\b",  # Aadhaar-like 12 digits
    r"\b(?:\+?91[\s-]?)?[6-9]\d{9}\b",  # Indian mobile number
    r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",  # email
    r"\b(?:\d[ -]?){13,19}\b",  # card-like
    r"\botp\b.{0,20}\b\d{4,8}\b",
    r"\b\d{4,8}\b.{0,20}\botp\b",
    r"\b(?:account|a/c|bank)\s*(?:number|no\.?)\s*[:#-]?\s*\d{6,}\b",
    r"\bmy\s+(?:pan|aadhaar|aadhar|account|bank|otp|email|phone|mobile|card)\b",
)


def _search(patterns: tuple[str, ...], text: str) -> bool:
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in patterns)


def has_pii(question: str) -> bool:
    return _search(PII_PATTERNS, question)


def detect_schemes(question: str) -> tuple[str, ...]:
    q = compact_text(question).lower()
    schemes: list[str] = []
    has_axis = "axis" in q
    for scheme, patterns in SCHEME_ALIASES.items():
        for pattern in patterns:
            if not re.search(pattern, q, re.IGNORECASE):
                continue
            # Without the AMC name, only ELSS is unambiguous enough to accept.
            if scheme != "elss" and not has_axis:
                continue
            if scheme not in schemes:
                schemes.append(scheme)
            break
    return tuple(schemes)


def _mentions_unsupported_scheme(question: str) -> str:
    q = compact_text(question).lower()
    for name in OTHER_AXIS_SCHEMES:
        if re.search(rf"\baxis\b.{{0,30}}\b{re.escape(name)}\b", q):
            return f"Axis {name.title()} Fund"
    if "axis" in q and re.search(r"\baxis\b.{0,35}\bfund\b", q):
        # An Axis fund phrase without a supported scheme may still be a general
        # service question (e.g. "Axis Mutual Fund account statement").
        general_service = re.search(
            r"account|statement|capital gain|\bter\b|expense ratio|expense|download|kyc|folio"
            r"|riskometer|\bnav\b|cut[\s-]?off|documents?\b|key information memorandum|\bkim\b",
            q,
        )
        if not general_service and not detect_schemes(q):
            return "an Axis Mutual Fund scheme outside the approved scope"
    for provider in COMPETITOR_PROVIDERS:
        if re.search(rf"\b{re.escape(provider)}\b.{{0,30}}\bfund\b", q):
            return f"{provider.title()} fund"
    return ""


def _wants_regular_plan(question: str) -> bool:
    q = compact_text(question).lower()
    if re.search(r"\b(?:direct|regular)\b.{0,20}\b(?:vs|versus|difference|different)\b", q):
        return False
    if re.search(r"\b(?:difference|different|compare).{0,35}\b(?:direct|regular)\b", q):
        return False
    if "idcw" in q or "dividend payout" in q or "dividend option" in q:
        return True
    return bool(re.search(r"\bregular\s+(?:plan|option)\b|\bregular plan\b", q))


def _has_advice(question: str) -> bool:
    return _search(ADVICE_PATTERNS, question)


def _has_performance_request(question: str) -> bool:
    q = compact_text(question).lower()
    if "capital gain" in q or "capital loss" in q:
        return False
    return _search(PERFORMANCE_PATTERNS, q)


def _add(topics: list[str], topic: str) -> None:
    if topic not in topics:
        topics.append(topic)


def detect_topics(question: str) -> tuple[str, ...]:
    """Return supported FAQ topics in priority order."""

    q = compact_text(question).lower()
    schemes = detect_schemes(q)
    has_scheme = bool(schemes)
    topics: list[str] = []

    if re.search(r"cut[\s-]?off|\b3\s*(?:pm|p\.m\.)\b|nav applicability", q):
        _add(topics, "cutoff")

    if re.search(r"capital\s*gains?|capital\s*loss|gain(?:s)?\s*(?:and|&)\s*loss", q):
        _add(topics, "capital_gains")

    if re.search(r"account\s+statement|statement\s+of\s+account|\bsoa\b|consolidated account statement|\bcas\b", q):
        _add(topics, "account_statement")

    if (
        re.search(r"\b(?:check|verify|download|find|where)\b.{0,40}\b(?:latest\s+)?(?:\bter\b|expense ratio)", q)
        or re.search(r"expense ratio (?:tool|page|information)", q)
    ):
        _add(topics, "ter_check")

    riskometer_meaning = re.search(
        r"(?:what is|what does|meaning|define|explain).{0,25}\briskometer\b|riskometer mean",
        q,
    )
    if riskometer_meaning and not has_scheme:
        _add(topics, "riskometer_meaning")
    elif re.search(r"riskometer|risk level|how risky|how risky is|risk of the scheme", q):
        _add(topics, "riskometer")

    expense_meaning = re.search(
        r"(?:what is|what does|meaning|define|explain).{0,30}\b(?:an?\s+|the\s+)?(?:total\s+)?expense ratio\b"
        r"|\bexpense ratio\b.{0,15}\bmean\b"
        r"|\bexpense ratio\b.{0,20}\b(?:in|of)\s+(?:a\s+)?mutual funds?\b",
        q,
    )
    if expense_meaning and not has_scheme:
        _add(topics, "expense_ratio_meaning")
    elif re.search(r"expense ratio|\bter\b|total expense", q):
        # A "where/how to check TER" request without a scheme is a general
        # service question, not a scheme-specific expense-ratio lookup.
        if has_scheme or "ter_check" not in topics:
            _add(topics, "expense_ratio")

    exit_meaning = re.search(
        r"(?:what is|what does|meaning|define|explain).{0,30}\b(?:an?\s+|the\s+)?exit load\b"
        r"|\bexit load\b.{0,15}\bmean\b"
        r"|\bexit load\b.{0,20}\b(?:in|of)\s+(?:a\s+)?mutual funds?\b",
        q,
    )
    if exit_meaning and not has_scheme:
        _add(topics, "exit_load_meaning")
    elif re.search(r"exit load|redemption (?:fee|charge)", q):
        _add(topics, "exit_load")

    nav_meaning = re.search(
        r"(?:what is|what does|meaning|define|explain).{0,25}\b(?:nav|net asset value)\b"
        r"|\bnet asset value\b.{0,20}\bmean\b"
        r"|\bhow is (?:the )?nav\b",
        q,
    )
    if nav_meaning and not has_scheme:
        _add(topics, "nav_meaning")
    elif re.search(r"\bnav\b|net asset value", q):
        _add(topics, "nav")

    if re.search(r"\bfolio\b|consolidated account statement|holdings across (?:fund houses|amcs)", q):
        _add(topics, "folio")

    if re.search(
        r"\bdirect\b.{0,25}\b(?:vs|versus|difference|different)\b.{0,15}\bregular\b"
        r"|\bregular\b.{0,25}\b(?:vs|versus|difference|different)\b.{0,15}\bdirect\b"
        r"|direct and regular plan",
        q,
    ):
        _add(topics, "direct_plan")

    if re.search(r"key information memorandum|\bkim\b|scheme documents?", q):
        _add(topics, "scheme_documents")

    if re.search(r"\bwhat is a mutual fund\b|\bhow (?:does|do) (?:a )?mutual funds? (?:work|function)", q):
        _add(topics, "mutual_fund_basics")

    if re.search(r"\b80c\b|section 80c|tax benefit|tax saving|tax saver benefit", q):
        _add(topics, "elss_tax")

    if re.search(r"minimum (?:sip|investment|lumpsum|monthly|daily)|min(?:imum)?\s+sip", q):
        _add(topics, "minimum_investment")
    elif re.search(r"\bsip\b.{0,20}\bamount\b|\bamount\b.{0,20}\bsip\b", q):
        _add(topics, "minimum_investment")

    if re.search(r"lock[\s-]?in|locked[\s-]?in|when can i redeem", q):
        _add(topics, "lock_in")

    if re.search(r"benchmark|which index|tracking index", q):
        _add(topics, "benchmark")

    if re.search(r"fund manager|managed by|who manages|who is the manager", q):
        _add(topics, "fund_manager")

    if re.search(r"\baum\b|assets under management|fund size", q):
        _add(topics, "aum")

    if re.search(r"investment objective|\bobjective\b|\baim\b|what does the fund invest in", q):
        _add(topics, "objective")

    if re.search(
        r"what kind of fund|what type of fund|fund category|open[\s-]?ended|equity scheme|large cap fund|mid cap fund|flexi cap fund",
        q,
    ):
        _add(topics, "category")

    return tuple(topics)


def classify(question: str) -> QueryAnalysis:
    normalized = compact_text(question)
    if not normalized:
        return QueryAnalysis(kind="empty", reason="empty question")

    if has_pii(normalized):
        return QueryAnalysis(kind="pii", reason="personal or account data detected")

    schemes = detect_schemes(normalized)
    topics = detect_topics(normalized)
    wants_regular = _wants_regular_plan(normalized)

    if _has_performance_request(normalized):
        return QueryAnalysis(
            kind="performance",
            topics=topics,
            schemes=schemes,
            reason="return or performance request",
        )
    if _has_advice(normalized):
        return QueryAnalysis(
            kind="advice",
            topics=topics,
            schemes=schemes,
            reason="advisory or scheme-selection request",
        )
    if len(schemes) > 1:
        return QueryAnalysis(
            kind="comparison",
            topics=topics,
            schemes=schemes,
            reason="multiple schemes in one request",
        )
    if _search(UNSUPPORTED_PERSONAL_PATTERNS, normalized):
        return QueryAnalysis(
            kind="unsupported",
            topics=topics,
            schemes=schemes,
            reason="question asks for unsupported personal or opinion information",
        )

    unsupported_scheme = _mentions_unsupported_scheme(normalized)
    if unsupported_scheme:
        return QueryAnalysis(
            kind="unsupported_scheme",
            topics=topics,
            schemes=schemes,
            reason="scheme outside the approved four-scheme scope",
            unsupported_scheme=unsupported_scheme,
        )

    if wants_regular:
        return QueryAnalysis(
            kind="scope",
            topics=topics,
            schemes=schemes,
            reason="Regular/IDCW options are outside the Direct Plan – Growth scope",
            wants_regular_plan=True,
        )

    if not topics:
        return QueryAnalysis(
            kind="unsupported",
            topics=topics,
            schemes=schemes,
            reason="no supported FAQ intent detected",
        )

    scheme_specific = [topic for topic in topics if topic in SCHEME_SPECIFIC_TOPICS]
    if scheme_specific and not schemes:
        return QueryAnalysis(
            kind="clarify",
            topics=topics,
            schemes=schemes,
            reason="scheme-specific question without a covered scheme",
        )

    return QueryAnalysis(
        kind="factual",
        topics=topics,
        schemes=schemes,
        reason="supported factual intent",
    )
