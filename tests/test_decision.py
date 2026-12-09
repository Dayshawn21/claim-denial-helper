import hashlib
import json

import pytest

from backend import decision
from backend.decision import (MAX_PROSE_CHARS, NO_DRAFT, decide, decision_schema,
                              parse_decision)
from backend.decision_context import build_context, load_case, load_codes, load_policy
from backend.llm import CallResult
from tests.test_prose_check import DEV_A_PROSE, DEV_B_PROSE

CTX = build_context(load_case("DEV-A"), load_policy(), load_codes())
VALID = {"action": "appeal", "criterion_id": "L39240.CI.1.c",
         "field_ids": ["rec.conservative_care", "rec.pain.onset_date"],
         "prose": "The record documents the failed conservative care the policy requires."}
LOG = {"outcome": "x", "response_model": "claude-opus-5-5"}


class FakeCall:
    def __init__(self, outcome="completed", text=None, reason=None):
        self.kwargs = []
        self.result = CallResult(outcome=outcome, text=text, reason=reason, log_entry=LOG)

    def __call__(self, **kwargs):
        self.kwargs.append(kwargs)
        return self.result


def test_schema_shape():
    schema = decision_schema(CTX)
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])
    props = schema["properties"]
    assert props["action"]["enum"] == ["correct", "gather", "appeal"]
    assert props["criterion_id"]["anyOf"][0]["enum"] == CTX["allowed_criterion_ids"]
    assert {"type": "null"} in props["criterion_id"]["anyOf"]
    assert props["field_ids"]["items"]["enum"] == CTX["allowed_field_ids"]


def test_valid_response_is_decided_and_arguments_reach_call():
    fake = FakeCall(text=json.dumps(VALID))
    result = decide("DEV-A", effort="medium", call=fake)
    assert result["outcome"] == "decided" and result["reason"] is None
    assert (result["action"], result["criterion_id"]) == ("appeal", "L39240.CI.1.c")
    assert result["field_ids"] == VALID["field_ids"] and result["call"] == LOG
    sent = fake.kwargs[0]
    assert sent["effort"] == "medium" and sent["max_tokens"] == 16000
    assert sent["output_format"] == {"type": "json_schema", "schema": decision_schema(CTX)}
    assert json.loads(sent["messages"][0]["content"])["case_id"] == "DEV-A"
    assert sent["system"] == decision.PROMPT_PATH.read_text(encoding="utf-8")


@pytest.mark.parametrize("outcome", ["refused", "truncated", "error", "blocked_by_cap"])
def test_non_completed_outcomes_are_no_decision(outcome):
    result = decide("DEV-A", call=FakeCall(outcome=outcome, reason="why"))
    assert result["outcome"] == "no_decision" and result["action"] is None
    assert result["reason"] == f"{NO_DRAFT}{outcome}: why" and result["call"] == LOG


@pytest.mark.parametrize("text, problem", [
    ("not json", "not valid JSON"),
    (json.dumps({**VALID, "extra": 1}), "expected fields"),
    (json.dumps({**VALID, "action": "resubmit"}), "unknown action"),
    (json.dumps({**VALID, "criterion_id": "L39240.CI.99"}), "unknown criterion"),
    (json.dumps({**VALID, "field_ids": ["rec.made_up"]}), "unknown field ids"),
    (json.dumps({**VALID, "field_ids": []}), "no field ids"),
    (json.dumps({**VALID, "prose": "  "}), "prose was empty"),
])
def test_invalid_output_is_no_decision(text, problem):
    result = decide("DEV-A", call=FakeCall(text=text))
    assert result["outcome"] == "no_decision" and problem in result["reason"]
    assert result["reason"].startswith(NO_DRAFT)


@pytest.mark.parametrize("prose", [
    "x" * (MAX_PROSE_CHARS + 1),
    # F-20: a long run of number words would make the prose check backtrack.
    "one hundred and " * 1000,
])
def test_prose_over_the_cap_is_no_decision(prose):
    data, problem = parse_decision(json.dumps({**VALID, "prose": prose}), CTX)
    assert data is None and problem == f"the prose was longer than {MAX_PROSE_CHARS} characters"
    result = decide("DEV-A", call=FakeCall(text=json.dumps({**VALID, "prose": prose})))
    assert result["outcome"] == "no_decision" and "longer than" in result["reason"]


def test_prose_at_the_cap_parses_and_whitespace_does_not_count():
    prose = "  " + "x" * MAX_PROSE_CHARS + "\n"
    data, problem = parse_decision(json.dumps({**VALID, "prose": prose}), CTX)
    assert problem is None and data["prose"] == prose


@pytest.mark.parametrize("case_id, action, field_ids, prose", [
    ("DEV-A", "appeal", ["rec.conservative_care", "rec.pain.onset_date"], DEV_A_PROSE),
    ("DEV-B", "gather", ["rec.conservative_care"], DEV_B_PROSE),
])
def test_stored_dev_prose_still_parses(case_id, action, field_ids, prose):
    ctx = build_context(load_case(case_id), load_policy(), load_codes())
    text = json.dumps({**VALID, "action": action, "field_ids": field_ids, "prose": prose})
    data, problem = parse_decision(text, ctx)
    assert problem is None and data["prose"] == prose


