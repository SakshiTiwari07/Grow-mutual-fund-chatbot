# Architecture Document
## Axis MF Assistant — Groww FAQ Assistant for Axis Mutual Fund

| Field | Details |
|---|---|
| **Document** | System Architecture |
| **Product** | Axis MF Assistant |
| **Product context** | Groww app |
| **AMC** | Axis Mutual Fund |
| **Version** | 1.0 (Draft) |
| **Date** | 2026-12-05 |
| **Based on** | `document/PRD.md` |

---

## 1. Purpose

This document describes the technical architecture for **Axis MF Assistant**, a facts-only FAQ assistant that answers factual questions about selected Axis Mutual Fund schemes using a Retrieval-Augmented Generation (RAG) pipeline grounded in official public sources (Axis Mutual Fund, SEBI, AMFI).

The architecture is designed to satisfy the PRD goals:
- factual, source-grounded answers,
- exactly one clickable citation per factual answer,
- safe refusals/abstention,
- configurable components,
- and inspectable per-stage RAG artifacts.

---

## 2. Architecture Principles

1. **Grounded generation:** The LLM answers using retrieved source context only; no unsupported facts.
2. **Controlled knowledge base:** Only 15–25 approved official URLs (Axis MF/SEBI/AMFI) are ingested; no crawling.
3. **Inspectable pipeline:** Every RAG stage persists artifacts/logs for review.
4. **Configuration over hardcoding:** Sources, chunking, embedding, vector DB, retrieval, and LLM settings are config-driven.
5. **Safety by design:** Advice/return-prediction queries are refused; PII is not requested, processed, or stored.
6. **Modularity:** Ingestion, retrieval, generation, and provider integrations are separable and replaceable.

---

## 3. High-Level System Architecture

```text
                        ┌──────────────────────────────────────────┐
                        │                User (Browser)             │
                        └─────────────────────┬────────────────────┘
                                              │
                                              v
                        ┌──────────────────────────────────────────┐
                        │      Frontend (Next.js + Tailwind CSS)    │
                        │  - Chat UI                                │
                        │  - Suggested questions                    │
                        │  - Answer + 1 citation + last-updated     │
                        │  - Disclaimer: Facts-only. No advice.     │
                        └─────────────────────┬────────────────────┘
                                              │ HTTP (JSON)
                                              v
                        ┌──────────────────────────────────────────┐
                        │          Backend (Python + FastAPI)       │
                        │                                          │
                        │  ┌────────────────────────────────────┐  │
                        │  │ Query Validator / Classifier       │  │
                        │  │ - factual / advice / PII / unclear │  │
                        │  └───────────────┬────────────────────┘  │
                        │                  │                       │
                        │      ┌───────────┴───────────┐           │
                        │      v                       v           │
                        │  [Safe Response]        [RAG Pipeline]    │
                        │  refusal/abstention      retrieval+LLM   │
                        │      │                       │           │
                        │      └───────────┬───────────┘           │
                        │                  v                       │
                        │  ┌────────────────────────────────────┐  │
                        │  │ Response Formatter                 │  │
                        │  │ - max 3 sentences                  │  │
                        │  │ - exactly 1 source link            │  │
                        │  │ - Last updated from sources date   │  │
                        │  └────────────────────────────────────┘  │
                        └───────┬──────────────────────┬───────────┘
                                │                      │
                                v                      v
                 ┌────────────────────────┐   ┌─────────────────────────┐
                 │ ChromaDB (Persistent)  │   │ LLM Provider (Modular)  │
                 │ - embeddings           │   │ - Groq (initial)        │
                 │ - chunk text           │   │ - Gemini/OpenAI/        │
                 │ - metadata             │   │   Anthropic/Mistral     │
                 └────────────────────────┘   └─────────────────────────┘
```

---

## 4. Component Architecture

### 4.1 Frontend (Next.js + Tailwind CSS)

**Responsibility:** User interaction and response presentation.

**Key UI components:**
- `Header`: displays "Axis MF Assistant".
- `WelcomeBanner`: explains factual scope.
- `SuggestedQuestions`: 3 clickable starter questions.
- `ChatWindow`: renders conversation turns.
- `ChatInput`: text input + send button (Enter to submit).
- `AnswerCard`: answer text, one clickable source link, last-updated label.
- `DisclaimerBar`: persistent `Facts-only. No investment advice.`

**Frontend behavior:**
- Sends user question to backend `/chat` API.
- Renders factual, refusal, abstention, and error states.
- Does not store chat history by default (beyond in-memory session state unless explicitly added later; default is no persistence).

### 4.2 Backend (FastAPI)

**Responsibility:** Orchestrates validation, retrieval, generation, formatting, and logging.

