# agentic-bi-copilot

> Ask a business question in plain English. Get a cited, metric-grounded answer
> backed by dbt semantic models, Snowflake Cortex Analyst, and a live Tableau dashboard.

[![CI](https://github.com/SebAustin/agentic-bi-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/SebAustin/agentic-bi-copilot/actions/workflows/ci.yml)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue)](https://www.python.org)
[![dbt](https://img.shields.io/badge/dbt-1.8-orange)](https://www.getdbt.com)
[![Snowflake Cortex](https://img.shields.io/badge/Cortex%20Analyst-GA%202026-blue)](https://www.snowflake.com/en/data-cloud/cortex/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

## The problem

Every BI platform promises natural-language queries. Most fail the same audit
checklist: the agent generates SQL that bypasses your metric definitions, the
answer is confident but ungoverned, and there is no provenance trail between the
number and the business logic that produced it.

This repo is built around one constraint: **a metric answer without a citation
back to its definition is not a valid answer.** The LangGraph agent calls
Snowflake Cortex Analyst for SQL generation (respecting the semantic model),
then invokes the Anthropic Citations API on the dbt metric definitions — so every
number in the response links to the YAML block that defines what that metric
means, how it is calculated, and which filters apply. Uncited answers raise
`CitationContractError` instead of reaching the user.

## Architecture

```mermaid
flowchart TB
    User([User / SLT]) -->|question| API["FastAPI<br/>/ask · /metrics · /health"]

    subgraph Graph["LangGraph agent (state machine)"]
        direction TB
        QU["query_understanding<br/><i>intent · metric · filters</i>"]
        SQL["sql_generation<br/><i>NL → SQL</i>"]
        EX["execution<br/><i>run SQL · JSON-safe rows</i>"]
        INS["insight_generation<br/><i>prose + inline citations</i>"]
        VIZ["visualization<br/><i>publish workbook</i>"]
        RA["response_assembly<br/><i>CitedMetricAnswer</i>"]
        QU --> SQL --> EX --> INS --> VIZ --> RA
        SQL -. error .-> RA
        EX -. error .-> RA
    end

    API --> QU
    RA -->|cited answer + view URL| User

    subgraph Ext["External services"]
        direction TB
        CX["Snowflake Cortex Analyst<br/>(NL → SQL, REST v2)"]
        SF["Snowflake TPC-DS<br/>SF10TCL (execution)"]
        CL["Anthropic Claude<br/>Opus 4.5 + Citations API"]
        TB["Tableau Cloud<br/>REST API (tableauserverclient)"]
    end

    QU -.-> CL
    SQL -.-> CX
    EX -.-> SF
    INS -.-> CL
    VIZ -.-> TB

    subgraph Data["Governed data layer (dbt)"]
        direction LR
        STG["staging views"] --> MART["marts<br/>fct_sales · fct_returns · dims"]
        MART --> SCHEMA["schema.yml<br/><b>metric definitions</b>"]
        MART --> SEM["bi_metrics.yml<br/><b>Cortex semantic model</b>"]
    end

    CX -.reads.-> SEM
    SF -.queries.-> MART
    INS -.cites.-> SCHEMA

    subgraph Dash["Consolidated dashboard builder (make dashboard)"]
        direction TB
        COL["collect results<br/>(per-question publish off)"] --> ONE["ONE workbook:<br/>KPI tiles + top-N bars<br/>+ fixed-size dashboard"]
        ONE --> REP["build report<br/>(efficiency + clarity rules)"]
    end

    Graph -.feeds.-> COL
    ONE -.publishes.-> TB
```

A conditional error edge short-circuits to `response_assembly` whenever any node
writes `state["error"]`, so the caller always receives a structured response.

See [docs/architecture.md](docs/architecture.md) for node contracts, state
schema, and the citation chain; [docs/dashboard.md](docs/dashboard.md) for the
consolidated dashboard and the Tableau efficiency/clarity ruleset it enforces.

## Two ways to consume

| Mode | Command | Output |
|---|---|---|
| **Single question** (API) | `POST /ask` | One cited answer + a live Tableau workbook |
| **Consolidated dashboard** | `make dashboard` | ONE Tableau workbook: KPI scorecards + top-N charts + a fixed-size dashboard, plus a printed build report |

## Setup (20 minutes)

1. **Snowflake trial** → snowflake.com/try ($400 credit, 30 days).
   TPC-DS is pre-loaded at `SNOWFLAKE_SAMPLE_DATA.TPCDS_SF10TCL`.
2. **Tableau Developer Program** → developer.salesforce.com/tableau (free, renewable).
   Note your pod host (e.g. `https://10ax.online.tableau.com`) and site id.
3. Copy `.env.example` to `.env` and fill in credentials.
4. `make setup` — runs dbt deps, dbt run, dbt test.

## Quick start

```bash
cp .env.example .env          # Snowflake + Tableau + Anthropic creds
make setup                    # uv sync + dbt run + dbt test
uv run python scripts/setup_snowflake.py   # verify TPC-DS access

make serve                    # FastAPI on :8000
curl -X POST localhost:8000/ask -H 'Content-Type: application/json' \
  -d '{"question": "What was total revenue in Q4 2003?"}'

make eval-smoke               # 5 questions end-to-end (composite score)
make dashboard                # build ONE consolidated Tableau dashboard
```

## Example answer

```
Q: What were the top 5 stores by revenue last quarter?

A: The top 5 stores by revenue in Q4 2003 were:
   1. Store #221 — $4.2M [¹]
   ...

   [¹] Metric: total_revenue. Definition: Sum of net_paid from fct_sales,
   filtered to completed transactions. Source: dbt_project/models/marts/schema.yml.

   Tableau view: https://<pod>.online.tableau.com/#/site/<site>/views/...
```

## Consolidated dashboard

`make dashboard` runs the agent over the eval questions, collects every
non-empty result, and publishes **one** Tableau workbook that follows an
enterprise efficiency + clarity ruleset:

- **KPI scorecards** for single-value answers (a big formatted number, e.g.
  `4.76T (Sports)`) — not a meaningless one-bar chart.
- **Smart measure selection** — surrogate keys (`*_SK`, `*_ID`) are never charted
  as a metric; revenue/amount/total-named columns are preferred.
- **Top-N ranking** (≤15 marks) with NULL-dimension members dropped.
- **Data-to-ink discipline** — field-label chrome hidden, single colorblind-safe
  hue, uniform font, a takeaway title band, fixed 1200×800 size.
- A printed **build report** grades the result against the thresholds (worksheets
  per dashboard, marks per view) and emits the top optimisation opportunities.

![Consolidated Tableau dashboard](docs/img/dashboard.png)

See [docs/dashboard.md](docs/dashboard.md) for the full ruleset and known limits.

## Eval results

Measured on the `make eval-smoke` run (n=5, TPC-DS SF10TCL, seed 42). The
question set ships under `evals/questions/`.

| Metric | Target | Measured (n=5) |
|---|---|---|
| SQL exec accuracy | ≥ 0.85 | **1.00** |
| Citation coverage | 1.00 | **1.00** |
| Tableau publish success | ≥ 0.80 | **0.90** |
| Composite score | ≥ 0.80 | **0.91** |
| p50 latency (end-to-end) | — | ~16 s* |
| Cost per question | < $0.03 | **~$0.011** |

\* Latency is dominated by live Snowflake scans over the SF10TCL sample
(billions of rows); it is data-volume bound, not agent overhead.

## Differentiators

- ✅ **dbt metric definitions as Citation documents** — provenance chain:
  answer → metric definition → dbt model → SQL → TPC-DS data.
- ✅ **Snowflake Cortex Analyst for NL→SQL** — uses the semantic model you define,
  not a hallucinated schema interpretation.
- ✅ **Live Tableau workbooks via REST** — real published artifacts (KPI tiles,
  charts, a dashboard), not screenshots or Plotly embeds.
- ✅ **Zero data setup** — TPC-DS ships with every Snowflake trial account.
- ✅ **Eval harness + build report** — SQL accuracy, citation coverage, Tableau
  success, latency, cost; plus a Tableau efficiency/clarity audit.

## Project structure

```
src/agentic_bi/
├── graph.py                  # LangGraph StateGraph (6 nodes + error edge)
├── state.py                  # AgentState, CitedMetricAnswer, CitedSpan
├── config.py                 # pydantic-settings env loader
├── build_dashboard.py        # `make dashboard` — consolidated workbook + build report
├── api/server.py             # FastAPI: /ask, /metrics, /health
├── nodes/                    # query_understanding → ... → response_assembly
└── tools/                    # cortex_analyst, snowflake_executor, tableau_client, metric_registry
dbt_project/
├── models/staging/           # staging views over TPC-DS
├── models/marts/             # fct_sales, fct_returns, dims + schema.yml (metric defs)
└── models/metrics/           # bi_metrics.yml (Cortex Analyst semantic model)
evals/
├── run_eval.py               # eval harness (composite score, cost cap)
├── questions/                # revenue_qs / customer_qs / store_qs (.jsonl)
└── judge.py                  # Claude Haiku semantic judge
docs/                         # architecture, dashboard, citations, semantic layer, TPC-DS
```

## Sources

1. Snowflake. *Cortex Analyst — GA documentation.* docs.snowflake.com, 2026.
2. dbt Labs. *Metrics and Semantic Layer — dbt 1.8 documentation.* 2025.
3. Tableau. *REST API reference — tableauserverclient 0.35.* 2026.
4. Anthropic. *Citations API documentation.* docs.anthropic.com, 2025.
5. TPC. *TPC-DS benchmark specification v3.2.0.* tpc.org, 2021.
