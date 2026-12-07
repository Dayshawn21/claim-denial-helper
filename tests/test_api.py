import json
from datetime import date, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient

from backend import api, db
from backend.decision_context import DATA, load_policy
from tests.test_db import SECRET_URL, needs_db, schema_url, test_schema, write_runs  # noqa: F401

CASE_FILES = sorted((DATA / "cases").glob("*/*.json"))


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def assert_no_secret(body: str):
    assert "s3cret" not in body and "example.invalid" not in body and "cdh_user" not in body


@pytest.fixture
def no_overrides():
    yield
    api.app.dependency_overrides.clear()


def test_unreachable_database_is_503_without_the_url(monkeypatch, no_overrides):
    def refuse(url=None):
        raise RuntimeError(f"could not reach {SECRET_URL}")
    monkeypatch.setattr(db, "connect", refuse)
    r = TestClient(api.app).get("/cases")
    assert r.status_code == 503
    assert r.json() == {"detail": "Database unavailable."}
    assert_no_secret(r.text)


def test_driver_error_is_500_without_the_message(no_overrides):
    class FailingConn:
        def execute(self, *args, **kwargs):
            raise psycopg.OperationalError(f"server at {SECRET_URL} closed the connection")

    def failing_conn():
        yield FailingConn()
    api.app.dependency_overrides[api.get_conn] = failing_conn
    r = TestClient(api.app).get("/cases/DEV-A")
    assert r.status_code == 500
    assert r.json() == {"detail": "Database error."}
    assert_no_secret(r.text)


@pytest.mark.parametrize("absent", ["get_payer_rule", "get_code_table"])
def test_case_with_missing_lookup_is_a_json_500(monkeypatch, no_overrides, absent):
    case = read(DATA / "cases" / "dev" / "DEV-A.json")
    monkeypatch.setattr(db, "get_case", lambda conn, case_id: case)
    monkeypatch.setattr(db, "get_payer_rule", lambda conn, payer_id: read(
        next((DATA / "payer").glob("*.json"))))
    monkeypatch.setattr(db, "get_code_table", lambda conn, name=None: read(
        DATA / "codes" / "carc_rarc.json"))
    monkeypatch.setattr(db, absent, lambda *args, **kwargs: None)

    def fake_conn():
        yield object()
    api.app.dependency_overrides[api.get_conn] = fake_conn
    r = TestClient(api.app, raise_server_exceptions=False).get("/cases/DEV-A")
    assert r.status_code == 500
    assert r.json() == {"detail": "Database error."}


@pytest.fixture
def loaded(test_schema):
    with db.connect(schema_url(test_schema)) as conn:
        db.apply_schema(conn)
        db.load_seed(conn)
        yield conn


@pytest.fixture
def client(loaded):
    def use_test_schema():
        yield loaded
    api.app.dependency_overrides[api.get_conn] = use_test_schema
    try:
        yield TestClient(api.app)
    finally:
        api.app.dependency_overrides.clear()


@needs_db
def test_list_cases_by_split(client):
    all_cases = client.get("/cases").json()
    assert len(all_cases) == 15
    assert [c["case_id"] for c in all_cases] == sorted(c["case_id"] for c in all_cases)
    assert set(all_cases[0]) == {"case_id", "split", "title"}
    assert [c["case_id"] for c in client.get("/cases?split=dev").json()] == ["DEV-A", "DEV-B"]
    assert len(client.get("/cases?split=heldout").json()) == 13
    assert client.get("/cases?split=x").status_code == 422


@needs_db
def test_case_detail_has_responsibility_and_no_answer_key(client):
    body = client.get("/cases/DEV-A").json()
    expected = read(DATA / "cases" / "dev" / "DEV-A.json")
    del expected["label"]
    assert body["case"] == expected
    assert body["case"]["claim"]["claim.date_of_service"]["label"] == "Date of service"
    resp = body["responsibility"]
    assert (resp["group_code"], resp["responsibility"]) == ("CO", "Provider (per remittance)")
    assert resp["display_label"] == "Responsibility reported on the remittance"


@needs_db
def test_no_case_response_leaks_the_answer_key(client):
    assert "expected_action" not in client.get("/cases").text
    for path in CASE_FILES:
        r = client.get(f"/cases/{read(path)['case_id']}")
        assert r.status_code == 200
        assert "label" not in r.json()["case"]
        assert "expected_action" not in r.text and "expected_field_ids" not in r.text


@needs_db
def test_unknown_case_is_404(client):
    r = client.get("/cases/NOPE")
    assert r.status_code == 404
    assert r.json() == {"detail": "Case not found."}


@needs_db
def test_policy_in_effect(client, loaded):
    dos = read(DATA / "cases" / "dev" / "DEV-A.json")["claim"]["claim.date_of_service"]["value"]
    body = client.get(f"/policy?date_of_service={dos}").json()
    assert body and body == db.policy_in_effect(loaded, date.fromisoformat(dos))
    assert [c["criterion_id"] for c in body] == sorted(c["criterion_id"] for c in body)

    earliest = min(date.fromisoformat(c["effective_date"]) for c in load_policy())
    before = (earliest - timedelta(days=1)).isoformat()
    assert client.get(f"/policy?date_of_service={before}").json() == []
    assert client.get("/policy?date_of_service=2026-13-01").status_code == 422
    assert client.get("/policy").status_code == 422


@needs_db
def test_runs_list_and_detail(client, loaded, tmp_path):
    old, current = write_runs(tmp_path)
    db.import_runs(loaded, tmp_path)

    runs = client.get("/runs").json()
    assert [r["id"] for r in runs] == [r["id"] for r in db.list_runs(loaded)]
    assert set(runs[0]) == set(api.RUN_SUMMARY_KEYS)
    assert all(r["ts"].endswith("+00:00") for r in runs)
    assert all(r["cost_usd"] is None or isinstance(r["cost_usd"], float) for r in runs)

    dev_a = client.get("/runs?case_id=DEV-A").json()
    assert [r["case_id"] for r in dev_a] == ["DEV-A"]
    assert client.get("/runs?case_id=HO-01").json() == []

    detail = client.get(f"/runs/{dev_a[0]['id']}").json()
    assert set(detail) == set(api.RUN_DETAIL_KEYS)
    assert detail["source_file"] == current.name
    assert detail["doc"] == read(current)
    assert detail["review_outcome"] == "appeal_draft"


@needs_db
def test_run_not_found_and_bad_ids(client):
    r = client.get("/runs/999999")
    assert r.status_code == 404
    assert r.json() == {"detail": "Run not found."}
    assert client.get("/runs/abc").status_code == 422
    assert client.get("/runs/0").status_code == 422
    assert client.get(f"/runs/{2**63}").status_code == 422
