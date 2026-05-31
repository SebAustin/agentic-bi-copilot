from __future__ import annotations

import asyncio
import datetime as dt
from decimal import Decimal
from typing import Any

import structlog

from agentic_bi.config import Settings

log = structlog.get_logger(__name__)


class SnowflakeExecutor:
    def __init__(self, settings: Settings) -> None:
        import snowflake.connector  # type: ignore[import-untyped]

        # Strip domain suffix — connector expects account identifier only, not full URL
        account = settings.snowflake_account.replace(".snowflakecomputing.com", "")

        self._conn = snowflake.connector.connect(
            account=account,
            user=settings.snowflake_user,
            password=settings.snowflake_password,
            warehouse=settings.snowflake_warehouse,
            database=settings.snowflake_database,
            schema=settings.snowflake_schema,
            role=settings.snowflake_role,
            ocsp_fail_open=True,
            login_timeout=30,
            network_timeout=300,
        )
        self._DictCursor = snowflake.connector.DictCursor

    @staticmethod
    def _coerce(val: Any) -> Any:
        # Make every cell JSON-serializable for downstream insight/viz nodes.
        if isinstance(val, Decimal):
            return float(val)
        if isinstance(val, (dt.datetime, dt.date, dt.time)):
            return val.isoformat()
        if isinstance(val, (bytes, bytearray)):
            return val.decode("utf-8", "replace")
        return val

    def _sync_execute(self, sql: str, max_rows: int) -> list[dict[str, Any]]:
        cursor = self._conn.cursor(self._DictCursor)
        cursor.execute(sql)
        rows: list[dict[str, Any]] = cursor.fetchmany(max_rows)
        return [{k: self._coerce(v) for k, v in row.items()} for row in rows]

    async def execute(self, sql: str, max_rows: int = 1000) -> list[dict[str, Any]]:
        loop = asyncio.get_event_loop()
        rows = await loop.run_in_executor(None, self._sync_execute, sql, max_rows)
        log.info("snowflake_query", row_count=len(rows))
        return rows

    async def close(self) -> None:
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self._conn.close)
