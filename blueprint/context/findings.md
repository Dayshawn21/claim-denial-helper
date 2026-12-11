# Findings

> **Generated file.** The findings ledger: review findings raised by `/audit`
> against the work in progress, each with a durable ID, severity (P0-P3), and
> status. `/implement` marks repaired findings `fixed`, a later `/audit` pass
> moves them to `closed`, and `/complete` refuses to land while any P0 or P1
> finding is `open` or `fixed`, then archives resolved findings with the work
> and resets this file.

### F-46 [P3] open - The backend eval module imports from the scripts folder

**File:** backend/heldout_eval.py:21
**Found:** 2026-12-09 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `backend.heldout_eval` imports `RUNS_DIR` and `save_run` from `scripts.decide`, the only module in `backend/` that depends on `scripts/`. Importing it runs `scripts/decide.py`'s module-level `sys.path` setup and pulls a CLI entry point into the package, so `backend` now works only when the project root is on `sys.path` (true for every documented command today, which is why this is P3). `scripts/repeat.py` doing the same is fine: scripts may depend on scripts and backend, not the reverse.
**Suggested fix:** Move `RUNS_DIR` and `save_run` into a small backend module (for example `backend/runs.py`) and import them from there in `scripts/decide.py`, `scripts/repeat.py` and `backend/heldout_eval.py`. No current requirement is lost.
**Resolution:** Re-examined 2026-12-09 by independent review (fresh subagent, claude-opus-5-5) of f6d150f..0a261ac: still present at backend/heldout_eval.py:21; remains open at P3 (non-blocking).

### F-49 [P3] fixed - Opening a case shows the runs list's loading message

**File:** frontend/app/runs/loading.tsx:2
**Found:** 2026-12-08 by /audit (scope: current; lens: quality)
**Why it matters:** The new `app/runs/loading.tsx` wraps the whole `/runs` segment, so a click from the case picker to `/runs/{id}` first shows "Loading saved runs..." (seen during /check) before the run page's own "Loading the review..." boundary. The copy names the wrong page for a moment.
**Suggested fix:** Delete `app/runs/loading.tsx` (the root `app/loading.tsx` already covers `/runs`), or give it copy that fits both pages. No current requirement is lost.
**Resolution:** Fixed 2026-12-08: `frontend/app/runs/loading.tsx` deleted; the root `app/loading.tsx` covers `/runs` and `/runs/[runId]` keeps its own "Loading the review...". Frontend tests, lint and both builds (API and `CDH_REPLAY=1`) pass. Awaiting `/audit` to close.

### F-50 [P3] fixed - The runs list's empty and error copy points at the API in the replay build

**File:** frontend/app/runs/page.tsx:22
**Found:** 2026-12-08 by /audit (scope: current; lens: quality)
**Why it matters:** With `CDH_REPLAY=1`, a replay file of another format makes `listRuns` return `not_found`, and the page says "The API is not reachable."; an empty file says "Load them with scripts/load_db.py". Neither is true of a build that has no API. The picker handles the same case with "No cases loaded." Not reachable with the committed file, hence P3.
**Suggested fix:** Treat `not_found` like an empty list (as the picker does) and use copy that fits both modes, such as "No saved runs." No current requirement is lost.
**Resolution:** Fixed 2026-12-08: `app/runs/page.tsx` reads `runs` as the list or `[]`, shows "The API is not reachable." only for `unavailable`, and shows "No saved runs." for an empty list or `not_found`. Frontend tests, lint and both builds pass. Awaiting `/audit` to close.

### F-51 [P2] fixed - The export could read a half-finished load

**File:** scripts/export_replay.py:76
**Found:** 2026-12-08 by PR review of #17 (pasted by the user)
**Why it matters:** The export made each API read on an autocommit connection, so every query saw the database as of that moment. A `load_db.py` run during an export could leave a run in `runs` with no entry in `run`, or policy from a different load than the cases.
**Suggested fix:** Run the whole export in one read-only REPEATABLE READ transaction.
**Resolution:** Fixed 2026-12-08, test-first: `main` sets the connection to REPEATABLE READ and read-only and runs `collect` inside one `conn.transaction()`. `test_export_reads_one_snapshot` imports two runs from a second connection right after the export's first read; the file still has no runs. It failed before the fix. Awaiting `/audit` to close.

