# Findings

> **Generated file.** The findings ledger: review findings raised by `/audit`
> against the work in progress, each with a durable ID, severity (P0-P3), and
> status. `/implement` marks repaired findings `fixed`, a later `/audit` pass
> moves them to `closed`, and `/complete` refuses to land while any P0 or P1
> finding is `open` or `fixed`, then archives resolved findings with the work
> and resets this file.

### F-03 [P3] fixed - A malformed call log line makes every call raise before logging

**File:** backend/call_log.py:36
**Found:** 2026-12-04 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `_entries_on` parses every line with `json.loads` and indexes `e["ts"]` with no guard. A partial trailing line (for example a process killed mid-write) or a hand-edited entry makes `check_cap` raise `JSONDecodeError`/`KeyError`, so `call_model` raises instead of returning a `CallResult`, and nothing is logged, for every call until someone repairs the file by hand. Reproduced locally with a truncated second line. Spend stays safe (it fails closed), so this is low severity, but it breaks the "every outcome returns a result and is logged" contract with an unhelpful error.
**Suggested fix:** In `check_cap`, treat an unreadable log as a cap refusal with a clear reason (for example "Call log is unreadable at line N; live calls are disabled") so the wrapper still returns `blocked_by_cap` and logs. Add a test with a truncated line. No current requirement is lost.
**Resolution:** Fixed 2026-12-07, test-first. `_entries_on` raises `UnreadableLog` naming the first line that is not a JSON object with a string `ts`; `check_cap` turns it into a cap refusal ("Call log … is unreadable at line N; live calls are disabled until it is repaired."), so `call_model` returns `blocked_by_cap` and logs. `append` starts a new line when the file ends mid-line, so that log entry stays readable. Tests: `test_truncated_line_blocks_with_clear_reason`, `test_entry_without_usable_timestamp_blocks` (4 cases), `test_append_after_truncated_line_starts_a_new_line`, `test_unreadable_log_is_blocked_and_logged`; full suite 225 passed, 15 skipped. Awaiting `/audit` to close.

### F-04 [P3] open - Unattributed fallback iterations are priced at the serving model's rate

**File:** backend/pricing.py:44
**Found:** 2026-12-04 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `cost_usd` prices an iteration with no `model` at `response.model`. In a fallback-served response, `response.model` is the fallback model, while the SDK documents that the declined requested-model hop is a `message` entry (whose `model` is optional). That hop would be charged at the fallback's rate. Not reachable today because only `claude-opus-5-5` is priced, so any fallback model yields `None` and the day fails closed; it becomes a silent mis-costing as soon as a second model is added to `PRICES`.
**Suggested fix:** Pass the requested model (`MODEL`) as the default for iterations that do not name a model, keeping `response.model` only for the iteration-less case, and adjust `test_iterations_summed_per_model`. No current requirement is lost.
**Resolution:**

### F-05 [P3] fixed - A conservative-care entry with a missing date gets a bare null duration

**File:** backend/decision_context.py:84
**Found:** 2026-12-05 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `_care_durations` sets `duration_days: None` for an entry whose `start_date` or `end_date` is absent, but unlike the other derived values it does not say which input is missing. The spec (Step 1) and the coding standard "Never guess a missing date or fact: return what is missing" ask for a null with the missing input named. The prompt tells the model a null means the dates are not documented, so the decision is still safe; the gap is that code, and later the rendered facts, cannot tell the reviewer which date is missing. Not reachable with DEV-A or DEV-B (DEV-A has both dates on every entry, DEV-B has no entries), so it only matters for future cases.
**Suggested fix:** When an entry lacks a date, add `"missing": ["start_date"]` / `["end_date"]` (or both) to that entry, and add one test that drops an entry's `end_date`. No current requirement is lost.
**Resolution:** Fixed 2026-12-07, test-first. `_care_durations` now adds `"missing"` (`["start_date"]`, `["end_date"]` or both) to an entry whose dates are absent; complete entries keep their exact previous shape, so DEV-A and DEV-B model input is unchanged. Test: `test_care_entry_missing_a_date_names_it` (3 cases, also asserting the other entry still reads 42 days with no extra key); full suite 228 passed, 15 skipped. Awaiting `/audit` to close.

### F-08 [P2] fixed - The CI.6 summary omits the 14-day repeat pathway

