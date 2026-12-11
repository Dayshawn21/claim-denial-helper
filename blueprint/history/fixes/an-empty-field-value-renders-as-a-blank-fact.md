# Fix: An empty field value renders as a blank fact

**Type:** Fix
**Status:** verified
**Branch:** `fix/an-empty-field-value-renders-as-a-blank-fact`

> Starts from `master` (3f06951), which has PRs #22, #23 and #24.

## The problem

- **HO-12** (saved run 28) shows the fact **"Diagnosis codes on claim: ."** on the
  review screen, and the same text would reach an export.
  - Its `claim.icd10` is documented, but the value is an empty list: the claim
    lists no diagnosis codes, which is the trap the case tests.
  - `render_value` (`backend/facts.py`) joins list items with "; ", so an empty
    list renders as an empty string. The fact then reads "<label>: ." An empty
    dict or empty string renders the same way, and an empty value nested inside a
    dict renders as "key: ".
- HO-12 is the only saved run with a blank fact, but any case with an empty
  documented value would hit it.
- HO-12's review is **stored**, and facts are written by code from stored values.
  So fixing the renderer alone would not change the replay.

## The fix

1. **Render an empty value as "none listed".** In `render_value`, an empty list,
   empty dict or empty string becomes `none listed`, at the top level and nested.
   HO-12's fact becomes "Diagnosis codes on claim: none listed." Every non-empty
   value renders exactly as before. "Not documented" stays separate: it means
   the field isn't in the record, while "none listed" means the record shows an
   empty value.
2. **Saved reviews get the corrected fact, and only that fact.** In
   `_current_code_text` (`backend/api.py`), for a stored review with status
   `draft` and a passing saved check:
   - each fact whose `ref` is a cited field with a documented, empty value
     (`[]`, `{}` or `""`) is re-rendered;
   - the prose check reruns over the result, and the new facts and check are
     kept only if it passes;
   - all other facts stay exactly as saved;
   - approved or blocked reviews are not touched, since their facts may hold a
     person's edits or a failed check.

   **Why not re-render every saved fact:** the database returns JSON keys in its
   own order. Re-rendering object values (HO-04 and HO-08's prior-ESI facts) would
   reorder their text for no reason. Scoping to empty values changes only what
   was wrong.
3. **Replay.** Re-export `frontend/data/replay.json`. This needs your approval: it
   reads the real database, makes no model calls and writes nothing to the
   database. Expect exactly one change: run 28's `claim.icd10` fact text.

Must not break:
- every other saved fact, byte for byte;
- "not documented" facts;
- the CPT line's modifier handling, where an empty modifiers list is already
  left out;
- the prose check (the new fact adds no numbers);
- the deadline and question refreshes from #22 and #23.

No model calls.

## Build steps

1. **Renderer and tests.** Make change 1, with tests in `tests/test_facts.py`:
   - an empty list, dict and string each render "none listed";
   - a nested empty value inside a dict renders "key: none listed";
   - a documented empty `claim.icd10` fact reads
     "Diagnosis codes on claim: none listed.";
   - an undocumented field still reads "not documented in the record".
   - **Done when** focused pytest passes, and the existing facts tests pass
     unchanged.
2. **Stored-review refresh and tests.** Make change 2, with tests in
   `tests/test_api.py`, using a synthetic DEV-A copy with an empty `claim.icd10`:
   - a stored draft with the old blank fact gets "none listed", a passing check,
     and the other facts as saved;
   - a fact for a non-empty field is never re-rendered;
   - an approved or blocked review keeps its saved facts.
   - **Done when** focused pytest passes, and the full Verify gate passes.
3. **Replay refresh (with approval).** Re-export and diff.
   - **Done when** only run 28's `claim.icd10` fact changed, and the replay build
     shows "Diagnosis codes on claim: none listed." on HO-12.

## Verify

- `.venv/Scripts/python -m pytest`, `npm --prefix frontend test`,
  `npm --prefix frontend run lint`, `CDH_REPLAY=1 npm --prefix frontend run build`.
- On the replay build, open HO-12 (run 28) and check the fact.
- Run `.venv/Scripts/python .claude/skills/narrate/assemble.py --check-stale` and
  refresh what it lists.

## Implementation notes

- A nested empty dict went through `_dict`'s parenthesized branch and rendered
  "()". The new test caught it, and empty dicts now go through `render_value`.
- An empty `rec.conservative_care` list rendered no fact at all, because the care
  branch emitted one fact per entry. It now falls through to the field fact and
  reads "none listed". This is covered by its own test.
- I simulated every saved replay run through `run_review` with today's code. Only
  run 28 (HO-12) changes: its `claim.icd10` fact.
- Verify: 480 passed and 24 skipped; frontend 30 passed; lint clean; the replay
  build succeeds.
- Replay re-exported with approval: 15 cases, 29 runs, 10 policy dates. The
  diff is exactly one line: run 28's fact now reads "Diagnosis codes on claim:
  none listed." The `CDH_REPLAY=1` build shows it on `/runs/28` (HTTP 200), with
  the prose check passed.

<!-- blueprint:completion {"schemaVersion":2,"specBytes":5195,"specSha256":"0899c7674ce08779065987822dde9746d0e23e67fb3c4d678fa417c48310971f","branch":"refs/heads/fix/an-empty-field-value-renders-as-a-blank-fact","head":"3f06951d76f81ccd8a3851d7cef4b6283bd7b4dc","baseRef":"refs/heads/master","baseCommit":"3f06951d76f81ccd8a3851d7cef4b6283bd7b4dc","sourceTree":"7644eb40ef99393b7fd6935b564323bbfe9d8771","landing":"pull-request","absentOptional":[]} -->

## Try it now

1. Set `CDH_REPLAY=1`, then run `npm --prefix frontend run build` and `npm --prefix frontend run start`.
2. Open http://localhost:3000/runs/28 (HO-12) and look at the Evidence panel under "Facts (written by code from stored values)".
3. Expected: the second fact reads "Diagnosis codes on claim: none listed." (not "Diagnosis codes on claim: ."), and the prose check still reads "Passed."

This proves: a documented but empty value renders "none listed", and the stored HO-12 review shows the corrected fact without being rewritten.
