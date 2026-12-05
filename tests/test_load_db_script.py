import json

import psycopg
import pytest

from backend import db
from scripts import load_db
from tests.test_db import SECRET_URL, needs_db, schema_url, test_schema, write_runs  # noqa: F401


def test_no_url_exits_nonzero(monkeypatch, capsys):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db, "load_env", lambda: None)
    assert load_db.main([]) == 1
    err = capsys.readouterr().err
    assert "DATABASE_URL is not set" in err


def test_database_error_output_hides_the_url(monkeypatch, capsys):
    def refuse(*args, **kwargs):
        raise psycopg.OperationalError(f"connection to {SECRET_URL} failed")
    monkeypatch.setattr(psycopg, "connect", refuse)
    assert load_db.main([], url=SECRET_URL) == 1
    out = capsys.readouterr()
    assert "s3cret" not in out.err + out.out and "example.invalid" not in out.err + out.out


def test_missing_runs_dir_fails_before_connecting(monkeypatch, tmp_path, capsys):
    def no_connect(*args, **kwargs):
        raise AssertionError("connected despite a missing runs folder")
    monkeypatch.setattr(db, "connect", no_connect)
    missing = tmp_path / "no-such-runs"
    assert load_db.main(["--runs-dir", str(missing)], url=SECRET_URL) == 1
    err = capsys.readouterr().err
    assert "runs folder not found" in err and "no-such-runs" in err


@needs_db
def test_loads_everything_and_reloads_cleanly(test_schema, tmp_path, capsys):
    write_runs(tmp_path)
    url = schema_url(test_schema)
    assert load_db.main(["--runs-dir", str(tmp_path)], url=url) == 0
    first = capsys.readouterr().out
    assert "cases: 15" in first and "saved_runs: 2" in first
    assert "runs imported this time: 2" in first and "skipped broken.json" in first

    assert load_db.main(["--runs-dir", str(tmp_path)], url=url) == 0
    second = capsys.readouterr().out
    assert "cases: 15" in second and "saved_runs: 2" in second
    assert "runs imported this time: 0" in second
