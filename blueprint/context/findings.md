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
