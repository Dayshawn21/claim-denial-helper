import json
from datetime import datetime, timezone
from types import SimpleNamespace as NS

import anthropic
import httpx2
import pytest

from backend import call_log
from backend.llm import MODEL, call_model

NOW = datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc)
MESSAGES = [{"role": "user", "content": "hi"}]


class FakeClient:
    def __init__(self, response=None, error=None):
        self.calls = []
        self._response, self._error = response, error
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self._error:
            raise self._error
        return self._response


def usage(iterations=None, inp=1000, out=200):
    return NS(input_tokens=inp, output_tokens=out, cache_creation_input_tokens=0,
              cache_read_input_tokens=0, iterations=iterations)


def response(stop_reason="end_turn", content=None, stop_details=None, model=MODEL, u=None):
    r = NS(model=model, stop_reason=stop_reason, stop_details=stop_details,
           content=content if content is not None else [NS(type="text", text="ok")],
           usage=u or usage())
    r._request_id = "req_test"
    return r


@pytest.fixture
def log(tmp_path, monkeypatch):
    monkeypatch.setenv(call_log.CAP_ENV, "5")
    return tmp_path / "calls.jsonl"


def run(client, log, **kw):
    args = dict(system="sys", messages=MESSAGES, effort="high", client=client,
                now=NOW, log_path=log)
    return call_model(**{**args, **kw})


def logged(log):
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def test_request_shape(log):
    client = FakeClient(response())
    fmt = {"type": "json_schema", "schema": {"type": "object"}}
    run(client, log, output_format=fmt, max_tokens=2000)
    sent = client.calls[0]
    assert sent["model"] == "claude-opus-5-5"
    assert sent["thinking"] == {"type": "adaptive"}
    assert sent["output_config"] == {"effort": "high", "format": fmt}
    # F-16: no server-side fallback, so one call is one billed attempt and the
    # spend cap's single-attempt bound holds.
    assert "fallbacks" not in sent and "betas" not in sent
    assert sent["max_tokens"] == 2000 and sent["system"] == "sys"
    for banned in ("temperature", "top_p", "top_k", "tool_choice"):
        assert banned not in sent


def test_completed_returns_text_and_logs_fields(log):
    content = [NS(type="thinking", thinking=""), NS(type="text", text="hello")]
    result = run(FakeClient(response(content=content)), log)
    assert (result.outcome, result.text, result.reason) == ("completed", "hello", None)
    [entry] = logged(log)
    assert entry["response_model"] == MODEL and entry["effort"] == "high"
    assert entry["input_tokens"] == 1000 and entry["output_tokens"] == 200
    assert entry["cost_usd"] == pytest.approx((1000 * 4 + 200 * 20) / 1_000_000)
    assert entry["fallback_used"] is False and entry["request_id"] == "req_test"
    assert "hello" not in json.dumps(entry)


def test_refusal_does_not_read_content(log):
    class Exploding:
        def __iter__(self):
            raise AssertionError("content read on refusal")

    details = NS(category="bio", explanation="declined")
    result = run(FakeClient(response("refusal", content=Exploding(), stop_details=details)), log)
    assert result.outcome == "refused" and result.text is None
    assert result.reason == "Refused (bio): declined"
    assert logged(log)[0]["refusal_category"] == "bio"


def test_max_tokens_is_truncated(log):
    result = run(FakeClient(response("max_tokens")), log)
    assert result.outcome == "truncated" and result.text is None


def test_unexpected_stop_reason_is_error(log):
    result = run(FakeClient(response("pause_turn")), log)
    assert result.outcome == "error" and "pause_turn" in result.reason


def test_fallback_served_response(log):
    its = [NS(type="message", model=MODEL, input_tokens=10, output_tokens=1,
              cache_creation_input_tokens=0, cache_read_input_tokens=0),
           NS(type="fallback_message", model="claude-opus-4-8", input_tokens=10, output_tokens=5,
              cache_creation_input_tokens=0, cache_read_input_tokens=0)]
    result = run(FakeClient(response(model="claude-opus-4-8", u=usage(its))), log)
    entry = result.log_entry
    assert entry["fallback_used"] is True and entry["response_model"] == "claude-opus-4-8"
    assert entry["cost_usd"] is None  # unpriced fallback model: fail closed
    assert call_log.check_cap(NOW, MODEL, 1000, log) is not None


def test_sdk_error_is_logged_and_returned(log):
    err = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://example.invalid"))
    result = run(FakeClient(error=err), log)
    assert result.outcome == "error" and result.reason.startswith("APIConnectionError")
    [entry] = logged(log)
    assert entry["outcome"] == "error" and entry["input_tokens"] is None


def test_credentials_error_is_logged_and_returned(log):
    result = run(FakeClient(error=anthropic.CredentialsError("bad profile")), log)
    assert result.outcome == "error" and result.reason.startswith("CredentialsError")
    assert logged(log)[0]["outcome"] == "error"


