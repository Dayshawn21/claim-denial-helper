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
            "repeat_dir": repeat, "log_path": log, "marker_path": tmp_path / "eval.started"}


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
    assert fake.n == 0 and len(out["refused"]) == 3
    assert all("runs once" in r for r in out["refused"])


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


def test_the_start_marker_exists_before_the_first_request(paths):
    seen = []

    def call(**kw):
        seen.append(paths["marker_path"].exists())
        return FakeCall()(**kw)

    he.run_eval(call=call, now_fn=Clock(), **paths)
    assert seen and seen[0]


def test_a_restart_after_an_interrupted_first_call_makes_no_call(paths):
    def crash(**_):
        raise KeyboardInterrupt  # the provider took the request; the run was never saved
    with pytest.raises(KeyboardInterrupt):
        he.run_eval(call=crash, now_fn=Clock(), **paths)
    assert not list(paths["runs_dir"].glob("HO-*.json"))
    fake = FakeCall()
    out = he.run_eval(call=fake, now_fn=Clock(), **paths)
    assert fake.n == 0 and "already started" in out["refused"][0]


def test_a_second_launch_that_passed_preflight_still_makes_no_call(paths, monkeypatch):
    monkeypatch.setattr(he, "preflight", lambda **_: [])
    paths["marker_path"].write_text("2026-12-08T22:00:00+00:00\n", encoding="utf-8")
    fake = FakeCall()
    out = he.run_eval(call=fake, now_fn=Clock(), **paths)
    assert fake.n == 0 and "another start" in out["refused"][0]


def _case_dir(tmp_path, drop=(), extra=()):
    d = tmp_path / "cases"
    d.mkdir()
    for case_id in he.HELDOUT_IDS:
        if case_id not in drop:
            (d / f"{case_id}.json").write_text("{}", encoding="utf-8")
    for name in extra:
        (d / f"{name}.json").write_text("{}", encoding="utf-8")
    return d


@pytest.mark.parametrize("drop, extra, named", [
    (("HO-13",), (), "missing HO-13"),
    ((), ("HO-14",), "unexpected HO-14"),
    (("HO-02",), ("HO-2",), "missing HO-02; unexpected HO-2"),
    ((), ("EXTRA-01",), "unexpected EXTRA-01"),
])
def test_the_case_set_must_be_exactly_ho_01_to_ho_13(paths, tmp_path, drop, extra, named):
    fake = FakeCall()
    out = he.run_eval(call=fake, now_fn=Clock(), case_dir=_case_dir(tmp_path, drop, extra),
                      **paths)
    assert fake.n == 0 and not paths["marker_path"].exists()
    assert out["refused"][-1].endswith(named + ".")


def test_the_eval_uses_the_shared_prompt_fingerprint():
    from backend import decision
    assert he.prompt_sha256() == decision.prompt_sha256()


def test_the_committed_case_set_is_complete():
    assert he.case_set_problem() is None


def test_every_call_uses_the_log_preflight_checked(paths, tmp_path, monkeypatch):
    from functools import partial
    from types import SimpleNamespace as NS

    from backend.llm import MODEL, call_model
    # The default log has spent the whole cap: a call that fell back to it would be blocked.
    default_log = tmp_path / "default.jsonl"
    default_log.write_text(json.dumps({"ts": NOW.isoformat(), "cost_usd": 5.99,
                                       "response_model": MODEL}) + "\n", encoding="utf-8")
    monkeypatch.setenv("CDH_CALL_LOG", str(default_log))
    answer = json.dumps({"action": "gather", "criterion_id": None,
                         "field_ids": ["claim.date_of_service"], "prose": PROSE})
    reply = NS(model=MODEL, stop_reason="end_turn", stop_details=None,
               content=[NS(type="text", text=answer)],
               usage=NS(input_tokens=1000, output_tokens=200, cache_creation_input_tokens=0,
                        cache_read_input_tokens=0, iterations=None))
    client = NS(beta=NS(messages=NS(create=lambda **_: reply)))
    out = he.run_eval(call=partial(call_model, client=client), now_fn=Clock(), **paths)
    assert out["total"] == 13
    logged = paths["log_path"].read_text(encoding="utf-8").splitlines()
    assert len(logged) == 1 + 13
    assert len(default_log.read_text(encoding="utf-8").splitlines()) == 1
