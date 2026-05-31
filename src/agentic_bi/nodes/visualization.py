from __future__ import annotations

import json
import os

import structlog

from agentic_bi.config import get_settings
from agentic_bi.state import AgentState
from agentic_bi.tools.tableau_client import TableauClient

log = structlog.get_logger(__name__)


async def visualization_node(state: AgentState) -> AgentState:
    if state.get("error"):
        return state
    query_result = state.get("query_result", [])
    if not query_result:
        log.info("visualization_skipped", reason="empty result")
        return {**state, "tableau_url": ""}

    # build_dashboard consolidates all results into ONE workbook downstream, so it
    # disables per-question publishing to avoid littering Tableau with N workbooks.
    if os.environ.get("AGENTIC_BI_NO_VIZ_PUBLISH"):
        log.info("visualization_skipped", reason="per-question publish disabled")
        return {**state, "tableau_url": ""}

    settings = get_settings()
    client = TableauClient(settings)
    try:
        url = await client.publish_workbook(
            title=state["question"][:50],
            df_json=json.dumps(query_result),
            question=state["question"],
        )
        log.info("tableau_published", url=url)
        return {**state, "tableau_url": url}
    except Exception as exc:
        log.warning("tableau_publish_failed", error=str(exc))
        return {**state, "tableau_url": ""}
