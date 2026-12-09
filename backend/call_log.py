"""Append-only JSON Lines log of model calls, and the daily spend cap read from it."""

from __future__ import annotations

import json
import math
import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from backend.env import PROJECT_ROOT
from backend.pricing import max_call_cost

DEFAULT_LOG_PATH = PROJECT_ROOT / "var" / "model_calls.jsonl"
CAP_ENV = "CDH_DAILY_SPEND_CAP_USD"
LOG_ENV = "CDH_CALL_LOG"


def log_path(override: Path | None = None) -> Path:
    """Relative paths resolve against the project root, so the spend cap sees one
    log whatever the working directory is."""
    p = override or Path(os.environ.get(LOG_ENV) or DEFAULT_LOG_PATH)
    return p if p.is_absolute() else PROJECT_ROOT / p


@contextmanager
def exclusive(path: Path | None = None) -> Iterator[bool]:
    """Try, without waiting, to hold the lock for one log; yield whether it is held.

    A model call holds it from the cap check until its cost is logged, so two
    processes sharing a log cannot both spend the same remaining budget. The lock
    is the OS's, on `<log>.lock`, so it is released if the process dies.
    """
    p = log_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p.with_name(p.name + ".lock"), "a+b") as f:
        try:
            _lock(f)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            _unlock(f)


if os.name == "nt":
    import msvcrt

    def _lock(f) -> None:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)

    def _unlock(f) -> None:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _lock(f) -> None:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(f) -> None:
        fcntl.flock(f, fcntl.LOCK_UN)


class UnreadableLog(ValueError):
    """A log line that is not a JSON object with a string "ts"."""


def append(entry: dict, path: Path | None = None) -> None:
    p = log_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    # A write cut off mid-line leaves no trailing newline; start a fresh line so
    # this entry stays readable instead of being glued onto the broken one.
    starts_mid_line = False
    if p.exists() and p.stat().st_size > 0:
        with p.open("rb") as f:
            f.seek(-1, 2)
            starts_mid_line = f.read(1) != b"\n"
    with p.open("a", encoding="utf-8") as f:
        f.write(("\n" if starts_mid_line else "") + json.dumps(entry, sort_keys=True) + "\n")


def _entries_on(day: str, path: Path) -> list[dict]:
    """Entries logged on `day`. Raises UnreadableLog naming the first bad line."""
    if not path.exists():
        return []
    entries = []
    with path.open(encoding="utf-8") as f:
        for number, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                e = None
            if not isinstance(e, dict) or not isinstance(e.get("ts"), str):
                raise UnreadableLog(f"line {number}")
            entries.append(e)
    return [e for e in entries if e["ts"][:10] == day]


def _utc_day(now: datetime) -> str:
    return now.astimezone(timezone.utc).date().isoformat()


def _spent(entries: list[dict]) -> float:
    return sum(e.get("cost_usd") or 0.0 for e in entries)


def spent_today(now: datetime, path: Path | None = None) -> float:
    """What the log records as spent on `now`'s UTC day. Raises UnreadableLog."""
    return _spent(_entries_on(_utc_day(now), log_path(path)))


def read_cap() -> float | None:
    raw = os.environ.get(CAP_ENV, "").strip()
    try:
        cap = float(raw)
    except ValueError:
        return None
    # float() reads "inf" and "1e400" as infinity; an infinite cap admits every call.
    return cap if math.isfinite(cap) and cap > 0 else None


def check_cap(now: datetime, model: str, max_tokens: int, path: Path | None = None,
              *, input_bytes: int = 0) -> str | None:
    """Return None when the call may proceed, else the reason it may not.

    The worst case prices `input_bytes` (the request's UTF-8 size) as input tokens
    and `max_tokens` as output tokens."""
    cap = read_cap()
    if cap is None:
        return f"{CAP_ENV} is not set to a finite positive number; live calls are disabled."
    p = log_path(path)
    try:
        today = _entries_on(_utc_day(now), p)
    except UnreadableLog as e:
        return f"Call log {p} is unreadable at {e}; live calls are disabled until it is repaired."
    if any(e.get("cost_usd") is None and e.get("response_model") for e in today):
        return "A call today has an unknown cost; live calls are disabled until it is priced."
    worst_case = max_call_cost(model, input_bytes, max_tokens)
    if worst_case is None:
        return f"No price for {model}; cannot check the spend cap."
    spent = _spent(today)
    if spent + worst_case > cap:
        return (f"Daily spend cap ${cap:.2f} would be exceeded: spent ${spent:.4f}, "
                f"this call could cost up to ${worst_case:.4f}.")
    return None
