from __future__ import annotations

from agentic_bi.state import AgentState, CitedMetricAnswer


async def response_assembly_node(state: AgentState) -> AgentState:
    if state.get("error") and not state.get("answer"):
        error_answer = CitedMetricAnswer(
            question=state["question"],
            metric_name="error",
            sql_used="",
            result_summary=state.get("error", "Unknown error"),
            citations=[],
        )
        return {**state, "answer": error_answer}

    answer = state.get("answer")
    tableau_url = state.get("tableau_url")
    if answer and tableau_url:
        updated = answer.model_copy(update={"tableau_view_url": tableau_url})
        return {**state, "answer": updated}

    return state