### F-52 [P2] fixed - Two exports at once shared one temp file

**File:** scripts/export_replay.py:56
**Found:** 2026-12-08 by PR review of #17 (pasted by the user)
**Why it matters:** `write` always used `replay.json.tmp`, so two exports at the same time could interleave in it, and a failed write left the temp file behind.
**Suggested fix:** Give each write its own temp file in the same folder, and remove it on failure.
**Resolution:** Fixed 2026-12-08, test-first: `write` uses `tempfile.mkstemp` beside the target and unlinks it if anything fails before the replace. `test_each_write_uses_its_own_temp_file` (an existing `replay.json.tmp` is left alone) and `test_a_failed_write_leaves_no_temp_file` both failed before the fix. Awaiting `/audit` to close.

### F-53 [P3] fixed - The export test did not check every policy date was exported

**File:** tests/test_export_replay_script.py:103
**Found:** 2026-12-08 by PR review of #17 (pasted by the user)
**Why it matters:** The test only asserted that `policy` was non-empty, so an export that dropped a date of service would still pass, and the run page for that case would show the criterion as not in policy.
**Suggested fix:** Compare the exported dates with every documented `claim.date_of_service` in the seed cases.
**Resolution:** Fixed 2026-12-08: the test now asserts `set(data["policy"])` equals the documented dates read straight from `data/cases/*/*.json`. Awaiting `/audit` to close.

### F-57 [P3] open - With the flag off, a malformed POST /intake body answers 422, not the unknown-route 404

**File:** backend/api.py:194
**Found:** 2026-12-09 by /audit (scope: current; lens: quality, tests; independent review)
**Why it matters:** The spec says any `CDH_LOCAL_INTAKE` value but `"1"` answers 404 `{"detail": "Not Found"}`, the same as an unknown route, and the `_intake_enabled` docstring says it "runs before the body is read". In the installed FastAPI, `get_request_handler` reads and JSON-decodes the body (raising a 422 `json_invalid`) before `solve_dependencies` runs the gate (`.venv/Lib/site-packages/fastapi/routing.py` around lines 472-530). So with the flag off, a POST with `content-type: application/json` and an unparsable body gets 422, and `/openapi.json` and `/docs` list `/intake` regardless of the flag. No model call, file write or data exposure follows, and the API is a local dev server, hence P3. `test_intake_is_an_unknown_route_unless_the_flag_is_1` only sends well-formed JSON bodies, so it does not catch this.
**Suggested fix:** Read the raw request in the handler instead of a pydantic body param (take `request: Request`, check the gate first, then `await request.json()` inside a try), or register the route with `include_in_schema=False` and correct the docstring; add a flag-off test with a malformed body. Alternatively, record that only the documented case (a well-formed body) is guaranteed 404. No current requirement is lost.
**Resolution:**

### F-58 [P3] fixed - No test covers a stored documentation question refreshed after its facts are

**File:** backend/api.py:144
**Found:** 2026-12-10 by /audit (scope: current; lens: tests)
**Why it matters:** The fix changed the question recheck in `_current_code_text` from `{**review, ...}` to `{**out, ...}`, so a stored documentation question is now rechecked against the refreshed facts rather than the saved ones. The new tests cover only correction-note reviews, and the existing documentation-question tests use cases with no empty cited field, so nothing pins the combined path (an empty cited field on a stored documentation question). No saved run reaches it today (the only cited empty field is HO-12's, a correction note), hence P3.
**Suggested fix:** Add one test in `tests/test_api.py`: a stored draft documentation question on a synthetic DEV case whose cited field is empty, asserting the fact reads "none listed", the question is recomputed, and the check passes. No current requirement is lost.
**Resolution:** Fixed 2026-12-10: `test_stored_question_on_an_empty_field_refreshes_its_fact_and_question` in `tests/test_api.py` stores a draft documentation question citing an empty `claim.icd10` on a synthetic DEV-A, and asserts the fact reads "none listed", the question equals a fresh `documentation_question`, the check passes, and nothing is written back. Limit: a blank fact holds no numbers, so the test cannot tell `{**out}` from `{**review}` in the question recheck; it pins the combined outcome. Full verify passes (504 passed, 1 skipped; frontend 30; lint; replay build). Awaiting `/audit` to close.
