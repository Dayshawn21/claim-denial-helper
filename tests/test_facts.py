import json
from pathlib import Path

import pytest

from backend.decision_context import DATA, case_fields, load_case, load_policy
from backend.facts import criterion_fact, duration_text, render_facts, render_value

DEV_A = load_case("DEV-A")
DEV_B = load_case("DEV-B")
CRIT = next(c for c in load_policy() if c["criterion_id"] == "L39240.CI.1.c")
ALL_CASES = sorted((DATA / "cases").glob("*/*.json"))


def test_dev_a_renders_criterion_care_entries_and_pain_duration():
    facts = render_facts(DEV_A, CRIT, ["rec.conservative_care", "rec.pain.onset_date"])
    refs = [f["ref"] for f in facts]
    assert refs == ["L39240.CI.1.c", "rec.conservative_care[0]", "rec.conservative_care[1]",
                    "rec.pain.onset_date", "derived.pain_duration_days"]
    assert facts[0]["text"].startswith("L39240 Covered Indications 1 (third requirement) "
                                       "(L39240.CI.1.c): Pain for at least 4 weeks")
    for care in facts[1:3]:
        assert "2026-07-06 to 2026-08-17 (42 days, six weeks)" in care["text"]
        assert "(Physical therapy discharge summary, 2026-08-17)" in care["text"]
    assert facts[3]["text"] == ("Pain onset date: 2026-06-15 "
                                "(Spine clinic intake note, 2026-07-01).")
    assert facts[4]["text"] == ("Pain duration on the date of service 2026-09-01: "
                                "78 days (onset 2026-06-15).")


def test_dev_b_missing_care_is_not_documented():
    facts = render_facts(DEV_B, CRIT, ["rec.conservative_care"])
    assert facts[1] == {"ref": "rec.conservative_care",
                        "text": "Noninvasive conservative care: not documented in the record."}
    assert len(facts) == 2


def test_ci6_fact_names_every_repeat_pathway():
    ci6 = next(c for c in load_policy() if c["criterion_id"] == "L39240.CI.6")
    text = criterion_fact(ci6)["text"]
    assert "50%" in text and "3 months" in text  # the first injection eased pain
    assert "ability to perform previously painful movements and ADLs" in text  # or function
    # The LCD's qualifiers stay: thresholds are minimums, the changed technique is
    # conditional, and the record must carry medical necessity as well as rationale.
    assert "minimum of consistent 50% improvement in pain" in text
    assert "at least 50% consistent improvement in the ability" in text
    assert "did not respond well to the first injection" in text  # not only a total failure
    assert "medication if appropriate" in text
    assert "rationale and medical necessity for the second ESI documented" in text
    assert "14 days" in text and "different approach" in text  # the first injection failed


def test_no_criterion_renders_no_criterion_sentence():
    facts = render_facts(DEV_A, None, ["remit.carc"])
    assert facts == [{"ref": "remit.carc", "text": "Claim adjustment reason code: 50."}]


def test_value_shapes_render_in_plain_words():
    ids = ["claim.lines", "remit.paid_amount", "rec.pain.baseline_scale",
           "rec.function.baseline_scale", "rec.prior_esi", "rec.imaging.report"]
    texts = [f["text"] for f in render_facts(DEV_A, None, ids)]
    assert texts[0] == "Claim lines: CPT 64483, 1 unit, modifier LT, billed $650.00."
    assert texts[1] == "Paid amount: $0.00."
    assert texts[2].startswith("Baseline pain scale: NRS 8 of 10 (")
    assert texts[3].startswith("Baseline function scale: ODI 52 percent (")
    assert texts[4] == "Prior ESI sessions in this region, past 12 months: sessions: 0."
    assert "concordant with exam: yes" in texts[5]


def test_pain_duration_not_computable_names_missing_dates():
    case = json.loads(json.dumps(DEV_A))
    case["record"]["rec.pain.onset_date"].update(documented=False, value=None)
    fact = render_facts(case, None, ["rec.pain.onset_date"])[-1]
    assert fact["text"] == ("Pain duration on the date of service 2026-09-01: "
                            "not computable, Pain onset date not documented.")


