import json
from datetime import date

import pytest

from backend.deadline import redetermination_deadline
from backend.decision import Decision
from backend.decision_context import load_case
from backend.review import approve, build_review, case_deadline, export, find_criterion

DEV_A = load_case("DEV-A")
DEV_B = load_case("DEV-B")
A_PROSE = "The record documents failed conservative care for the required time."
B_PROSE = "The record does not document conservative care, so obtain it first."


def decided(case_id, action, field_ids, prose, criterion="L39240.CI.1.c"):
    return Decision(case_id=case_id, outcome="decided", action=action, criterion_id=criterion,
                    field_ids=field_ids, prose=prose, reason=None, call=None)


def dev_a_review():
    return build_review(decided("DEV-A", "appeal", ["rec.conservative_care",
                                                    "rec.pain.onset_date"], A_PROSE), DEV_A)


def texts(review):
    return [f["text"] for f in review["facts"]]


def test_dev_a_appeal_gives_a_passing_draft_with_deadline():
    review = dev_a_review()
    assert (review["status"], review["outcome"]) == ("draft", "appeal_draft")
    assert review["check"] == {"passed": True, "mismatches": []}
    assert review["deadline"] == redetermination_deadline(date(2026, 9, 21))
    assert review["question"] is None and len(review["facts"]) == 5


def test_dev_b_gather_asks_for_the_missing_documentation():
    review = build_review(decided("DEV-B", "gather", ["rec.conservative_care"], B_PROSE), DEV_B)
    assert review["outcome"] == "documentation_question"
    assert review["question"] == (
        "Please provide documentation of Noninvasive conservative care for L39240.CI.1.c: "
        "Pain for at least 4 weeks, plus 4 weeks of failed conservative care or documented "
        "intolerance of it.")


def test_correct_action_gives_a_correction_note_with_a_code_rule():
    review = build_review(decided("DEV-A", "correct", ["remit.rarc"], "Fix and resubmit.",
                                  criterion="CODE.RARC.MA130"), DEV_A)
    assert review["outcome"] == "correction_note"
    assert texts(review)[0].startswith("RARC MA130 (CODE.RARC.MA130): The claim is unprocessable")


def test_prose_with_an_uncited_number_is_blocked():
    review = build_review(decided("DEV-A", "appeal", ["rec.conservative_care"],
                                  "Therapy lasted 8 weeks."), DEV_A)
    assert (review["status"], review["outcome"]) == ("blocked", "blocked")
    assert review["check"]["mismatches"] == [
        {"where": "prose", "kind": "duration", "text": "8 weeks"}]


def test_no_decision_gives_no_draft_with_the_reason():
    reason = "No draft generated: refused: policy"
    review = build_review(Decision(case_id="DEV-A", outcome="no_decision", action=None,
                                   criterion_id=None, field_ids=None, prose=None, reason=reason,
                                   call=None), DEV_A)
    assert (review["status"], review["outcome"], review["reason"]) == (
        "no_draft", "no_draft", reason)
    assert review["facts"] == [] and review["check"] is None
    with pytest.raises(ValueError):
        approve(review, DEV_A, facts=[], prose="")


def test_regression_six_weeks_to_six_months_blocks_approval_and_shows_mismatch():
    review = dev_a_review()
    i = next(i for i, t in enumerate(texts(review)) if "six weeks" in t)
    edited = texts(review)
    edited[i] = edited[i].replace("six weeks", "six months")
    result = approve(review, DEV_A, facts=edited, prose=review["prose"])
    assert result["status"] == "blocked"
    assert result["check"]["mismatches"] == [
        {"where": f"fact[{i}]", "kind": "duration", "text": "six months"}]
    assert texts(result) == texts(review)


def test_blocked_edit_can_be_fixed_and_approved():
    review = dev_a_review()
    blocked = approve(review, DEV_A, facts=texts(review), prose="It lasted six months.")
    assert blocked["status"] == "blocked"
    assert approve(blocked, DEV_A, facts=texts(review), prose="Fixed.")["status"] == "approved"


