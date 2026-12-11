import json
from datetime import date, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient

from backend import api, db
from backend.decision import MAX_PROSE_CHARS
from backend.decision_context import DATA, load_policy
from backend.decision_context import load_case, policy_in_effect
from backend.review import case_deadline
from tests.test_db import (SECRET_URL, feature4_run, needs_db, schema_url,  # noqa: F401
                           test_schema, write_runs)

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


CODES = read(DATA / "codes" / "carc_rarc.json")
DETAIL_KEYS = set(api.RUN_DETAIL_KEYS) | {"review", "review_source", "code_rule"}


def in_effect(case_id):
    """The seed policy chunks in effect on the case's date of service."""
    dos = load_case(case_id)["claim"]["claim.date_of_service"]["value"]
    return policy_in_effect(load_policy(), date.fromisoformat(dos))


def correction_run():
    """A synthetic decided correction on DEV-A, built here; never a held-out case."""
    return {**feature4_run(), "case_id": "DEV-A", "action": "correct",
            "criterion_id": "CODE.RARC.MA130", "field_ids": ["remit.rarc"],
            "prose": "The remittance remark codes call for a corrected claim, not an appeal.",
            "ts": "2026-12-05T03:30:00+00:00"}


def test_stored_review_is_returned_as_saved_with_a_recomputed_deadline():
    stored = {"outcome": "appeal_draft", "status": "draft", "anything": [1, 2],
              "deadline": {"deadline": "2027-01-25", "steps": ["saved"]}}
    doc = {**feature4_run(), "review": stored}
    review, source = api.run_review(doc, load_case("DEV-B"), in_effect("DEV-B"), CODES)
    assert source == "stored"
    assert review == {**stored, "deadline": case_deadline(load_case("DEV-B"))}
    assert review["deadline"]["deadline"] == date(2027, 1, 25)
    assert stored["deadline"]["steps"] == ["saved"]  # the saved run is not changed


def test_stored_review_without_its_case_keeps_the_saved_deadline():
    stored = {"outcome": "appeal_draft", "deadline": {"deadline": "2027-01-25", "steps": []}}
    doc = {**feature4_run(), "review": stored}
    assert api.run_review(doc, None, [], CODES) == (stored, "stored")


def test_stored_review_on_a_no_appeal_remittance_shows_no_deadline():
    # A synthetic DEV-A listing MA130, never a held-out case. Its stored review, saved
    # before the rule, still holds a computed date.
    case = load_case("DEV-A")
    case["remit"]["remit.rarc"]["value"] = ["MA130"]
    stored = {"outcome": "correction_note", "prose": "Fix and resubmit.",
              "deadline": {"deadline": "2026-12-21", "steps": ["Deadline: 2026-12-21."]}}
    review, source = api.run_review({**correction_run(), "review": stored}, case,
                                    in_effect("DEV-A"), CODES)
    assert source == "stored" and review["prose"] == "Fix and resubmit."
    assert review["deadline"] == {"no_appeal": ["MA130"]}


def _stored_question_review(question="Please provide documentation of Noninvasive "
                                     "conservative care"):
    # A review saved before the question rule: DEV-A documents conservative care.
    return {"outcome": "documentation_question", "status": "draft", "action": "gather",
            "criterion_id": "L39240.CI.1.c", "field_ids": ["rec.conservative_care"],
            "facts": [{"ref": "rec.conservative_care", "text": "Conservative care: on file."}],
            "prose": "The record may not show enough failed care.", "question": question,
            "check": {"passed": True, "mismatches": []}}


def test_stored_documentation_question_is_recomputed_with_its_check():
    stored = _stored_question_review()
    review, source = api.run_review({**correction_run(), "review": stored},
                                    load_case("DEV-A"), in_effect("DEV-A"), CODES)
    assert source == "stored"
    assert review["question"].startswith("Already on file: Noninvasive conservative care. "
                                         "Please provide any additional documentation for "
                                         "L39240.CI.1.c")
    assert review["check"] == {"passed": True, "mismatches": []}
    assert {k: review[k] for k in ("facts", "prose", "outcome", "status")} == {
        k: stored[k] for k in ("facts", "prose", "outcome", "status")}
    assert stored["question"].startswith("Please provide documentation")  # not written back


def test_stored_question_with_an_unknown_criterion_stays_as_saved():
    stored = {**_stored_question_review(), "criterion_id": "L39240.NOPE"}
    review, _ = api.run_review({**correction_run(), "review": stored},
                               load_case("DEV-A"), in_effect("DEV-A"), CODES)
    assert review["question"] == stored["question"] and review["check"] == stored["check"]


