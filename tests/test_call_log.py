import json
from datetime import datetime, timezone

import pytest

from backend import call_log
from backend.env import PROJECT_ROOT

MODEL = "claude-opus-5-5"
NOW = datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc)


@pytest.fixture
def log(tmp_path, monkeypatch):
    monkeypatch.setenv(call_log.CAP_ENV, "5")
    return tmp_path / "calls.jsonl"


def entry(ts, cost, response_model=MODEL):
    return {"ts": ts, "cost_usd": cost, "response_model": response_model}


def test_append_writes_one_json_line_per_entry(log):
    call_log.append(entry("2026-12-04T10:00:00+00:00", 0.1), log)
    call_log.append(entry("2026-12-04T11:00:00+00:00", 0.2), log)
    lines = log.read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["cost_usd"] for line in lines] == [0.1, 0.2]


def test_empty_log_spends_zero(log, monkeypatch):
    assert call_log.check_cap(NOW, MODEL, 16_000, log) is None
    monkeypatch.setenv(call_log.CAP_ENV, "0.01")
    reason = call_log.check_cap(NOW, MODEL, 16_000, log)  # worst case $0.32
    assert reason and "spent $0.0000" in reason


def test_other_utc_days_are_ignored(log, monkeypatch):
    call_log.append(entry("2026-12-03T23:59:59+00:00", 4.6), log)
    call_log.append(entry("2026-12-04T00:00:01+00:00", 0.5), log)
    # Counting yesterday's $4.60 would put $5.10 + $0.32 over the $5 cap.
    assert call_log.check_cap(NOW, MODEL, 16_000, log) is None
    monkeypatch.setenv(call_log.CAP_ENV, "0.6")
    reason = call_log.check_cap(NOW, MODEL, 16_000, log)
    assert reason and "spent $0.5000" in reason


def test_spend_sums_todays_entries_and_counts_unpriced_failures_as_zero(log, monkeypatch):
    call_log.append(entry("2026-12-04T08:00:00+00:00", 0.25), log)
    call_log.append(entry("2026-12-04T09:00:00+00:00", None, response_model=None), log)
    call_log.append(entry("2026-12-04T10:00:00+00:00", 0.125), log)
    monkeypatch.setenv(call_log.CAP_ENV, "0.5")
    reason = call_log.check_cap(NOW, MODEL, 16_000, log)
    assert reason and "spent $0.3750" in reason


def test_refused_when_worst_case_would_exceed_cap(log):
    call_log.append(entry("2026-12-04T09:00:00+00:00", 4.80), log)
    reason = call_log.check_cap(NOW, MODEL, 16_000, log)  # worst case $0.32
    assert reason and "would be exceeded" in reason
    assert call_log.check_cap(NOW, MODEL, 1_000, log) is None  # worst case $0.02


@pytest.mark.parametrize("value", [None, "", "abc", "0", "-1",
                                   # F-17: Python reads these as infinity or nan.
                                   "inf", "-inf", "Infinity", "1e400", "nan"])
def test_refused_when_cap_missing_or_not_positive(log, monkeypatch, value):
    if value is None:
        monkeypatch.delenv(call_log.CAP_ENV)
    else:
        monkeypatch.setenv(call_log.CAP_ENV, value)
    reason = call_log.check_cap(NOW, MODEL, 1_000, log)
    assert reason and call_log.CAP_ENV in reason and "finite" in reason


def test_unknown_cost_today_fails_closed(log):
    call_log.append(entry("2026-12-04T09:00:00+00:00", None, "claude-opus-4-8"), log)
    reason = call_log.check_cap(NOW, MODEL, 1_000, log)
    assert reason and "unknown cost" in reason


def test_blocked_or_errored_entries_do_not_fail_closed(log):
    call_log.append(entry("2026-12-04T09:00:00+00:00", None, response_model=None), log)
    assert call_log.check_cap(NOW, MODEL, 1_000, log) is None


def test_truncated_line_blocks_with_clear_reason(log):
    call_log.append(entry("2026-12-04T09:00:00+00:00", 0.1), log)
    with log.open("a", encoding="utf-8") as f:
        f.write('{"ts": "2026-12-04T10:0')  # process killed mid-write
    reason = call_log.check_cap(NOW, MODEL, 1_000, log)
    assert reason and "unreadable" in reason and "line 2" in reason


@pytest.mark.parametrize("line", ['{"cost_usd": 0.1}', '{"ts": 5}', "[1, 2]", '"text"'])
def test_entry_without_usable_timestamp_blocks(log, line):
    log.write_text(line + "\n", encoding="utf-8")
    reason = call_log.check_cap(NOW, MODEL, 1_000, log)
    assert reason and "unreadable" in reason and "line 1" in reason


def test_append_after_truncated_line_starts_a_new_line(log):
    log.write_text('{"ts": "2026-12-04T10:0', encoding="utf-8")
    call_log.append(entry("2026-12-04T11:00:00+00:00", 0.2), log)
    last = log.read_text(encoding="utf-8").splitlines()[-1]
    assert json.loads(last)["cost_usd"] == 0.2


def test_default_log_path_is_under_project_root(tmp_path, monkeypatch):
    monkeypatch.delenv(call_log.LOG_ENV, raising=False)
    monkeypatch.chdir(tmp_path)
    assert call_log.log_path() == PROJECT_ROOT / "var" / "model_calls.jsonl"


def test_relative_env_log_path_resolves_against_root(tmp_path, monkeypatch):
    monkeypatch.setenv(call_log.LOG_ENV, "var/other.jsonl")
    monkeypatch.chdir(tmp_path)
    assert call_log.log_path() == PROJECT_ROOT / "var" / "other.jsonl"
    absolute = tmp_path / "abs.jsonl"
    monkeypatch.setenv(call_log.LOG_ENV, str(absolute))
    assert call_log.log_path() == absolute


def test_unpriced_model_cannot_be_checked(log):
    reason = call_log.check_cap(NOW, "claude-unknown", 1_000, log)
    assert reason and "No price" in reason


def test_input_bytes_count_toward_the_worst_case(log, monkeypatch):
    # F-09: output alone ($0.32) fits a $0.35 cap; with a DEV-A-sized request it does not.
    monkeypatch.setenv(call_log.CAP_ENV, "0.35")
    assert call_log.check_cap(NOW, MODEL, 16_000, log) is None
    reason = call_log.check_cap(NOW, MODEL, 16_000, log, input_bytes=16_529)
    assert reason and "could cost up to $0.3861" in reason
