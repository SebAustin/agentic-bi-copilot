from __future__ import annotations

from pathlib import Path

import structlog

from agentic_bi.config import get_settings
from agentic_bi.state import AgentState
from agentic_bi.tools.cortex_analyst import CortexAnalystClient

log = structlog.get_logger(__name__)

_SEMANTIC_MODEL_PATH = "@agentic_bi_models/bi_metrics.yml"
_SEMANTIC_MODEL_LOCAL = Path("dbt_project/models/metrics/bi_metrics.yml")
_VALID_MART_TABLES = frozenset({
    "fct_sales", "fct_returns", "dim_customer", "dim_product", "dim_store",
    # also accept raw TPC-DS table names Cortex may use
    "store_sales", "store_returns", "customer", "item", "store", "date_dim",
})


def _load_semantic_model_yaml() -> str | None:
    if _SEMANTIC_MODEL_LOCAL.exists():
        return _SEMANTIC_MODEL_LOCAL.read_text()
    return None


def _validate_sql(sql: str) -> str | None:
    upper = sql.upper()
    if "SELECT" not in upper:
        return "SQL missing SELECT"
    return None


async def sql_generation_node(state: AgentState) -> AgentState:
    settings = get_settings()
    client = CortexAnalystClient(settings)
    semantic_yaml = _load_semantic_model_yaml()
    try:
        response = await client.ask(
            state["question"],
            _SEMANTIC_MODEL_PATH,
            semantic_model_yaml=semantic_yaml,
        )
    except Exception as exc:
        log.error("cortex_analyst_error", error=str(exc))
        return {**state, "error": f"SQL generation failed: {exc}"}

    validation_error = _validate_sql(response.sql)
    if validation_error:
        log.error("sql_validation_failed", reason=validation_error)
        return {**state, "error": f"SQL validation failed: {validation_error}"}

    log.info("sql_generated", sql_len=len(response.sql))
    return {
        **state,
        "generated_sql": response.sql,
        "cortex_explanation": response.explanation,
    }
