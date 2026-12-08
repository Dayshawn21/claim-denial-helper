# Fix: Cap decision prose length and list duration units once

**Type:** Fix
**Status:** verified
**Branch:** fix/cap-decision-prose-length-and-list-duration-units-once
**Fixes:** F-20, F-38, F-39

## The problem

- **F-20 [P2]:** `_DURATION` in `backend/prose_check.py` backtracks on a long run of
  number words that never reaches a unit (`"one hundred and " * 1000` takes about
  1 s, 4,000 repetitions about 18 s). The prose is model output with no length
  limit in `parse_decision` (`backend/decision.py`), and the check runs again each
  time `/runs/{id}` rebuilds a review.
- **F-38 [P3]:** the unit list `minute|hour|day|week|month|year` is written twice in
  `backend/prose_check.py`: inline in `_DURATION` and in `_UNIT` (used by
  `_VAGUE_DURATION`). A unit added to one and not the other would let that unit's
  inexact or exact form escape the check.

## The fix

- `parse_decision` refuses prose longer than `MAX_PROSE_CHARS = 1500` characters
  (measured after stripping) with a reason such as "the prose was longer than 1500
  characters". That is a parse failure, so `decide` returns a no-decision with that
  reason, as it does for any other invalid output. The prompt asks for two to four
  sentences; the stored live prose is 734 (DEV-A) and 502 (DEV-B) characters.
- `prose_check.py` names the unit words once (`_UNIT_WORD = "minute|hour|day|week|month|year"`).
  `_UNIT` is built from it for `_VAGUE_DURATION`, and `_DURATION` uses it in its own
  capture group, so `m[3]` is still the unit.
- Not changed: the regexes' matching behavior, the JSON schema sent to the model,
  `check`, `review.py`. The audit then found that a review rebuilt from an imported
  run file skips `parse_decision` (F-39), so `run_review` in `backend/api.py`
  applies the same cap there.

## Build steps

- [x] Add the prose cap to `parse_decision` and build `_DURATION` from the shared unit
   list, with tests.
   **Done when:** a prose of 1,501 characters is rejected by `parse_decision` with
   the length reason and one of exactly 1,500 is accepted; the stored DEV-A and
   DEV-B prose still parses; every existing `test_prose_check.py` extraction test
   passes unchanged; Verify passes.
- [x] F-39 (found by `/audit current`): `run_review` in `backend/api.py` refuses to
   rebuild a review from an imported run whose prose is longer than
   `MAX_PROSE_CHARS`, returning `(None, None)` as it does for a wrong type.
   **Done when:** `tests/test_api.py` shows a 1,501-character prose and the F-20
   input both give `(None, None)`; the existing rebuild tests pass; Verify passes.

## Verify

- `.venv/Scripts/python -m pytest` (new tests in `tests/test_decision.py`; existing
  prose-check tests show extraction is unchanged)
- `npm --prefix frontend run lint` then `npm --prefix frontend run build`
- Findings F-20 and F-38 marked `fixed` in `blueprint/context/findings.md`.

## Verification record

- `pytest`: 348 passed, 20 skipped (database tests; no `CDH_TEST_DATABASE_URL`).
- `npm --prefix frontend run lint`: clean. `npm --prefix frontend run build`: succeeded.
- Independent review: not selected (`when-sensitive`; no sensitive surface).
- Try guide: skipped; the only direct observation is a paid model call.
- Audit (`/audit current`): F-20 and F-38 closed; F-39 [P3] opened and repaired here.
- Walkthroughs: none in this worktree. In the main checkout these cover changed files
  and go stale once this lands: feature-04, feature-05, feature-07, feature-08,
  fix-draft-safety-guards,
  fix-a-legacy-appeal-can-be-rebuilt-without-cited-record-fields,
  fix-the-prompt-says-a-null-duration-means-undocumented-inputs,
  fix-a-date-without-a-year-passes-the-prose-check (its scene calling F-20 open
  "elsewhere" needs updating). Refresh them after `/complete` lands the fix.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":3794,"specSha256":"78e399dcb10a0eb231e29e627ed13b7abf61a8cf57154835d13c84998c1067d8","branch":"refs/heads/fix/cap-decision-prose-length-and-list-duration-units-once","head":"26264491077c8e78066cbefe1335e69c7497b6ab","baseRef":"refs/heads/master","baseCommit":"26264491077c8e78066cbefe1335e69c7497b6ab","sourceTree":"6a4b73967c7ca962b6759b2f447e4a3b5498336e","landing":"pull-request","absentOptional":[]} -->

