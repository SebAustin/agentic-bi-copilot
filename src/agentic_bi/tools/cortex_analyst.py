from __future__ import annotations

import uuid
from dataclasses import dataclass

import httpx
import structlog

from agentic_bi.config import Settings
from agentic_bi.nodes.exceptions import CortexAnalystError, RateLimitError

log = structlog.get_logger(__name__)

_RETRY_ATTEMPTS = 3
_RETRY_BACKOFF = 2.0


@dataclass(frozen=True)
class CortexAnalystResponse:
    sql: str
    explanation: str
    confidence: float = 1.0


class CortexAnalystClient:
    """Cortex Analyst client using pure httpx — no snowflake-connector dependency.

    Auth flow:
    1. POST /session/v1/login-request with username/password → session token
    2. POST /api/v2/cortex/analyst/message with token → SQL
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        # Strip domain suffix if user included it in the account identifier
        account = settings.snowflake_account.replace(".snowflakecomputing.com", "")
        self._base_url = f"https://{account}.snowflakecomputing.com"
        self._session_token: str | None = None

    async def _login(self, client: httpx.AsyncClient) -> str:
        """Obtain a Snowflake session token via REST login."""
        url = f"{self._base_url}/session/v1/login-request"
        payload = {
            "data": {
                "LOGIN_NAME": self._settings.snowflake_user,
                "PASSWORD": self._settings.snowflake_password,
                "ACCOUNT_NAME": self._settings.snowflake_account,
                "CLIENT_APP_ID": "agentic-bi-copilot",
                "CLIENT_APP_VERSION": "0.1.0",
                "SESSION_PARAMETERS": {
                    "VALIDATE_DEFAULT_PARAMETERS": True,
                },
            }
        }
        params = {
            "warehouse": self._settings.snowflake_warehouse,
            "roleName": self._settings.snowflake_role,
            "requestId": str(uuid.uuid4()),
        }
        resp = await client.post(url, json=payload, params=params)
        resp.raise_for_status()
        data = resp.json()
        if not data.get("success"):
            raise CortexAnalystError(f"Snowflake login failed: {data.get('message')}")
        token: str = data["data"]["token"]
        return token

    async def ask(
        self,
        question: str,
        semantic_model_stage_path: str,
        semantic_model_yaml: str | None = None,
    ) -> CortexAnalystResponse:
        url = f"{self._base_url}/api/v2/cortex/analyst/message"
        # Prefer inline YAML (no stage required); fall back to stage path
        if semantic_model_yaml:
            payload: dict = {
                "messages": [
                    {"role": "user", "content": [{"type": "text", "text": question}]}
                ],
                "semantic_model": semantic_model_yaml,
            }
        else:
            payload = {
                "messages": [
                    {"role": "user", "content": [{"type": "text", "text": question}]}
                ],
                "semantic_model_file": semantic_model_stage_path,
            }

        import asyncio

        for attempt in range(_RETRY_ATTEMPTS):
            try:
                async with httpx.AsyncClient(timeout=60.0) as client:
                    if self._session_token is None:
                        self._session_token = await self._login(client)

                    resp = await client.post(
                        url,
                        headers={
                            "Authorization": f'Snowflake Token="{self._session_token}"',
                            "Content-Type": "application/json",
                        },
                        json=payload,
                    )

                if resp.status_code == 401:
                    # Token expired — re-login on next attempt
                    self._session_token = None
                    if attempt < _RETRY_ATTEMPTS - 1:
                        await asyncio.sleep(_RETRY_BACKOFF ** attempt)
                        continue
                    raise CortexAnalystError("Snowflake auth failed after re-login")

                if resp.status_code == 429:
                    if attempt < _RETRY_ATTEMPTS - 1:
                        await asyncio.sleep(_RETRY_BACKOFF ** attempt)
                        continue
                    raise RateLimitError("Cortex Analyst rate limit exceeded after retries")

                if not resp.is_success:
                    log.error("cortex_http_error", status=resp.status_code, body=resp.text[:500])
                resp.raise_for_status()
                return self._parse_response(resp.json())

            except (RateLimitError, CortexAnalystError):
                raise
            except Exception as exc:
                if attempt < _RETRY_ATTEMPTS - 1:
                    log.warning("cortex_retry", attempt=attempt, error=str(exc))
                    self._session_token = None
                    await asyncio.sleep(_RETRY_BACKOFF ** attempt)
                    continue
                raise CortexAnalystError(f"Cortex Analyst request failed: {exc}") from exc

        raise CortexAnalystError("Cortex Analyst exhausted retries")

    def _parse_response(self, data: dict) -> CortexAnalystResponse:  # type: ignore[type-arg]
        message = data.get("message", {})
        content = message.get("content", [])
        sql = ""
        explanation = ""
        for block in content:
            if block.get("type") == "sql":
                sql = block.get("statement", "")
            elif block.get("type") == "text":
                explanation = block.get("text", "")
        if not sql:
            raise CortexAnalystError(f"No SQL in Cortex Analyst response: {data}")
        return CortexAnalystResponse(sql=sql, explanation=explanation)
