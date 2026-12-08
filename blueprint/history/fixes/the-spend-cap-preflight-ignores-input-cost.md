# Fix: The spend cap preflight ignores input cost

**Type:** Fix
**Status:** verified
**Branch:** fix/the-spend-cap-preflight-ignores-input-cost
**Fixes:** F-09

## The problem

Before every model call, `call_log.check_cap` (`backend/call_log.py:123`) refuses
the call unless spend so far plus the call's worst-case cost fits under
`CDH_DAILY_SPEND_CAP_USD`. But it prices the worst case as output only:
`max_output_cost(model, max_tokens)`, $0.32 for 16,000 tokens. The cost the log
records afterwards also includes input tokens.

A DEV-A decision call is billed about 5,832 input tokens (the logged runs), about
$0.023 at $4 per million. So a call admitted with less than $0.023 to spare can
end above the cap. The cap is the project's only hard guard on spending, so it
should never be passed.

## The fix

Count the request's input in the preflight, using a bound rather than a guess, the
same way output already uses `max_tokens` as its bound:

- **Input bound:** the request's UTF-8 byte count: the system prompt, plus the
  messages and the output format (when given), each serialized as JSON. A token
  always covers at least one byte of text, so the byte count is at or above the
  billed input tokens; JSON quoting and keys add slack that covers the API's
  small per-message framing. Measured for DEV-A: 16,529 bytes against 5,832
  billed tokens.
