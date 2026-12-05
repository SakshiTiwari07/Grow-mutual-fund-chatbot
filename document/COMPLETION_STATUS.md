# Axis MF Assistant — Completion Status

Last verified by `scripts/verify_project.py` after setup + ingestion + evaluation.

## Implementation phases (from `implementation.md`)

| Phase | Goal | Status | Evidence |
|------:|------|--------|----------|
| 1 | Project setup, config, venv | Done | `config/`, `requirements.txt`, `.env.example` |
| 2 | Load approved sources | Done | `data/processed/loaded_pages.json`, `loading_report.json` |
| 3 | Chunking | Done | `data/chunks/chunks.json` (678 chunks) |
| 4 | Embeddings | Done | `data/embeddings/embeddings.npy` |
| 5 | ChromaDB ingest | Done | `chroma_db/`, `data/ingestion_report.json` |
| 6 | Retrieval + generation + logs | Done | `src/axismf_assistant/retriever.py`, `generator.py`, `data/retrieval_logs/` |
| 7 | Next.js chat UI | Done | `frontend/` → `npm run dev` |
| 8 | Guardrails + 15 test cases | Done | `scripts/evaluate.py`, `evaluation/evaluation_report.md` |

## PRD deliverables

| # | Deliverable | Location |
|---|-------------|----------|
| 1 | Runnable prototype | README §5 — API + UI |
| 2 | Demo video (if not hosted) | **You record** — see `docs/demo_script.md` (max 3 min) |
| 3 | Source list (15–25 URLs) | `sources.csv` + `config/sources.yaml` (21 sources) |
| 4 | README | `README.md` |
| 5 | Sample Q&A (5–10) | `evaluation/sample_qa.md` |
| 6 | Disclaimer snippet | `docs/disclaimer_snippet.txt` + UI |
| 7 | RAG pipeline evidence | `docs/pipeline_evidence.json`, `data/*` artifacts |
| 8 | Evaluation report | `evaluation/evaluation_report.md`, `evaluation_results.json`, `retrieval_trace.json` |

## Commands to re-verify everything

```bash
# 1. Knowledge base (offline = reuse data/raw snapshots)
.venv/bin/python scripts/ingest.py --offline

# 2. Retrieval-only test
.venv/bin/python scripts/test_retrieval.py "What is the expense ratio of Axis Large Cap Fund Direct Plan?"

# 3. Full 15-question evaluation + reports
.venv/bin/python scripts/evaluate.py

# 4. One-shot verifier (artifacts + evaluation)
.venv/bin/python scripts/verify_project.py

# 5. Backend + UI
.venv/bin/uvicorn axismf_assistant.api:app --app-dir src --host 127.0.0.1 --port 8000
cd frontend && npm run dev
```

## Optional (not blocking prototype)

- LLM generation is live: Groq `qwen/qwen3.8-27b` (model ID verified 2026-12-05), configured via `LLM_PROVIDER`, `GROQ_MODEL`, `GROQ_API_KEY` in `.env` (template: `.env.example`). Evaluation: 15/15 pass, all factual answers in `llm` mode.
- On Render, set `GROQ_API_KEY` (secret); `LLM_PROVIDER` and `GROQ_MODEL` are set in `render.yaml`.
- Host backend/UI on a cloud provider and submit the public URL instead of a demo video.
- **Suggested hosting:** UI → Vercel project [**frontend**](https://vercel.com/sakshi-55d2/frontend) (production domain on [Domains](https://vercel.com/sakshi-55d2/frontend/settings/domains), often `https://frontend-sakshi-55d2.vercel.app`); API → Render (`render.yaml`). See [`docs/DEPLOY_VERCEL.md`](../docs/DEPLOY_VERCEL.md).