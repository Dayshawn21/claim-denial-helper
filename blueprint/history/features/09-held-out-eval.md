# Feature: Held-out eval

**From build-plan:** feature 9
**Build attempt:** 1
**Branch:** feature/held-out-eval
**Status:** verified (steps 1-4 by /check on 2026-12-08; live run done 2026-12-09)

## Goal

Run the decision call once on each of the 13 held-out cases (HO-01..HO-13) with
one pytest command, and write a committed markdown results table that reports two
counts out of 13, "expected action chosen" and "expected evidence cited", plus
one line for each miss. These numbers fill the résumé bullet and the README table
(Feature 11).

## In scope

- Let the decision call load held-out cases, but only for the eval. `scripts/decide.py`
  and `scripts/repeat.py` keep refusing them.
- Pure scoring and table rendering in a new `backend/heldout_eval.py`.
- A preflight check that runs before any model call and refuses to start the eval
  when it would run a second time, when the prompt is not the one that passed the
  repeatability check, or when the spend cap could stop the run partway.
- One opt-in live pytest command, skipped in the default test run.
- One live run, with the user's approval, producing `eval/heldout-results.md`.
- The Commands section of `AGENTS.md` names the new command and its cost.

## Out of scope

- Changing the decision prompt, `MAX_TOKENS`, effort, or any held-out case
  (held-out cases are locked: never edited or used for tuning).
- Scoring the review outcome (draft, question, prose-check block). The eval scores
  the decision. Saved runs keep the review for Feature 10.
- README edits and the résumé bullet (Feature 11), the replay UI (Feature 10).
- Rerunning after misses. A miss is reported, not fixed.
- Writing anything to Postgres. The saved runs reach the database through the
  existing `scripts/load_db.py` when the user chooses.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then review the feature as a
whole in `/check`. `workflow.checkpointCommits` is `disabled`: no commits between
steps. `/complete` makes the single feature commit and opens the pull request.
The live run ("After review") costs money and runs only after the user says yes in chat.

## Build steps

- [x] **1. Held-out loading behind an explicit split.**
  `backend/decision_context.py`: `load_case(case_id, *, split="dev")` reads
  `data/cases/dev/` or `data/cases/heldout/` and keeps the existing checks (id
  pattern, exact case-sensitive id, matching `split` field); any other split value
  raises `ValueError`. `backend/decision.py`: `decide(..., split="dev")` passes it
  through. `scripts/decide.py`: `save_run(..., split="dev")` uses it to load the
  case for `build_review`. No CLI flag is added.
  Done when: existing tests pass unchanged; new tests show `load_case("HO-01",
  split="heldout")` loads, `load_case("HO-01")` and `load_case("DEV-A",
  split="heldout")` raise, `scripts/decide.py HO-01` still exits 2 without a call,
  and the model input built for every held-out case contains no `label` key and
  none of its label `note` text. (Three test stubs that replace `load_case` now
  accept the `split` keyword; no assertion changed.)

- [x] **2. Scoring and the results table (pure).** `backend/heldout_eval.py`:
  - `HELDOUT_IDS`: exactly `HO-01`..`HO-13`, in order (fixed, not discovered).
  - `score(run, label)`: `action_ok` = decided and `action == expected_action`;
    `evidence_ok` = decided, `criterion_id == expected_criterion_id` (both may be
    null, as in HO-09), and every `expected_field_ids` entry is among the cited
    field ids (extra cited fields are allowed, as in the repeatability check).
    The two counts are independent. A `no_decision` misses both.
  - `miss_line(case_id, run, label)`: one line, built from stored values only:
    expected action / criterion vs. what came back, the missing expected field
    ids, or the no-decision reason; then the label's `note`.
  - `render_markdown(results, meta)`: a header (run date UTC, response model,
    effort, prompt sha256, total cost and any unpriced calls), one table row per
    case (case, expected action, chosen action, action ok, expected criterion,
    cited criterion, evidence ok), the lines "Expected action chosen: X of 13" and
    "Expected evidence cited: Z of 13", then a "Misses" list with one line per case
    that missed either count, or "None." Table cells escape `|` and newlines.
  Done when: unit tests cover a full match, action-only and evidence-only misses,
  a missing expected field, extra cited fields, the null criterion case, a
  no-decision run, the counts, and cell escaping.