- **Worst case:** that byte count at the input rate, plus `max_tokens` at the
  output rate. For a DEV-A decision call: $0.066 + $0.32, about $0.39 (was
  $0.32). The refusal reason keeps its wording ("this call could cost up to
  $…"), now with the larger figure.
- **Where:** `pricing.py` replaces `max_output_cost`, which then has no caller,
  with `max_call_cost(model, input_bytes, max_tokens)`; `check_cap` takes `input_bytes` and uses it;
  `llm._call` measures the request it is about to send and passes the count in.
  No network call, no token-counting endpoint, no new setting.

Not chosen: the token-counting API (an extra network call per request, and fake
clients in tests would need it) and a characters-divided-by-four estimate (not a
bound, so a dense request could still pass the cap).

It must not break:

- **Unknown models:** still refused with "No price for …".
- **The lock (F-36):** the check still runs inside the per-log lock.
- **Existing cap tests:** the output-only boundaries in `tests/test_call_log.py`
  keep passing with `input_bytes=0`.
- **Cost after the call:** `cost_usd` and the log entry are unchanged.

**Cost of the change:** each call now reserves about $0.07 more. A full
repeatability round therefore needs a cap of at least spend so far plus the round
(about $0.40) plus one worst-case call (about $0.39, was $0.32). `AGENTS.md`
states that figure, so its Repeatability line changes too. No paid call is made by
this fix or its tests.

## Build steps

- [x] **Price input in the cap check.** Add `max_call_cost` to
  `backend/pricing.py`; give `check_cap` an `input_bytes` parameter (default 0)
  and use `max_call_cost`; in `backend/llm.py`, measure the request's UTF-8
  bytes and pass them. Tests: `max_call_cost` for opus (16,529 bytes and 16,000
  tokens is $0.386116) and an unknown model (None); a `check_cap` boundary where
  output alone fits but output plus input does not, so the call is refused; and a
  `call_model` test with a large system prompt that is refused before the fake
  client is called.

  *Done when:* the new tests fail before the change and pass after, and the
  existing cap and llm tests still pass.

- [x] **Update the cap figure in AGENTS.md.** In the Repeatability check line,
  "one worst-case call (about $0.32)" becomes "about $0.39".

  *Done when:* AGENTS.md states the new figure, and it matches the
  `max_call_cost` value for a DEV-A request.

- [x] **Stop sending server-side fallbacks (F-16).** With `fallbacks="default"`
  one call can be billed for several attempts on a server-defined chain, so no
  client-side reservation can bound it. Your decision (2026-12-08): stop sending
  fallbacks and change the hard rule. Remove `betas=[FALLBACK_BETA]` and
  `fallbacks="default"` from the request in `backend/llm.py` and the unused
  `FALLBACK_BETA`. A policy decline still returns the `refused` outcome, and the
  log still records `fallback_used`. Update KICKOFF.md, project-plan.md,
  build-plan.md and the overview to say fallback is off and why, and refresh
  only the overview's `blueprint:source-hash`.

  *Done when:* `test_request_shape` asserts the request carries no `fallbacks` or
  `betas`, fails before the change and passes after; the plans and overview no
  longer require the fallback; the full suite passes.

## Verify

- `.venv/Scripts/python -m pytest` passes, including the new boundary tests.
- `npm --prefix frontend run lint` and `build` still pass (no frontend change).
- Free check, no API key: with `CDH_DAILY_SPEND_CAP_USD=0.35` and an empty
  temporary log, `check_cap` admits a call with 16,000 output tokens and no input
  (worst case $0.32), and refuses the same call with 16,529 input bytes (about
  $0.39).


<!-- blueprint:completion {"schemaVersion":2,"specBytes":5092,"specSha256":"99f292fdc02b37101f576e8536800e83c2e8bb64c23192e53883531688dd6db3","branch":"refs/heads/fix/the-spend-cap-preflight-ignores-input-cost","head":"dc26015a7a5b03a96bd3222890396d6ecca8014e","baseRef":"refs/heads/master","baseCommit":"dc26015a7a5b03a96bd3222890396d6ecca8014e","sourceTree":"433511011e58228eef49ac796aabd44f28788016","landing":"local-merge","absentOptional":[]} -->

## Findings

### the-spend-cap-preflight-ignores-input-cost/F-09 [P2] closed - The spend cap preflight ignores input cost

**File:** backend/call_log.py:65
**Found:** 2026-12-05 by external review of features 1-5 (reproduced locally)
**Why it matters:** `check_cap` compares spent plus `max_output_cost(model, max_tokens)` to the cap, but the logged cost includes input tokens (about 5,800 per decision call, about $0.023). A call admitted right at the cap can end above it.
**Suggested fix:** Pass an input estimate (for example the request's character count or a token count) into the preflight and add its cost, or document the setting as an output-only guard. Add a test at the boundary.
**Resolution:** Fixed on fix/the-spend-cap-preflight-ignores-input-cost: `check_cap` now takes `input_bytes` and prices the worst case with `pricing.max_call_cost` (input bytes at the input rate plus `max_tokens` at the output rate); `llm._call` passes the UTF-8 size of the system prompt, messages and output format. A DEV-A decision request is 16,529 bytes against 5,832 billed input tokens, so its worst case is $0.386116 (was $0.32). `max_output_cost` had no other caller and was removed. AGENTS.md's repeat-round figure is now about $0.39. New tests in test_pricing, test_call_log and test_llm failed first. Full suite 303 passed, 20 skipped; lint and build pass. Awaiting /audit. Note: F-16 shows the bound covers one attempt only. Re-reviewed 2026-12-08. Single-attempt input reservation and updated repeat-round guidance verified. See F-16 for fallback attempts.

### the-spend-cap-preflight-ignores-input-cost/F-14 [P3] closed - AGENTS.md understates the spend cap a full repeat round needs

**File:** AGENTS.md:96
**Found:** 2026-12-05 by /audit (scope: current; lens: all; independent review)
**Why it matters:** The new Commands entry says the cap "needs room for spend so far plus one worst-case call". That is the condition for the next single call, not for the round. The spec (Step 3) states the real requirement: today's spend plus about $0.40 for the 10 calls plus about $0.32 for the worst-case reservation. A reader who sets the cap from AGENTS.md gets a round that the cap stops partway, after paying for some calls, and that exits 1 without a usable result.
**Suggested fix:** Reword to "the cap needs room for spend so far plus the round (about $0.40) plus one worst-case call (about $0.32)", matching the spec. Docs only; no current requirement is lost.
**Resolution:** Fixed on `fix/repeat-cap-wording-and-test-env`: the AGENTS.md entry now says a full round needs a cap of at least spend so far plus the round (about $0.40) plus one worst-case call (about $0.32). Re-reviewed 2026-12-08. Single-attempt input reservation and updated repeat-round guidance verified. See F-16 for fallback attempts.

### the-spend-cap-preflight-ignores-input-cost/F-16 [P1] closed - The call reservation covers input for only one fallback iteration

**File:** backend/pricing.py:57
**Found:** 2026-12-08 by /audit (scope: current)
**Why it matters:** The request enables server-side fallback and post-call pricing sums each reported iteration. In a fake-client check using the same configured rates for both iterations, a request reserved $0.002152 and completed with $0.002288 logged. Both iterations individually used less input than the estimated bound and their combined output stayed within max_tokens.
**Suggested fix:** Reserve for all allowed billable attempts and their rates. If default fallback has no known bound, require a bounded fallback configuration for cap-protected calls. Add a fake-client boundary test.
**Resolution:** Fixed on fix/the-spend-cap-preflight-ignores-input-cost, by the user's decision on 2026-12-08 to stop sending server-side fallbacks and change the KICKOFF.md hard rule. `fallbacks="default"` is a server-defined chain whose length and models the client cannot know, and each attempt is billed, so no client-side reservation could bound it. `backend/llm.py` no longer sends `betas` or `fallbacks` and `FALLBACK_BETA` is removed; a policy decline still returns the `refused` outcome, and `fallback_used` is still logged. Reproduced before the fix with a fake client: a 38-byte request with `max_tokens=100` was admitted under a $0.00216 cap and logged $0.002304 from two iterations. `test_request_shape` now asserts no `fallbacks` or `betas` and failed first. KICKOFF.md, project-plan.md, build-plan.md and the overview updated; overview source-hash refreshed. Full suite 303 passed, 20 skipped; lint and build pass. Closed 2026-12-08 by /audit (scope: current; all lenses): `backend/llm.py` sends neither `betas` nor `fallbacks`, `check_cap` has one production caller (`llm._call`), which passes the request's byte size, and `test_request_shape` pins the request. One call is one billed attempt, so the F-09 bound covers it. Residual risk, not a defect: the live request shape has not been exercised since the change; the paid smoke call would confirm it.

## Try it now

Run or do (free, no API key needed):

```
CDH_DAILY_SPEND_CAP_USD=0.35 .venv/Scripts/python -c "
import tempfile, pathlib
from datetime import datetime, timezone
from backend import call_log
log = pathlib.Path(tempfile.mkdtemp()) / 'calls.jsonl'
now = datetime.now(timezone.utc)
print(call_log.check_cap(now, 'claude-opus-5-5', 16_000, log))
print(call_log.check_cap(now, 'claude-opus-5-5', 16_000, log, input_bytes=16_529))"
.venv/Scripts/python -m pytest tests/test_llm.py -q -k request_shape
```

Expected:

```
None
Daily spend cap $0.35 would be exceeded: spent $0.0000, this call could cost up to $0.3861.
1 passed, 18 deselected
```

This proves: the same call fits a $0.35 cap on output alone but is refused once a
DEV-A-sized request (16,529 bytes) is counted as input, and the request sends no
server-side fallbacks, so one call is one billed attempt.
