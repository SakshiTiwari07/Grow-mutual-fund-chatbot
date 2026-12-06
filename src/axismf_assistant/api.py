"""FastAPI service for Axis MF Assistant.

Privacy posture:
- Request bodies are never logged by this application.
- No chat history, session, IP address or account data is persisted.
- The answer route is stateless and returns only the current answer.
"""

from __future__ import annotations

import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from .config import SCHEME_LABELS, Settings
from .generator import Assistant
from .models import AssistantResponse, ChatRequest
from .retriever import IndexNotReadyError

SAMPLE_QUESTIONS = [
    "What is the expense ratio of Axis Large Cap Fund Direct Plan?",
    "What is the lock-in period for Axis ELSS Tax Saver Fund?",
    "What is the minimum SIP amount for Axis Flexi Cap Fund?",
    "What is the riskometer and benchmark of Axis Mid Cap Fund?",
    "How can I download my capital-gains statement?",
]


_init_lock = threading.Lock()


def _ensure_assistant(app: FastAPI) -> Assistant:
    """Create the assistant once. Lifespan does this on servers; serverless runtimes
    that skip lifespan events get it lazily on the first request."""
    assistant = getattr(app.state, "assistant", None)
    if assistant is None:
        with _init_lock:
            assistant = getattr(app.state, "assistant", None)
            if assistant is None:
                settings = Settings.load()
                app.state.settings = settings
                assistant = Assistant(settings)
                app.state.assistant = assistant
    return assistant


@asynccontextmanager
async def lifespan(app: FastAPI):
    _ensure_assistant(app)
    yield


app = FastAPI(
    title="Axis MF Assistant API",
    version="1.0.0",
    description=(
        "Facts-only RAG assistant over approved Axis Mutual Fund, SEBI and AMFI sources. "
        "No investment advice. No chat history is stored."
    ),
    lifespan=lifespan,
)

_settings = Settings.load()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_settings.api.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


def get_assistant(request: Request) -> Assistant:
    return _ensure_assistant(request.app)


@app.middleware("http")
async def no_store_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/")
def root() -> dict:
    return {
        "name": "Axis MF Assistant API",
        "docs": "/docs",
        "chat": "/chat",
        "chat_alias": "/api/chat",
        "health": "/health",
        "disclaimer": "Facts-only. No investment advice.",
    }


@app.get("/health")
@app.get("/api/health")
def health(request: Request) -> dict:
    assistant: Assistant = _ensure_assistant(request.app)
    count = assistant.retriever.store.count()
    return {
        "status": "ok" if count > 0 else "index_missing",
        "vectors": count,
        "embedding_model": assistant.settings.embedding.model_name,
        "llm_provider": assistant.settings.llm.provider,
        "llm_model": assistant.settings.llm.model,
        "llm_configured": assistant.llm.is_configured(),
        "chat_history_persisted": False,
    }


@app.get("/sources")
@app.get("/api/sources")
def sources(request: Request) -> dict:
    assistant: Assistant = _ensure_assistant(request.app)
    registry = assistant.retriever.sources
    return {
        "reviewed_on": registry.reviewed_on,
        "count": len(registry.sources),
        "sources": [
            {
                "id": source.id,
                "title": source.title,
                "url": source.url,
                "publisher": source.publisher,
                "source_type": source.source_type,
                "schemes": [SCHEME_LABELS.get(item, item) for item in source.schemes],
                "as_of": source.as_of,
                "last_verified": source.last_verified,
            }
            for source in registry.sources
        ],
    }


@app.get("/sample-questions")
@app.get("/api/sample-questions")
def sample_questions() -> dict:
    return {"questions": SAMPLE_QUESTIONS}


@app.get("/meta")
@app.get("/api/meta")
def meta(request: Request) -> dict:
    assistant: Assistant = _ensure_assistant(request.app)
    return {
        "project": assistant.settings.project.name,
        "version": assistant.settings.project.version,
        "disclaimer": assistant.settings.project.disclaimer,
        "schemes": [
            {"key": key, "label": label}
            for key, label in SCHEME_LABELS.items()
            if key != "general"
        ],
        "plan": "Direct Plan – Growth",
        "privacy": "No chat history, raw questions or personal data are stored.",
    }


@app.post("/chat", response_model=AssistantResponse)
@app.post("/api/chat", response_model=AssistantResponse)
async def chat(
    payload: ChatRequest,
    request: Request,
    response: Response,
    assistant: Assistant = Depends(get_assistant),
) -> AssistantResponse:
    question = payload.question.strip()
    if len(question) < 2:
        raise HTTPException(status_code=422, detail="Please enter a question.")
    max_chars = assistant.settings.api.max_question_chars
    if len(question) > max_chars:
        raise HTTPException(
            status_code=413,
            detail=f"Question must be {max_chars} characters or fewer. Do not include personal data.",
        )
    try:
        answer = await run_in_threadpool(assistant.answer, question)
    except IndexNotReadyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Knowledge index is not ready. Run the ingestion command.",
        ) from exc
    except Exception as exc:  # No raw question or exception details are returned.
        raise HTTPException(
            status_code=500,
            detail="The assistant could not complete that request. Please try again.",
        ) from exc
    response.headers["X-Request-ID"] = answer.meta.request_id
    return answer
