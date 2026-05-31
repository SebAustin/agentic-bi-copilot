from __future__ import annotations

from typing import NotRequired, TypedDict

from pydantic import BaseModel, ConfigDict


class CitedSpan(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    document_index: int
    start_char_index: int
    end_char_index: int
    cited_text: str
    metric_name: str


class CitedMetricAnswer(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    question: str
    metric_name: str
    sql_used: str
    result_summary: str
    citations: list[CitedSpan]
    tableau_view_url: str | None = None
    cost_usd: float = 0.0


class AgentState(TypedDict):
    question: str
    intent: NotRequired[str]
    metric_type: NotRequired[str]
    generated_sql: NotRequired[str]
    cortex_explanation: NotRequired[str]
    query_result: NotRequired[list[dict]]  # type: ignore[type-arg]
    metric_definitions: NotRequired[str]
    answer: NotRequired[CitedMetricAnswer]
    tableau_url: NotRequired[str]
    error: NotRequired[str]