def test_missing_credentials_type_error_is_logged(log):
    err = TypeError('"Could not resolve authentication method. Expected one of api_key"')
    result = run(FakeClient(error=err), log)
    assert result.outcome == "error" and result.reason == "No API credentials found."
    assert logged(log)[0]["outcome"] == "error"


def test_unrelated_type_error_propagates(log):
    with pytest.raises(TypeError, match="unexpected keyword"):
        run(FakeClient(error=TypeError("unexpected keyword argument 'x'")), log)


def test_client_construction_failure_is_logged(log, monkeypatch):
    def broken_client(**kwargs):
        raise anthropic.CredentialsError("cannot load profile")

    monkeypatch.setattr(anthropic, "Anthropic", broken_client)
    result = call_model(system="s", messages=MESSAGES, effort="low", now=NOW, log_path=log)
    assert result.outcome == "error" and "cannot load profile" in result.reason


def test_default_client_never_retries(log, monkeypatch):
    # The cap reserves one attempt; SDK retries would send (and bill) more (F-28).
    built = []

    def client_factory(**kwargs):
        built.append(kwargs)
        return FakeClient(response())

    monkeypatch.setattr(anthropic, "Anthropic", client_factory)
    result = call_model(system="s", messages=MESSAGES, effort="low", now=NOW, log_path=log)
    assert result.outcome == "completed"
    assert built == [{"max_retries": 0}]


def test_cap_refusal_makes_no_call(log, monkeypatch):
    monkeypatch.delenv(call_log.CAP_ENV)
    client = FakeClient(response())
    result = run(client, log)
    assert result.outcome == "blocked_by_cap" and client.calls == []
    assert logged(log)[0]["outcome"] == "blocked_by_cap"


def test_unreadable_log_is_blocked_and_logged(log):
    log.write_text('{"ts": "2026-12-04T10:0', encoding="utf-8")  # process killed mid-write
    client = FakeClient(response())
    result = run(client, log)
    assert result.outcome == "blocked_by_cap" and "unreadable" in result.reason
    assert client.calls == []
    last = log.read_text(encoding="utf-8").splitlines()[-1]
    assert json.loads(last)["outcome"] == "blocked_by_cap"


def test_effort_is_required_and_validated(log):
    with pytest.raises(TypeError):
        call_model(system="s", messages=MESSAGES, client=FakeClient(response()), log_path=log)
    with pytest.raises(ValueError):
        run(FakeClient(response()), log, effort="extreme")


class NestedClient(FakeClient):
    """Makes a second call_model on `inner_log` while its own request is in flight,
    the way a second CLI process would overlap with the first."""

    def __init__(self, inner_log):
        super().__init__(response())
        self.inner_client = FakeClient(response())
        self.inner_log = inner_log
        self.inner = None

    def _create(self, **kwargs):
        self.inner = run(self.inner_client, self.inner_log)
        return super()._create(**kwargs)


def test_overlapping_call_on_the_same_log_is_refused(log):
    # F-36: the cap check and the cost write used to be separate, so two callers
    # could both be admitted against the same remaining budget.
    client = NestedClient(log)
    outer = run(client, log)
    assert outer.outcome == "completed"
    assert client.inner.outcome == "blocked_by_cap"
    assert client.inner.reason.startswith("Another model call is using ")
    assert client.inner_client.calls == []
    assert [e["outcome"] for e in logged(log)] == ["blocked_by_cap", "completed"]


def test_overlapping_call_on_another_log_proceeds(log, tmp_path):
    client = NestedClient(tmp_path / "other.jsonl")
    assert run(client, log).outcome == "completed"
    assert client.inner.outcome == "completed"


def test_lock_is_released_after_success_and_after_an_sdk_error(log):
    assert run(FakeClient(response()), log).outcome == "completed"
    err = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://example.invalid"))
    assert run(FakeClient(error=err), log).outcome == "error"
    with pytest.raises(TypeError):
        run(FakeClient(error=TypeError("unrelated")), log)
    assert run(FakeClient(response()), log).outcome == "completed"


def test_held_lock_blocks_without_contacting_the_api(log):
    with call_log.exclusive(log) as held:
        assert held
        client = FakeClient(response())
        result = run(client, log)
    assert result.outcome == "blocked_by_cap" and client.calls == []
    assert run(FakeClient(response()), log).outcome == "completed"


def test_request_input_counts_toward_the_cap(log, monkeypatch):
    # F-09: a 20,000-byte system prompt adds up to $0.08 to the $0.32 output bound.
    monkeypatch.setenv(call_log.CAP_ENV, "0.35")
    client = FakeClient(response())
    result = run(client, log, system="x" * 20_000)
    assert result.outcome == "blocked_by_cap" and client.calls == []
    assert run(FakeClient(response()), log).outcome == "completed"
