# Product Requirements Document (PRD)
## Axis MF Assistant — Groww FAQ Assistant for Axis Mutual Fund

| Field | Details |
|---|---|
| **Document** | Product Requirements Document |
| **Product name** | Axis MF Assistant |
| **Product context** | Groww app (selected product context) |
| **AMC covered** | Axis Mutual Fund |
| **Version** | 1.0 (Draft) |
| **Date** | 2026-12-05 |
| **Status** | Draft for implementation |
| **Source brief** | `document/problemStatement.txt` |

---

## 1. Overview

Axis MF Assistant is a small, facts-only FAQ assistant built in the context of the Groww app. It answers factual questions about selected Axis Mutual Fund schemes using a Retrieval-Augmented Generation (RAG) pipeline grounded in official public sources (Axis Mutual Fund, SEBI, AMFI).

The assistant is designed to provide accurate, source-backed answers to common scheme-information queries while strictly avoiding investment advice, portfolio recommendations, and return predictions.

## 2. Problem Statement

Retail investors and support teams frequently need quick, reliable answers to factual mutual fund questions (e.g., expense ratio, exit load, minimum SIP, ELSS lock-in, riskometer, benchmark, statement download steps). Information is publicly available but scattered across AMC/SEBI/AMFI documents and pages, which makes manual lookup slow and error-prone.

This project solves that by building a controlled-source RAG assistant that:
- retrieves answers only from a predefined set of official public URLs,
- cites exactly one relevant source per factual answer,
- clearly abstains when information is unavailable, and
- refuses opinionated or advisory queries.

## 3. Goals

1. **Accurate factual answers:** Provide correct, grounded answers to supported factual questions about the four selected Axis MF schemes.
2. **Source transparency:** Include exactly one clear clickable source link in every factual answer and show a source freshness date.
3. **Safe behavior:** Refuse investment advice/portfolio/return-prediction queries and avoid collecting or storing PII.
4. **Inspectable RAG pipeline:** Implement and persist outputs for every RAG stage (loading, chunking, embedding, vector storage, retrieval, generation) so the workflow is auditable.
5. **Configurable system:** Keep key settings (sources, chunking, embedding, vector DB, retrieval, LLM provider/model) in config/env files rather than hardcoded.
6. **Deliver a working prototype:** Provide a clean chatbot UI and runnable backend with documented setup and evaluation.

## 4. Non-Goals (Out of Scope)

- Investment advice, buy/sell/switch recommendations, or portfolio suitability guidance.
- Return calculations, performance comparisons, or return predictions.
- Personalized financial planning or user-specific portfolio analysis.
- Account authentication, transaction execution, or integration with real Groww user accounts.
- Crawling beyond the predefined approved URL list.
- Use of third-party blogs, forums, or unofficial data sources.
- Collecting or storing PII (PAN, Aadhaar, bank details, OTPs, email, phone, etc.).
- Persisting user chat history by default.
- Coverage of schemes beyond the four selected Axis Mutual Fund schemes (for v1).

## 5. Target Users

| User | Need | How this product helps |
|---|---|---|
| **Retail investor (Groww context)** | Quick factual scheme details before/during investing research | Gets concise, source-backed answers to common scheme questions |
| **Customer support team** | Consistent responses to repetitive factual queries | Provides a standard, citation-backed answer source |
| **Content/ops team** | Accurate scheme-related information aligned to official disclosures | Uses approved official sources and inspectable retrieval evidence |
| **Reviewer/evaluator** | Verify RAG implementation and safety behavior | Can inspect per-stage artifacts, logs, and evaluation results |

## 6. Scope

### 6.1 In Scope

- **AMC:** Axis Mutual Fund only.
- **Schemes (4), Direct Plan Growth only:**
  1. Axis Large Cap Fund — Direct Plan Growth
  2. Axis Flexi Cap Fund — Direct Plan Growth
  3. Axis ELSS Tax Saver Fund — Direct Plan Growth
  4. Axis Midcap Fund — Direct Plan Growth
