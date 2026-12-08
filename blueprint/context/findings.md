# Findings

> **Generated file.** The findings ledger: review findings raised by `/audit`
> against the work in progress, each with a durable ID, severity (P0-P3), and
> status. `/implement` marks repaired findings `fixed`, a later `/audit` pass
> moves them to `closed`, and `/complete` refuses to land while any P0 or P1
> finding is `open` or `fixed`, then archives resolved findings with the work
> and resets this file.

### F-04 [P3] open - Unattributed fallback iterations are priced at the serving model's rate

**File:** backend/pricing.py:44
**Found:** 2026-12-04 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `cost_usd` prices an iteration with no `model` at `response.model`. In a fallback-served response, `response.model` is the fallback model, while the SDK documents that the declined requested-model hop is a `message` entry (whose `model` is optional). That hop would be charged at the fallback's rate. Not reachable today because only `claude-opus-5-5` is priced, so any fallback model yields `None` and the day fails closed; it becomes a silent mis-costing as soon as a second model is added to `PRICES`.
**Suggested fix:** Pass the requested model (`MODEL`) as the default for iterations that do not name a model, keeping `response.model` only for the iteration-less case, and adjust `test_iterations_summed_per_model`. No current requirement is lost.
**Resolution:** Re-examined 2026-12-08 by /audit: since F-16 the request sends no fallbacks, so no fallback-served response is expected and this path is unreachable while that holds. Left open: the pricing code still has the defect if fallbacks or a second priced model return.

### F-20 [P2] open - A long run of number words makes the prose check slow

**File:** backend/prose_check.py:43
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `_DURATION` backtracks on a long run of number words that never reaches a unit: `extract("one hundred and "*1000)` takes about 1 s here, and the reviewer measured 4.4 s at 2,000 and 17.7 s at 4,000 repetitions. The prose is model output (up to 16,000 tokens, no length limit in `parse_decision`), and `/runs/{id}` re-runs the check when it rebuilds a review.
**Suggested fix:** Cap the prose length in `parse_decision` (the prompt asks for two to four sentences; about 1,500 characters is ample) and treat longer prose as a parse failure; optionally bound input length in `check`.
**Resolution:**

### F-21 [P2] open - The CI.6 summary omits the functional-improvement alternative

**File:** data/policy/L39240_R5_JF.json:224
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** The verbatim `L39240.CI.6` text accepts 50% pain improvement for three months *or* at least 50% improvement in the ability to perform previously painful movements and ADLs. The summary, rendered to reviewers as a fact sentence, names only the pain pathway (and the 14-day pathway from F-08). A case relying on functional improvement would show a criterion that seems to contradict the recommendation, the same class as F-08.
**Suggested fix:** Add the functional-improvement alternative to the summary only; keep `text` verbatim. Display-only, so dev-pair runs are unaffected.
**Resolution:**

### F-22 [P3] open - A wrongly cased case id passes the dev-case check on Windows

**File:** backend/decision_context.py:27
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `load_case("dev-a")` succeeds on Windows because the filesystem ignores case and `_CASE_ID` allows lowercase, so `scripts/decide.py dev-a` would make the paid call and save the run as `dev-a-<ts>.json` with `case_id` "dev-a". After `load_db`, that run is not listed under DEV-A and `/runs/{id}` finds no case, so it shows no review. Held-out protection is unaffected.
**Suggested fix:** In `load_case`, also raise when `case.get("case_id") != case_id`, and add a test that `load_case("dev-a")` raises `ValueError`.
**Resolution:**

### F-23 [P3] open - Seed-data tests do not tie a case's id and split to its file

**File:** tests/test_seed_data.py:21
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `load_seed` takes `case_id` and `split` from the file's contents, while `load_case` finds dev cases by file name. A held-out file that said `"split": "dev"` would be listed under `/cases?split=dev` and nothing would fail. All 15 files are consistent today.
**Suggested fix:** In the case well-formedness test, assert `case["case_id"]` equals the file stem and `case["split"]` equals the parent folder (`dev` or `heldout`).
**Resolution:**