**File:** data/policy/L39240_R5_JF.json:224
**Found:** 2026-12-05 by external review of features 1-5
**Why it matters:** The reviewer-facing summary of `L39240.CI.6` says a repeat ESI needs 50% improvement for 3 months, but the verbatim text also allows a repeat after 14 days, with a different approach, when the first injection failed and the rationale is documented. Code renders the summary as a fact sentence, so a case relying on the 14-day pathway would show a criterion that seems to contradict the recommendation.
**Suggested fix:** Rewrite the summary to name both pathways; the seed-data tests keep the verbatim text unchanged.
**Resolution:** Fixed 2026-12-07, test-first. Rewrote only the `summary` of `L39240.CI.6` in `data/policy/L39240_R5_JF.json` to name both pathways (50% improvement for 3 months, or a repeat after 14 days with a different approach, level or medication and the rationale documented); the verbatim `text` is unchanged. The summary is display-only (criterion fact, gather question, prose-check allowed values); the model input does not include it, so dev-pair runs are unaffected. Every value the extractor finds in the new summary also appears in the verbatim text. Test: `test_ci6_fact_names_both_repeat_pathways`; full suite 233 passed, 15 skipped. A database loaded earlier still holds the old summary until `scripts/load_db.py` is rerun. Awaiting `/audit` to close.

### F-09 [P2] open - The spend cap preflight ignores input cost