def test_blocked_review_keeps_its_failed_check_and_question():
    # A rejected edit leaves status "blocked" and a failed check; refreshing the question
    # must not replace that check with a passing one.
    failed = {"passed": False,
              "mismatches": [{"where": "prose", "kind": "duration", "text": "8 weeks"}]}
    stored = {**_stored_question_review(), "status": "blocked", "check": failed}
    review, _ = api.run_review({**correction_run(), "review": stored},
                               load_case("DEV-A"), in_effect("DEV-A"), CODES)
    assert review["status"] == "blocked" and review["check"] == failed
    assert review["question"] == stored["question"]


def test_stored_appeal_draft_changes_only_in_its_deadline():
    stored = {"outcome": "appeal_draft", "status": "draft", "question": None,
              "check": {"passed": True, "mismatches": []}, "deadline": {"missing": ["x"]}}
    review, _ = api.run_review({**correction_run(), "review": stored},
                               load_case("DEV-A"), in_effect("DEV-A"), CODES)
    assert review == {**stored, "deadline": review["deadline"]}
    assert review["deadline"]["deadline"] == date(2027, 1, 25)


def test_decision_saved_before_review_is_rebuilt():
    doc = {**feature4_run(), "prose": "The record does not document conservative care."}
    review, source = api.run_review(doc, load_case("DEV-B"), in_effect("DEV-B"), CODES)
    assert source == "rebuilt"
    assert review["outcome"] == "documentation_question" and review["status"] == "draft"
    assert review["facts"] and review["question"].startswith("Please provide documentation")
    assert review["deadline"]["deadline"] == date(2027, 1, 25)


def test_no_decision_rebuilds_to_no_draft_with_a_deadline():
    doc = {**feature4_run(), "outcome": "no_decision", "action": None, "criterion_id": None,
           "field_ids": None, "prose": None, "reason": "No draft generated: blocked_by_cap: x"}
    review, source = api.run_review(doc, load_case("DEV-B"), in_effect("DEV-B"), CODES)
    assert source == "rebuilt" and review["outcome"] == "no_draft"
    assert review["reason"] == "No draft generated: blocked_by_cap: x"
    assert review["deadline"]["deadline"] == date(2027, 1, 25)


def test_synthetic_correction_rebuilds_to_a_correction_note():
    review, source = api.run_review(correction_run(), load_case("DEV-A"), in_effect("DEV-A"), CODES)
    assert source == "rebuilt" and review["outcome"] == "correction_note"
    assert [f["ref"] for f in review["facts"]] == ["CODE.RARC.MA130", "remit.rarc"]


@pytest.mark.parametrize("doc, case", [
    ({**feature4_run(), "criterion_id": "NOPE.1"}, "DEV-B"),
    (feature4_run(), None),
    ({k: v for k, v in feature4_run().items() if k != "field_ids"}, "DEV-B"),
    # F-30: an imported run file can hold any JSON type for the decision's text fields.
    # An appeal checks the criterion id's prefix, so these reached a string method.
    ({**feature4_run(), "action": "appeal", "criterion_id": 5}, "DEV-B"),
    ({**feature4_run(), "action": "appeal", "criterion_id": ["L39240.CI.1.c"]}, "DEV-B"),
    ({**feature4_run(), "action": ["gather"]}, "DEV-B"),
    ({**feature4_run(), "prose": {"text": "x"}}, "DEV-B"),
    # F-39: prose over the decision cap is refused before the prose check runs.
    ({**feature4_run(), "prose": "x" * (MAX_PROSE_CHARS + 1)}, "DEV-B"),
    ({**feature4_run(), "prose": "one hundred and " * 1000}, "DEV-B"),
])
def test_no_review_when_it_cannot_be_built(doc, case):
    assert api.run_review(doc, load_case(case) if case else None,
                          in_effect(case) if case else [], CODES) == (None, None)


def test_rebuild_uses_the_trimmed_prose(monkeypatch):
    # F-40: a short sentence padded with whitespace passes the cap; the padding must
    # not reach the prose check on every rebuild.
    sentence = "The record does not document conservative care."
    seen = []

    def spy(decision, *args, **kwargs):
        seen.append(decision["prose"])
        return real(decision, *args, **kwargs)

    real = api.build_review
    monkeypatch.setattr(api, "build_review", spy)
    doc = {**feature4_run(), "prose": " " * 5000 + sentence + "\n" * 5000}
    review, source = api.run_review(doc, load_case("DEV-B"), in_effect("DEV-B"), CODES)
    assert seen == [sentence]
    assert source == "rebuilt" and review["prose"] == sentence