### F-24 [P3] open - `spent_today` is unused outside its tests

**File:** backend/call_log.py:111
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** Only tests/test_call_log.py calls `spent_today`; `check_cap` repeats the same sum over today's entries, so the two can drift.
**Suggested fix:** Have `check_cap` sum through one helper (pass it the `today` list) or delete `spent_today` and move its tests to `check_cap`. No current requirement is lost.
**Resolution:**

### F-25 [P3] open - The verdict label lookup is not guarded against inherited keys

**File:** frontend/app/runs/[runId]/page.tsx:173
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `ACTION_LABEL[review.action] ?? review.action` reads a plain object (frontend/app/action.tsx:6), so a stored action such as "constructor" returns a function and the verdict renders empty. Reachable only through an imported run file, since `renderableReview` checks only that `action` is a string.
**Suggested fix:** Use the existing `isAction` guard that `ActionChip` uses: `isAction(review.action) ? ACTION_LABEL[review.action] : review.action`.
**Resolution:**

### F-26 [P3] open - A missing case is reported as a missing date of service

**File:** frontend/app/runs/[runId]/page.tsx:334
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** When the case lookup returns not found, `dos` is undefined and the cited criterion shows "No date of service to select policy", hiding the real problem (the case record is missing).
**Suggested fix:** Return a not-found view before the date-of-service check when `caseResult.kind === "not_found"`.
**Resolution:**

### F-27 [P3] open - Some record values render in plain sans, against DESIGN.md's Carbon rule

**File:** frontend/app/runs/[runId]/evidence.tsx:126
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** DESIGN.md says never to print a record value in plain sans. Field source document and date (evidence.tsx:126-128), the policy version and effective/end dates (evidence.tsx:200-207) and the responsibility group label (page.tsx:285-287) do. A missing cost also reads "None" on the runs list (app/page.tsx:76) but "Not Recorded" on the run page (page.tsx:141).
**Suggested fix:** Add `className="carbon"` to those `dd` elements and use one placeholder for a missing cost.
**Resolution:**

### F-28 [P3] unverified - SDK retries may bill attempts the spend cap did not reserve

**File:** backend/llm.py:61
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `anthropic.Anthropic()` keeps the SDK's default `max_retries=2` and retries timeouts, 408/409/429 and 5xx. If Anthropic bills a timed-out or disconnected request and the last attempt fails, the log entry has no cost and `check_cap` counts it as $0, the same shape as F-16 (one reservation, several billed attempts). Unconfirmed: depends on how Anthropic bills client-side timeouts.
**Suggested fix:** Construct the client with `max_retries=0` (the cap and the caller already handle a failed call), or count an `error` after a sent request at its worst-case cost.
**Resolution:**

### F-29 [P3] unverified - A receipt date before the notice date would discard a paid run

**File:** backend/review.py:69
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `redetermination_deadline` raises `ValueError` when the documented receipt date is earlier than the notice date, and `scripts/decide.py` builds the review after the paid call, so the run would not be saved. No dev case has that pattern, so it is unconfirmed.
**Suggested fix:** Have the deadline report reversed dates as not computable (as F-34 did for durations), or catch it in `build_review` and save the run with the deadline marked unavailable.
**Resolution:**

### F-38 [P3] open - The duration unit list is written twice in the prose check

**File:** backend/prose_check.py:48
**Found:** 2026-12-08 by /audit (scope: current; all lenses)
**Why it matters:** `_DURATION` spells out `minute|hour|day|week|month|year` inline, and the new `_UNIT` repeats it for `_VAGUE_DURATION`. Adding a unit to one and not the other would let that unit's inexact form escape (or the reverse).
**Suggested fix:** Build `_DURATION` from `_UNIT` (keeping its capture group for the unit) so the list lives once. No current requirement is lost.
**Resolution:**
