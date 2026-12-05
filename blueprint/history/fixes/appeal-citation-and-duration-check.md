# Fix: Appeal citation and duration check

**Type:** Fix
**Status:** verified
**Branch:** `fix/appeal-citation-and-duration-check`
**Fixes:** F-06, F-07, F-12, F-13

## The problem

- **F-06** - `parse_decision` (`backend/decision.py:71`) accepts `action: appeal` with
  `criterion_id: null`, and `build_review` (`backend/review.py`) turns it into an
  `appeal_draft`. An appeal with no policy criterion behind it reaches review.
- **F-07** - the duration pattern in `backend/prose_check.py:27` reads only the word
  in `"six (99) weeks"` and swallows the parenthetical, so a conflicting number
  passes. It also has no form for `a`/`an`, so `"lasted a month"`, `"a year"` and
  `"an hour"` extract nothing and pass approval and export. Hours and minutes are
  not units at all.

Both reproduced on DEV-A with simulated decisions; no model call involved.

## The fix

- **F-06:** an appeal must cite a criterion.
  - `parse_decision` returns "an appeal must cite a policy criterion" for
    `appeal` with a null `criterion_id`, so `decide` gives
    "No draft generated: an appeal must cite a policy criterion".
  - `build_review` repeats the rule for decisions that reach it another way
    (saved runs, later the API): such a decision gets status and outcome `blocked`
    with that reason and no draft text.
  - A null criterion stays valid for `correct` and `gather` (the unknown-code
    held-out case relies on it). The schema is unchanged.
- **F-07:** in the duration pattern:
  - The parenthetical repeat is checked too. `"four (4) weeks"` yields one
    28-day token as today. When the two quantities disagree, as in
    `"six (99) weeks"`, the match yields the word's token plus a `duration`
    token for the conflicting pair. That second token never matches an allowed
    value, so the text is blocked with a mismatch showing `six (99) weeks`.
  - `a` and `an` count as one before a unit: `"a week"` is 7 days, `"a month"` is
    `(months, 1)`. They do not count after a frequency word (`once`, `twice`,
    `thrice`, `<n> times`), so `"twice a day"` stays an ordinary phrase.
  - Units gain `hour` and `minute`, each kept as its own unit like months and
    years.
  - Allowed values are still built by running the same `extract()` over stored
    values, so unedited fact sentences keep passing.

Must not break: the passing DEV-A and DEV-B stored prose, the rendered facts passing
their own check, the "six weeks" to "six months" regression, and every existing
test.

Out of scope: vague quantities with no number (`"several weeks"`, `"a few months"`);
they still pass. The four P2 findings (F-08 to F-11) and the P3s.

## Build steps

- [x] **Step 1 - Appeal needs a criterion (F-06)** - change `parse_decision` and
  `build_review` as above.
  *Done when:* tests in `tests/test_decision.py` show an appeal with a null
  criterion returns `no_decision` with
  "No draft generated: an appeal must cite a policy criterion", and `gather` and
  `correct` with a null criterion still return `decided`; a test in
  `tests/test_review.py` shows an appeal `Decision` with a null criterion gives
  outcome `blocked` with that reason and cannot be approved. F-06 is marked
  `fixed` in the findings list.
- [x] **Step 2 - Duration forms (F-07)** - change the duration extraction in
  `backend/prose_check.py` as above.
  *Done when:* tests in `tests/test_prose_check.py` and `tests/test_review.py`
  show, on DEV-A:
  - `"six (99) weeks"`, `"a month"`, `"an hour"` and `"a week"` each make
    `approve` return `blocked` with a `duration` mismatch;
  - `"six (99) weeks"` and `"a month"` cannot be exported either;
  - `"four (4) weeks"`, `"six weeks"` and `"twice a day"` still pass;
  - `extract("a year")` returns a `duration` token.

  The full suite stays green. F-07 is marked `fixed` in the findings list.
- [x] **Step 3 - No appeal on a code rule (F-13)** - `parse_decision` and
  `build_review` also reject `appeal` when the cited criterion is a code rule (id
  starts with `CODE.`), with the reason "an appeal cannot rest on a code rule".
  *Done when:* tests show an appeal citing `CODE.RARC.MA130` returns `no_decision`
  from `decide` and `blocked` from `build_review`, while `correct` citing it still
  gives a correction note. F-13 is marked `fixed`.
- [x] **Step 4 - "day-to-day" is not a duration (F-12)** - an article-led match
  (`a`/`an`) whose unit is followed by a hyphen is not a duration.
  *Done when:* tests show "on a day-to-day basis" passes the DEV-A check, while
  "a month" and "a-month" are still blocked. F-12 is marked `fixed`.

## Verify

- `.venv/Scripts/python -m pytest` passes.
- The snippet from the review now prints `blocked`:

```powershell
.venv/Scripts/python -c "from backend.decision import Decision; from backend.decision_context import load_case; from backend.review import build_review, approve; c=load_case('DEV-A'); r=build_review(Decision(case_id='DEV-A',outcome='decided',action='appeal',criterion_id='L39240.CI.1.c',field_ids=['rec.conservative_care','rec.pain.onset_date'],prose='ok',reason=None,call=None),c); print([approve(r,c,facts=[f['text'] for f in r['facts']],prose=p)['status'] for p in ['It lasted six (99) weeks.','It lasted a month.']])"
```

