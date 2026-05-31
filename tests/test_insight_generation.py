from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from agentic_bi.nodes.exceptions import CitationContractError
from agentic_bi.nodes.insight_generation import insight_generation_node
from agentic_bi.state import AgentState


def _make_state(**kwargs) -> AgentState:  # type: ignore[type-arg]
    base: AgentState = {
        "question": "What was total revenue in Q4 2003?",
        "generated_sql": "SELECT SUM(ss_net_paid) FROM fct_sales WHERE d_year=2003",
        "query_result": [{"d_year": 2003, "total_revenue": 2300000.50}],
    }
    base.update(kwargs)  # type: ignore[arg-type]
    return base


def _mock_citation(doc_idx: int = 0) -> MagicMock:
    c = MagicMock()
    c.document_index = doc_idx
    c.start_char_index = 0
    c.end_char_index = 20
    c.cited_text = "SUM(ss_net_paid) from fct_sales"
    return c


def _mock_text_block(text: str, citations: list) -> MagicMock:  # type: ignore[type-arg]
    b = MagicMock()
    b.type = "text"
    b.text = text
    b.citations = citations
    return b


@pytest.mark.asyncio
async def test_insight_generates_cited_answer() -> None:
    usage = MagicMock()
    usage.input_tokens = 500
    usage.output_tokens = 200

    mock_response = MagicMock()
    mock_response.content = [
        _mock_text_block("Revenue was $2.3M.", [_mock_citation(0), _mock_citation(0)])
    ]
    mock_response.usage = usage

    schema_path = Path("tests/fixtures/sample_metric_schema.yml")
    with (
        patch("agentic_bi.nodes.insight_generation.get_settings") as mock_settings,
        patch("agentic_bi.nodes.insight_generation._SCHEMA_PATHS", [schema_path]),
        patch("anthropic.AsyncAnthropic") as mock_anthropic,
    ):
        mock_settings.return_value.anthropic_api_key = "sk-ant-test"
        instance = MagicMock()
        instance.messages.create = AsyncMock(return_value=mock_response)
        mock_anthropic.return_value = instance

        state = await insight_generation_node(_make_state())

    answer = state["answer"]
    assert len(answer.citations) == 2
    assert answer.citations[0].metric_name == "total_revenue"


@pytest.mark.asyncio
async def test_insight_no_citations_raises() -> None:
    usage = MagicMock()
    usage.input_tokens = 100
    usage.output_tokens = 50

    mock_response = MagicMock()
    mock_response.content = [_mock_text_block("Revenue was $2.3M.", [])]
    mock_response.usage = usage

    schema_path = Path("tests/fixtures/sample_metric_schema.yml")
    with (
        patch("agentic_bi.nodes.insight_generation.get_settings") as mock_settings,
        patch("agentic_bi.nodes.insight_generation._SCHEMA_PATHS", [schema_path]),
        patch("anthropic.AsyncAnthropic") as mock_anthropic,
    ):
        mock_settings.return_value.anthropic_api_key = "sk-ant-test"
        instance = MagicMock()
        instance.messages.create = AsyncMock(return_value=mock_response)
        mock_anthropic.return_value = instance

        with pytest.raises(CitationContractError):
            await insight_generation_node(_make_state())
