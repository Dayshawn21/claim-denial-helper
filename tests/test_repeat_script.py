import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from backend.decision import prompt_sha256
from backend.llm import CallResult
from scripts.repeat import main

START = datetime(2026, 12, 5, 3, 0, tzinfo=timezone.utc)
ANSWERS = {
    "appeal": {"action": "appeal", "criterion_id": "L39240.CI.1.c",
               "field_ids": ["rec.conservative_care", "rec.pain.onset_date"],
               "prose": "The record documents the failed conservative care the policy requires."},
    "gather": {"action": "gather", "criterion_id": "L39240.CI.1.c",
               "field_ids": ["rec.conservative_care"],
               "prose": "Please send the conservative care notes."},
}


class Clock:
    def __init__(self):
        self.t = START

    def __call__(self):
        self.t += timedelta(seconds=1)
        return self.t


class FakeCall:
    """Answers by case: DEV-A appeal, DEV-B gather, unless `script` overrides a call."""

    def __init__(self, script=None):
        self.n = 0
        self.script = script or {}

    def __call__(self, *, messages, **_):
        i, self.n = self.n, self.n + 1
        if i in self.script:
            return self.script[i]
        case = "appeal" if '"DEV-A"' in messages[0]["content"] else "gather"
        return CallResult(outcome="completed", text=json.dumps(ANSWERS[case]), reason=None,
                          log_entry={"response_model": "claude-opus-5-5", "cost_usd": 0.01})


@pytest.fixture(autouse=True)
def no_dotenv(monkeypatch):
    """main() loads the project .env; tests must not pull real keys or caps into os.environ."""
    monkeypatch.setattr("scripts.repeat.load_env", lambda: None)


def _run(tmp_path, fake, argv=()):
    runs, out = tmp_path / "runs", tmp_path / "out"
    code = main(list(argv), call=fake, now_fn=Clock(), runs_dir=runs, out_dir=out)
    return code, runs, out


def test_agreeing_runs_pass_and_save_every_run(tmp_path, capsys):
    fake = FakeCall()
    code, runs, out = _run(tmp_path, fake)
    assert code == 0 and fake.n == 10
    assert len(list(runs.glob("DEV-A-*.json"))) == 5
    assert len(list(runs.glob("DEV-B-*.json"))) == 5
    [summary_path] = out.glob("*.json")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["passed"] and summary["runs_per_case"] == 5
    assert [c["case_id"] for c in summary["cases"]] == ["DEV-A", "DEV-B"]
    assert all(c["passed"] for c in summary["cases"]) and len(summary["run_paths"]) == 10
    assert summary["cases"][0]["cost_usd"] == 0.05
    assert summary["prompt_sha256"] == prompt_sha256()
    assert "PASS" in capsys.readouterr().out


def test_a_disagreeing_run_fails(tmp_path):
    wrong = CallResult(outcome="completed", text=json.dumps(ANSWERS["gather"]), reason=None,
                       log_entry={})
    code, _, out = _run(tmp_path, FakeCall({2: wrong}))
    assert code == 1
    summary = json.loads(next(out.glob("*.json")).read_text(encoding="utf-8"))
    assert not summary["passed"] and not summary["cases"][0]["agreed"]
    assert summary["cases"][1]["passed"]


def test_cap_block_on_the_sixth_call_keeps_dev_a_and_stops(tmp_path, capsys):
    block = CallResult(outcome="blocked_by_cap", text=None, reason="cap reached",
                       log_entry={"outcome": "blocked_by_cap", "response_model": None,
                                  "cost_usd": None})
    fake = FakeCall({5: block})
    code, runs, out = _run(tmp_path, fake)
    assert code == 1 and fake.n == 6
    assert len(list(runs.glob("DEV-A-*.json"))) == 5
    assert len(list(runs.glob("DEV-B-*.json"))) == 1
    summary = json.loads(next(out.glob("*.json")).read_text(encoding="utf-8"))
    dev_a, dev_b = summary["cases"]
    assert dev_a["passed"] and dev_a["runs"] == 5
    assert dev_b["runs"] == 1 and not dev_b["passed"]
    assert "blocked_by_cap" in dev_b["misses"][0]["reason"]
    assert not summary["passed"] and len(summary["run_paths"]) == 6
    assert "spend cap" in capsys.readouterr().out


def test_a_reason_that_mentions_the_cap_does_not_stop_the_round(tmp_path):
    refused = CallResult(outcome="refused", text=None, reason="Refused: blocked_by_cap words",
                         log_entry={"outcome": "refused"})
    fake = FakeCall({0: refused})
    code, _, _ = _run(tmp_path, fake)
    assert code == 1 and fake.n == 10


def test_an_unpriced_call_is_reported_as_a_subtotal(tmp_path, capsys):
    unpriced = CallResult(outcome="completed", text=json.dumps(ANSWERS["appeal"]), reason=None,
                          log_entry={"response_model": "claude-other", "cost_usd": None})
    code, _, out = _run(tmp_path, FakeCall({0: unpriced}))
    assert code == 0
    summary = json.loads(next(out.glob("*.json")).read_text(encoding="utf-8"))
    assert summary["cases"][0]["unpriced_calls"] == 1 and summary["cases"][0]["cost_usd"] == 0.04
    assert "cost_usd subtotal=0.04 (1 unpriced)" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [["--runs", "1"], ["--cases", "DEV-A"]])
def test_the_round_size_and_cases_cannot_be_changed(tmp_path, argv):
    fake = FakeCall()
    with pytest.raises(SystemExit) as e:
        _run(tmp_path, fake, argv)
    assert e.value.code == 2 and fake.n == 0


def test_a_run_leaves_the_environment_unchanged(tmp_path):
    before = dict(os.environ)
    code, _, _ = _run(tmp_path, FakeCall())
    assert code == 0 and dict(os.environ) == before
