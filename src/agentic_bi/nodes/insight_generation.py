from __future__ import annotations

import json
from pathlib import Path

import anthropic
import structlog

from agentic_bi.config import get_settings
from agentic_bi.nodes.exceptions import CitationContractError
from agentic_bi.state import AgentState, CitedMetricAnswer, CitedSpan
from agentic_bi.tools.metric_registry import MetricRegistry

log = structlog.get_logger(__name__)

_MODEL = "claude-opus-4-5"
_SYSTEM = (
    "You are a BI analyst. Answer the question using ONLY the data provided in the query result. "
    "For every metric value you state, you MUST cite the metric definition document that defines it. "
    "Do not add calculations not shown in the result. "
    "Do not paraphrase cited metric definitions."
)

_SCHEMA_PATHS = [
    Path("dbt_project/models/marts/schema.yml"),
    Path("dbt_project/models/metrics/bi_metrics.yml"),
]


def _get_registry() -> MetricRegistry:
    return MetricRegistry(*_SCHEMA_PATHS)


async def insight_generation_node(state: AgentState) -> AgentState:
    if state.get("error"):
        return state

    settings = get_settings()
    registry = _get_registry()
    citation_docs = registry.as_citation_documents()

    query_result = state.get("query_result", [])
    result_doc = {
        "type": "document",
        "source": {
            "type": "text",
            "media_type": "text/plain",
            "data": json.dumps(query_result[:50]),
        },
        "title": "Query Result",
        "citations": {"enabled": True},
    }

    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    response = await client.messages.create(
        model=_MODEL,
        max_tokens=1024,
        temperature=0,
        system=_SYSTEM,
        messages=[
            {
                "role": "user",
                "content": [
                    *citation_docs,
                    result_doc,
                    {
                        "type": "text",
                        "text": (
                            f"Question: {state['question']}\n"
                            f"SQL used: {state.get('generated_sql', '')}"
                        ),
                    },
                ],
            }
        ],
    )

    full_text = ""
    cited_spans: list[CitedSpan] = []

    for block in response.content:
        if block.type == "text":
            full_text += block.text
            for citation in (getattr(block, "citations", None) or []):
                doc_idx = getattr(citation, "document_index", 0)
                metric_name = registry.metric_name_from_index(doc_idx)
                cited_spans.append(
                    CitedSpan(
                        document_index=doc_idx,
                        start_char_index=getattr(citation, "start_char_index", 0),
                        end_char_index=getattr(citation, "end_char_index", 0),
                        cited_text=getattr(citation, "cited_text", ""),
                        metric_name=metric_name,
                    )
                )

    if not cited_spans:
        raise CitationContractError(
            f"No citations produced for question: {state['question'][:80]}"
        )

    usage = response.usage
    input_cost = (usage.input_tokens / 1_000_000) * 3.0
    output_cost = (usage.output_tokens / 1_000_000) * 15.0
    cost_usd = input_cost + output_cost

    metric_counts: dict[str, int] = {}
    for span in cited_spans:
        metric_counts[span.metric_name] = metric_counts.get(span.metric_name, 0) + 1
    most_cited = max(metric_counts, key=lambda k: metric_counts[k]) if metric_counts else "unknown"

    answer = CitedMetricAnswer(
        question=state["question"],
        metric_name=most_cited,
        sql_used=state.get("generated_sql", ""),
        result_summary=full_text,
        citations=cited_spans,
        cost_usd=cost_usd,
    )
    log.info("insight_generated", citations=len(cited_spans), cost_usd=cost_usd)
    return {**state, "answer": answer}
