# Feature: Model call wrapper

**From build-plan:** feature 3
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/model-call-wrapper`

## Goal

One function that every model call in the project goes through. It sends the request
to `claude-opus-5-5` with thinking on, an explicit effort, and the server-side
fallback enabled, checks `stop_reason` before reading content, logs every call, and
refuses to call when the daily spend cap would be exceeded. Features 4 to 6 and the
eval build on it, and KICKOFF requires logging "from the very first live call".

## In scope

- `anthropic` Python SDK added as a dependency.
- Price table and cost calculation from response usage, per model.
- Append-only local call log and a daily spend total read from it.
- Daily spend cap checked before every live call.
- Wrapper call: request shape, outcome classification, log entry, return value.
- One user-approved live smoke call that proves the log captures a real response.
- Added during implementation at the user's request: a git-ignored `.env` with a
  committed `.env.example`, loaded by `backend/env.py` from entry-point scripts only
  (`tests/test_env.py`).

## Out of scope

- The decision prompt, schema and case/policy context (feature 4).
- Rendering facts, prose checks, the "No draft generated" display (feature 5).
- Repeatability runs (feature 6), Postgres storage (feature 7).
- Streaming, prompt caching tuning, retries beyond the SDK defaults.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then produce one review packet.
`workflow.checkpointCommits` is `disabled`, so no per-step commits. `/complete` makes
the final feature commit. Split any diff that is too large to review.

## Build steps

- [x] **Step 1 - SDK dependency and pricing** - add `anthropic` to `pyproject.toml`
  dependencies and install it in `.venv`; record the installed version as the minimum.
  Add `backend/pricing.py` with a per-model price table (USD per million tokens) and
  `cost_usd(model, usage)` covering input, output, cache-write and cache-read tokens.
  When `usage.iterations` is present, sum per-iteration cost using each iteration's
  model. An unknown model returns `None`, never a guessed price.
  *Done when:* `tests/test_pricing.py` passes for a plain Opus 5.5 usage, a usage with
  cache tokens, a two-iteration fallback usage, and an unknown model returning `None`;
  `import anthropic` works in `.venv` and the installed version supports
  `client.beta.messages.create(..., betas=[...], fallbacks="default")` (check the SDK
  source or signature; if not, upgrade before continuing).
- [x] **Step 2 - Call log and spend cap** - add `backend/call_log.py`: `append(entry)`
  writes one JSON object per line to the log file; `spent_today(now)` sums `cost_usd`
  for entries whose UTC date equals `now`'s UTC date; `check_cap(now, max_tokens)`
  returns allowed or a refusal reason. The cap comes from `CDH_DAILY_SPEND_CAP_USD`.
  *Done when:* `tests/test_call_log.py` passes for: empty log spends 0; entries from
  another UTC day are ignored; a call is refused when spent plus worst-case output
  cost exceeds the cap; a call is refused when the cap env var is unset or not a
  positive number; an entry with `cost_usd: null` blocks further calls that day.
- [x] **Step 3 - Wrapper** - add `backend/llm.py` with `call_model(...)` (contract
  below). It checks the cap, calls `client.beta.messages.create` with
  `model="claude-opus-5-5"`, `thinking={"type": "adaptive"}`,
  `output_config={"effort": effort, ...format}`, `betas=["server-side-fallback-2026-07-01"]`,
  `fallbacks="default"`, classifies the outcome from `stop_reason`, appends one log
  entry, and returns a `CallResult`. The client is injectable for tests.
  *Done when:* `tests/test_llm.py` passes with a fake client for: `end_turn` returns
  text and logs `response.model`, effort, tokens and cost; `refusal` returns outcome
  `refused` with the `stop_details` category and no content read; `max_tokens` returns
  `truncated`; a fallback-served response (an iteration of type `fallback_message`)
  logs `fallback_used: true` and the serving model; an SDK exception returns outcome
  `error` with the exception class and message in `reason`, and is logged with null
  tokens; a
  cap refusal makes no API call and logs `blocked_by_cap`; omitting `effort` is a
  `TypeError`. The full suite stays green.
- [x] **Step 4 - Live smoke call (needs your yes)** - add `scripts/smoke_call.py`:
  one short prompt through `call_model` at effort `low`, `max_tokens` 1024, printing
  the outcome and the log entry. Run it once only after the user approves the spend
  and an API credential is available (env var or `ant auth` profile).
  *Done when:* the log holds one entry from a real response with a non-empty `model`,
  effort `low`, token counts and a cost; or, if the user declines, the step is marked
  skipped and the live check is listed as not run.
- [x] **Step 5 - Repair review findings F-01 and F-02** - F-01: build the client inside
  the `try` and catch `anthropic.AnthropicError` (covers `APIError` and
  `CredentialsError`) plus the SDK's missing-credentials `TypeError`, so these return
  outcome `error` and are logged; any other `TypeError` still raises. F-02: anchor the
  default call log path to the project root, and resolve a relative `CDH_CALL_LOG`
  against the root.
  *Done when:* new tests show a `CredentialsError` and a missing-credentials request
  each return `error` with a log entry, an unrelated `TypeError` propagates, and the
  default and relative log paths resolve under the project root regardless of the
  working directory; the full suite passes.

## Files / areas

- `pyproject.toml` - add `anthropic` dependency
- `.gitignore` - add `var/`
- `backend/pricing.py`, `backend/call_log.py`, `backend/llm.py` - new
- `tests/test_pricing.py`, `tests/test_call_log.py`, `tests/test_llm.py` - new
- `scripts/smoke_call.py` - new
- `AGENTS.md` Commands - add the `anthropic` install and the smoke-call command

## Data / contracts

**`call_model` signature**

```python
call_model(
    *, system: str, messages: list[dict], effort: str,
    max_tokens: int = 16000, output_format: dict | None = None,
    client=None, now: datetime | None = None, log_path: Path | None = None,
) -> CallResult
```

- `effort` is required, one of `low | medium | high | xhigh | max`; anything else is a
  `ValueError` before any call.
- `output_format`, when given, goes in `output_config["format"]` unchanged. Feature 4
  defines the schema.

**`CallResult`** (dataclass)

- `outcome`: `completed | refused | truncated | blocked_by_cap | error`
- `text`: concatenated `text` blocks for `completed`, else `None`
- `reason`: `None` for `completed`; otherwise a short human-readable reason
  (refusal category and explanation, `max_tokens`, cap message, exception class and message)
- `log_entry`: the dict that was written

**Log entry** (one JSON object per line, `var/model_calls.jsonl` by default,
overridable with `CDH_CALL_LOG`)

| Field | Type | Notes |
| --- | --- | --- |
| `ts` | ISO 8601 UTC string | from `now` |
| `requested_model` | string | always `claude-opus-5-5` |
| `response_model` | string or null | `response.model`, the model that actually answered |
| `effort` | string | as sent |
| `fallback_used` | bool or null | true when `usage.iterations` has a `fallback_message` entry |
| `outcome` | string | as in `CallResult` |
| `stop_reason` | string or null | |
| `refusal_category` | string or null | `stop_details.category` when refused |
| `input_tokens`, `output_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens` | int or null | from `response.usage` |
| `cost_usd` | float or null | null when any served model is not in the price table |
| `request_id` | string or null | `response._request_id` |

The log never contains the prompt or response text. Cases are synthetic, but traces
stay content-free by default.

**Pricing** (USD per million tokens, Claude API first-party, from the claude-api
skill table cached 2026-11-03): `claude-opus-5-5` input 4.00, output 20.00, cache read
0.20, 5-minute cache write 5.00 (1.25x input). Fallback models under `"default"`
routing are chosen by the server; any model not in the table yields `cost_usd: null`.

**Spend cap**

- `CDH_DAILY_SPEND_CAP_USD` must be set to a positive number; otherwise every live
  call is refused. There is no built-in default amount.
- Day boundary is the UTC date.
- Before a call: refuse when `spent_today + max_tokens * output_price` exceeds the cap.
  Input cost is not estimated pre-call.
- Any entry today with `cost_usd: null` refuses further calls that day until the price
  table covers that model (fail closed).

## Testing

pytest is configured, so steps 1 to 3 each ship passing tests. No test makes a live
API call: `tests/test_llm.py` uses a fake client object returning SDK-shaped responses,
and every test passes its own `log_path` in a temp directory and its own `now`.

- `tests/test_pricing.py` - cost math, iterations, unknown model.
- `tests/test_call_log.py` - append, UTC day filter, cap refusals, null-cost fail-closed.
- `tests/test_llm.py` - request shape sent to the client (model, thinking, effort,
  betas, fallbacks, format passthrough), each outcome, log fields, cap blocking.
- Step 4 is the only live evidence and runs only with the user's approval.

Run: `.venv/Scripts/python -m pytest`.

## Notes for the AI

- Never send `thinking: {"type": "disabled"}`, `budget_tokens`, `temperature`,
  `top_p`, `top_k`, an assistant prefill, or a forced `tool_choice`: all return 400 on
  Opus 5.5.
- Check `stop_reason` before reading `content`. Guard `stop_details` (null unless refused).
- Use the SDK's typed exceptions; don't string-match error messages.
- The model id string is `claude-opus-5-5` exactly, no date suffix.
- Write the log entry for every outcome, including `blocked_by_cap` and `error`.
- Keep functions under 50 lines; no comments that restate code; no em dashes.
- Do not run step 4 without an explicit yes in chat for that run.

## Open questions

- **Log location before Postgres.** This spec uses a gitignored JSON Lines file
  (`var/model_calls.jsonl`) until feature 7. Confirm, or say if logs should move
  into Postgres earlier.
- **Daily cap amount.** You set `CDH_DAILY_SPEND_CAP_USD`; the spec has no default.
  What value do you want for local development?


<!-- blueprint:completion {"schemaVersion":2,"specBytes":10434,"specSha256":"7c6a6540fee1438cb3140167e63854a928a57c229412bec000bb533649745005","branch":"refs/heads/feature/model-call-wrapper","head":"e05bb6b98c476e4352997ceb5d67cb1ef8811081","baseRef":"refs/heads/master","baseCommit":"0a65d337296817dab5b99c162f35e860aac3b866","sourceTree":"3e2bd21e6ecc508cdc345418ccd15276f628d96c","landing":"local-merge","absentOptional":[]} -->

## Findings

### 3/F-01 [P2] closed - Non-APIError SDK failures escape call_model unlogged

**File:** backend/llm.py:53
**Found:** 2026-12-04 by /audit (scope: current; lens: quality, tests; independent review)
**Why it matters:** The spec says an SDK exception returns outcome `error` and that a log entry is written for every outcome. `call_model` catches only `anthropic.APIError`. In the installed SDK (2.17.0), missing credentials raise `TypeError` ("Could not resolve authentication method", `_client.py` header validation at request time) and credential-profile problems raise `anthropic.CredentialsError`, a subclass of `AnthropicError` but not `APIError`. Client construction at line 46 is also outside the `try`. These paths propagate to the caller with no log entry and no `CallResult`. No money is spent on these paths, so the cap is not bypassed, but the "log every call" contract has a hole and callers in features 4 to 6 would see an exception instead of outcome `error`. `tests/test_llm.py` only exercises `APIConnectionError`.
**Suggested fix:** Move client construction inside the `try` and catch `anthropic.AnthropicError` (covers `CredentialsError` and all `APIError`s); decide explicitly whether the SDK's no-auth `TypeError` should also map to outcome `error` (catching it narrowly around the create call). Add a test with a fake client raising a non-`APIError` `AnthropicError` asserting outcome `error` and one log line.
**Resolution:** Fixed in spec step 5: client built inside the try; catches `anthropic.AnthropicError` and the SDK missing-credentials TypeError (other TypeErrors still raise). Tests: test_credentials_error_is_logged_and_returned, test_missing_credentials_type_error_is_logged, test_unrelated_type_error_propagates, test_client_construction_failure_is_logged. Closed 2026-12-04 by independent /audit re-review (fresh subagent, target e05bb6b): backend/llm.py:48-60 builds the client inside the `try`, catches `anthropic.AnthropicError`, and maps only the SDK's missing-credentials `TypeError` (message verified in installed SDK 2.17.0 `_client.py`) to outcome `error`; other `TypeError`s re-raise. Every path returns through `_finish`, which logs. No new defect found in the repair.

### 3/F-02 [P2] closed - Default call log path depends on the process working directory

**File:** backend/call_log.py:12
**Found:** 2026-12-04 by /audit (scope: current; lens: security, quality; independent review)
**Why it matters:** `DEFAULT_LOG_PATH = Path("var/model_calls.jsonl")` is relative, so the log, and therefore the daily spend total that `check_cap` reads, is resolved against whatever directory the process starts in. Running `scripts/smoke_call.py` (or a later FastAPI server or eval script) from a different directory writes to and reads from a different `var/` folder, so each directory gets its own fresh daily budget and the cap is silently undercounted. `backend/env.py` already anchors `.env` to the project root, so the two defaults are inconsistent. The spend cap is a stated safety control in the project overview.
**Suggested fix:** Anchor the default to the project root the same way `env.py` does, e.g. `Path(__file__).resolve().parent.parent / "var" / "model_calls.jsonl"`, and resolve a relative `CDH_CALL_LOG` against the project root too. Add a test that the default path is absolute. No current requirement is lost.
**Resolution:** Fixed in spec step 5: default log path anchored to the project root; a relative CDH_CALL_LOG resolves against the root. Tests: test_default_log_path_is_under_project_root, test_relative_env_log_path_resolves_against_root. Closed 2026-12-04 by independent /audit re-review (fresh subagent, target e05bb6b): backend/call_log.py:13-22 anchors `DEFAULT_LOG_PATH` at `PROJECT_ROOT` and `log_path()` resolves any relative override or `CDH_CALL_LOG` against the root; absolute paths pass through. Both tests chdir to a temp dir and pass. No new defect found in the repair.

## Independent review

**Status:** passed
**Target commit:** e05bb6b98c476e4352997ceb5d67cb1ef8811081
**Base commit:** 0a65d337296817dab5b99c162f35e860aac3b866
**Base ref:** master
**Spec hash:** 7c6a6540fee1438cb3140167e63854a928a57c229412bec000bb533649745005
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** runtime default (exact model not known until reviewer starts)
**Requested execution:** automatic
**Requested at:** 2026-12-04T19:35:26Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-04T19:37:23Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `0a65d33..e05bb6b` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD`: pass (equals Target commit e05bb6b98c476e4352997ceb5d67cb1ef8811081)
- `git merge-base master e05bb6b98c476e4352997ceb5d67cb1ef8811081`: pass (equals Base commit 0a65d337296817dab5b99c162f35e860aac3b866)
- `sha256sum blueprint/context/current-feature.md`: pass (equals Spec hash; spec is tracked, no snapshot field)
- `git status --porcelain=v1 --untracked-files=all`: pass (only blueprint/context/review.md and blueprint/context/findings.md differ)
- `git diff 0a65d337296817dab5b99c162f35e860aac3b866..e05bb6b98c476e4352997ceb5d67cb1ef8811081`: reviewed in full (14 files)
- `.venv/Scripts/python -m pytest`: pass (61 passed)
- Lint, typecheck, build, security scanner, performance command: unavailable (none declared in AGENTS.md)
- `/check`: not run (not required by this request)

