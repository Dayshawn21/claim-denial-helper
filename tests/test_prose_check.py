from decimal import Decimal

import pytest

from backend.decision_context import load_case, load_policy
from backend.facts import render_facts
from backend.prose_check import allowed_values, check, extract

DEV_A = load_case("DEV-A")
DEV_B = load_case("DEV-B")
CRIT = next(c for c in load_policy() if c["criterion_id"] == "L39240.CI.1.c")
A_IDS = ["rec.conservative_care", "rec.pain.onset_date"]
B_IDS = ["rec.conservative_care"]
A_ALLOWED = allowed_values(DEV_A, CRIT, A_IDS)

# Prose returned by the live feature 4 runs (var/runs/DEV-A-20261205T031955Z.json and
# var/runs/DEV-B-20261205T032014Z.json), copied verbatim.
DEV_A_PROSE = (
    "The claim appears coded correctly for a single-level, one-sided lumbar transforaminal "
    "injection, and the diagnosis matches the documented disc-related radiculopathy. The "
    "record documents a pain onset date that, measured to the date of service, meets the "
    "policy's minimum pain duration. It also documents physical therapy and an "
    "anti-inflammatory medication, each lasting long enough to meet the policy minimum, with "
    "no meaningful improvement recorded at discharge. The other requirements also appear "
    "documented: concordant imaging and exam, a baseline pain and function score, "
    "fluoroscopic guidance with contrast, a home exercise program and no prior sessions, so "
    "the medical-necessity denial looks unsupported and should be appealed.")
DEV_B_PROSE = (
    "The claim appears correctly coded, and the record supports a radiculopathy diagnosis "
    "with concordant imaging, baseline pain and function scales, and pain lasting long "
    "enough. However, the record does not document any noninvasive conservative care, either "
    "a failure to respond to it or an inability to tolerate it, so the conservative care "
    "requirement cannot be shown. Obtain documentation of the patient's conservative care "
    "and its outcome before considering an appeal of this medical necessity denial.")


def test_stored_dev_prose_passes():
    assert check({"prose": DEV_A_PROSE}, A_ALLOWED)["passed"]
    assert check({"prose": DEV_B_PROSE}, allowed_values(DEV_B, CRIT, B_IDS))["passed"]


@pytest.mark.parametrize("case, ids", [(DEV_A, A_IDS), (DEV_B, B_IDS)])
def test_rendered_facts_pass_their_own_check(case, ids):
    facts = render_facts(case, CRIT, ids)
    texts = {f"fact[{i}]": f["text"] for i, f in enumerate(facts)}
    assert check(texts, allowed_values(case, CRIT, ids)) == {"passed": True, "mismatches": []}


@pytest.mark.parametrize("text, kind, written", [
    ("six months", "duration", "six months"), ("5 weeks", "duration", "5 weeks"),
    ("2026-07-07", "date", "2026-07-07"), ("July 7, 2026", "date", "July 7, 2026"),
    ("$700", "number", "$700"), ("three sessions", "number", "three"),
    ("L39241", "code", "L39241"),
])
def test_uncited_values_fail_with_their_kind(text, kind, written):
    result = check({"prose": f"Care lasted {text} here."}, A_ALLOWED)
    assert not result["passed"]
    assert result["mismatches"] == [{"where": "prose", "kind": kind, "text": written}]


@pytest.mark.parametrize("text", ["six weeks", "42 days", "2026-07-06", "July 6, 2026",
                                  "Jul 6 2026", "7/6/2026", "four (4) weeks", "L39240.CI.1.c",
                                  "NRS 8/10", "78 days"])
def test_cited_values_pass_in_any_format(text):
    assert check({"prose": f"The record shows {text}."}, A_ALLOWED)["passed"]


@pytest.mark.parametrize("text", ["one-sided", "no one", "the one criterion", "single-level",
                                  "twice daily", "half"])
def test_ordinary_words_are_not_numbers(text):
    assert extract(text) == []


