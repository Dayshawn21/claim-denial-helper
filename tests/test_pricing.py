from types import SimpleNamespace as NS

import pytest

from backend.pricing import cost_usd, max_call_cost


def usage(**kw):
    base = dict(input_tokens=0, output_tokens=0, cache_creation_input_tokens=0,
                cache_read_input_tokens=0, iterations=None)
    return NS(**{**base, **kw})


def test_plain_opus_usage():
    u = usage(input_tokens=1_000_000, output_tokens=100_000)
    assert cost_usd("claude-opus-5-5", u) == pytest.approx(4.00 + 2.00)


def test_cache_tokens_priced_separately():
    u = usage(input_tokens=1000, cache_creation_input_tokens=2000, cache_read_input_tokens=10_000)
    expected = (1000 * 4.00 + 2000 * 5.00 + 10_000 * 0.20) / 1_000_000
    assert cost_usd("claude-opus-5-5", u) == pytest.approx(expected)


def test_missing_token_fields_count_as_zero():
    u = NS(input_tokens=500, output_tokens=None)
    assert cost_usd("claude-opus-5-5", u) == pytest.approx(500 * 4.00 / 1_000_000)


def test_iterations_summed_per_model():
    first = NS(type="message", model="claude-opus-5-5", input_tokens=1000, output_tokens=100,
               cache_creation_input_tokens=0, cache_read_input_tokens=0)
    second = NS(type="fallback_message", model="claude-opus-5-5", input_tokens=2000,
                output_tokens=200, cache_creation_input_tokens=0, cache_read_input_tokens=0)
    u = usage(input_tokens=3000, output_tokens=300, iterations=[first, second])
    expected = (3000 * 4.00 + 300 * 20.00) / 1_000_000
    assert cost_usd("claude-opus-5-5", u, requested_model="claude-opus-5-5") == pytest.approx(expected)


def test_unpriced_fallback_model_is_none():
    first = NS(type="message", model="claude-opus-5-5", input_tokens=10, output_tokens=1,
               cache_creation_input_tokens=0, cache_read_input_tokens=0)
    second = NS(type="fallback_message", model="claude-opus-4-8", input_tokens=10,
                output_tokens=1, cache_creation_input_tokens=0, cache_read_input_tokens=0)
    assert cost_usd("claude-opus-4-8", usage(iterations=[first, second]),
                    requested_model="claude-opus-5-5") is None


def test_unknown_model_is_none():
    assert cost_usd("claude-unknown", usage(input_tokens=10)) is None


def test_max_call_cost_adds_the_input_bound():
    # F-09: a DEV-A decision request is 16,529 bytes; each byte is priced as one input token.
    assert max_call_cost("claude-opus-5-5", 16_529, 16_000) == pytest.approx(0.386116)
    assert max_call_cost("claude-opus-5-5", 0, 16_000) == pytest.approx(0.32)
    assert max_call_cost("claude-unknown", 10, 100) is None


def _it(type_, model, inp, out):
    return NS(type=type_, model=model, input_tokens=inp, output_tokens=out,
              cache_creation_input_tokens=0, cache_read_input_tokens=0)


def test_unattributed_iteration_priced_at_requested_model():
    # F-04: with no fallback in the response, an iteration naming no model ran on
    # the requested model.
    u = usage(iterations=[_it("message", None, 1000, 100), _it("message", None, 2000, 200)])
    expected = (3000 * 4.00 + 300 * 20.00) / 1_000_000
    assert cost_usd("claude-opus-5-5", u, requested_model="claude-opus-5-5") == pytest.approx(expected)


def test_unattributed_iteration_in_fallback_response_is_none(monkeypatch):
    # F-04: in a fallback-served response an unnamed `message` hop may be the declined
    # requested-model hop or an earlier tool-loop hop on the fallback (SDK docstring of
    # BetaFallbackMessageIterationUsage), so its rate is unknown: fail closed.
    import backend.pricing as pricing
    monkeypatch.setitem(pricing.PRICES, "claude-cheap",
                        {"input": 1.00, "output": 5.00, "cache_write": 1.25, "cache_read": 0.10})
    u = usage(iterations=[_it("message", None, 1000, 100),
                          _it("fallback_message", "claude-cheap", 2000, 200)])
    assert cost_usd("claude-cheap", u, requested_model="claude-opus-5-5") is None


def test_named_iterations_in_fallback_response_priced_per_model(monkeypatch):
    import backend.pricing as pricing
    monkeypatch.setitem(pricing.PRICES, "claude-cheap",
                        {"input": 1.00, "output": 5.00, "cache_write": 1.25, "cache_read": 0.10})
    u = usage(iterations=[_it("message", "claude-opus-5-5", 1000, 100),
                          _it("message", "claude-cheap", 500, 50),
                          _it("fallback_message", "claude-cheap", 2000, 200)])
    expected = (1000 * 4.00 + 100 * 20.00 + 2500 * 1.00 + 250 * 5.00) / 1_000_000
    assert cost_usd("claude-cheap", u, requested_model="claude-opus-5-5") == pytest.approx(expected)

def test_unattributed_iteration_without_requested_model_is_none():
    it = NS(type="message", model=None, input_tokens=10, output_tokens=1,
            cache_creation_input_tokens=0, cache_read_input_tokens=0)
    assert cost_usd("claude-opus-5-5", usage(iterations=[it])) is None
