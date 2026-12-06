"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";

const REMOTE_API = process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "");
/** Same-origin proxy on Vercel when `NEXT_PUBLIC_API_BASE_URL` is set at build time. */
const API_BASE = REMOTE_API ? "/api-backend" : "http://127.0.0.1:8000";

function productionApiMisconfigured(): boolean {
  if (REMOTE_API || typeof window === "undefined") {
    return false;
  }
  const host = window.location.hostname;
  return host !== "localhost" && host !== "127.0.0.1";
}

const DISCLAIMER = "Facts-only. No investment advice.";

const SUGGESTED_QUESTIONS = [
  "What is the expense ratio of Axis Large Cap Fund Direct Plan?",
  "What is the lock-in period for Axis ELSS Tax Saver Fund?",
  "What is the minimum SIP amount for Axis Flexi Cap Fund?",
  "What is the riskometer and benchmark of Axis Mid Cap Fund?",
  "How can I download my capital-gains statement?",
];

const SCHEMES = [
  "Axis Large Cap Fund",
  "Axis Flexi Cap Fund",
  "Axis ELSS Tax Saver Fund",
  "Axis Mid Cap Fund",
];

type ResponseType = "factual" | "greeting" | "refusal" | "abstention" | "error";

type Citation = {
  source_id: string;
  title: string;
  url: string;
  publisher: string;
  as_of: string;
  last_verified: string;
};

type AssistantResponse = {
  answer: string;
  response_type: ResponseType;
  source_url: string | null;
  source_title: string | null;
  citation: Citation | null;
  last_updated_from_sources: string | null;
  disclaimer: string;
  supporting_chunk_ids: string[];
  meta: {
    request_id: string;
    generation_mode: string;
    provider: string | null;
    model: string | null;
    retrieved_count: number;
    top_score: number | null;
    query_hash: string;
    scheme: string | null;
    topic: string | null;
  };
};

type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  text: string;
  response?: AssistantResponse;
  isError?: boolean;
};

const BADGES: Record<ResponseType, { label: string; className: string }> = {
  factual: {
    label: "Factual",
    className: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  },
  greeting: {
    label: "Welcome",
    className: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  },
  refusal: {
    label: "Not answered",
    className: "bg-amber-50 text-amber-700 ring-amber-200",
  },
  abstention: {
    label: "Not in knowledge base",
    className: "bg-slate-100 text-slate-600 ring-slate-200",
  },
  error: {
    label: "Error",
    className: "bg-rose-50 text-rose-700 ring-rose-200",
  },
};

function createId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function ShieldIcon({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      className={className}
      aria-hidden="true"
    >
      <path d="M12 3 5 6v5c0 4.4 2.9 8.3 7 10 4.1-1.7 7-5.6 7-10V6l-7-3Z" />
      <path d="m9 12 2 2 4-4" />
    </svg>
  );
}

function ExternalLinkIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      className="h-3.5 w-3.5 shrink-0"
      aria-hidden="true"
    >
      <path d="M14 4h6v6" />
      <path d="m20 4-8.5 8.5" />
      <path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" />
    </svg>
  );
}

function SendIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      className="h-4 w-4"
      aria-hidden="true"
    >
      <path d="m4 12 16-8-6 16-3-6-7-2Z" />
    </svg>
  );
}

function ArrowIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      className="h-4 w-4 shrink-0 transition-transform group-hover:translate-x-0.5"
      aria-hidden="true"
    >
      <path d="M5 12h14" />
      <path d="m13 6 6 6-6 6" />
    </svg>
  );
}

function LockIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      className="h-4 w-4"
      aria-hidden="true"
    >
      <rect x="5" y="10" width="14" height="10" rx="2" />
      <path d="M8 10V7a4 4 0 0 1 8 0v3" />
    </svg>
  );
}

function TypingDots() {
  return (
    <span className="flex items-center gap-1" aria-hidden="true">
      {[0, 1, 2].map((index) => (
        <span
          key={index}
          className="dot-bounce h-1.5 w-1.5 rounded-full bg-emerald-600"
          style={{ animationDelay: `${index * 140}ms` }}
        />
      ))}
    </span>
  );
}