def test_unchanged_approval_exports_every_fact():
    review = dev_a_review()
    approved = approve(review, DEV_A, facts=texts(review), prose=review["prose"])
    assert approved["status"] == "approved"
    result = export(approved, DEV_A)
    assert result["status"] == "exported"
    assert all(t in result["text"] for t in texts(review))
    assert result["text"].startswith("Recommended action: appeal")
    assert result["text"].endswith("Redetermination deadline: "
                                   f"{review['deadline']['deadline'].isoformat()}")


def test_export_rechecks_text_altered_after_approval():
    review = dev_a_review()
    approved = approve(review, DEV_A, facts=texts(review), prose=review["prose"])
    approved["facts"][1]["text"] = approved["facts"][1]["text"].replace("42 days", "90 days")
    result = export(approved, DEV_A)
    assert result["status"] == "blocked"
    assert result["check"]["mismatches"][0]["text"] == "90 days"


def test_export_refuses_a_review_that_is_not_approved():
    assert export(dev_a_review(), DEV_A)["status"] == "refused"


def test_unknown_criterion_id_raises():
    with pytest.raises(ValueError):
        find_criterion("NOPE.1")


def test_appeal_without_criterion_is_blocked_and_cannot_be_approved():
    review = build_review(decided("DEV-A", "appeal", ["rec.conservative_care"], A_PROSE,
                                  criterion=None), DEV_A)
    assert (review["status"], review["outcome"]) == ("blocked", "blocked")
    assert review["reason"] == "No draft generated: an appeal must cite a policy criterion"
    assert review["facts"] == []
    with pytest.raises(ValueError):
        approve(review, DEV_A, facts=[], prose=A_PROSE)


@pytest.mark.parametrize("prose", ["Therapy lasted six (99) weeks.", "Therapy lasted a month.",
                                   "Therapy lasted an hour.", "Therapy lasted a week."])
def test_unsupported_durations_block_approval(prose):
    review = dev_a_review()
    result = approve(review, DEV_A, facts=texts(review), prose=prose)
    assert result["status"] == "blocked"
    assert [m["kind"] for m in result["check"]["mismatches"]] == ["duration"]


@pytest.mark.parametrize("prose", ["Therapy lasted six (99) weeks.", "Therapy lasted a month."])
def test_unsupported_durations_block_export_after_approval(prose):
    approved = approve(dev_a_review(), DEV_A, facts=texts(dev_a_review()), prose=A_PROSE)
    assert approved["status"] == "approved"
    approved["prose"] = prose
    assert export(approved, DEV_A)["status"] == "blocked"


def test_appeal_on_a_code_rule_is_blocked():
    review = build_review(decided("DEV-A", "appeal", ["remit.rarc"], A_PROSE,
                                  criterion="CODE.RARC.MA130"), DEV_A)
    assert (review["status"], review["outcome"]) == ("blocked", "blocked")
    assert review["reason"] == "No draft generated: an appeal cannot rest on a code rule"


def _dev_a_with_ma130():
    case = json.loads(json.dumps(DEV_A))
    case["remit"]["remit.rarc"]["value"] = ["N115", "MA130"]
    return case


def test_appeal_on_a_valid_lcd_criterion_is_blocked_when_the_remit_has_no_appeal_rights():
    review = build_review(decided("DEV-A", "appeal", ["rec.conservative_care",
                                                      "rec.pain.onset_date"], A_PROSE),
                          _dev_a_with_ma130())
    assert (review["status"], review["outcome"]) == ("blocked", "blocked")
    assert review["reason"] == (
        "No draft generated: the remittance says the claim has no appeal rights (MA130)")
    assert review["facts"] == [] and review["check"] is None