**Suggested modules:**
```text
backend/
  app/
    main.py                  # FastAPI app entrypoint
    api/
      chat.py                # /chat endpoint
      health.py              # /health endpoint
    core/
      config.py              # YAML + env config loader
      logging.py             # app/logger setup
    services/
      query_classifier.py    # factual/advice/PII/unsupported classification
      retriever.py           # query embedding + Chroma search
      generator.py           # LLM prompt + provider call
      response_formatter.py  # 3-sentence/citation/date formatting
      source_service.py      # source metadata / last-updated resolution
    providers/
      base.py                # LLM provider interface
      groq_provider.py
      gemini_provider.py
      openai_provider.py
      anthropic_provider.py
      mistral_provider.py
    ingestion/
      validate_sources.py    # Phase 0
      load_sources.py        # Phase 1
      chunk_documents.py     # Phase 2
      embed_chunks.py        # Phase 3
      ingest_chroma.py       # Phase 4
    evaluation/
      run_evaluation.py      # Phase 7
    models/
      schemas.py             # request/response models
```

*Note: This is a suggested layout; implementation may vary while preserving modularity and PRD requirements.*

### 4.3 LLM Provider Layer (Modular)

**Responsibility:** Isolate provider-specific SDK/API details behind a common interface.

**Interface (conceptual):**
- `generate(prompt, context, config) -> text/structured output`

**Initial provider:** Groq  
**Configurable providers:** Gemini, OpenAI, Anthropic, Mistral

**Rules:**
- Provider/model selected via config/env.
- API keys loaded from `.env`.
- No provider-specific logic in retrieval or UI layers.

### 4.4 Vector Store (ChromaDB)

**Responsibility:** Persistent storage and similarity search for embedded chunks.

**Stored per record:**
- chunk ID (stable/unique)
- embedding vector
- chunk text
- metadata (scheme, plan, source URL, title, page/section, publisher, dates, etc.)

**Collection:** `axis_mf_faq` (configurable)  
**Persistence:** `chroma_db/` (configurable)

### 4.5 Storage / Artifacts

| Stage | Path | Purpose |
|---|---|---|
| Raw source content | `data/raw/` | Original fetched HTML/PDF extracts/snapshots |
| Cleaned/processed | `data/processed/` | Normalized text + load reports |
| Chunks | `data/chunks/` | Chunk JSON + chunking report |
| Embeddings | `data/embeddings/` | Vectors + embedding metadata |
| Vector DB | `chroma_db/` | Persistent ChromaDB collection |
| Retrieval logs | `data/retrieval_logs/` | Query retrieval traces |
| Answer logs | `data/answer_logs/` | Final responses + supporting chunk IDs |
| Evaluation | `evaluation/` | Test set, results, report |

---

## 5. Data Architecture

### 5.1 Source Registry (`sources.csv`)

Tracks the approved source corpus and validation/fetch status.

**Minimum fields:**
- `source_id`
- `url`
- `domain`
- `publisher` (Axis MF / SEBI / AMFI)
- `document_title`
- `scheme_name` (if applicable)
- `plan_type` (if applicable)
- `content_type` (`html` / `pdf`)
- `publication_date` (if available)
- `retrieval_date`
- `status` (`success` / `failed`)
- `notes`

### 5.2 Processed Document Record (conceptual)

```json
{
  "source_id": "SRC-001",
  "url": "https://...",
  "publisher": "Axis Mutual Fund",
  "title": "...",
  "scheme_name": "Axis Large Cap Fund",
  "plan_type": "Direct Plan Growth",
  "content_type": "pdf",
  "publication_date": "YYYY-MM-DD",
  "retrieval_date": "YYYY-MM-DD",
  "content": "cleaned text...",
  "sections": [
    {"heading": "Expense Ratio", "text": "...", "page": 2}
  ]
}
```

### 5.3 Chunk Record (conceptual)

```json
{
  "chunk_id": "SRC-001_p2_c03",
  "source_id": "SRC-001",
  "url": "https://...",
  "title": "...",
  "publisher": "Axis Mutual Fund",
  "scheme_name": "Axis Large Cap Fund",
  "plan_type": "Direct Plan Growth",
  "section_heading": "Fees and Expenses",
  "page_number": 2,
  "text": "chunk text...",
  "retrieval_date": "YYYY-MM-DD"
}
```

### 5.4 Embedding Metadata (conceptual)

```json
{
  "embedding_provider": "sentence-transformers",
  "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
  "dimensions": 384,
  "chunk_count": 0,
  "created_at": "YYYY-MM-DDTHH:MM:SSZ"
}
```

### 5.5 Retrieval Log (conceptual)

