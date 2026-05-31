from __future__ import annotations

import structlog

from agentic_bi.config import get_settings
from agentic_bi.state import AgentState
from agentic_bi.tools.snowflake_executor import SnowflakeExecutor

log = structlog.get_logger(__name__)


async def execution_node(state: AgentState) -> AgentState:
    if state.get("error"):
        return state
    settings = get_settings()
    executor = SnowflakeExecutor(settings)
    try:
        rows = await executor.execute(state["generated_sql"], max_rows=500)
        log.info("execution_complete", rows=len(rows))
        return {**state, "query_result": rows}
    except Exception as exc:
        log.error("execution_error", error=str(exc))
        return {**state, "error": f"Query execution failed: {exc}"}
    finally:
        await executor.close()