def test_one_counts_inside_a_duration():
    assert extract("one week") == [(("duration", ("days", 7)), "one week")]


def test_extract_normalizes_each_kind():
    tokens = [tok for tok, _ in extract("On 2026-07-06, M51.16 at L4-L5 cost $1,650.50 (52%).")]
    assert tokens == [("date", "2026-07-06"), ("code", "M51.16"), ("code", "L4"),
                      ("code", "L5"), ("number", Decimal("1650.50")), ("number", Decimal(52))]


def test_amount_formats_compare_by_value():
    allowed = allowed_values(DEV_A, None, ["claim.lines"])
    assert check({"prose": "Billed 650 dollars, or $650.00."}, allowed)["passed"]


def test_mismatches_name_where_they_were_found():
    result = check({"fact[0]": "fine", "fact[1]": "lasted six months", "prose": "7 visits"},
                   A_ALLOWED)
    assert [(m["where"], m["text"]) for m in result["mismatches"]] == [
        ("fact[1]", "six months"), ("prose", "7")]


def test_invalid_calendar_date_is_not_a_date():
    assert [tok[0] for tok, _ in extract("2026-02-30")] == ["number", "number", "number"]


@pytest.mark.parametrize("text", ["six (99) weeks", "a month", "an hour", "a week"])
def test_conflicting_and_article_durations_fail(text):
    result = check({"prose": f"Therapy lasted {text}."}, A_ALLOWED)
    assert not result["passed"]
    assert {(m["kind"], m["text"]) for m in result["mismatches"]} == {("duration", text)}


@pytest.mark.parametrize("text", ["four (4) weeks", "six weeks", "twice a day"])
def test_agreeing_durations_and_frequencies_pass(text):
    assert check({"prose": f"Naproxen {text}."}, A_ALLOWED)["passed"]


def test_article_before_a_unit_is_a_duration():
    assert extract("a year") == [(("duration", ("years", 1)), "a year")]


def test_day_to_day_is_not_a_duration_but_a_month_still_is():
    assert check({"prose": "Pain limits activity on a day-to-day basis."}, A_ALLOWED)["passed"]
    for text in ("a month", "a-month", "a month-long course", "a week-long trial"):
        assert not check({"prose": f"It lasted {text}."}, A_ALLOWED)["passed"]


@pytest.mark.parametrize("text, value", [
    ("one hundred", 100), ("a hundred", 100), ("thirty-five", 35), ("thirty five", 35),
    ("two thousand", 2000), ("one hundred and five", 105), ("5 thousand", 5000),
    ("two thousand five hundred", 2500), ("Ninety-Nine", 99),
])
def test_a_run_of_number_words_is_one_quantity(text, value):
    assert extract(f"It took {text} visits.") == [(("number", Decimal(value)), text)]


@pytest.mark.parametrize("text, days", [
    ("thirty-five days", 35), ("one hundred days", 100), ("twenty-one weeks", 147),
    ("a hundred days", 100),
])
def test_a_run_of_number_words_is_one_duration_quantity(text, days):
    assert extract(text) == [(("duration", ("days", days)), text)]


@pytest.mark.parametrize("text, tokens", [
    ("six and seven", [("number", Decimal(6)), ("number", Decimal(7))]),
    ("two three-week courses", [("duration", ("days", 21)), ("number", Decimal(2))]),
])
def test_number_words_outside_a_quantity_stay_separate(text, tokens):
    assert [tok for tok, _ in extract(text)] == tokens


def test_unsupported_written_quantity_is_blocked():
    result = check({"prose": "The patient attended one hundred appointments."}, A_ALLOWED)
    assert result["mismatches"] == [{"where": "prose", "kind": "number", "text": "one hundred"}]


def test_written_quantity_matches_a_stored_number():
    assert check({"prose": "Billed six hundred fifty dollars."},
                 allowed_values(DEV_A, None, ["claim.lines"]))["passed"]
