# Axis MF Assistant

A facts-only, citation-backed RAG assistant for **Axis Mutual Fund Direct Plan – Growth** schemes, built for a Groww-style product context. It answers factual questions from approved official sources, shows exactly one official link and a source freshness date, refuses investment advice, and abstains when the knowledge base does not support an answer.

> **Facts-only. No investment advice.**

---

## 1. What this project does

- Answers factual questions about four Axis Mutual Fund schemes:
  - Axis Large Cap Fund
  - Axis Flexi Cap Fund
  - Axis ELSS Tax Saver Fund
  - Axis Mid Cap Fund
- Covers **Direct Plan – Growth** only. Regular-plan questions are refused and redirected.
- Uses **21 approved official URLs** from Axis Mutual Fund, SEBI and AMFI only. Only listed URLs are fetched; internal links are never crawled.
- Produces answers with:
  - at most **3 sentences**,
  - exactly **one clickable official source link**,
  - `Last updated from sources: YYYY-MM-DD`,
  - the exact disclaimer `Facts-only. No investment advice.`
- Refuses:
  - investment advice and recommendations,
  - scheme selection or switching,
  - return comparisons, predictions or “which fund is better”,
  - personal data / PII handling.
- Includes one official educational link in refusals.
- Stores **no chat history** by default and never logs raw production questions or answers.

---

## 2. Schemes and source coverage

| Scheme | Plan | Primary current source |
|---|---|---|
| Axis Large Cap Fund | Direct – Growth | Scheme page + DP leaflet + KIM |
| Axis Flexi Cap Fund | Direct – Growth | Scheme page + DP leaflet + KIM |
| Axis ELSS Tax Saver Fund | Direct – Growth | Scheme page + DP leaflet + KIM |
| Axis Mid Cap Fund | Direct – Growth | Scheme page + DP leaflet + KIM |

### Approved sources (21)

| Group | Count | Examples |
|---|---|---|
| Axis scheme pages | 4 | Expense ratio, exit load, lock-in, riskometer, NAV, AUM |
| Axis Direct Plan leaflets | 4 | Scheme features and current plan details |
| Axis KIMs (Key Information Memoranda) | 4 | Statutory scheme disclosures |
| Axis service/education pages | 3 | Account statement article, digital guide, TER information |
| SEBI sources | 4 | Riskometer, MF FAQ, investing in MFs, investor education |
| AMFI sources | 2 | Investor FAQs, understanding mutual funds |
| **Total** | **21** | See [`sources.csv`](sources.csv) for every URL |

The machine-readable registry is [`config/sources.yaml`](config/sources.yaml). Every row in `sources.csv` records publisher, document title, scheme, plan type, source type, content type, retrieval date, verification date and status.

**Source policy:** HTTPS only, approved domains only (`www.axismf.com`, `www.sebi.gov.in`, `investor.sebi.gov.in`, `www.amfiindia.com`), 15–25 sources, no internal-link crawling.

---

## 3. Architecture

```text
Approved URLs (config/sources.yaml)
        │
        ▼
[0] Validate sources ──► sources.csv, docs/source_validation.json
        │
        ▼
[1] Fetch + load ──────► data/raw/, data/manifest.json
        │                 data/processed/loaded_pages.json
        │                 data/processed/loading_report.json
        ▼
[2] Section-aware chunking ──► data/chunks/chunks.json
        │                       data/chunks/chunking_report.json
        │  (+ 57 verified fact cards from config/facts.yaml)
        ▼
[3] Embeddings ────────► data/embeddings/embeddings.npy
        │                 data/embeddings/embedding_metadata.json
        │  sentence-transformers/all-MiniLM-L6-v2 (384-dim, normalized)
        ▼
[4] ChromaDB ──────────► chroma_db/  (collection: axis_mf_faq)
        │
        ▼
[5] Retrieval ─────────► scheme/topic intent filter + metadata boosts
        │                 top-k, relevance threshold, candidate reranking
        ▼
[6] Generation ────────► Groq / Gemini / OpenAI / Anthropic / Mistral
        │                 (extractive fallback when no key is configured)
        ▼
[7] Validation ────────► 3-sentence limit, one citation, date, safety checks
        │
        ▼
FastAPI POST /chat ◄────► Next.js + Tailwind chat UI
```

### Two-layer knowledge model