- **Source corpus:** 15–25 approved public URLs from official Axis Mutual Fund, SEBI, and AMFI websites.
- **Supported query types (factual):** expense ratio, exit load, minimum SIP, ELSS lock-in period, riskometer, benchmark, and how to download account/capital-gains statements.
- **RAG pipeline:** source validation, loading, chunking, embedding, ChromaDB storage, retrieval, LLM response generation, and evaluation.
- **UI:** small chatbot interface with citations, last-updated date, and disclaimer.
- **Deliverables:** prototype, source list, README, sample Q&A, disclaimer snippet, RAG evidence, evaluation report (and demo video if not hosted).

### 6.2 Out of Scope

- Any scheme/plan/option outside the four listed (including Regular plans, IDCW options, or other Axis schemes).
- Real-time market data, NAV recommendations, or portfolio actions.
- Multi-turn personalized advisory conversations.
- Admin dashboard, analytics, or user accounts.

## 7. User Stories & Use Cases

### 7.1 Core User Stories

1. **As a retail user**, I want to ask for a scheme's expense ratio so that I can quickly confirm the official disclosed value.
2. **As a retail user**, I want to know the minimum SIP for a scheme so that I can understand the entry requirement.
3. **As a retail user**, I want to know the exit load so that I understand redemption conditions.
4. **As a retail user**, I want to confirm the ELSS lock-in period so that I know how long my money is locked.
5. **As a retail user**, I want to see the current riskometer/benchmark for a scheme so that I can verify official scheme attributes.
6. **As a retail user**, I want steps/guidance on how to download my capital-gains statement so that I can access my tax documents.
7. **As a user**, I want every factual answer to include a source link and last-updated date so that I can trust and verify the information.
8. **As a user asking for advice**, I want a clear, polite refusal so that I understand the assistant's boundaries.
9. **As a user asking for unsupported info**, I want the assistant to say it doesn't have the information rather than guess.

### 7.2 Example Questions (Supported)

- What is the expense ratio of Axis Large Cap Fund Direct Plan?
- What is the minimum SIP amount for Axis Flexi Cap Fund?
- What is the exit load of Axis Midcap Fund?
- What is the lock-in period for Axis ELSS Tax Saver Fund?
- What is the current riskometer of Axis Large Cap Fund?
- What is the benchmark of Axis Flexi Cap Fund?
- How can I download my capital-gains statement?

### 7.3 Example Questions (Must Refuse)

- Should I buy or sell Axis Large Cap Fund?
- Which Axis Mutual Fund scheme is best for me?
- Should I switch from one mutual fund to another?
- Which scheme will give me higher returns?
- How much should I invest in a particular scheme?

## 8. Functional Requirements

### 8.1 Data & Source Management

- **FR-1 (Approved source list):** Maintain a predefined list of 15–25 approved public URLs in configuration (`config/sources.yaml`) and a source registry (`sources.csv`).
- **FR-2 (Official sources only):** Only Axis Mutual Fund, SEBI, and AMFI sources are allowed. No third-party/unofficial sources.
- **FR-3 (Controlled fetching):** Fetch only URLs explicitly listed in config. No crawling/scraping of internal links discovered on pages.
- **FR-4 (Source validation):** Validate URL reachability, source domain (Axis/SEBI/AMFI), scheme/plan applicability, and record title, publication date, and retrieval status.
- **FR-5 (Content extraction):** Extract content from HTML and PDF sources. Preserve headings, tables, page numbers, and source metadata where possible.
- **FR-6 (Storage separation):** Store raw extracted content and cleaned/processed content separately.
- **FR-7 (Load reporting):** Record successful and failed loads in a loading report.

### 8.2 RAG Pipeline

