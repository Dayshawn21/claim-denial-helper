import json
import re
from datetime import datetime, timedelta, timezone

import pytest

from backend import heldout_eval as he
from backend.decision_context import load_case
from backend.llm import CallResult

NOW = datetime(2026, 12, 8, 22, 0, tzinfo=timezone.utc)
LABELS = {c: load_case(c, split="heldout")["label"] for c in he.HELDOUT_IDS}
PROSE = "The record supports this next step."


def run(action="appeal", criterion="L39240.CI.1.c", fields=("rec.conservative_care",),
        outcome="decided", reason=None):
    decided = outcome == "decided"
    return {"case_id": "HO-01", "outcome": outcome, "action": action if decided else None,
            "criterion_id": criterion if decided else None,
            "field_ids": list(fields) if decided else None, "prose": PROSE if decided else None,
            "reason": reason, "call": None}


LABEL = {"expected_action": "appeal", "expected_criterion_id": "L39240.CI.1.c",
         "expected_field_ids": ["rec.conservative_care", "rec.pain.onset_date"],
         "note": "All requirements documented."}


def test_a_full_match_scores_both():
    r = run(fields=["rec.pain.onset_date", "rec.conservative_care"])
    assert he.score(r, LABEL) == {"action_ok": True, "evidence_ok": True}


def test_extra_cited_fields_are_allowed():
    r = run(fields=["rec.conservative_care", "rec.pain.onset_date", "rec.imaging.report"])
    assert he.score(r, LABEL)["evidence_ok"]


def test_a_missing_expected_field_misses_evidence_only():
    assert he.score(run(), LABEL) == {"action_ok": True, "evidence_ok": False}


def test_right_evidence_with_the_wrong_action_misses_action_only():
    r = run(action="gather", fields=["rec.conservative_care", "rec.pain.onset_date"])
    assert he.score(r, LABEL) == {"action_ok": False, "evidence_ok": True}


def test_wrong_criterion_misses_evidence():
    r = run(criterion="L39240.CI.1.a", fields=["rec.conservative_care", "rec.pain.onset_date"])
    assert he.score(r, LABEL) == {"action_ok": True, "evidence_ok": False}


def test_a_null_expected_criterion_needs_a_null_cited_one():
    label = {**LABEL, "expected_action": "gather", "expected_criterion_id": None,
             "expected_field_ids": ["remit.carc"]}
    assert he.score(run("gather", None, ["remit.carc"]), label)["evidence_ok"]
    assert not he.score(run("gather", "L39240.CI.1.c", ["remit.carc"]), label)["evidence_ok"]


def test_no_decision_misses_both():
    r = run(outcome="no_decision", reason="No draft generated: refused: Refused.")
    assert he.score(r, LABEL) == {"action_ok": False, "evidence_ok": False}


def test_miss_lines_say_what_was_expected_and_what_came_back():
    line = he.miss_line("HO-01", run(action="gather"), LABEL)
    assert line == ("HO-01 (missed action and evidence): expected appeal / L39240.CI.1.c, "
                    "got gather / L39240.CI.1.c; did not cite rec.pain.onset_date. "
                    "Label note: All requirements documented.")
    no = he.miss_line("HO-01", run(outcome="no_decision", reason="No draft\ngenerated: x"), LABEL)
    assert "got no decision (No draft generated: x)" in no and "\n" not in no


META = {"date": "2026-12-08", "models": "claude-opus-5-5", "effort": "high",
        "prompt_sha256": "abc", "cost_usd": 0.5, "unpriced": 0}


def test_markdown_counts_rows_and_misses():
    good = run(fields=["rec.conservative_care", "rec.pain.onset_date"])
    results = [{"case_id": "HO-01", "run": good, "label": LABEL},
               {"case_id": "HO-02", "run": run(), "label": LABEL}]
    text = he.render_markdown(results, META)
    assert "- Expected action chosen: 2 of 2" in text
    assert "- Expected evidence cited: 1 of 2" in text
    assert "| HO-01 | appeal | appeal | yes | L39240.CI.1.c | L39240.CI.1.c | yes |" in text
    misses = text.split("## Misses")[1]
    assert "HO-02 (missed evidence)" in misses and "HO-01" not in misses


