# Findings

> **Generated file.** The findings ledger: review findings raised by `/audit`
> against the work in progress, each with a durable ID, severity (P0-P3), and
> status. `/implement` marks repaired findings `fixed`, a later `/audit` pass
> moves them to `closed`, and `/complete` refuses to land while any P0 or P1
> finding is `open` or `fixed`, then archives resolved findings with the work
> and resets this file.

### F-04 [P3] fixed - Unattributed fallback iterations are priced at the serving model's rate

**File:** backend/pricing.py:44
**Found:** 2026-12-04 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `cost_usd` prices an iteration with no `model` at `response.model`. In a fallback-served response, `response.model` is the fallback model, while the SDK documents that the declined requested-model hop is a `message` entry (whose `model` is optional). That hop would be charged at the fallback's rate. Not reachable today because only `claude-opus-5-5` is priced, so any fallback model yields `None` and the day fails closed; it becomes a silent mis-costing as soon as a second model is added to `PRICES`.
**Suggested fix:** Pass the requested model (`MODEL`) as the default for iterations that do not name a model, keeping `response.model` only for the iteration-less case, and adjust `test_iterations_summed_per_model`. No current requirement is lost.
**Resolution:** Re-examined 2026-12-08 by /audit: since F-16 the request sends no fallbacks, so no fallback-served response is expected and this path is unreachable while that holds. Left open: the pricing code still has the defect if fallbacks or a second priced model return. Fixed 2026-12-08: `cost_usd` takes a keyword `requested_model` (passed `MODEL` from `backend/llm.py`); `response.model` is used only when usage has no iterations. An iteration that names no model is priced at `requested_model` only when the response has no `fallback_message` entry. In a fallback-served response the SDK lets both the declined requested-model hop and the fallback's earlier tool-loop hops be unnamed `message` entries, so such a hop cannot be attributed and the cost is None (fail closed, as for unpriced models; the spend cap then blocks the day). Tests: `test_unattributed_iteration_priced_at_requested_model`, `test_unattributed_iteration_in_fallback_response_is_none` (failed before the change), `test_named_iterations_in_fallback_response_priced_per_model`, `test_unattributed_iteration_without_requested_model_is_none`.

### F-22 [P3] fixed - A wrongly cased case id passes the dev-case check on Windows

**File:** backend/decision_context.py:27
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `load_case("dev-a")` succeeds on Windows because the filesystem ignores case and `_CASE_ID` allows lowercase, so `scripts/decide.py dev-a` would make the paid call and save the run as `dev-a-<ts>.json` with `case_id` "dev-a". After `load_db`, that run is not listed under DEV-A and `/runs/{id}` finds no case, so it shows no review. Held-out protection is unaffected.
**Suggested fix:** In `load_case`, also raise when `case.get("case_id") != case_id`, and add a test that `load_case("dev-a")` raises `ValueError`.
**Resolution:** Fixed 2026-12-08: `load_case` now raises `ValueError` unless the file's `case_id` equals the requested id exactly, so `dev-a` is refused before any model call; `test_only_dev_cases_load` covers `dev-a`.

### F-23 [P3] fixed - Seed-data tests do not tie a case's id and split to its file

**File:** tests/test_seed_data.py:21
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `load_seed` takes `case_id` and `split` from the file's contents, while `load_case` finds dev cases by file name. A held-out file that said `"split": "dev"` would be listed under `/cases?split=dev` and nothing would fail. All 15 files are consistent today.
**Suggested fix:** In the case well-formedness test, assert `case["case_id"]` equals the file stem and `case["split"]` equals the parent folder (`dev` or `heldout`).
**Resolution:** Fixed 2026-12-08: `test_case_is_well_formed` now asserts `case_id` equals the file stem and `split` equals the parent folder. Checked against deliberately broken copies of HO-01 (`"split": "dev"`, then `"case_id": "HO-99"`): each failed the test at the new assertion; the data was restored. Review follow-up: the test is now parameterized by file path (folder gives the expected split, stem the expected id) and `test_case_ids_are_unique_across_splits` was added, so a copy of `dev/DEV-A.json` placed in `heldout/` (which passed before) now fails both.

### F-24 [P3] fixed - `spent_today` is unused outside its tests

**File:** backend/call_log.py:111
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** Only tests/test_call_log.py calls `spent_today`; `check_cap` repeats the same sum over today's entries, so the two can drift.
**Suggested fix:** Have `check_cap` sum through one helper (pass it the `today` list) or delete `spent_today` and move its tests to `check_cap`. No current requirement is lost.
**Resolution:** Fixed 2026-12-08: deleted `spent_today`, so `check_cap` holds the only sum of today's spend. Its tests now go through `check_cap` (empty log, other UTC days ignored, several entries summed with an unpriced failed call counted as $0), checking the spend the refusal reports.

### F-28 [P3] fixed - SDK retries may bill attempts the spend cap did not reserve

**File:** backend/llm.py:61
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `anthropic.Anthropic()` keeps the SDK's default `max_retries=2` and retries timeouts, 408/409/429 and 5xx. If Anthropic bills a timed-out or disconnected request and the last attempt fails, the log entry has no cost and `check_cap` counts it as $0, the same shape as F-16 (one reservation, several billed attempts). Unconfirmed: depends on how Anthropic bills client-side timeouts.
**Suggested fix:** Construct the client with `max_retries=0` (the cap and the caller already handle a failed call), or count an `error` after a sent request at its worst-case cost.
**Resolution:** Confirmed 2026-12-08 against the installed SDK (anthropic 2.17.0): `DEFAULT_MAX_RETRIES = 2`, and the client retries 408, 409, 429, 5xx and transport failures such as timeouts. An offline probe with a mock transport returning 500 saw 3 attempts from the default client and 1 with `max_retries=0`. Fixed: `call_model` builds its client with `anthropic.Anthropic(max_retries=0)`, so one cap reservation covers the one attempt sent; a failed attempt is logged as `error` as before. Test: `tests/test_llm.py::test_default_client_never_retries`. Whether Anthropic bills a client-side timeout is still unknown, but no attempt now goes out beyond the one reserved.

### F-29 [P3] fixed - A receipt date before the notice date would discard a paid run

**File:** backend/review.py:69
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `redetermination_deadline` raises `ValueError` when the documented receipt date is earlier than the notice date, and `scripts/decide.py` builds the review after the paid call, so the run would not be saved. No dev case has that pattern, so it is unconfirmed.
**Suggested fix:** Have the deadline report reversed dates as not computable (as F-34 did for durations), or catch it in `build_review` and save the run with the deadline marked unavailable.
**Resolution:** Confirmed 2026-12-08 with a synthetic DEV-A whose documented receipt date is before its notice date: `redetermination_deadline` raised `ValueError` and `save_run` saved nothing. Fixed: the deadline now returns `{"reversed": ["notice_date", "documented_receipt_date"]}` (not computable, like F-34's durations), export prints "not computable, documented receipt date is before the notice date", and the run review page says the same; `renderableReview` in `frontend/lib/review.ts` accepts the new shape, so the page no longer falls back to "Review unavailable" (found in PR review). Tests: `test_7_receipt_before_notice_is_not_computable_not_an_error`, `test_receipt_before_notice_still_builds_and_exports_a_review`, `test_receipt_before_notice_still_saves_the_paid_run`, and `frontend/lib/review.test.mjs`.
