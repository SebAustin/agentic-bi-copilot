from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from agentic_bi.config import Settings
from agentic_bi.nodes.exceptions import TableauAuthError
from agentic_bi.tools.tableau_client import TableauClient


@pytest.fixture
def client(settings: Settings) -> TableauClient:
    return TableauClient(settings)


@pytest.mark.asyncio
async def test_publish_workbook_returns_url(client: TableauClient) -> None:
    df_json = json.dumps([{"store": "Store 1", "revenue": 1000000}])
    with patch.object(client, "_sync_publish", return_value="https://test.tableau.com/views/test"):
        url = await client.publish_workbook("Test Title", df_json, "test question")
    assert url.startswith("https://")


@pytest.mark.asyncio
async def test_publish_workbook_auth_failure(client: TableauClient) -> None:
    df_json = json.dumps([{"store": "Store 1", "revenue": 1000000}])
    with patch.object(client, "_sync_publish", side_effect=TableauAuthError("auth failed")):
        with pytest.raises(TableauAuthError):
            await client.publish_workbook("Test Title", df_json, "test question")


@pytest.mark.asyncio
async def test_visualization_node_skips_empty_result() -> None:
    from agentic_bi.nodes.visualization import visualization_node
    from agentic_bi.state import AgentState

    state: AgentState = {
        "question": "What was revenue?",
        "generated_sql": "SELECT 1",
        "query_result": [],
    }
    result = await visualization_node(state)
    assert result.get("tableau_url") == ""
