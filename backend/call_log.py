"""Append-only JSON Lines log of model calls, and the daily spend cap read from it."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from backend.env import PROJECT_ROOT
from backend.pricing import max_output_cost

DEFAULT_LOG_PATH = PROJECT_ROOT / "var" / "model_calls.jsonl"
CAP_ENV = "CDH_DAILY_SPEND_CAP_USD"
LOG_ENV = "CDH_CALL_LOG"


def log_path(override: Path | None = None) -> Path:
    """Relative paths resolve against the project root, so the spend cap sees one
    log whatever the working directory is."""
    p = override or Path(os.environ.get(LOG_ENV) or DEFAULT_LOG_PATH)
    return p if p.is_absolute() else PROJECT_ROOT / p


def append(entry: dict, path: Path | None = None) -> None:
    p = log_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")


def _entries_on(day: str, path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        entries = [json.loads(line) for line in f if line.strip()]
    return [e for e in entries if e["ts"][:10] == day]


def _utc_day(now: datetime) -> str:
    return now.astimezone(timezone.utc).date().isoformat()


def spent_today(now: datetime, path: Path | None = None) -> float:
    return sum(e.get("cost_usd") or 0.0 for e in _entries_on(_utc_day(now), log_path(path)))


def read_cap() -> float | None:
    raw = os.environ.get(CAP_ENV, "").strip()
    try:
        cap = float(raw)
    except ValueError:
        return None
    return cap if cap > 0 else None


def check_cap(now: datetime, model: str, max_tokens: int, path: Path | None = None) -> str | None:
    """Return None when the call may proceed, else the reason it may not."""
    cap = read_cap()
    if cap is None:
        return f"{CAP_ENV} is not set to a positive number; live calls are disabled."
    today = _entries_on(_utc_day(now), log_path(path))
    if any(e.get("cost_usd") is None and e.get("response_model") for e in today):
        return "A call today has an unknown cost; live calls are disabled until it is priced."
    worst_case = max_output_cost(model, max_tokens)
    if worst_case is None:
        return f"No price for {model}; cannot check the spend cap."
    spent = sum(e.get("cost_usd") or 0.0 for e in today)
    if spent + worst_case > cap:
        return (f"Daily spend cap ${cap:.2f} would be exceeded: spent ${spent:.4f}, "
                f"this call could cost up to ${worst_case:.4f}.")
    return None
