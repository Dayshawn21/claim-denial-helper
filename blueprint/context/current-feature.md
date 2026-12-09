# Feature: Held-out eval

**From build-plan:** feature 9
**Build attempt:** 1
**Branch:** feature/held-out-eval
**Status:** verified (steps 1-4 by /check on 2026-12-08; live run done 2026-12-09)

## Goal

Run the decision call once on each of the 13 held-out cases (HO-01..HO-13) with
one pytest command, and write a committed markdown results table that reports two
counts out of 13, "expected action chosen" and "expected evidence cited", plus
one line for each miss. These numbers fill the résumé bullet and the README table
(Feature 11).

## In scope

- Let the decision call load held-out cases, but only for the eval. `scripts/decide.py`
  and `scripts/repeat.py` keep refusing them.
- Pure scoring and table rendering in a new `backend/heldout_eval.py`.
- A preflight check that runs before any model call and refuses to start the eval
  when it would run a second time, when the prompt is not the one that passed the
  repeatability check, or when the spend cap could stop the run partway.
- One opt-in live pytest command, skipped in the default test run.
- One live run, with the user's approval, producing `eval/heldout-results.md`.
- The Commands section of `AGENTS.md` names the new command and its cost.

## Out of scope

- Changing the decision prompt, `MAX_TOKENS`, effort, or any held-out case
  (held-out cases are locked: never edited or used for tuning).
- Scoring the review outcome (draft, question, prose-check block). The eval scores
  the decision. Saved runs keep the review for Feature 10.
- README edits and the résumé bullet (Feature 11), the replay UI (Feature 10).
- Rerunning after misses. A miss is reported, not fixed.
- Writing anything to Postgres. The saved runs reach the database through the
  existing `scripts/load_db.py` when the user chooses.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then review the feature as a
whole in `/check`. `workflow.checkpointCommits` is `disabled`: no commits between
steps. `/complete` makes the single feature commit and opens the pull request.
The live run ("After review") costs money and runs only after the user says yes in chat.

## Build steps

- [x] **1. Held-out loading behind an explicit split.**
  `backend/decision_context.py`: `load_case(case_id, *, split="dev")` reads
  `data/cases/dev/` or `data/cases/heldout/` and keeps the existing checks (id
  pattern, exact case-sensitive id, matching `split` field); any other split value
  raises `ValueError`. `backend/decision.py`: `decide(..., split="dev")` passes it
  through. `scripts/decide.py`: `save_run(..., split="dev")` uses it to load the
  case for `build_review`. No CLI flag is added.
  Done when: existing tests pass unchanged; new tests show `load_case("HO-01",
  split="heldout")` loads, `load_case("HO-01")` and `load_case("DEV-A",
  split="heldout")` raise, `scripts/decide.py HO-01` still exits 2 without a call,
  and the model input built for every held-out case contains no `label` key and
  none of its label `note` text. (Three test stubs that replace `load_case` now
  accept the `split` keyword; no assertion changed.)

- [x] **2. Scoring and the results table (pure).** `backend/heldout_eval.py`:
  - `HELDOUT_IDS`: exactly `HO-01`..`HO-13`, in order (fixed, not discovered).
  - `score(run, label)`: `action_ok` = decided and `action == expected_action`;
    `evidence_ok` = decided, `criterion_id == expected_criterion_id` (both may be
    null, as in HO-09), and every `expected_field_ids` entry is among the cited
    field ids (extra cited fields are allowed, as in the repeatability check).
    The two counts are independent. A `no_decision` misses both.
  - `miss_line(case_id, run, label)`: one line, built from stored values only:
    expected action / criterion vs. what came back, the missing expected field
    ids, or the no-decision reason; then the label's `note`.
  - `render_markdown(results, meta)`: a header (run date UTC, response model,
    effort, prompt sha256, total cost and any unpriced calls), one table row per
    case (case, expected action, chosen action, action ok, expected criterion,
    cited criterion, evidence ok), the lines "Expected action chosen: X of 13" and
    "Expected evidence cited: Z of 13", then a "Misses" list with one line per case
    that missed either count, or "None." Table cells escape `|` and newlines.
  Done when: unit tests cover a full match, action-only and evidence-only misses,
  a missing expected field, extra cited fields, the null criterion case, a
  no-decision run, the counts, and cell escaping.

