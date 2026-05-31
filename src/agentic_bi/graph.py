from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from agentic_bi.nodes.execution import execution_node
from agentic_bi.nodes.insight_generation import insight_generation_node
from agentic_bi.nodes.query_understanding import query_understanding_node
from agentic_bi.nodes.response_assembly import response_assembly_node
from agentic_bi.nodes.sql_generation import sql_generation_node
from agentic_bi.nodes.visualization import visualization_node
from agentic_bi.state import AgentState


def _has_error(state: AgentState) -> str:
    return "response_assembly" if state.get("error") else "execution"


def build_graph() -> StateGraph:
    g: StateGraph = StateGraph(AgentState)

    g.add_node("query_understanding", query_understanding_node)
    g.add_node("sql_generation", sql_generation_node)
    g.add_node("execution", execution_node)
    g.add_node("insight_generation", insight_generation_node)
    g.add_node("visualization", visualization_node)
    g.add_node("response_assembly", response_assembly_node)

    g.add_edge(START, "query_understanding")
    g.add_edge("query_understanding", "sql_generation")
    g.add_conditional_edges("sql_generation", _has_error)
    g.add_edge("execution", "insight_generation")
    g.add_edge("insight_generation", "visualization")
    g.add_edge("visualization", "response_assembly")
    g.add_edge("response_assembly", END)

    return g.compile()
