"""The single entry point for model calls: cap check, request, outcome, log."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import anthropic

from backend import call_log
from backend.pricing import cost_usd

MODEL = "claude-opus-5-5"
EFFORTS = ("low", "medium", "high", "xhigh", "max")
_COMPLETED_STOPS = ("end_turn", "stop_sequence")
_MISSING_CREDENTIALS = "Could not resolve authentication method"


@dataclass
class CallResult:
    outcome: str  # completed | refused | truncated | blocked_by_cap | error
    text: str | None
    reason: str | None
    log_entry: dict


def call_model(
    *, system: str, messages: list[dict], effort: str,
    max_tokens: int = 16000, output_format: dict | None = None,
    client: Any = None, now: datetime | None = None, log_path: Path | None = None,
) -> CallResult:
    if effort not in EFFORTS:
        raise ValueError(f"effort must be one of {EFFORTS}, got {effort!r}")
    now = now or datetime.now(timezone.utc)
    entry = _base_entry(now, effort)
    with call_log.exclusive(log_path) as held:
        if not held:
            busy = (f"Another model call is using {call_log.log_path(log_path)} right now; "
                    "try again when it finishes.")
            return _finish(entry, "blocked_by_cap", None, busy, log_path)
        return _call(entry, system, messages, effort, max_tokens, output_format, client,
                     now, log_path)


def _call(entry: dict, system: str, messages: list[dict], effort: str, max_tokens: int,
          output_format: dict | None, client: Any, now: datetime,
          log_path: Path | None) -> CallResult:
    """Cap check, request and log write; the caller holds the log's lock."""
    blocked = call_log.check_cap(now, MODEL, max_tokens, log_path,
                                 input_bytes=_request_bytes(system, messages, output_format))
    if blocked:
        return _finish(entry, "blocked_by_cap", None, blocked, log_path)

    output_config: dict[str, Any] = {"effort": effort}
    if output_format is not None:
        output_config["format"] = output_format
    try:
        # No SDK retries (F-28) and no server-side fallback (F-16): the cap reserves
        # one attempt, so only one is sent. A failed call is logged as an error.
        # A policy decline comes back as stop_reason "refusal".
        client = client or anthropic.Anthropic(max_retries=0)
        response = client.beta.messages.create(
            model=MODEL, max_tokens=max_tokens, system=system, messages=messages,
            thinking={"type": "adaptive"}, output_config=output_config,
        )
    except anthropic.AnthropicError as e:
        return _finish(entry, "error", None, f"{type(e).__name__}: {e}", log_path)
    except TypeError as e:
        # The SDK reports missing credentials as a TypeError at request time.
        if _MISSING_CREDENTIALS not in str(e):
            raise
        return _finish(entry, "error", None, "No API credentials found.", log_path)

    entry.update(_response_fields(response))
    outcome, text, reason = _classify(response)
    return _finish(entry, outcome, text, reason, log_path)


def _request_bytes(system: str, messages: list[dict], output_format: dict | None) -> int:
    """UTF-8 size of what the request sends as input: an upper bound on its input
    tokens, with JSON quoting and keys as slack for the API's message framing."""
    parts = [system, json.dumps(messages)]
    if output_format is not None:
        parts.append(json.dumps(output_format))
    return sum(len(p.encode("utf-8")) for p in parts)


def _base_entry(now: datetime, effort: str) -> dict:
    return {
        "ts": now.astimezone(timezone.utc).isoformat(),
        "requested_model": MODEL, "response_model": None, "effort": effort,
        "fallback_used": None, "stop_reason": None, "refusal_category": None,
        "input_tokens": None, "output_tokens": None,
        "cache_creation_input_tokens": None, "cache_read_input_tokens": None,
        "cost_usd": None, "request_id": None,
    }


def _response_fields(response: Any) -> dict:
    usage = response.usage
    iterations = getattr(usage, "iterations", None) or []
    details = response.stop_details if response.stop_reason == "refusal" else None
    return {
        "response_model": response.model,
        "fallback_used": any(getattr(i, "type", None) == "fallback_message" for i in iterations),
        "stop_reason": response.stop_reason,
        "refusal_category": getattr(details, "category", None),
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "cache_creation_input_tokens": getattr(usage, "cache_creation_input_tokens", None),
        "cache_read_input_tokens": getattr(usage, "cache_read_input_tokens", None),
        "cost_usd": cost_usd(response.model, usage, requested_model=MODEL),
        "request_id": getattr(response, "_request_id", None),
    }


def _classify(response: Any) -> tuple[str, str | None, str | None]:
    stop = response.stop_reason
    if stop == "refusal":
        details = response.stop_details
        category = getattr(details, "category", None) or "unspecified"
        explanation = getattr(details, "explanation", None) or "no explanation given"
        return "refused", None, f"Refused ({category}): {explanation}"
    if stop == "max_tokens":
        return "truncated", None, "Output hit max_tokens before finishing."
    if stop in _COMPLETED_STOPS:
        text = "".join(b.text for b in response.content if b.type == "text")
        return "completed", text, None
    return "error", None, f"Unexpected stop_reason: {stop}"


def _finish(entry: dict, outcome: str, text: str | None, reason: str | None,
            log_path: Path | None) -> CallResult:
    entry["outcome"] = outcome
    call_log.append(entry, log_path)
    return CallResult(outcome=outcome, text=text, reason=reason, log_entry=entry)