**File:** backend/call_log.py:65
**Found:** 2026-12-05 by external review of features 1-5 (reproduced locally)
**Why it matters:** `check_cap` compares spent plus `max_output_cost(model, max_tokens)` to the cap, but the logged cost includes input tokens (about 5,800 per decision call, about $0.023). A call admitted right at the cap can end above it.
**Suggested fix:** Pass an input estimate (for example the request's character count or a token count) into the preflight and add its cost, or document the setting as an output-only guard. Add a test at the boundary.
**Resolution:**

### F-10 [P2] fixed - The model cannot see whether the claim's diagnosis is covered

**File:** backend/decision_context.py:116
**Found:** 2026-12-05 by external review of features 1-5 (reproduced locally)
**Why it matters:** `_policy_view` sends only the intro sentence of `A58993.ICD.G1`; its `covered_icd10` list never reaches the model, so it cannot check the claim's ICD-10 codes against the article.
**Suggested fix:** Compute in code, for each code in `claim.icd10`, whether the active article lists it, and add the result to `derived_by_code`. Add a test for a covered and an uncovered code.
**Resolution:** Fixed 2026-12-07, test-first. New `icd10_coverage(fields, policy)` in `backend/decision_context.py` checks each `claim.icd10` code against every `covered_icd10` list in the policy in effect and is sent as `derived_by_code.icd10_coverage` (`{"value": [{"code", "covered"}], "computed_from": [...]}`, or null with `missing` naming `claim.icd10` and/or `policy.covered_icd10`). `backend/prompts/decision.md` now explains the value and tells the model not to judge coverage itself. Tests: `test_dev_a_diagnosis_is_on_the_covered_list`, `test_uncovered_diagnosis_is_flagged_by_code` (M54.50 on a copy of DEV-A; no held-out case was loaded or run), `test_coverage_names_what_is_missing`, `test_prompt_explains_the_coverage_check`; full suite 232 passed, 15 skipped. This changes the dev-pair model input and the prompt hash, so the Feature 4 live runs and the Feature 6 repeatability round predate it; rerun the repeatability check (paid, needs approval) before the held-out eval. Awaiting `/audit` to close.

### F-12 [P3] fixed - "a day-to-day" is read as a one-day duration

**File:** backend/prose_check.py:28
**Found:** 2026-12-05 by /audit (scope: current; lens: all)
**Why it matters:** The new `a`/`an` quantity matches "a day" inside "a day-to-day basis" (the hyphen ends the unit at a word boundary), so ordinary prose is blocked with a `duration` mismatch. It fails closed, so no unsupported value gets through; the cost is a needless block that a reviewer must edit around.
**Suggested fix:** Do not treat an article-led match as a duration when the unit is followed by `-to-` (or more generally by a hyphen), and add a test for "day-to-day". No current requirement is lost.
**Resolution:** Fixed on `fix/appeal-citation-and-duration-check`: an `a`/`an` match followed by `-to-` is not a duration; "a month-long course" and "a week-long trial" are still blocked. Test in `tests/test_prose_check.py`.

### F-13 [P3] fixed - An appeal can cite the "no appeal rights" code rule

**File:** backend/decision.py:74
**Found:** 2026-12-05 by /audit (scope: current; lens: all)
**Why it matters:** F-06 now requires an appeal to cite a criterion, but any allowed criterion satisfies it, including `CODE.RARC.MA130`, whose meaning is "no appeal rights; correct it and submit it again". A case carrying MA130 could get an appeal draft that cites the rule saying it cannot be appealed. Reachable only when the remittance has MA130 and the model picks appeal, so not seen on the dev pair.
**Suggested fix:** Reject `appeal` when the cited criterion is a code rule (its id starts with `CODE.`), with a test; or require an appeal to cite an LCD or article chunk. No current requirement is lost.
**Resolution:** Fixed on `fix/appeal-citation-and-duration-check`: `appeal_problem` in `backend/decision.py`, used by `parse_decision` and `build_review`, rejects an appeal whose criterion id starts with `CODE.`; `correct` citing MA130 still gives a correction note. Tests in `tests/test_decision.py` and `tests/test_review.py`.

### F-14 [P3] fixed - AGENTS.md understates the spend cap a full repeat round needs

**File:** AGENTS.md:96
**Found:** 2026-12-05 by /audit (scope: current; lens: all; independent review)
**Why it matters:** The new Commands entry says the cap "needs room for spend so far plus one worst-case call". That is the condition for the next single call, not for the round. The spec (Step 3) states the real requirement: today's spend plus about $0.40 for the 10 calls plus about $0.32 for the worst-case reservation. A reader who sets the cap from AGENTS.md gets a round that the cap stops partway, after paying for some calls, and that exits 1 without a usable result.
**Suggested fix:** Reword to "the cap needs room for spend so far plus the round (about $0.40) plus one worst-case call (about $0.32)", matching the spec. Docs only; no current requirement is lost.
**Resolution:** Fixed on `fix/repeat-cap-wording-and-test-env`: the AGENTS.md entry now says a full round needs a cap of at least spend so far plus the round (about $0.40) plus one worst-case call (about $0.32).

### F-15 [P3] fixed - Repeat-script tests load the real project .env into the test process

**File:** tests/test_repeat_script.py:47
**Found:** 2026-12-05 by /audit (scope: current; lens: tests; independent review)
**Why it matters:** `_run` calls `scripts.repeat.main`, which calls `load_env()` with its default path (the project-root `.env`). In a checkout that has a `.env` (the main checkout holds an API key and the daily cap), every test after these leaks those variables in `os.environ` for the rest of the pytest session. No live call is reachable today, because every `call_model` test injects a fake client or patches `anthropic.Anthropic`, but the suite's "no live API calls" guarantee now depends on that discipline, and env-sensitive tests can pass or fail depending on whether a developer's `.env` exists and on test order. Not seen in this worktree, which has no `.env`.
**Suggested fix:** In `_run`, `monkeypatch.setattr("scripts.repeat.load_env", lambda: None)` (or give `main` an `env_path` seam and point it at a missing file). No current requirement is lost.
**Resolution:** Fixed on `fix/repeat-cap-wording-and-test-env`: an autouse fixture in `tests/test_repeat_script.py` replaces `scripts.repeat.load_env` with a no-op; `test_a_run_leaves_the_environment_unchanged` checks `os.environ` is unchanged after a run. `scripts/repeat.py` still loads `.env` for the CLI.

### F-18 [P3] fixed - A saved run with a wrong-typed value can stop the whole run import

**File:** backend/db.py:166
**Found:** 2026-12-05 by /audit (scope: current; lenses: quality, security, performance, tests; independent review)
**Why it matters:** `import_runs` skips a run only on `psycopg.DataError`. Reproduced in a throwaway test schema: a run whose `ts` is a JSON number raises `DatatypeMismatch`, and one whose `effort` is an object raises `ProgrammingError` (cannot adapt `dict`). Both escape the loop, so every later file in sorted order is not imported, and `scripts/load_db.py` prints only `database error (<class>)` and exits 1 without naming the file. Files before it stay committed and a rerun is idempotent, so nothing is corrupted. Runs come from `save_run`, whose types are controlled, so this needs a hand-edited or foreign file; the spec only requires skipping invalid JSON and missing keys.
**Suggested fix:** In `import_runs`, catch `psycopg.DataError` and `psycopg.ProgrammingError` (or check that the required keys are strings and `cost_usd` is a number or null before inserting) and skip the file with its name. Add a test with a numeric `ts`. No current requirement is lost.
**Resolution:** Fixed 2026-12-07, test-first. `import_runs` in `backend/db.py` now also skips a file on `psycopg.errors.DatatypeMismatch` (a number for `ts`) and on a client-side `psycopg.ProgrammingError` with no SQLSTATE (a value psycopg cannot send, such as an object for `effort`), naming the file with the existing reason. A `ProgrammingError` that carries a SQLSTATE, such as a missing `saved_runs` table, is not about one file and still raises. Tests: `test_a_wrong_typed_run_is_skipped_and_later_runs_still_import` (both cases failed first; now the bad file is skipped and the later valid file is stored) and `test_import_without_the_schema_raises_instead_of_skipping`. Full suite 235 passed, 18 skipped; with `CDH_TEST_DATABASE_URL`, 253 passed. Awaiting `/audit` to close.

### F-19 [P3] fixed - The run list fetches every stored run document only to drop it

**File:** backend/api.py:88
**Found:** 2026-12-06 by /audit (scope: current; lenses: quality, security, performance, tests; independent review)
**Why it matters:** `GET /runs` builds its summaries from `db.list_runs` (backend/db.py:177), which selects `_RUN_COLUMNS` including the full `doc` jsonb for every row, with no limit. The endpoint then keeps only the ten summary columns. Each run doc carries the model prose and call metadata, so the list's database transfer grows with the full size of every saved run, not with the summary it returns. Harmless at today's handful of runs; it is the list the public replay (feature 10) will hit on every load. Unverified at scale: no profiling evidence.
**Suggested fix:** Give `db.list_runs` the summary columns only (or a `columns` argument used by the API), keeping `get_run` on the full column set. No current requirement is lost.
**Resolution:** Fixed 2026-12-07, test-first. `backend/db.py` now has `_RUN_LIST_COLUMNS` (every run column except `doc`); `list_runs` selects it, and `get_run` keeps the full set (`_RUN_COLUMNS` = list columns plus `doc`). `GET /runs` already returned only summary keys, so its response is unchanged. Test: `test_run_list_leaves_out_the_full_document` failed first and now passes; `test_both_run_formats_import_once` now reads the stored document through `get_run` instead of the list. Full suite 235 passed, 19 skipped; with `CDH_TEST_DATABASE_URL`, 254 passed. Awaiting `/audit` to close.

### F-27 [P3] closed - Inherited object keys are treated as case fields

**File:** frontend/app/runs/[runId]/page.tsx:31
**Found:** 2026-12-07 by /audit (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `findField` tests `id in section`, which is true for inherited keys such as `constructor` or `__proto__`. A stored review (read from an imported file) citing such a field id would show the Object constructor as a field: "Not documented in the record" with no label, instead of "Field not in this case record". No crash and no data exposure; it needs a hand-edited run file.
**Suggested fix:** Use `Object.hasOwn(section, id)`. No current requirement is lost.
**Resolution:** Fixed 2026-12-07, test-first. `findField` moved from the run page to `frontend/lib/review.ts` (so it can run outside React) and now uses `Object.hasOwn(section, id)`. A Node check of the real module failed first for `constructor`, `__proto__`, `toString` and `hasOwnProperty`, and passes after the fix; own fields and absent ids behave as before. Run 2 still shows `rec.conservative_care` and `L39240.CI.1.c` in the browser. Awaiting `/audit` to close. Closed 2026-12-07 by /audit (scope: current = landed Feature 8, 19d1ae6..2f0ff9a; all lenses): `findField` in `frontend/lib/review.ts` checks `Object.hasOwn(section, id)`, and the run page's field and date-of-service lookups both go through it. Running the module with Node, `findField(record, "constructor")` returns undefined. No new defect.

### F-28 [P3] closed - The date-of-service policy filter for rebuilds has no direct test

**File:** backend/api.py:82
**Found:** 2026-12-07 by /audit (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `_policy_for` decides which policy a rebuilt review may cite (the F-21 repair). Its undocumented, non-string and invalid-date branches return no policy, so a policy citation becomes "Review unavailable", but no test exercises it: the unit tests pass the policy in, and the database tests only reach the documented DEV-A/DEV-B dates.
**Suggested fix:** Add unit tests that call `_policy_for` with a fake connection (or assert `get_run` on a case copy with an undocumented date) and expect `[]` without a query. No current requirement is lost.
**Resolution:** Fixed 2026-12-07. New tests in `tests/test_api.py`: `test_policy_for_a_rebuild_needs_a_documented_valid_date` (no case, no claim field, undocumented, null, a number, an invalid date, an empty string: each returns `[]` with no `policy_in_effect` call) and `test_policy_for_a_rebuild_queries_the_documented_date`. They passed on first run because this was a coverage gap, not a bug; removing the `documented` check made one fail, then the code was restored. Awaiting `/audit` to close. Closed 2026-12-07 by /audit (scope: current = landed Feature 8; all lenses): `test_policy_for_a_rebuild_needs_a_documented_valid_date` covers 7 unusable dates and asserts no `policy_in_effect` call; `test_policy_for_a_rebuild_queries_the_documented_date` asserts the parsed date is queried. `tests/test_api.py`: 31 passed with the test database. No new defect.

### F-29 [P3] closed - The scaffold README was left in the frontend

**File:** frontend/README.md:1
**Found:** 2026-12-07 by /audit (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** Step 2 says to strip the starter page and assets. `frontend/README.md` is the generic create-next-app README (Vercel deploy links, `npm run dev` from inside the folder), which contradicts the project's documented commands in `AGENTS.md`. The builder's delete was blocked by a tool hold.
**Suggested fix:** Delete `frontend/README.md`; `AGENTS.md` already documents the frontend commands. No current requirement is lost.
**Resolution:** Fixed 2026-12-07. Deleted `frontend/README.md` (the create-next-app README); `AGENTS.md` documents the frontend commands. Lint and build pass. Awaiting `/audit` to close. Closed 2026-12-07 by /audit (scope: current = landed Feature 8; all lenses): `frontend/README.md` is absent from the working tree and from `HEAD` (`git ls-tree` returns nothing); `AGENTS.md` documents the frontend commands. No new defect.

### F-30 [P3] closed - A saved run with a non-string criterion id gives an untyped 500

**File:** backend/api.py:78
**Found:** 2026-12-07 by /audit (scope: current = landed Feature 8, 19d1ae6..2f0ff9a; lenses: quality, security, performance, tests)
**Why it matters:** `run_review` catches `KeyError`, `ValueError` and `TypeError` from `build_review`, but a saved run whose `criterion_id` is a number or a list reaches `criterion_id.startswith("CODE.")` in `backend/decision.py:69` and raises `AttributeError`. Reproduced in a throwaway schema on the test database: `import_runs` accepted both runs (the `text` column takes the value by assignment cast), and `GET /runs/{id}` returned a plain-text "Internal Server Error" for each, outside the `{"detail": ...}` error contract. The review screen then shows "The API is not reachable" instead of "Review unavailable" with the saved decision. No crash of the server and no data exposure; it needs a hand-edited run file.
**Suggested fix:** In `run_review`, return `(None, None)` when `action`, `criterion_id` or `prose` is neither a string nor null (or add `AttributeError` to the caught exceptions), and add a parametrized unit test with an int and a list `criterion_id`. No current requirement is lost.
**Resolution:** Fixed 2026-12-07, test-first. `run_review` in `backend/api.py` now returns `(None, None)` when `action`, `criterion_id` or `prose` is neither a string nor null (`TEXT_DECISION_KEYS`), before `build_review` runs. Tests: four new cases in `test_no_review_when_it_cannot_be_built` (appeal with criterion_id 5, appeal with a list criterion_id, a list action, a dict prose); the two criterion cases failed first with `AttributeError` and the list action was rebuilt as a blocked review, and all now pass. Rechecked end to end in a throwaway schema on the test database: both imported runs return 200 with `review: null`. `tests/test_api.py` 35 passed; full suite 278 passed with the test database. Awaiting `/audit` to close. Closed 2026-12-07 by /audit (scope: current = landed fix 2f0ff9a..7c20035; all lenses): `run_review` (backend/api.py:76-78) rejects any `action`, `criterion_id` or `prose` that is not a string or null before `build_review` runs, so the `.startswith` in `backend/decision.py:69` only sees strings. Probed 10 more malformed runs (bool action, float and dict criterion, nested field_ids, list case_id and reason, dict outcome): none raises; each rebuilds or gives no review. `tests/test_api.py` 27 passed, 8 skipped without a database. No new defect.
