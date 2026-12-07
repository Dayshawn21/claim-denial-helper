# Fix: Reversed dates render a false week count

**Type:** Fix
**Status:** verified
**Branch:** fix/reversed-dates-render-a-false-week-count
**Fixes:** F-34

## The problem

`derived()` in `backend/decision_context.py:63` takes end minus start with no
order check. If the pain onset date is after the date of service, or a
conservative-care entry ends before it starts, the duration comes out negative.
`duration_text()` in `backend/facts.py:56` then renders it: `-7 % 7 == 0`, and
`NUMBER_WORDS[-1]` is `"twenty"`, so the fact reads **"-7 days, twenty weeks"**.
The fact sentence (which the model never writes) contradicts itself. The negative
number also reaches the model through `derived_by_code` in the decision context
(`decision_context.py:160`).

No seeded case has reversed dates today, so this only shows up with bad record data.
The app has to report that bad data as inconsistent, not as a duration.

## The fix

Catch the reversal where the duration is computed, and give the same kind of
"not computable" result already used for missing dates:

- **`derived()`, pain:** when onset is after the date of service, return
  `{"value": None, "reversed": ["rec.pain.onset_date", "claim.date_of_service"]}`
  in place of a negative value.
- **`_care_durations()`, per entry:** when `end_date` is before `start_date`, the
  entry gets `"duration_days": None, "reversed": ["start_date", "end_date"]`.
- **`facts.py` rendering:** the pain fact reads
  `Pain duration on the date of service <dos>: not computable, Pain onset date
  <onset> is after Date of service <dos>.` A care entry reads
  `<start> to <end>, duration not computable, end date is before start date`.
  Labels come from the case fields, as the missing-date wording does now.
- **`duration_text()` guard:** raise `ValueError` on a negative day count, so a
  negative value can never render silently again.

It must not break:

- Same-day intervals (0 days) and every current seeded case. Their fact text and
  `derived_by_code` output must stay byte-identical, so saved runs and the prompt
  don't change.
- The missing-date paths and their wording.

No new module, config, or abstraction. This is a check at the two places that subtract.

## Build steps

- [x] **Detect and render reversed intervals.** Change `derived`/`_care_durations`,
   the two renderers in `facts.py`, and the `duration_text` guard. Add tests in
   `tests/test_facts.py` (and `tests/test_decision_context.py` if it covers
   `derived`): reversed pain dates, a reversed care entry, `duration_text(-7)`
   raises, and same-day `duration_text(0) == "0 days"`.
   *Done when:* a DEV-A copy with onset 7 days after the date of service renders
   the "is after" fact with no week count, `derived()` returns
   `value: None` with `reversed`, and the full test suite passes.

## Verify

- `.venv/Scripts/python -m pytest` passes, including the new reversed-date tests
  and the existing `test_every_field_of_every_seeded_case_renders`.
- In a Python shell, set a DEV-A copy's `rec.pain.onset_date` after its date of
  service, call `render_facts(case, None, ["rec.pain.onset_date"])`, and check the
  last fact says "not computable … is after …" with no week count.
- `npm --prefix frontend run lint` and `build` still pass (no frontend change expected).


<!-- blueprint:completion {"schemaVersion":2,"specBytes":3363,"specSha256":"e93bc2998224513fc434bbd62795aece72db3414b73cf26073f4af24f0baff5c","branch":"refs/heads/fix/reversed-dates-render-a-false-week-count","head":"75bc6108d2b4ef9d9d43e3dc62cd6ac09b395b0c","baseRef":"refs/heads/master","baseCommit":"75bc6108d2b4ef9d9d43e3dc62cd6ac09b395b0c","sourceTree":"96dad46d443f8b532ca79e3178385e4ef2759a20","landing":"local-merge","absentOptional":[]} -->

## Findings

### reversed-dates-render-a-false-week-count/F-34 [P2] closed - Reversed dates render a false week count

**File:** backend/facts.py:61
**Found:** 2026-12-07 by /audit (scope: backend)
**Why it matters:** duration_text(-7) returns '-7 days, twenty weeks'. The duration calculation accepts reversed dates and a negative index selects a positive word from NUMBER_WORDS.
**Suggested fix:** Detect reversed intervals when deriving them and return an explicit inconsistent-date result for rendering.
**Resolution:** Fixed on fix/reversed-dates-render-a-false-week-count: derived() returns null with `reversed` for onset after date of service or a care entry ending before it starts; facts render it as not computable; duration_text refuses negatives. Closed 2026-12-07 by /audit (scope: current): re-reviewed backend/facts.py and backend/decision_context.py. Reversed pain and care intervals now derive as null with `reversed` and render as not computable; duration_text raises on a negative count; all 15 seeded cases derive unchanged (none reversed); 292 passed, 20 skipped.

## Try it now

Run or do:

```
.venv/Scripts/python -c "import json; from backend.decision_context import load_case; from backend.facts import render_facts; c=json.loads(json.dumps(load_case('DEV-A'))); c['record']['rec.pain.onset_date']['value']='2026-09-08'; print(render_facts(c, None, ['rec.pain.onset_date'])[-1]['text'])"
```

Expected:

```
Pain duration on the date of service 2026-09-01: not computable, Pain onset date 2026-09-08 is after Date of service 2026-09-01.
```

This proves: an onset date after the date of service is reported as inconsistent.
Before the fix, the same input printed `-7 days, twenty weeks`.
