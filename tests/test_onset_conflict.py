"""A pain onset whose source note is dated before that onset is unreliable: code flags it,
and the only valid decision is gather citing rec.pain.onset_date."""
import copy
import json

import pytest

from backend.decision import NO_DRAFT, decide, parse_decision, prompt_text
from backend.decision_context import (CASE_DIRS, build_context, case_fields, derived,
                                      load_case, load_codes, load_policy,
                                      onset_source_conflict)
from backend.facts import render_facts
from backend.llm import CallResult

HO_03 = load_case("HO-03", split="heldout")
HO_14 = load_case("HO-14", split="heldout")
CTX_03 = build_context(HO_03, load_policy(), load_codes())
CTX_14 = build_context(HO_14, load_policy(), load_codes())
ONSET = "rec.pain.onset_date"
PROSE = "The onset note conflicts with the onset it records, so ask for a corrected source."


def _answer(action, field_ids, criterion="L39240.CI.1.c"):
    return json.dumps({"action": action, "criterion_id": criterion,
                       "field_ids": field_ids, "prose": PROSE})


def test_ho_03_onset_is_flagged_with_its_source():
    assert CTX_03["onset_conflict"] == {
        "field_id": ONSET, "onset_date": "2026-07-20",
        "source_document": "Spine clinic intake note", "source_date": "2026-07-01"}
    pain = CTX_03["model_input"]["derived_by_code"]["pain_duration_days"]
    assert pain == {"value": None, "unreliable": [ONSET]}


def test_ho_14_note_dated_after_onset_is_not_flagged():
    assert CTX_14["onset_conflict"] is None
    assert CTX_14["model_input"]["derived_by_code"]["pain_duration_days"]["value"] == 64


def _all_cases():
    for split, folder in CASE_DIRS.items():
        for path in sorted(folder.glob("*.json")):
            yield split, path.stem


@pytest.mark.parametrize("split,case_id", [c for c in _all_cases() if c[1] != "HO-03"])
def test_no_other_seeded_case_is_flagged(split, case_id):
    assert onset_source_conflict(case_fields(load_case(case_id, split=split))) is None


def test_a_note_dated_the_day_of_onset_is_not_flagged():
    fields = copy.deepcopy(case_fields(HO_03))
    fields[ONSET]["source"]["date"] = "2026-07-20"
    assert onset_source_conflict(fields) is None
    assert derived(fields)["pain_duration_days"]["value"] == 64


def test_an_onset_without_a_source_date_is_not_flagged():
    fields = copy.deepcopy(case_fields(HO_03))
    del fields[ONSET]["source"]
    assert onset_source_conflict(fields) is None


def test_an_undocumented_onset_is_missing_not_unreliable():
    fields = copy.deepcopy(case_fields(HO_03))
    fields[ONSET].update(documented=False, value=None)
    assert onset_source_conflict(fields) is None
    assert derived(fields)["pain_duration_days"] == {"value": None, "missing": [ONSET]}


@pytest.mark.parametrize("action,field_ids", [
    ("appeal", ["rec.conservative_care", ONSET]),
    ("gather", ["rec.conservative_care"]),
    ("correct", [ONSET]),
])
def test_anything_but_gather_citing_the_onset_is_refused(action, field_ids):
    data, problem = parse_decision(_answer(action, field_ids), CTX_03)
    assert data is None
    assert "2026-07-20" in problem and "2026-07-01" in problem and "gather" in problem


def test_gather_citing_the_onset_parses():
    data, problem = parse_decision(_answer("gather", [ONSET]), CTX_03)
    assert problem is None and data["action"] == "gather"


def test_ho_14_appeal_still_parses():
    data, problem = parse_decision(_answer("appeal", ["rec.conservative_care", ONSET]), CTX_14)
    assert problem is None and data["action"] == "appeal"


def test_decide_gives_no_draft_for_an_appeal_on_an_unreliable_onset():
    def call(**_):
        return CallResult(outcome="completed", text=_answer("appeal", [ONSET]), reason=None,
                          log_entry={"cost_usd": 0.01})
    result = decide("HO-03", call=call, split="heldout")
    assert result["outcome"] == "no_decision" and result["reason"].startswith(NO_DRAFT)


def test_the_pain_fact_names_the_conflict():
    fact = render_facts(HO_03, None, [ONSET])[-1]
    assert fact["text"] == ("Pain duration on the date of service 2026-09-22: not computable, "
                            "Pain onset date 2026-07-20 comes from a Spine clinic intake note "
                            "dated 2026-07-01, before that onset.")


def test_the_prompt_explains_an_unreliable_date():
    text = prompt_text()
    assert "`unreliable`" in text and "the action is `gather`" in text


def test_a_saved_appeal_on_an_unreliable_onset_is_blocked_on_rebuild():
    from backend.review import build_review
    saved = {"case_id": "HO-03", "outcome": "decided", "action": "appeal",
             "criterion_id": "L39240.CI.1.c", "field_ids": ["rec.conservative_care", ONSET],
             "prose": PROSE, "reason": None, "call": None}
    review = build_review(saved, HO_03)
    assert review["status"] == "blocked" and "before that onset" in review["reason"]


def test_a_saved_gather_citing_the_onset_still_renders():
    from backend.review import build_review
    saved = {"case_id": "HO-03", "outcome": "decided", "action": "gather",
             "criterion_id": "L39240.CI.1.c", "field_ids": [ONSET],
             "prose": PROSE, "reason": None, "call": None}
    assert build_review(saved, HO_03)["status"] != "blocked"
