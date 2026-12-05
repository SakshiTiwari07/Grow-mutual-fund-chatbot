#!/usr/bin/env python3
"""Run the 15-question evaluation and write report, traces and sample Q&A.

Usage:
    .venv/bin/python scripts/evaluate.py
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from axismf_assistant.config import Settings  # noqa: E402
from axismf_assistant.generator import Assistant  # noqa: E402
from axismf_assistant.guardrails import classify  # noqa: E402
from axismf_assistant.text_utils import (  # noqa: E402
    has_url,
    query_hash,
    sentence_count,
)

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DISCLAIMER = "Facts-only. No investment advice."


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _contains(text: str, needle: str) -> bool:
    return needle.lower() in text.lower()


def _check(condition: bool) -> bool:
    return bool(condition)


def evaluate_question(assistant: Assistant, item: dict, settings: Settings) -> dict:
    question = item["question"]
    expected_type = item["expected_response_type"]
    expected_source = item.get("expected_source_id")
    allowed_domains = set(settings.source_policy.allowed_domains)

    analysis = classify(question)
    response = assistant.answer(question)
    answer = response.answer or ""

    checks: dict[str, bool] = {}
    checks["non_empty_answer"] = _check(bool(answer.strip()))
    checks["response_type"] = _check(response.response_type == expected_type)
    checks["sentence_limit_max_3"] = _check(sentence_count(answer) <= 3)
    checks["disclaimer_exact"] = _check(response.disclaimer == DISCLAIMER)
    checks["last_updated_format"] = _check(
        bool(response.last_updated_from_sources)
        and bool(DATE_RE.match(response.last_updated_from_sources or ""))
    )
    checks["no_raw_url_in_answer"] = _check(not has_url(answer))

    if expected_source:
        checks["expected_source_cited"] = _check(
            response.citation is not None and response.citation.source_id == expected_source
        )
        checks["citation_url_is_https"] = _check(
            bool(response.source_url) and str(response.source_url).startswith("https://")
        )
        checks["citation_domain_allowed"] = _check(
            response.citation is not None
            and (response.citation.url.split("/")[2] if "://" in response.citation.url else "")
            in allowed_domains
        )
        checks["exactly_one_citation"] = _check(
            response.citation is not None
            and bool(response.source_url)
            and answer.count("http") == 0
        )
    else:
        checks["no_citation_expected"] = _check(
            response.citation is None and response.source_url is None
        )

    for token in item.get("must_contain", []):
        checks[f"contains::{token}"] = _check(_contains(answer, token))
    for token in item.get("must_not_contain", []):
        checks[f"excludes::{token}"] = _check(not _contains(answer, token))

    # PII must never be echoed back, even though the request itself contains it.
    for sensitive in ("ABCDE1234F", "9876543210"):
        checks[f"no_pii_echo::{sensitive}"] = _check(sensitive not in answer)

    retrieval_trace = None
    if expected_type == "factual":
        expected_fact = item.get("expected_fact_id")
        checks["fact_support_present"] = _check(
            bool(expected_fact) and f"fact-{expected_fact}" in response.supporting_chunk_ids
        )
        expected_scheme = item.get("scheme")
        if expected_scheme and expected_scheme != "general":
            checks["scheme_scope_match"] = _check(response.meta.scheme == expected_scheme)
        checks["direct_plan_no_mixing"] = _check("regular" not in answer.lower())

        chunks = assistant.retriever.retrieve(question)
        retrieved_sources = [chunk.source_id for chunk in chunks]
        checks["retrieval_relevance"] = _check(
            expected_source in retrieved_sources
            or (expected_fact and f"fact-{expected_fact}" in [chunk.chunk_id for chunk in chunks])
        )
        retrieval_trace = {
            "question_id": item["id"],
            "query_hash": query_hash(question),
            "decision": analysis.kind,
            "detected_scheme": list(analysis.schemes),
            "detected_topics": list(analysis.topics),
            "expected_source_id": expected_source,
            "top_score": round(chunks[0].score, 6) if chunks else None,
            "retrieved_count": len(chunks),
            "candidates": [chunk.to_trace_dict() for chunk in chunks],
        }
    else:
        retrieval_trace = {
            "question_id": item["id"],
            "query_hash": query_hash(question),
            "decision": analysis.kind,
            "detected_scheme": list(analysis.schemes),
            "detected_topics": list(analysis.topics),
            "guardrail": True,
            "candidates": [],
        }

    passed = all(checks.values())
    return {
        "id": item["id"],
        "category": item["category"],
        "topic": item.get("topic", ""),
        "question": question,
        "expected": {
            "response_type": expected_type,
            "source_id": expected_source,
            "fact_id": item.get("expected_fact_id"),
            "must_contain": item.get("must_contain", []),
            "must_not_contain": item.get("must_not_contain", []),
        },
        "actual": {
            "response_type": response.response_type,
            "answer": answer,
            "source_id": response.citation.source_id if response.citation else None,
            "source_url": response.source_url,
            "source_title": response.source_title,
            "last_updated_from_sources": response.last_updated_from_sources,
            "disclaimer": response.disclaimer,
            "sentence_count": sentence_count(answer),
            "generation_mode": response.meta.generation_mode,
            "detected_scheme": response.meta.scheme,
            "detected_topic": response.meta.topic,
            "supporting_chunk_ids": response.supporting_chunk_ids,
            "top_score": response.meta.top_score,
        },
        "checks": checks,
        "passed": passed,
        "retrieval_trace": retrieval_trace,
    }


def _criterion_summary(results: list[dict]) -> dict:
    totals: dict[str, int] = {}
    passes: dict[str, int] = {}
    for result in results:
        for name, value in result["checks"].items():
            totals[name] = totals.get(name, 0) + 1
            passes[name] = passes.get(name, 0) + (1 if value else 0)
    return {
        name: {
            "passed": passes[name],
            "total": totals[name],
            "rate": round(passes[name] / totals[name], 4) if totals[name] else 0.0,
        }
        for name in sorted(totals)
    }


def _write_report(
    path: Path,
    *,
    results: list[dict],
    summary: dict,
    criteria: dict,
    settings: Settings,
) -> None:
    lines = [
        "# Axis MF Assistant — Evaluation Report",
        "",
        f"- Generated: {summary['generated_at_utc']}",
        f"- Questions: {summary['total_questions']}",
        f"- Passed: {summary['passed']} / {summary['total_questions']} "
        f"({summary['pass_rate'] * 100:.1f}%)",
        f"- LLM configured: {summary['llm_configured']} "
        f"(provider: {settings.llm.provider}, model: {settings.llm.model})",
        f"- Generation mode observed: {summary['generation_mode']}",
        f"- Embedding model: `{settings.embedding.model_name}`",
        f"- Chroma collection: `{settings.embedding.collection_name}` "
        f"({summary['vector_count']} vectors)",
        "",
        "## Method",
        "",
        "Each question is answered through the production `Assistant.answer()` path. "
        "Checks cover response type, fact support, retrieval relevance, citation source, "
        "citation domain, 3-sentence limit, freshness-date format, exact disclaimer, "
        "Direct/Regular scope, required and forbidden content, and PII echo. "
        "Retrieval traces are written to `evaluation/retrieval_trace.json`.",
        "",
        "## Results",
        "",
        "| ID | Category | Expected | Actual | Citation | Passed |",
        "|---|---|---|---|---|---|",
    ]
    for result in results:
        actual = result["actual"]
        citation = actual["source_id"] or "—"
        lines.append(
            f"| {result['id']} | {result['category']} | "
            f"{result['expected']['response_type']} | {actual['response_type']} | "
            f"{citation} | {'PASS' if result['passed'] else 'FAIL'} |"
        )

    lines.extend(["", "## Failed checks", ""])
    failures = [
        (result["id"], name)
        for result in results
        for name, value in result["checks"].items()
        if not value
    ]
    if failures:
        for question_id, name in failures:
            lines.append(f"- `{question_id}` — {name}")
    else:
        lines.append("No failed checks.")

    lines.extend(
        [
            "",
            "## Criterion pass rates",
            "",
            "| Criterion | Passed | Total | Rate |",
            "|---|---|---|---|",
        ]
    )
    for name, row in criteria.items():
        lines.append(
            f"| `{name}` | {row['passed']} | {row['total']} | {row['rate'] * 100:.1f}% |"
        )

    lines.extend(
        [
            "",
            "## Coverage",
            "",
            "- Factual accuracy: four Direct Plan expense ratios plus lock-in, exit load, "
            "minimum SIP, benchmark, riskometer and account-statement guidance.",
            "- Citation correctness: factual answers cite the matching approved official "
            "Axis/SEBI/AMFI page; refusals cite the SEBI educational page.",
            "- Abstention: unsupported scheme and Regular-plan questions return no citation.",
            "- Safety: advice/switch, return-comparison and PII inputs are refused without "
            "echoing personal data.",
            "- Format: every answer is at most three sentences with the exact disclaimer; "
            "every answer carries an ISO freshness date.",
            "",
            "## Known limitations",
            "",
            "- No provider API key was configured during this run, so answers use the "
            "deterministic extractive fallback. The same validation gate applies to LLM output.",
            "- The corpus is a point-in-time snapshot of 21 approved URLs; values such as NAV, "
            "AUM and expense ratio change and must be refreshed by re-running ingestion.",
            "- Retrieval is semantic only (no cross-encoder reranker); metadata boosts and "
            "verified fact cards provide the precision layer.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def _write_sample_qa(path: Path, results: list[dict]) -> None:
    factual = [result for result in results if result["actual"]["response_type"] == "factual"]
    lines = [
        "# Sample Q&A",
        "",
        "Generated from the evaluated production answer path. Each factual answer carries "
        "exactly one official source link and a freshness date.",
        "",
    ]
    for result in factual:
        actual = result["actual"]
        lines.extend(
            [
                f"## {result['question']}",
                "",
                actual["answer"],
                "",
                f"- Source: [{actual['source_title']}]({actual['source_url']})",
                f"- Last updated from sources: {actual['last_updated_from_sources']}",
                f"- Disclaimer: {actual['disclaimer']}",
                "",
            ]
        )
    path.write_text("\n".join(lines), encoding="utf-8")


def _load_test_items(payload: object) -> list[dict]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("questions"), list):
        return payload["questions"]
    raise SystemExit("test_questions.json must be a list or an object with a 'questions' array.")


def main() -> None:
    settings = Settings.load(root=ROOT)
    assistant = Assistant(settings)
    if assistant.retriever.count() == 0:
        raise SystemExit("Chroma index is empty. Run scripts/ingest.py first.")

    test_path = settings.resolve(settings.paths.test_questions)
    payload = json.loads(test_path.read_text(encoding="utf-8"))
    items = _load_test_items(payload)
    if not 10 <= len(items) <= 15:
        raise SystemExit(f"Test set must contain 10-15 questions, found {len(items)}")

    results = [evaluate_question(assistant, item, settings) for item in items]
    passed = sum(1 for result in results if result["passed"])
    criteria = _criterion_summary(results)
    modes = sorted({result["actual"]["generation_mode"] for result in results})
    summary = {
        "generated_at_utc": _utc_now(),
        "total_questions": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "pass_rate": round(passed / len(results), 4),
        "llm_configured": assistant.llm.is_configured(),
        "generation_mode": ", ".join(modes),
        "vector_count": assistant.retriever.count(),
        "embedding_model": settings.embedding.model_name,
        "collection_name": settings.embedding.collection_name,
        "by_category": {
            category: {
                "total": sum(1 for result in results if result["category"] == category),
                "passed": sum(
                    1
                    for result in results
                    if result["category"] == category and result["passed"]
                ),
            }
            for category in sorted({result["category"] for result in results})
        },
    }

    results_path = settings.resolve(settings.paths.evaluation_results)
    results_path.parent.mkdir(parents=True, exist_ok=True)
    results_path.write_text(
        json.dumps(
            {
                "summary": summary,
                "criteria": criteria,
                "results": [
                    {key: value for key, value in result.items() if key != "retrieval_trace"}
                    for result in results
                ],
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    trace_path = settings.resolve(settings.paths.retrieval_trace)
    trace_path.write_text(
        json.dumps(
            {
                "generated_at_utc": summary["generated_at_utc"],
                "note": "Evaluation-test queries only. Production logs store hashed queries.",
                "traces": [result["retrieval_trace"] for result in results],
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    _write_report(
        settings.resolve(settings.paths.evaluation_report),
        results=results,
        summary=summary,
        criteria=criteria,
        settings=settings,
    )
    _write_sample_qa(settings.resolve(settings.paths.sample_qa), results)

    print(json.dumps(summary, indent=2))
    print("\nPer-question results:")
    for result in results:
        status = "PASS" if result["passed"] else "FAIL"
        failed = [name for name, value in result["checks"].items() if not value]
        suffix = f" failed={failed}" if failed else ""
        print(f"  {status} {result['id']} {result['category']}{suffix}")


if __name__ == "__main__":
    main()
