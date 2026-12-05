# Fix: Repeat cap wording and test env

**Type:** Fix
**Status:** verified
**Branch:** `fix/repeat-cap-wording-and-test-env`
**Fixes:** F-14, F-15

## The problem

- **F-14** - the Repeatability check entry in `AGENTS.md:96` says the cap "needs
  room for spend so far plus one worst-case call". That is enough for the next
  single call, not for the whole round. A cap set from this line can stop a paid
  round partway, after paying for some calls, with exit 1 and no usable result.
  The Feature 6 spec stated the real need: spend so far + about $0.40 (10 calls) +
  about $0.32 (the worst-case reservation for the last call).
- **F-15** - `_run` in `tests/test_repeat_script.py:45` calls `scripts.repeat.main`,
  which calls `load_env()` on the project-root `.env`. In the main checkout that
  file holds the API key and the cap, so they leak into `os.environ` for the rest
  of the pytest session. No live call is reachable today, but the "no live API
  calls" guarantee and env-sensitive tests then depend on whether a developer has a
  `.env` and on test order.

## The fix

- **F-14** - reword the AGENTS.md entry to: the cap needs room for spend so far plus
  the round (about $0.40) plus one worst-case call (about $0.32). Docs only.
- **F-15** - in `tests/test_repeat_script.py`, add an autouse fixture that
  monkeypatches `scripts.repeat.load_env` to a no-op, so no repeat-script test reads
  the real `.env`. No change to `scripts/repeat.py`: the CLI must keep loading
  `.env`.

Must not break: the script's behavior, its CLI, or any existing test.

## Build steps

- [x] **Step 1 - Wording and test isolation** - make both changes above. Add one
  test that runs `main` with a fake call and asserts `os.environ` has the same keys
  after the run as before.
  *Done when:* AGENTS.md states the full-round cap requirement; the new test
  passes; the full pytest suite passes, both in this worktree and in the main
  checkout (which has a `.env`).
  *Result:* AGENTS.md now says a full round needs spend so far + about $0.40 + about
  $0.32. `test_a_run_leaves_the_environment_unchanged` added; full suite 199 passed.
  The `.env` check ran in this worktree instead of the main checkout, whose `master`
  does not have this branch's tests: with a temporary `.env` holding only
  `CDH_FIX_PROBE=leaked`, the repeat-script tests passed (8) and an unpatched
  `main()` set `CDH_FIX_PROBE` in `os.environ`, so the new test would catch a leak.
  The temporary `.env` was deleted afterwards.

## Verify

- `.venv/Scripts/python -m pytest -q` passes (no live API calls).
- `grep -n "Repeatability check" AGENTS.md` shows the round-level cap wording.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":2709,"specSha256":"423c476022bc453e28fd18e9ecee8ac9d2b60f0e4a59c755825007be5bb2b114","branch":"refs/heads/fix/repeat-cap-wording-and-test-env","head":"40d702201da9b8646ba50591924830b080318caa","baseRef":"refs/heads/master","baseCommit":"40d702201da9b8646ba50591924830b080318caa","sourceTree":"ff3f67a80b5f5675018e1aae9d0f984a4f4477f2","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run (PowerShell, from the project root; no API call is made):

```powershell
.venv/Scripts/python -m pytest -q tests/test_repeat_script.py
```

Expected: all repeat-script tests pass, including
`test_a_run_leaves_the_environment_unchanged`, whether or not a `.env` exists.
`Select-String "Repeatability check" AGENTS.md` shows the full-round cap wording
(spend so far + about $0.40 + about $0.32).
