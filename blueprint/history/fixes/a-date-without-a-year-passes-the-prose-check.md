# Fix: A date without a year passes the prose check

**Type:** Fix
**Status:** verified
**Branch:** fix/a-date-without-a-year-passes-the-prose-check
**Fixes:** F-18, F-19 (folded in: same file, same class of escape)

## The problem

KICKOFF.md's hard rule: every number, date or duration in the model's prose must
appear among the cited stored values. In `backend/prose_check.py`, `_US` (line 41)
and `_LONG` (line 42) only match dates that include a year. A yearless date like
"June 8" or "8/1" falls through to `_NUMBER` and gets checked as the bare numbers
8 and 1, which a cited baseline score or count often supplies.

Reproduced on DEV-A citing `L39240.CI.1.c` with `rec.conservative_care`,
`rec.pain.onset_date`, `claim.date_of_service` and `rec.pain.baseline_scale`:
"Pain began on June 8." and "Pain started 8/1." both pass, but the real onset is
2026-06-15.

**Constraint found while specifying:** stored values contain slash ratios such as
"NRS 8/10 at discharge" and "strength 4/5" (DEV-A and most held-out cases). The
same extractor runs on both sides, so a yearless `M/D` token must not break prose
that restates those ratios, whether it writes "8/10" or "8 out of 10".

**F-19, the same hole for durations.** `_DURATION` (line 47) reads only a whole
quantity before a unit. "one and a half months", "half a month", "a fortnight",
"a few weeks", "several months" and "1.5 months" produce no duration token (or, for
"1.5 months", the wrong one: 5 months), and "six weeks and a half" is read as
"six weeks" alone. Each passes on the F-18 citation, the same class as the brief's
"six weeks" to "six months" regression. No stored case, policy text or saved run
uses any of these phrases today (checked with a search over `data/` and
`var/runs/`).

## The fix

All changes stay in `backend/prose_check.py`. No new module or configuration.

- **One yearless token.** A month-day with no year becomes `("date", "--MM-DD")`
  (the ISO 8601 form for a date with no year). "June 8", "Jun. 8", "June 8th" and
  "6/8" all produce the same token. Invalid month-days ("2/30", "13/4") are not
  dates and fall through to numbers, as now.
- **`_LONG`:** make `,? (\d{4})` optional and allow an ordinal suffix
  (`st|nd|rd|th`). With a year, it behaves exactly as now.
- **New yearless slash pattern:** `\b(\d{1,2})/(\d{1,2})\b(?!/\d)`, run after the
  full `_US`, so "8/1/2026" is still read whole. A two-digit-year form like
  "8/1/26" stays as it reads today: out of scope.
- **`allowed_values`:**
  - For every full `date` token it allows, also allow that date's `--MM-DD`, so
    a cited 2026-06-15 permits "June 15" and "6/15".
  - For every yearless slash pair in the cited text, also allow its two numbers,
    so a stored "8/10" still permits "8 out of 10".
  - A prose "8/10" passes when the cited text contains "8/10", as it does today
    through the numbers.
- **Must not break:** the stored DEV-A and DEV-B prose, the rendered facts passing
  their own check, the slash ratios above, and every existing test in
  `tests/test_prose_check.py`.

- **F-19: inexact durations are one blocking token.** Add `_VAGUE_DURATION`, run in
  `extract` before `_durations` so it consumes the whole phrase first. A match
  becomes `("duration", ("inexact", <phrase lowercased, whitespace collapsed>))`.
  `allowed_values` gains nothing new, so the token passes only when a cited stored
  value contains the same phrase, and today none does. It matches:
  - a fraction with a unit: "half a month", "a half month", "a quarter year",
    "one and a half months", "1 and a half months";
  - a whole duration with a trailing fraction: "six weeks and a half",
    "a month and a quarter";
  - a vague quantifier before a unit: `couple (of)?|dozen|several|few|many|multiple|some`,
    with an optional leading "a" ("a few days", "a couple of weeks", "some months");
  - a decimal before a unit: "1.5 months", "2.5 weeks";
  - `fortnights?` on its own.
  Units are the ones `_DURATION` knows (`minute|hour|day|week|month|year`, plural
  optional). Keep the pattern free of nested repeats so it cannot backtrack badly
  (see F-20).
