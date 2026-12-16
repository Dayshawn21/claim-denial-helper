import copy
import json
from datetime import date

import pytest

from backend.decision_context import (
    build_context, case_fields, derived, load_case, load_codes, load_policy, policy_in_effect,
)

POLICY = load_policy()
CODES = load_codes()
DEV_A = load_case("DEV-A")
DEV_B = load_case("DEV-B")


def ids(chunks):
    return {c["criterion_id"] for c in chunks}


def test_dev_a_date_of_service_gets_every_chunk():
    assert len(policy_in_effect(POLICY, date(2026, 9, 1))) == 12


def test_before_lcd_r5_only_the_article_is_in_effect():
    kept = ids(policy_in_effect(POLICY, date(2026, 1, 15)))
    assert kept and all(i.startswith("A58993.") for i in kept)


def test_chunk_with_past_end_date_is_dropped():
    ended = copy.deepcopy(POLICY[0])
    ended["end_date"] = "2026-08-31"
    assert policy_in_effect([ended], date(2026, 9, 1)) == []
    assert policy_in_effect([ended], date(2026, 8, 31)) == [ended]


def test_dev_a_durations_are_computed_by_code():
    d = derived(case_fields(DEV_A))
    assert d["pain_duration_days"]["value"] == 78
    assert [e["duration_days"] for e in d["conservative_care_duration_days"]["value"]] == [42, 42]


def test_dev_b_missing_care_is_null_with_the_missing_field():
    care = derived(case_fields(DEV_B))["conservative_care_duration_days"]
    assert care == {"value": None, "missing": ["rec.conservative_care"]}


@pytest.mark.parametrize("dropped", [["end_date"], ["start_date"], ["start_date", "end_date"]])
def test_care_entry_missing_a_date_names_it(dropped):
    fields = copy.deepcopy(case_fields(DEV_A))
    for key in dropped:
        del fields["rec.conservative_care"]["value"][0][key]
    entries = derived(fields)["conservative_care_duration_days"]["value"]
    assert entries[0] == {"modality": "Physical therapy, 2 visits per week",
                          "duration_days": None, "missing": dropped}
    assert entries[1] == {"modality": "Naproxen 500 mg twice daily", "duration_days": 42}


def test_undocumented_onset_is_not_guessed():
    fields = case_fields(DEV_A)
    fields["rec.pain.onset_date"] = {"label": "x", "documented": False, "value": None}
    assert derived(fields)["pain_duration_days"] == {"value": None, "missing": ["rec.pain.onset_date"]}


def coverage(case, chunks=POLICY):
    return build_context(case, chunks, CODES)["model_input"]["derived_by_code"]["icd10_coverage"]


def test_dev_a_diagnosis_is_on_the_covered_list():
    assert coverage(DEV_A) == {"value": [{"code": "M51.16", "covered": True}],
                               "computed_from": ["claim.icd10", "A58993.ICD.G1"]}


def test_uncovered_diagnosis_is_flagged_by_code():
    case = copy.deepcopy(DEV_A)
    case["claim"]["claim.icd10"]["value"] = ["M54.50", "M51.16"]
    assert coverage(case)["value"] == [{"code": "M54.50", "covered": False},
                                       {"code": "M51.16", "covered": True}]


def test_coverage_names_what_is_missing():
    case = copy.deepcopy(DEV_A)
    case["claim"]["claim.icd10"] = {"label": "x", "documented": False, "value": None}
    assert coverage(case) == {"value": None, "missing": ["claim.icd10"]}
    no_list = [c for c in POLICY if "covered_icd10" not in c]
    assert coverage(DEV_A, no_list) == {"value": None, "missing": ["policy.covered_icd10"]}


def test_allowed_ids_match_case_and_policy():
    ctx = build_context(DEV_A, POLICY, CODES)
    assert set(ctx["allowed_field_ids"]) == set(case_fields(DEV_A))
    assert set(ctx["allowed_criterion_ids"]) == ids(POLICY)
    assert ctx["has_lcd"] and ctx["date_of_service"] == date(2026, 9, 1)


def test_code_rule_criterion_is_allowed_when_the_case_has_that_code():
    case = copy.deepcopy(DEV_A)
    case["remit"]["remit.rarc"]["value"] = ["MA130", "ZZ9"]
    ctx = build_context(case, POLICY, CODES)
    assert "CODE.RARC.MA130" in ctx["allowed_criterion_ids"]
    meanings = {e["code"]: e["meaning"] for e in ctx["model_input"]["remit_codes"]}
    assert meanings["ZZ9"] == "not in code table"


def test_context_omits_contract_numbers_and_labels():
    text = json.dumps(build_context(DEV_A, POLICY, CODES)["model_input"])
    assert "contract_numbers" not in text and "03102" not in text
    assert "expected_action" not in text and "expected_field_ids" not in text


def test_no_lcd_before_its_effective_date():
    case = copy.deepcopy(DEV_A)
    case["claim"]["claim.date_of_service"]["value"] = "2026-01-15"
    ctx = build_context(case, POLICY, CODES)
    assert not ctx["has_lcd"]


@pytest.mark.parametrize("case_id", ["HO-01", "../heldout/HO-01", "NOPE", "dev-a"])
def test_only_dev_cases_load(case_id):
    with pytest.raises(ValueError):
        load_case(case_id)


HELDOUT_IDS = [f"HO-{n:02d}" for n in range(1, 14)]


def test_held_out_cases_load_only_when_asked_for_by_split():
    assert load_case("HO-01", split="heldout")["case_id"] == "HO-01"
    with pytest.raises(ValueError):
        load_case("DEV-A", split="heldout")
    with pytest.raises(ValueError):
        load_case("HO-01", split="test")


@pytest.mark.parametrize("case_id", HELDOUT_IDS)
def test_held_out_model_input_carries_no_label(case_id):
    case = load_case(case_id, split="heldout")
    text = json.dumps(build_context(case, POLICY, CODES)["model_input"])
    assert '"label": {' not in text and "expected_action" not in text
    assert case["label"]["note"] not in text


def test_onset_after_date_of_service_is_reversed_not_negative():
    fields = copy.deepcopy(case_fields(DEV_A))
    fields["rec.pain.onset_date"]["value"] = "2026-09-08"
    fields["rec.pain.onset_date"]["source"]["date"] = "2026-09-08"  # keep the note consistent
    assert derived(fields)["pain_duration_days"] == {
        "value": None, "reversed": ["rec.pain.onset_date", "claim.date_of_service"]}


def test_same_day_pain_duration_is_zero():
    fields = copy.deepcopy(case_fields(DEV_A))
    fields["rec.pain.onset_date"]["value"] = "2026-09-01"
    fields["rec.pain.onset_date"]["source"]["date"] = "2026-09-01"  # keep the note consistent
    assert derived(fields)["pain_duration_days"]["value"] == 0


def test_care_entry_ending_before_it_starts_is_reversed():
    fields = copy.deepcopy(case_fields(DEV_A))
    fields["rec.conservative_care"]["value"][0]["end_date"] = "2026-06-29"
    entries = derived(fields)["conservative_care_duration_days"]["value"]
    assert entries[0] == {"modality": "Physical therapy, 2 visits per week",
                          "duration_days": None, "reversed": ["start_date", "end_date"]}
    assert entries[1]["duration_days"] == 42