def test_care_entry_without_end_date_names_the_missing_date():
    case = json.loads(json.dumps(DEV_A))
    case["record"]["rec.conservative_care"]["value"][0]["end_date"] = None
    text = render_facts(case, None, ["rec.conservative_care"])[0]["text"]
    assert "duration not computable, end date not documented" in text


@pytest.mark.parametrize("days, text", [(42, "42 days, six weeks"), (78, "78 days"),
                                        (7, "7 days, one week"), (1, "1 day"),
                                        (168, "168 days, 24 weeks"), (0, "0 days")])
def test_duration_text(days, text):
    assert duration_text(days) == text


@pytest.mark.parametrize("days", [-7, -1])
def test_duration_text_refuses_a_negative_count(days):
    with pytest.raises(ValueError):
        duration_text(days)


def test_onset_after_date_of_service_renders_as_inconsistent():
    case = json.loads(json.dumps(DEV_A))
    case["record"]["rec.pain.onset_date"]["value"] = "2026-09-08"
    case["record"]["rec.pain.onset_date"]["source"]["date"] = "2026-09-08"
    fact = render_facts(case, None, ["rec.pain.onset_date"])[-1]
    assert fact["text"] == ("Pain duration on the date of service 2026-09-01: not computable, "
                            "Pain onset date 2026-09-08 is after Date of service 2026-09-01.")
    assert "week" not in fact["text"]


def test_care_entry_ending_before_it_starts_renders_as_inconsistent():
    case = json.loads(json.dumps(DEV_A))
    case["record"]["rec.conservative_care"]["value"][0]["end_date"] = "2026-06-29"
    text = render_facts(case, None, ["rec.conservative_care"])[0]["text"]
    assert ("2026-07-06 to 2026-06-29, duration not computable, "
            "end date is before start date") in text
    assert " days" not in text


@pytest.mark.parametrize("path", ALL_CASES, ids=lambda p: p.stem)
def test_every_field_of_every_seeded_case_renders(path: Path):
    # Shape coverage only: held-out cases are read as JSON, never sent to a model.
    case = json.loads(path.read_text(encoding="utf-8"))
    ids = list(case_fields(case))
    facts = render_facts(case, None, ids)
    assert all(f["text"] for f in facts)


@pytest.mark.parametrize("empty", [[], {}, ""])
def test_an_empty_value_renders_none_listed(empty):
    assert render_value(empty) == "none listed"
    assert render_value({"modality": "PT", "notes": empty}) == "modality: PT, notes: none listed"


def test_a_documented_empty_diagnosis_list_reads_none_listed():
    # A synthetic DEV-A whose claim lists no diagnosis codes. Never a held-out case.
    case = load_case("DEV-A")
    case["claim"]["claim.icd10"]["value"] = []
    facts = render_facts(case, None, ["claim.icd10"])
    assert facts == [{"ref": "claim.icd10", "text": "Diagnosis codes on claim: none listed."}]


def test_an_undocumented_field_still_reads_not_documented():
    case = load_case("DEV-A")
    case["claim"]["claim.icd10"].update(documented=False, value=None)
    assert render_facts(case, None, ["claim.icd10"])[0]["text"] == (
        "Diagnosis codes on claim: not documented in the record.")


def test_falsy_values_that_are_not_empty_still_render():
    assert render_value(0) == "0" and render_value(False) == "no"
    assert render_value(0.0) == "0.0"



def test_a_documented_empty_care_list_reads_none_listed():
    # An empty care list gets one "none listed" fact, not zero facts.
    case = load_case("DEV-A")
    case["record"]["rec.conservative_care"]["value"] = []
    facts = render_facts(case, None, ["rec.conservative_care"])
    assert [f["ref"] for f in facts] == ["rec.conservative_care"]
    assert facts[0]["text"].startswith("Noninvasive conservative care: none listed")