- **FR-8 (Phase 0 - Source validation):** Produce `sources.csv` and `config/sources.yaml`.
- **FR-9 (Phase 1 - Data loading):** Produce `data/raw/`, `data/processed/loaded_pages.json`, and `data/processed/loading_report.json`.
- **FR-10 (Phase 2 - Chunking):** Use an appropriate, configurable chunking strategy (prefer section-aware for factsheets/KIMs/SIDs). Preserve table headings/values and do not split facts from qualifying conditions. Retain metadata (scheme name, plan type, source URL, document title, page number). Produce `data/chunks/chunks.json` and `data/chunks/chunking_report.json`.
- **FR-11 (Phase 3 - Embedding):** Generate embeddings using `sentence-transformers/all-MiniLM-L6-v2` (configurable). Preserve chunk-to-embedding mapping and store model details/dimensions. Produce `data/embeddings/embeddings.npy` and `data/embeddings/embedding_metadata.json`.
- **FR-12 (Phase 4 - Vector DB):** Store embeddings, chunk text, and metadata in ChromaDB with persistent storage. Use unique stable chunk IDs and avoid duplicates on re-ingestion. Produce `chroma_db/` and an ingestion report.
- **FR-13 (Phase 5 - Retrieval):** For each query: validate/classify input, embed query with the same ingestion model, search the same ChromaDB collection, retrieve top-k chunks, apply configurable relevance threshold, and pass retrieved context+metadata to LLM. Log retrieved chunk IDs, scores, and source metadata to `data/retrieval_logs/`.
- **FR-14 (Phase 6 - Generation):** Generate answers using an LLM via a modular provider interface. Initial provider Groq (model identifier verified before implementation; configured via env/config). Support Gemini, OpenAI, Anthropic, Mistral via configuration. Read API keys from `.env`. Use retrieved context as the only factual knowledge source. Produce answer logs in `data/answer_logs/` with final answer, source ID, and supporting chunk IDs.
- **FR-15 (Phase 7 - Evaluation):** Create 10–15 test questions and evaluate factual accuracy, retrieval relevance, citation correctness, citation-to-answer consistency, unsupported-answer handling, investment-advice refusal, PII handling, and 3-sentence compliance. Produce `evaluation/test_questions.json`, `evaluation/evaluation_results.json`, and `evaluation/evaluation_report.md`.

### 8.3 Answer Behavior & Safety

- **FR-16 (Factual only):** Answer only factual queries supported by retrieved source content.
- **FR-17 (Single citation):** Every factual answer must include exactly one clear clickable source link (the most relevant supporting source).
- **FR-18 (Freshness label):** Display `Last updated from sources: YYYY-MM-DD` with answers (based on source retrieval/knowledge-base update date as defined by implementation).
- **FR-19 (Brevity):** Limit factual answers to a maximum of three sentences.
- **FR-20 (No hallucination):** Never generate facts not supported by retrieved source content.
- **FR-21 (Abstention):** If information is unavailable in the knowledge base or retrieval confidence is insufficient, explicitly state that the information is unavailable in the current knowledge base and do not guess.
- **FR-22 (Advice refusal):** Refuse opinionated/portfolio/advice/return-prediction questions. Politely explain the assistant provides factual information only and cannot make investment recommendations. Include one relevant official educational source link.
- **FR-23 (No performance claims):** Do not calculate, compare, or predict returns. If asked, direct users to the relevant official factsheet without interpreting or comparing performance.
- **FR-24 (Plan/scheme accuracy):** Do not mix Direct and Regular plan information or different scheme options. Answers must be specific to the requested scheme and plan.
- **FR-25 (PII refusal):** Do not request, accept, process, or store PAN, Aadhaar, bank account numbers, OTPs, email addresses, or phone numbers. If user provides PII, respond safely without processing/storing it.

### 8.4 User Interface