- [x] **3. Preflight and the run loop, with fakes.** In `backend/heldout_eval.py`:
  - `preflight(...)` returns a list of reasons the eval may not start, checked
    before any model call:
    0. The start marker `var/heldout-eval.started` exists (the eval already started).
    1. `eval/heldout-results.md` already exists (the eval runs once).
    2. A saved run for any `HO-*` case already exists in the runs folder.
    3. No repeatability summary under `var/repeatability/` has `passed: true` with
       the current `prompt_sha256` of `backend/prompts/decision.md` and the eval's
       effort (`high`).
    4. Today's spend plus the sum of the 13 per-call worst cases (computed the way
       `llm.py` reserves them: request bytes and `MAX_TOKENS`, priced by
       `pricing.max_call_cost`) exceeds `CDH_DAILY_SPEND_CAP_USD`, or the cap is
       unset, or the call log has an unpriced call today. The reason names the
       cap needed.
    5. The files in `data/cases/heldout/` are not exactly `HO-01`..`HO-13`; the
       reason names the missing and unexpected ids, and the cap is not priced.
  - `run_eval(*, call, now_fn, runs_dir, results_path, repeat_dir, log_path)`:
    runs preflight, then atomically creates the start marker (exclusive create;
    a launch that loses the race refuses without a call), then passes `log_path`
    to every model call so the run spends against the log preflight priced, then
    decides each case in `HELDOUT_IDS` order with
    `split="heldout"`, effort `high`, saving every run through `save_run` (so they
    import with `load_db.py` like any saved run). If a call comes back
    `blocked_by_cap` it stops at once, writes no results file, and reports the
    cases already run. Otherwise it writes the results file with `open("x")` and
    returns the counts. Every other outcome (refusal, truncation, API error,
    invalid output) is a scored miss, not a stop.
  Done when: tests with a fake `call` (as in `tests/test_repeat_script.py`) show
  each preflight refusal makes no call; a full fake run writes 13 runs and a table
  with the right counts and miss lines; a cap block mid-run writes no results file;
  and the real cap arithmetic refuses at $5.00 with today's spend and accepts once
  the cap covers spend plus the worst case.

- [x] **4. The one pytest command.** `tests/conftest.py` adds the
  `--run-heldout-eval` option. `tests/test_heldout_live.py` holds one test that is
  skipped unless that option is given; it loads `.env`, calls `run_eval` with the
  real `call_model`, prints the counts and the results path, and passes when the
  results file was written (misses do not fail it; an honest eval reports them).
  `AGENTS.md` Commands gains:
  `.venv/Scripts/python -m pytest tests/test_heldout_live.py --run-heldout-eval -s`
  (13 live calls, run once, costs money, run only with approval).
  Done when: the default `.venv/Scripts/python -m pytest` shows the live test
  skipped and makes no call (call log unchanged), and the full Verify command
  passes.

## After review: the live run

The user chose to review the code before the one-time live run (2026-12-08), so
the run sits outside the build steps: it happens after the independent review
passes, with the user's approval for the cost and a cap that passes preflight.
The results file it writes then gets its own checkpoint and a fresh independent
review before `/complete`.

- Set `CDH_DAILY_SPEND_CAP_USD=6` in `.env` (approved by the user 2026-12-08),
  run `.venv/Scripts/python -m pytest tests/test_heldout_live.py --run-heldout-eval -s`
  once, then set the cap back to `5`. Commit `eval/heldout-results.md` with the
  feature.
  Done when: the results file exists with 13 rows, both counts and the misses
  list; the 13 saved runs are in `var/runs/`; the cost in the header matches the
  call log entries for those calls.

**Ran once on 2026-12-09 (UTC), approved by the user; the cap is back at $5.**
Expected action chosen 12 of 13; expected evidence cited 9 of 13; cost $0.4879,
equal to the 13 matching call-log entries. The results file has 13 rows, both
counts and four miss lines; the 13 runs are in `var/runs/`, and
`var/heldout-eval.started` stays so the eval cannot run again.

- **HO-03 data problem (recorded, not fixed):** in `data/cases/heldout/HO-03.json`,
  `rec.pain.onset_date` is 2026-07-20 but its source, the spine clinic intake
  note, is dated 2026-07-01. The model chose gather and named that conflict. The
  case and its score stay as they are: held-out cases are never edited, and the
  result is not rescored.
- **Evidence misses on the three correct cases (HO-10, HO-11, HO-12):** action and
  criterion matched, but each cited only the claim field to correct and not the
  supporting field the label expects. This is reported, not tuned against.

