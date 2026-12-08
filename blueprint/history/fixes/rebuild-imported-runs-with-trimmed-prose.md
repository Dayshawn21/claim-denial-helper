# Fix: Rebuild imported runs with trimmed prose

**Type:** Fix
**Status:** verified
**Branch:** fix/rebuild-imported-runs-with-trimmed-prose
**Fixes:** F-40

## The problem

- **F-40 [P3]** (found by the PR #3 review): `run_review` in `backend/api.py`
  rebuilds a review from an imported run file. Its F-39 guard measures
  `doc["prose"].strip()` against `MAX_PROSE_CHARS`, but the decision handed to
  `build_review` still carries the original `doc["prose"]`. One short sentence
  padded with thousands of spaces passes the cap, and every rebuild then scans all
  of that padding in the prose check. Fresh decisions already store trimmed prose
  (`decide` strips it).
- The repair was written for PR #3 as commit `a90bf1b`, but PR #3 merged at its
  earlier commit, so `master` does not have it.

## The fix

- `run_review` trims the prose once (`None` stays `None`), applies the cap to that
  trimmed string, and passes the same trimmed string as `prose` in the decision
  copy it gives to `build_review`.
- Prose that is only whitespace becomes `""` instead of spaces; the prose check
  finds no tokens in either, so nothing else changes.
- Not changed: `parse_decision`, the prose check, a stored `review` (returned as
  is, never re-checked), and every other `run_review` refusal.

## Build steps

- [x] Write the test first, then trim the prose in `run_review`.
   **Done when:** `tests/test_api.py::test_rebuild_uses_the_trimmed_prose` fails
   before the change (the padded string reaches `build_review`) and passes after
   it: one sentence padded with 5,000 spaces and 5,000 newlines reaches
   `build_review` as the bare sentence and is rebuilt; Verify passes.

## Verify

- `.venv/Scripts/python -m pytest`
- `npm --prefix frontend run lint` then `npm --prefix frontend run build`
- F-40 marked `fixed` in `blueprint/context/findings.md`.

## Verification record

- Test first: `test_rebuild_uses_the_trimmed_prose` failed before the change (the
  padded string reached `build_review`) and passes after it.
- `pytest`: 349 passed, 20 skipped (database tests; no `CDH_TEST_DATABASE_URL`).
- `npm --prefix frontend run lint`: clean. `npm --prefix frontend run build`: succeeded.
- Audit (`/audit current`): F-40 closed, no new findings.
- Independent review: not selected (`when-sensitive`; no sensitive surface).
- Try guide: one focused pytest run (no database, no model calls).


<!-- blueprint:completion {"schemaVersion":2,"specBytes":2392,"specSha256":"2516987d9c92b5cbac05e8843869c72a12db3e7165785fd62765a80b69e4d1b8","branch":"refs/heads/fix/rebuild-imported-runs-with-trimmed-prose","head":"7d7f96f67f1c6ff069b12c51ecaba31362553620","baseRef":"refs/heads/master","baseCommit":"7d7f96f67f1c6ff069b12c51ecaba31362553620","sourceTree":"b1ddabed787cf3a98616dba118453397b4638cdf","landing":"pull-request","absentOptional":[]} -->

## Findings

### rebuild-imported-runs-with-trimmed-prose/F-40 [P3] closed - A rebuilt imported run keeps its untrimmed prose

**File:** backend/api.py:84
**Found:** 2026-12-08 by PR #3 review
**Why it matters:** The F-39 guard measures `doc["prose"].strip()` but `run_review` builds the decision from the original `doc["prose"]`. A short sentence padded with a huge amount of whitespace passes the cap, and every rebuild still scans the whole string. Fresh decisions already store trimmed prose.
**Suggested fix:** Put the trimmed prose in the decision copy passed to `build_review`, and test which string reaches it (one sentence padded with 5,000 spaces is rebuilt with the trimmed sentence).
**Resolution:** Fixed 2026-12-08 by /implement: `run_review` trims the prose once, applies the cap to it, and passes the trimmed string in the decision copy given to `build_review`. Test: `tests/test_api.py::test_rebuild_uses_the_trimmed_prose`, written first and seen failing. Closed 2026-12-08 by /audit (scope: current; all lenses): the cap and the rebuild use the same trimmed string; a stored review is returned unchanged and never re-checked; whitespace-only prose becomes "", which the check treats the same as before.

## Try it now

From the project root, with no database and no model calls:

```
.venv/Scripts/python -m pytest tests/test_api.py -q -k trimmed
```

Expected:

```
1 passed, 38 deselected
```

This proves: a rebuilt imported run passes its trimmed prose, not thousands of
characters of whitespace padding, to `build_review` and the prose check.
