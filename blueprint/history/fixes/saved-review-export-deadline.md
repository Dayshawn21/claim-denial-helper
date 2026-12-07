# Fix: Saved review export deadline

**Type:** Fix
**Status:** verified
**Branch:** `fix/saved-review-export-deadline`
**Fixes:** F-33

## The problem

- **F-33** - `build_review` stores the computed deadline as a `datetime.date`
  (`deadline["deadline"]`, from `backend/deadline.py`). When a run is saved,
  `scripts/decide.py:34` writes it with `json.dumps(..., default=date.isoformat)`,
  so a review read back from a run file (or from the database, which stores the
  same JSON) holds the deadline as an ISO string such as `"2027-01-25"`.
- `approve` accepts that reloaded review, but `export` then calls
  `_deadline_line` (`backend/review.py:139-141`), which does
  `deadline["deadline"].isoformat()` and raises `AttributeError: 'str' object has
  no attribute 'isoformat'`.
- Reproduced on DEV-A by round-tripping a normal review through JSON the way
  `save_run` does. No model call involved. Nothing in the app calls `export` on a
  reloaded review today (the API is read-only), so this breaks the library path
  and any later export endpoint, not a live screen.

## The fix

- `_deadline_line` accepts both representations the project produces: a `date`
  (fresh review) or an ISO `YYYY-MM-DD` string (saved review). A string is parsed
  with `date.fromisoformat` before formatting, so the line is identical either
  way and a malformed stored value raises `ValueError` instead of being printed
  unchecked.
- The `missing` branch ("not computable, missing …") is unchanged.
- Nothing else changes: no change to how runs are saved, to the review shape, to
  `build_review` or `approve`, or to what the API returns.
- No new dependency, configuration or data-file change.

## Build steps

1. [x] **F-33, test-first.** Add tests, see them fail, then make the change above.
   - *Done when:* a DEV-A review serialized with
     `json.dumps(review, default=date.isoformat)` and read back with `json.loads`
     can be approved and exported, and its export text equals the export of the
     same review kept in memory (ending with the same
     `Redetermination deadline: …` line). A review whose deadline is not
     computable still exports its "missing" line after the same round trip. A
     stored deadline that is not an ISO date raises `ValueError` at export.

## Verify

- `.venv/Scripts/python -m pytest` - full suite passes, including the new F-33
  tests in `tests/test_review.py`.
- In `blueprint/context/findings.md`, F-33 is marked `fixed` with the test
  names, awaiting `/audit` to close.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":2567,"specSha256":"9d1741c5e3e8d132666c631d742c2e4e504607b0af41ee69b95651bf54cfbecd","branch":"refs/heads/fix/saved-review-export-deadline","head":"61102f35c33699242cb10eb42a3d498a4be1dc51","baseRef":"refs/heads/master","baseCommit":"61102f35c33699242cb10eb42a3d498a4be1dc51","sourceTree":"ea716b14dade72827ea7940cb9f2892c0e0062f1","landing":"local-merge","absentOptional":[]} -->

## Findings

### saved-review-export-deadline/F-33 [P2] closed - Export crashes on a saved review with a computed deadline

**File:** backend/review.py:139
**Found:** 2026-12-07 by /audit (scope: backend)
**Why it matters:** After serializing a normal DEV-A review the same way as save_run and reading it back, approval succeeded but export raised AttributeError because the deadline is an ISO string.
**Suggested fix:** Normalize the persisted date on read or format both supported representations. Test the save/read/approve/export round trip.
**Resolution:** Fixed 2026-12-07, test-first, on `fix/saved-review-export-deadline`. `_deadline_line` (backend/review.py) parses a stored ISO string with `date.fromisoformat` before formatting, so a saved review exports the same deadline line as a fresh one and a malformed stored value raises `ValueError`; the `missing` branch is unchanged. Tests in tests/test_review.py: `test_saved_review_exports_the_same_text_as_a_fresh_one`, `test_stored_deadline_that_is_not_a_date_is_refused_at_export` (both failed first with `AttributeError`), `test_saved_review_without_a_deadline_exports_the_missing_line` (regression guard). Full suite 304 passed with the test database. Awaiting `/audit` to close. Closed 2026-12-07 by /audit (scope: current = fix/saved-review-export-deadline working tree over 61102f3; all lenses; same session as the builder, not an independent review): `_deadline_line` (backend/review.py:138-144) is the only reader of `deadline['deadline']`; it parses a stored string with `date.fromisoformat` and formats a date unchanged. Probed: '2027-01-25' and '20270125' both export 2027-01-25; '2027-01-25T00:00' and '' raise ValueError, so bad stored data is refused, not printed. The `missing` branch, how runs are saved, and the API response are unchanged. tests/test_review.py 25 passed; full suite 304 passed with the test database. No new defect.

## Try it now

Run or do:

```
.venv/Scripts/python -c "
import json; from datetime import date
from backend.decision_context import load_case; from backend.review import build_review, approve, export
case = load_case('DEV-A')
r = build_review({'case_id':'DEV-A','outcome':'decided','action':'appeal','criterion_id':'L39240.CI.1.c','field_ids':['rec.conservative_care','rec.pain.onset_date'],'prose':'The record documents failed conservative care.','reason':None,'call':None}, case)
saved = json.loads(json.dumps(r, default=date.isoformat))
print(export(approve(saved, case, facts=[f['text'] for f in saved['facts']], prose=saved['prose']), case)['text'].splitlines()[-1])"
```

Expected:

```
Redetermination deadline: 2027-01-25
```

This proves: a review that went through a JSON save and reload now exports.
Before the fix, this exact snippet raised
`AttributeError: 'str' object has no attribute 'isoformat'`.
