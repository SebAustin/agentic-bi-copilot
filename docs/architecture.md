# Architecture

## Overview

agentic-bi-copilot is a LangGraph agent that converts natural-language BI
questions into cited, visualised answers backed by Snowflake TPC-DS data, plus a
standalone builder that consolidates results into a single enterprise Tableau
dashboard.

```mermaid
flowchart LR
    subgraph Agent["LangGraph pipeline"]
        direction TB
        QU[query_understanding] --> SQL[sql_generation] --> EX[execution]
        EX --> INS[insight_generation] --> VIZ[visualization] --> RA[response_assembly]
        SQL -. error .-> RA
        EX -. error .-> RA
        INS -. CitationContractError .-> RA
    end

    QU -.-> CLAUDE[Claude Opus 4.5]
    SQL -.-> CORTEX[Cortex Analyst REST v2]
    EX -.-> SNOW[(Snowflake TPC-DS)]
    INS -.-> CITE[Anthropic Citations API]
    VIZ -.-> TAB[(Tableau Cloud)]
```

A conditional error edge short-circuits to `response_assembly` whenever any node
writes `state["error"]`, so the user always receives a structured response even
on failure.

## Agent graph

| Node | Role | Key dependency |
|---|---|---|
| `query_understanding` | Parse intent, classify metric type, extract time filters | Claude Opus 4.5 |
| `sql_generation` | Natural language → SQL via the Cortex Analyst semantic model | Snowflake Cortex REST v2 (inline `bi_metrics.yml`) |
| `execution` | Run SQL; return JSON-safe rows + row count | `SnowflakeExecutor` (httpx-free connector) |
| `insight_generation` | Generate prose answer with inline metric citations | Anthropic Citations API (Claude Opus 4.5) |
| `visualization` | Publish a Tableau workbook, return view URL | `TableauClient` / `tableauserverclient` |
| `response_assembly` | Assemble `CitedMetricAnswer`, attach citations, propagate errors | `CitedMetricAnswer` Pydantic model |

## State schema

```python
class AgentState(TypedDict):
    question: str
    intent: NotRequired[str]
    metric_type: NotRequired[str]
    generated_sql: NotRequired[str]
    cortex_explanation: NotRequired[str]
    query_result: NotRequired[list[dict]]   # JSON-safe rows (Decimal/date/bytes coerced)
    metric_definitions: NotRequired[str]
    answer: NotRequired[CitedMetricAnswer]
    tableau_url: NotRequired[str]
    error: NotRequired[str]
```

`execution` coerces every cell to a JSON-serialisable value at fetch time
(`Decimal → float`, `date/datetime/time → isoformat`, `bytes → utf-8`) so the
downstream insight and visualization nodes never choke on `json.dumps`.

## Citation chain

Every answer surfaces a traceable provenance path from user-visible text back to
raw data:

```
User answer
  └─ CitedSpan.cited_text
     └─ MetricDefinition.calculation      (dbt schema.yml)
        └─ fct_sales.sql                  (dbt model)
           └─ TPCDS_SF10TCL.STORE_SALES   (Snowflake sample data)
```

Enforced at runtime: `insight_generation` raises `CitationContractError` if the
Citations API returns zero citations, firing the error edge rather than letting
an uncited answer reach the user.

## Consolidated dashboard builder

`make dashboard` (`src/agentic_bi/build_dashboard.py`) is a separate path that
reuses the agent graph but consolidates output into one workbook:

```mermaid
flowchart TB
    Q[eval questions] --> G[run graph per question<br/>AGENTIC_BI_NO_VIZ_PUBLISH=1]
    G --> C[collect non-empty results]
    C --> B["build_dashboard_twbx()<br/>KPI tiles · top-N bars · 1 dashboard"]
    B --> P[publish ONE workbook]
    P --> R[print build report<br/>efficiency + clarity audit]
```

- `visualization` checks `AGENTIC_BI_NO_VIZ_PUBLISH`; the builder sets it so the
  graph does not litter Tableau with one workbook per question.
- The builder picks a dimension + measure per result (`_viz_fields`, skipping
  surrogate keys), renders scalars as KPI scorecards and multi-row results as
  top-N bar charts, and assembles them into a single fixed-size dashboard.

See [dashboard.md](dashboard.md) for the full ruleset, the TWB-generation
gotchas, and known limitations.

## Deployment topology

```
GitHub Actions CI  →  Docker image  →  AWS Lambda (or Cloud Run)
                                          │
                         Snowflake Cortex (SQL generation)
                         Snowflake TPCDS_SF10TCL (execution)
                         Anthropic API (insight_generation, judge)
                         Tableau Cloud (visualization, dashboard)
```

## Key design decisions

- **Cortex Analyst** generates SQL grounded in `bi_metrics.yml` rather than a
  bespoke prompt — deterministic SQL aligned to the governed semantic model.
- **Anthropic Citations API** (not RAG) maps each answer span exactly to a
  `MetricDefinition` document, not a retrieved chunk.
- **Pure-httpx Cortex client + JSON-safe executor** avoid the Snowflake SQL API
  v2 session-token limitation while keeping rows serialisable end-to-end.
- **Cost cap** (`EVAL_COST_CAP_USD`) bounds nightly eval spend.