function AnswerCard({ response }: { response: AssistantResponse }) {
  const badge = BADGES[response.response_type] ?? BADGES.error;
  return (
    <div className="animate-rise-in w-full max-w-[92%] rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:max-w-[86%]">
      <div className="flex items-center justify-between gap-3">
        <span
          className={`inline-flex items-center rounded-full px-2.5 py-1 text-[11px] font-semibold ring-1 ring-inset ${badge.className}`}
        >
          {badge.label}
        </span>
        <span className="text-[10px] font-medium uppercase tracking-[0.14em] text-slate-400">
          Axis MF Assistant
        </span>
      </div>

      <p className="mt-2.5 text-[14px] leading-6 text-slate-800">
        {response.answer}
      </p>

      {response.source_url && (
        <a
          href={response.source_url}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-3 inline-flex max-w-full items-start gap-1.5 rounded-lg bg-emerald-50 px-2.5 py-1.5 text-xs font-medium text-emerald-800 ring-1 ring-inset ring-emerald-200 transition hover:bg-emerald-100"
        >
          <ExternalLinkIcon />
          <span className="truncate">
            {response.source_title ?? "Official source"}
          </span>
        </a>
      )}

      {response.last_updated_from_sources && response.response_type !== "greeting" && (
        <p className="mt-3 text-[11px] text-slate-500">
          Last updated from sources:{" "}
          <span className="font-medium text-slate-700">
            {response.last_updated_from_sources}
          </span>
        </p>
      )}
    </div>
  );
}

function UserBubble({ text }: { text: string }) {
  return (
    <div className="animate-rise-in ml-auto max-w-[92%] rounded-2xl rounded-br-md bg-emerald-900 px-4 py-3 text-[14px] leading-6 text-white shadow-sm sm:max-w-[80%]">
      {text}
    </div>
  );
}

function ErrorBubble({ text }: { text: string }) {
  return (
    <div className="animate-rise-in w-full max-w-[92%] rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm leading-6 text-rose-800 sm:max-w-[86%]">
      {text}
    </div>
  );
}