def test_rebuild_refuses_a_criterion_not_in_effect_on_the_date_of_service():
    # F-21: L39240 starts 2026-04-16, so nothing of it applies to a 2000-01-01 service.
    case = load_case("DEV-B")
    case["claim"]["claim.date_of_service"]["value"] = "2000-01-01"
    policy = policy_in_effect(load_policy(), date(2000, 1, 1))
    doc = {**feature4_run(), "prose": "The record does not document conservative care."}
    assert api.run_review(doc, case, policy, CODES) == (None, None)


def test_a_code_rule_needs_no_policy_in_effect():
    review, source = api.run_review(correction_run(), load_case("DEV-A"), [], CODES)
    assert source == "rebuilt" and review["outcome"] == "correction_note"


def test_rebuilt_correction_uses_the_code_table_it_is_given():
    # F-24: the note's fact and its clickable citation must read the same (database) rule.
    codes = json.loads(json.dumps(CODES))
    codes["rarc"]["MA130"]["paraphrase"] = "Edited paraphrase in the database."
    review, _ = api.run_review(correction_run(), load_case("DEV-A"), in_effect("DEV-A"), codes)
    assert "Edited paraphrase in the database." in review["facts"][0]["text"]
    assert api.code_rule("CODE.RARC.MA130", codes)["paraphrase"] == "Edited paraphrase in the database."


def dated(value, documented=True):
    return {"claim": {"claim.date_of_service": {"label": "Date of service",
                                                "documented": documented, "value": value}}}


@pytest.mark.parametrize("case", [
    None,
    {"claim": {}},
    dated("2026-09-01", documented=False),
    dated(None),
    dated(20260901),
    dated("2026-13-01"),
    dated(""),
])
def test_policy_for_a_rebuild_needs_a_documented_valid_date(monkeypatch, case):
    # F-28: without a usable date of service no policy is in effect, and no query runs.
    calls = []
    monkeypatch.setattr(db, "policy_in_effect", lambda conn, dos: calls.append(dos) or ["x"])
    assert api._policy_for(object(), case) == [] and calls == []


def test_policy_for_a_rebuild_queries_the_documented_date(monkeypatch):
    calls = []
    monkeypatch.setattr(db, "policy_in_effect", lambda conn, dos: calls.append(dos) or ["chunk"])
    assert api._policy_for(object(), dated("2026-09-01")) == ["chunk"]
    assert calls == [date(2026, 9, 1)]


def test_code_rule_lookup():
    assert api.code_rule("CODE.RARC.MA130", CODES) == {
        "criterion_id": "CODE.RARC.MA130", "code_type": "RARC", "code": "MA130",
        "paraphrase": CODES["rarc"]["MA130"]["paraphrase"]}
    assert api.code_rule("L39240.CI.1.c", CODES) is None
    assert api.code_rule(None, CODES) is None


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
    assert set(detail) == DETAIL_KEYS
    assert detail["source_file"] == current.name
    assert detail["doc"] == read(current)
    assert detail["review_outcome"] == "appeal_draft"
    assert detail["review_source"] == "stored" and detail["review"] == read(current)["review"]
    assert detail["code_rule"] is None  # an LCD criterion resolves through /policy

    dev_b = client.get("/runs?case_id=DEV-B").json()
    old_detail = client.get(f"/runs/{dev_b[0]['id']}").json()
    assert old_detail["review_source"] == "rebuilt"
    # The fixture prose says "six weeks", which no cited fact states: the rebuild blocks it.
    assert old_detail["review"]["outcome"] == "blocked"
    assert old_detail["review"]["check"]["mismatches"]
    assert old_detail["review"]["deadline"]["deadline"] == "2027-01-25"
    assert load_case("DEV-B")["label"]["note"] not in json.dumps(old_detail)  # no answer key


@needs_db
def test_correction_run_detail_has_its_code_rule(client, loaded, tmp_path):
    (tmp_path / "DEV-A-correction.json").write_text(json.dumps(correction_run()),
                                                    encoding="utf-8")
    db.import_runs(loaded, tmp_path)
    [run] = client.get("/runs?case_id=DEV-A").json()
    detail = client.get(f"/runs/{run['id']}").json()
    assert detail["review_source"] == "rebuilt"
    assert detail["review"]["outcome"] == "correction_note"
    assert detail["code_rule"] == api.code_rule("CODE.RARC.MA130", CODES)