def test_correct_and_gather_still_draft_when_the_remit_has_no_appeal_rights():
    case = _dev_a_with_ma130()
    correct = build_review(decided("DEV-A", "correct", ["remit.rarc"], "Fix and resubmit.",
                                   criterion="CODE.RARC.MA130"), case)
    gather = build_review(decided("DEV-A", "gather", ["rec.conservative_care"], A_PROSE), case)
    assert correct["outcome"] == "correction_note"
    assert gather["outcome"] == "documentation_question"


HUNDRED = "The patient attended one hundred appointments."


def test_unsupported_written_quantity_is_blocked_at_draft_approval_and_export():
    draft = build_review(decided("DEV-A", "appeal", ["rec.conservative_care",
                                                     "rec.pain.onset_date"], HUNDRED), DEV_A)
    assert draft["outcome"] == "blocked"
    review = dev_a_review()
    edited = approve(review, DEV_A, facts=texts(review), prose=HUNDRED)
    assert edited["status"] == "blocked" and edited["prose"] == A_PROSE
    approved = approve(review, DEV_A, facts=texts(review), prose=A_PROSE)
    assert export({**approved, "prose": HUNDRED}, DEV_A)["status"] == "blocked"


def _saved(review):
    """A review as a saved run holds it: through JSON the way save_run writes it."""
    return json.loads(json.dumps(review, default=date.isoformat))


def _approved(review, case):
    return approve(review, case, facts=texts(review), prose=review["prose"])


def test_saved_review_exports_the_same_text_as_a_fresh_one():
    fresh = dev_a_review()
    saved = _saved(fresh)
    assert isinstance(saved["deadline"]["deadline"], str)
    out = export(_approved(saved, DEV_A), DEV_A)
    assert out["status"] == "exported"
    assert out["text"] == export(_approved(fresh, DEV_A), DEV_A)["text"]
    assert out["text"].endswith("Redetermination deadline: 2027-01-25")


def test_saved_review_without_a_deadline_exports_the_missing_line():
    case = json.loads(json.dumps(DEV_A))
    case["remit"]["remit.notice_date"]["documented"] = False
    saved = _saved(build_review(decided("DEV-A", "appeal", ["rec.conservative_care",
                                                            "rec.pain.onset_date"], A_PROSE),
                                case))
    out = export(_approved(saved, case), case)
    assert out["text"].endswith("Redetermination deadline: not computable, missing "
                                + ", ".join(saved["deadline"]["missing"]))


def test_stored_deadline_that_is_not_a_date_is_refused_at_export():
    saved = _saved(dev_a_review())
    saved["deadline"]["deadline"] = "next Tuesday"
    with pytest.raises(ValueError):
        export(_approved(saved, DEV_A), DEV_A)


@pytest.mark.parametrize("field_ids", [[], "rec.conservative_care", {"rec.pain.onset_date": 1}])
def test_decided_run_without_a_cited_field_list_is_blocked(field_ids):
    # F-35: a saved run is imported as is; the parser's rule must hold on rebuild too.
    review = build_review(decided("DEV-A", "appeal", field_ids, A_PROSE), DEV_A)
    assert review["status"] == "blocked" and review["outcome"] == "blocked"
    assert review["reason"] == "No draft generated: no field ids were cited"
    assert review["facts"] == [] and review["check"] is None
    assert review["field_ids"] == []  # the review screen only reads a list of strings


def _reversed_receipt_case():
    # F-29: a synthetic DEV-A whose documented receipt date is before the notice date.
    case = json.loads(json.dumps(DEV_A))
    case["remit"]["remit.documented_receipt_date"].update(documented=True, value="2026-09-01")
    return case


def test_receipt_before_notice_still_builds_and_exports_a_review():
    case = _reversed_receipt_case()
    review = build_review(decided("DEV-A", "appeal", ["rec.conservative_care",
                                                      "rec.pain.onset_date"], A_PROSE), case)
    assert review["outcome"] == "appeal_draft"
    assert review["deadline"] == {"reversed": ["notice_date", "documented_receipt_date"]}
    out = export(_approved(_saved(review), case), case)
    assert out["text"].endswith("Redetermination deadline: not computable, "
                                "documented receipt date is before the notice date")


