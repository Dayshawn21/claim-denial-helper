"""Storage tests. The database tests need CDH_TEST_DATABASE_URL (a throwaway
database or Neon branch, direct connection) and skip without it. Each test runs
in its own temporary schema, dropped afterward; real tables are never touched."""

import json
import os
import secrets
from datetime import date, datetime, timedelta, timezone

import psycopg
import pytest
from psycopg import sql

from backend import db
from backend.decision import Decision
from backend.decision_context import DATA, load_policy, policy_in_effect
from scripts.decide import save_run

TEST_URL = os.environ.get("CDH_TEST_DATABASE_URL")
needs_db = pytest.mark.skipif(not TEST_URL, reason="CDH_TEST_DATABASE_URL is not set")
SECRET_URL = "postgresql://cdh_user:s3cret-pw@db.example.invalid/cdh"


def test_connect_without_url_names_the_variable(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db, "load_env", lambda: None)
    with pytest.raises(RuntimeError, match="DATABASE_URL is not set"):
        db.connect()


def test_connect_failure_hides_the_url(monkeypatch):
    def refuse(*args, **kwargs):
        raise psycopg.OperationalError(f"connection to {SECRET_URL} failed")
    monkeypatch.setattr(psycopg, "connect", refuse)
    with pytest.raises(RuntimeError) as e:
        db.connect(SECRET_URL)
    assert "s3cret" not in str(e.value) and "example.invalid" not in str(e.value)
    assert e.value.__cause__ is None and e.value.__suppress_context__


def test_malformed_url_hides_the_password():
    # An unencoded % in the password makes libpq reject the URL before connecting.
    bad_url = "postgresql://cdh_user:s3cret%zz@db.example.invalid/cdh"
    with pytest.raises(RuntimeError, match="not a valid connection string") as e:
        db.connect(bad_url)
    assert "s3cret" not in str(e.value) and "example.invalid" not in str(e.value)
    assert e.value.__cause__ is None and e.value.__suppress_context__


def schema_url(schema: str) -> str:
    return psycopg.conninfo.make_conninfo(TEST_URL, options=f"-c search_path={schema}")


@pytest.fixture
def test_schema():
    schema = f"cdh_test_{secrets.token_hex(6)}"
    with db.connect(TEST_URL) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    try:
        yield schema
    finally:
        with db.connect(TEST_URL) as admin:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.fixture
def conn(test_schema):
    with db.connect(schema_url(test_schema)) as c:
        db.apply_schema(c)
        yield c


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


@needs_db
def test_schema_applies_twice(test_schema):
    with db.connect(schema_url(test_schema)) as c:
        db.apply_schema(c)
        db.apply_schema(c)
        rows = c.execute("SELECT table_name FROM information_schema.tables"
                         " WHERE table_schema = %s", (test_schema,)).fetchall()
    assert {r["table_name"] for r in rows} == {
        "cases", "policy_chunks", "payer_rules", "code_tables", "saved_runs"}


@needs_db
def test_seed_loads_and_reloads_the_same(conn):
    chunks = len(read(DATA / "policy" / "L39240_R5_JF.json")["chunks"])
    expected = {"cases": 15, "policy_chunks": chunks, "payer_rules": 1,
                "code_tables": 1, "saved_runs": 0}
    assert db.load_seed(conn) == expected
    assert db.load_seed(conn) == expected
    assert db.get_case(conn, "DEV-A") == read(DATA / "cases" / "dev" / "DEV-A.json")
    assert [c["case_id"] for c in db.list_cases(conn, "dev")] == ["DEV-A", "DEV-B"]
    assert len(db.list_cases(conn, "heldout")) == 13 and len(db.list_cases(conn)) == 15
    payer = read(DATA / "payer" / "original_medicare.json")
    assert db.get_payer_rule(conn, payer["payer_id"]) == payer
    assert db.get_code_table(conn) == read(DATA / "codes" / "carc_rarc.json")
    assert db.get_case(conn, "NOPE") is None


@needs_db
def test_policy_matches_the_python_filter(conn):
    db.load_seed(conn)
    chunks = load_policy()
    for case_id in ("DEV-A", "DEV-B"):
        dos = date.fromisoformat(db.get_case(conn, case_id)["claim"]["claim.date_of_service"]["value"])
        expected = sorted(policy_in_effect(chunks, dos), key=lambda c: c["criterion_id"])
        assert db.policy_in_effect(conn, dos) == expected
    earliest = min(date.fromisoformat(c["effective_date"]) for c in chunks)
    assert db.policy_in_effect(conn, earliest - timedelta(days=1)) == []


def revision(text, start, end):
    return {"criterion_id": "TEST.REV.1", "document_id": "TEST", "text": text,
            "effective_date": start, "end_date": end}


@needs_db
def test_policy_revisions_keep_their_own_text(conn):
    db.load_seed(conn)
    db.upsert_policy_chunk(conn, revision("old text", "2020-01-01", "2020-06-30"))
    db.upsert_policy_chunk(conn, revision("new text", "2020-07-01", None))
    db.load_seed(conn)  # reloading the seed keeps both revisions

    def texts(day):
        return [c["text"] for c in db.policy_in_effect(conn, date.fromisoformat(day))
                if c["criterion_id"] == "TEST.REV.1"]
    assert texts("2019-12-31") == []
    assert texts("2020-06-30") == ["old text"]
    assert texts("2020-07-01") == ["new text"]


