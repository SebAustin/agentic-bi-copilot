from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from agentic_bi.graph import build_graph


@pytest.mark.asyncio
async def test_graph_error_path_returns_answer() -> None:
    with (
        patch("agentic_bi.nodes.query_understanding.get_settings") as mock_qs,
        patch("anthropic.AsyncAnthropic") as mock_anthropic,
    ):
        mock_qs.return_value.anthropic_api_key = "sk-ant-test"
        text_block = MagicMock()
        text_block.text = '{"intent": "revenue", "metric_type": "total_revenue"}'
        text_block.type = "text"
        mock_resp = MagicMock()
        mock_resp.content = [text_block]
        instance = MagicMock()
        instance.messages.create = AsyncMock(return_value=mock_resp)
        mock_anthropic.return_value = instance

        with patch("agentic_bi.nodes.sql_generation.get_settings") as mock_sg:
            mock_sg.return_value.snowflake_account = "test"
            with patch("agentic_bi.nodes.sql_generation.CortexAnalystClient") as mock_ca:
                mock_ca.return_value.ask = AsyncMock(side_effect=Exception("cortex error"))

                graph = build_graph()
                state = await graph.ainvoke({"question": "What was revenue?"})

    assert state.get("error") is not None
    assert state.get("answer") is not None
    assert state["answer"].metric_name == "error"