def test_null_criterion_is_allowed_outside_appeal():
    data, problem = parse_decision(
        json.dumps({**VALID, "action": "gather", "criterion_id": None}), CTX)
    assert problem is None and data["criterion_id"] is None


def test_held_out_case_is_refused_before_any_call():
    fake = FakeCall(text=json.dumps(VALID))
    with pytest.raises(ValueError):
        decide("HO-01", call=fake)
    assert fake.kwargs == []


def test_no_lcd_in_effect_makes_no_call(monkeypatch):
    def early_case(case_id, **kw):
        case = load_case(case_id, **kw)
        case["claim"]["claim.date_of_service"]["value"] = "2026-01-15"
        return case

    monkeypatch.setattr(decision, "load_case", early_case)
    fake = FakeCall(text=json.dumps(VALID))
    result = decide("DEV-A", call=fake)
    assert fake.kwargs == [] and result["call"] is None
    assert result["reason"] == NO_DRAFT + "no stored policy version in effect on 2026-01-15"


def test_appeal_without_criterion_is_no_decision():
    fake = FakeCall(text=json.dumps({**VALID, "criterion_id": None}))
    result = decide("DEV-A", call=fake)
    assert result["outcome"] == "no_decision"
    assert result["reason"] == f"{NO_DRAFT}an appeal must cite a policy criterion"


@pytest.mark.parametrize("action", ["gather", "correct"])
def test_null_criterion_stays_valid_for_gather_and_correct(action):
    fake = FakeCall(text=json.dumps({**VALID, "action": action, "criterion_id": None}))
    result = decide("DEV-A", call=fake)
    assert result["outcome"] == "decided" and result["criterion_id"] is None


def test_prompt_explains_the_coverage_check():
    assert "icd10_coverage" in CTX["model_input"]["derived_by_code"]
    assert "`icd10_coverage`" in decision.PROMPT_PATH.read_text(encoding="utf-8")


def test_appeal_on_a_code_rule_is_rejected_but_correct_is_not():
    # DEV-A carries no MA130, so add the code rule to the allowed ids as a case with it would.
    ctx = {**CTX, "allowed_criterion_ids": [*CTX["allowed_criterion_ids"], "CODE.RARC.MA130"]}
    appeal = json.dumps({**VALID, "criterion_id": "CODE.RARC.MA130"})
    assert parse_decision(appeal, ctx) == (None, "an appeal cannot rest on a code rule")
    correct = json.dumps({**VALID, "action": "correct", "criterion_id": "CODE.RARC.MA130"})
    assert parse_decision(correct, ctx)[1] is None


def _with_ma130(case):
    case = json.loads(json.dumps(case))
    case["remit"]["remit.rarc"]["value"] = ["N115", "MA130"]
    return case


MA130_CTX = build_context(_with_ma130(load_case("DEV-A")), load_policy(), load_codes())


def test_no_appeal_codes_come_from_the_remittance():
    assert CTX["no_appeal_codes"] == []
    assert MA130_CTX["no_appeal_codes"] == ["MA130"]
    assert "no_appeal_codes" not in MA130_CTX["model_input"]


def test_appeal_on_a_valid_lcd_criterion_is_rejected_when_the_remit_has_no_appeal_rights():
    assert parse_decision(json.dumps(VALID), MA130_CTX) == (
        None, "the remittance says the claim has no appeal rights (MA130)")
    for action in ("correct", "gather"):
        assert parse_decision(json.dumps({**VALID, "action": action}), MA130_CTX)[1] is None


def test_decide_gives_no_draft_for_an_appeal_without_appeal_rights(monkeypatch):
    monkeypatch.setattr(decision, "load_case", lambda cid, **kw: _with_ma130(load_case(cid, **kw)))
    result = decide("DEV-A", call=FakeCall(text=json.dumps(VALID)))
    assert result["outcome"] == "no_decision"
    assert result["reason"] == (
        NO_DRAFT + "the remittance says the claim has no appeal rights (MA130)")


def test_prompt_explains_both_kinds_of_null_duration():
    # F-37: since F-34 a null duration comes with `missing` or `reversed`; the prompt
    # must not tell the model that every null means undocumented inputs.
    prompt = decision.PROMPT_PATH.read_text(encoding="utf-8")
    assert "`missing`" in prompt and "`reversed`" in prompt
    assert "A null value means the inputs it needs are not documented" not in prompt
    # The same sentence covers `icd10_coverage`, which is not a duration.
    assert "the duration is unknown" not in prompt
    assert "the value is unknown" in prompt


def test_the_prompt_fingerprint_ignores_the_checkout_line_endings(tmp_path):
    lf, crlf = tmp_path / "lf.md", tmp_path / "crlf.md"
    lf.write_bytes(b"Decide.\nCite fields.\n")
    crlf.write_bytes(b"Decide.\r\nCite fields.\r\n")
    want = hashlib.sha256(b"Decide.\nCite fields.\n").hexdigest()
    assert decision.prompt_sha256(lf) == decision.prompt_sha256(crlf) == want


def test_the_prompt_fingerprint_is_of_the_system_prompt_sent():
    ctx = build_context(load_case("DEV-A"), load_policy(), load_codes())
    sent = decision.decision_request(ctx)["system"]
    assert decision.prompt_sha256() == hashlib.sha256(sent.encode("utf-8")).hexdigest()
