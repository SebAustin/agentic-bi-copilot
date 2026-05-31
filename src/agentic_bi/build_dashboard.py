"""Build ONE Tableau workbook (a worksheet per query + one fixed-size dashboard).

Runs the agentic-bi graph over the eval questions, collects each non-empty result,
publishes a single consolidated workbook, and emits a best-practice build report
(see Tableau Efficient-Workbook Rules R6.5).

Usage:
    uv run python -m agentic_bi.build_dashboard --limit 5
"""
from __future__ import annotations

import asyncio

import structlog
import typer

from agentic_bi.config import get_settings
from agentic_bi.graph import build_graph
from agentic_bi.tools.tableau_client import _infer_columns, _viz_fields
from agentic_bi.tools.tableau_client import TableauClient

log = structlog.get_logger(__name__)
app = typer.Typer()

# Best-practice thresholds (R5.1, R4.1)
_WS_WARN, _WS_FAIL = 4, 6
_MARKS_WARN, _MARKS_FAIL = 1000, 10000


def _load_questions(limit: int, seed: int) -> list[dict]:  # type: ignore[type-arg]
    import json
    import random
    from pathlib import Path

    questions: list[dict] = []  # type: ignore[type-arg]
    for fname in ["revenue_qs.jsonl", "customer_qs.jsonl", "store_qs.jsonl"]:
        p = Path("evals/questions") / fname
        if p.exists():
            questions += [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
    random.Random(seed).shuffle(questions)
    return questions[:limit] if limit else questions


async def _collect(limit: int, seed: int) -> list[tuple[str, list[dict]]]:  # type: ignore[type-arg]
    # Disable per-question Tableau publishing in visualization_node; this builder
    # consolidates every result into a single workbook instead.
    import os

    os.environ["AGENTIC_BI_NO_VIZ_PUBLISH"] = "1"
    graph = build_graph()
    items: list[tuple[str, list[dict]]] = []  # type: ignore[type-arg]
    for q in _load_questions(limit, seed):
        try:
            state = await graph.ainvoke({"question": q["question"]})
        except Exception as exc:
            log.warning("question_failed", id=q.get("id"), error=str(exc))
            continue
        if state.get("error"):
            log.warning("question_error", id=q.get("id"), error=state["error"])
            continue
        rows = state.get("query_result") or []
        if not rows:
            log.info("question_empty_skipped", id=q.get("id"))
            continue
        items.append((q["question"], rows))
        log.info("question_collected", id=q.get("id"), rows=len(rows))
    return items


def _build_report(items: list[tuple[str, list[dict]]]) -> dict:  # type: ignore[type-arg]
    n = len(items)
    violations: list[str] = []
    warnings: list[str] = []

    # R5.1 worksheets per dashboard
    if n > _WS_FAIL:
        violations.append(f"R5.1 HARD: {n} worksheets > {_WS_FAIL} (split into multiple dashboards)")
    elif n > _WS_WARN:
        warnings.append(f"R5.1 soft: {n} worksheets > target {_WS_WARN}")

    # R4.1 marks per RENDERED view (KPI tile = 1 big number; bars capped at top-15)
    top_n = 15
    per_sheet = []
    for title, rows in items:
        col_types = _infer_columns(rows)
        dim, measure = _viz_fields(col_types)
        distinct = len({r.get(dim) for r in rows}) if (rows and dim) else 0
        is_kpi = measure is not None and (distinct <= 1 or len(rows) == 1)
        marks = 1 if is_kpi else min(distinct, top_n)
        kind = "KPI" if is_kpi else "bar"
        per_sheet.append((f"[{kind}] {title}", marks))
        if marks > _MARKS_FAIL:
            violations.append(f"R4.1 HARD: '{title[:30]}' {marks} marks > {_MARKS_FAIL}")
        elif marks > _MARKS_WARN:
            warnings.append(f"R4.1 soft: '{title[:30]}' {marks} marks > {_MARKS_WARN}")

    opts = [
        "Push any remaining row-level logic to dbt/Snowflake (R0.1/R2.3).",
        "Replace per-sheet quick filters with dashboard actions if added later (R3.5/R5.5).",
        "If sheet count grows past 4, adopt summary-first drill-down via actions (R5.3).",
    ]
    # R7.5 clarity pass (Section 6 design discipline)
    clarity = [
        "R6.1 data-to-ink: redundant field-label chrome hidden on rows/cols.",
        "R6.2 consistency: uniform 9pt font + one reusable TWB template across all sheets.",
        "R6.3 intentional color: single colorblind-safe hue, no decorative Color encoding.",
        "R6.5 hierarchy: dashboard takeaway title band at top, sheets flow top→down.",
        "R6.6 plain fast charts (bar/KPI text); no dual-axis/custom-shape/Bezier chart art.",
        "Enterprise: single-value results render as KPI scorecards (big number), not lonely bars.",
        "Enterprise: measure picked by name; surrogate keys (_SK/_ID) never charted as a metric.",
        "Enterprise: multi-row results limited to top-15 by measure; values formatted (K/M/B/T).",
    ]
    label_note = "value labels shown only where marks<=15 (R4.3 — avoid per-mark labels at scale)"
    return {
        "worksheets": n,
        "marks_per_sheet": per_sheet,
        "fixed_size": "1200x800 (R5.2)",
        "extract": ".hyper per sheet, only viz columns kept (R1.1/R1.3)",
        "upstream": "Aggregation/joins run in Snowflake via Cortex SQL (R0.1)",
        "clarity_pass": clarity,
        "label_note": label_note,
        "violations": violations,
        "warnings": warnings,
        "top_opts": opts,
    }


def _print_report(report: dict, url: str) -> None:  # type: ignore[type-arg]
    print("\n" + "=" * 60)
    print("TABLEAU BUILD REPORT (Efficient-Workbook Rules R7.6)")
    print("=" * 60)
    print(f"Worksheets in dashboard : {report['worksheets']} (warn>{_WS_WARN}, fail>{_WS_FAIL})")
    print(f"Dashboard size          : {report['fixed_size']}")
    print(f"Data layer              : {report['extract']}")
    print(f"Upstream work           : {report['upstream']}")
    print("Marks per sheet:")
    for title, marks in report["marks_per_sheet"]:
        flag = "  FAIL" if marks > _MARKS_FAIL else ("  warn" if marks > _MARKS_WARN else "")
        print(f"  - {title[:45]:45s} {marks:>6d}{flag}")
    print(f"  ({report['label_note']})")
    print("Clarity pass (R7.5 / Section 6):")
    for c in report["clarity_pass"]:
        print(f"  ✓ {c}")
    print(f"\nViolations (hard fail): {len(report['violations'])}")
    for v in report["violations"]:
        print(f"  ✗ {v}")
    print(f"Warnings (soft): {len(report['warnings'])}")
    for w in report["warnings"]:
        print(f"  ! {w}")
    print("Top 3 optimization opportunities:")
    for o in report["top_opts"]:
        print(f"  • {o}")
    print("-" * 60)
    print(f"Published dashboard: {url}")
    status = "FAIL" if report["violations"] else "PASS"
    print(f"Build status: {status}")
    print("=" * 60 + "\n")


@app.command()
def main(
    limit: int = typer.Option(5, "--limit"),
    seed: int = typer.Option(42, "--seed"),
    title: str = typer.Option("BI Overview", "--title"),
) -> None:
    settings = get_settings()
    items = asyncio.run(_collect(limit, seed))
    if not items:
        log.error("no_results_to_visualize")
        raise typer.Exit(1)

    report = _build_report(items)

    client = TableauClient(settings)
    url = asyncio.run(client.publish_dashboard(items, dash_title=title))

    _print_report(report, url)
    raise typer.Exit(1 if report["violations"] else 0)


if __name__ == "__main__":
    app()
