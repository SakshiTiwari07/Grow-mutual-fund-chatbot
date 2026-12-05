# Deploy Axis MF Assistant on Vercel (free Hobby plan)

Everything runs on Vercel as **two projects from the same GitHub repo**:

| Vercel project | Root Directory | What it serves |
|---|---|---|
| **API** (e.g. `axis-mf-api`) | `./` (repo root) | FastAPI from `main.py` (Python serverless function) |
| **UI** (existing `frontend`) | `frontend` | Next.js chat UI; proxies `/api-backend/*` to the API |

After setup, **every push to `main` redeploys both automatically.**

## Why the API fits on Vercel

PyTorch + ChromaDB (~1.6 GB) exceed Vercel's function size limit, so the hosted API
uses a slim runtime (`requirements.txt`: FastAPI, numpy, tokenizers, …):

- **Query embedding:** the same `all-MiniLM-L6-v2` weights, exported to
  `data/index/query_model/` and run in numpy (cosine ≥ 0.99999 vs sentence-transformers).
- **Search:** exact cosine search over `data/index/` — an export of the ChromaDB
  collection, rewritten by every ingestion run (`scripts/export_index.py`).
- **Logs:** written to `/tmp` (Vercel's only writable path), hashed queries only.

ChromaDB stays the source of truth locally; `scripts/verify_project.py` fails if the export is stale.

---

## Step 1 — Create the API project

1. <https://vercel.com/new> → **Import** `SakshiTiwari07/Grow-mutual-fund-chatbot`.
2. **Project Name:** `axis-mf-api` (any name; it becomes `https://axis-mf-api.vercel.app` or similar).
3. **Framework Preset:** **FastAPI** (if not listed, choose **Other**).
4. **Root Directory:** leave as `./`.
5. **Environment Variables:**

   | Name | Value |
   |---|---|
   | `GROQ_API_KEY` | your Groq key (from `.env`) |
   | `LLM_PROVIDER` | `groq` |
   | `GROQ_MODEL` | `qwen/qwen3.8-27b` |

6. **Deploy.** When it finishes, open `https://<api-domain>/health` — expect
   `"status":"ok"`, `"vectors":678`, `"llm_configured":true`.
7. **Settings → Deployment Protection → Vercel Authentication → Disabled** (Save).
   The UI calls the API from Vercel's servers; with protection on, those calls get a login page.

## Step 2 — Point the UI project at the API

1. Open the **frontend** project → **Settings → General**:
   **Root Directory = `frontend`**, **Framework Preset = Next.js**.
   (Required: the repo-root `vercel.json` now configures the API, not the UI.)
2. **Settings → Environment Variables:** `NEXT_PUBLIC_API_BASE_URL` = `https://<api-domain>`
   (no trailing `/`), for **Production** and **Preview**.
3. **Deployments → ⋯ → Redeploy** on the latest deployment (the URL is baked in at build time).
4. **Settings → Deployment Protection → Vercel Authentication → Disabled** (Save).

## Step 3 — Verify

1. Private/incognito window → `https://frontend-sakshi-55d2.vercel.app` (or your domain under **Domains**).
2. Ask: *What is the lock-in period for Axis ELSS Tax Saver Fund?* → answer, one source link, last-updated date, disclaimer.
3. Ask: *Should I buy Axis Large Cap Fund?* → polite refusal.

The first question after a quiet period takes ~2–5 s (cold start: loading the model weights); later ones ~0.3–1 s.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| UI says "Failed to fetch" / calls `127.0.0.1:8000` | `NEXT_PUBLIC_API_BASE_URL` missing at build → set it, then **Redeploy** the UI |
| UI gets 401 / HTML login page from API | Disable **Deployment Protection** on the **API** project |
| `/health` shows `"llm_configured": false` | Add `GROQ_API_KEY` to the API project, then Redeploy |
| API build: "function size exceeds limit" | Ensure `.vercelignore` and the slim `requirements.txt` are on `main`; don't add torch/chromadb to `requirements.txt` |
| UI project builds the API / Python errors | UI project **Root Directory** must be `frontend` |
| Answers outdated after re-ingestion | Run `scripts/ingest.py` (rewrites `data/index/`), commit `data/index/` and push |

## Local development (unchanged)

```bash
.venv/bin/pip install -r requirements-full.txt
.venv/bin/uvicorn axismf_assistant.api:app --app-dir src --port 8000   # uses ChromaDB
cd frontend && npm run dev
```

Rehearse the serverless path locally: `VECTOR_BACKEND=export .venv/bin/python scripts/evaluate.py`.
