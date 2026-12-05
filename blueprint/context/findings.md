# Findings

> **Generated file.** The findings ledger: review findings raised by `/audit`
> against the work in progress, each with a durable ID, severity (P0-P3), and
> status. `/implement` marks repaired findings `fixed`, a later `/audit` pass
> moves them to `closed`, and `/complete` refuses to land while any P0 or P1
> finding is `open` or `fixed`, then archives resolved findings with the work
> and resets this file.

### F-03 [P3] open - A malformed call log line makes every call raise before logging

**File:** backend/call_log.py:36
**Found:** 2026-12-04 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `_entries_on` parses every line with `json.loads` and indexes `e["ts"]` with no guard. A partial trailing line (for example a process killed mid-write) or a hand-edited entry makes `check_cap` raise `JSONDecodeError`/`KeyError`, so `call_model` raises instead of returning a `CallResult`, and nothing is logged, for every call until someone repairs the file by hand. Reproduced locally with a truncated second line. Spend stays safe (it fails closed), so this is low severity, but it breaks the "every outcome returns a result and is logged" contract with an unhelpful error.
**Suggested fix:** In `check_cap`, treat an unreadable log as a cap refusal with a clear reason (for example "Call log is unreadable at line N; live calls are disabled") so the wrapper still returns `blocked_by_cap` and logs. Add a test with a truncated line. No current requirement is lost.
**Resolution:**

### F-04 [P3] open - Unattributed fallback iterations are priced at the serving model's rate

**File:** backend/pricing.py:44
**Found:** 2026-12-04 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `cost_usd` prices an iteration with no `model` at `response.model`. In a fallback-served response, `response.model` is the fallback model, while the SDK documents that the declined requested-model hop is a `message` entry (whose `model` is optional). That hop would be charged at the fallback's rate. Not reachable today because only `claude-opus-5-5` is priced, so any fallback model yields `None` and the day fails closed; it becomes a silent mis-costing as soon as a second model is added to `PRICES`.
**Suggested fix:** Pass the requested model (`MODEL`) as the default for iterations that do not name a model, keeping `response.model` only for the iteration-less case, and adjust `test_iterations_summed_per_model`. No current requirement is lost.
**Resolution:**

### F-05 [P3] open - A conservative-care entry with a missing date gets a bare null duration

**File:** backend/decision_context.py:84
**Found:** 2026-12-05 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `_care_durations` sets `duration_days: None` for an entry whose `start_date` or `end_date` is absent, but unlike the other derived values it does not say which input is missing. The spec (Step 1) and the coding standard "Never guess a missing date or fact: return what is missing" ask for a null with the missing input named. The prompt tells the model a null means the dates are not documented, so the decision is still safe; the gap is that code, and later the rendered facts, cannot tell the reviewer which date is missing. Not reachable with DEV-A or DEV-B (DEV-A has both dates on every entry, DEV-B has no entries), so it only matters for future cases.
**Suggested fix:** When an entry lacks a date, add `"missing": ["start_date"]` / `["end_date"]` (or both) to that entry, and add one test that drops an entry's `end_date`. No current requirement is lost.
**Resolution:**
