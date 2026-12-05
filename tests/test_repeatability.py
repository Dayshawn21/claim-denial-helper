from backend.decision import Decision
from backend.repeatability import summarize

LABEL = {"expected_action": "appeal", "expected_criterion_id": "L39240.CI.1.c",
         "expected_field_ids": ["rec.conservative_care", "rec.pain.onset_date"]}
FIELDS = ["rec.conservative_care", "rec.pain.onset_date"]


def run(action="appeal", criterion="L39240.CI.1.c", fields=FIELDS, cost=0.05):
    return Decision(case_id="DEV-A", outcome="decided", action=action, criterion_id=criterion,
                    field_ids=list(fields), prose="p", reason=None, call={"cost_usd": cost})


def missed(reason="No draft generated: refused: x"):
    return Decision(case_id="DEV-A", outcome="no_decision", action=None, criterion_id=None,
                    field_ids=None, prose=None, reason=reason, call=None)


def test_five_agreeing_runs_on_the_label_pass():
    s = summarize("DEV-A", [run() for _ in range(5)], LABEL)
    assert s["passed"] and s["agreed"] and s["matches_label"]
    assert s["decisions"] == {"appeal / L39240.CI.1.c": 5}
    assert s["field_coverage"] == 5 and s["misses"] == []
    assert s["cost_usd"] == 0.25


def test_split_on_action_fails():
    s = summarize("DEV-A", [run()] * 4 + [run(action="gather")], LABEL)
    assert not s["agreed"] and not s["passed"]
    assert s["decisions"] == {"appeal / L39240.CI.1.c": 4, "gather / L39240.CI.1.c": 1}


def test_same_action_different_criterion_fails():
    s = summarize("DEV-A", [run()] * 4 + [run(criterion="L39240.CI.1.a")], LABEL)
    assert not s["agreed"] and not s["passed"]


def test_a_run_without_a_decision_fails_and_is_listed():
    s = summarize("DEV-A", [run()] * 4 + [missed()], LABEL)
    assert not s["passed"] and s["decided"] == 4
    assert s["misses"] == [{"index": 4, "reason": "No draft generated: refused: x"}]
    assert s["cost_usd"] == 0.2


def test_agreeing_on_the_wrong_answer_is_agreed_but_not_passed():
    s = summarize("DEV-A", [run(action="gather")] * 5, LABEL)
    assert s["agreed"] and not s["matches_label"] and not s["passed"]


def test_too_few_runs_fail():
    s = summarize("DEV-A", [run()] * 4, LABEL)
    assert not s["agreed"] and not s["passed"]


def test_field_id_differences_alone_still_pass():
    runs = [run()] * 4 + [run(fields=["rec.conservative_care"])]
    s = summarize("DEV-A", runs, LABEL)
    assert s["passed"] and s["field_coverage"] == 4


def test_null_criterion_renders_as_none():
    label = {**LABEL, "expected_action": "correct", "expected_criterion_id": None}
    s = summarize("DEV-A", [run(action="correct", criterion=None)] * 5, label)
    assert s["decisions"] == {"correct / none": 5} and s["passed"]


def test_an_answered_call_without_a_price_is_counted_as_unpriced():
    runs = [run()] * 4 + [run(cost=None)]
    runs[4] = {**runs[4], "call": {"response_model": "claude-other", "cost_usd": None}}
    s = summarize("DEV-A", runs, LABEL)
    assert s["unpriced_calls"] == 1 and s["cost_usd"] == 0.2 and s["passed"]


def test_a_cap_blocked_call_is_not_unpriced():
    blocked = {**missed("No draft generated: blocked_by_cap: x"),
               "call": {"outcome": "blocked_by_cap", "response_model": None, "cost_usd": None}}
    s = summarize("DEV-A", [run()] * 4 + [blocked], LABEL)
    assert s["unpriced_calls"] == 0
