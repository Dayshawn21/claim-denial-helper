from datetime import date

from backend.deadline import federal_holidays, redetermination_deadline


def test_1_notice_date_only_sunday_rolls_to_monday():
    r = redetermination_deadline(notice_date=date(2026, 3, 2))
    assert r["deadline"] == date(2026, 7, 6)
    text = "\n".join(r["steps"])
    assert "Presumed received 2026-03-07" in text
    assert "2026-07-05 (Sunday)" in text
    assert "2026-07-06 (Monday)" in text


def test_2_documented_later_receipt_wins():
    # Presumed receipt would be 2026-03-07; documented receipt is 2026-03-10.
    r = redetermination_deadline(
        notice_date=date(2026, 3, 2), documented_receipt_date=date(2026, 3, 10)
    )
    assert r["deadline"] == date(2026, 7, 8)  # Wednesday, no rollover
    assert not any("Presumed" in s for s in r["steps"])
    assert any("documented evidence" in s for s in r["steps"])


def test_3_observed_federal_holiday_rolls_forward():
    # July 4, 2026 is a Saturday, so Independence Day is observed Friday July 3.
    assert federal_holidays(2026)[date(2026, 7, 3)] == "Independence Day (observed)"
    # Notice 2026-02-28 -> presumed receipt 2026-03-05 -> day 120 = Fri 2026-07-03.
    r = redetermination_deadline(notice_date=date(2026, 2, 28))
    assert r["deadline"] == date(2026, 7, 6)  # skips observed holiday + weekend
    assert any("Independence Day (observed)" in s for s in r["steps"])


def test_4a_saturday_rolls_to_monday():
    # Notice 2026-04-12 -> receipt 2026-04-17 -> day 120 = Sat 2026-08-15.
    r = redetermination_deadline(notice_date=date(2026, 4, 12))
    assert r["deadline"] == date(2026, 8, 17)


def test_4b_saturday_before_columbus_day_rolls_to_tuesday():
    # The manual's own example (Ch. 29 §310.2). Columbus Day 2026 is Mon Oct 12.
    # Notice 2026-06-07 -> receipt 2026-06-12 -> day 120 = Sat 2026-10-10.
    r = redetermination_deadline(notice_date=date(2026, 6, 7))
    assert r["deadline"] == date(2026, 10, 13)
    assert any("Columbus Day" in s for s in r["steps"])


def test_5_no_dates_returns_missing_not_deadline():
    r = redetermination_deadline(notice_date=None, documented_receipt_date=None)
    assert "deadline" not in r
    assert r["missing"] == ["notice_date", "documented_receipt_date"]

def test_6_observed_new_year_rolls_across_year_boundary():
    # New Year's Day 2028 is a Saturday, so it's observed Fri 2027-12-31.
    # Notice 2027-08-28 -> receipt 2027-09-02 -> day 120 = Fri 2027-12-31 -> Mon 2028-01-03.
    r = redetermination_deadline(notice_date=date(2027, 8, 28))
    assert r["deadline"] == date(2028, 1, 3)
    assert any("New Year's Day (observed)" in s for s in r["steps"])


def test_7_receipt_before_notice_is_not_computable_not_an_error():
    # F-29: a documented receipt earlier than the notice is reported, never raised.
    r = redetermination_deadline(notice_date=date(2026, 9, 21),
                                 documented_receipt_date=date(2026, 9, 1))
    assert "deadline" not in r
    assert r["reversed"] == ["notice_date", "documented_receipt_date"]