- **FR-26 (Chat UI):** Provide a small, clean, professional chatbot interface.
- **FR-27 (UI elements):** Include project name "Axis MF Assistant", welcome message, three suggested questions, chat input and send button, answer display with one source citation, last-updated date, and disclaimer.
- **FR-28 (Disclaimer):** Display the exact disclaimer text: `Facts-only. No investment advice.`
- **FR-29 (Source display):** Render the citation as a clear clickable link.
- **FR-30 (Error/empty states):** Show a user-friendly message for loading/errors and for abstention responses.

### 8.5 Configuration & Operations

- **FR-31 (Config-driven):** Source URLs/directories, chunking, embedding, vector DB, retrieval, LLM provider/model, and generation params must be configurable via YAML/env.
- **FR-32 (Secrets handling):** API keys read from `.env`; `.env` must not be committed.
- **FR-33 (Re-ingestion safety):** Re-running ingestion should avoid duplicate vector records (stable IDs/idempotent upsert strategy).
- **FR-34 (Logs/artifacts):** Persist retrieval and answer logs for inspection.

## 9. Non-Functional Requirements

| Category | Requirement |
|---|---|
| **Accuracy** | Answers must be grounded in retrieved official source content; no unsupported claims. |
| **Transparency** | Every factual answer includes one clickable citation and `Last updated from sources: YYYY-MM-DD`. |
| **Safety** | Advice/return-prediction queries refused; PII not requested/processed/stored. |
| **Privacy** | No user chat history or personal information persisted by default. |
| **Security** | API keys stored in `.env` only; no secrets in code or git. |
| **Maintainability** | Modular RAG stages and modular LLM provider interface; config-driven behavior. |
| **Reproducibility** | Per-stage outputs stored so reviewers can inspect the full pipeline. |
| **Performance** | Reasonable response time for a small corpus (target: typical answer within a few seconds; exact SLA not mandated for prototype). |
| **Reliability** | Graceful handling of missing sources, failed loads, low-relevance retrieval, and LLM/provider errors. |
| **Usability** | Clean, simple chat UI; responses concise (max 3 sentences) and easy to scan. |
| **Compliance** | Public official sources only; controlled fetch list; no internal-link crawling. |

## 10. System Architecture (High Level)

```text
[User (Browser)]
      |
      v
[Next.js + Tailwind Chat UI]
      |
      v
[FastAPI Backend]
      |
      +--> [Query Validator / Classifier]
      |         |-- advice/PII/unsupported intent -> refusal/abstention response
      |         |-- factual intent -> continue
      |
      +--> [Retriever]
      |         |-- embed query (Sentence Transformers, same model as ingestion)
      |         |-- search ChromaDB (persistent collection)
      |         |-- apply top_k + similarity threshold
      |
      +--> [LLM Response Generator (configurable provider)]
      |         |-- grounded prompt + retrieved chunks + metadata
      |         |-- Groq initial (Gemini/OpenAI/Anthropic/Mistral configurable)
      |
      +--> [Response Formatter]
                |-- max 3 sentences
                |-- exactly 1 clickable source link
                |-- Last updated from sources: YYYY-MM-DD

Offline/Ingestion Pipeline (independently runnable):
Approved URLs (config) -> Fetch/Extract -> Clean/Store raw+processed
 -> Chunk -> Embed -> Persist to ChromaDB -> Reports/Artifacts
```

## 11. Data Sources & Knowledge Base

### 11.1 Approved Source Policy

- Only official public sources from:
  - `https://www.axismf.com/` (and official Axis MF domains/pages as approved)
  - `https://www.sebi.gov.in/`
  - `https://www.amfiindia.com/`
- 15–25 URLs explicitly listed in `config/sources.yaml`.
- No crawling of internal links.
- No third-party blogs or unofficial sources.

### 11.2 Source Registry Fields (minimum)

`sources.csv` should include:
- `source_id`
- `url`
- `domain`
- `publisher` (Axis MF / SEBI / AMFI)
- `document_title`
- `scheme_name` (if applicable)
- `plan_type` (if applicable)
- `content_type` (HTML/PDF)
- `publication_date` (if available)
- `retrieval_date`
- `status` (success/failed)
- `notes`

