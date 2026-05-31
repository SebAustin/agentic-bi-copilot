from __future__ import annotations


class CitationContractError(ValueError):
    """Raised when an insight response contains zero citations."""


class CortexAnalystError(RuntimeError):
    """Raised when Cortex Analyst returns an unexpected response."""


class RateLimitError(RuntimeError):
    """Raised when Snowflake API returns 429 after retries."""


class TableauAuthError(RuntimeError):
    """Raised when Tableau authentication fails."""
