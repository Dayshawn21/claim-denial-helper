"""Filing deadline for an Original Medicare first-level redetermination.

Pure Python, no model. The rule, as verified against the CMS Medicare Claims
Processing Manual (Pub. 100-04), Chapter 29, chapter rev. 12423 (issued 12-20-23):

  * §310.2 "Time Limit for Filing a Request for Redetermination" (Rev. 4278,
    effective 06-13-19), also stated in §220 and §240 and grounded in
    42 CFR 405.940-405.942:
      - A request must be filed "within 120 days of the date of receipt of the
        notice of initial determination (MSN or RA)".
      - Receipt "is presumed to be 5 days after the date of the MSN or RA unless
        there is evidence to the contrary".
      - "When the filing deadline for a redetermination ends on a Saturday,
        Sunday, legal holiday, or any other nonwork day, the contractor shall
        apply a rollover period that extends the filing deadline to the first
        working day after" it. (Manual example: a deadline on the Saturday
        before Columbus Day moves to the first working day after Columbus Day.)

Good-cause extensions (§240.1-240.5) are out of scope: they are a contractor
finding, not a calculation.

The function returns {"deadline", "steps"}, {"missing": [...]}, or
{"reversed": ["notice_date", "documented_receipt_date"]} when the documented
receipt date is before the notice date. It never guesses a date it was not given.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import TypedDict

PRESUMED_MAIL_DAYS = 5  # Ch. 29 §310.2
FILING_WINDOW_DAYS = 120  # Ch. 29 §310.2


class DeadlineResult(TypedDict):
    deadline: date
    steps: list[str]


class MissingResult(TypedDict):
    missing: list[str]


class ReversedResult(TypedDict):
    reversed: list[str]


# --- Federal holiday calendar (5 U.S.C. 6103), with observed dates ----------


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """n-th given weekday (Mon=0) of a month."""
    first = date(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    return first + timedelta(days=offset + 7 * (n - 1))


def _last_weekday(year: int, month: int, weekday: int) -> date:
    nxt = date(year + (month == 12), month % 12 + 1, 1)
    last = nxt - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def _observed(d: date) -> date:
    """Saturday holidays are observed Friday, Sunday holidays Monday."""
    if d.weekday() == 5:
        return d - timedelta(days=1)
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d


def federal_holidays(year: int) -> dict[date, str]:
    """Federal holidays whose actual or observed date falls in `year`.

    Both the calendar date and the observed weekday are returned, since either
    can be a nonwork day for the rollover rule. Inauguration Day (DC-area only)
    is not included.
    """
    out: dict[date, str] = {}

    def add_fixed(y: int, month: int, day: int, name: str) -> None:
        actual = date(y, month, day)
        obs = _observed(actual)
        for d, label in ((actual, name), (obs, f"{name} (observed)")):
            if d.year == year:
                out.setdefault(d, label)

    for y in (year, year + 1):  # New Year's on a Saturday is observed Dec 31
        add_fixed(y, 1, 1, "New Year's Day")
    if year >= 2021:
        add_fixed(year, 6, 19, "Juneteenth National Independence Day")
    add_fixed(year, 7, 4, "Independence Day")
    add_fixed(year, 11, 11, "Veterans Day")
    add_fixed(year, 12, 25, "Christmas Day")

    out[_nth_weekday(year, 1, 0, 3)] = "Birthday of Martin Luther King, Jr."
    out[_nth_weekday(year, 2, 0, 3)] = "Washington's Birthday"
    out[_last_weekday(year, 5, 0)] = "Memorial Day"
    out[_nth_weekday(year, 9, 0, 1)] = "Labor Day"
    out[_nth_weekday(year, 10, 0, 2)] = "Columbus Day"
    out[_nth_weekday(year, 11, 3, 4)] = "Thanksgiving Day"
    return out


def nonwork_reason(d: date) -> str | None:
    if d.weekday() == 5:
        return "Saturday"
    if d.weekday() == 6:
        return "Sunday"
    return federal_holidays(d.year).get(d)


# --- Deadline -----------------------------------------------------------------


def _fmt(d: date) -> str:
    return f"{d.isoformat()} ({d.strftime('%A')})"


def redetermination_deadline(
    notice_date: date | None,
    documented_receipt_date: date | None = None,
) -> DeadlineResult | MissingResult | ReversedResult:
    """Compute the first-level redetermination filing deadline.

    notice_date: date printed on the MSN or RA (initial determination notice).
    documented_receipt_date: date of actual receipt, only when there is
        documented evidence of it. When given, it replaces the presumed date.
    """
    steps: list[str] = []

    if documented_receipt_date is not None:
        if notice_date is not None and documented_receipt_date < notice_date:
            # Not computable rather than an error: a review is built after a paid call.
            return {"reversed": ["notice_date", "documented_receipt_date"]}
        receipt = documented_receipt_date
        if notice_date is not None:
            steps.append(f"Notice dated {_fmt(notice_date)}.")
        steps.append(
            f"Received {_fmt(receipt)}, per documented evidence of actual receipt "
            "(rebuts the 5-day presumption, Ch. 29 §310.2)."
        )
    elif notice_date is not None:
        receipt = notice_date + timedelta(days=PRESUMED_MAIL_DAYS)
        steps.append(f"Notice dated {_fmt(notice_date)}.")
        steps.append(
            f"Presumed received {_fmt(receipt)}: notice date + "
            f"{PRESUMED_MAIL_DAYS} calendar days (Ch. 29 §310.2)."
        )
    else:
        return {"missing": ["notice_date", "documented_receipt_date"]}

    day_120 = receipt + timedelta(days=FILING_WINDOW_DAYS)
    steps.append(
        f"Day {FILING_WINDOW_DAYS} after receipt is {_fmt(day_120)} (Ch. 29 §310.2)."
    )

    deadline = day_120
    while (reason := nonwork_reason(deadline)) is not None:
        steps.append(f"{_fmt(deadline)} is a nonwork day: {reason}.")
        deadline += timedelta(days=1)
    if deadline != day_120:
        steps.append(
            f"Rolled forward to the first working day, {_fmt(deadline)} "
            "(Ch. 29 §310.2 rollover)."
        )

    steps.append(f"Deadline: {_fmt(deadline)}.")
    return {"deadline": deadline, "steps": steps}
