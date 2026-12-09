# Findings

> **Generated file.** The findings ledger: review findings raised by `/audit`
> against the work in progress, each with a durable ID, severity (P0-P3), and
> status. `/implement` marks repaired findings `fixed`, a later `/audit` pass
> moves them to `closed`, and `/complete` refuses to land while any P0 or P1
> finding is `open` or `fixed`, then archives resolved findings with the work
> and resets this file.

### F-04 [P3] closed - Unattributed fallback iterations are priced at the serving model's rate

**File:** backend/pricing.py:44
**Found:** 2026-12-04 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `cost_usd` prices an iteration with no `model` at `response.model`. In a fallback-served response, `response.model` is the fallback model, while the SDK documents that the declined requested-model hop is a `message` entry (whose `model` is optional). That hop would be charged at the fallback's rate. Not reachable today because only `claude-opus-5-5` is priced, so any fallback model yields `None` and the day fails closed; it becomes a silent mis-costing as soon as a second model is added to `PRICES`.
**Suggested fix:** Pass the requested model (`MODEL`) as the default for iterations that do not name a model, keeping `response.model` only for the iteration-less case, and adjust `test_iterations_summed_per_model`. No current requirement is lost.
**Resolution:** Re-examined 2026-12-08 by /audit: since F-16 the request sends no fallbacks, so no fallback-served response is expected and this path is unreachable while that holds. Left open: the pricing code still has the defect if fallbacks or a second priced model return. Fixed 2026-12-08: `cost_usd` takes a keyword `requested_model` (passed `MODEL` from `backend/llm.py`); `response.model` is used only when usage has no iterations. An iteration that names no model is priced at `requested_model` only when the response has no `fallback_message` entry. In a fallback-served response the SDK lets both the declined requested-model hop and the fallback's earlier tool-loop hops be unnamed `message` entries, so such a hop cannot be attributed and the cost is None (fail closed, as for unpriced models; the spend cap then blocks the day). Tests: `test_unattributed_iteration_priced_at_requested_model`, `test_unattributed_iteration_in_fallback_response_is_none` (failed before the change), `test_named_iterations_in_fallback_response_priced_per_model`, `test_unattributed_iteration_without_requested_model_is_none`. Closed 2026-12-08 by /audit (scope: the files of the six merged fixes, PRs #4-#8 and #10, on master bbf1d51, with their callers and tests; all lenses): `cost_usd` (backend/pricing.py:34-55) uses `response.model` only when usage has no iterations; an unnamed hop is priced at `requested_model` (`MODEL`, passed from backend/llm.py:115, the only caller) and returns None in a fallback-served response or when no requested model is given. Fails closed like an unpriced model, which `check_cap` then blocks. The four F-04 tests pass. No new defect.

### F-22 [P3] closed - A wrongly cased case id passes the dev-case check on Windows

**File:** backend/decision_context.py:27
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `load_case("dev-a")` succeeds on Windows because the filesystem ignores case and `_CASE_ID` allows lowercase, so `scripts/decide.py dev-a` would make the paid call and save the run as `dev-a-<ts>.json` with `case_id` "dev-a". After `load_db`, that run is not listed under DEV-A and `/runs/{id}` finds no case, so it shows no review. Held-out protection is unaffected.
**Suggested fix:** In `load_case`, also raise when `case.get("case_id") != case_id`, and add a test that `load_case("dev-a")` raises `ValueError`.
**Resolution:** Fixed 2026-12-08: `load_case` now raises `ValueError` unless the file's `case_id` equals the requested id exactly, so `dev-a` is refused before any model call; `test_only_dev_cases_load` covers `dev-a`. Closed 2026-12-08 by /audit (scope: the files of the six merged fixes, PRs #4-#8 and #10, on master bbf1d51, with their callers and tests; all lenses): `load_case` (backend/decision_context.py:25-36) raises unless the file's `case_id` equals the requested id, before the split check and before `decide` makes any call; the only other callers (scripts/decide.py, scripts/repeat.py, tests) pass ids already read from cases. `test_only_dev_cases_load` covers `dev-a`. No new defect.

### F-23 [P3] closed - Seed-data tests do not tie a case's id and split to its file

