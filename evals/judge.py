from __future__ import annotations

import re

import anthropic
import structlog

from agentic_bi.config import get_settings

log = structlog.get_logger(__name__)

_MODEL = "claude-haiku-4-5"
_SYSTEM = (
    "You are evaluating whether a BI answer is semantically correct. "
    "Score from 0.0 to 1.0. Return only the numeric score, nothing else."
)


async def semantic_judge(question: str, answer: str) -> float:
    client = anthropic.AsyncAnthropic(api_key=get_settings().anthropic_api_key)
    try:
        response = await client.messages.create(
            model=_MODEL,
            max_tokens=64,
            temperature=0,
            system=_SYSTEM,
            messages=[
                {
                    "role": "user",
                    "content": f"Question: {question}\nAnswer: {answer[:500]}\nScore:",
                }
            ],
        )
        raw = response.content[0].text
        m = re.search(r"\b(1\.0|0\.\d+|[01])\b", raw)
        if not m:
            raise ValueError(f"No score found in: {raw!r}")
        return max(0.0, min(1.0, float(m.group(1))))
    except Exception as exc:
        log.warning("judge_error", error=str(exc))
        return 0.5