- [x] **3. Preflight and the run loop, with fakes.** In `backend/heldout_eval.py`:
  - `preflight(...)` returns a list of reasons the eval may not start, checked
    before any model call:
    0. The start marker `var/heldout-eval.started` exists (the eval already started).
    1. `eval/heldout-results.md` already exists (the eval runs once).
    2. A saved run for any `HO-*` case already exists in the runs folder.
    3. No repeatability summary under `var/repeatability/` has `passed: true` with
       the current `prompt_sha256` of `backend/prompts/decision.md` and the eval's
       effort (`high`).
    4. Today's spend plus the sum of the 13 per-call worst cases (computed the way
       `llm.py` reserves them: request bytes and `MAX_TOKENS`, priced by
       `pricing.max_call_cost`) exceeds `CDH_DAILY_SPEND_CAP_USD`, or the cap is
       unset, or the call log has an unpriced call today. The reason names the
       cap needed.
    5. The files in `data/cases/heldout/` are not exactly `HO-01`..`HO-13`; the
       reason names the missing and unexpected ids, and the cap is not priced.
  - `run_eval(*, call, now_fn, runs_dir, results_path, repeat_dir, log_path)`:
    runs preflight, then atomically creates the start marker (exclusive create;
    a launch that loses the race refuses without a call), then passes `log_path`
    to every model call so the run spends against the log preflight priced, then
    decides each case in `HELDOUT_IDS` order with
    `split="heldout"`, effort `high`, saving every run through `save_run` (so they
    import with `load_db.py` like any saved run). If a call comes back
    `blocked_by_cap` it stops at once, writes no results file, and reports the
    cases already run. Otherwise it writes the results file with `open("x")` and
    returns the counts. Every other outcome (refusal, truncation, API error,
    invalid output) is a scored miss, not a stop.
  Done when: tests with a fake `call` (as in `tests/test_repeat_script.py`) show
  each preflight refusal makes no call; a full fake run writes 13 runs and a table
  with the right counts and miss lines; a cap block mid-run writes no results file;
  and the real cap arithmetic refuses at $5.00 with today's spend and accepts once
  the cap covers spend plus the worst case.

- [x] **4. The one pytest command.** `tests/conftest.py` adds the
  `--run-heldout-eval` option. `tests/test_heldout_live.py` holds one test that is
  skipped unless that option is given; it loads `.env`, calls `run_eval` with the
  real `call_model`, prints the counts and the results path, and passes when the
  results file was written (misses do not fail it; an honest eval reports them).
  `AGENTS.md` Commands gains:
  `.venv/Scripts/python -m pytest tests/test_heldout_live.py --run-heldout-eval -s`
  (13 live calls, run once, costs money, run only with approval).
  Done when: the default `.venv/Scripts/python -m pytest` shows the live test
  skipped and makes no call (call log unchanged), and the full Verify command
  passes.

## After review: the live run

The user chose to review the code before the one-time live run (2026-12-08), so
the run sits outside the build steps: it happens after the independent review
passes, with the user's approval for the cost and a cap that passes preflight.
The results file it writes then gets its own checkpoint and a fresh independent
review before `/complete`.

- Set `CDH_DAILY_SPEND_CAP_USD=6` in `.env` (approved by the user 2026-12-08),
  run `.venv/Scripts/python -m pytest tests/test_heldout_live.py --run-heldout-eval -s`
  once, then set the cap back to `5`. Commit `eval/heldout-results.md` with the
  feature.
  Done when: the results file exists with 13 rows, both counts and the misses
  list; the 13 saved runs are in `var/runs/`; the cost in the header matches the
  call log entries for those calls.

**Ran once on 2026-12-09 (UTC), approved by the user; the cap is back at $5.**
Expected action chosen 12 of 13; expected evidence cited 9 of 13; cost $0.4879,
equal to the 13 matching call-log entries. The results file has 13 rows, both
counts and four miss lines; the 13 runs are in `var/runs/`, and
`var/heldout-eval.started` stays so the eval cannot run again.

- **HO-03 data problem (recorded, not fixed):** in `data/cases/heldout/HO-03.json`,
  `rec.pain.onset_date` is 2026-07-20 but its source, the spine clinic intake
  note, is dated 2026-07-01. The model chose gather and named that conflict. The
  case and its score stay as they are: held-out cases are never edited, and the
  result is not rescored.
- **Evidence misses on the three correct cases (HO-10, HO-11, HO-12):** action and
  criterion matched, but each cited only the claim field to correct and not the
  supporting field the label expects. This is reported, not tuned against.

