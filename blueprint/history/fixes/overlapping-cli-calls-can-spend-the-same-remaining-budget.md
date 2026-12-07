# Fix: Overlapping CLI calls can spend the same remaining budget

**Type:** Fix
**Status:** verified
**Branch:** fix/overlapping-cli-calls-can-spend-the-same-remaining-budget
**Fixes:** F-36

## The problem

`call_model` (`backend/llm.py:30`) checks the daily spend cap with
`call_log.check_cap` (`backend/call_log.py:79`), sends the request, and appends
the call's cost to the log only when the call finishes. Between the check and the
log write (the whole request, often a minute or more), nothing is recorded. So
two CLI processes sharing one log can both pass the check against the same
remaining budget.

The audit's evidence: with an empty log and a $0.33 cap, two checks both admitted
a 16,000-token call, whose worst-case output costs add up to $0.64. That breaks
the cap's promise that a call runs only if its worst case fits. No paid call was
made.

It's reachable today by running `scripts/decide.py` and `scripts/repeat.py` (or
two `decide.py` runs) at the same time in two terminals.

## The fix

Make the cap check, the request and the log write one critical section across
processes that share a log, with an OS file lock on a sidecar file next to the
log.

- **`backend/call_log.py`:** add a small context manager, `exclusive(path)`. It
  opens `<log>.lock` (created if missing, beside the resolved log path, so
  `CDH_CALL_LOG` moves it too) and tries a **non-blocking** exclusive lock:
  `msvcrt.locking(..., LK_NBLCK, 1)` on Windows, `fcntl.flock(..., LOCK_EX |
  LOCK_NB)` elsewhere. It yields `True` when the lock is held and `False` when
  another holder has it, and releases the lock on exit. The OS releases it if
  the process dies, so a crash can't leave a stale lock. This uses the standard
  library only.
- **`backend/llm.py`, `call_model`:** wrap everything from `check_cap` through
  `_finish` in `with call_log.exclusive(...)`. If the lock isn't acquired, return
  `blocked_by_cap` with the reason `"Another model call is using <log> right now;
  try again when it finishes."` without contacting the API. That outcome is
  still logged, like every other blocked call.

**Why refuse instead of wait:** waiting means a process can hang for minutes
behind another one's call, with no feedback, and Windows has no simple
blocking lock in the standard library. Refusing fails closed, like every other
cap condition. `repeat.py` already stops at the first `blocked_by_cap`, and the
reason tells the person what to do. Concurrency isn't a requirement (the
scripts are run by one person), so an atomic-reservation scheme in the log is
not needed.

It must not break:

- **One call at a time:** unchanged behavior, cost and log format. The lock is
  released after every exit path, including API errors and the re-raised
  unexpected `TypeError`, so the next call proceeds.
- **The existing cap checks:** cap not set, unreadable log, unpriced call, and
  over the cap all keep their messages.
- **The `blocked_by_cap` outcome name:** it is reused, so `repeat.py` and the
  saved-run format don't change.
- **Tests make no live calls.** The overlap test uses the existing `FakeClient`.

## Build steps

- [x] **Hold a per-log lock from cap check to log write.** Add
  `call_log.exclusive` and use it in `call_model`. Tests in `tests/test_llm.py`:
  - **Overlap:** a fake client whose `create` makes a second `call_model` on the
    same log while the first is in flight. The inner call returns
    `blocked_by_cap` with the "Another model call" reason, and its client is
    never called. The outer call completes, and the log holds both entries.
  - **Release after success:** two sequential calls both complete.
  - **Release after failure:** a call whose client raises an `AnthropicError`,
    then a normal call, both on the same log. The second completes.
  - **Separate logs don't block each other:** a call nested on a different
    `log_path` completes.

  *Done when:* the overlap test fails before the change (the inner call
  completes) and all tests pass after, with the full suite green.

## Verify

- `.venv/Scripts/python -m pytest` passes, including the new tests in
  `tests/test_llm.py`.
- By hand (free, no API key needed): in a Python shell, hold
  `call_log.exclusive(<log>)` open, then call `call_model` with a fake client on
  the same log. Expect `outcome == "blocked_by_cap"` and the "Another model call"
  reason. Releasing the lock lets the next call proceed.
- `npm --prefix frontend run lint` and `build` still pass (no frontend change).


<!-- blueprint:completion {"schemaVersion":2,"specBytes":4578,"specSha256":"fa2a24269530c0ef32e2e05d26d58ee88721af516c2db17b69a9dccd43a030e4","branch":"refs/heads/fix/overlapping-cli-calls-can-spend-the-same-remaining-budget","head":"f22fabbcf343b431c8ff47cb289629cdd705c218","baseRef":"refs/heads/master","baseCommit":"f22fabbcf343b431c8ff47cb289629cdd705c218","sourceTree":"024a1f1c6b67f317fa93893e93a8eefc32282856","landing":"local-merge","absentOptional":[]} -->

## Findings

### overlapping-cli-calls-can-spend-the-same-remaining-budget/F-36 [P2] closed - Overlapping CLI calls can spend the same remaining budget

**File:** backend/llm.py:40
**Found:** 2026-12-07 by /audit (scope: backend)
**Why it matters:** With a synthetic empty log and a $0.33 cap, two preflight checks both admitted a 16,000-token call before either completion was logged. Their combined maximum output cost is $0.64. No paid call was made.
**Suggested fix:** Serialize the cap check through completion logging across CLI processes sharing a log, or atomically reserve each admitted call. Test two overlapping fake calls.
**Resolution:** Fixed on fix/overlapping-cli-calls-can-spend-the-same-remaining-budget: `call_log.exclusive` takes a non-blocking OS lock on `<log>.lock` (msvcrt on Windows, fcntl elsewhere); `call_model` holds it from `check_cap` until the cost is logged, and a caller that cannot get it returns `blocked_by_cap` ("Another model call is using <log> right now; ...") without contacting the API. tests/test_llm.py: the nested-call overlap test failed first (the inner call completed); release after success, SDK error and re-raised TypeError, and separate logs are covered. Full suite 300 passed, 20 skipped. Only the Windows lock path ran here. Closed 2026-12-07 by /audit (scope: current; all lenses; same session as the builder, not an independent review): re-reviewed backend/llm.py and backend/call_log.py. call_model is the only caller of check_cap and append, and the lock now spans check_cap through _finish on every path (blocked, SDK error, completed, re-raised TypeError). Cross-process probe on Windows: a separate Python process held call_log.exclusive on a log; this process got held=False on the same resolved path, and the lock was free again after the child exited. tests/test_llm.py + test_call_log.py pass. The fcntl (macOS/Linux) branch did not run here. No new defect.

## Try it now

Run or do (free, no API key needed):

```
CDH_DAILY_SPEND_CAP_USD=1 .venv/Scripts/python -c "
import tempfile, pathlib
from backend import call_log
from backend.llm import call_model
log = pathlib.Path(tempfile.mkdtemp()) / 'calls.jsonl'
with call_log.exclusive(log) as held:
    r = call_model(system='s', messages=[{'role':'user','content':'hi'}], effort='low', client=object(), log_path=log)
print(held, r.outcome, '|', r.reason.split(' is using ')[0])"
```

Expected:

```
True blocked_by_cap | Another model call
```

This proves: while one holder has a log's lock, a model call on that log is
refused before any request. The client is a dummy object, so an admitted call
would have crashed instead.