### Evidence

- Spec contract cross-checked against backend/llm.py: request shape (model, adaptive thinking, effort, format passthrough, fallback beta, `fallbacks="default"`), no banned parameters, `stop_reason` checked before `content`, log entry written on every returned outcome, effort validated before any call.
- Installed SDK 2.17.0 source confirmed: `client.beta.messages.create` accepts `fallbacks`; iteration types `message` and `fallback_message` exist; the missing-credentials `TypeError` text matched in backend/llm.py appears in `anthropic/_client.py`.
- backend/call_log.py: cap fails closed when unset or non-positive, on a priced-null entry today, and on an unpriced requested model; default and relative log paths anchor at the project root.
- Security: `.env` and `var/` are git-ignored; only `.env.example` is tracked with an empty key; log entries hold no prompt or response text and no exception text.
- Step 4 live evidence present in the ignored call log: one `completed` entry with response model, effort `low`, token counts and a cost (read field names and values only; `.env` not read).
- Reproduced F-03 locally with a temp log containing a truncated line: `check_cap` raised `JSONDecodeError`.
- No em dash, en dash or ellipsis characters in added lines outside blueprint/.
- F-01 and F-02 repaired code re-examined; both closed.

### Findings

- F-01 [P2] closed
- F-02 [P2] closed
- F-03 [P3] open - malformed call log line makes every call raise before logging (backend/call_log.py:36)
- F-04 [P3] open - unattributed fallback iterations priced at the serving model's rate (backend/pricing.py:44)

