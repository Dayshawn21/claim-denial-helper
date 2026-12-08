# Fix: An infinite spend cap disables the guard

**Type:** Fix
**Status:** verified
**Branch:** fix/an-infinite-spend-cap-disables-the-guard
**Fixes:** F-17

## The problem

`call_log.read_cap` (`backend/call_log.py:115`) turns `CDH_DAILY_SPEND_CAP_USD`
into a float and accepts any value above zero. Python reads `inf`, `Infinity` and
overflowing numbers such as `1e400` as infinity, which is above zero. So with
`CDH_DAILY_SPEND_CAP_USD=inf`, `check_cap` admits every call (reproduced: it
returns None), while the docs say live calls need a cap. `nan` is already refused,
because `nan > 0` is false.

The setting belongs to whoever runs the project, so this is a footgun, not an
exploit: one typo or "no limit" shortcut silently removes the only spend guard.

## The fix

Accept only a finite cap: in `read_cap`, return the value only when
`math.isfinite(cap) and cap > 0`. An infinite value then behaves like a missing
one, and `check_cap` refuses with its existing message, reworded from "is not set
to a positive number" to "is not set to a finite positive number" so it names
the rule.

It must not break:

- **Normal caps:** `5`, `0.35`, `1e2` still work.
- **Existing refusals:** unset, empty, `abc`, `0`, `-1` and `nan` stay refused.
- **Callers:** `read_cap` keeps its signature and still returns `float | None`.

No new setting, no new dependency (`math` is the standard library), no paid call.

## Build steps

- [x] **Refuse a non-finite cap.** Add `"inf"`, `"-inf"`, `"Infinity"`,
  `"1e400"` and `"nan"` to the refused values in
  `test_refused_when_cap_missing_or_not_positive` (`tests/test_call_log.py`),
  and assert the refusal reason says "finite". Then require `math.isfinite` in
  `read_cap` and update the message.

  *Done when:* the new cases fail before the change and pass after, and the full
  suite passes.

## Verify

- `.venv/Scripts/python -m pytest` passes, including the new refused values.
- `npm --prefix frontend run lint` and `build` still pass (no frontend change).
- Free check, no API key: with `CDH_DAILY_SPEND_CAP_USD=inf`, `check_cap` on an
  empty temporary log returns "CDH_DAILY_SPEND_CAP_USD is not set to a finite
  positive number; live calls are disabled." instead of None.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":2225,"specSha256":"7abdd9320be82f52cfe5c2b0ed447e8aaafabb95ba2c7ef100a15a7c295e768a","branch":"refs/heads/fix/an-infinite-spend-cap-disables-the-guard","head":"82e9e65ceab5b2b938503b1407eb010a7acef0ca","baseRef":"refs/heads/master","baseCommit":"82e9e65ceab5b2b938503b1407eb010a7acef0ca","sourceTree":"eae289a315159b4a5b57102a1afc8b230d834c22","landing":"local-merge","absentOptional":[]} -->

## Findings

### an-infinite-spend-cap-disables-the-guard/F-17 [P3] closed - An infinite spend cap disables the guard

**File:** backend/call_log.py:115
**Found:** 2026-12-08 while refreshing the Feature 3 walkthrough (reproduced locally)
**Why it matters:** `read_cap` accepts any float above zero. `CDH_DAILY_SPEND_CAP_USD=inf` (or `1e400`, which parses as infinity) gives an infinite cap, so `check_cap` admits every call, while the docs say live calls need a cap. `nan` is already refused. The setting is the operator's own, so this is a footgun rather than an exploit.
**Suggested fix:** Accept only finite caps (`math.isfinite`) and add `inf` and `1e400` to the refused values in `test_refused_when_cap_missing_or_not_positive`.
**Resolution:** Fixed on fix/an-infinite-spend-cap-disables-the-guard: `read_cap` returns the cap only when `math.isfinite(cap) and cap > 0`, so an infinite value is treated as unset; the refusal now says "is not set to a finite positive number". `test_refused_when_cap_missing_or_not_positive` adds `inf`, `-inf`, `Infinity`, `1e400` and `nan` and requires "finite" in the reason; the new and reworded cases failed first. `1e2` still reads as 100.0. Full suite 308 passed, 20 skipped; lint and build pass. Closed 2026-12-08 by /audit (scope: current; all lenses): `read_cap` has one caller (`check_cap`), which already treats None as "live calls disabled", so infinite and nan caps now fail closed; no script or frontend code matches on the old message text. tests/test_call_log.py: 26 passed.

## Try it now

Run or do (free, no API key needed):

```
CDH_DAILY_SPEND_CAP_USD=inf .venv/Scripts/python -c "
import tempfile, pathlib
from datetime import datetime, timezone
from backend import call_log
print(call_log.check_cap(datetime.now(timezone.utc), 'claude-opus-5-5', 16_000, pathlib.Path(tempfile.mkdtemp()) / 'calls.jsonl'))"
```

Expected:

```
CDH_DAILY_SPEND_CAP_USD is not set to a finite positive number; live calls are disabled.
```

This proves: an infinite cap is treated as no cap, so live calls stay off
instead of every call being admitted (before the fix this printed `None`).
