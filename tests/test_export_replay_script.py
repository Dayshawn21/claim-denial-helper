import json

import psycopg
from fastapi.testclient import TestClient

from backend import api, db
from scripts import export_replay
from tests.test_db import SECRET_URL, needs_db, schema_url, test_schema, write_runs  # noqa: F401


def test_database_error_leaves_the_old_file_and_hides_the_url(monkeypatch, tmp_path, capsys):
    def refuse(*args, **kwargs):
        raise psycopg.OperationalError(f"connection to {SECRET_URL} failed")
    monkeypatch.setattr(psycopg, "connect", refuse)
    out = tmp_path / "replay.json"
    out.write_text("old\n", encoding="utf-8")
    assert export_replay.main([], url=SECRET_URL, out=out) == 1
    assert out.read_text(encoding="utf-8") == "old\n"
    captured = capsys.readouterr()
    assert "s3cret" not in captured.err + captured.out
    assert "example.invalid" not in captured.err + captured.out


def test_no_url_exits_nonzero(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db, "load_env", lambda: None)
    out = tmp_path / "replay.json"
    assert export_replay.main([], out=out) == 1
    assert not out.exists()
    assert "DATABASE_URL is not set" in capsys.readouterr().err


def test_arguments_are_refused(tmp_path):
    assert export_replay.main(["--anything"], out=tmp_path / "replay.json") == 2


@needs_db
def test_export_matches_the_api_and_is_stable(test_schema, tmp_path, capsys):
    runs_dir = tmp_path / "runs"
    runs_dir.mkdir()
    write_runs(runs_dir)
    url = schema_url(test_schema)
    with db.connect(url) as conn:
        db.apply_schema(conn)
        db.load_seed(conn)
        db.import_runs(conn, runs_dir)

    out = tmp_path / "replay.json"
    assert export_replay.main([], url=url, out=out) == 0
    assert "15 cases, 2 runs" in capsys.readouterr().out
    first = out.read_bytes()
    data = json.loads(first)
    assert api.get_conn not in api.app.dependency_overrides

    with db.connect(url) as conn:
        def one_conn():
            yield conn
        api.app.dependency_overrides[api.get_conn] = one_conn
        try:
            client = TestClient(api.app)
            assert data["format"] == 1
            assert data["cases"] == client.get("/cases").json()
            assert set(data["case"]) == {c["case_id"] for c in data["cases"]}
            for case_id, body in data["case"].items():
                assert body == client.get(f"/cases/{case_id}").json()
            assert data["runs"] == client.get("/runs").json()
            assert len(data["run"]) == 2
            for run_id, body in data["run"].items():
                assert body == client.get(f"/runs/{run_id}").json()
            assert data["policy"]
            for dos, body in data["policy"].items():
                assert body == client.get("/policy", params={"date_of_service": dos}).json()
        finally:
            api.app.dependency_overrides.clear()

    assert export_replay.main([], url=url, out=out) == 0
    assert out.read_bytes() == first


@needs_db
def test_failing_endpoint_leaves_the_old_file(test_schema, tmp_path, monkeypatch, capsys):
    url = schema_url(test_schema)
    with db.connect(url) as conn:
        db.apply_schema(conn)
        db.load_seed(conn)
    monkeypatch.setattr(db, "get_code_table", lambda conn, name=None: None)
    out = tmp_path / "replay.json"
    out.write_text("old\n", encoding="utf-8")
    assert export_replay.main([], url=url, out=out) == 1
    assert out.read_text(encoding="utf-8") == "old\n"
    assert "answered 500" in capsys.readouterr().err
