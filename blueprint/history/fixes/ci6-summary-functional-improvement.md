# Fix: CI.6 summary names the functional-improvement alternative

**Type:** Fix
**Status:** verified
**Branch:** fix/ci6-summary-functional-improvement
**Fixes:** F-21

## The problem

The `L39240.CI.6` criterion in `data/policy/L39240_R5_JF.json` (line 224) has a
verbatim `text` that accepts a repeat ESI when the first injection gave a
consistent 50% improvement in pain for at least three months **or** at least
50% consistent improvement in the ability to perform previously painful
movements and ADLs, compared to baseline on the same scale. Its `summary`,
which `backend/facts.py` (`criterion_fact`) renders to reviewers as the
criterion's fact sentence, names only the pain pathway and the 14-day repeat
pathway added by F-08. A case resting on functional improvement would show a
criterion sentence that seems to contradict the recommendation.

## The fix

Rewrite `summary` only, so it names all three pathways. Proposed wording:

> Repeat ESI needs the first injection to have given either a consistent 50%
> improvement in pain for at least 3 months or a consistent 50% improvement in
> the ability to perform previously painful movements and ADLs, measured
> against baseline on the same scale; or, if the first injection failed, a
> repeat after 14 days using a different approach, level or medication, with
> the rationale documented.

Must not break:

- `text` stays byte-for-byte verbatim.
- F-08's pins in `tests/test_facts.py::test_ci6_fact_names_both_repeat_pathways`
  ("50%", "3 months", "14 days", "different approach") still hold.
- The rendered CI.6 fact still passes its own prose check
  (`backend/prose_check.check` against `allowed_values`), as the CI.1.c facts do.
- Display-only: no code, prompt or dev-case change; dev-pair runs (which cite
  CI.1.c) are unaffected. No paid model calls.

## Build steps

- [x] 1. **Test first, then the summary.** In `tests/test_facts.py`, extend the CI.6
   test (renamed to cover all pathways) to also assert the fact names the
   functional pathway ("ability to perform previously painful movements" and
   "ADLs"); watch it fail. In `tests/test_prose_check.py`, add a test that the
   rendered CI.6 fact passes its own check for DEV-A. Then edit `summary`.
   **Done when** both tests pass and `text` is unchanged in the diff.

## Verify

- `.venv/Scripts/python -m pytest`, then `npm --prefix frontend run lint`, then
  `npm --prefix frontend run build` (the Verify command in `AGENTS.md`).
- `git diff data/policy/L39240_R5_JF.json` touches only the CI.6 `summary` line.
- `.venv/Scripts/python .claude/skills/narrate/assemble.py --check-stale`, and
  refresh any walkthrough it lists.
- Mark F-21 `fixed` in `blueprint/context/findings.md`.

## Verification record

- 2026-12-08: test failed before the summary edit, then passed. Full pytest
  342 passed, 20 skipped (database tests skip without `CDH_TEST_DATABASE_URL`);
  frontend lint clean; frontend build succeeded.
- The new summary's checkable values (50%, 3 months, 14 days) all appear in
  `text`.
- `--check-stale` in this worktree: no walkthroughs recorded here. In the main
  checkout, `feature-05` names the CI.6 summary (its "Fixed since: F-08" box)
  and covers the changed files, so refresh it after this lands on `master`.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":3263,"specSha256":"3484192e547873bacc4fbfe06a71d93f1e27116afb6356d059b7c6c907176ebb","branch":"refs/heads/fix/ci6-summary-functional-improvement","head":"26264491077c8e78066cbefe1335e69c7497b6ab","baseRef":"refs/heads/master","baseCommit":"26264491077c8e78066cbefe1335e69c7497b6ab","sourceTree":"8f36fe35ccd7d11e3173488bc8e878ad5d798118","landing":"pull-request","absentOptional":[]} -->

## Findings

### ci6-summary-functional-improvement/F-21 [P2] closed - The CI.6 summary omits the functional-improvement alternative

**File:** data/policy/L39240_R5_JF.json:224
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** The verbatim `L39240.CI.6` text accepts 50% pain improvement for three months *or* at least 50% improvement in the ability to perform previously painful movements and ADLs. The summary, rendered to reviewers as a fact sentence, names only the pain pathway (and the 14-day pathway from F-08). A case relying on functional improvement would show a criterion that seems to contradict the recommendation, the same class as F-08.
**Suggested fix:** Add the functional-improvement alternative to the summary only; keep `text` verbatim. Display-only, so dev-pair runs are unaffected.
**Resolution:** Fixed 2026-12-08, test-first. The CI.6 `summary` now names all three repeat pathways: 50% pain improvement for at least 3 months, 50% improvement in the ability to perform previously painful movements and ADLs against baseline on the same scale, or a repeat after 14 days with a different approach. `text` is unchanged. Tests: `test_ci6_fact_names_every_repeat_pathway` (renamed from F-08's test, adds the functional pathway), `test_rendered_ci6_fact_passes_its_own_check`; full suite 342 passed, 20 skipped. Closed 2026-12-08 by /audit (scope: current; all lenses): the diff changes only CI.6 `summary`, and `text` is byte-identical. The summary reaches only reviewer-facing text: `criterion_fact` and the `review._question` documentation question, both of which pass the prose check for DEV-A and DEV-B. The model input omits `summary` (`_policy_view`), so dev-pair decisions are unchanged. Every checkable value in the summary (50%, 3 months, 14 days) also appears in `text`. `load_db` upserts the policy row, and no saved run under `var/runs/` cites CI.6.

## Try it now

From the project root, run:

```
.venv/Scripts/python -c "from backend.decision_context import load_policy; from backend.facts import criterion_fact; print(criterion_fact(next(c for c in load_policy() if c['criterion_id']=='L39240.CI.6'))['text'])"
```

Expected: the CI.6 sentence names all three repeat pathways: 50% improvement in pain for at least 3 months, 50% improvement in the ability to perform previously painful movements and ADLs, or a repeat after 14 days using a different approach.