- **Must not break (F-19):** "twice a day", "a day-to-day basis", "a month-long
  course", "the first quarter of the year", "half of the visits", "a few of the
  sessions" and the stored DEV-A and DEV-B prose all stay as they read today.

Known limit (not in scope): a day written in words ("June eighth") is still not
read as a date. Note it in the module docstring or leave it for a later finding.

## Build steps

1. [x] **Yearless dates are tokens.** Change `_LONG`, add the yearless slash pattern
   and its `extract` step, and extend `allowed_values` as described. Add tests to
   `tests/test_prose_check.py`:
   - "Pain began on June 8." and "Pain started 8/1." are blocked with kind
     `date` on the F-18 citation.
   - "June 15", "Jun 15th" and "6/15" pass when 2026-06-15 is cited.
   - "NRS 8/10" and "8 out of 10" pass when the stored "8/10" outcome is cited.
   - "8/1/2026" is still one full date.
   - "2/30" is not a date.

   **Done when:** the new tests pass and the full suite passes.

2. [x] **Inexact durations block (F-19).** Add `_VAGUE_DURATION` and its `extract`
   step as described. Add tests to `tests/test_prose_check.py`:
   - "one and a half months", "half a month", "six weeks and a half",
     "a fortnight", "a few weeks", "several months", "a couple of weeks" and
     "1.5 months" are each blocked with kind `duration` on the F-18 citation.
   - "six weeks and a half" yields one inexact token, not a six-week duration.
   - The must-not-break phrases above produce no `inexact` token.
   - A stored value containing "several months", when cited, lets the same
     phrase pass (the same extractor runs on both sides).

   **Done when:** the new tests pass and the full suite passes.

3. [x] **A cited ratio is not a cited date (F-18 repair).** The audit found that
   `allowed_values` turns a cited slash ratio into an allowed yearless date: DEV-A's
   "NRS 8/10 at discharge" lets "Pain began August 10." pass on the F-18 citation.
   In `allowed_values`, drop yearless `date` tokens whose written form is a slash
   pair, and record each cited slash pair as `("ratio", (month, day))` instead. In
   `check`, a prose slash pair passes when its `("ratio", ...)` is allowed. Yearless
   dates are then allowed only from cited full dates and written month-day forms.
   Add tests:
   - "Pain began August 10." and "Pain began on Aug 10th." are blocked with kind
     `date` on the F-18 citation; "April 5" is blocked when "strength 4/5" is cited.
   - "NRS 8/10" and "8 out of 10" still pass when the stored "8/10" is cited.
   - "June 15" and "6/15" still pass when 2026-06-15 is cited.

   **Done when:** the new tests pass and the full suite passes.

## Verify

- `.venv/Scripts/python -m pytest tests/test_prose_check.py` then the full
  `.venv/Scripts/python -m pytest`.
- The two F-18 repro sentences return `passed: False` with a `date` mismatch.
- "Pain began August 10." returns `passed: False` with a `date` mismatch on the F-18
  citation.
- Each F-19 phrase returns `passed: False` with a `duration` mismatch on the same
  citation.
- `.venv/Scripts/python .claude/skills/narrate/assemble.py --check-stale`, then
  refresh any walkthrough it lists.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":7317,"specSha256":"7c838df531d7a372235b3859ccf094190c473feb73da7f76bccf7cdf4430ddb3","branch":"refs/heads/fix/a-date-without-a-year-passes-the-prose-check","head":"8c1a707cd382828b1c500a700e0e53e6649df0ef","baseRef":"refs/heads/master","baseCommit":"8c1a707cd382828b1c500a700e0e53e6649df0ef","sourceTree":"c49b8254718d16d6c6c95c56873cdc8f7f0bc865","landing":"local-merge","absentOptional":[]} -->

## Findings

### a-date-without-a-year-passes-the-prose-check/F-08 [P2] closed - The CI.6 summary omits the 14-day repeat pathway