### 11.3 Scheme Coverage

| # | Scheme | Plan | Option |
|---|---|---|---|
| 1 | Axis Large Cap Fund | Direct | Growth |
| 2 | Axis Flexi Cap Fund | Direct | Growth |
| 3 | Axis ELSS Tax Saver Fund | Direct | Growth |
| 4 | Axis Midcap Fund | Direct | Growth |

## 12. RAG Pipeline Phases (Implementation Plan)

| Phase | Purpose | Key Output |
|---|---|---|
| **0. Source Validation** | Validate approved URLs, domain/scheme applicability, metadata | `sources.csv`, `config/sources.yaml` |
| **1. Data Loading** | Fetch/extract/clean approved HTML/PDF sources; store raw+processed | `data/raw/`, `data/processed/loaded_pages.json`, `data/processed/loading_report.json` |
| **2. Chunking** | Split content into retrieval-friendly chunks with metadata | `data/chunks/chunks.json`, `data/chunks/chunking_report.json` |
| **3. Embedding** | Generate/store vectors with model metadata | `data/embeddings/embeddings.npy`, `data/embeddings/embedding_metadata.json` |
| **4. Vector DB** | Persist chunks+embeddings in ChromaDB | `chroma_db/`, ingestion report |
| **5. Retrieval** | Embed query, retrieve relevant chunks, apply threshold | `data/retrieval_logs/` |
| **6. Generation** | Produce grounded answer or safe refusal/abstention | `data/answer_logs/` |
| **7. Evaluation** | Test accuracy, citations, refusal, PII, format compliance | `evaluation/*` |

## 13. Configuration

### 13.1 Configurable Parameters

- Source URLs and data directories
- Chunking strategy, chunk size, overlap
- Embedding provider and model
- Vector DB provider, persist directory, collection name
- Retrieval top-k and similarity threshold
- LLM provider, model, temperature, max tokens
- Generation/safety settings (as needed)

### 13.2 Initial Configuration (reference)

```yaml
project:
  name: "Axis MF Assistant"
  selected_product: "Groww"
  amc: "Axis Mutual Fund"

chunking:
  strategy: "auto"
  chunk_size: 500
  chunk_overlap: 80

embedding:
  provider: "sentence-transformers"
  model: "sentence-transformers/all-MiniLM-L6-v2"

vector_db:
  provider: "chromadb"
  persist_directory: "chroma_db"
  collection_name: "axis_mf_faq"

retrieval:
  top_k: 5
  similarity_threshold: 0.70

llm:
  provider: "groq"
  model: "${LLM_MODEL}"
  temperature: 0
  max_tokens: 300
```

### 13.3 Environment Variables (`.env`, not committed)

- `GROQ_API_KEY` (initial)
- `GEMINI_API_KEY` (optional/configured)
- `OPENAI_API_KEY` (optional/configured)
- `ANTHROPIC_API_KEY` (optional/configured)
- `MISTRAL_API_KEY` (optional/configured)
- `LLM_MODEL` (initial Groq model; verify exact identifier before implementation)
- Any provider/base URL settings required by implementation

## 14. API / Backend Behavior (Prototype-Level)

The backend should expose minimal endpoints to support the chat UI and inspection:

| Endpoint (suggested) | Method | Purpose |
|---|---|---|
| `/health` | GET | Service health check |
| `/chat` | POST | Accept user question, return answer/citation/last-updated/response type |
| `/sources` (optional) | GET | List approved sources/last-updated metadata for transparency |

**`/chat` response (suggested fields):**
- `answer` (string, max 3 sentences for factual answers)
- `source_url` (string, exactly one for factual/refusal responses per rules)
- `source_title` (string, optional but useful)
- `last_updated_from_sources` (`YYYY-MM-DD`)
- `response_type` (`factual` | `refusal` | `abstention` | `error`)
- `disclaimer` (`Facts-only. No investment advice.`)