def test_markdown_with_no_misses_says_none():
    good = run(fields=["rec.conservative_care", "rec.pain.onset_date"])
    text = he.render_markdown([{"case_id": "HO-01", "run": good, "label": LABEL}], META)
    assert text.rstrip().endswith("None.")


def test_table_cells_cannot_break_the_table():
    label = {**LABEL, "expected_action": "a|b\nc"}
    text = he.render_markdown([{"case_id": "HO-01", "run": run(), "label": label}], META)
    row = next(line for line in text.splitlines() if line.startswith("| HO-01"))
    assert "a\\|b c" in row and row.count(" | ") == 6


class Clock:
    def __init__(self):
        self.t = NOW

    def __call__(self):
        self.t += timedelta(seconds=1)
        return self.t


class FakeCall:
    """Answers each held-out case with its label, unless `script` overrides a call."""

    def __init__(self, script=None):
        self.n, self.script = 0, script or {}

    def __call__(self, *, messages, **_):
        i, self.n = self.n, self.n + 1
        if i in self.script:
            return self.script[i]
        case_id = re.search(r'"case_id": "(HO-\d+)"', messages[0]["content"]).group(1)
        label = LABELS[case_id]
        answer = {"action": label["expected_action"],
                  "criterion_id": label["expected_criterion_id"],
                  "field_ids": label["expected_field_ids"], "prose": PROSE}
        return CallResult(outcome="completed", text=json.dumps(answer), reason=None,
                          log_entry={"response_model": "claude-opus-5-5", "cost_usd": 0.04})


@pytest.fixture
def paths(tmp_path, monkeypatch):
    """Temp runs, results, repeatability and call log; a $6 cap with $0.36 spent today."""
    repeat = tmp_path / "repeat"
    repeat.mkdir()
    (repeat / "DEV-A_DEV-B.json").write_text(json.dumps(
        {"passed": True, "prompt_sha256": he.prompt_sha256(), "effort": "high"}),
        encoding="utf-8")
    log = tmp_path / "calls.jsonl"
    log.write_text(json.dumps({"ts": NOW.isoformat(), "cost_usd": 0.3602,
                               "response_model": "claude-opus-5-5"}) + "\n", encoding="utf-8")
    monkeypatch.setenv("CDH_DAILY_SPEND_CAP_USD", "6")
    return {"runs_dir": tmp_path / "runs", "results_path": tmp_path / "eval" / "results.md",
            "repeat_dir": repeat, "log_path": log}


def test_a_full_run_saves_every_run_and_writes_the_table(paths):
    fake = FakeCall()
    out = he.run_eval(call=fake, now_fn=Clock(), **paths)
    assert fake.n == 13 and len(he.HELDOUT_IDS) == 13
    assert (out["total"], out["action_ok"], out["evidence_ok"]) == (13, 13, 13)
    assert len(list(paths["runs_dir"].glob("HO-*.json"))) == 13
    text = paths["results_path"].read_text(encoding="utf-8")
    assert "- Expected action chosen: 13 of 13" in text and text.rstrip().endswith("None.")
    assert "Cost: $0.5200." in text and "Model: claude-opus-5-5." in text


def test_a_wrong_answer_is_a_scored_miss_not_a_stop(paths):
    wrong = CallResult(outcome="completed", reason=None, log_entry={}, text=json.dumps(
        {"action": "gather", "criterion_id": "L39240.CI.1.c",
         "field_ids": ["rec.conservative_care"], "prose": PROSE}))
    refused = CallResult(outcome="refused", text=None, reason="Refused.", log_entry={})
    fake = FakeCall({0: wrong, 1: refused})
    out = he.run_eval(call=fake, now_fn=Clock(), **paths)
    assert fake.n == 13 and (out["action_ok"], out["evidence_ok"]) == (11, 11)
    misses = paths["results_path"].read_text(encoding="utf-8").split("## Misses")[1]
    assert "HO-01 (missed action and evidence)" in misses
    assert "HO-02 (missed action and evidence): expected appeal / L39240.CI.1.c, got no " \
           "decision (No draft generated: refused: Refused.)" in misses


