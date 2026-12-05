"""YAML + environment configuration and approved-source validation."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml
from dotenv import load_dotenv

from .models import Fact, Source
from .text_utils import normalize_text, sentence_count

PROJECT_ROOT = Path(__file__).resolve().parents[2]

SCHEME_LABELS: dict[str, str] = {
    "large_cap": "Axis Large Cap Fund",
    "flexi_cap": "Axis Flexi Cap Fund",
    "elss": "Axis ELSS Tax Saver Fund",
    "midcap": "Axis Mid Cap Fund",
    "general": "General / educational",
}

SCHEME_SOURCE_TYPES = {
    "scheme_page",
    "fund_leaflet",
    "kim",
    "sid",
    "factsheet",
}


class ConfigurationError(RuntimeError):
    """Raised when a config or source registry violates project policy."""


def _require(mapping: dict[str, Any], key: str, context: str) -> Any:
    if key not in mapping:
        raise ConfigurationError(f"Missing '{key}' in {context}")
    return mapping[key]


def _date_string(value: Any, context: str) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except (TypeError, ValueError) as exc:
        raise ConfigurationError(f"Invalid ISO date for {context}: {value!r}") from exc


def _resolve_vector_backend(value: str) -> str:
    backend = (value or "auto").strip().lower()
    if backend not in {"auto", "chroma", "export"}:
        raise ConfigurationError(f"Unknown vector backend '{backend}' (use auto, chroma or export)")
    if backend == "auto":
        if os.getenv("VERCEL"):
            return "export"
        import importlib.util

        return "chroma" if importlib.util.find_spec("chromadb") else "export"
    return backend


@dataclass(frozen=True)
class ProjectConfig:
    name: str
    selected_product: str
    amc: str
    version: str
    disclaimer: str
    scheme_keys: tuple[str, ...]


@dataclass(frozen=True)
class PathsConfig:
    sources: str
    facts: str
    raw_dir: str
    processed_dir: str
    loaded_pages: str
    loading_report: str
    chunks_json: str
    chunk_report: str
    chunks_jsonl: str
    embeddings_npy: str
    embedding_metadata: str
    source_csv: str
    ingestion_report: str
    chroma_dir: str
    vector_export_dir: str
    query_model_dir: str
    retrieval_logs_dir: str
    answer_logs_dir: str
    manifest: str
    test_questions: str
    evaluation_results: str
    evaluation_report: str
    retrieval_trace: str
    sample_qa: str


@dataclass(frozen=True)
class SourcePolicy:
    allowed_domains: tuple[str, ...]
    min_sources: int
    max_sources: int
    require_https: bool
    max_bytes: int
    request_timeout_seconds: int
    user_agent: str


@dataclass(frozen=True)
class IngestionConfig:
    html_max_chars: int
    pdf_max_pages: int
    chunk_size: int
    chunk_overlap: int
    min_chunk_chars: int


@dataclass(frozen=True)
class EmbeddingConfig:
    model_name: str
    batch_size: int
    normalize: bool
    collection_name: str
    max_seq_length: int


@dataclass(frozen=True)
class RetrievalConfig:
    top_k: int
    candidate_k: int
    min_score: float
    backend: str


@dataclass(frozen=True)
class ProviderConfig:
    base_url: str
    api_key_env: str
    style: str


@dataclass(frozen=True)
class LLMConfig:
    provider: str
    model: str
    temperature: float
    max_tokens: int
    timeout_seconds: int
    fallback_to_extractive: bool
    providers: dict[str, ProviderConfig] = field(default_factory=dict)


@dataclass(frozen=True)
class APIConfig:
    host: str
    port: int
    cors_origins: tuple[str, ...]
    max_question_chars: int


@dataclass(frozen=True)
class PrivacyConfig:
    log_raw_questions: bool
    log_answers: bool
    log_retrieval_traces: bool


@dataclass(frozen=True)
class EvaluationConfig:
    top_k: int


@dataclass(frozen=True)
class Settings:
    root: Path
    project: ProjectConfig
    paths: PathsConfig
    source_policy: SourcePolicy
    ingestion: IngestionConfig
    embedding: EmbeddingConfig
    retrieval: RetrievalConfig
    llm: LLMConfig
    api: APIConfig
    privacy: PrivacyConfig
    evaluation: EvaluationConfig

    @classmethod
    def load(cls, root: Path | str | None = None, config_path: Path | str | None = None) -> "Settings":
        project_root = Path(root or PROJECT_ROOT).resolve()
        load_dotenv(project_root / ".env", override=False)
        path = Path(config_path) if config_path else project_root / "config" / "config.yaml"
        if not path.is_absolute():
            path = project_root / path
        if not path.exists():
            raise ConfigurationError(f"Configuration file not found: {path}")

        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        project_raw = _require(raw, "project", "config.yaml")
        paths_raw = _require(raw, "paths", "config.yaml")
        policy_raw = _require(raw, "source_policy", "config.yaml")
        ingestion_raw = _require(raw, "ingestion", "config.yaml")
        embedding_raw = _require(raw, "embedding", "config.yaml")
        retrieval_raw = _require(raw, "retrieval", "config.yaml")
        llm_raw = _require(raw, "llm", "config.yaml")
        api_raw = _require(raw, "api", "config.yaml")
        privacy_raw = _require(raw, "privacy", "config.yaml")
        evaluation_raw = _require(raw, "evaluation", "config.yaml")

        providers: dict[str, ProviderConfig] = {}
        for name, provider_raw in (llm_raw.get("providers") or {}).items():
            providers[name] = ProviderConfig(
                base_url=str(provider_raw["base_url"]).rstrip("/"),
                api_key_env=str(provider_raw["api_key_env"]),
                style=str(provider_raw["style"]),
            )

        project = ProjectConfig(
            name=str(project_raw["name"]),
            selected_product=str(project_raw["selected_product"]),
            amc=str(project_raw["amc"]),
            version=str(project_raw.get("version", "1.0.0")),
            disclaimer=str(project_raw["disclaimer"]),
            scheme_keys=tuple(project_raw.get("scheme_keys") or SCHEME_LABELS),
        )
        if project.disclaimer != "Facts-only. No investment advice.":
            raise ConfigurationError("The required disclaimer must be exactly 'Facts-only. No investment advice.'")
        unknown_schemes = [key for key in project.scheme_keys if key not in SCHEME_LABELS]
        if unknown_schemes:
            raise ConfigurationError(f"Unknown scheme keys: {unknown_schemes}")

        paths_raw = dict(paths_raw)
        paths_raw.setdefault("vector_export_dir", "data/index")
        paths_raw.setdefault("query_model_dir", "data/index/query_model")
        # Serverless filesystems are read-only except /tmp: send logs there on Vercel.
        log_root = os.getenv("AXISMF_LOG_DIR", "").strip() or ("/tmp/axismf-logs" if os.getenv("VERCEL") else "")
        if log_root:
            paths_raw["retrieval_logs_dir"] = f"{log_root}/retrieval_logs"
            paths_raw["answer_logs_dir"] = f"{log_root}/answer_logs"
        paths = PathsConfig(**{key: str(value) for key, value in paths_raw.items()})

        allowed_domains = tuple(str(item).lower() for item in policy_raw["allowed_domains"])
        if not allowed_domains:
            raise ConfigurationError("At least one allowed source domain is required.")
        min_sources = int(policy_raw["min_sources"])
        max_sources = int(policy_raw["max_sources"])
        if not (1 <= min_sources <= max_sources <= 50):
            raise ConfigurationError("Invalid source count policy.")

        source_policy = SourcePolicy(
            allowed_domains=allowed_domains,
            min_sources=min_sources,
            max_sources=max_sources,
            require_https=bool(policy_raw["require_https"]),
            max_bytes=int(policy_raw["max_bytes"]),
            request_timeout_seconds=int(policy_raw["request_timeout_seconds"]),
            user_agent=str(policy_raw["user_agent"]),
        )

        ingestion = IngestionConfig(
            html_max_chars=int(ingestion_raw["html_max_chars"]),
            pdf_max_pages=int(ingestion_raw["pdf_max_pages"]),
            chunk_size=int(ingestion_raw["chunk_size"]),
            chunk_overlap=int(ingestion_raw["chunk_overlap"]),
            min_chunk_chars=int(ingestion_raw["min_chunk_chars"]),
        )
        if ingestion.chunk_overlap >= ingestion.chunk_size:
            raise ConfigurationError("chunk_overlap must be smaller than chunk_size.")

        embedding = EmbeddingConfig(
            model_name=str(embedding_raw["model_name"]),
            batch_size=int(embedding_raw["batch_size"]),
            normalize=bool(embedding_raw["normalize"]),
            collection_name=str(embedding_raw["collection_name"]),
            max_seq_length=int(embedding_raw.get("max_seq_length", 256)),
        )
        retrieval = RetrievalConfig(
            top_k=int(retrieval_raw["top_k"]),
            candidate_k=int(retrieval_raw["candidate_k"]),
            min_score=float(retrieval_raw["min_score"]),
            backend=_resolve_vector_backend(
                os.getenv("VECTOR_BACKEND", str(retrieval_raw.get("backend", "auto")))
            ),
        )

        provider_name = os.getenv("LLM_PROVIDER", str(llm_raw["provider"])).strip().lower()
        # Model precedence: LLM_MODEL > <PROVIDER>_MODEL (e.g. GROQ_MODEL) > config.yaml.
        model_name = (
            os.getenv("LLM_MODEL", "").strip()
            or os.getenv(f"{provider_name.upper()}_MODEL", "").strip()
            or str(llm_raw["model"]).strip()
        )
        if provider_name not in providers:
            raise ConfigurationError(f"LLM provider '{provider_name}' is not configured.")
        llm = LLMConfig(
            provider=provider_name,
            model=model_name,
            temperature=float(os.getenv("LLM_TEMPERATURE", llm_raw["temperature"])),
            max_tokens=int(os.getenv("LLM_MAX_TOKENS", llm_raw["max_tokens"])),
            timeout_seconds=int(llm_raw["timeout_seconds"]),
            fallback_to_extractive=bool(llm_raw["fallback_to_extractive"]),
            providers=providers,
        )

        cors_origins_list = [str(item) for item in api_raw.get("cors_origins") or []]
        extra_cors = os.getenv("CORS_ORIGINS", "").strip()
        if extra_cors:
            cors_origins_list.extend(part.strip() for part in extra_cors.split(",") if part.strip())
        vercel_url = os.getenv("VERCEL_URL", "").strip().lstrip("https://").lstrip("http://")
        if vercel_url:
            cors_origins_list.append(f"https://{vercel_url}")

        api = APIConfig(
            host=str(api_raw["host"]),
            port=int(api_raw["port"]),
            cors_origins=tuple(dict.fromkeys(cors_origins_list)),
            max_question_chars=int(api_raw["max_question_chars"]),
        )
        privacy = PrivacyConfig(
            log_raw_questions=bool(privacy_raw["log_raw_questions"]),
            log_answers=bool(privacy_raw["log_answers"]),
            log_retrieval_traces=bool(privacy_raw["log_retrieval_traces"]),
        )
        if privacy.log_raw_questions or privacy.log_answers:
            raise ConfigurationError(
                "Privacy policy requires log_raw_questions=false and log_answers=false. "
                "Use the evaluation runner for test-set transcripts."
            )
        evaluation = EvaluationConfig(top_k=int(evaluation_raw["top_k"]))

        return cls(
            root=project_root,
            project=project,
            paths=paths,
            source_policy=source_policy,
            ingestion=ingestion,
            embedding=embedding,
            retrieval=retrieval,
            llm=llm,
            api=api,
            privacy=privacy,
            evaluation=evaluation,
        )

    def resolve(self, configured_path: str | Path) -> Path:
        path = Path(configured_path)
        return path if path.is_absolute() else (self.root / path)

    def ensure_dirs(self) -> None:
        for p in [
            self.paths.raw_dir,
            self.paths.processed_dir,
            "data/chunks",
            "data/embeddings",
            self.paths.retrieval_logs_dir,
            self.paths.answer_logs_dir,
            self.paths.chroma_dir,
            "evaluation",
            "docs",
        ]:
            self.resolve(p).mkdir(parents=True, exist_ok=True)


@dataclass(frozen=True)
class SourceRegistry:
    sources: tuple[Source, ...]
    reviewed_on: str

    def by_id(self) -> dict[str, Source]:
        return {source.id: source for source in self.sources}

    def get(self, source_id: str) -> Source | None:
        return self.by_id().get(source_id)


@dataclass(frozen=True)
class FactRegistry:
    facts: tuple[Fact, ...]
    reviewed_on: str

    def find(self, scheme: str, topic: str) -> Fact | None:
        for fact in self.facts:
            if fact.scheme == scheme and fact.topic == topic:
                return fact
        return None

    def by_id(self) -> dict[str, Fact]:
        return {fact.id: fact for fact in self.facts}


def _validate_url(source_id: str, url: str, settings: Settings) -> str:
    parsed = urlsplit(url)
    if settings.source_policy.require_https and parsed.scheme != "https":
        raise ConfigurationError(f"{source_id}: only HTTPS URLs are allowed")
    if parsed.scheme not in {"https", "http"}:
        raise ConfigurationError(f"{source_id}: unsupported URL scheme")
    host = (parsed.hostname or "").lower()
    if host not in settings.source_policy.allowed_domains:
        raise ConfigurationError(
            f"{source_id}: domain '{host}' is not allow-listed "
            f"({', '.join(settings.source_policy.allowed_domains)})"
        )
    if not parsed.path:
        raise ConfigurationError(f"{source_id}: URL must include a path")
    return host


def load_source_registry(settings: Settings) -> SourceRegistry:
    path = settings.resolve(settings.paths.sources)
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    rows = raw.get("sources") or []
    count = len(rows)
    if not (settings.source_policy.min_sources <= count <= settings.source_policy.max_sources):
        raise ConfigurationError(
            f"Source registry has {count} URLs; policy requires "
            f"{settings.source_policy.min_sources}-{settings.source_policy.max_sources}."
        )

    seen_ids: set[str] = set()
    seen_urls: set[str] = set()
    sources: list[Source] = []
    for row in rows:
        source_id = normalize_text(str(row.get("id", "")))
        if not source_id or source_id in seen_ids:
            raise ConfigurationError(f"Source id is missing or duplicated: {source_id!r}")
        seen_ids.add(source_id)
        url = str(_require(row, "url", f"source {source_id}")).strip()
        if url in seen_urls:
            raise ConfigurationError(f"Duplicate source URL: {url}")
        seen_urls.add(url)
        host = _validate_url(source_id, url, settings)
        schemes = tuple(str(item) for item in (row.get("schemes") or []))
        unknown = [item for item in schemes if item not in SCHEME_LABELS]
        if unknown:
            raise ConfigurationError(f"{source_id}: unknown scheme keys {unknown}")
        source = Source(
            id=source_id,
            title=normalize_text(str(_require(row, "title", f"source {source_id}"))),
            url=url,
            publisher=normalize_text(str(_require(row, "publisher", f"source {source_id}"))),
            source_type=normalize_text(str(_require(row, "source_type", f"source {source_id}"))),
            schemes=schemes,
            topics=tuple(normalize_text(str(item)) for item in (row.get("topics") or [])),
            as_of=_date_string(_require(row, "as_of", f"source {source_id}"), f"source {source_id} as_of"),
            last_verified=_date_string(
                _require(row, "last_verified", f"source {source_id}"),
                f"source {source_id} last_verified",
            ),
            domain=host,
        )
        if source.source_type in SCHEME_SOURCE_TYPES and not source.schemes:
            raise ConfigurationError(f"{source_id}: scheme documents must declare at least one scheme")
        sources.append(source)

    reviewed_on = max(source.last_verified for source in sources)
    return SourceRegistry(sources=tuple(sources), reviewed_on=reviewed_on)


def load_fact_registry(settings: Settings, registry: SourceRegistry | None = None) -> FactRegistry:
    registry = registry or load_source_registry(settings)
    path = settings.resolve(settings.paths.facts)
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    rows = raw.get("facts") or []
    if not rows:
        raise ConfigurationError("fact registry is empty")

    seen_ids: set[str] = set()
    facts: list[Fact] = []
    source_by_id = registry.by_id()
    for row in rows:
        fact_id = normalize_text(str(row.get("id", "")))
        if not fact_id or fact_id in seen_ids:
            raise ConfigurationError(f"Fact id is missing or duplicated: {fact_id!r}")
        seen_ids.add(fact_id)
        scheme = normalize_text(str(row.get("scheme", "")))
        if scheme not in SCHEME_LABELS:
            raise ConfigurationError(f"{fact_id}: unknown scheme '{scheme}'")
        source_id = normalize_text(str(row.get("source_id", "")))
        if source_id not in source_by_id:
            raise ConfigurationError(f"{fact_id}: unknown source_id '{source_id}'")
        answer = normalize_text(str(row.get("answer", "")))
        if not answer:
            raise ConfigurationError(f"{fact_id}: empty answer")
        if sentence_count(answer) > 3:
            raise ConfigurationError(f"{fact_id}: answer exceeds 3 sentences")
        source = source_by_id[source_id]
        if source.schemes and scheme != "general" and scheme not in source.schemes:
            raise ConfigurationError(f"{fact_id}: source {source_id} does not cover {scheme}")
        fact = Fact(
            id=fact_id,
            scheme=scheme,
            topic=normalize_text(str(row.get("topic", ""))),
            answer=answer,
            source_id=source_id,
            as_of=_date_string(row.get("as_of", source.as_of), f"fact {fact_id} as_of"),
            keywords=tuple(normalize_text(str(item)) for item in (row.get("keywords") or [])),
            question_patterns=tuple(
                normalize_text(str(item)) for item in (row.get("question_patterns") or [])
            ),
        )
        if not fact.topic:
            raise ConfigurationError(f"{fact_id}: empty topic")
        facts.append(fact)

    reviewed_on = str(raw.get("reviewed_on") or registry.reviewed_on)
    _date_string(reviewed_on, "facts reviewed_on")
    return FactRegistry(facts=tuple(facts), reviewed_on=reviewed_on)