### Remaining risk

- No lint, typecheck, build, security-scan or performance command is declared; those signals are unavailable.
- `/check` was not run (not required).
- Spend cap is not atomic: concurrent calls (a later FastAPI server) can each pass `check_cap` before either logs. Unverified; single-process use today.
- Pre-call estimate covers `max_tokens` output only, per spec; a declined primary hop plus a fallback hop, or large input, can push one call past the cap.
- Cache writes are priced at the 5-minute rate; 1-hour TTL cache writes would be under-costed if prompt caching is enabled later.
- `check_cap` parses the whole log on every call; cost grows with log size until feature 7 moves logs to Postgres. Unverified at current scale.
- The missing-credentials mapping depends on the SDK's `TypeError` message text; an SDK change would make that case raise instead of returning `error` (fails loudly, not silently).
- Live API behavior beyond the single approved smoke call was not exercised; the reviewer made no live calls.

## Try it now

Run or do (PowerShell, from the project root; makes no API call and spends nothing):

```powershell
$env:CDH_DAILY_SPEND_CAP_USD = ""; .venv/Scripts/python -c "from pathlib import Path; from backend.llm import call_model; r = call_model(system='s', messages=[{'role': 'user', 'content': 'hi'}], effort='low', log_path=Path('var/try.jsonl')); print(r.outcome, '|', r.reason); print(open('var/try.jsonl').read())"
```

Expected:

```text
blocked_by_cap | CDH_DAILY_SPEND_CAP_USD is not set to a positive number; live calls are disabled.
```

followed by one JSON line with `"outcome": "blocked_by_cap"`, `"requested_model": "claude-opus-5-5"`, `"effort": "low"` and null token and cost fields.

This proves:

The wrapper refuses a live call when no daily cap is set, makes no request, and still writes a content-free log entry. The real smoke call (`scripts/smoke_call.py`) costs money and is not part of this path.