export default function Home() {
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    scrollRef.current?.scrollTo({
      top: scrollRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [messages, loading]);

  async function ask(rawQuestion: string) {
    const question = rawQuestion.trim();
    if (!question || loading) {
      return;
    }

    setMessages((current) => [
      ...current,
      { id: createId(), role: "user", text: question },
    ]);
    setInput("");
    setLoading(true);

    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 70000);

    try {
      const response = await fetch(`${API_BASE}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
        signal: controller.signal,
      });

      if (!response.ok) {
        let detail = "The assistant could not complete that request.";
        try {
          const payload = await response.json();
          if (typeof payload?.detail === "string") {
            detail = payload.detail;
          }
        } catch {
          // Keep the friendly default when the error body is not JSON.
        }
        throw new Error(detail);
      }

      const payload = (await response.json()) as AssistantResponse;
      setMessages((current) => [
        ...current,
        { id: createId(), role: "assistant", text: payload.answer, response: payload },
      ]);
    } catch (error) {
      let message: string;
      if (productionApiMisconfigured()) {
        message =
          "This site is not connected to a backend yet. In Vercel (frontend project), add Environment Variable " +
          "NEXT_PUBLIC_API_BASE_URL = your public API URL (e.g. https://your-app.onrender.com), then Redeploy. " +
          "Deploy the API from render.yaml on Render if you have not already.";
      } else if (error instanceof DOMException && error.name === "AbortError") {
        message = "The request timed out. Please try again.";
      } else if (error instanceof Error && error.message) {
        message = error.message;
      } else {
        message = `Could not reach the assistant API at ${API_BASE}. Make sure the FastAPI server is running.`;
      }
      setMessages((current) => [
        ...current,
        {
          id: createId(),
          role: "assistant",
          text:
            productionApiMisconfigured() || message.startsWith("Could not reach")
              ? message
              : `${message} If this persists, check that the backend is running at ${API_BASE}.`,
          isError: true,
        },
      ]);
    } finally {
      clearTimeout(timeout);
      setLoading(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void ask(input);
  }

  return (
    <div className="flex h-dvh flex-col bg-[radial-gradient(circle_at_top_left,_#dcfce7_0,_#f4f7f5_38%,_#f4f7f5_100%)]">
      <div className="mx-auto flex h-full w-full max-w-7xl flex-col px-3 pb-3 pt-3 sm:px-5 sm:pb-4 sm:pt-4 lg:px-8">
        <header className="flex shrink-0 items-center justify-between gap-3 rounded-2xl border border-emerald-100 bg-white/85 px-3.5 py-3 shadow-sm backdrop-blur sm:px-5">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-600 to-teal-700 text-base font-bold text-white shadow-sm">
              A
            </div>
            <div className="min-w-0">
              <h1 className="truncate text-base font-semibold tracking-tight text-slate-900 sm:text-lg">
                Axis MF Assistant
              </h1>
              <p className="truncate text-[11px] text-slate-500 sm:text-xs">
                Groww context · Facts-only mutual fund FAQ
              </p>
            </div>
          </div>
          <div className="hidden shrink-0 items-center gap-2 sm:flex">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-1 text-[11px] font-medium text-emerald-700 ring-1 ring-inset ring-emerald-200">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              Official sources only
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-medium text-slate-600 ring-1 ring-inset ring-slate-200">
              <LockIcon />
              No chat history
            </span>
          </div>
        </header>

        <main className="grid min-h-0 flex-1 gap-4 py-3 sm:py-4 lg:grid-cols-[minmax(0,1fr)_19rem]">
          <section className="flex min-h-0 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white/90 shadow-sm">
            <div className="flex shrink-0 items-center justify-between gap-2 border-b border-slate-100 px-4 py-2.5 sm:px-5">
              <div className="flex items-center gap-2 text-xs text-slate-500">
                <span className="h-2 w-2 rounded-full bg-emerald-500" />
                Ready to answer
              </div>
              <span className="text-[11px] font-medium text-slate-400">
                4 schemes · Direct Plan – Growth
              </span>
            </div>

            <div
              ref={scrollRef}
              role="log"
              aria-live="polite"
              aria-label="Conversation"
              className="min-h-0 flex-1 space-y-4 overflow-y-auto px-3.5 py-4 sm:px-5"
            >
              <div className="rounded-2xl border border-emerald-100 bg-gradient-to-br from-emerald-50 via-white to-white p-4 sm:p-5">
                <div className="flex items-start gap-3">
                  <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-emerald-100 text-emerald-700">
                    <ShieldIcon className="h-5 w-5" />
                  </div>
                  <div>
                    <h2 className="text-sm font-semibold text-slate-900 sm:text-base">
                      Welcome to Axis MF Assistant
                    </h2>
                    <p className="mt-1 max-w-2xl text-[13px] leading-6 text-slate-600">
                      Ask factual questions about Axis Large Cap, Axis Flexi Cap,
                      Axis ELSS Tax Saver and Axis Mid Cap Fund — Direct Plan –
                      Growth only. I answer from official Axis Mutual Fund, SEBI
                      and AMFI sources. I don’t give investment advice.
                    </p>
                  </div>
                </div>

                <div className="mt-4">
                  <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400">
                    Try a question
                  </p>
                  <div className="mt-2 grid gap-2 sm:grid-cols-2">
                    {SUGGESTED_QUESTIONS.map((question) => (
                      <button
                        key={question}
                        type="button"
                        onClick={() => void ask(question)}
                        disabled={loading}
                        className="group flex h-full items-start justify-between gap-2 rounded-xl sm:last:col-span-2 border border-slate-200 bg-white px-3 py-2.5 text-left text-[12px] leading-5 text-slate-700 shadow-sm transition hover:border-emerald-300 hover:bg-emerald-50/60 disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        <span>{question}</span>
                        <span className="mt-0.5 text-emerald-600">
                          <ArrowIcon />
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              {messages.map((message) =>
                message.role === "user" ? (
                  <UserBubble key={message.id} text={message.text} />
                ) : message.response ? (
                  <AnswerCard key={message.id} response={message.response} />
                ) : (
                  <ErrorBubble key={message.id} text={message.text} />
                ),
              )}

              {loading && (
                <div className="flex w-fit items-center gap-2.5 rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
                  <TypingDots />
                  <span className="text-xs text-slate-500">
                    Checking official sources…
                  </span>
                </div>
              )}
            </div>

            <div className="shrink-0 border-t border-slate-100 bg-white/95 px-3.5 py-3 sm:px-5">
              <form onSubmit={handleSubmit} className="flex items-end gap-2">
                <div className="relative min-w-0 flex-1">
                  <label htmlFor="question" className="sr-only">
                    Ask a factual question
                  </label>
                  <input
                    id="question"
                    name="question"
                    type="text"
                    autoComplete="off"
                    spellCheck={false}
                    maxLength={500}
                    value={input}
                    onChange={(event) => setInput(event.target.value)}
                    placeholder="Ask about expense ratio, exit load, SIP or lock-in…"
                    disabled={loading}
                    className="h-11 w-full rounded-xl border border-slate-300 bg-white px-3.5 pr-14 text-sm text-slate-900 placeholder:text-slate-400 focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/20 disabled:bg-slate-50"
                  />
                  {input.length > 430 && (
                    <span className="absolute right-3 top-1/2 -translate-y-1/2 text-[10px] tabular-nums text-slate-400">
                      {input.length}/500
                    </span>
                  )}
                </div>
                <button
                  type="submit"
                  disabled={!input.trim() || loading}
                  className="inline-flex h-11 shrink-0 items-center gap-2 rounded-xl bg-emerald-700 px-4 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-800 focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:ring-offset-2 disabled:cursor-not-allowed disabled:bg-slate-300"
                >
                  <SendIcon />
                  <span className="hidden sm:inline">Send</span>
                </button>
              </form>
              <p className="mt-2 text-[10.5px] leading-4 text-slate-400">
                Enter to send · Please don’t share PAN, Aadhaar, bank, OTP, email
                or phone details. Questions are not stored.
              </p>
            </div>
          </section>

          <aside className="hidden min-h-0 flex-col gap-3 overflow-y-auto lg:flex">
            <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
              <h2 className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">
                Covered schemes
              </h2>
              <ul className="mt-3 space-y-2.5">
                {SCHEMES.map((scheme) => (
                  <li
                    key={scheme}
                    className="flex items-start gap-2 text-[13px] leading-5 text-slate-700"
                  >
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-500" />
                    {scheme}
                  </li>
                ))}
              </ul>
              <p className="mt-3 rounded-lg bg-slate-50 px-2.5 py-2 text-[11px] leading-4 text-slate-500">
                Direct Plan – Growth only. Regular Plan and IDCW options are out
                of scope.
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
              <h2 className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">
                What you can ask
              </h2>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {[
                  "Expense ratio",
                  "Exit load",
                  "Minimum SIP",
                  "ELSS lock-in",
                  "Riskometer",
                  "Benchmark",
                  "Account statement",
                  "Capital gains",
                ].map((topic) => (
                  <span
                    key={topic}
                    className="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-medium text-slate-600"
                  >
                    {topic}
                  </span>
                ))}
              </div>
              <p className="mt-3 text-[11px] leading-5 text-slate-500">
                Every factual answer includes one official source link and the
                date the information was last updated from sources.
              </p>
            </div>

            <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4">
              <div className="flex items-center gap-2 text-emerald-800">
                <ShieldIcon />
                <h2 className="text-xs font-semibold uppercase tracking-[0.12em]">
                  Important
                </h2>
              </div>
              <p className="mt-2 text-sm font-semibold text-emerald-950">
                {DISCLAIMER}
              </p>
              <p className="mt-1.5 text-[11px] leading-5 text-emerald-800/80">
                This assistant shares factual scheme information only. It does
                not recommend, compare or predict returns.
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex items-center gap-2 text-slate-600">
                <LockIcon />
                <h2 className="text-xs font-semibold uppercase tracking-[0.12em]">
                  Privacy
                </h2>
              </div>
              <p className="mt-2 text-[11px] leading-5 text-slate-500">
                Chat history is not saved. Request logs store only a hashed query
                and retrieval metadata — never raw questions, answers or personal
                data.
              </p>
            </div>
          </aside>
        </main>

        <footer className="flex shrink-0 flex-col items-center justify-between gap-1 rounded-2xl border border-slate-200 bg-white/80 px-4 py-2.5 text-center text-[11px] text-slate-500 backdrop-blur sm:flex-row sm:text-left">
          <p>
            <span className="font-semibold text-slate-700">{DISCLAIMER}</span>
            <span className="hidden sm:inline">
              {" "}
              · Information from official Axis Mutual Fund, SEBI and AMFI
              sources.
            </span>
          </p>
          <p className="text-[10.5px] text-slate-400">
            No chat history stored · Please verify current values on the official
            source.
          </p>
        </footer>
      </div>
    </div>
  );
}
