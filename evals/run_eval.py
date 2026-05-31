"""Eval harness for agentic-bi-copilot."""

from __future__ import annotations

import asyncio
import json
import os
import random
import subprocess
import time
from pathlib import Path

import structlog
import typer
from pydantic import BaseModel

from agentic_bi.graph import build_graph
from agentic_bi.state import CitedMetricAnswer
from evals.cache import SQLiteEvalCache
from evals.judge import semantic_judge

log = structlog.get_logger(__name__)
app = typer.Typer()

COST_CAP = float(os.environ.get("EVAL_COST_CAP_USD", "5.00"))


class EvalResult(BaseModel):
    question_id: str
    question: str
    sql_accuracy: float
    citation_coverage: float
    tableau_success: float
    semantic_score: float
    composite: float
    latency_ms: float
    cost_usd: float
    error: str | None = None


def _git_sha() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"]).decode().strip()
    except Exception:
        return "local"


def _load_questions(limit: int, seed: int) -> list[dict]:  # type: ignore[type-arg]
    questions = []
    for fname in ["revenue_qs.jsonl", "customer_qs.jsonl", "store_qs.jsonl"]:
        p = Path("evals/questions") / fname
        if p.exists():
            questions += [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
    random.Random(seed).shuffle(questions)
    return questions[:limit] if limit else questions


async def _run_one(graph, q: dict, cache: SQLiteEvalCache) -> EvalResult:  # type: ignore[type-arg]
    cache_key = f"{q['id']}_{q['question'][:40]}"
    if hit := cache.get(cache_key):
        return EvalResult(**hit)

    t0 = time.perf_counter()
    error: str | None = None
    answer: CitedMetricAnswer | None = None
    try:
        state = await graph.ainvoke({"question": q["question"]})
        answer = state.get("answer")
        error = state.get("error")
    except Exception as exc:
        error = str(exc)

    latency_ms = (time.perf_counter() - t0) * 1000.0
    sql_accuracy = 0.0
    citation_coverage = 0.0
    tableau_success = 0.5
    semantic_score = 0.0
    cost_usd = 0.0

    if answer and not error:
        sql_accuracy = 1.0 if answer.metric_name != "error" else 0.0
        citation_coverage = 1.0 if len(answer.citations) >= 1 else 0.0
        tableau_success = 1.0 if answer.tableau_view_url else 0.5
        cost_usd = answer.cost_usd
        if sql_accuracy > 0:
            semantic_score = await semantic_judge(q["question"], answer.result_summary)

    composite = (
        0.40 * sql_accuracy
        + 0.30 * citation_coverage
        + 0.15 * tableau_success
        + 0.15 * semantic_score
    )

    result = EvalResult(
        question_id=q["id"],
        question=q["question"],
        sql_accuracy=sql_accuracy,
        citation_coverage=citation_coverage,
        tableau_success=tableau_success,
        semantic_score=semantic_score,
        composite=composite,
        latency_ms=latency_ms,
        cost_usd=cost_usd,
        error=error,
    )
    cache.put(cache_key, result.model_dump())
    return result


@app.command()
def main(
    limit: int = typer.Option(0, "--limit"),
    seed: int = typer.Option(42, "--seed"),
    output_dir: Path = typer.Option(None, "--output-dir"),
) -> None:
    sha = _git_sha()
    out = output_dir or Path("evals/runs") / sha
    out.mkdir(parents=True, exist_ok=True)
    cache = SQLiteEvalCache(Path(".eval_cache.sqlite"))
    questions = _load_questions(limit, seed)

    if not questions:
        log.error("no_questions_found")
        raise typer.Exit(1)

    graph = build_graph()

    async def _run_all() -> list[EvalResult]:
        results: list[EvalResult] = []
        total_cost = 0.0
        for q in questions:
            if total_cost >= COST_CAP:
                log.warning("cost_cap_hit", cap=COST_CAP, spent=total_cost)
                break
            r = await _run_one(graph, q, cache)
            results.append(r)
            total_cost += r.cost_usd
            log.info("question_done", id=r.question_id, composite=round(r.composite, 3), error=r.error)
        return results

    results = asyncio.run(_run_all())

    if not results:
        log.error("no_results")
        raise typer.Exit(1)

    n = len(results)
    sorted_latencies = sorted(r.latency_ms for r in results)
    summary = {
        "git_sha": sha,
        "seed": seed,
        "n": n,
        "sql_accuracy": round(sum(r.sql_accuracy for r in results) / n, 3),
        "citation_coverage": round(sum(r.citation_coverage for r in results) / n, 3),
        "tableau_success": round(sum(r.tableau_success for r in results) / n, 3),
        "semantic_score": round(sum(r.semantic_score for r in results) / n, 3),
        "composite": round(sum(r.composite for r in results) / n, 3),
        "p50_latency_ms": round(sorted_latencies[n // 2], 1),
        "p95_latency_ms": round(sorted_latencies[max(0, int(0.95 * n) - 1)], 1),
        "total_cost_usd": round(sum(r.cost_usd for r in results), 4),
    }

    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    (out / "per_question.jsonl").write_text("\n".join(r.model_dump_json() for r in results))

    print(json.dumps(summary, indent=2))

    ok = (
        summary["sql_accuracy"] >= 0.85
        and summary["citation_coverage"] >= 0.99
        and summary["composite"] >= 0.80
    )
    raise typer.Exit(0 if ok else 1)


if __name__ == "__main__":
    app()
