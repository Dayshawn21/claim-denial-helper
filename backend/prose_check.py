"""Block any number, date, duration or code in text that the cited stored values
do not contain. The allowed set comes from running the same extractor over the
stored values and the code-rendered facts, so format differences never mismatch."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from typing import TypedDict

from backend.decision_context import case_fields
from backend.facts import NUMBER_WORDS, render_facts

_TENS = {"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
         "ninety": 90}
_WORD_VALUES = {w: i for i, w in enumerate(NUMBER_WORDS)} | _TENS
_WORDS = "|".join(sorted(_WORD_VALUES, key=len, reverse=True))
_MONTHS = {m: i for i, m in enumerate(
    ("january", "february", "march", "april", "may", "june", "july", "august", "september",
     "october", "november", "december"), start=1)}
_MONTH_RE = "|".join([*_MONTHS, *(m[:3] for m in _MONTHS)])

_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_US = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
_LONG = re.compile(rf"\b({_MONTH_RE})\.? (\d{{1,2}}),? (\d{{4}})\b", re.IGNORECASE)
_DURATION = re.compile(
    rf"\b(\d+|{_WORDS}|an?)(?:\s*\((\d+)\))?[\s-]+(minute|hour|day|week|month|year)s?\b",
    re.IGNORECASE)
# "twice a day" is a frequency, not a duration of one day.
_FREQUENCY_BEFORE = re.compile(r"\b(?:once|twice|thrice|times)\s+$", re.IGNORECASE)
_CODE = re.compile(r"(?<![\w.])(?=[\w.]*[A-Za-z])(?=[\w.]*\d)[A-Za-z0-9]+(?:\.[A-Za-z0-9]+)*")
_NUMBER = re.compile(r"\$?\d[\d,]*(?:\.\d+)?%?")
# "one" is left out on purpose: "no one", "one-sided" and "the one criterion" are
# ordinary English. Inside a duration ("one week") it still counts.
_NUMBER_WORD = re.compile(rf"\b({'|'.join(w for w in _WORD_VALUES if w != 'one')})\b",
                          re.IGNORECASE)

Token = tuple[str, object]


class Mismatch(TypedDict):
    where: str
    kind: str
    text: str


class CheckResult(TypedDict):
    passed: bool
    mismatches: list[Mismatch]


def _date(y: str, m: int | str, d: str) -> str | None:
    try:
        return date(int(y), int(m), int(d)).isoformat()
    except ValueError:
        return None


def _quantity(q: str) -> int:
    if q.lower() in ("a", "an"):
        return 1
    return int(q) if q.isdigit() else _WORD_VALUES[q.lower()]


def _duration(q: str, unit: str) -> tuple[str, int]:
    n, unit = _quantity(q), unit.lower()
    if unit == "week":
        return ("days", n * 7)
    return (unit + "s", n)


def _sub(pattern: re.Pattern, text: str, found: list, make) -> str:
    def repl(m: re.Match) -> str:
        norm = make(m)
        if norm is None:
            return m.group(0)
        found.append((norm, m.group(0)))
        return " "
    return pattern.sub(repl, text)


def _durations(text: str, found: list) -> str:
    def repl(m: re.Match) -> str:
        quantity, repeat, unit = m[1], m[2], m[3]
        if quantity.lower() in ("a", "an") and (
                _FREQUENCY_BEFORE.search(m.string[:m.start()])
                # "a day-to-day basis"; only "-to-", so "a month-long course" still counts
                or m.string.startswith("-to-", m.end())):
            return m.group(0)
        found.append((("duration", _duration(quantity, unit)), m.group(0)))
        if repeat is not None and int(repeat) != _quantity(quantity):
            # "six (99) weeks": the bracketed number disagrees, so the pair can never
            # be a stored value. This token never matches and blocks the text.
            found.append((("duration", ("conflicting", m.group(0).lower())), m.group(0)))
        return " "
    return _DURATION.sub(repl, text)


def extract(text: str) -> list[tuple[Token, str]]:
    """Return ((kind, normalized), as_written) pairs in extraction order."""
    found: list[tuple[Token, str]] = []
    text = _sub(_ISO, text, found, lambda m: _tok("date", _date(*m.groups())))
    text = _sub(_US, text, found, lambda m: _tok("date", _date(m[3], m[1], m[2])))
    text = _sub(_LONG, text, found, lambda m: _tok(
        "date", _date(m[3], _month(m[1]), m[2])))
    text = _durations(text, found)
    for part in _CODE.findall(text):
        found += [(("code", p.upper()), p) for p in part.split("-") if p]
    text = _CODE.sub(" ", text)
    text = _sub(_NUMBER, text, found, lambda m: (
        "number", Decimal(m.group(0).strip("$%").replace(",", ""))))
    _sub(_NUMBER_WORD, text, found, lambda m: ("number", Decimal(_WORD_VALUES[m[1].lower()])))
    return found


def _tok(kind: str, norm: str | None) -> Token | None:
    return (kind, norm) if norm else None


def _month(name: str) -> int:
    name = name.lower()
    return _MONTHS.get(name) or next(i for m, i in _MONTHS.items() if m[:3] == name)


def _leaves(v) -> list[str]:
    if isinstance(v, dict):
        return [s for item in v.values() for s in _leaves(item)]
    if isinstance(v, list):
        return [s for item in v for s in _leaves(item)]
    return [] if v is None or isinstance(v, bool) else [str(v)]


def allowed_values(case: dict, criterion: dict | None, field_ids: list[str]) -> set[Token]:
    fields = case_fields(case)
    texts = [f["text"] for f in render_facts(case, criterion, field_ids)]
    for fid in field_ids:
        texts += _leaves(fields[fid].get("value")) + _leaves(fields[fid].get("source"))
    if criterion:
        texts += [criterion[k] for k in ("criterion_id", "document_id", "version", "section",
                                         "summary", "text")]
    return {tok for t in texts for tok, _ in extract(t)}


def check(texts: dict[str, str], allowed: set[Token]) -> CheckResult:
    mismatches = [Mismatch(where=where, kind=tok[0], text=written)
                  for where, text in texts.items()
                  for tok, written in extract(text or "") if tok not in allowed]
    return CheckResult(passed=not mismatches, mismatches=mismatches)
