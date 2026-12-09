import json
import os
import subprocess
import sys
from datetime import datetime, timezone

from backend.decision import Decision, prompt_sha256
from backend.env import PROJECT_ROOT
from scripts.decide import save_run

NOW = datetime(2026, 12, 5, 3, 0, tzinfo=timezone.utc)


def test_saved_run_includes_a_json_review(tmp_path):
    result = Decision(case_id="DEV-A", outcome="decided", action="appeal",
                      criterion_id="L39240.CI.1.c",
                      field_ids=["rec.conservative_care", "rec.pain.onset_date"],
                      prose="The record documents failed conservative care.", reason=None,
                      call={"response_model": "claude-opus-5-5", "cost_usd": 0.01})
    path = save_run(result, "high", NOW, runs_dir=tmp_path)
    review = json.loads(path.read_text(encoding="utf-8"))["review"]
    assert review["outcome"] == "appeal_draft" and review["check"]["passed"]
    assert review["deadline"]["deadline"] == "2027-01-25"
    assert any("42 days, six weeks" in f["text"] for f in review["facts"])
    assert json.loads(path.read_text(encoding="utf-8"))["prompt_sha256"] == prompt_sha256()


def test_same_second_runs_get_separate_files(tmp_path):
    def run(prose):
        return Decision(case_id="DEV-A", outcome="decided", action="appeal",
                        criterion_id="L39240.CI.1.c", field_ids=["rec.conservative_care"],
                        prose=prose, reason=None, call=None)
    paths = [save_run(run(p), "high", NOW, runs_dir=tmp_path) for p in ("one", "two", "three")]
    assert [p.name for p in paths] == ["DEV-A-20261205T030000Z.json",
                                       "DEV-A-20261205T030000Z-2.json",
                                       "DEV-A-20261205T030000Z-3.json"]
    assert [json.loads(p.read_text(encoding="utf-8"))["prose"] for p in paths] == [
        "one", "two", "three"]


def test_receipt_before_notice_still_saves_the_paid_run(tmp_path, monkeypatch):
    # F-29: the review is built after the paid call, so it must not raise.
    import scripts.decide as decide_script
    case = decide_script.load_case("DEV-A")
    case["remit"]["remit.documented_receipt_date"].update(documented=True, value="2026-09-01")
    monkeypatch.setattr(decide_script, "load_case", lambda case_id, **_: case)
    result = Decision(case_id="DEV-A", outcome="decided", action="appeal",
                      criterion_id="L39240.CI.1.c", field_ids=["rec.conservative_care"],
                      prose="The record documents failed conservative care.", reason=None,
                      call={"response_model": "claude-opus-5-5", "cost_usd": 0.01})
    path = save_run(result, "high", NOW, runs_dir=tmp_path)
    review = json.loads(path.read_text(encoding="utf-8"))["review"]
    assert review["deadline"] == {"reversed": ["notice_date", "documented_receipt_date"]}


def test_the_script_refuses_a_held_out_case_without_a_call(tmp_path):
    # Set but empty, so the script's .env cannot supply a key or a cap: even a
    # regression here could not make a paid call.
    env = dict(os.environ, ANTHROPIC_API_KEY="", CDH_DAILY_SPEND_CAP_USD="",
               CDH_CALL_LOG=str(tmp_path / "calls.jsonl"))
    done = subprocess.run([sys.executable, str(PROJECT_ROOT / "scripts" / "decide.py"), "HO-01"],
                          env=env, cwd=PROJECT_ROOT, capture_output=True, text=True)
    assert done.returncode == 2 and "not a dev case" in done.stderr
    assert not (tmp_path / "calls.jsonl").exists()
