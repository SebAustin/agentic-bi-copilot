from __future__ import annotations

import json

import anthropic
import structlog

from agentic_bi.config import get_settings
from agentic_bi.state import AgentState

log = structlog.get_logger(__name__)

_MODEL = "claude-opus-4-5"
_SYSTEM = (
    "Classify this business question. Return JSON only -- no explanation:\n"
    '{"intent": "<string>", "metric_type": "<string>", '
    '"time_filter": "<string or null>", "dimension_filter": "<string or null>"}'
)


async def query_understanding_node(state: AgentState) -> AgentState:
    settings = get_settings()
    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    response = await client.messages.create(
        model=_MODEL,
        max_tokens=256,
        temperature=0,
        system=_SYSTEM,
        messages=[{"role": "user", "content": state["question"]}],
    )
    raw = response.content[0].text if response.content else "{}"
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        parsed = {"intent": "unknown", "metric_type": "unknown"}

    log.info("query_understanding", intent=parsed.get("intent"), metric=parsed.get("metric_type"))
    return {
        **state,
        "intent": parsed.get("intent", ""),
        "metric_type": parsed.get("metric_type", ""),
    }