**File:** tests/test_seed_data.py:21
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `load_seed` takes `case_id` and `split` from the file's contents, while `load_case` finds dev cases by file name. A held-out file that said `"split": "dev"` would be listed under `/cases?split=dev` and nothing would fail. All 15 files are consistent today.
**Suggested fix:** In the case well-formedness test, assert `case["case_id"]` equals the file stem and `case["split"]` equals the parent folder (`dev` or `heldout`).
**Resolution:** Fixed 2026-12-08: `test_case_is_well_formed` now asserts `case_id` equals the file stem and `split` equals the parent folder. Checked against deliberately broken copies of HO-01 (`"split": "dev"`, then `"case_id": "HO-99"`): each failed the test at the new assertion; the data was restored. Review follow-up: the test is now parameterized by file path (folder gives the expected split, stem the expected id) and `test_case_ids_are_unique_across_splits` was added, so a copy of `dev/DEV-A.json` placed in `heldout/` (which passed before) now fails both. Closed 2026-12-08 by /audit (scope: the files of the six merged fixes, PRs #4-#8 and #10, on master bbf1d51, with their callers and tests; all lenses): `test_case_is_well_formed` is parameterized by file path and asserts id = stem and split = folder; `test_case_ids_are_unique_across_splits` covers a copy across folders. tests/test_seed_data.py: 20 passed. No new defect.

### F-24 [P3] closed - `spent_today` is unused outside its tests

**File:** backend/call_log.py:111
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** Only tests/test_call_log.py calls `spent_today`; `check_cap` repeats the same sum over today's entries, so the two can drift.
**Suggested fix:** Have `check_cap` sum through one helper (pass it the `today` list) or delete `spent_today` and move its tests to `check_cap`. No current requirement is lost.
**Resolution:** Fixed 2026-12-08: deleted `spent_today`, so `check_cap` holds the only sum of today's spend. Its tests now go through `check_cap` (empty log, other UTC days ignored, several entries summed with an unpriced failed call counted as $0), checking the spend the refusal reports. Closed 2026-12-08 by /audit (scope: the files of the six merged fixes, PRs #4-#8 and #10, on master bbf1d51, with their callers and tests; all lenses): `spent_today` no longer exists anywhere in backend/, scripts/ or tests/; `check_cap` (backend/call_log.py:121-146) holds the only sum of today's spend, and its three spend tests go through `check_cap`. No new defect.

### F-28 [P3] closed - SDK retries may bill attempts the spend cap did not reserve

**File:** backend/llm.py:61
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `anthropic.Anthropic()` keeps the SDK's default `max_retries=2` and retries timeouts, 408/409/429 and 5xx. If Anthropic bills a timed-out or disconnected request and the last attempt fails, the log entry has no cost and `check_cap` counts it as $0, the same shape as F-16 (one reservation, several billed attempts). Unconfirmed: depends on how Anthropic bills client-side timeouts.
**Suggested fix:** Construct the client with `max_retries=0` (the cap and the caller already handle a failed call), or count an `error` after a sent request at its worst-case cost.
**Resolution:** Confirmed 2026-12-08 against the installed SDK (anthropic 2.17.0): `DEFAULT_MAX_RETRIES = 2`, and the client retries 408, 409, 429, 5xx and transport failures such as timeouts. An offline probe with a mock transport returning 500 saw 3 attempts from the default client and 1 with `max_retries=0`. Fixed: `call_model` builds its client with `anthropic.Anthropic(max_retries=0)`, so one cap reservation covers the one attempt sent; a failed attempt is logged as `error` as before. Test: `tests/test_llm.py::test_default_client_never_retries`. Whether Anthropic bills a client-side timeout is still unknown, but no attempt now goes out beyond the one reserved. Closed 2026-12-08 by /audit (scope: the files of the six merged fixes, PRs #4-#8 and #10, on master bbf1d51, with their callers and tests; all lenses): backend/llm.py:64 builds the default client with `anthropic.Anthropic(max_retries=0)`; no other client is constructed in backend/ or scripts/. `test_default_client_never_retries` checks the constructor arguments. No new defect.

### F-29 [P3] closed - A receipt date before the notice date would discard a paid run

**File:** backend/review.py:69
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `redetermination_deadline` raises `ValueError` when the documented receipt date is earlier than the notice date, and `scripts/decide.py` builds the review after the paid call, so the run would not be saved. No dev case has that pattern, so it is unconfirmed.
**Suggested fix:** Have the deadline report reversed dates as not computable (as F-34 did for durations), or catch it in `build_review` and save the run with the deadline marked unavailable.
**Resolution:** Confirmed 2026-12-08 with a synthetic DEV-A whose documented receipt date is before its notice date: `redetermination_deadline` raised `ValueError` and `save_run` saved nothing. Fixed: the deadline now returns `{"reversed": ["notice_date", "documented_receipt_date"]}` (not computable, like F-34's durations), export prints "not computable, documented receipt date is before the notice date", and the run review page says the same; `renderableReview` in `frontend/lib/review.ts` accepts the new shape, so the page no longer falls back to "Review unavailable" (found in PR review). Tests: `test_7_receipt_before_notice_is_not_computable_not_an_error`, `test_receipt_before_notice_still_builds_and_exports_a_review`, `test_receipt_before_notice_still_saves_the_paid_run`, and `frontend/lib/review.test.mjs`. Closed 2026-12-08 by /audit (scope: the files of the six merged fixes, PRs #4-#8 and #10, on master bbf1d51, with their callers and tests; all lenses): `redetermination_deadline` returns `{"reversed": [...]}` instead of raising (backend/deadline.py:134-137); every consumer handles the shape: `_deadline_line` (backend/review.py:146-154), `DeadlineView` (frontend/app/runs/[runId]/page.tsx:230-237), `renderableReview` and the `Deadline` type (frontend/lib/review.ts, frontend/lib/api.ts). The Python and frontend tests for it pass. One new documentation drift in coding-standards.md is recorded separately as F-41. No new code defect.

### F-41 [P3] fixed - The coding standards contradict the frontend tests and the reversed deadline

**File:** blueprint/context/coding-standards.md:36
**Found:** 2026-12-08 by /audit (scope: the files of the six merged fixes on master bbf1d51; all lenses)
**Why it matters:** The standards still say "No frontend unit tests: UI is verified by lint, build and page evidence" (lines 36-37), but the F-29 fix added `frontend/lib/review.test.mjs` and `npm --prefix frontend test`, which AGENTS.md now lists under Verify. They also say to return structured results only for expected gaps and to "raise only for inconsistent input" (lines 27-28), while `redetermination_deadline` now returns `{"reversed": [...]}` for an inconsistent receipt date, by design (F-29). An agent that reads the standards before changing code could delete the frontend tests or reintroduce the `ValueError`. ID F-41 rather than F-30: F-30 to F-40 were used earlier in this ledger and are archived.
**Suggested fix:** In coding-standards.md, replace the "No frontend unit tests" sentence with the Node test runner for pure helpers in `frontend/lib/*.test.mjs`, and amend the structured-results rule to include reversed dates reported as not computable (`{"reversed": [...]}`) when a raise would discard a paid run. No current requirement is lost.
**Resolution:** Fixed 2026-12-08: coding-standards.md now names the Node test runner for pure helpers in `frontend/lib/*.test.mjs` (`npm --prefix frontend test`), and the structured-results rule now covers dates that run backwards, reported as `{"reversed": [...]}` rather than raised so a paid run is kept. Documentation only; no code changed.

### F-42 [P3] closed - The held-out refusal test only passes when pytest runs from the project root

**File:** tests/test_decide_script.py:59
**Found:** 2026-12-08 by /audit (scope: current; lens: tests; independent review)
**Why it matters:** `test_the_script_refuses_a_held_out_case_without_a_call` starts `python scripts/decide.py HO-01` with a relative script path and no `cwd`, so it resolves against the directory pytest was started from. Run from anywhere else (for example `.venv/Scripts/python -m pytest "<project>/tests/test_decide_script.py"` from another folder) the child exits 2 with "can't open file" and the `not a dev case` assertion fails. It fails safe (no call is possible), but the Verify command depends on the working directory, and the test would report a false failure instead of proving the refusal.
**Suggested fix:** Build the path from the project root (`ROOT / "scripts" / "decide.py"`, with `ROOT` from `backend.env.PROJECT_ROOT`) and pass `cwd=ROOT` to `subprocess.run`. No current requirement is lost.
**Resolution:** Fixed 2026-12-08 by /implement: the test builds the script path from `PROJECT_ROOT` and passes `cwd=PROJECT_ROOT`; it passes when pytest starts outside the project. Closed 2026-12-09 by independent review (fresh subagent, claude-opus-5-5) of f6d150f..092a701: tests/test_decide_script.py:55-63 builds the script path from `PROJECT_ROOT` and passes `cwd=PROJECT_ROOT`; the empty key, empty cap and temp call log mean a regression still cannot spend. No new defect.

### F-43 [P1] closed - A paid held-out call could run twice

**File:** backend/heldout_eval.py:216
**Found:** 2026-12-08 by user-supplied review of the uncommitted feature/held-out-eval changes
**Why it matters:** Preflight looked only for saved runs, which appear after the model responds. A process stopped after the provider accepted HO-01 but before `save_run` finished would pass preflight on restart and pay for HO-01 again; two simultaneous launches could both pass preflight.
**Suggested fix:** Atomically create a persistent run-start marker after preflight and before the first request.
**Resolution:** Fixed 2026-12-08 by /implement: `claim_start` creates `var/heldout-eval.started` with exclusive create before the first call, preflight refuses while it exists, and a launch that loses the race refuses without a call. Tests cover the marker existing at the first request, a restart after an interrupted call, and a second launch. Closed 2026-12-09 by independent review (fresh subagent, claude-opus-5-5) of f6d150f..092a701: `preflight` refuses while `var/heldout-eval.started` exists (heldout_eval.py:173) and `claim_start` (194-202) creates it with `open("x")` after preflight and before the first `decide`, so a restart or a launch that loses the race makes no call. Tests at tests/test_heldout_eval.py:244-271 exercise all three paths. No new defect.

### F-44 [P2] closed - A missing held-out case silently changed the denominator

**File:** backend/heldout_eval.py:24
**Found:** 2026-12-08 by user-supplied review of the uncommitted feature/held-out-eval changes
**Why it matters:** `HELDOUT_IDS` came from whatever `HO-*.json` files existed, so a missing HO-13 would spend 12 calls, score out of 12, and then block a corrected run.
**Suggested fix:** Validate the discovered ids against exactly HO-01..HO-13 before any call and name missing or unexpected ids.
**Resolution:** Fixed 2026-12-08 by /implement: `HELDOUT_IDS` is the fixed list HO-01..HO-13 and preflight's `case_set_problem` refuses, naming missing and unexpected ids, before pricing the cap or creating the marker. Closed 2026-12-09 by independent review (fresh subagent, claude-opus-5-5) of f6d150f..092a701: `HELDOUT_IDS` is fixed at heldout_eval.py:24, the run loop iterates it, and `case_set_problem` (123-135) returns before `_cap_problem` and before `claim_start`; tests at tests/test_heldout_eval.py:285-299 cover missing, unexpected and look-alike ids and the committed set. No new defect.

### F-45 [P2] closed - A call-log override applied only to preflight

**File:** backend/heldout_eval.py:229
**Found:** 2026-12-08 by user-supplied review of the uncommitted feature/held-out-eval changes
**Why it matters:** `run_eval(log_path=...)` priced the run against the supplied log, but `decide` called `call_model` with its default log, so the run could pass preflight and still be blocked partway.
**Suggested fix:** Pass the same log path to every model call, with an offline test.
**Resolution:** Fixed 2026-12-08 by /implement: `run_eval` binds `log_path` into the call. An offline test drives the real `call_model` with a fake client while the default log has spent the cap; all 13 calls complete and are logged only in the supplied log (the test fails when the binding is removed). Closed 2026-12-09 by independent review (fresh subagent, claude-opus-5-5) of f6d150f..092a701: heldout_eval.py:229 binds `log_path` with `partial`, and `call_model` accepts it (llm.py:33); tests/test_heldout_eval.py:302-323 drives the real `call_model` with a fake client against a spent default log and asserts all 13 entries land in the supplied log only. No new defect.

### F-46 [P3] open - The backend eval module imports from the scripts folder

**File:** backend/heldout_eval.py:21
**Found:** 2026-12-09 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `backend.heldout_eval` imports `RUNS_DIR` and `save_run` from `scripts.decide`, the only module in `backend/` that depends on `scripts/`. Importing it runs `scripts/decide.py`'s module-level `sys.path` setup and pulls a CLI entry point into the package, so `backend` now works only when the project root is on `sys.path` (true for every documented command today, which is why this is P3). `scripts/repeat.py` doing the same is fine: scripts may depend on scripts and backend, not the reverse.
**Suggested fix:** Move `RUNS_DIR` and `save_run` into a small backend module (for example `backend/runs.py`) and import them from there in `scripts/decide.py`, `scripts/repeat.py` and `backend/heldout_eval.py`. No current requirement is lost.
**Resolution:**
