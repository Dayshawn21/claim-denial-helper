# Fix: The prompt says a null duration means undocumented inputs

**Type:** Fix
**Status:** verified
**Branch:** fix/the-prompt-says-a-null-duration-means-undocumented-inputs
**Fixes:** F-37

## The problem

Since the F-34 fix, `derived()` (`backend/decision_context.py:63`) gives a
duration of null for two different reasons:

- `{"value": null, "missing": [...]}`: an input date isn't documented.
- `{"value": null, "reversed": [...]}`: both dates are documented but in the wrong
  order (pain onset after the date of service, or a care entry that ends before it
  starts). Care entries carry the same keys on `duration_days`.

The decision prompt, `backend/prompts/decision.md` line 7, still tells the model
"A null value means the inputs it needs are not documented." That's untrue for the
reversed case. The model could then ask staff to gather records that already
exist, when the real problem is dates that contradict each other.

No seeded case has reversed dates, so no saved run or eval result is affected.

## The fix

Replace that one sentence so it describes both reasons, using the key names the
model actually sees:

> A null value comes with `missing`, naming inputs the record does not document,
> or with `reversed`, naming two documented dates that are in the wrong order; in
> both cases the value is unknown, so do not treat its requirement as met.

The sentence says "value", not "duration", because it also covers
`icd10_coverage`, which is null with `missing` when the claim has no diagnosis
code or the policy has no covered list (`backend/decision_context.py:98`).

Nothing else in the prompt changes: no new rules, no action prescribed for
reversed dates. The existing rules (base the decision only on what the fields
document; for `gather`, cite what is missing or wrong) already cover what to do.

It must not break:

- **The model input:** what the model receives is unchanged. Only the instruction
  text changes.
- **The existing prompt tests:** `test_decision.py` checks that the system prompt
  is the file's exact text, and that it explains `icd10_coverage`.

**This changes the prompt hash.** Every saved run records `prompt_sha256`, so runs
made after this change will show a different hash from earlier runs. The dev-pair
repeatability check (`scripts/repeat.py`: 10 live calls, about $0.40, needs your
approval and a cap) is what would show the new wording didn't change the DEV-A
and DEV-B decisions. It is **not** part of this fix. Run it afterwards only if you
choose to. No paid call is made by this fix or its tests.

## Build steps

- [x] **Describe both null reasons in the prompt.** Edit line 7 of
  `backend/prompts/decision.md` to the sentence above. Add a test in
  `tests/test_decision.py`, beside `test_prompt_explains_the_coverage_check`,
  that the prompt names both `` `missing` `` and `` `reversed` `` and no longer
  contains "A null value means the inputs it needs are not documented".

  *Done when:* the new test fails before the edit and passes after, and the full
  suite passes.

- [x] **Say "value", not "duration" (F-37 audit repair).** The first wording
  ended "the duration is unknown", which is untrue for a null `icd10_coverage`.
  Change it to "the value is unknown" and extend the prompt test to reject
  "the duration is unknown".

  *Done when:* the extended test fails before the edit and passes after, and the
  full suite passes.

## Verify

- `.venv/Scripts/python -m pytest` passes, including the new prompt test and the
  existing exact-system-prompt test.
- Read `backend/prompts/decision.md` line 7: it names both `missing` and
  `reversed`.
- `npm --prefix frontend run lint` and `build` still pass (no frontend change).
- Optional, paid, only with your approval: `scripts/repeat.py` to re-confirm the
  dev pair's decisions under the new prompt hash.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":3918,"specSha256":"1a0093394c34e2735fba553553b9c95bde55dec4965ecb1fb77dad0c7596b007","branch":"refs/heads/fix/the-prompt-says-a-null-duration-means-undocumented-inputs","head":"37f093f7deca5e99aa3a5cef57274d45b011ebb3","baseRef":"refs/heads/master","baseCommit":"37f093f7deca5e99aa3a5cef57274d45b011ebb3","sourceTree":"341b2c4a51da638811d07b45999c38c4ac1bf59a","landing":"local-merge","absentOptional":[]} -->

## Findings

### the-prompt-says-a-null-duration-means-undocumented-inputs/F-37 [P3] closed - The prompt says a null duration means undocumented inputs

**File:** backend/prompts/decision.md:7
**Found:** 2026-12-07 by /audit (scope: current; all lenses)
**Why it matters:** After the F-34 fix, `derived_by_code` can send `{"value": null, "reversed": [...]}` when both dates are documented but in the wrong order. The prompt still says "A null value means the inputs it needs are not documented", so the model is told something untrue for that case and may ask staff to gather records that already exist. No seeded case has reversed dates, so no current run is affected. This is still better than before, when the model was sent a negative duration.
**Suggested fix:** Add one clause to line 7: a null value with `reversed` means the documented dates are in the wrong order. This changes the prompt hash, so it needs the user's decision on whether to re-run the dev-pair repeatability check (10 live calls) afterwards.
**Resolution:** Fixed on fix/the-prompt-says-a-null-duration-means-undocumented-inputs: backend/prompts/decision.md line 7 now says a null value comes with `missing` (inputs not documented) or `reversed` (two documented dates in the wrong order), and that in both cases the duration is unknown and its requirement is not met. Only that sentence changed. `test_prompt_explains_both_kinds_of_null_duration` failed first. Prompt SHA-256 as saved by scripts/decide.py (working-tree bytes) 0c7abfe30512... -> 6b051520a203...; the paid dev-pair repeatability check was not re-run (user's call). Full suite 301 passed, 20 skipped. Re-opened 2026-12-07 by /audit (scope: current; all lenses): the `reversed` half is right, but the sentence now ends "in both cases the duration is unknown", and it sits after `icd10_coverage`, which is not a duration. `icd10_coverage` returns `{"value": null, "missing": [...]}` when the claim has no diagnosis code or the policy in effect has no covered list (backend/decision_context.py:98-111), so for that null the model is now told a duration is unknown. The instruction it acts on (do not treat its requirement as met) is still right, so no decision changes, but the text is untrue for that value. Smallest repair: say "the value is unknown" instead of "the duration is unknown"; extend the test to reject the duration-only wording. Changes the prompt hash again. Repaired 2026-12-07: line 7 now ends "in both cases the value is unknown"; `test_prompt_explains_both_kinds_of_null_duration` also rejects "the duration is unknown" and requires "the value is unknown", and failed before the edit. Prompt SHA-256 (working-tree bytes) is now a3077da618a0...; the paid repeatability check was not re-run. Full suite 301 passed, 20 skipped; lint and build pass. Closed 2026-12-08 by /audit (scope: current; all lenses): line 7 now names `missing` and `reversed` and says "the value is unknown", which is true for both null durations and a null `icd10_coverage`; no other prompt line changed and line 22's "not documented means missing" rule is not contradicted. tests/test_decision.py: 25 passed.

## Try it now

Run or do (free, no API key needed):

```
.venv/Scripts/python -m pytest tests/test_decision.py -q -k both_kinds
```

Expected:

```
1 passed, 24 deselected
```

Then read line 7 of `backend/prompts/decision.md`: it names `missing` and
`reversed` and says "the value is unknown".

This proves: the decision prompt describes both kinds of null value the model
can receive, and neither earlier wording ("A null value means the inputs it needs
are not documented", "the duration is unknown") can return unnoticed.