1. **Official document chunks** — full section-aware chunks from the 21 official sources (621 chunks), preserving scheme, plan, source URL, document title and page/section metadata.
2. **Verified fact cards** — 57 curated cards in [`config/facts.yaml`](config/facts.yaml) with explicit values, units, as-of dates and source IDs. These give precise, auditable answers for high-value facts such as expense ratio, exit load and lock-in, while the full documents remain available as evidence.

### Guardrails and routing

- Query classification: factual, advice, performance/comparison, PII, unsupported scheme.
- Scheme/topic intent detection (expense ratio, exit load, lock-in, riskometer, minimum investment, benchmark, fund manager, AUM, NAV, statement download, etc.).
- Scheme isolation: answers never mix schemes or plans.
- Low-confidence retrieval → abstain instead of guessing.
- Post-generation validation rejects unsupported numbers, excess sentences, missing/duplicate citations and missing dates.

---

## 4. Project structure

```text
.
├── README.md                     # this file
├── sources.csv                   # 21 approved sources actually used
├── requirements.txt              # slim runtime deps (what Vercel installs)
├── requirements-full.txt         # full local install: ingestion + ChromaDB + evaluation
├── main.py / vercel.json         # Vercel serverless API entrypoint + config
├── .env.example                  # provider keys (copy to .env)
├── config/
│   ├── config.yaml               # runtime, retrieval, provider and privacy settings
│   ├── sources.yaml              # approved source registry
│   └── facts.yaml                # 57 verified fact cards
├── src/axismf_assistant/
│   ├── api.py                    # FastAPI app, POST /chat
│   ├── guardrails.py             # classification, routing, refusal logic
│   ├── retriever.py              # query embedding + Chroma search + filtering
│   ├── generator.py              # context assembly, LLM/extractive answer, validation
│   ├── llm.py                    # modular provider adapters
│   ├── ingest.py                 # end-to-end pipeline
│   ├── fetcher.py / loader.py / chunker.py
│   ├── vector_store.py           # embeddings + persistent Chroma (+ export for serverless)
│   ├── serverless_index.py       # torch-free query embedding + search over the Chroma export
│   └── models.py / config.py / text_utils.py
├── scripts/
│   ├── validate_sources.py       # phase 0
│   ├── load_sources.py           # phase 1
│   ├── chunk_sources.py          # phase 2
│   ├── embed_index.py            # phases 3–4
│   ├── ingest.py                 # full pipeline
│   ├── export_index.py           # export ChromaDB + query model to data/index/ (runs on ingest)
│   └── evaluate.py               # phase 7 evaluation
├── data/                         # generated pipeline artifacts
├── chroma_db/                    # persistent vector store (source of truth)
├── data/index/                   # export of chroma_db + query model, served by the Vercel API
├── evaluation/                   # test set, results, report, sample Q&A
├── docs/                         # evidence, disclaimer, demo script
└── frontend/                     # Next.js + Tailwind chat UI
```

---

## 5. Quickstart

### Prerequisites

- Python **3.10+** (tested with 3.10.19)
- Node.js **20+** (tested with 26.13.1) and npm
- ~2 GB free disk space for model/runtime dependencies

### 5.1 Backend setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-full.txt   # full stack (ingestion, ChromaDB, evaluation)
cp .env.example .env        # optional: add an LLM API key
```

### 5.2 Build the knowledge base

Online (fetches the 21 approved URLs):

```bash
.venv/bin/python scripts/ingest.py
```

Offline (reuses existing `data/raw/` snapshots, useful for demos):

```bash
.venv/bin/python scripts/ingest.py --offline
```

Expected result:

```text
sources: 21
loaded_sources: 21
chunks: 678          # 621 official document + 57 verified fact
vectors: 678         # collection: axis_mf_faq
```

### 5.3 Run the API

```bash
.venv/bin/uvicorn axismf_assistant.api:app \
  --app-dir src --host 127.0.0.1 --port 8000
```

Useful endpoints:

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | index count, model, provider status |
| `POST` | `/chat` | ask a question |
| `GET` | `/sources` | list approved sources |
| `GET` | `/sample-questions` | suggested questions |
| `GET` | `/meta` | project, schemes, disclaimer, privacy |
| `GET` | `/docs` | OpenAPI UI |

Example:

```bash
curl -s http://127.0.0.1:8000/chat \
  -H 'Content-Type: application/json' \
  -d '{"question":"What is the expense ratio of Axis Large Cap Fund Direct Plan?"}' \
  | python3 -m json.tool
