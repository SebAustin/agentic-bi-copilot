from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    snowflake_account: str
    snowflake_user: str
    snowflake_password: str
    snowflake_warehouse: str = "COMPUTE_WH"
    snowflake_database: str = "SNOWFLAKE_SAMPLE_DATA"
    snowflake_schema: str = "TPCDS_SF10TCL"
    snowflake_role: str = "ACCOUNTADMIN"
    anthropic_api_key: str
    tableau_server_url: str
    tableau_site_id: str = ""
    tableau_token_name: str
    tableau_token_secret: str
    max_api_spend_usd: float = 10.0

    model_config = {"env_file": ".env", "extra": "ignore"}


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()  # type: ignore[call-arg]
    return _settings