## Files / areas

- `backend/decision_context.py`, `backend/decision.py` - split parameter
- `scripts/decide.py` - `save_run` split parameter only
- `backend/heldout_eval.py` - new: ids, scoring, miss lines, markdown, preflight, run loop
- `tests/test_decision_context.py`, `tests/test_decide_script.py` - split tests
- `tests/test_heldout_eval.py` - new: offline tests with fake calls and temp paths
- `tests/conftest.py` - new: `--run-heldout-eval` option
- `tests/test_heldout_live.py` - new: the opt-in live test
- `eval/heldout-results.md` - new, written once by the live run and committed
- `AGENTS.md` - Commands entry

## Data / contracts

- `var/heldout-eval.started` (git-ignored) holds the start time. It is created
  before the first request and never removed by code, so a restart after an
  interrupted call, or a second launch, makes no call.

- Saved held-out runs use the existing `save_run` shape and file naming
  (`var/runs/HO-01-<UTC stamp>.json`), so `db.import_runs` accepts them unchanged.
- `eval/heldout-results.md` is the only committed output. It is created with
  exclusive create (`"x"`) and its existence is what makes a second run refuse.
- Scoring rules are the ones in step 2. "Y" is always 13: every held-out case
  counts, including no-decisions.
- The label is read from the case file for scoring only and is never part of the
  model input.

## Testing

- Offline: steps 1-3 add pytest tests; no live calls in the default run
  (coding standards: "The held-out eval is its own explicit command").
- Live: the "After review" run only, once, after approval. Its evidence is the results file, the
  saved runs and the call log.
- Verify: `.venv/Scripts/python -m pytest`, `npm --prefix frontend test`,
  `npm --prefix frontend run lint`, `npm --prefix frontend run build`. Baseline on
  master before this feature: 361 passed, 20 skipped; frontend 5 pass; lint and
  build clean.

## Cost of the one live run

Computed from the real held-out requests (request bytes per case, `MAX_TOKENS`
16000, Opus 5.5 at $4 / $20 per million tokens), no model call made:

- Worst case per call: $0.3847 (HO-06) to $0.3878 (HO-04), about $0.39.
- Worst case for all 13: **$5.02**.
- Likely actual cost: about $0.45-0.60 (the 2026-12-08 repeatability round cost
  $0.042 per DEV-A call and $0.030 per DEV-B call).
- Today's spend so far: $0.36 of the $5.00 cap.