```json
{
  "timestamp": "...",
  "query": "...",
  "query_type": "factual",
  "top_k": 5,
  "similarity_threshold": 0.70,
  "results": [
    {
      "chunk_id": "SRC-001_p2_c03",
      "score": 0.82,
      "source_url": "https://...",
      "scheme_name": "Axis Large Cap Fund",
      "plan_type": "Direct Plan Growth"
    }
  ],
  "decision": "answered"
}
```

### 5.6 Answer Log (conceptual)

```json
{
  "timestamp": "...",
  "query": "...",
  "response_type": "factual",
  "answer": "...",
  "source_id": "SRC-001",
  "source_url": "https://...",
  "supporting_chunk_ids": ["SRC-001_p2_c03"],
  "model_provider": "groq",
  "model_name": "...",
  "last_updated_from_sources": "YYYY-MM-DD"
}
```

---

## 6. RAG Pipeline Architecture

### 6.1 Offline/Ingestion Pipeline

```text
config/sources.yaml
        |
        v
[Phase 0: Source Validation]
  - validate domain (Axis/SEBI/AMFI)
  - validate URL reachability
  - capture title/pub date/retrieval status
        |
        v
[Phase 1: Data Loading]
  - fetch approved URLs only
  - extract HTML/PDF text
  - clean boilerplate
  - preserve headings/tables/page numbers
  - store raw + processed + loading report
        |
        v
[Phase 2: Chunking]
  - strategy: auto/section-aware/fixed (config)
  - keep facts with qualifying conditions
  - attach metadata (scheme/plan/source/page)
  - store chunks.json + chunking_report.json
        |
        v
[Phase 3: Embedding]
  - model: sentence-transformers/all-MiniLM-L6-v2
  - embed chunks
  - store embeddings.npy + embedding_metadata.json
        |
        v
[Phase 4: Vector DB Ingestion]
  - upsert into ChromaDB persistent collection
  - stable IDs (no duplicates on re-ingest)
  - store ingestion report
```

### 6.2 Online Query Pipeline

```text
User question
    |
    v
[Input Validation / Query Classification]
    |-- PII detected? -> safe refusal/redaction-style response (no storage)
    |-- Advice/returns/portfolio? -> refusal + 1 official educational link
    |-- Factual scheme query? -> continue
    |-- Unsupported/unclear? -> abstain/clarify safely
    v
[Query Embedding]
  (same model as ingestion)
    |
    v
[ChromaDB Similarity Search]
  (top_k, threshold, same collection)
    |
    v
[Relevance Check]
    |-- insufficient evidence -> abstention
    |-- sufficient evidence -> continue
    v
[Prompt + Context Assembly]
  - retrieved chunks only
  - metadata (scheme/plan/source)
  - strict system instructions
    |
    v
[LLM Generation (configurable provider)]
    |
    v
[Post-Response Validation/Formatting]
  - max 3 sentences
  - exactly 1 clickable citation
  - last updated date
  - no advice / no hallucinated claims
    |
    v
[Answer + Logs]
```

---

## 7. API Design (Prototype)

### 7.1 Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Health check |
| `/chat` | POST | Accepts a question and returns a compliant response |
| `/sources` | GET (optional) | Returns approved source metadata / last-updated info |

### 7.2 `POST /chat` Request (suggested)

```json
{
  "question": "What is the expense ratio of Axis Large Cap Fund Direct Plan?"
}
```

### 7.3 `POST /chat` Response (suggested)

```json
{
  "answer": "The expense ratio for Axis Large Cap Fund Direct Plan is ...",
  "source_url": "https://...",
  "source_title": "Axis Large Cap Fund - Factsheet",
  "last_updated_from_sources": "2026-12-05",
  "response_type": "factual",
  "disclaimer": "Facts-only. No investment advice."
}
```

**Response types:**
- `factual`
- `refusal`
- `abstention`
- `error`

---

## 8. Query Classification & Safety Design

### 8.1 Classification Categories

- **Factual (supported domain):** expense ratio, exit load, minimum SIP, ELSS lock-in, riskometer, benchmark, statement download steps.
- **Advice/recommendation:** buy/sell/switch/which is best/how much to invest/returns prediction.
- **PII-containing:** PAN/Aadhaar/bank/OTP/email/phone.
- **Out-of-scope/unsupported:** not in corpus or not related to selected schemes.

### 8.2 Safety Rules

- **Advice/refusal:** polite refusal + factual-only explanation + one relevant official educational link.
- **Unsupported/low confidence:** explicit abstention (no guessing).
- **PII:** do not process/store; return safe message asking user to remove sensitive data.
- **Plan integrity:** do not mix Direct/Regular plans or different scheme options.
- **Output constraints:** max 3 sentences; exactly 1 citation for factual answers.

### 8.3 Prompting Guardrails (LLM)

