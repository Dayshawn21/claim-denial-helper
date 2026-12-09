import copy
import json
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from backend import api, intake
from backend.decision import decide, decide_case
from backend.decision_context import DATA, load_case
from backend.intake import IntakeError, parse_case, save_intake_run
from tests.test_decision import VALID, FakeCall

NOW = datetime(2026, 12, 8, 15, 30, 0, tzinfo=timezone.utc)


def local_case(**changes) -> dict:
    case = copy.deepcopy(load_case("DEV-A"))
    case.pop("split")
    case["case_id"] = "LOCAL-1"
    case.update(changes)
    return case


def errors_of(text: str) -> list[dict]:
    with pytest.raises(IntakeError) as e:
        parse_case(text)
    return e.value.errors


def paths(errors) -> set[str]:
    return {e["path"] for e in errors}


# ---- parse_case ----

def test_a_valid_case_parses_as_local_without_its_answer_key():
    case = local_case(label={"expected_action": "appeal"})
    parsed = parse_case(json.dumps(case))
    assert parsed["split"] == "local"
    assert "label" not in parsed
    assert parsed["record"] == case["record"]


@pytest.mark.parametrize("text, path", [
    ("{not json", "case"),
    ("[1, 2]", "case"),
    ("x" * (intake.MAX_CASE_CHARS + 1), "case"),
    ("[" * 100_000, "case"),
])
def test_text_that_is_not_one_json_object_is_refused(text, path):
    assert paths(errors_of(text)) == {path}


def test_top_level_problems_are_reported_together():
    case = local_case(case_id="bad id!", synthetic=False, payer_id="aetna")
    assert paths(errors_of(json.dumps(case))) == {"case_id", "synthetic", "payer_id"}


def test_field_shape_problems_name_the_field():
    case = local_case()
    case["record"]["rec.dx.clinical"] = {"label": 3, "documented": "yes", "secret": 1}
    case["remit"]["remit.carc"]["source"] = {"document": 5}
    case["claim"][""] = {"label": "x", "documented": True, "value": 1}
    case["remit"]["remit.paid_amount"] = "zero"
    got = paths(errors_of(json.dumps(case)))
    assert got == {"record.rec.dx.clinical", "record.rec.dx.clinical.label",
                   "record.rec.dx.clinical.documented", "record.rec.dx.clinical.value",
                   "remit.remit.carc.source", "claim.<empty>", "remit.remit.paid_amount"}


def test_a_section_that_is_not_an_object_is_refused():
    assert paths(errors_of(json.dumps(local_case(record=[])))) == {"record"}


def test_date_of_service_is_required_and_must_be_a_date():
    case = local_case()
    del case["claim"]["claim.date_of_service"]
    assert paths(errors_of(json.dumps(case))) == {"claim.claim.date_of_service"}
    case = local_case()
    case["claim"]["claim.date_of_service"]["value"] = "09/01/2026"
    assert paths(errors_of(json.dumps(case))) == {"claim.claim.date_of_service.value"}


def test_an_undocumented_date_of_service_still_parses():
    case = local_case()
    case["claim"]["claim.date_of_service"] = {"label": "Date of service", "documented": False,
                                              "value": None}
    assert parse_case(json.dumps(case))["case_id"] == "LOCAL-1"


def test_a_no_appeal_remittance_still_parses():
    case = local_case()
    case["remit"]["remit.rarc"]["value"] = ["MA130"]
    assert parse_case(json.dumps(case))["case_id"] == "LOCAL-1"


def test_a_badly_formed_value_is_refused_before_any_call():
    case = local_case()
    case["remit"]["remit.notice_date"]["value"] = "next tuesday"
    assert paths(errors_of(json.dumps(case))) == {"case"}


@pytest.mark.parametrize("case_id", ["DEV-A", "dev-b", "HO-01", "ho-13"])
def test_seeded_ids_are_refused(case_id):
    errors = errors_of(json.dumps(local_case(case_id=case_id)))
    assert errors == [{"path": "case_id",
                       "message": f"Case id {case_id} is a seeded case; pick another id."}]


def test_held_out_content_under_a_new_id_is_refused():
    held = json.loads((DATA / "cases" / "heldout" / "HO-04.json").read_text(encoding="utf-8"))
    held["case_id"] = "LOCAL-9"
    errors = errors_of(json.dumps(held))
    assert errors[0]["message"] == ("This is a held-out eval case; held-out cases are never "
                                    "re-run.")


# ---- decide_case and the saved run ----

def test_decide_case_matches_decide_on_the_same_case():
    a = decide("DEV-A", call=FakeCall(text=json.dumps(VALID)), now=NOW)
    b = decide_case(load_case("DEV-A"), call=FakeCall(text=json.dumps(VALID)), now=NOW)
    assert a == b


def test_the_saved_run_holds_the_case_and_is_never_overwritten(tmp_path):
    case = parse_case(json.dumps(local_case()))
    result = decide_case(case, call=FakeCall(text=json.dumps(VALID)), now=NOW)
    first = save_intake_run(case, result, None, "high", NOW, tmp_path)
    second = save_intake_run(case, result, None, "high", NOW, tmp_path)
    assert [first.name, second.name] == ["LOCAL-1-20261208T153000Z.json",
                                         "LOCAL-1-20261208T153000Z-2.json"]
    saved = json.loads(first.read_text(encoding="utf-8"))
    assert saved["source"] == "local_intake"
    assert saved["case"] == case
    assert saved["effort"] == "high" and saved["ts"] == NOW.isoformat()
    assert {"outcome", "action", "prompt_sha256", "response_model", "cost_usd",
            "review"} <= set(saved)


