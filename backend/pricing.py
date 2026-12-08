"""Cost of a model call, computed from response usage."""

from __future__ import annotations

from typing import Any

# USD per million tokens, Claude API first-party rates (claude-api skill table,
# cached 2026-11-03). cache_write is the 5-minute TTL rate (1.25x input).
# Only models whose every rate is known are listed; anything else costs None.
PRICES: dict[str, dict[str, float]] = {
    "claude-opus-5-5": {"input": 4.00, "output": 20.00, "cache_write": 5.00, "cache_read": 0.20},
}

_PRICED_ITERATION_TYPES = {"message", "fallback_message"}


def _tokens(usage: Any, field: str) -> int:
    return getattr(usage, field, None) or 0


def _usage_cost(model: str | None, usage: Any) -> float | None:
    rates = PRICES.get(model or "")
    if rates is None:
        return None
    total = (
        _tokens(usage, "input_tokens") * rates["input"]
        + _tokens(usage, "output_tokens") * rates["output"]
        + _tokens(usage, "cache_creation_input_tokens") * rates["cache_write"]
        + _tokens(usage, "cache_read_input_tokens") * rates["cache_read"]
    )
    return total / 1_000_000


def cost_usd(model: str | None, usage: Any, *, requested_model: str | None = None) -> float | None:
    """Cost of one response. `model` is the response model, used only when usage has
    no iterations. An iteration that names no model is the requested-model hop (F-04),
    so it is priced at `requested_model`, never at a fallback's rate.
    Returns None if any served model is unpriced or unknown."""
    iterations = getattr(usage, "iterations", None)
    if not iterations:
        return _usage_cost(model, usage)
    total = 0.0
    for it in iterations:
        if getattr(it, "type", None) not in _PRICED_ITERATION_TYPES:
            return None
        cost = _usage_cost(getattr(it, "model", None) or requested_model, it)
        if cost is None:
            return None
        total += cost
    return total


def max_call_cost(model: str, input_bytes: int, max_tokens: int) -> float | None:
    """Upper bound on one call's cost. A token covers at least one byte of text, so
    the request's UTF-8 byte count bounds its input tokens, as max_tokens bounds output."""
    rates = PRICES.get(model)
    if rates is None:
        return None
    return (input_bytes * rates["input"] + max_tokens * rates["output"]) / 1_000_000
