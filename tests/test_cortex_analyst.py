from __future__ import annotations

import json
from pathlib import Path

import pytest
import respx
from httpx import Response

from agentic_bi.config import Settings
from agentic_bi.nodes.exceptions import CortexAnalystError, RateLimitError
from agentic_bi.tools.cortex_analyst import CortexAnalystClient


@pytest.fixture
def client(settings: Settings) -> CortexAnalystClient:
    return CortexAnalystClient(settings)


@pytest.fixture
def sample_response() -> dict:  # type: ignore[type-arg]
    return json.loads(Path("tests/fixtures/sample_cortex_response.json").read_text())


@pytest.mark.asyncio
async def test_ask_returns_sql(
    client: CortexAnalystClient,
    sample_response: dict,  # type: ignore[type-arg]
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(client, "_get_jwt", lambda: "test-jwt-token")
    url = (
        f"https://{client._settings.snowflake_account}"
        ".snowflakecomputing.com/api/v2/cortex/analyst/message"
    )
    with respx.mock:
        respx.post(url).mock(return_value=Response(200, json=sample_response))
        result = await client.ask("What was revenue in Q4 2003?", "@stage/model.yml")
    assert "SELECT" in result.sql
    assert result.explanation != ""


@pytest.mark.asyncio
async def test_ask_rate_limit_raises(
    client: CortexAnalystClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(client, "_get_jwt", lambda: "test-jwt-token")
    url = (
        f"https://{client._settings.snowflake_account}"
        ".snowflakecomputing.com/api/v2/cortex/analyst/message"
    )
    with respx.mock:
        respx.post(url).mock(return_value=Response(429, json={"message": "rate limited"}))
        with pytest.raises(RateLimitError):
            await client.ask("question", "@stage/model.yml")


@pytest.mark.asyncio
async def test_ask_no_sql_raises(
    client: CortexAnalystClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(client, "_get_jwt", lambda: "test-jwt-token")
    url = (
        f"https://{client._settings.snowflake_account}"
        ".snowflakecomputing.com/api/v2/cortex/analyst/message"
    )
    bad_response = {"message": {"content": [{"type": "text", "text": "I cannot answer."}]}}
    with respx.mock:
        respx.post(url).mock(return_value=Response(200, json=bad_response))
        with pytest.raises(CortexAnalystError):
            await client.ask("question", "@stage/model.yml")