NOW = datetime(2026, 12, 5, 3, 0, tzinfo=timezone.utc)


def feature4_run():
    """A decided run saved before review existed: no `review` key."""
    return {"case_id": "DEV-B", "outcome": "decided", "action": "gather",
            "criterion_id": "L39240.CI.1.c", "field_ids": ["rec.conservative_care"],
            "prose": "The record does not show six weeks of conservative care.",
            "reason": None, "call": {"response_model": "claude-opus-5-5", "cost_usd": 0.05},
            "prompt_sha256": "ab" * 32, "effort": "high",
            "response_model": "claude-opus-5-5", "cost_usd": 0.05,
            "ts": "2026-12-05T03:20:14+00:00"}


def write_runs(tmp_path):
    old = tmp_path / "DEV-B-20261205T032014Z.json"
    old.write_text(json.dumps(feature4_run(), indent=2), encoding="utf-8")
    current = save_run(Decision(case_id="DEV-A", outcome="decided", action="appeal",
                                criterion_id="L39240.CI.1.c",
                                field_ids=["rec.conservative_care", "rec.pain.onset_date"],
                                prose="The record documents failed conservative care.",
                                reason=None, call={"response_model": "claude-opus-5-5",
                                                   "cost_usd": 0.01}),
                       "high", NOW, runs_dir=tmp_path)
    (tmp_path / "broken.json").write_text("{not json", encoding="utf-8")
    return old, current


@needs_db
def test_both_run_formats_import_once(conn, tmp_path):
    old, current = write_runs(tmp_path)
    result = db.import_runs(conn, tmp_path)
    assert result == {"inserted": 2, "skipped": [("broken.json", "not valid JSON")]}
    before = {r["source_file"]: r for r in db.list_runs(conn)}

    again = db.import_runs(conn, tmp_path)
    assert again["inserted"] == 0
    after = {r["source_file"]: r for r in db.list_runs(conn)}
    assert after == before

    o, c = after[old.name], after[current.name]
    assert (o["decision_outcome"], o["action"], o["criterion_id"], o["review_outcome"]) == (
        "decided", "gather", "L39240.CI.1.c", None)
    assert (c["decision_outcome"], c["action"], c["review_outcome"]) == (
        "decided", "appeal", "appeal_draft")
    o_full, c_full = db.get_run(conn, o["id"]), db.get_run(conn, c["id"])
    assert o_full["doc"] == read(old) and c_full["doc"] == read(current)
    assert {k: v for k, v in o_full.items() if k != "doc"} == o


@needs_db
def test_runs_list_newest_first(conn, tmp_path):
    for i, ts in enumerate(["2026-12-05T01:00:00+00:00", "2026-12-05T02:00:00+00:00"]):
        (tmp_path / f"DEV-A-{i}.json").write_text(
            json.dumps({**feature4_run(), "case_id": "DEV-A", "ts": ts}), encoding="utf-8")
    (tmp_path / "DEV-B.json").write_text(json.dumps(feature4_run()), encoding="utf-8")
    db.import_runs(conn, tmp_path)
    assert [r["source_file"] for r in db.list_runs(conn, "DEV-A")] == ["DEV-A-1.json",
                                                                       "DEV-A-0.json"]
    assert len(db.list_runs(conn)) == 3


@needs_db
def test_runs_missing_keys_or_bad_values_are_skipped(conn, tmp_path):
    run = feature4_run()
    del run["prompt_sha256"]
    (tmp_path / "a.json").write_text(json.dumps(run), encoding="utf-8")
    (tmp_path / "b.json").write_text(json.dumps({**feature4_run(), "ts": "not a time"}),
                                     encoding="utf-8")
    result = db.import_runs(conn, tmp_path)
    assert result["inserted"] == 0
    assert [name for name, _ in result["skipped"]] == ["a.json", "b.json"]
    assert "prompt_sha256" in result["skipped"][0][1]


@needs_db
@pytest.mark.parametrize("bad", [{"ts": 5}, {"effort": {"level": "high"}}])
def test_a_wrong_typed_run_is_skipped_and_later_runs_still_import(conn, tmp_path, bad):
    (tmp_path / "A-bad.json").write_text(json.dumps({**feature4_run(), **bad}), encoding="utf-8")
    (tmp_path / "B-good.json").write_text(json.dumps(feature4_run()), encoding="utf-8")
    result = db.import_runs(conn, tmp_path)
    assert result["inserted"] == 1
    assert result["skipped"] == [("A-bad.json", "a value has the wrong type or format")]
    assert [r["source_file"] for r in db.list_runs(conn)] == ["B-good.json"]


@needs_db
def test_import_without_the_schema_raises_instead_of_skipping(test_schema, tmp_path):
    (tmp_path / "A-good.json").write_text(json.dumps(feature4_run()), encoding="utf-8")
    with db.connect(schema_url(test_schema)) as c:
        with pytest.raises(psycopg.errors.UndefinedTable):
            db.import_runs(c, tmp_path)


@needs_db
def test_run_list_leaves_out_the_full_document(conn, tmp_path):
    write_runs(tmp_path)
    db.import_runs(conn, tmp_path)
    rows = db.list_runs(conn)
    assert rows and all("doc" not in r for r in rows)
    assert "doc" in db.get_run(conn, rows[0]["id"])
