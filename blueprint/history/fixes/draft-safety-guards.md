# Fix: Draft safety guards

**Type:** Fix
**Status:** verified
**Branch:** `fix/draft-safety-guards`
**Fixes:** F-31, F-32

## The problem

- **F-31** - `appeal_problem` (`backend/decision.py:62`) only refuses an appeal
  whose *cited criterion* is a code rule (`CODE.…`). It never looks at the
  remittance. A case whose remit carries RARC MA130 ("no appeal rights; correct
  it and submit it again") can still produce an `appeal_draft` when the model
  cites a valid LCD criterion: `parse_decision` accepts it and `build_review`
  drafts it. Reproduced on a DEV-A copy with `remit.rarc` = `["N115", "MA130"]`.
- **F-32** - the prose checker (`backend/prose_check.py:36`) reads number words
  one at a time and knows no magnitude words. Unsupported quantities slip
  through or are misread:
  - `"one hundred appointments"` and `"a hundred visits"` extract nothing, so
    they pass draft, approval and export.
  - `"thirty-five"` extracts 30 and 5; `"two thousand"` extracts only 2. Either
    passes when its pieces happen to be allowed values.
  - The same holds inside durations: `"thirty-five days"` reads as 5 days plus
    the number 30, and `"one hundred days"` extracts nothing.

Both reproduced locally; no model call involved.

## The fix

- **F-31:** an appeal is refused when the remittance says there are no appeal rights.
  - `decision_context.py` gets `no_appeal_codes(fields) -> list[str]`: the RARCs
    in `remit.rarc` that are in a `NO_APPEAL_RARCS = ("MA130",)` constant. It
    reads the listed value whatever the `documented` flag says, so it fails safe.
  - `build_context` adds `"no_appeal_codes"` to the context it returns (not to
    `model_input`; the model already sees MA130's paraphrase in `remit_codes`).
  - `appeal_problem(action, criterion_id, no_appeal_codes=())` returns
    `"the remittance says the claim has no appeal rights (MA130)"` for any
    `appeal` when the list is non-empty, checked before the criterion rules.
    `correct` and `gather` are unaffected, so the HO-12 path still works.
  - `parse_decision` passes `ctx["no_appeal_codes"]`, so `decide` gives
    "No draft generated: the remittance says …".
  - `build_review` passes `no_appeal_codes(case_fields(case))`, so saved or
    rebuilt runs come back `blocked` with that reason and no draft text.
  - The schema, the prompt and `model_input` are unchanged, so DEV-A and DEV-B
    model input is byte-identical and no repeatability rerun is needed.
- **F-32:** a run of number words is read as one quantity.
  - One `_QUANTITY` pattern covers: number words (`zero`-`twenty`, the tens,
    `hundred`, `thousand`, `million`) joined by spaces, hyphens or `and`; a
    leading `a`/`an` only when a magnitude word follows (`a hundred`); and digits
    followed by a magnitude word (`5 thousand`).
  - `_quantity` folds the run into one value with the usual accumulator
    (`one hundred and five` -> 105, `thirty-five` -> 35, `two thousand` -> 2000).
  - `_DURATION` uses `_QUANTITY` for its quantity, so `thirty-five days` is one
    35-day token and `one hundred days` is 100 days.
  - The standalone number-word pass uses `_QUANTITY` too. A lone `one` stays
    ignored (`no one`, `the one criterion`), but `one` inside a run counts.
  - Allowed values come from the same extractor, so stored `100` and written
    `one hundred` still match.
  - Must not break: `twice a day`, `a day-to-day basis`, `a month-long course`,
    `four (4) weeks`, `six (99) weeks` blocked, dates, codes, money.
- No new dependency, configuration or data-file change.

## Build steps

1. [x] **F-31, test-first.** Add tests, see them fail, then make the change above.
   - *Done when:* on a DEV-A copy with `remit.rarc` = `["N115", "MA130"]`,
     `parse_decision` rejects an appeal citing `L39240.CI.1.c` with the
     no-appeal-rights reason; `build_review` blocks the same decision; `correct`
     and `gather` on that copy still draft; unmodified DEV-A appeals still draft.
2. [x] **F-32, test-first.** Add extractor and end-to-end tests, see them fail, then
   make the change above.
   - *Done when:* `extract` gives 100 for `one hundred` and `a hundred`, 35 for
     `thirty-five`, 2000 for `two thousand`, 105 for `one hundred and five`, 5000
     for `5 thousand`, 35 days for `thirty-five days`, and 100 days for
     `one hundred days`. On DEV-A, prose saying `The patient attended one hundred
     appointments` is blocked at `build_review`, blocked at `approve`, and
     blocked at `export` when it is put into an approved review. Every existing
     prose-check test still passes.

## Verify

- `.venv/Scripts/python -m pytest` - full suite passes, including the new tests
  for F-31 and F-32.
- Ask the checker by hand:
  `.venv/Scripts/python -c "from backend.prose_check import extract; print(extract('one hundred appointments, thirty-five days'))"`
  shows a 100 number token and a 35-day duration token.
- In `blueprint/context/findings.md`, F-31 and F-32 are marked `fixed` with the
  test names, awaiting `/audit` to close.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":5122,"specSha256":"6b774a50660326009877dc2e866d9c91f42ab71af07a92bca00a7b5e00321ae0","branch":"refs/heads/fix/draft-safety-guards","head":"e6f5fe75cfdfeca6e2b00fda83f9d49d7161c0bb","baseRef":"refs/heads/master","baseCommit":"b92b48257e4945ee235f7decbbf5cdf100540679","sourceTree":"f962b57c9985fe7d8d8e6676c5f84a0ec1187b4a","landing":"local-merge","absentOptional":[]} -->

## Findings

### draft-safety-guards/F-03 [P3] closed - A malformed call log line makes every call raise before logging

**File:** backend/call_log.py:36
**Found:** 2026-12-04 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `_entries_on` parses every line with `json.loads` and indexes `e["ts"]` with no guard. A partial trailing line (for example a process killed mid-write) or a hand-edited entry makes `check_cap` raise `JSONDecodeError`/`KeyError`, so `call_model` raises instead of returning a `CallResult`, and nothing is logged, for every call until someone repairs the file by hand. Reproduced locally with a truncated second line. Spend stays safe (it fails closed), so this is low severity, but it breaks the "every outcome returns a result and is logged" contract with an unhelpful error.
**Suggested fix:** In `check_cap`, treat an unreadable log as a cap refusal with a clear reason (for example "Call log is unreadable at line N; live calls are disabled") so the wrapper still returns `blocked_by_cap` and logs. Add a test with a truncated line. No current requirement is lost.
**Resolution:** Fixed 2026-12-07, test-first. `_entries_on` raises `UnreadableLog` naming the first line that is not a JSON object with a string `ts`; `check_cap` turns it into a cap refusal ("Call log … is unreadable at line N; live calls are disabled until it is repaired."), so `call_model` returns `blocked_by_cap` and logs. `append` starts a new line when the file ends mid-line, so that log entry stays readable. Tests: `test_truncated_line_blocks_with_clear_reason`, `test_entry_without_usable_timestamp_blocks` (4 cases), `test_append_after_truncated_line_starts_a_new_line`, `test_unreadable_log_is_blocked_and_logged`; full suite 225 passed, 15 skipped. Awaiting `/audit` to close. Re-reviewed 2026-12-07 against the backend implementation and existing regression coverage. Database integration tests skipped locally.

### draft-safety-guards/F-05 [P3] closed - A conservative-care entry with a missing date gets a bare null duration

**File:** backend/decision_context.py:84
**Found:** 2026-12-05 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `_care_durations` sets `duration_days: None` for an entry whose `start_date` or `end_date` is absent, but unlike the other derived values it does not say which input is missing. The spec (Step 1) and the coding standard "Never guess a missing date or fact: return what is missing" ask for a null with the missing input named. The prompt tells the model a null means the dates are not documented, so the decision is still safe; the gap is that code, and later the rendered facts, cannot tell the reviewer which date is missing. Not reachable with DEV-A or DEV-B (DEV-A has both dates on every entry, DEV-B has no entries), so it only matters for future cases.
**Suggested fix:** When an entry lacks a date, add `"missing": ["start_date"]` / `["end_date"]` (or both) to that entry, and add one test that drops an entry's `end_date`. No current requirement is lost.
**Resolution:** Fixed 2026-12-07, test-first. `_care_durations` now adds `"missing"` (`["start_date"]`, `["end_date"]` or both) to an entry whose dates are absent; complete entries keep their exact previous shape, so DEV-A and DEV-B model input is unchanged. Test: `test_care_entry_missing_a_date_names_it` (3 cases, also asserting the other entry still reads 42 days with no extra key); full suite 228 passed, 15 skipped. Awaiting `/audit` to close. Re-reviewed 2026-12-07 against the backend implementation and existing regression coverage. Database integration tests skipped locally.

### draft-safety-guards/F-10 [P2] closed - The model cannot see whether the claim's diagnosis is covered

**File:** backend/decision_context.py:116
**Found:** 2026-12-05 by external review of features 1-5 (reproduced locally)
**Why it matters:** `_policy_view` sends only the intro sentence of `A58993.ICD.G1`; its `covered_icd10` list never reaches the model, so it cannot check the claim's ICD-10 codes against the article.
**Suggested fix:** Compute in code, for each code in `claim.icd10`, whether the active article lists it, and add the result to `derived_by_code`. Add a test for a covered and an uncovered code.
**Resolution:** Fixed 2026-12-07, test-first. New `icd10_coverage(fields, policy)` in `backend/decision_context.py` checks each `claim.icd10` code against every `covered_icd10` list in the policy in effect and is sent as `derived_by_code.icd10_coverage` (`{"value": [{"code", "covered"}], "computed_from": [...]}`, or null with `missing` naming `claim.icd10` and/or `policy.covered_icd10`). `backend/prompts/decision.md` now explains the value and tells the model not to judge coverage itself. Tests: `test_dev_a_diagnosis_is_on_the_covered_list`, `test_uncovered_diagnosis_is_flagged_by_code` (M54.50 on a copy of DEV-A; no held-out case was loaded or run), `test_coverage_names_what_is_missing`, `test_prompt_explains_the_coverage_check`; full suite 232 passed, 15 skipped. This changes the dev-pair model input and the prompt hash, so the Feature 4 live runs and the Feature 6 repeatability round predate it; rerun the repeatability check (paid, needs approval) before the held-out eval. Awaiting `/audit` to close. Re-reviewed 2026-12-07 against the backend implementation and existing regression coverage. Database integration tests skipped locally.

### draft-safety-guards/F-12 [P3] closed - "a day-to-day" is read as a one-day duration

**File:** backend/prose_check.py:28
**Found:** 2026-12-05 by /audit (scope: current; lens: all)
**Why it matters:** The new `a`/`an` quantity matches "a day" inside "a day-to-day basis" (the hyphen ends the unit at a word boundary), so ordinary prose is blocked with a `duration` mismatch. It fails closed, so no unsupported value gets through; the cost is a needless block that a reviewer must edit around.
**Suggested fix:** Do not treat an article-led match as a duration when the unit is followed by `-to-` (or more generally by a hyphen), and add a test for "day-to-day". No current requirement is lost.
**Resolution:** Fixed on `fix/appeal-citation-and-duration-check`: an `a`/`an` match followed by `-to-` is not a duration; "a month-long course" and "a week-long trial" are still blocked. Test in `tests/test_prose_check.py`. Re-reviewed 2026-12-07 against the backend implementation and existing regression coverage. Database integration tests skipped locally.

### draft-safety-guards/F-13 [P3] closed - An appeal can cite the "no appeal rights" code rule

**File:** backend/decision.py:74
**Found:** 2026-12-05 by /audit (scope: current; lens: all)
**Why it matters:** F-06 now requires an appeal to cite a criterion, but any allowed criterion satisfies it, including `CODE.RARC.MA130`, whose meaning is "no appeal rights; correct it and submit it again". A case carrying MA130 could get an appeal draft that cites the rule saying it cannot be appealed. Reachable only when the remittance has MA130 and the model picks appeal, so not seen on the dev pair.
**Suggested fix:** Reject `appeal` when the cited criterion is a code rule (its id starts with `CODE.`), with a test; or require an appeal to cite an LCD or article chunk. No current requirement is lost.
**Resolution:** Fixed on `fix/appeal-citation-and-duration-check`: `appeal_problem` in `backend/decision.py`, used by `parse_decision` and `build_review`, rejects an appeal whose criterion id starts with `CODE.`; `correct` citing MA130 still gives a correction note. Tests in `tests/test_decision.py` and `tests/test_review.py`. Re-reviewed 2026-12-07 against the backend implementation and existing regression coverage. Database integration tests skipped locally.

### draft-safety-guards/F-18 [P3] closed - A saved run with a wrong-typed value can stop the whole run import

**File:** backend/db.py:166
**Found:** 2026-12-05 by /audit (scope: current; lenses: quality, security, performance, tests; independent review)
**Why it matters:** `import_runs` skips a run only on `psycopg.DataError`. Reproduced in a throwaway test schema: a run whose `ts` is a JSON number raises `DatatypeMismatch`, and one whose `effort` is an object raises `ProgrammingError` (cannot adapt `dict`). Both escape the loop, so every later file in sorted order is not imported, and `scripts/load_db.py` prints only `database error (<class>)` and exits 1 without naming the file. Files before it stay committed and a rerun is idempotent, so nothing is corrupted. Runs come from `save_run`, whose types are controlled, so this needs a hand-edited or foreign file; the spec only requires skipping invalid JSON and missing keys.
**Suggested fix:** In `import_runs`, catch `psycopg.DataError` and `psycopg.ProgrammingError` (or check that the required keys are strings and `cost_usd` is a number or null before inserting) and skip the file with its name. Add a test with a numeric `ts`. No current requirement is lost.
**Resolution:** Fixed 2026-12-07, test-first. `import_runs` in `backend/db.py` now also skips a file on `psycopg.errors.DatatypeMismatch` (a number for `ts`) and on a client-side `psycopg.ProgrammingError` with no SQLSTATE (a value psycopg cannot send, such as an object for `effort`), naming the file with the existing reason. A `ProgrammingError` that carries a SQLSTATE, such as a missing `saved_runs` table, is not about one file and still raises. Tests: `test_a_wrong_typed_run_is_skipped_and_later_runs_still_import` (both cases failed first; now the bad file is skipped and the later valid file is stored) and `test_import_without_the_schema_raises_instead_of_skipping`. Full suite 235 passed, 18 skipped; with `CDH_TEST_DATABASE_URL`, 253 passed. Awaiting `/audit` to close. Re-reviewed 2026-12-07 against the backend implementation and existing regression coverage. Database integration tests skipped locally.

### draft-safety-guards/F-19 [P3] closed - The run list fetches every stored run document only to drop it

**File:** backend/api.py:88
**Found:** 2026-12-06 by /audit (scope: current; lenses: quality, security, performance, tests; independent review)
**Why it matters:** `GET /runs` builds its summaries from `db.list_runs` (backend/db.py:177), which selects `_RUN_COLUMNS` including the full `doc` jsonb for every row, with no limit. The endpoint then keeps only the ten summary columns. Each run doc carries the model prose and call metadata, so the list's database transfer grows with the full size of every saved run, not with the summary it returns. Harmless at today's handful of runs; it is the list the public replay (feature 10) will hit on every load. Unverified at scale: no profiling evidence.
**Suggested fix:** Give `db.list_runs` the summary columns only (or a `columns` argument used by the API), keeping `get_run` on the full column set. No current requirement is lost.
**Resolution:** Fixed 2026-12-07, test-first. `backend/db.py` now has `_RUN_LIST_COLUMNS` (every run column except `doc`); `list_runs` selects it, and `get_run` keeps the full set (`_RUN_COLUMNS` = list columns plus `doc`). `GET /runs` already returned only summary keys, so its response is unchanged. Test: `test_run_list_leaves_out_the_full_document` failed first and now passes; `test_both_run_formats_import_once` now reads the stored document through `get_run` instead of the list. Full suite 235 passed, 19 skipped; with `CDH_TEST_DATABASE_URL`, 254 passed. Awaiting `/audit` to close. Re-reviewed 2026-12-07 against the backend implementation and existing regression coverage. Database integration tests skipped locally.

### draft-safety-guards/F-27 [P3] closed - Inherited object keys are treated as case fields

**File:** frontend/app/runs/[runId]/page.tsx:31
**Found:** 2026-12-07 by /audit (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `findField` tests `id in section`, which is true for inherited keys such as `constructor` or `__proto__`. A stored review (read from an imported file) citing such a field id would show the Object constructor as a field: "Not documented in the record" with no label, instead of "Field not in this case record". No crash and no data exposure; it needs a hand-edited run file.
**Suggested fix:** Use `Object.hasOwn(section, id)`. No current requirement is lost.
**Resolution:** Fixed 2026-12-07, test-first. `findField` moved from the run page to `frontend/lib/review.ts` (so it can run outside React) and now uses `Object.hasOwn(section, id)`. A Node check of the real module failed first for `constructor`, `__proto__`, `toString` and `hasOwnProperty`, and passes after the fix; own fields and absent ids behave as before. Run 2 still shows `rec.conservative_care` and `L39240.CI.1.c` in the browser. Awaiting `/audit` to close. Closed 2026-12-07 by /audit (scope: current = landed Feature 8, 19d1ae6..2f0ff9a; all lenses): `findField` in `frontend/lib/review.ts` checks `Object.hasOwn(section, id)`, and the run page's field and date-of-service lookups both go through it. Running the module with Node, `findField(record, "constructor")` returns undefined. No new defect.

### draft-safety-guards/F-28 [P3] closed - The date-of-service policy filter for rebuilds has no direct test

**File:** backend/api.py:82
**Found:** 2026-12-07 by /audit (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `_policy_for` decides which policy a rebuilt review may cite (the F-21 repair). Its undocumented, non-string and invalid-date branches return no policy, so a policy citation becomes "Review unavailable", but no test exercises it: the unit tests pass the policy in, and the database tests only reach the documented DEV-A/DEV-B dates.
**Suggested fix:** Add unit tests that call `_policy_for` with a fake connection (or assert `get_run` on a case copy with an undocumented date) and expect `[]` without a query. No current requirement is lost.
**Resolution:** Fixed 2026-12-07. New tests in `tests/test_api.py`: `test_policy_for_a_rebuild_needs_a_documented_valid_date` (no case, no claim field, undocumented, null, a number, an invalid date, an empty string: each returns `[]` with no `policy_in_effect` call) and `test_policy_for_a_rebuild_queries_the_documented_date`. They passed on first run because this was a coverage gap, not a bug; removing the `documented` check made one fail, then the code was restored. Awaiting `/audit` to close. Closed 2026-12-07 by /audit (scope: current = landed Feature 8; all lenses): `test_policy_for_a_rebuild_needs_a_documented_valid_date` covers 7 unusable dates and asserts no `policy_in_effect` call; `test_policy_for_a_rebuild_queries_the_documented_date` asserts the parsed date is queried. `tests/test_api.py`: 31 passed with the test database. No new defect.

### draft-safety-guards/F-29 [P3] closed - The scaffold README was left in the frontend

**File:** frontend/README.md:1
**Found:** 2026-12-07 by /audit (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** Step 2 says to strip the starter page and assets. `frontend/README.md` is the generic create-next-app README (Vercel deploy links, `npm run dev` from inside the folder), which contradicts the project's documented commands in `AGENTS.md`. The builder's delete was blocked by a tool hold.
**Suggested fix:** Delete `frontend/README.md`; `AGENTS.md` already documents the frontend commands. No current requirement is lost.
**Resolution:** Fixed 2026-12-07. Deleted `frontend/README.md` (the create-next-app README); `AGENTS.md` documents the frontend commands. Lint and build pass. Awaiting `/audit` to close. Closed 2026-12-07 by /audit (scope: current = landed Feature 8; all lenses): `frontend/README.md` is absent from the working tree and from `HEAD` (`git ls-tree` returns nothing); `AGENTS.md` documents the frontend commands. No new defect.

### draft-safety-guards/F-30 [P3] closed - A saved run with a non-string criterion id gives an untyped 500

**File:** backend/api.py:78
**Found:** 2026-12-07 by /audit (scope: current = landed Feature 8, 19d1ae6..2f0ff9a; lenses: quality, security, performance, tests)
**Why it matters:** `run_review` catches `KeyError`, `ValueError` and `TypeError` from `build_review`, but a saved run whose `criterion_id` is a number or a list reaches `criterion_id.startswith("CODE.")` in `backend/decision.py:69` and raises `AttributeError`. Reproduced in a throwaway schema on the test database: `import_runs` accepted both runs (the `text` column takes the value by assignment cast), and `GET /runs/{id}` returned a plain-text "Internal Server Error" for each, outside the `{"detail": ...}` error contract. The review screen then shows "The API is not reachable" instead of "Review unavailable" with the saved decision. No crash of the server and no data exposure; it needs a hand-edited run file.
**Suggested fix:** In `run_review`, return `(None, None)` when `action`, `criterion_id` or `prose` is neither a string nor null (or add `AttributeError` to the caught exceptions), and add a parametrized unit test with an int and a list `criterion_id`. No current requirement is lost.
**Resolution:** Fixed 2026-12-07, test-first. `run_review` in `backend/api.py` now returns `(None, None)` when `action`, `criterion_id` or `prose` is neither a string nor null (`TEXT_DECISION_KEYS`), before `build_review` runs. Tests: four new cases in `test_no_review_when_it_cannot_be_built` (appeal with criterion_id 5, appeal with a list criterion_id, a list action, a dict prose); the two criterion cases failed first with `AttributeError` and the list action was rebuilt as a blocked review, and all now pass. Rechecked end to end in a throwaway schema on the test database: both imported runs return 200 with `review: null`. `tests/test_api.py` 35 passed; full suite 278 passed with the test database. Awaiting `/audit` to close. Closed 2026-12-07 by /audit (scope: current = landed fix 2f0ff9a..7c20035; all lenses): `run_review` (backend/api.py:76-78) rejects any `action`, `criterion_id` or `prose` that is not a string or null before `build_review` runs, so the `.startswith` in `backend/decision.py:69` only sees strings. Probed 10 more malformed runs (bool action, float and dict criterion, nested field_ids, list case_id and reason, dict outcome): none raises; each rebuilds or gives no review. `tests/test_api.py` 27 passed, 8 skipped without a database. No new defect.

### draft-safety-guards/F-31 [P1] closed - A no-appeal remittance can produce an appeal draft

**File:** backend/decision.py:87
**Found:** 2026-12-07 by /audit (scope: backend)
**Why it matters:** On a DEV-A copy carrying documented MA130, parse_decision accepted an appeal citing the active LCD and build_review produced appeal_draft. The guard only checks the selected criterion.
**Suggested fix:** Check the documented remittance rule at decision validation and review construction. Test an appeal citing an otherwise valid LCD.
**Resolution:** Fixed 2026-12-07, test-first, on `fix/draft-safety-guards`. `decision_context.no_appeal_codes` lists the RARCs in `remit.rarc` that are in `NO_APPEAL_RARCS` (MA130), whatever the `documented` flag says; `build_context` returns them as `no_appeal_codes` (not in `model_input`, so DEV-A/DEV-B model input is unchanged). `appeal_problem` refuses any appeal when that list is non-empty, before the criterion rules; `parse_decision` passes the context's list and `build_review` reads it from the case, so live calls give no_decision and saved or rebuilt runs come back blocked. `correct` and `gather` are unaffected. Tests: `test_no_appeal_codes_come_from_the_remittance`, `test_appeal_on_a_valid_lcd_criterion_is_rejected_when_the_remit_has_no_appeal_rights`, `test_decide_gives_no_draft_for_an_appeal_without_appeal_rights` (tests/test_decision.py), `test_appeal_on_a_valid_lcd_criterion_is_blocked_when_the_remit_has_no_appeal_rights`, `test_correct_and_gather_still_draft_when_the_remit_has_no_appeal_rights` (tests/test_review.py); the first four failed before the change. Full suite 301 passed with the test database. Awaiting `/audit` to close. Closed 2026-12-07 by /audit (scope: current = fix/draft-safety-guards working tree over 81c3cc7; all lenses; same session as the builder, not an independent review): `appeal_problem` (backend/decision.py:63-71) refuses any appeal when the remittance lists MA130, before the criterion rules; both callers pass the list (decision.py:92 from `build_context`, review.py:104 from the case), and `run_review` rebuilds go through `build_review`. `correct`/`gather` and cases without MA130 are unchanged, and `model_input` is unchanged. Probed: a `documented: false` MA130 still blocks. 301 passed with the test database. No new defect.

### draft-safety-guards/F-32 [P1] closed - Unsupported written quantities pass approval and export

**File:** backend/prose_check.py:36
**Found:** 2026-12-07 by /audit (scope: backend)
**Why it matters:** Approving DEV-A prose that says the patient attended one hundred appointments succeeded and export returned exported. The word-number extractor skipped the entire quantity.
**Suggested fix:** Recognize magnitude words and compound quantities as a unit, or flag unsupported quantity expressions for review. Cover draft, approve and export.
**Resolution:** Fixed 2026-12-07, test-first, on `fix/draft-safety-guards`. `prose_check` reads a written quantity whole through one `_QUANTITY` pattern: number words with `hundred`/`thousand`/`million`, tens joined to a digit word, `and` only after a magnitude, `a`/`an` or digits only before a magnitude. `_quantity` folds the run into one value, and both the duration and the standalone number passes use it, the latter before bare digits. A lone `one` is still ignored. `one hundred` and `a hundred` are 100, `thirty-five` 35, `two thousand` 2000, `5 thousand` 5000, `thirty-five days` 35 days; `six and seven` and `two three-week courses` stay separate. Tests: `test_a_run_of_number_words_is_one_quantity` (9 cases), `test_a_run_of_number_words_is_one_duration_quantity` (4), `test_number_words_outside_a_quantity_stay_separate` (2), `test_unsupported_written_quantity_is_blocked`, `test_written_quantity_matches_a_stored_number` (tests/test_prose_check.py), `test_unsupported_written_quantity_is_blocked_at_draft_approval_and_export` (tests/test_review.py). Full suite 301 passed with the test database. Awaiting `/audit` to close. Closed 2026-12-07 by /audit (same pass as F-31): `_QUANTITY` (backend/prose_check.py:29-34) reads one hundred, a hundred, thirty-five, two thousand and 5 thousand whole, in both the duration and number passes; a lone `one` is still skipped. Probed odd inputs ('1.5 thousand' -> 5000 and 1, '6 hundred and 5' -> 600 and 5, 'five hundred three weeks' -> 3521 days): each gives tokens that cannot match a stored value, so they block (fail closed) and never let an unsupported value pass. The F-05 summary exercise still holds (every summary value is in its verbatim text). 301 passed. No new defect.

## Try it now

Run or do:

```
.venv/Scripts/python -c "from backend.prose_check import extract; print(extract('one hundred appointments, thirty-five days'))"
```

Expected:

```
[(('duration', ('days', 35)), 'thirty-five days'), (('number', Decimal('100')), 'one hundred')]
```

This proves: a written quantity is read as one value, both as a plain number and
inside a duration. Before the fix, "one hundred" gave nothing and
"thirty-five days" read as 5 days plus 30.