# ---- POST /intake ----

@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "load_env", lambda: None)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("CDH_TEST_DATABASE_URL", raising=False)
    monkeypatch.setenv("CDH_LOCAL_INTAKE", "1")
    monkeypatch.setattr(api, "intake_dir", tmp_path / "intake")
    fake = FakeCall(text=json.dumps(VALID))
    monkeypatch.setattr(api, "intake_call", fake)
    c = TestClient(api.app)
    c.fake, c.dir = fake, tmp_path / "intake"
    return c


def post(client, case) -> object:
    text = case if isinstance(case, str) else json.dumps(case)
    return client.post("/intake", json={"case_json": text})


@pytest.mark.parametrize("flag", [None, "0", "true"])
def test_intake_is_an_unknown_route_unless_the_flag_is_1(client, monkeypatch, flag):
    if flag is None:
        monkeypatch.delenv("CDH_LOCAL_INTAKE")
    else:
        monkeypatch.setenv("CDH_LOCAL_INTAKE", flag)
    for body in ({"case_json": json.dumps(local_case())}, {"wrong": 1}):
        res = client.post("/intake", json=body)
        assert res.status_code == 404
        assert res.json() == {"detail": "Not Found"}
    assert client.fake.kwargs == []


@pytest.mark.parametrize("case", [
    "{oops",
    local_case(synthetic=False),
    local_case(case_id="DEV-A"),
    local_case(case_id="HO-02"),
])
def test_an_invalid_case_is_422_with_its_errors_and_no_call(client, case):
    res = post(client, case)
    assert res.status_code == 422
    body = res.json()
    assert body["detail"] == "Invalid case."
    assert body["errors"] and all(set(e) == {"path", "message"} for e in body["errors"])
    assert client.fake.kwargs == []
    assert not client.dir.exists()


def test_held_out_content_is_422(client):
    held = json.loads((DATA / "cases" / "heldout" / "HO-07.json").read_text(encoding="utf-8"))
    held["case_id"] = "MINE-7"
    res = post(client, held)
    assert res.status_code == 422
    assert "never re-run" in res.json()["errors"][0]["message"]


def test_a_decided_case_returns_the_review_and_saves_one_file(client):
    runs_before = sorted((api.PROJECT_ROOT / "var" / "runs").glob("*.json"))
    res = post(client, local_case(label={"expected_action": "appeal"}))
    assert res.status_code == 200
    body = res.json()
    assert set(body) == {"run", "case", "responsibility", "criterion", "code_rule", "saved"}
    assert set(body["run"]) == set(api.INTAKE_RUN_KEYS)
    assert body["run"]["outcome"] == "decided" and body["run"]["effort"] == "high"
    assert body["run"]["review"]["outcome"] == "appeal_draft"
    assert body["criterion"]["criterion_id"] == "L39240.CI.1.c"
    assert body["code_rule"] is None
    assert body["case"]["split"] == "local" and "label" not in body["case"]
    assert body["responsibility"]["group_code"] == "CO"
    files = list(client.dir.glob("*.json"))
    assert len(files) == 1 and body["saved"].endswith(files[0].name)
    assert len(client.fake.kwargs) == 1 and client.fake.kwargs[0]["effort"] == "high"
    assert sorted((api.PROJECT_ROOT / "var" / "runs").glob("*.json")) == runs_before


def test_deeply_nested_text_is_a_422_not_a_crash(client):
    res = post(client, "[" * 100_000)
    assert res.status_code == 422
    assert res.json()["errors"] == [{"path": "case", "message": "is nested too deeply to read"}]


def test_an_undocumented_date_of_service_returns_an_outcome_without_a_call(client):
    case = local_case()
    case["claim"]["claim.date_of_service"] = {"label": "Date of service", "documented": False,
                                              "value": None}
    res = post(client, case)
    assert res.status_code == 200
    body = res.json()
    assert body["run"]["outcome"] == "no_decision"
    assert body["run"]["reason"] == "No draft generated: the date of service is not documented"
    assert body["run"]["review"]["outcome"] == "no_draft"
    assert body["criterion"] is None
    assert client.fake.kwargs == []
    assert len(list(client.dir.glob("*.json"))) == 1


def test_a_blocked_call_is_200_with_its_reason(client, monkeypatch):
    monkeypatch.setattr(api, "intake_call",
                        FakeCall(outcome="blocked_by_cap", reason="cap reached"))
    res = post(client, local_case())
    assert res.status_code == 200
    run = res.json()["run"]
    assert run["outcome"] == "no_decision"
    assert run["reason"] == "No draft generated: blocked_by_cap: cap reached"
    assert run["review"]["outcome"] == "no_draft"
    assert len(list(client.dir.glob("*.json"))) == 1


def test_an_unexpected_failure_is_a_plain_500(client, monkeypatch):
    def boom(**kwargs):
        raise RuntimeError("secret-ish detail")
    monkeypatch.setattr(api, "intake_call", boom)
    res = post(client, local_case())
    assert res.status_code == 500
    assert res.json() == {"detail": "Intake failed."}
