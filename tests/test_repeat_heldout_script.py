import json

import pytest

from backend.llm import CallResult
from scripts.repeat_heldout import main

APPEAL = {"action": "appeal", "criterion_id": "L39240.CI.1.c",
          "field_ids": ["rec.conservative_care", "rec.pain.onset_date"],
          "prose": "The record documents four weeks of failed physical therapy."}
GATHER = {"action": "gather", "criterion_id": "L39240.CI.1.c",
          "field_ids": ["rec.pain.onset_date"],
          "prose": "Please send a note that dates the pain onset consistently."}


class FakeCall:
    def __init__(self, answers):
        self.answers, self.n = answers, 0

    def __call__(self, **_):
        answer = self.answers[self.n % len(self.answers)]
        self.n += 1
        if answer is None:
            return CallResult(outcome="blocked_by_cap", text=None, reason="cap reached",
                              log_entry={"outcome": "blocked_by_cap"})
        return CallResult(outcome="completed", text=json.dumps(answer), reason=None,
                          log_entry={"response_model": "claude-opus-5-5", "cost_usd": 0.04})


@pytest.fixture(autouse=True)
def no_dotenv(monkeypatch):
    monkeypatch.setattr("scripts.repeat_heldout.load_env", lambda: None)


def test_each_case_runs_the_asked_number_of_times_and_is_summarized(tmp_path, capsys):
    fake = FakeCall([GATHER, GATHER, GATHER, APPEAL, APPEAL, APPEAL])
    assert main(["HO-03", "HO-14", "--runs", "3"], call=fake, runs_dir=tmp_path) == 0
    out = capsys.readouterr().out
    assert fake.n == 6 and len(list(tmp_path.glob("HO-*.json"))) == 6
    assert "answer key: gather / L39240.CI.1.c" in out and "answer key: appeal / L39240.CI.1.c" in out
    assert out.count("all runs agree: True | match the key: True") == 2


def test_a_split_decision_is_shown_as_not_agreeing(tmp_path, capsys):
    main(["HO-14", "--runs", "2"], call=FakeCall([APPEAL, GATHER]), runs_dir=tmp_path)
    out = capsys.readouterr().out
    assert "appeal / L39240.CI.1.c: 1 of 2" in out and "gather / L39240.CI.1.c: 1 of 2" in out
    assert "all runs agree: False" in out


def test_a_cap_block_stops_every_later_call(tmp_path, capsys):
    fake = FakeCall([None])
    assert main(["HO-03", "HO-14"], call=fake, runs_dir=tmp_path) == 1
    assert fake.n == 1 and "stopped: the daily spend cap blocked a call" in capsys.readouterr().out


def test_a_dev_case_is_refused_before_any_call(tmp_path):
    fake = FakeCall([APPEAL])
    with pytest.raises(ValueError):
        main(["DEV-A"], call=fake, runs_dir=tmp_path)
    assert fake.n == 0
