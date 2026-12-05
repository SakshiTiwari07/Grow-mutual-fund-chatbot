# Deploy on Vercel

This repo has **two parts**: a Python FastAPI API (repo root) and a Next.js UI (`frontend/`). Deploy them as **two Vercel projects** (recommended).

## 1. Backend (FastAPI API)

1. Vercel → **Add New Project** → import `Grow-mutual-fund-chatbot`.
2. **Root Directory:** leave as **`.`** (repository root).
3. **Framework Preset:** FastAPI (or Python).
4. **Environment variables** (Settings → Environment Variables):
   - `GROQ_API_KEY` (or your LLM provider key)
   - `LLM_PROVIDER`, `LLM_MODEL` (optional)
   - `CORS_ORIGINS` = your frontend URL, e.g. `https://your-ui.vercel.app`
5. Redeploy.

Entrypoints (already in repo):

- `main.py` → exports `app`
- `pyproject.toml` → `[tool.vercel] entrypoint = "main:app"`

After deploy, test: `https://<api-project>.vercel.app/health`

### Backend size warning

This API loads **sentence-transformers**, **ChromaDB**, and **PyTorch**. The bundle can be **large** (hundreds of MB). Vercel may hit build/size/time limits. If builds fail after the entrypoint fix, host the API on [Render](https://render.com), [Railway](https://railway.app), or [Fly.io](https://fly.io) and point the frontend at that URL instead.

## 2. Frontend (Next.js)

1. **Add another Vercel project** from the **same** GitHub repo.
2. **Root Directory:** `frontend`
3. **Environment variables:**
   - `NEXT_PUBLIC_API_BASE_URL` = `https://<api-project>.vercel.app` (no trailing slash)
4. Deploy → open the UI URL and ask a sample question.

## Fixing `FASTAPI_ENTRYPOINT_NOT_FOUND`

Vercel could not find `app` in default files (`main.py`, `app.py`, etc.). The repo now includes root `main.py` and `pyproject.toml` so the app at `src/axismf_assistant/api.py` is exposed as `main:app`.

Push the latest `main` branch and trigger **Redeploy** on Vercel.