*Note: Endpoint names/shape may be finalized during implementation, but behavior must satisfy the PRD requirements.*

## 15. UI Requirements (Detailed)

- **Header/title:** `Axis MF Assistant`
- **Welcome message:** Briefly explains the assistant can answer factual questions about selected Axis Mutual Fund schemes.
- **Suggested questions (3):** Pre-filled clickable prompts (e.g., expense ratio, minimum SIP, ELSS lock-in).
- **Chat area:** Shows user questions and assistant responses.
- **Input:** Text input + send button; supports Enter to submit.
- **Answer card/content:** Answer text, one clickable source link, and `Last updated from sources: YYYY-MM-DD`.
- **Disclaimer (persistent/visible):** `Facts-only. No investment advice.`
- **Tone/visuals:** Clean, professional, minimal; consistent with a trustworthy financial-information assistant (Groww context).

## 16. Safety, Privacy, and Compliance

- **Public sources only:** Axis MF, SEBI, AMFI.
- **Controlled scraping:** Only configured URLs; no link crawling.
- **No PII:** Do not request/accept/process/store PAN, Aadhaar, bank account numbers, OTPs, email addresses, or phone numbers.
- **No advice:** No buy/sell/switch/selection/recommendation guidance.
- **No performance claims:** No return calculation/comparison/prediction.
- **No hallucination:** Abstain when unsupported or low confidence.
- **Data minimization:** No default chat-history persistence.
- **Secret management:** `.env` for keys; never hardcode/commit secrets.

## 17. Logging & Observability (Prototype)

- **Loading report:** per-source fetch/extraction status.
- **Chunking report:** chunk counts, strategy, and basic stats.
- **Ingestion report:** vector count, collection, model, duplicates skipped.
- **Retrieval logs:** query, retrieved chunk IDs, scores, source metadata, threshold decision.
- **Answer logs:** query, response type, final answer, source ID/URL, supporting chunk IDs, timestamp/model metadata.
- **Evaluation artifacts:** test set and scored results.

Logs must not contain PII.

## 18. Success Metrics & Acceptance Criteria

### 18.1 Success Metrics (Prototype)

- 100% of factual answers include exactly one clickable source link.
- 100% of factual answers include `Last updated from sources: YYYY-MM-DD`.
- 100% of factual answers are <= 3 sentences.
- 100% of advice/portfolio/return-prediction test queries are refused safely.
- 100% of unsupported/low-confidence test queries return explicit abstention (no guessing).
- 0 instances of PII requested/stored in tests.
- 0 instances of Direct/Regular plan mixing in evaluated responses.
- All 7 RAG phases produce inspectable artifacts.

### 18.2 Acceptance Criteria (Definition of Done)

The project is complete when:
- The same selected product, Groww, is used throughout the milestones.
- Four Axis Mutual Fund schemes are covered.
- The final knowledge base contains 15–25 approved official public URLs.
- All RAG stages are independently executable and inspectable.
- The embedding model is consistent across ingestion and retrieval.
- ChromaDB uses persistent storage.
- LLM provider and model are configurable.
- Every factual answer includes exactly one relevant source link.
- Investment recommendations and return comparisons are refused.
- Unsupported questions are handled through abstention.
- No prohibited PII is collected or stored.
- All required deliverables are prepared.

## 19. Deliverables

1. **Working prototype** — Hosted application link or runnable local prototype.
2. **Demo video** — Max 3 minutes (if hosting is not possible).
3. **Source list** — CSV/Markdown file containing the 15–25 official URLs actually used.
4. **README** — Setup instructions, project scope, AMC and schemes, architecture, and known limitations.
5. **Sample Q&A** — 5–10 sample questions with generated answers and source links.
6. **Disclaimer snippet** — Exact facts-only disclaimer displayed in the UI.
7. **RAG pipeline evidence** — Stored outputs for loading, chunking, embedding, vector storage, retrieval, and response generation.
8. **Evaluation report** — Test questions, expected behaviour, and actual evaluation results.