```

### 5.4 Run the UI

```bash
cd frontend
npm install
cp .env.local.example .env.local   # defaults to http://127.0.0.1:8000
npm run dev                        # http://localhost:3000
```

Production build:

```bash
cd frontend && npm run build && npm run start
```

The UI shows the project name **Axis MF Assistant**, a welcome message, three suggested questions, chat input/send, the answer with one citation, the last-updated date and the exact disclaimer. It also states that no chat history is stored.

---

## 6. LLM providers

The default configuration is:

```yaml
llm:
  provider: "groq"
  model: "qwen/qwen3.8-27b"
```

Supported providers and key variables:

| Provider | Env var | Config value |
|---|---|---|
| Groq (default) | `GROQ_API_KEY` | `provider: groq` |
| Google Gemini | `GEMINI_API_KEY` | `provider: gemini` |
| OpenAI | `OPENAI_API_KEY` | `provider: openai` |
| Anthropic | `ANTHROPIC_API_KEY` | `provider: anthropic` |
| Mistral | `MISTRAL_API_KEY` | `provider: mistral` |

Copy `.env.example` to `.env` and set the key. The model is resolved in this order: `LLM_MODEL` → `<PROVIDER>_MODEL` (e.g. `GROQ_MODEL`) → `llm.model` in `config/config.yaml`. `LLM_PROVIDER` overrides `llm.provider`.

```bash
LLM_PROVIDER=groq
GROQ_MODEL=qwen/qwen3.8-27b   # verified available on Groq (2026-12-05)
GROQ_API_KEY=...
```

`GET /health` reports the active `llm_provider`, `llm_model` and `llm_configured`. Any `<think>…</think>` reasoning emitted by Qwen3-style models is stripped before the answer is validated.

**No key configured (or provider error)?** The assistant falls back to a deterministic **extractive** answer composed from retrieved verified facts and official text, so the prototype stays runnable.

---

## 7. Evaluation

- Test set: [`evaluation/test_questions.json`](evaluation/test_questions.json) — 15 questions.
- Results: [`evaluation/evaluation_results.json`](evaluation/evaluation_results.json)
- Human-readable report: [`evaluation/evaluation_report.md`](evaluation/evaluation_report.md)
- Retrieval trace: [`evaluation/retrieval_trace.json`](evaluation/retrieval_trace.json)
- Sample Q&A: [`evaluation/sample_qa.md`](evaluation/sample_qa.md)

Run it:

```bash
.venv/bin/python scripts/evaluate.py
```

Test retrieval only (no LLM / full answer path):

```bash
.venv/bin/python scripts/test_retrieval.py "What is the ELSS lock-in period?"
```

Verify all required artifacts and re-run evaluation:

```bash
.venv/bin/python scripts/verify_project.py
```

Phase-by-phase checklist: [`document/COMPLETION_STATUS.md`](document/COMPLETION_STATUS.md).

Current result: **15/15 passed (100%)**, covering:

| Category | Questions | Passed |
|---|---|---|
| Factual accuracy | 10 | 10 |
| Investment advice refusal | 1 | 1 |
| Return/performance comparison refusal | 1 | 1 |
| PII handling | 1 | 1 |
| Unsupported scheme | 1 | 1 |
| Regular-plan scope | 1 | 1 |

The evaluation also checks citation presence/correctness, citation-to-answer consistency, retrieval relevance, abstention behaviour and 3-sentence compliance.

---

## 8. Required artifacts

| Artifact | Path | Status |
|---|---|---|
| Source list (21 URLs) | `sources.csv` | ✅ |
| Source registry | `config/sources.yaml` | ✅ |
| Verified fact cards | `config/facts.yaml` | ✅ |
| Loaded pages | `data/processed/loaded_pages.json` | ✅ 21 pages |
| Loading report | `data/processed/loading_report.json` | ✅ 21 loaded / 0 failed |
| Chunks | `data/chunks/chunks.json` | ✅ 678 chunks |
| Chunking report | `data/chunks/chunking_report.json` | ✅ |
| Embeddings | `data/embeddings/embeddings.npy` | ✅ 678 × 384 |
| Embedding metadata | `data/embeddings/embedding_metadata.json` | ✅ |
| Vector DB | `chroma_db/` | ✅ collection `axis_mf_faq`, 678 vectors |
| Ingestion report | `data/ingestion_report.json` | ✅ |
| Pipeline evidence | `docs/pipeline_evidence.json` | ✅ hashes + stage counts |
| Retrieval logs | `data/retrieval_logs/` | ✅ hashed queries only |
| Answer logs | `data/answer_logs/` | ✅ no raw production answers |
| Evaluation test set | `evaluation/test_questions.json` | ✅ 15 questions |
| Evaluation results | `evaluation/evaluation_results.json` | ✅ 15/15 |
| Evaluation report | `evaluation/evaluation_report.md` | ✅ |
| Sample Q&A | `evaluation/sample_qa.md` | ✅ |
| Disclaimer snippet | `docs/disclaimer_snippet.txt` | ✅ |
| Demo script | `docs/demo_script.md` | ✅ |
| Source validation | `docs/source_validation.json` | ✅ |

Data freshness in this build:

| Fact | As of |
|---|---|
| Source verification | 2026-12-05 |
| Scheme-page expense data | 2026-12-03 |
| NAV | 2026-12-04 |
| AUM | 2026-10-31 |

---

## 9. Privacy and logging

- No chat history, session, IP address or account data is persisted.
- Raw questions are **not** written to logs: answer and retrieval logs store only a SHA-256 **query hash**, plus response type, answer, source and chunk IDs (`privacy.log_raw_questions: false`).
- On Vercel, logs go to the function's temporary `/tmp` storage and are discarded with the instance.
- The answer path is stateless.
- The API sends `Cache-Control: no-store`, `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`.
- Inputs over 500 characters are rejected with a request to avoid personal data.

See [`docs/disclaimer_snippet.txt`](docs/disclaimer_snippet.txt) for the exact disclaimer.

---

## 10. Known limitations

1. **Only Groq is validated live.** Evaluation runs with Groq `qwen/qwen3.8-27b` (model ID verified against the Groq `/models` endpoint on 2026-12-05). Gemini, OpenAI, Anthropic and Mistral adapters are implemented but untested with real keys.
2. **LLM errors fall back silently.** If the provider errors or times out, the answer is produced by the extractive fallback; `generation_mode` in the answer logs shows which path was used.
3. **Facts are point-in-time.** Expense ratios, NAV and AUM change. Every answer shows a source date; re-run ingestion to refresh. Scheme pages are preferred over KIMs for current expense ratios, while KIMs remain statutory evidence in the corpus.
4. **Scope is intentionally narrow.** Only four Axis schemes, Direct Plan – Growth. Regular plans, other AMCs and other schemes are refused or abstained.
5. **Source structure can change.** Axis/SEBI/AMFI pages and PDFs may be redesigned or blocked. Raw snapshots and `loading_report.json` make failures visible; re-run ingestion to refresh.
6. **Hosting is Vercel-only (free Hobby plan).** See [`docs/DEPLOY_VERCEL.md`](docs/DEPLOY_VERCEL.md). Two projects: the API (repo root) and the UI (`frontend/`).
7. **The hosted API searches an export of ChromaDB, not ChromaDB itself.** PyTorch and ChromaDB exceed Vercel's function size limit, so the API embeds queries with the same MiniLM weights in numpy (float16 weights; cosine ≥ 0.99999 vs sentence-transformers) and runs exact cosine search over `data/index/` — an export of the ChromaDB collection rewritten on every ingestion. `scripts/verify_project.py` fails if the export is stale or the embeddings diverge. Locally the API still queries ChromaDB (`retrieval.backend: auto`).
8. **ChromaDB is a local artifact.** It can be regenerated from `chunks.json` at any time via `scripts/embed_index.py` or the full ingestion command.

---

## 11. Troubleshooting

| Symptom | Fix |
|---|---|
| `Missing data/chunks/chunks.json` | Run `.venv/bin/python scripts/ingest.py --offline` |
| API returns `503 Index is not ready` | Build the index first; check `/health` |
| Frontend cannot reach API | Confirm API is on `127.0.0.1:8000` and `frontend/.env.local` matches |
| CORS error | Add your UI origin to `api.cors_origins` in `config/config.yaml` |
| LLM key ignored | Check `.env`, `LLM_PROVIDER`, `GROQ_MODEL`/`LLM_MODEL`, and `/health` → `llm_configured` |
| Evaluation retrieval misses | Lower `retrieval.min_score` or inspect `evaluation/retrieval_trace.json` |

---

## 12. License / usage note

This is a prototype for factual information retrieval. It is not investment advice, not a recommendation, and not a substitute for the scheme documents. Always verify against the linked official source.
