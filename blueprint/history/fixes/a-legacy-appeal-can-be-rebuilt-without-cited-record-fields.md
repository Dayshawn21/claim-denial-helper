# Fix: A legacy appeal can be rebuilt without cited record fields

**Type:** Fix
**Status:** verified
**Branch:** fix/a-legacy-appeal-can-be-rebuilt-without-cited-record-fields
**Fixes:** F-35

## The problem

A saved run from before reviews were stored is rebuilt for viewing by
`run_review` in `backend/api.py:61`, which calls `build_review`
(`backend/review.py:95`). `build_review` never checks that a decided run cites
any record fields. A saved DEV-A appeal with `field_ids: []` rebuilds to a
**draft**. The only fact on that draft is the policy criterion, with nothing
from the record behind it.

A live decision can't get there: `parse_decision` (`backend/decision.py:95`)
rejects an empty or non-list `field_ids` with "no field ids were cited". The
saved-run path skips that rule. Saved runs are imported from files as they are,
so their content can't be trusted.

## The fix

Apply the parser's rule in `build_review` as well, the same way F-31 shared
`appeal_problem` between the two:

- **`backend/decision.py`:** move the existing check into a small
  `cited_fields_problem(field_ids)` function next to `appeal_problem`. It returns
  `"no field ids were cited"` when `field_ids` isn't a non-empty list, else
  `None`. `parse_decision` calls it, with the same message and the same order
  (after the appeal check, before the unknown-id check).
- **`backend/review.py`, `build_review`:** for a decided run, after the
  `appeal_problem` check, call `cited_fields_problem`. If it returns a problem,
  set the review to `status="blocked"`, `outcome="blocked"`,
  `reason=NO_DRAFT + problem`, and return before rendering any facts. This is
  the same shape as the appeal block.

It must not break:

- **The no_decision path:** a run with `outcome != "decided"` and
  `field_ids: None` still becomes `no_draft` with its deadline (it returns
  before the new check).
- **Live decisions and stored reviews:** valid decisions already cite fields, so
  every current saved run and test that builds a draft is unchanged. A run with a
  stored `review` is returned as stored, without a rebuild.
- **Unknown field ids:** they keep their current behavior (the rebuild raises
  `KeyError`, so no review is shown). Out of scope here.
- **The frontend:** it already shows blocked reviews and their reason (F-31),
  so no frontend change.

No new module or configuration. This is one shared check, used on both paths.

Found while building: the review screen drops any review whose `field_ids` is not
a list of strings (`frontend/lib/review.ts`), so a blocked review built from a
non-list value would show as unreadable instead of showing its reason.
`build_review` therefore keeps `field_ids` only when it is a list, else `[]`.
This is unchanged for `None` (it was already `[]`) and for real lists.

## Build steps

- [x] **Share the cited-fields rule and block empty citations on rebuild.** Add
  `cited_fields_problem` and use it in `parse_decision` and `build_review`. Tests:
  - `tests/test_review.py`: a decided DEV-A appeal with `field_ids=[]`, and one
    with a non-list value, both build to `blocked` with reason
    `"No draft generated: no field ids were cited"` and no facts.
  - `tests/test_api.py`: `run_review` on a saved DEV-A appeal with
    `field_ids: []` returns a `blocked` review with that reason and `"rebuilt"`.
  - The existing parser test for "no fields" still passes, as does the existing
    no_decision rebuild test.

  *Done when:* these tests fail before the change and pass after, and the full
  suite passes.

## Verify

- `.venv/Scripts/python -m pytest` passes, including the new tests and the
  existing `test_no_decision_rebuilds_to_no_draft_with_a_deadline`.
- In a Python shell, call `build_review` on a decided DEV-A appeal with
  `field_ids=[]`. Expect `outcome == "blocked"` and the reason
  `"No draft generated: no field ids were cited"`.
- `npm --prefix frontend run lint` and `build` still pass (no frontend change expected).


<!-- blueprint:completion {"schemaVersion":2,"specBytes":4047,"specSha256":"99e7b85ef0fae5f63ae6a037174e9be6e700c3ebb6934106602bc0435b029d41","branch":"refs/heads/fix/a-legacy-appeal-can-be-rebuilt-without-cited-record-fields","head":"fc23878550680f4e736c827118ed7f622197f604","baseRef":"refs/heads/master","baseCommit":"fc23878550680f4e736c827118ed7f622197f604","sourceTree":"ac07df19785b794ba77e04dbeb67ce9846227e66","landing":"local-merge","absentOptional":[]} -->

## Findings

### a-legacy-appeal-can-be-rebuilt-without-cited-record-fields/F-35 [P2] closed - A legacy appeal can be rebuilt without cited record fields

**File:** backend/api.py:81
**Found:** 2026-12-07 by /audit (scope: backend)
**Why it matters:** An otherwise valid saved DEV-A appeal with field_ids=[] rebuilt to draft. The live decision parser rejects an empty field list. The reviewer can receive an appeal supported only by the policy text.
**Suggested fix:** Require a nonempty list of valid cited field IDs for decided runs before rebuilding. Preserve the no_decision path.
**Resolution:** Fixed on fix/a-legacy-appeal-can-be-rebuilt-without-cited-record-fields: `cited_fields_problem` (backend/decision.py) is shared by `parse_decision` and `build_review`; a decided run whose field_ids is not a non-empty list rebuilds `blocked` with "No draft generated: no field ids were cited", and the review keeps field_ids only as a list. Tests in tests/test_review.py and tests/test_api.py failed first (the API case rebuilt to appeal_draft). Full suite 296 passed, 20 skipped. Closed 2026-12-07 by /audit (scope: current; all lenses; same session as the builder, not an independent review): re-reviewed backend/decision.py, backend/review.py and backend/api.py run_review. Probed build_review on a decided DEV-A appeal: [], None, 'abc' and a dict all build blocked with field_ids []; a dict used to render a draft from its keys. [1] and [['x']] still raise KeyError/TypeError, which run_review catches (unknown ids stay out of scope). no_decision still builds no_draft; the parser keeps its message and order (tests/test_decision.py 'no field ids' case passes). The review screen shows an empty field list as 'No criterion or record fields were cited.' tests/test_review.py, test_api.py, test_decision.py: 80 passed, 8 skipped. No new defect.

## Try it now

Run or do:

```
.venv/Scripts/python -c "from backend.decision_context import load_case; from backend.review import build_review; r=build_review({'case_id':'DEV-A','outcome':'decided','action':'appeal','criterion_id':'L39240.CI.1.c','field_ids':[],'prose':'The record documents failed conservative care.','reason':None,'call':None}, load_case('DEV-A')); print(r['outcome'], '|', r['reason'], '|', r['facts'])"
```

Expected:

```
blocked | No draft generated: no field ids were cited | []
```

This proves: a decided run that cites no record fields is blocked, not drafted.
Before the fix, the same call returned an `appeal_draft` whose only fact was the
policy criterion.