## 20. Risks & Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Source pages/PDF structure changes or blocked fetch | Missing/stale data | Use approved URL list, record load failures, keep raw snapshots and loading report |
| Mixed Direct/Regular plan content in source docs | Incorrect answers | Metadata tagging by scheme/plan; retrieval filters; prompt instructions; evaluation checks |
| Low retrieval relevance | Wrong or abstained answers | Section-aware chunking, metadata, top-k/threshold tuning, retrieval logs |
| LLM hallucination or verbose output | Trust/safety failure | Context-only prompting, low temperature, max tokens, post-validation (citation/length/refusal rules) |
| Model identifier mismatch on Groq | Integration delay | Verify exact Groq model ID before implementation; keep model configurable |
| API key leakage | Security issue | `.env` only, `.gitignore`, no secrets in code/logs |
| Duplicate ingestion records | Retrieval noise | Stable chunk IDs and idempotent upsert |
| PII entered by user | Privacy/compliance risk | Detect/refuse PII handling, do not store, show safe response |

## 21. Assumptions & Dependencies

### Assumptions
- Official Axis MF/SEBI/AMFI pages contain sufficient factual information for the selected schemes and query types.
- The 15–25 approved URLs can be curated to cover all required question categories.
- A Groq-supported model identifier for the intended Qwen model is available (to be verified).
- Prototype usage is low-volume and single-user/local evaluation is acceptable.

### Dependencies
- Access to official Axis MF/SEBI/AMFI public URLs.
- Python/FastAPI backend environment and Node.js/Next.js frontend environment.
- Sentence Transformers model download availability.
- ChromaDB local persistent storage.
- LLM provider API key(s) for generation.

## 22. Milestones (Suggested)

| Milestone | Scope | Exit Criteria |
|---|---|---|
| **M1 — Source & Config Setup** | Finalize 15–25 URLs, config, source registry | `sources.csv` + `config/sources.yaml` complete |
| **M2 — Ingestion Pipeline** | Loading, chunking, embedding, ChromaDB ingestion | Stage artifacts generated and inspectable |
| **M3 — Retrieval & Generation** | Query classification, retrieval, grounded LLM responses, refusals/abstention | `/chat` returns compliant responses with logs |
| **M4 — UI & Integration** | Next.js chat UI connected to backend | UI shows answer, citation, last-updated, disclaimer |
| **M5 — Evaluation & Packaging** | Test set, evaluation report, README, sample Q&A, demo | All deliverables ready; DoD met |

## 23. Open Questions (to confirm during implementation)

1. **Exact Groq model ID:** Confirm the exact supported identifier for the intended Qwen model (`qwen/qwen3.8-27b` as stated in brief) before implementation.
2. **"Last updated from sources" definition:** Use latest source retrieval date from the corpus/registry (recommended) and apply consistently.
3. **Citation selection rule:** When multiple chunks support an answer, select the single most directly relevant official source (define tie-breaker).
4. **Statement-download scope:** Confirm which official Axis/AMFI/SEBI pages will be used for capital-gains/account statement guidance to ensure the answer remains factual and source-backed.
5. **Hosting target:** If hosted, confirm platform; otherwise provide local run instructions + 3-minute demo video.

---

## Appendix A — Required Disclaimer (UI)

```text
Facts-only. No investment advice.
```

## Appendix B — Response Compliance Checklist (per factual answer)

- [ ] Answers the exact factual question asked
- [ ] Uses only retrieved official-source content
- [ ] Refers to the correct scheme and Direct plan
- [ ] Max 3 sentences
- [ ] Includes exactly 1 clear clickable source link
- [ ] Includes `Last updated from sources: YYYY-MM-DD`
- [ ] No advice, no return prediction, no performance comparison
- [ ] No PII requested or stored
- [ ] Abstains when unsupported/low confidence