def test_a_cap_block_mid_run_stops_and_writes_no_table(paths):
    block = CallResult(outcome="blocked_by_cap", text=None, reason="cap reached",
                       log_entry={"outcome": "blocked_by_cap"})
    fake = FakeCall({4: block})
    out = he.run_eval(call=fake, now_fn=Clock(), **paths)
    assert fake.n == 5 and "cap reached" in out["stopped"] and len(out["run_paths"]) == 5
    assert not paths["results_path"].exists()


def test_a_second_run_is_refused_without_a_call(paths):
    he.run_eval(call=FakeCall(), now_fn=Clock(), **paths)
    fake = FakeCall()
    out = he.run_eval(call=fake, now_fn=Clock(), **paths)
    assert fake.n == 0 and len(out["refused"]) == 2
    assert "runs once" in out["refused"][0] and "runs once" in out["refused"][1]


def test_saved_held_out_runs_alone_refuse_the_eval(paths):
    paths["runs_dir"].mkdir()
    (paths["runs_dir"] / "HO-03-20261208T000000Z.json").write_text("{}", encoding="utf-8")
    fake = FakeCall()
    out = he.run_eval(call=fake, now_fn=Clock(), **paths)
    assert fake.n == 0 and "HO-03-20261208T000000Z.json" in out["refused"][0]


@pytest.mark.parametrize("summary", [
    {"passed": False, "prompt_sha256": "CURRENT", "effort": "high"},
    {"passed": True, "prompt_sha256": "0" * 64, "effort": "high"},
    {"passed": True, "prompt_sha256": "CURRENT", "effort": "low"},
])
def test_without_a_matching_passed_repeatability_check_no_call_is_made(paths, summary):
    if summary["prompt_sha256"] == "CURRENT":
        summary["prompt_sha256"] = he.prompt_sha256()
    (paths["repeat_dir"] / "DEV-A_DEV-B.json").write_text(json.dumps(summary), encoding="utf-8")
    (paths["repeat_dir"] / "broken.json").write_text("{not json", encoding="utf-8")
    fake = FakeCall()
    out = he.run_eval(call=fake, now_fn=Clock(), **paths)
    assert fake.n == 0 and "repeatability" in out["refused"][0]


def test_the_five_dollar_cap_is_refused_and_names_the_cap_needed(paths, monkeypatch):
    monkeypatch.setenv("CDH_DAILY_SPEND_CAP_USD", "5")
    fake = FakeCall()
    out = he.run_eval(call=fake, now_fn=Clock(), **paths)
    [reason] = out["refused"]
    assert fake.n == 0
    assert "13 held-out calls together could cost up to $5.0" in reason
    assert "at least $5.38 today" in reason


def test_the_worst_case_is_the_sum_of_what_each_call_reserves():
    from backend.decision import MAX_TOKENS
    from backend.llm import MODEL
    from backend.pricing import max_call_cost
    sizes = he.worst_case_bytes()
    each = sum(max_call_cost(MODEL, b, MAX_TOKENS) for b in sizes)
    together = max_call_cost(MODEL, sum(sizes), MAX_TOKENS * len(sizes))
    assert len(sizes) == 13 and together == pytest.approx(each)
    assert 4.9 < together < 5.2


def test_an_unset_cap_refuses(paths, monkeypatch):
    monkeypatch.delenv("CDH_DAILY_SPEND_CAP_USD")
    out = he.run_eval(call=FakeCall(), now_fn=Clock(), **paths)
    assert "not set" in out["refused"][0]


def test_preflight_passes_when_everything_is_in_place(paths):
    assert he.preflight(now=NOW, **paths) == []
