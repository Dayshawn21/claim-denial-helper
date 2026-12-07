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

_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
         "eighty": 80, "ninety": 90}
_MAGNITUDES = {"hundred": 100, "thousand": 1000, "million": 1000000}
_WORD_VALUES = {w: i for i, w in enumerate(NUMBER_WORDS)} | _TENS | _MAGNITUDES


def _alt(words) -> str:
    return "|".join(sorted(words, key=len, reverse=True))


# A written quantity is read whole: "thirty-five", "one hundred and five", "a hundred",
# "5 thousand". Words only join where English joins them (tens then a digit word,
# anything then a magnitude, a magnitude then "and"), so "six and seven" and
# "two three-week courses" stay separate numbers.
_SMALL = (rf"(?:(?:{_alt(_TENS)})[\s-]+(?:{_alt(NUMBER_WORDS[1:10])})"
          rf"|{_alt([*NUMBER_WORDS, *_TENS])})\b")
_MAG = rf"(?:[\s-]+(?:{_alt(_MAGNITUDES)})\b)+"
_AFTER_MAG = r"(?:(?:(?<=hundred)|(?<=thousand)|(?<=million))\s+and\s+|[\s-]+)"
_QUANTITY = (rf"(?:(?:{_SMALL}|an?\b|\d+\b){_MAG}(?:{_AFTER_MAG}{_SMALL}(?:{_MAG})?)*"
             rf"|{_SMALL})")
_MONTHS = {m: i for i, m in enumerate(
    ("january", "february", "march", "april", "may", "june", "july", "august", "september",
     "october", "november", "december"), start=1)}
_MONTH_RE = "|".join([*_MONTHS, *(m[:3] for m in _MONTHS)])

_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_US = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
_LONG = re.compile(rf"\b({_MONTH_RE})\.? (\d{{1,2}}),? (\d{{4}})\b", re.IGNORECASE)
_DURATION = re.compile(
    rf"\b({_QUANTITY}|\d+|an?)(?:\s*\((\d+)\))?[\s-]+(minute|hour|day|week|month|year)s?\b",
    re.IGNORECASE)
# "twice a day" is a frequency, not a duration of one day.
_FREQUENCY_BEFORE = re.compile(r"\b(?:once|twice|thrice|times)\s+$", re.IGNORECASE)
_CODE = re.compile(r"(?<![\w.])(?=[\w.]*[A-Za-z])(?=[\w.]*\d)[A-Za-z0-9]+(?:\.[A-Za-z0-9]+)*")
_NUMBER = re.compile(r"\$?\d[\d,]*(?:\.\d+)?%?")
# A lone "one" is left out on purpose: "no one", "one-sided" and "the one criterion" are
# ordinary English. Inside a duration ("one week") or a longer quantity it still counts.
_NUMBER_WORD = re.compile(rf"\b{_QUANTITY}", re.IGNORECASE)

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
    """The value of a written quantity: digits, an article, or a run of number words."""
    total = current = 0
    for word in re.split(r"[\s-]+", q.lower()):
        if word == "and":
            continue
        if word in ("a", "an"):
            current += 1
        elif word.isdigit():
            current += int(word)
        elif word == "hundred":
            current = (current or 1) * 100
        elif word in _MAGNITUDES:
            total, current = total + (current or 1) * _MAGNITUDES[word], 0
        else:
            current += _WORD_VALUES[word]
    return total + current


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
    # Written quantities before bare digits, so "5 thousand" is read whole.
    text = _sub(_NUMBER_WORD, text, found, lambda m: None if m[0].lower() == "one" else (
        "number", Decimal(_quantity(m[0]))))
    _sub(_NUMBER, text, found, lambda m: (
        "number", Decimal(m.group(0).strip("$%").replace(",", ""))))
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
