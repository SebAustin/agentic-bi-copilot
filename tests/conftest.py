from __future__ import annotations

import pytest

from agentic_bi.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(
        snowflake_account="test_account",
        snowflake_user="test_user",
        snowflake_password="test_password",
        anthropic_api_key="sk-ant-test",
        tableau_server_url="https://test.online.tableau.com",
        tableau_token_name="test_token",
        tableau_token_secret="test_secret",
    )