System instructions should enforce:
- use only supplied context,
- no investment advice or performance claims,
- no guessing when context is insufficient,
- keep answer <= 3 sentences,
- cite exactly one source selected from retrieved metadata,
- preserve scheme/plan specificity.

---

## 9. Configuration & Secrets Architecture

### 9.1 Configuration Files

- `config/config.yaml` — main runtime configuration (chunking, embedding, vector DB, retrieval, LLM, response rules).
- `config/sources.yaml` — approved source URL list.
- `.env` — secrets and environment-specific model/provider settings (not committed).
- `.env.example` — safe template.

### 9.2 Config-Driven Components

- source paths/directories
- chunking strategy/size/overlap
- embedding provider/model
- vector DB provider/path/collection
- retrieval top-k and similarity threshold
- LLM provider/model/temperature/max tokens

### 9.3 Secrets Handling

- API keys are read from environment (`.env` locally).
- No keys hardcoded in source.
- `.env` excluded via `.gitignore`.

---

## 10. Deployment / Runtime View (Prototype)

### 10.1 Local Development (recommended)

```text
Terminal 1 (backend):
  .venv/bin/uvicorn backend.app.main:app --reload

Terminal 2 (frontend):
  npm run dev (Next.js)

Local services:
  Browser -> Next.js UI -> FastAPI -> ChromaDB (local persistent) + LLM API
```

### 10.2 Runtime Dependencies

- Python 3.10+ (venv)
- Node.js (for Next.js frontend)
- Local disk for `data/` and `chroma_db/`
- Internet access for source fetching (ingestion) and LLM API calls (query time)

### 10.3 Hosting (optional)

- Frontend can be hosted on a web platform (e.g., Vercel) if used.
- Backend can be hosted as a Python web service.
- For prototype submission, runnable local setup is acceptable; demo video required if not hosted.

---

## 11. Observability & Evaluation

### 11.1 Logs

- **Loading report:** per-URL fetch/extract status and errors.
- **Chunking report:** chunk counts and strategy stats.
- **Ingestion report:** vectors ingested, duplicates skipped, collection info.
- **Retrieval logs:** query, scores, selected chunks, threshold outcome.
- **Answer logs:** final response type, answer, source, supporting chunks, model metadata.

### 11.2 Evaluation

Evaluation dataset (10–15 questions) measures:
- factual accuracy
- retrieval relevance
- citation correctness
- citation-to-answer consistency
- unsupported-answer handling
- investment-advice refusal
- PII handling
- max 3-sentence compliance

Artifacts:
- `evaluation/test_questions.json`
- `evaluation/evaluation_results.json`
- `evaluation/evaluation_report.md`

---

## 12. Security, Privacy, and Compliance Controls

- **Source control:** allowlist-only URLs from Axis MF/SEBI/AMFI.
- **No crawling:** fetch only configured URLs.
- **PII protection:** no request/process/store of PAN, Aadhaar, bank details, OTP, email, phone.
- **No persistence of chats:** default off.
- **Secret safety:** `.env` + `.gitignore`; no secrets in logs.
- **Safe responses:** refusal for advice/returns; abstention for unsupported/low-confidence.
- **Transparency:** one citation + last-updated date on factual answers.

---

## 13. Key Design Decisions

1. **FastAPI + Next.js split:** clear separation of RAG/backend logic and chat UI.
2. **ChromaDB persistent local store:** simple, inspectable vector DB suitable for prototype scale.
3. **SentenceTransformers `all-MiniLM-L6-v2`:** lightweight embedding model for factual FAQ retrieval.
4. **Modular LLM provider interface:** Groq initial, but provider/model switchable via config.
5. **Per-stage artifacts:** required for auditability and evaluation of the full RAG workflow.
6. **Strict response contract:** max 3 sentences + one citation + last-updated + no advice.

---

## 14. Risks & Architectural Mitigations

| Risk | Architectural Mitigation |
|---|---|
| Wrong scheme/plan mixing | Metadata tagging (scheme/plan), retrieval filtering, prompt constraints, evaluation checks |
| Hallucinated answers | Context-only prompting, threshold-based abstention, post-response checks |
| Source fetch failures/changes | Approved source registry, loading reports, raw snapshots |
| Duplicate vectors on re-ingest | Stable chunk IDs + idempotent upsert |
| Provider/model change breakage | Provider abstraction + config-driven model selection |
| Secret leakage | `.env` only, `.gitignore`, no secret logging |

---

## 15. Future Enhancements (Out of Scope for v1)

- Authenticated user sessions and personalized history (with explicit consent)
- More AMC/scheme coverage
- Automated source freshness checks and scheduled re-ingestion
- Hybrid retrieval (keyword + vector) and reranking
- Admin dashboard for source health and evaluation monitoring
- Multilingual support
