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

### F-47 [P2] closed - The prompt fingerprint changes with the checkout's line endings

**File:** backend/heldout_eval.py:108
**Found:** 2026-12-09 by PR review of #15 (pasted by the user)
**Why it matters:** The eval, `scripts/decide.py` and `scripts/repeat.py` hashed the raw bytes of `backend/prompts/decision.md`. A Windows checkout has CRLF there, so the report records `a3077da6…`, while the text sent to the model (read in text mode) and the committed Git content hash to `c4acfc05…`. An LF checkout would compute a different fingerprint for the same prompt and reject a valid repeatability record.
**Suggested fix:** One shared hash of the prompt text sent, used by saved runs, repeatability and the eval; document the existing report's fingerprint as a raw-file hash.
**Resolution:** Fixed 2026-12-09, test-first. `backend.decision.prompt_text()` reads the prompt in text mode and `decision_request` sends it; `backend.decision.prompt_sha256()` hashes that text, and `scripts/decide.py`, `scripts/repeat.py` and `backend/heldout_eval.py` all use it. Tests: `test_the_prompt_fingerprint_ignores_the_checkout_line_endings` (LF and CRLF files hash alike), `test_the_prompt_fingerprint_is_of_the_system_prompt_sent`, `test_the_eval_uses_the_shared_prompt_fingerprint`, and saved-run and repeatability-summary assertions in `test_decide_script.py` and `test_repeat_script.py`. `eval/README.md` explains that the committed report's `a3077da6…` is the raw-file hash of the same prompt. No paid call. Awaiting `/audit` to close. Closed 2026-12-09 by /audit (scope: files changed by ad1da1d; all lenses) on master f0ba13b: no raw-byte prompt hash remains in `backend/` or `scripts/` (`PROMPT_PATH.read_bytes` gone); `decision_request` sends `prompt_text()` and `prompt_sha256()` (decision.py:121-129) hashes that same text, giving `c4acfc05…`, the committed Git content's hash; decide.py:30, repeat.py:81 and heldout_eval.py preflight/_meta all call it. The four touched test files pass (77). No new defect.

### F-48 [P3] closed - The exact-case-set check ignores extra files not named HO-*

**File:** backend/heldout_eval.py:124
**Found:** 2026-12-09 by PR review of #15 (pasted by the user)
**Why it matters:** `case_set_problem` scanned only `HO-*.json`, so an `EXTRA-01.json` beside the 13 expected cases passed the check.
**Suggested fix:** Scan `*.json` and compare every stem with the expected ids.
**Resolution:** Fixed 2026-12-09, test-first: the scan is `*.json`. The parametrized `test_the_case_set_must_be_exactly_ho_01_to_ho_13` gained an `EXTRA-01` case (refused, "unexpected EXTRA-01", no call, no marker); it failed before the fix. Awaiting `/audit` to close. Closed 2026-12-09 by /audit (scope: files changed by ad1da1d; all lenses) on master f0ba13b: `case_set_problem` (heldout_eval.py:119) globs `*.json` and compares exact stems; run directly, a folder with the 13 cases plus `EXTRA-01.json` and a `notes.txt` returns "unexpected EXTRA-01" (non-JSON files are not cases), and the committed folder returns None. No new defect.