**File:** data/policy/L39240_R5_JF.json:224
**Found:** 2026-12-05 by external review of features 1-5
**Why it matters:** The reviewer-facing summary of `L39240.CI.6` says a repeat ESI needs 50% improvement for 3 months, but the verbatim text also allows a repeat after 14 days, with a different approach, when the first injection failed and the rationale is documented. Code renders the summary as a fact sentence, so a case relying on the 14-day pathway would show a criterion that seems to contradict the recommendation.
**Suggested fix:** Rewrite the summary to name both pathways; the seed-data tests keep the verbatim text unchanged.
**Resolution:** Fixed 2026-12-07, test-first. Rewrote only the `summary` of `L39240.CI.6` in `data/policy/L39240_R5_JF.json` to name both pathways (50% improvement for 3 months, or a repeat after 14 days with a different approach, level or medication and the rationale documented); the verbatim `text` is unchanged. The summary is display-only (criterion fact, gather question, prose-check allowed values); the model input does not include it, so dev-pair runs are unaffected. Every value the extractor finds in the new summary also appears in the verbatim text. Test: `test_ci6_fact_names_both_repeat_pathways`; full suite 233 passed, 15 skipped. A database loaded earlier still holds the old summary until `scripts/load_db.py` is rerun. Awaiting `/audit` to close. Closed 2026-12-08 by /audit (scope: full; all lenses): the `L39240.CI.6` summary names both repeat pathways (50% improvement for 3 months, or a repeat after 14 days with a different approach, level or medication and the rationale documented); the verbatim `text` is unchanged and tests/test_seed_data.py passes. A separate, older omission in the same summary is F-21.

### a-date-without-a-year-passes-the-prose-check/F-15 [P3] closed - Repeat-script tests load the real project .env into the test process

**File:** tests/test_repeat_script.py:47
**Found:** 2026-12-05 by /audit (scope: current; lens: tests; independent review)
**Why it matters:** `_run` calls `scripts.repeat.main`, which calls `load_env()` with its default path (the project-root `.env`). In a checkout that has a `.env` (the main checkout holds an API key and the daily cap), every test after these leaks those variables in `os.environ` for the rest of the pytest session. No live call is reachable today, because every `call_model` test injects a fake client or patches `anthropic.Anthropic`, but the suite's "no live API calls" guarantee now depends on that discipline, and env-sensitive tests can pass or fail depending on whether a developer's `.env` exists and on test order. Not seen in this worktree, which has no `.env`.
**Suggested fix:** In `_run`, `monkeypatch.setattr("scripts.repeat.load_env", lambda: None)` (or give `main` an `env_path` seam and point it at a missing file). No current requirement is lost.
**Resolution:** Fixed on `fix/repeat-cap-wording-and-test-env`: an autouse fixture in `tests/test_repeat_script.py` replaces `scripts.repeat.load_env` with a no-op; `test_a_run_leaves_the_environment_unchanged` checks `os.environ` is unchanged after a run. `scripts/repeat.py` still loads `.env` for the CLI. Closed 2026-12-08 by /audit (scope: full; all lenses): the autouse fixture at tests/test_repeat_script.py:46 makes `scripts.repeat.load_env` a no-op, `test_a_run_leaves_the_environment_unchanged` checks `os.environ`, and no other test in the scripts/db/api area loads the real `.env`. tests/test_repeat_script.py passes.

### a-date-without-a-year-passes-the-prose-check/F-18 [P1] closed - A date without a year passes the prose check