Expected: `['blocked', 'blocked']`.

No live model calls.

## Implementation notes

- `tests/test_decision.py::test_null_criterion_is_allowed` asserted the F-06 bug (its
  base decision is an appeal); it now uses a `gather` decision and is renamed
  `test_null_criterion_is_allowed_outside_appeal`.
- Verify snippet printed `['blocked', 'blocked']`.
- Steps 3-4 were added after `/audit current` raised F-12 and F-13. Both appeal
  rules now live in `appeal_problem` (`backend/decision.py`). The F-13 test drives
  `parse_decision` with MA130 added to the allowed ids, because DEV-A carries no
  MA130 and `decide` would stop earlier at "unknown criterion id".
- F-12 skips only `-to-` after the unit; a plain hyphen would have let
  "a month-long course" through. Full suite: 180 passed.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":6117,"specSha256":"662673d22d6bf8e5909ef87f5df39c21d901a8a4453d1877aa7b51df67e56f7b","branch":"refs/heads/fix/appeal-citation-and-duration-check","head":"0c4f73915ddee15737ef8c123e340b424302417f","baseRef":"refs/heads/master","baseCommit":"0c4f73915ddee15737ef8c123e340b424302417f","sourceTree":"68b55e072bb8d9f381b267c074ced93b5affedef","landing":"local-merge","absentOptional":[]} -->

## Findings

### appeal-citation-and-duration-check/F-06 [P1] closed - An appeal can reach draft status without a policy citation

**File:** backend/decision.py:71
**Found:** 2026-12-05 by external review of features 1-5 (reproduced locally)
**Why it matters:** `parse_decision` accepts `action: appeal` with `criterion_id: null`, and `build_review` turns it into an `appeal_draft`. Reproduced on DEV-A with a simulated response citing only `rec.conservative_care`. An appeal must rest on a criterion; the null is meant only for decisions where no rule applies (for example an unknown code).
**Suggested fix:** Reject `appeal` with a null `criterion_id` in `parse_decision` (becomes "No draft generated: an appeal must cite a policy criterion"), keep null allowed for `correct` and `gather`, and add a test.
**Resolution:** Fixed on `fix/appeal-citation-and-duration-check`: `parse_decision` rejects an appeal with a null criterion and `build_review` blocks one that reaches it another way; null stays valid for gather and correct. Tests in `tests/test_decision.py` and `tests/test_review.py`. Re-reviewed 2026-12-05 by /audit (scope: current): `backend/decision.py:74` and `backend/review.py:97` reject a null-criterion appeal before any draft text; `approve` refuses the blocked outcome; null stays valid for gather/correct. Tests pass. Closed.

### appeal-citation-and-duration-check/F-07 [P1] closed - Unsupported durations pass approval and export

**File:** backend/prose_check.py:27
**Found:** 2026-12-05 by external review of features 1-5 (reproduced locally)
**Why it matters:** On DEV-A, prose "Physical therapy lasted six (99) weeks." is approved and exported: the duration pattern swallows the parenthetical `(99)` and checks only "six". "lasted a month", "a year" and "an hour" extract nothing at all, so they pass too. Both break the rule that every duration in the text must come from cited stored values.
**Suggested fix:** Check the parenthetical quantity as well (mismatch when it disagrees with the word or is not allowed), treat `a`/`an` before a duration unit as one, add `hour`/`minute` units, and exercise "six (99) weeks" and "a month" through `approve` and `export` in tests.
**Resolution:** Fixed on `fix/appeal-citation-and-duration-check`: a bracketed number that disagrees with its word yields a never-allowed token; `a`/`an` count as one before a unit except after once/twice/thrice/times; hour and minute added. Approval and export tests in `tests/test_review.py`. Re-reviewed 2026-12-05 by /audit (scope: current): "six (99) weeks", "SIX (99) WEEKS", "sixty (60) days", "a month", "A month", "a-month" and "an hour" are now blocked; spaced or unspaced brackets fall through to number tokens and are blocked too; "four (4) weeks" and "six (6) weeks" pass. One new false positive recorded separately as F-12. Closed.

## Try it now

Both prose edits from the review are now blocked, with no model call:

```powershell
.venv/Scripts/python -c "from backend.decision import Decision; from backend.decision_context import load_case; from backend.review import build_review, approve; c=load_case('DEV-A'); r=build_review(Decision(case_id='DEV-A',outcome='decided',action='appeal',criterion_id='L39240.CI.1.c',field_ids=['rec.conservative_care','rec.pain.onset_date'],prose='ok',reason=None,call=None),c); print([approve(r,c,facts=[f['text'] for f in r['facts']],prose=p)['status'] for p in ['It lasted six (99) weeks.','It lasted a month.','On a day-to-day basis it hurts.']])"
```

Expected: `['blocked', 'blocked', 'approved']`.