## Files / areas

- `backend/decision_context.py`, `backend/decision.py` - split parameter
- `scripts/decide.py` - `save_run` split parameter only
- `backend/heldout_eval.py` - new: ids, scoring, miss lines, markdown, preflight, run loop
- `tests/test_decision_context.py`, `tests/test_decide_script.py` - split tests
- `tests/test_heldout_eval.py` - new: offline tests with fake calls and temp paths
- `tests/conftest.py` - new: `--run-heldout-eval` option
- `tests/test_heldout_live.py` - new: the opt-in live test
- `eval/heldout-results.md` - new, written once by the live run and committed
- `AGENTS.md` - Commands entry

## Data / contracts

- `var/heldout-eval.started` (git-ignored) holds the start time. It is created
  before the first request and never removed by code, so a restart after an
  interrupted call, or a second launch, makes no call.

- Saved held-out runs use the existing `save_run` shape and file naming
  (`var/runs/HO-01-<UTC stamp>.json`), so `db.import_runs` accepts them unchanged.
- `eval/heldout-results.md` is the only committed output. It is created with
  exclusive create (`"x"`) and its existence is what makes a second run refuse.
- Scoring rules are the ones in step 2. "Y" is always 13: every held-out case
  counts, including no-decisions.
- The label is read from the case file for scoring only and is never part of the
  model input.

## Testing

- Offline: steps 1-3 add pytest tests; no live calls in the default run
  (coding standards: "The held-out eval is its own explicit command").
- Live: the "After review" run only, once, after approval. Its evidence is the results file, the
  saved runs and the call log.
- Verify: `.venv/Scripts/python -m pytest`, `npm --prefix frontend test`,
  `npm --prefix frontend run lint`, `npm --prefix frontend run build`. Baseline on
  master before this feature: 361 passed, 20 skipped; frontend 5 pass; lint and
  build clean.

## Cost of the one live run

Computed from the real held-out requests (request bytes per case, `MAX_TOKENS`
16000, Opus 5.5 at $4 / $20 per million tokens), no model call made:

- Worst case per call: $0.3847 (HO-06) to $0.3878 (HO-04), about $0.39.
- Worst case for all 13: **$5.02**.
- Likely actual cost: about $0.45-0.60 (the 2026-12-08 repeatability round cost
  $0.042 per DEV-A call and $0.030 per DEV-B call).
- Today's spend so far: $0.36 of the $5.00 cap.

**The $5.00 cap is not enough for a run that can never be cut short.** `llm.py`
checks each call on its own (spend so far + that call's worst case), so with the
likely costs all 13 calls would pass today. But if calls ran long, a later call
could be blocked and the one-time eval would stop partway. Step 3's preflight
refuses to start unless today's spend plus all 13 worst cases fits under the cap:
today that needs a cap of at least **$5.38**; on a fresh UTC day, at least $5.02.

## Notes for the AI

- Review fixes (2026-12-08, user-supplied review): the start marker closes the
  gap between a paid call and its saved run and the double-launch race; the
  exact case set stops a missing case from shrinking the denominator; the
  shared `log_path` keeps preflight and the calls on one spend log.

- Never edit `data/cases/heldout/`. Never look at a held-out result and change the
  prompt; misses go in the table.
- Effort is `high` and `MAX_TOKENS` stays 16000: the setup the repeatability round
  passed with. Preflight check 3 enforces the prompt and effort match.
- Reuse `call_log` and `pricing` for the cap arithmetic and `llm._request_bytes`
  for request size; do not copy them.
- Use temp folders and a temp call log in tests; never touch `var/` or `eval/`
  from the offline suite.
- The run loop must stay under 50 lines per function; split preflight checks out.
- Do not make the live run without a plain "yes" from the user in chat for the cost.
- After a mid-run cap block (possible only if something else spends during the
  run), preflight check 2 refuses a rerun on purpose. What to do with the partial
  runs is the user's decision; do not delete them to get past the check.

## Open questions

- **Spend cap for the run.** Preflight needs `CDH_DAILY_SPEND_CAP_USD` of at least
  $5.38 today (or $5.02 on a fresh UTC day). Recommended: set it to `6` in `.env`
  for the run and back to `5` afterwards. The alternative, lowering `MAX_TOKENS`
  to shrink the worst case, would change the setup the repeatability check passed
  and is not proposed. This does not block steps 1-4.
