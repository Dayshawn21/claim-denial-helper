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


def test_rendered_ci6_fact_passes_its_own_check():
    ci6 = next(c for c in load_policy() if c["criterion_id"] == "L39240.CI.6")
    facts = render_facts(DEV_A, ci6, [])
    texts = {f"fact[{i}]": f["text"] for i, f in enumerate(facts)}
    assert check(texts, allowed_values(DEV_A, ci6, [])) == {"passed": True, "mismatches": []}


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


F18_ALLOWED = allowed_values(DEV_A, CRIT, [
    "rec.conservative_care", "rec.pain.onset_date", "claim.date_of_service",
    "rec.pain.baseline_scale"])


@pytest.mark.parametrize("text, written", [
    ("Pain began on June 8.", "June 8"), ("Pain started 8/1.", "8/1")])
def test_a_date_without_a_year_must_be_cited(text, written):
    result = check({"prose": text}, F18_ALLOWED)
    assert result["mismatches"] == [{"where": "prose", "kind": "date", "text": written}]


@pytest.mark.parametrize("text", ["June 15", "Jun 15th", "Jun. 15", "6/15"])
def test_a_cited_date_passes_without_its_year(text):
    assert extract(text)[0][0] == ("date", "--06-15")
    assert check({"prose": f"Pain began on {text}."}, F18_ALLOWED)["passed"]


@pytest.mark.parametrize("text", ["NRS 8/10 at discharge", "8 out of 10 at discharge"])
def test_a_cited_ratio_passes_in_either_form(text):
    assert check({"prose": f"Pain was {text}."}, A_ALLOWED)["passed"]


def test_a_full_slash_date_is_still_one_date():
    assert extract("8/1/2026") == [(("date", "2026-08-01"), "8/1/2026")]


def test_an_invalid_month_day_is_not_a_date():
    assert [tok[0] for tok, _ in extract("2/30")] == ["number", "number"]


def test_written_quantity_matches_a_stored_number():
    assert check({"prose": "Billed six hundred fifty dollars."},
                 allowed_values(DEV_A, None, ["claim.lines"]))["passed"]


@pytest.mark.parametrize("phrase", [
    "one and a half months", "half a month", "six weeks and a half", "a fortnight",
    "a few weeks", "several months", "a couple of weeks", "1.5 months"])
def test_an_inexact_duration_must_be_cited(phrase):
    result = check({"prose": f"Physical therapy lasted {phrase}."}, F18_ALLOWED)
    assert result["mismatches"] == [{"where": "prose", "kind": "duration", "text": phrase}]


def test_a_trailing_fraction_is_one_inexact_duration():
    assert extract("six weeks and a half") == [
        (("duration", ("inexact", "six weeks and a half")), "six weeks and a half")]


@pytest.mark.parametrize("text", [
    "twice a day", "a day-to-day basis", "a month-long course",
    "the first quarter of the year", "half of the visits", "a few of the sessions"])
def test_ordinary_phrases_are_not_inexact_durations(text):
    assert not [tok for tok, _ in extract(text) if tok[0] == "duration"
                and tok[1][0] == "inexact"]


def test_a_cited_inexact_duration_passes():
    crit = {**CRIT, "summary": "Pain has lasted several months."}
    assert check({"prose": "Pain lasted several months."},
                 allowed_values(DEV_A, crit, []))["passed"]


@pytest.mark.parametrize("text, written", [
    ("Pain began August 10.", "August 10"), ("Pain began on Aug 10th.", "Aug 10th")])
def test_a_cited_ratio_does_not_allow_a_matching_date(text, written):
    # F-18 repair: the cited "NRS 8/10 at discharge" is a ratio, not a cited August 10.
    result = check({"prose": text}, F18_ALLOWED)
    assert result["mismatches"] == [{"where": "prose", "kind": "date", "text": written}]


def test_a_cited_strength_ratio_does_not_allow_april_5():
    allowed = allowed_values(DEV_A, CRIT, ["rec.exam.findings"])
    assert check({"prose": "Strength was 4/5."}, allowed)["passed"]
    result = check({"prose": "Seen on April 5."}, allowed)
    assert result["mismatches"] == [{"where": "prose", "kind": "date", "text": "April 5"}]


@pytest.mark.parametrize("text", ["NRS 8/10 at discharge", "8 out of 10 at discharge",
                                  "June 15", "6/15"])
def test_ratios_and_cited_dates_still_pass_on_the_f18_citation(text):
    assert check({"prose": f"Noted {text}."}, F18_ALLOWED)["passed"]