def _no_appeal_case():
    # A synthetic DEV-A whose remittance lists MA130: no appeal rights. Never a held-out case.
    case = json.loads(json.dumps(DEV_A))
    case["remit"]["remit.rarc"]["value"] = ["N115", "MA130"]
    return case


def test_no_appeal_remittance_has_no_redetermination_deadline():
    # The notice date is documented; MA130 still rules out any deadline.
    case = _no_appeal_case()
    assert case_deadline(case) == {"no_appeal": ["MA130"]}
    review = build_review(decided("DEV-A", "correct", ["remit.rarc"], "Fix and resubmit.",
                                  criterion="CODE.RARC.MA130"), case)
    assert review["outcome"] == "correction_note"
    assert review["deadline"] == {"no_appeal": ["MA130"]}


def test_no_appeal_review_exports_the_no_deadline_line():
    case = _no_appeal_case()
    review = build_review(decided("DEV-A", "correct", ["remit.rarc"], "Fix and resubmit.",
                                  criterion="CODE.RARC.MA130"), case)
    out = export(_approved(_saved(review), case), case)
    assert out["text"].endswith("Redetermination deadline: none, the remittance says the "
                                "claim has no appeal rights (MA130)")


def test_old_saved_review_with_a_date_exports_no_deadline_on_a_no_appeal_remittance():
    # A review saved before the no-appeal rule still holds the date it computed then.
    case = _no_appeal_case()
    saved = _saved(build_review(decided("DEV-A", "correct", ["remit.rarc"], "Fix and resubmit.",
                                        criterion="CODE.RARC.MA130"), case))
    saved["deadline"] = {"deadline": "2027-03-22", "steps": ["Deadline: 2027-03-22."]}
    out = export(_approved(saved, case), case)
    assert out["text"].endswith("Redetermination deadline: none, the remittance says the "
                                "claim has no appeal rights (MA130)")
    assert "2027-03-22" not in out["text"]


CI_1_C = ("L39240.CI.1.c: Pain for at least 4 weeks, plus 4 weeks of failed conservative "
          "care or documented intolerance of it.")


def test_gather_on_a_documented_field_does_not_ask_for_it_again():
    review = build_review(decided("DEV-A", "gather", ["rec.conservative_care"],
                                  "The record may not show enough failed care."), DEV_A)
    assert review["outcome"] == "documentation_question" and review["check"]["passed"]
    assert review["question"] == ("Already on file: Noninvasive conservative care. "
                                  "Please provide any additional documentation for " + CI_1_C)


def test_gather_on_a_code_not_in_the_table_asks_to_confirm_it():
    # A synthetic DEV-A whose CARC is not in the code table. Never a held-out case.
    case = json.loads(json.dumps(DEV_A))
    case["remit"]["remit.carc"]["value"] = "P99"
    review = build_review(decided("DEV-A", "gather", ["remit.carc"],
                                  "Confirm the reason code first.", criterion=None), case)
    assert review["outcome"] == "documentation_question" and review["check"]["passed"]
    assert review["question"] == (
        "Claim adjustment reason code P99 is not in the code table. Please confirm with the "
        "Medicare contractor what it means before deciding to appeal or correct.")


def test_gather_on_a_known_documented_code_asks_what_is_still_needed():
    review = build_review(decided("DEV-A", "gather", ["remit.carc"],
                                  "Confirm the denial reason first.", criterion=None), DEV_A)
    assert review["question"] == (
        "Already on file: Claim adjustment reason code. Please clarify what is still "
        "needed before deciding to appeal or correct.")


def test_gather_on_missing_and_documented_fields_asks_only_for_the_missing():
    review = build_review(decided("DEV-B", "gather", ["rec.conservative_care",
                                                      "rec.pain.onset_date"], B_PROSE), DEV_B)
    assert review["question"] == ("Please provide documentation of Noninvasive "
                                  "conservative care for " + CI_1_C)