## Findings

### cap-decision-prose-length-and-list-duration-units-once/F-20 [P2] closed - A long run of number words makes the prose check slow

**File:** backend/prose_check.py:43
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `_DURATION` backtracks on a long run of number words that never reaches a unit: `extract("one hundred and "*1000)` takes about 1 s here, and the reviewer measured 4.4 s at 2,000 and 17.7 s at 4,000 repetitions. The prose is model output (up to 16,000 tokens, no length limit in `parse_decision`), and `/runs/{id}` re-runs the check when it rebuilds a review.
**Suggested fix:** Cap the prose length in `parse_decision` (the prompt asks for two to four sentences; about 1,500 characters is ample) and treat longer prose as a parse failure; optionally bound input length in `check`.
**Resolution:** `parse_decision` refuses prose longer than `MAX_PROSE_CHARS` (1,500) characters after stripping, so `decide` returns no decision and the prose check never sees it. Tests: `tests/test_decision.py` (1,501 characters and the F-20 input are refused; 1,500 parses; stored DEV-A and DEV-B prose still parses). Closed by /audit current 2026-12-08: model prose over the cap never reaches the check; the cap test and the F-20 input pass. The imported-run path is tracked as F-39.

### cap-decision-prose-length-and-list-duration-units-once/F-38 [P3] closed - The duration unit list is written twice in the prose check

**File:** backend/prose_check.py:48
**Found:** 2026-12-08 by /audit (scope: current; all lenses)
**Why it matters:** `_DURATION` spells out `minute|hour|day|week|month|year` inline, and the new `_UNIT` repeats it for `_VAGUE_DURATION`. Adding a unit to one and not the other would let that unit's inexact form escape (or the reverse).
**Suggested fix:** Build `_DURATION` from `_UNIT` (keeping its capture group for the unit) so the list lives once. No current requirement is lost.
**Resolution:** `_UNIT_WORD` holds the unit list once; `_DURATION` (keeping its unit capture group) and `_UNIT` are built from it. Existing `tests/test_prose_check.py` extraction tests pass unchanged. Closed by /audit current 2026-12-08: the compiled `_DURATION` and `_VAGUE_DURATION` patterns are identical to `master`.

### cap-decision-prose-length-and-list-duration-units-once/F-39 [P3] closed - A rebuilt review from an imported run file has no prose length cap

**File:** backend/api.py:72
**Found:** 2026-12-08 by /audit (scope: current; all lenses)
**Why it matters:** The F-20 cap sits in `parse_decision`, so model output is covered. `run_review` rebuilds a review from an imported run file that has no stored `review`, and run files are imported as is (`scripts/load_db.py --runs-dir`). A hand-made or edited file with a long run of number words in `prose` would still make `/runs/{id}` slow on every request. Only the operator chooses which files are imported, so this is not reachable by an outside user.
**Suggested fix:** In `run_review`, return `(None, None)` when the prose is longer than `decision.MAX_PROSE_CHARS`, as it already does for a wrong type. No current requirement is lost.
**Resolution:** `run_review` returns `(None, None)` when the prose is longer than `MAX_PROSE_CHARS`, before the review is rebuilt. Tests: `tests/test_api.py` (1,501 characters and the F-20 input give no review). Closed by /audit current 2026-12-08: the cap runs after the type check and before `build_review`, so no imported prose over the cap reaches the prose check; the other `check` callers (`approve`, `export`) are not reachable from the read-only API.

## Try it now

From the project root, with no database and no model calls:

```
.venv/Scripts/python -m pytest tests/test_decision.py tests/test_api.py -q -k "cap or stored_dev_prose or cannot_be_built"
```

Expected:

```
15 passed, 53 deselected
```

This proves: model prose over 1,500 characters, including the F-20 run of number
words, is refused as no decision; prose of exactly 1,500 characters and the saved
DEV-A and DEV-B prose still parse; and `/runs/{id}` gives no rebuilt review for an
imported run whose prose is over the limit (F-39).
