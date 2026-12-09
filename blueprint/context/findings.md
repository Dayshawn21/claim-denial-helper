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

### F-54 [P3] fixed - Deeply nested pasted JSON gets a plain-text 500, not the intake error contract

**File:** backend/api.py:218
**Found:** 2026-12-09 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `parse_case` runs outside the handler's `try`, and `json.loads` raises `RecursionError` (not `ValueError`) on deeply nested input. Posting `"[" * 100000` (under the 200,000-character cap) returns Starlette's `500 text/plain "Internal Server Error"` instead of the spec's `500 {"detail": "Intake failed."}` or a 422. No model call is made and no exception text leaks, and the page still shows "Intake failed.", hence P3.
**Suggested fix:** Catch `RecursionError` in `parse_case` and raise `IntakeError` ("is nested too deeply"), or move the `parse_case` call inside the handler's existing `try`. Add a test with deeply nested text. No current requirement is lost.
**Resolution:** Fixed 2026-12-09: `parse_case` turns `RecursionError` into the intake error "is nested too deeply to read", so the endpoint answers 422 with the usual error list. Tests cover `parse_case` and the endpoint with `"[" * 100000`. Awaiting `/audit` to close.

### F-55 [P3] fixed - No test that an undocumented date of service still returns an outcome

**File:** tests/test_intake.py:84
**Found:** 2026-12-09 by /audit (scope: current; lens: tests; independent review)
**Why it matters:** The spec's Data / contracts asks Step 1 to add a test that an undocumented or missing-date case still returns an outcome. `test_an_undocumented_date_of_service_still_parses` stops at `parse_case`; nothing drives `decide_case`, `_file_policy` and `build_review` on such a case. A manual probe through `POST /intake` with a fake call returned 200, `no_decision`, "No draft generated: the date of service is not documented", review `no_draft`, and no model call, so behavior is correct today but unguarded.
**Suggested fix:** Add an endpoint test with an undocumented `claim.date_of_service` asserting 200, `outcome == "no_decision"`, that reason, review outcome `no_draft`, one saved file and zero fake-call invocations.
**Resolution:** Fixed 2026-12-09: `test_an_undocumented_date_of_service_returns_an_outcome_without_a_call` posts such a case and asserts 200, `no_decision` with "No draft generated: the date of service is not documented", review `no_draft`, no criterion, no model call, and one saved file. Awaiting `/audit` to close.

### F-56 [P3] fixed - The free-text exemption matches any app folder whose name starts with "intake"

**File:** frontend/lib/no-free-text.test.mjs:34
**Found:** 2026-12-09 by /audit (scope: current; lens: tests; independent review)
**Why it matters:** `INTAKE` is `join(APP, "intake")` with no trailing separator, so `f.startsWith(INTAKE)` would also exempt a future `app/intake-old/` or `app/intakes/` page, and the "exactly app/intake/" assertion at line 48 would pass for it too. The spec requires the exemption to be exactly `app/intake/`. No such folder exists today.
**Suggested fix:** Compare against `join(APP, "intake") + sep` (from `node:path`), or test `relative(APP, f).split(sep)[0] === "intake"`. No current requirement is lost.
**Resolution:** Fixed 2026-12-09: `INTAKE` now ends with the path separator, and the test asserts that a sibling `app/intake-old/page.tsx` is not exempt. Awaiting `/audit` to close.