**File:** backend/prose_check.py:41
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** KICKOFF.md's hard rule is that any number, date or duration in the model's prose must appear among the cited stored values. `_US` and `_LONG` match only dates with a year, so "June 8" and "8/1" fall through to `_NUMBER` and are checked as bare numbers. Reproduced on DEV-A citing `L39240.CI.1.c` with `rec.conservative_care`, `rec.pain.onset_date`, `claim.date_of_service` and `rec.pain.baseline_scale`: "Pain began on June 8." and "Pain started 8/1." both pass, while the real onset is 2026-06-15 ("June 9" is blocked only because no cited value is 9).
**Suggested fix:** Make the year optional in `_LONG` and `_US`; emit a month-day token for a yearless match and let `allowed_values` add month-day tokens from the allowed dates. Add tests for "June 8" and "8/1" being blocked and for a cited month-day passing.
**Resolution:** Re-audited 2026-12-08 (scope: current; all lenses): not closed. The yearless-date token works and both original repro sentences are now blocked, but the same defect remains through cited slash ratios. `allowed_values` runs `_MONTH_DAY` over the cited text, so the stored "NRS 8/10 at discharge" (DEV-A `rec.conservative_care`) becomes an allowed `--08-10` date. On the F-18 citation "Pain began August 10." and "Pain began on Aug 10th." pass, while the real onset is 2026-06-15; "strength 4/5" would likewise allow "April 5". 14 case files contain such slash pairs. Suggested repair: keep a cited slash pair from becoming an allowed date (for example allow yearless dates only from cited full dates and written month-day forms, and let a prose slash pair pass when the identical pair appears in the cited text), with tests for "August 10" blocked and "8/10" and "8 out of 10" still passing.
Repaired 2026-12-08 (spec step 3): `allowed_values` keeps a cited slash pair as `("ratio", (m, d))` instead of an allowed yearless date, and `check` lets a prose slash pair pass when the same pair is cited. "August 10" and "April 5" now block; "8/10", "8 out of 10", "June 15" and "6/15" still pass. Tests in tests/test_prose_check.py.
Closed by /audit 2026-12-08 (scope: current; all lenses): "August 10", "Aug 10th", "April 5", "10/8" and an uncited "7/10" block on DEV-A; "8/10", "08/10", "4/5", "8 out of 10", "June 15", "6/15" and a cited "8/17" pass. Every slash pair in the 15 case files is a ratio (4/5, 7/10, 8/10), so no cited yearless date is lost. Rendered facts pass their own check for all 15 cases across all 12 criteria (180 combinations). `review.py` is the only caller and passes the allowed set straight to `check`.

### a-date-without-a-year-passes-the-prose-check/F-19 [P1] closed - Fractions and idiom durations escape the prose check

**File:** backend/prose_check.py:43
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** The duration grammar knows only whole number words and digits, so "one and a half months", "a fortnight" and "several months" produce no token and pass, and "six weeks and a half" passes because only "six weeks" is extracted (reproduced on the same DEV-A citation as F-18). This is the same class as the brief's "six weeks" to "six months" regression: the prose can state a duration the record does not support.
**Suggested fix:** Block a duration word the grammar did not consume: for example a token that always fails for `half|quarter|fortnight|couple|dozen|several|few` next to a time unit, or fail on any time-unit word left after `_durations` runs. Add tests for each phrase.
**Resolution:** `_VAGUE_DURATION` in backend/prose_check.py reads a fraction, trailing fraction, vague quantifier, decimal or fortnight with its unit as one `("duration", ("inexact", phrase))` token, before `_DURATION`; it passes only when a cited stored value says the same phrase. Tests in tests/test_prose_check.py. Closed by /audit 2026-12-08 (scope: current; all lenses): all eight listed phrases block, and probes "six-and-a-half weeks", "6 1/2 weeks", "half a dozen weeks", "a half-month", "the past few months" and "6.0 weeks" also block; ordinary phrases are unaffected; adversarial 8,000-word inputs extract in under 0.1 s.

## Try it now

From the project root, run:

```
.venv/Scripts/python -c "from backend.decision_context import load_case, load_policy; from backend.prose_check import allowed_values, check; c=next(x for x in load_policy() if x['criterion_id']=='L39240.CI.1.c'); a=allowed_values(load_case('DEV-A'), c, ['rec.conservative_care','rec.pain.onset_date','claim.date_of_service','rec.pain.baseline_scale']); [print(check({'prose': t}, a)['passed'], t) for t in ['Pain began on June 8.', 'Pain began August 10.', 'Physical therapy lasted six weeks and a half.', 'Pain began on June 15.', 'Pain was 8/10 at discharge.']]"
```

Expected: `False` for June 8, August 10 and six weeks and a half; `True` for June 15 and 8/10.
