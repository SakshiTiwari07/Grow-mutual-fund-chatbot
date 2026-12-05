# Deploy `growwchatbot` on Vercel (+ API on Render)

**Production UI:** Vercel project [**frontend**](https://vercel.com/sakshi-55d2/frontend) → [Domains](https://vercel.com/sakshi-55d2/frontend/settings/domains). Copy the **Production** URL (commonly `https://frontend-sakshi-55d2.vercel.app`).

The older **growwchatbot** project may still show an unrelated HDFC app; use **frontend** for Axis MF Assistant.

## Build log shows commit `7bb4141`?

That is an **old** commit (before `main.py` / Vercel config). GitHub `main` should be **`63236b3` or newer**.

1. Vercel → **Deployments** → do **not** “Redeploy” an old failed deployment.
2. Open **Settings → Git** → confirm repo `Grow-mutual-fund-chatbot` and branch **`main`**.
3. Push any new commit to `main`, or use **Deployments → Create Deployment** → branch **`main`** → latest commit.
4. In the new build log, confirm: `Commit: 63236b3` (or later).

Also set **Settings → General → Framework Preset** to **Next.js** (not FastAPI), and **Root Directory** to **`frontend`**.

---

## Why the build fails on Vercel (repo root)

This repository’s **API is not a good fit for Vercel serverless**:

- `sentence-transformers`, **PyTorch**, and **ChromaDB** make a **very large** install (often **>500MB**).
- Builds time out or fail after `pip install -r requirements.txt`.
- The earlier `FASTAPI_ENTRYPOINT_NOT_FOUND` error is fixed by `main.py`, but the **next** failure is usually dependency size.

**Use Vercel for the Next.js UI only.** Host the FastAPI backend on **Render** (or Railway).

---

## Step 1 — Fix Vercel project `growwchatbot` (UI)

1. Open [Vercel → growwchatbot](https://vercel.com/sakshi-55d2/growwchatbot) → **Settings** → **Git**.
2. **Connected Git Repository** must be:
   - `SakshiTiwari07/Grow-mutual-fund-chatbot`
   - Branch: **`main`**
3. **Settings** → **General** → **Root Directory**:
   - Click **Edit** → set to **`frontend`** → Save  
   - *(If you prefer repo root, leave Root Directory empty and use the root `vercel.json`, which runs `cd frontend && npm run build`.)*
4. **Settings** → **Environment Variables** (Production + Preview):
   - `NEXT_PUBLIC_API_BASE_URL` = `https://grow-axis-mf-api.onrender.com`  
     *(Use your real Render URL after Step 2; no trailing slash.)*
5. **Deployments** → open the latest deployment → **Redeploy** → check **Clear build cache**.

After a successful deploy, the site title should be **Axis MF Assistant** (not “HDFC scheme facts”).

---

## Step 2 — Deploy API on Render

1. [render.com](https://render.com) → **New** → **Blueprint** → connect the same GitHub repo.
2. Render reads [`render.yaml`](../render.yaml) at the repo root.
3. In the Render dashboard, set **`GROQ_API_KEY`** on the web service.
4. Update **`CORS_ORIGINS`** on Render to your frontend production domain from [Domains](https://vercel.com/sakshi-55d2/frontend/settings/domains).
5. Wait until **https://&lt;your-service&gt;.onrender.com/health** returns JSON with `"status":"ok"`.

Copy that base URL into Vercel as `NEXT_PUBLIC_API_BASE_URL`, then **redeploy** the frontend.

---

## “Failed to fetch” / `http://127.0.0.1:8000`

The live UI **cannot** call your laptop. That message means **`NEXT_PUBLIC_API_BASE_URL` was missing when Vercel built the site**, so the app fell back to localhost.

**Fix:**

1. Deploy the API on **Render** (Blueprint + `render.yaml`). Copy the service URL, e.g. `https://grow-axis-mf-api.onrender.com`.
2. Vercel → **frontend** → **Settings → Environment Variables**  
   - Name: `NEXT_PUBLIC_API_BASE_URL`  
   - Value: `https://grow-axis-mf-api.onrender.com` (your real URL, **no** trailing slash)  
   - Enable for **Production** and **Preview**.
3. **Deployments** → **Redeploy** (required — Next.js bakes this in at build time).
4. Test: `https://<render-url>/health` in the browser, then ask a question on the Vercel site.

The frontend proxies API calls through `/api-backend` on the same domain when this variable is set, so CORS is simpler.

---

## Step 3 — Verify

| Check | URL |
|--------|-----|
| API health | `https://<render-host>/health` |
| UI | Production URL from [frontend → Domains](https://vercel.com/sakshi-55d2/frontend/settings/domains) |
| Chat works | Ask a suggested Axis question in the UI |

---

## Optional: FastAPI on Vercel (not recommended)

Only if you insist on Vercel for Python:

- Root Directory: **`.`** (repo root)
- Keep `main.py` + `pyproject.toml` (`entrypoint = "main:app"`)
- Expect build/size limits; **Starter/Pro** may still fail on PyTorch

For coursework/demo, **Render + Vercel** is the reliable split.

---

## Environment variables cheat sheet

| Where | Variable | Example |
|--------|-----------|---------|
| Render | `GROQ_API_KEY` | from Groq dashboard |
| Render | `CORS_ORIGINS` | Your frontend production URL (Domains tab) |
| Vercel | `NEXT_PUBLIC_API_BASE_URL` | `https://grow-axis-mf-api.onrender.com` |