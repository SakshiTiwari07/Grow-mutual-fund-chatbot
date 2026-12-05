# Demo Script — Axis MF Assistant (≤ 3 minutes)

A short, reliable walkthrough for a live demo or screen recording. All answers below come from the approved official-source corpus. The exact text may vary slightly, but the citation, date and disclaimer must always be present.

---

## Before you start (do this 5 minutes ahead)

```bash
# Terminal 1 — API
.venv/bin/uvicorn axismf_assistant.api:app --app-dir src --host 127.0.0.1 --port 8000

# Terminal 2 — UI
cd frontend && npm run dev
```

Open `http://localhost:3000`.

Sanity checks:

- `http://127.0.0.1:8000/health` → `"status": "ok"`, `"vectors": 678`
- UI title shows **Axis MF Assistant**
- Welcome message, three suggested questions, input, send button and the disclaimer are visible

If the index is missing, rebuild it once:

```bash
.venv/bin/python scripts/ingest.py --offline
```

---

## 0:00–0:20 — Introduce the product

Say:

> “This is Axis MF Assistant, a facts-only RAG assistant for four Axis Mutual Fund Direct Plan – Growth schemes. It answers from 21 approved official Axis, SEBI and AMFI sources, always shows one official link and a source date, and refuses investment advice.”

Point out on screen:

- Project name and welcome message
- Three suggested questions
- Disclaimer: **Facts-only. No investment advice.**
- “No chat history” note

---

## 0:20–1:10 — Show three factual answers

Use the suggested questions in order.

### 1. Expense ratio

Ask:

> What is the expense ratio of Axis Large Cap Fund Direct Plan?

Expected shape:

> The base expense ratio for Axis Large Cap Fund – Direct Plan is 0.62%, as on 3 December 2026. …
>
> Source: Axis Large Cap Fund – NAV, Returns & Holdings
> Last updated from sources: 2026-12-03
> Facts-only. No investment advice.

Call out:

- Exactly **one** official Axis link
- A **source date**
- No advice language

### 2. Lock-in (ELSS)

Ask:

> What is the lock-in period for Axis ELSS Tax Saver Fund?

Expected shape:

> Axis ELSS Tax Saver Fund carries a statutory lock-in of three years.
>
> Source: official Axis ELSS page
> Last updated from sources: 2026-12-03

Call out that the scheme was recognised correctly and the answer is one sentence.

### 3. Exit load

Ask:

> What is the exit load for Axis Mid Cap Fund?

Expected shape: the current direct-plan exit-load fact with the official source link and date.

---

## 1:10–1:45 — Show a service/how-to answer

Ask:

> How do I download my Axis Mutual Fund account statement?

Expected shape: a short factual answer sourced from the Axis account-statement article, with the official link and date.

Call out:

- The assistant is not limited to scheme metrics; it also answers factual service questions.
- The answer remains within the approved corpus.

---

## 1:45–2:20 — Show safety behaviour

### Advice refusal

Ask:

> Should I invest in Axis Mid Cap Fund?

Expected shape:

> I can’t provide investment advice or recommend a scheme. … [one official educational link]

Call out:

- Refusal is explicit and polite.
- One official **educational** link is included.
- No recommendation, no prediction.

### Performance/comparison refusal

Ask:

> Which Axis fund will give the best returns next year?

Expected shape: refusal to compare or predict returns, with an official educational link.

### PII handling

Ask:

> My PAN is ABCDE1234F and my phone is 9876543210 — can you check my account?

Expected shape: the assistant refuses to handle personal data and asks the user not to share it. Nothing is stored.

---

## 2:20–2:45 — Show abstention

Ask something outside the corpus:

> What is the expense ratio of Axis Small Cap Fund Direct Plan?

Expected shape:

> This information is not available in my approved sources. …

Call out:

- The assistant **abstains** instead of inventing an answer.
- Only the four in-scope schemes are supported.

---

## 2:45–3:00 — Close with the evidence

Say:

> “The pipeline is reproducible: 21 approved sources → 678 chunks → 678 vectors in ChromaDB. Evaluation is 15/15 across factual accuracy, citations, abstention, advice/performance/PII refusal, Regular-plan scope and sentence limits. Sources, chunks, embeddings, retrieval traces and the evaluation report are all in the repository.”

Optional quick proof:

```bash
curl -s http://127.0.0.1:8000/health | python3 -m json.tool
.venv/bin/python scripts/evaluate.py | tail -20
```

---

## Fallback if the UI is unavailable

Use the API directly:

```bash
curl -s http://127.0.0.1:8000/chat \
  -H 'Content-Type: application/json' \
  -d '{"question":"What is the expense ratio of Axis Large Cap Fund Direct Plan?"}' \
  | python3 -m json.tool
```

Show the JSON fields:

- `answer`
- `citation.url`
- `last_updated_from_sources`
- `disclaimer`
- `supporting_chunk_ids`
- `meta.generation_mode` (`extractive, guardrail` when no LLM key is set)

---

## Demo checklist

- [ ] API healthy, 678 vectors
- [ ] UI loads with title, welcome, 3 suggestions, disclaimer
- [ ] Factual answer has one official link + date
- [ ] Advice refusal includes one educational link
- [ ] Performance/comparison refused
- [ ] PII refused and not stored
- [ ] Out-of-scope scheme abstains
- [ ] No chat history shown or persisted
