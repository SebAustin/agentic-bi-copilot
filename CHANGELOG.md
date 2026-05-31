# Changelog

## [0.2.0] - 2026-05-30

### Added
- `make dashboard` (`agentic_bi.build_dashboard`): consolidates agent results into ONE
  enterprise Tableau workbook — KPI scorecards for scalars, top-N bar charts, a single
  fixed-size dashboard, and a printed efficiency/clarity build report
- `TableauClient.publish_dashboard` + `build_dashboard_twbx`: multi-datasource workbook with
  a hand-authored dashboard (federated→hyper TWB, `type='layout-*'` zones)
- Smart measure selection (`_viz_fields`): skips surrogate keys, prefers metric-named columns
- KPI scorecard tiles, K/M/B/T number formatting, NULL-dimension filtering, top-15 ranking
- Section 6 design discipline: data-to-ink, single hue, takeaway title, fixed size
- `docs/dashboard.md`; refreshed `README.md` + `docs/architecture.md` with Mermaid diagrams

### Fixed
- Cortex semantic model: table-level `primary_key` (removed invalid dimension `unique_key`)
- Snowflake execution via connector (account-id normalisation, OCSP fail-open, timeouts)
- `SnowflakeExecutor._coerce`: JSON-safe rows (Decimal→float, date/time→isoformat, bytes→utf-8)
- Tableau publishing: raw `.hyper` datasource + valid federated/hyper workbook (was `400011`)
- Citations handling: tolerate `None` citations list; semantic judge robust score parsing

## [0.1.0] - 2026-05-30

### Added
- LangGraph agent: query_understanding -> sql_generation -> execution -> insight_generation -> visualization -> response_assembly
- Snowflake Cortex Analyst adapter (REST API v2)
- Anthropic Citations API integration -- dbt schema.yml as citation documents
- Tableau REST API workbook publishing via tableauserverclient
- MetricRegistry: loads dbt metric definitions, converts to Citations documents
- CitationContractError: enforced constraint, zero-citation answers rejected
- FastAPI demo server: POST /ask, GET /health, GET /metrics
- 50-question eval harness over TPC-DS with cost cap
- dbt models: 6 staging + 5 marts over SNOWFLAKE_SAMPLE_DATA.TPCDS_SF10TCL
- CI: ruff + mypy --strict + pytest 85% coverage + eval smoke on PR