@needs_db
def test_run_not_found_and_bad_ids(client):
    r = client.get("/runs/999999")
    assert r.status_code == 404
    assert r.json() == {"detail": "Run not found."}
    assert client.get("/runs/abc").status_code == 422
    assert client.get("/runs/0").status_code == 422
    assert client.get(f"/runs/{2**63}").status_code == 422


def test_saved_appeal_citing_no_fields_rebuilds_blocked():
    # F-35: before the fix this rebuilt to a draft backed only by the policy text.
    doc = {**feature4_run(), "case_id": "DEV-A", "action": "appeal",
           "criterion_id": "L39240.CI.1.c", "field_ids": [],
           "prose": "The record documents failed conservative care for the required time."}
    review, source = api.run_review(doc, load_case("DEV-A"), in_effect("DEV-A"), CODES)
    assert source == "rebuilt"
    assert review["outcome"] == "blocked" and review["status"] == "blocked"
    assert review["reason"] == "No draft generated: no field ids were cited"
    assert review["facts"] == []


def _empty_icd10_case():
    # A synthetic DEV-A whose claim lists no diagnosis codes. Never a held-out case.
    case = load_case("DEV-A")
    case["claim"]["claim.icd10"]["value"] = []
    return case


def _stored_blank_fact_review(status="draft", passed=True):
    # A review saved before empty values rendered "none listed".
    return {"outcome": "correction_note", "status": status, "action": "correct",
            "criterion_id": None, "field_ids": ["claim.icd10", "claim.lines"],
            "facts": [{"ref": "claim.icd10", "text": "Diagnosis codes on claim: ."},
                      {"ref": "claim.lines", "text": "Saved CPT text, kept as saved."}],
            "prose": "Add the diagnosis codes and submit the claim again.", "question": None,
            "check": {"passed": passed, "mismatches": [] if passed else
                      [{"where": "prose", "kind": "duration", "text": "8 weeks"}]}}


def test_stored_blank_fact_for_an_empty_value_reads_none_listed():
    stored = _stored_blank_fact_review()
    review, source = api.run_review({**correction_run(), "review": stored},
                                    _empty_icd10_case(), in_effect("DEV-A"), CODES)
    assert source == "stored"
    assert review["facts"] == [
        {"ref": "claim.icd10", "text": "Diagnosis codes on claim: none listed."},
        {"ref": "claim.lines", "text": "Saved CPT text, kept as saved."}]
    assert review["check"] == {"passed": True, "mismatches": []}
    assert stored["facts"][0]["text"] == "Diagnosis codes on claim: ."  # not written back


def test_stored_fact_for_a_non_empty_value_is_never_rendered_again():
    stored = {**_stored_blank_fact_review(),
              "facts": [{"ref": "claim.icd10", "text": "Saved diagnosis text."}]}
    review, _ = api.run_review({**correction_run(), "review": stored},
                               load_case("DEV-A"), in_effect("DEV-A"), CODES)
    assert review["facts"] == stored["facts"]


@pytest.mark.parametrize("status,passed", [("approved", True), ("blocked", False),
                                           ("draft", False)])
def test_approved_or_failed_review_keeps_its_saved_facts(status, passed):
    stored = _stored_blank_fact_review(status=status, passed=passed)
    review, _ = api.run_review({**correction_run(), "review": stored},
                               _empty_icd10_case(), in_effect("DEV-A"), CODES)
    assert review["facts"] == stored["facts"] and review["check"] == stored["check"]


def test_stored_question_on_an_empty_field_refreshes_its_fact_and_question():
    # Both refreshes on one stored draft: the blank fact and the old question.
    stored = {**_stored_question_review(), "field_ids": ["claim.icd10"],
              "facts": [{"ref": "claim.icd10", "text": "Diagnosis codes on claim: ."}]}
    case = _empty_icd10_case()
    review, source = api.run_review({**correction_run(), "review": stored}, case,
                                    in_effect("DEV-A"), CODES)
    criterion = api.find_criterion("L39240.CI.1.c", in_effect("DEV-A"), CODES)
    assert source == "stored"
    assert review["facts"] == [
        {"ref": "claim.icd10", "text": "Diagnosis codes on claim: none listed."}]
    assert review["question"] == api.documentation_question(case, criterion,
                                                            ["claim.icd10"], CODES)
    assert review["question"] != stored["question"]
    assert review["check"] == {"passed": True, "mismatches": []}
    assert stored["facts"][0]["text"] == "Diagnosis codes on claim: ."  # not written back