**The $5.00 cap is not enough for a run that can never be cut short.** `llm.py`
checks each call on its own (spend so far + that call's worst case), so with the
likely costs all 13 calls would pass today. But if calls ran long, a later call
could be blocked and the one-time eval would stop partway. Step 3's preflight
refuses to start unless today's spend plus all 13 worst cases fits under the cap:
today that needs a cap of at least **$5.38**; on a fresh UTC day, at least $5.02.

## Notes for the AI

- Review fixes (2026-12-08, user-supplied review): the start marker closes the
  gap between a paid call and its saved run and the double-launch race; the
  exact case set stops a missing case from shrinking the denominator; the
  shared `log_path` keeps preflight and the calls on one spend log.

- Never edit `data/cases/heldout/`. Never look at a held-out result and change the
  prompt; misses go in the table.
- Effort is `high` and `MAX_TOKENS` stays 16000: the setup the repeatability round
  passed with. Preflight check 3 enforces the prompt and effort match.
- Reuse `call_log` and `pricing` for the cap arithmetic and `llm._request_bytes`
  for request size; do not copy them.
- Use temp folders and a temp call log in tests; never touch `var/` or `eval/`
  from the offline suite.
- The run loop must stay under 50 lines per function; split preflight checks out.
- Do not make the live run without a plain "yes" from the user in chat for the cost.
- After a mid-run cap block (possible only if something else spends during the
  run), preflight check 2 refuses a rerun on purpose. What to do with the partial
  runs is the user's decision; do not delete them to get past the check.

## Open questions

- **Spend cap for the run.** Preflight needs `CDH_DAILY_SPEND_CAP_USD` of at least
  $5.38 today (or $5.02 on a fresh UTC day). Recommended: set it to `6` in `.env`
  for the run and back to `5` afterwards. The alternative, lowering `MAX_TOKENS`
  to shrink the worst case, would change the setup the repeatability check passed
  and is not proposed. This does not block steps 1-4.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":13861,"specSha256":"9d0b982ab186138a71b6eb72171f61b0c2c6913cf9b80f8c632114166a718793","branch":"refs/heads/feature/held-out-eval","head":"0a261acf20f1ca3a34f241f986c5a9ae12fe51b1","baseRef":"refs/heads/master","baseCommit":"f6d150f9fbc07f5ff4a15ec531d2d224fdad0887","sourceTree":"083e56565b75696894e9436000dbdae7ffe52719","landing":"pull-request","absentOptional":[]} -->

## Findings

### 9/F-04 [P3] closed - Unattributed fallback iterations are priced at the serving model's rate

**File:** backend/pricing.py:44
**Found:** 2026-12-04 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `cost_usd` prices an iteration with no `model` at `response.model`. In a fallback-served response, `response.model` is the fallback model, while the SDK documents that the declined requested-model hop is a `message` entry (whose `model` is optional). That hop would be charged at the fallback's rate. Not reachable today because only `claude-opus-5-5` is priced, so any fallback model yields `None` and the day fails closed; it becomes a silent mis-costing as soon as a second model is added to `PRICES`.
**Suggested fix:** Pass the requested model (`MODEL`) as the default for iterations that do not name a model, keeping `response.model` only for the iteration-less case, and adjust `test_iterations_summed_per_model`. No current requirement is lost.
**Resolution:** Re-examined 2026-12-08 by /audit: since F-16 the request sends no fallbacks, so no fallback-served response is expected and this path is unreachable while that holds. Left open: the pricing code still has the defect if fallbacks or a second priced model return. Fixed 2026-12-08: `cost_usd` takes a keyword `requested_model` (passed `MODEL` from `backend/llm.py`); `response.model` is used only when usage has no iterations. An iteration that names no model is priced at `requested_model` only when the response has no `fallback_message` entry. In a fallback-served response the SDK lets both the declined requested-model hop and the fallback's earlier tool-loop hops be unnamed `message` entries, so such a hop cannot be attributed and the cost is None (fail closed, as for unpriced models; the spend cap then blocks the day). Tests: `test_unattributed_iteration_priced_at_requested_model`, `test_unattributed_iteration_in_fallback_response_is_none` (failed before the change), `test_named_iterations_in_fallback_response_priced_per_model`, `test_unattributed_iteration_without_requested_model_is_none`. Closed 2026-12-08 by /audit (scope: the files of the six merged fixes, PRs #4-#8 and #10, on master bbf1d51, with their callers and tests; all lenses): `cost_usd` (backend/pricing.py:34-55) uses `response.model` only when usage has no iterations; an unnamed hop is priced at `requested_model` (`MODEL`, passed from backend/llm.py:115, the only caller) and returns None in a fallback-served response or when no requested model is given. Fails closed like an unpriced model, which `check_cap` then blocks. The four F-04 tests pass. No new defect.

### 9/F-22 [P3] closed - A wrongly cased case id passes the dev-case check on Windows

**File:** backend/decision_context.py:27
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `load_case("dev-a")` succeeds on Windows because the filesystem ignores case and `_CASE_ID` allows lowercase, so `scripts/decide.py dev-a` would make the paid call and save the run as `dev-a-<ts>.json` with `case_id` "dev-a". After `load_db`, that run is not listed under DEV-A and `/runs/{id}` finds no case, so it shows no review. Held-out protection is unaffected.
**Suggested fix:** In `load_case`, also raise when `case.get("case_id") != case_id`, and add a test that `load_case("dev-a")` raises `ValueError`.
**Resolution:** Fixed 2026-12-08: `load_case` now raises `ValueError` unless the file's `case_id` equals the requested id exactly, so `dev-a` is refused before any model call; `test_only_dev_cases_load` covers `dev-a`. Closed 2026-12-08 by /audit (scope: the files of the six merged fixes, PRs #4-#8 and #10, on master bbf1d51, with their callers and tests; all lenses): `load_case` (backend/decision_context.py:25-36) raises unless the file's `case_id` equals the requested id, before the split check and before `decide` makes any call; the only other callers (scripts/decide.py, scripts/repeat.py, tests) pass ids already read from cases. `test_only_dev_cases_load` covers `dev-a`. No new defect.

### 9/F-23 [P3] closed - Seed-data tests do not tie a case's id and split to its file

**File:** tests/test_seed_data.py:21
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `load_seed` takes `case_id` and `split` from the file's contents, while `load_case` finds dev cases by file name. A held-out file that said `"split": "dev"` would be listed under `/cases?split=dev` and nothing would fail. All 15 files are consistent today.
**Suggested fix:** In the case well-formedness test, assert `case["case_id"]` equals the file stem and `case["split"]` equals the parent folder (`dev` or `heldout`).
**Resolution:** Fixed 2026-12-08: `test_case_is_well_formed` now asserts `case_id` equals the file stem and `split` equals the parent folder. Checked against deliberately broken copies of HO-01 (`"split": "dev"`, then `"case_id": "HO-99"`): each failed the test at the new assertion; the data was restored. Review follow-up: the test is now parameterized by file path (folder gives the expected split, stem the expected id) and `test_case_ids_are_unique_across_splits` was added, so a copy of `dev/DEV-A.json` placed in `heldout/` (which passed before) now fails both. Closed 2026-12-08 by /audit (scope: the files of the six merged fixes, PRs #4-#8 and #10, on master bbf1d51, with their callers and tests; all lenses): `test_case_is_well_formed` is parameterized by file path and asserts id = stem and split = folder; `test_case_ids_are_unique_across_splits` covers a copy across folders. tests/test_seed_data.py: 20 passed. No new defect.

### 9/F-24 [P3] closed - `spent_today` is unused outside its tests

**File:** backend/call_log.py:111
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** Only tests/test_call_log.py calls `spent_today`; `check_cap` repeats the same sum over today's entries, so the two can drift.
**Suggested fix:** Have `check_cap` sum through one helper (pass it the `today` list) or delete `spent_today` and move its tests to `check_cap`. No current requirement is lost.
**Resolution:** Fixed 2026-12-08: deleted `spent_today`, so `check_cap` holds the only sum of today's spend. Its tests now go through `check_cap` (empty log, other UTC days ignored, several entries summed with an unpriced failed call counted as $0), checking the spend the refusal reports. Closed 2026-12-08 by /audit (scope: the files of the six merged fixes, PRs #4-#8 and #10, on master bbf1d51, with their callers and tests; all lenses): `spent_today` no longer exists anywhere in backend/, scripts/ or tests/; `check_cap` (backend/call_log.py:121-146) holds the only sum of today's spend, and its three spend tests go through `check_cap`. No new defect.

### 9/F-28 [P3] closed - SDK retries may bill attempts the spend cap did not reserve

**File:** backend/llm.py:61
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `anthropic.Anthropic()` keeps the SDK's default `max_retries=2` and retries timeouts, 408/409/429 and 5xx. If Anthropic bills a timed-out or disconnected request and the last attempt fails, the log entry has no cost and `check_cap` counts it as $0, the same shape as F-16 (one reservation, several billed attempts). Unconfirmed: depends on how Anthropic bills client-side timeouts.
**Suggested fix:** Construct the client with `max_retries=0` (the cap and the caller already handle a failed call), or count an `error` after a sent request at its worst-case cost.
**Resolution:** Confirmed 2026-12-08 against the installed SDK (anthropic 2.17.0): `DEFAULT_MAX_RETRIES = 2`, and the client retries 408, 409, 429, 5xx and transport failures such as timeouts. An offline probe with a mock transport returning 500 saw 3 attempts from the default client and 1 with `max_retries=0`. Fixed: `call_model` builds its client with `anthropic.Anthropic(max_retries=0)`, so one cap reservation covers the one attempt sent; a failed attempt is logged as `error` as before. Test: `tests/test_llm.py::test_default_client_never_retries`. Whether Anthropic bills a client-side timeout is still unknown, but no attempt now goes out beyond the one reserved. Closed 2026-12-08 by /audit (scope: the files of the six merged fixes, PRs #4-#8 and #10, on master bbf1d51, with their callers and tests; all lenses): backend/llm.py:64 builds the default client with `anthropic.Anthropic(max_retries=0)`; no other client is constructed in backend/ or scripts/. `test_default_client_never_retries` checks the constructor arguments. No new defect.

### 9/F-29 [P3] closed - A receipt date before the notice date would discard a paid run

**File:** backend/review.py:69
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `redetermination_deadline` raises `ValueError` when the documented receipt date is earlier than the notice date, and `scripts/decide.py` builds the review after the paid call, so the run would not be saved. No dev case has that pattern, so it is unconfirmed.
**Suggested fix:** Have the deadline report reversed dates as not computable (as F-34 did for durations), or catch it in `build_review` and save the run with the deadline marked unavailable.
**Resolution:** Confirmed 2026-12-08 with a synthetic DEV-A whose documented receipt date is before its notice date: `redetermination_deadline` raised `ValueError` and `save_run` saved nothing. Fixed: the deadline now returns `{"reversed": ["notice_date", "documented_receipt_date"]}` (not computable, like F-34's durations), export prints "not computable, documented receipt date is before the notice date", and the run review page says the same; `renderableReview` in `frontend/lib/review.ts` accepts the new shape, so the page no longer falls back to "Review unavailable" (found in PR review). Tests: `test_7_receipt_before_notice_is_not_computable_not_an_error`, `test_receipt_before_notice_still_builds_and_exports_a_review`, `test_receipt_before_notice_still_saves_the_paid_run`, and `frontend/lib/review.test.mjs`. Closed 2026-12-08 by /audit (scope: the files of the six merged fixes, PRs #4-#8 and #10, on master bbf1d51, with their callers and tests; all lenses): `redetermination_deadline` returns `{"reversed": [...]}` instead of raising (backend/deadline.py:134-137); every consumer handles the shape: `_deadline_line` (backend/review.py:146-154), `DeadlineView` (frontend/app/runs/[runId]/page.tsx:230-237), `renderableReview` and the `Deadline` type (frontend/lib/review.ts, frontend/lib/api.ts). The Python and frontend tests for it pass. One new documentation drift in coding-standards.md is recorded separately as F-41. No new code defect.

### 9/F-41 [P3] closed - The coding standards contradict the frontend tests and the reversed deadline

**File:** blueprint/context/coding-standards.md:36
**Found:** 2026-12-08 by /audit (scope: the files of the six merged fixes on master bbf1d51; all lenses)
**Why it matters:** The standards still say "No frontend unit tests: UI is verified by lint, build and page evidence" (lines 36-37), but the F-29 fix added `frontend/lib/review.test.mjs` and `npm --prefix frontend test`, which AGENTS.md now lists under Verify. They also say to return structured results only for expected gaps and to "raise only for inconsistent input" (lines 27-28), while `redetermination_deadline` now returns `{"reversed": [...]}` for an inconsistent receipt date, by design (F-29). An agent that reads the standards before changing code could delete the frontend tests or reintroduce the `ValueError`. ID F-41 rather than F-30: F-30 to F-40 were used earlier in this ledger and are archived.
**Suggested fix:** In coding-standards.md, replace the "No frontend unit tests" sentence with the Node test runner for pure helpers in `frontend/lib/*.test.mjs`, and amend the structured-results rule to include reversed dates reported as not computable (`{"reversed": [...]}`) when a raise would discard a paid run. No current requirement is lost.
**Resolution:** Fixed 2026-12-08: coding-standards.md now names the Node test runner for pure helpers in `frontend/lib/*.test.mjs` (`npm --prefix frontend test`), and the structured-results rule now covers dates that run backwards, reported as `{"reversed": [...]}` rather than raised so a paid run is kept. Documentation only; no code changed. Closed 2026-12-09 by independent review (fresh subagent, claude-opus-5-5) of f6d150f..0a261ac: coding-standards.md:27-29 now allows `{"reversed": [...]}` for dates that run backwards, :40-41 names the Node test runner for `frontend/lib/*.test.mjs`, and the "No frontend unit tests" sentence is gone. No new defect.

### 9/F-42 [P3] closed - The held-out refusal test only passes when pytest runs from the project root

**File:** tests/test_decide_script.py:59
**Found:** 2026-12-08 by /audit (scope: current; lens: tests; independent review)
**Why it matters:** `test_the_script_refuses_a_held_out_case_without_a_call` starts `python scripts/decide.py HO-01` with a relative script path and no `cwd`, so it resolves against the directory pytest was started from. Run from anywhere else (for example `.venv/Scripts/python -m pytest "<project>/tests/test_decide_script.py"` from another folder) the child exits 2 with "can't open file" and the `not a dev case` assertion fails. It fails safe (no call is possible), but the Verify command depends on the working directory, and the test would report a false failure instead of proving the refusal.
**Suggested fix:** Build the path from the project root (`ROOT / "scripts" / "decide.py"`, with `ROOT` from `backend.env.PROJECT_ROOT`) and pass `cwd=ROOT` to `subprocess.run`. No current requirement is lost.
**Resolution:** Fixed 2026-12-08 by /implement: the test builds the script path from `PROJECT_ROOT` and passes `cwd=PROJECT_ROOT`; it passes when pytest starts outside the project. Closed 2026-12-09 by independent review (fresh subagent, claude-opus-5-5) of f6d150f..092a701: tests/test_decide_script.py:55-63 builds the script path from `PROJECT_ROOT` and passes `cwd=PROJECT_ROOT`; the empty key, empty cap and temp call log mean a regression still cannot spend. No new defect.

### 9/F-43 [P1] closed - A paid held-out call could run twice

**File:** backend/heldout_eval.py:216
**Found:** 2026-12-08 by user-supplied review of the uncommitted feature/held-out-eval changes
**Why it matters:** Preflight looked only for saved runs, which appear after the model responds. A process stopped after the provider accepted HO-01 but before `save_run` finished would pass preflight on restart and pay for HO-01 again; two simultaneous launches could both pass preflight.
**Suggested fix:** Atomically create a persistent run-start marker after preflight and before the first request.
**Resolution:** Fixed 2026-12-08 by /implement: `claim_start` creates `var/heldout-eval.started` with exclusive create before the first call, preflight refuses while it exists, and a launch that loses the race refuses without a call. Tests cover the marker existing at the first request, a restart after an interrupted call, and a second launch. Closed 2026-12-09 by independent review (fresh subagent, claude-opus-5-5) of f6d150f..092a701: `preflight` refuses while `var/heldout-eval.started` exists (heldout_eval.py:173) and `claim_start` (194-202) creates it with `open("x")` after preflight and before the first `decide`, so a restart or a launch that loses the race makes no call. Tests at tests/test_heldout_eval.py:244-271 exercise all three paths. No new defect.

### 9/F-44 [P2] closed - A missing held-out case silently changed the denominator

**File:** backend/heldout_eval.py:24
**Found:** 2026-12-08 by user-supplied review of the uncommitted feature/held-out-eval changes
**Why it matters:** `HELDOUT_IDS` came from whatever `HO-*.json` files existed, so a missing HO-13 would spend 12 calls, score out of 12, and then block a corrected run.
**Suggested fix:** Validate the discovered ids against exactly HO-01..HO-13 before any call and name missing or unexpected ids.
**Resolution:** Fixed 2026-12-08 by /implement: `HELDOUT_IDS` is the fixed list HO-01..HO-13 and preflight's `case_set_problem` refuses, naming missing and unexpected ids, before pricing the cap or creating the marker. Closed 2026-12-09 by independent review (fresh subagent, claude-opus-5-5) of f6d150f..092a701: `HELDOUT_IDS` is fixed at heldout_eval.py:24, the run loop iterates it, and `case_set_problem` (123-135) returns before `_cap_problem` and before `claim_start`; tests at tests/test_heldout_eval.py:285-299 cover missing, unexpected and look-alike ids and the committed set. No new defect.

### 9/F-45 [P2] closed - A call-log override applied only to preflight

**File:** backend/heldout_eval.py:229
**Found:** 2026-12-08 by user-supplied review of the uncommitted feature/held-out-eval changes
**Why it matters:** `run_eval(log_path=...)` priced the run against the supplied log, but `decide` called `call_model` with its default log, so the run could pass preflight and still be blocked partway.
**Suggested fix:** Pass the same log path to every model call, with an offline test.
**Resolution:** Fixed 2026-12-08 by /implement: `run_eval` binds `log_path` into the call. An offline test drives the real `call_model` with a fake client while the default log has spent the cap; all 13 calls complete and are logged only in the supplied log (the test fails when the binding is removed). Closed 2026-12-09 by independent review (fresh subagent, claude-opus-5-5) of f6d150f..092a701: heldout_eval.py:229 binds `log_path` with `partial`, and `call_model` accepts it (llm.py:33); tests/test_heldout_eval.py:302-323 drives the real `call_model` with a fake client against a spent default log and asserts all 13 entries land in the supplied log only. No new defect.

## Independent review

**Status:** passed
**Target commit:** 0a261acf20f1ca3a34f241f986c5a9ae12fe51b1
**Base commit:** f6d150f9fbc07f5ff4a15ec531d2d224fdad0887
**Base ref:** origin/master
**Spec hash:** 9d0b982ab186138a71b6eb72171f61b0c2c6913cf9b80f8c632114166a718793
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-09T00:28:07Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-09T00:30:30Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Commands

- `git rev-parse HEAD`, `git merge-base origin/master HEAD`, `sha256sum blueprint/context/current-feature.md`, `git status --porcelain --untracked-files=all`: pass (HEAD = target, merge base = base, spec hash matches, only review.md differed)
- `.venv/Scripts/python -m pytest` (CDH_TEST_DATABASE_URL unset): pass, 407 passed, 21 skipped (DB tests and the live held-out test skip)
- Offline cross-check script (reviewer scratchpad, no model calls): re-rendered `eval/heldout-results.md` from the 13 saved `var/runs/HO-*.json` with `backend.heldout_eval.render_markdown`/`_meta` and the labels in `data/cases/heldout/`; joined each run's `request_id` to `var/model_calls.jsonl`: pass

### Evidence

- Delta f6d150f..0a261ac (16 files): backend/heldout_eval.py, decision.py `decision_request`/`policy_gap`, decision_context.py split loading, call_log.py `spent_today`, scripts/decide.py `save_run(split=)`, tests/conftest.py, tests/test_heldout_eval.py, tests/test_heldout_live.py, tests/test_decision*.py, tests/test_decide_script.py, AGENTS.md, spec, ledger, eval/heldout-results.md. No `data/` or prompt file changes.
- Results file is byte-identical to a re-render from the 13 saved runs (one run per case, HO-01..HO-13, all `decided`, model claude-opus-5-5, effort high, prompt sha256 a3077da6..., which matches the current prompt and the passed repeatability summary DEV-A_DEV-B-20261208T210023Z).
- Cost: each run's `cost_usd` equals its single call-log entry by request_id; sum $0.487912 = header $0.4879. The 13 log entries since the start marker (2026-12-09T00:24:45Z) are exactly the 13 HO request_ids; no extra or repeated paid call.
- Scores recomputed with `score()` against labels: action 12 of 13 (HO-03 gather vs appeal), evidence 9 of 13 (HO-03, HO-10, HO-11, HO-12), matching the file and the spec.
- Spec claims hold: HO-03 `rec.pain.onset_date` = 2026-07-20 with source "Spine clinic intake note" dated 2026-07-01, and the run's prose names that conflict; HO-10 cited only claim.icd10 (missing rec.dx.clinical), HO-11 only claim.lines (missing rec.procedure), HO-12 only claim.icd10 (missing remit.rarc).
- Security: held-out loading requires an explicit `split`, a strict id regex, exact case-sensitive id and split match; `decide.py` still refuses HO ids (subprocess test with empty key/cap); model input carries no label (parametrized over all 13). Marker exclusive-create, results `open("x")`, and saved-run checks prevent a second paid run.
- Performance: one bounded loop of 13 calls; cap priced once over summed worst cases (test confirms equality with per-call sum).

### Findings

- No new findings.
- F-41 closed (repair confirmed in coding-standards.md:27-29, 40-41).
- F-46 [P3] re-examined, remains open (non-blocking).

### Remaining risk

- Database tests skipped (CDH_TEST_DATABASE_URL not set); importing the HO runs with `scripts/load_db.py` was not exercised.
- Frontend verify commands (`npm --prefix frontend test`, `lint`, `build`) not run; the delta touches no frontend code.
- The spec's statement that the daily cap was set back to $5 was not verified: `.env` was out of bounds for this review.
- The live held-out path itself was not re-run (by rule); its correctness is evidenced by the saved runs, the call log and the offline fake-driven tests.

## Try it now

Run (PowerShell, from the project folder; makes no model call and costs nothing):

```powershell
Get-Content eval/heldout-results.md
```

```powershell
.venv/Scripts/python -m pytest tests/test_heldout_eval.py -q
```

Then:

- The results file shows the run's header (model claude-opus-5-5, effort high, prompt sha256, cost $0.4879), the 13-row table, "Expected action chosen: 12 of 13", "Expected evidence cited: 9 of 13", and four miss lines (HO-03, HO-10, HO-11, HO-12).
- The test file passes. It drives the whole eval with a fake model: scoring, the table, preflight refusals (marker, results file, saved runs, case set, repeatability, cap) and the run-once marker.

Expected: `var/heldout-eval.started` exists, so the eval cannot start again. The live command refuses in preflight, before any model call. Do not delete the marker: what to do with the held-out set after its one run is the user's decision.

This proves:

The held-out score is a one-time, reproducible record: the table is rendered from the 13 saved runs, and the code refuses a second paid run.
