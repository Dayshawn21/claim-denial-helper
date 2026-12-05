# Feature: Repeatability check

**From build-plan:** feature 6
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/repeatability-check`

## Goal

Show that the decision call from feature 4 is stable, not a lucky draw. Run each
dev case (DEV-A, DEV-B) 5 times on the same prompt and effort, and pass only when
all 5 runs of each case agree on the decision. KICKOFF: "5 runs of each paired
case must agree on the decision."

## In scope

- A pure summary function that takes a case's runs and its label and says whether
  they agree, with counts.
- A script that makes the runs through the existing `decide()` path, saves each one
  with the existing `save_run()`, prints a short table, writes one summary file,
  and exits 0 only when both cases pass.
- One live round of 10 calls (5 per case), only with your approval.

## Out of scope

- Prompt changes. If the live round fails, report it and stop; tuning is a
  separate `/fix` on the dev pair.
- Held-out cases (the script runs only DEV-A and DEV-B, and `load_case` refuses
  held-out ids anyway).
- Postgres, the API, the review screen, the held-out eval (features 7 to 9).
- Parallel or batched API calls. Runs go one after another.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then produce one review packet.
`workflow.checkpointCommits` is `disabled`, so no per-step commits. `/complete`
makes the final feature commit.

## Build steps

- [x] **Step 1 - Agreement summary** - add `backend/repeatability.py` with
  `summarize(case_id, runs, label) -> dict`. `runs` are `Decision` dicts from
  `decide()`. Rules:
  - The decision of a run is the pair `(action, criterion_id)`. Field ids and prose
    are reported but do not gate (citing one extra field is not a different
    decision).
  - A run with `outcome != "decided"` counts as a miss and is listed with its
    `reason`.
  - `agreed` is true when there are exactly the required number of runs (default
    5), every run is `decided`, and every run has the same decision.
  - `matches_label` is true when the agreed decision equals the label's
    `(expected_action, expected_criterion_id)`.
  - `passed = agreed and matches_label`.
  - Also return the per-decision counts (e.g. `{"appeal / L39240.CI.1.c": 5}`),
    the count of runs whose field ids include every `expected_field_ids` entry,
    the sum of priced calls as `cost_usd`, and `unpriced_calls`: runs the API
    answered (`call.response_model` set) with no price. When it is above zero the
    cost is reported as a subtotal.
  *Done when:* `tests/test_repeatability.py` covers 5 agreeing runs that match the
  label (pass), 4+1 split on action (fail), same action but a different criterion in
  one run (fail), one `no_decision` run (fail, reason listed), 5 agreeing runs on
  the wrong action (agreed true, passed false), fewer than 5 runs (fail), and
  field-id differences alone (pass), an answered call with no price (counted as
  unpriced) and a cap-blocked call (not unpriced); full pytest passes.

- [x] **Step 2 - Repeat script** - add `scripts/repeat.py`:
  `python scripts/repeat.py [--effort high]`. The round is always exactly 5 runs
  each of DEV-A and DEV-B; there is no `--runs` or `--cases` option, so no shorter
  round can report a pass (review revision, 2026-12-04).
  - Loads env, then for each case calls `decide()` 5 times in sequence and
    saves every run with `scripts.decide.save_run` (so each lands in `var/runs/`
    with prompt hash, model, effort, cost).
  - If a run comes back blocked by the spend cap (the logged call entry has
    `outcome == "blocked_by_cap"`; never a text search of `reason`), stop making
    calls, summarize what exists, and exit 1. No retries on any outcome.
  - Prints one line per case: decision counts, agreed, matches label, field-id
    coverage, cost (`cost_usd subtotal=... (N unpriced)` when any call is
    unpriced); then the run file paths and any miss reasons.
  - Writes one summary JSON to `var/repeatability/DEV-A_DEV-B-<UTC stamp>.json`
    (opened with `"x"` like `save_run`, `-2` suffix on collision) holding the
    summaries, `prompt_sha256`, effort, runs per case, and the run paths.
  - Exit 0 when every case passed, 1 otherwise, 2 on an unknown option (argparse).
  - Add the command to `AGENTS.md` Commands as costing money and approval-only.
  *Done when:* `tests/test_repeat_script.py`, with a fake `call` injected (no live
  API), shows 5+5 agreeing runs exit 0 and write 10 run files plus one summary; a
  disagreeing fake exits 1; a cap block on the sixth call keeps DEV-A's five runs,
  records DEV-B's blocked attempt, writes the partial summary and exits 1; a reason
  that merely mentions the cap does not stop the round; an unpriced call prints a
  subtotal; `--runs` and `--cases` are rejected without a call. Full pytest passes.

- [x] **Step 3 - Live round (needs your yes)** - run
  `scripts/repeat.py` once with defaults: 10 live calls at effort `high`. Feature 4
  cost $0.0777 for one call per case, so expect about $0.40. Requires
  `CDH_DAILY_SPEND_CAP_USD` set with room for it: each call reserves its worst-case
  output cost ($0.32 at `max_tokens` 16000) on top of spend so far, so the cap must
  be at least today's spend + about $0.40 + $0.32 or the round stops early. One
  round only; no prompt edits.
  *Done when:* the round finishes and its result is recorded here as observed: per
  case decision counts, pass or fail, total cost, and the summary file path. A fail
  is recorded honestly and the feature stops for your call, not retried.
  *Result (2026-12-05 UTC, approved in chat):* one round, 10 live calls at effort
  `high`, exit 0. DEV-A `appeal / L39240.CI.1.c` x5, DEV-B `gather / L39240.CI.1.c`
  x5; both agreed and matched the label; field coverage 5/5 each. Every call answered
  by `claude-opus-5-5`, no fallback, all priced. Each review passed the prose check
  (DEV-A `appeal_draft`, DEV-B `documentation_question`). Cost $0.2193 + $0.16046 =
  $0.37976. `prompt_sha256` matches the committed prompt. Summary:
  `var/repeatability/DEV-A_DEV-B-20261205T042342Z.json`; runs
  `var/runs/DEV-A-20261205T0423{42,52}Z.json`, `...042401Z`, `...042411Z`,
  `...042422Z`, `var/runs/DEV-B-20261205T0424{32,37,42,47,52}Z.json`. Run from this
  worktree with the main checkout's `.env` and `CDH_CALL_LOG` pointed at the main
  checkout's `var/model_calls.jsonl` (cap $5.00, $0.0777 spent before the round).

## Files / areas

- New: `backend/repeatability.py`, `scripts/repeat.py`,
  `tests/test_repeatability.py`, `tests/test_repeat_script.py`.
- Edit: `AGENTS.md` (Commands).
- Reused unchanged: `backend/decision.py` (`decide`), `backend/decision_context.py`
  (`load_case`), `scripts/decide.py` (`save_run`), `backend/llm.py`.
- Output (git-ignored via `var/`): `var/runs/*.json`, `var/repeatability/*.json`,
  `var/model_calls.jsonl`.

## Data / contracts

Summary per case (also the shape inside the summary file):

```json
{
  "case_id": "DEV-A",
  "runs_required": 5,
  "runs": 5,
  "decided": 5,
  "decisions": {"appeal / L39240.CI.1.c": 5},
  "agreed": true,
  "expected": "appeal / L39240.CI.1.c",
  "matches_label": true,
  "field_coverage": 5,
  "misses": [],
  "cost_usd": 0.23,
  "unpriced_calls": 0,
  "passed": true
}
```

`misses` holds `{"index": n, "reason": "..."}` for runs that were not decided.
A `null` criterion renders as `none` in the decision key. Summary file top level:
`{"ts", "effort", "prompt_sha256", "runs_per_case", "cases": [summary...],
"run_paths": [...], "passed"}`. These are local files, not an API; feature 7 may
read them but owns its own schema.

## Testing

pytest is configured. Steps 1 and 2 ship passing tests that inject a fake `call`
into `decide()` (its existing seam), so no test reaches the API. Step 3 is the only
live evidence and runs only with your approval.

## Notes for the AI

- Read `backend/decision.py`, `scripts/decide.py` and `tests/test_decide_script.py`
  first; reuse their seams (`call=`, `now=`, `runs_dir=`) instead of new ones.
- Give the script a `main(argv, *, call=call_model, now_fn=..., runs_dir=...,
  out_dir=...)` shape so tests can drive it; the only CLI option is `--effort`.
- Use a distinct `now` per run (`now_fn()` each time) so log entries and run stamps
  are real; `save_run` already handles same-second collisions.
- Do not touch `backend/prompts/decision.md`, the cases, labels or schema enums.
- This worktree has no `.venv`; the main checkout's `../../../.venv` ran the
  baseline (181 passed). Use whichever exists.
- Decision = `(action, criterion_id)` was approved at spec review.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":8775,"specSha256":"4ed6fe335afb7da97c78667617e336bb37024b99bfeb9004355eb00f8a7d38e5","branch":"refs/heads/feature/repeatability-check","head":"ab17993361fa815caa23128139bbdc045dbe9e1f","baseRef":"refs/heads/master","baseCommit":"f0f1ea0a538059385f8e07a87a4cf1ecdc394f0b","sourceTree":"942e7e32a63f59f6b78159f25f18f52a69201c2f","landing":"local-merge","absentOptional":[]} -->

## Findings

### 6/F-11 [P2] closed - Two runs in the same second overwrite each other

**File:** scripts/decide.py:34
**Found:** 2026-12-05 by external review of features 1-5 (reproduced locally)
**Why it matters:** The saved-run filename has one-second precision and `write_text` replaces an existing file. Two saves for the same case in the same UTC second left one file holding only the second result, losing replay evidence. Feature 6 will run each case five times in a row.
**Suggested fix:** Use a unique filename (add microseconds or a counter) and open the file exclusively (`"x"` mode). Add a test that saves twice in the same second.
**Resolution:** Fixed on `fix/same-second-runs-overwrite-each-other`: `save_run` opens the file with `"x"` and adds `-2`, `-3`, ... when the name is taken, so a saved run is never replaced. Test in `tests/test_decide_script.py`. Closed 2026-12-05 by independent /audit (scope: current; all lenses) of feature 6: re-read `save_run` (`"x"` open plus `-N` suffix, no overwrite path) and `test_same_second_runs_get_separate_files`; `scripts/repeat.py` saves every run through it, and the live round left 10 distinct run files in `var/runs/`. No new defect found in the repair.

## Independent review

**Status:** passed
**Target commit:** ab17993361fa815caa23128139bbdc045dbe9e1f
**Base commit:** f0f1ea0a538059385f8e07a87a4cf1ecdc394f0b
**Base ref:** refs/heads/master
**Spec hash:** 4ed6fe335afb7da97c78667617e336bb37024b99bfeb9004355eb00f8a7d38e5
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-05T04:29:33Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-05T04:31:12Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `f0f1ea0a538059385f8e07a87a4cf1ecdc394f0b..ab17993361fa815caa23128139bbdc045dbe9e1f` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD`, `git merge-base refs/heads/master HEAD`, `git status --porcelain --untracked-files=all`, `sha256sum blueprint/context/current-feature.md`: pass (HEAD equals target, merge base equals base, only `blueprint/context/review.md` modified, spec hash matches; spec is tracked, so no snapshot applies)
- `../../../.venv/Scripts/python.exe -m pytest -q`: pass (198 passed)
- Lint, typecheck, build, security and performance commands: unavailable (none declared in AGENTS.md)

### Evidence

- Reviewed the full `f0f1ea0..ab17993` delta: `backend/repeatability.py`, `scripts/repeat.py`, `tests/test_repeatability.py`, `tests/test_repeat_script.py`, `AGENTS.md`, and the spec; plus the reused callers `backend/decision.py`, `scripts/decide.py` (`save_run`), `backend/llm.py`, `backend/env.py`, and `tests/test_llm.py` for isolation.
- Cap-stop detection reads `call["outcome"] == "blocked_by_cap"`, which `llm._finish` sets on every real log entry; no text search of `reason`. argparse exposes only `--effort` (choices `EFFORTS`).
- Summary logic matches every rule in spec Step 1; all Step 1 and Step 2 "done when" cases have tests.
- Live evidence read from git-ignored `var/`: `var/repeatability/DEV-A_DEV-B-20261205T042342Z.json` passed; 10 run files, all `decided`, served by `claude-opus-5-5`, `fallback_used` false, all priced, effort `high`, `prompt_sha256` bebaeaf3... equals the committed `backend/prompts/decision.md`; reviews `appeal_draft` (DEV-A) and `documentation_question` (DEV-B). Case costs 0.2193 and 0.16046 match the spec record.
- No live API call was made during this review.

### Findings

- F-14 [P3] open: AGENTS.md understates the spend cap a full repeat round needs
- F-15 [P3] open: repeat-script tests load the real project `.env` into the test process
- F-11 [P2] moved from fixed to closed (re-reviewed `save_run`; repeat script relies on it)

### Remaining risk

- No lint, typecheck, build, security or performance command is declared, so those signals were not run.
- An unexpected exception mid-round (for example a non-credential `TypeError` from the SDK or a disk write error) leaves saved runs but no summary file; not required by the spec.
- `run_paths` in the summary file use the host OS path separator (backslashes on Windows); feature 7 must normalize if it reads them.
- Repeatability rests on one live round of 5+5 runs; it shows agreement on that day's model and prompt, not a guarantee.
- Reviewer context is declared, not cryptographically provable.

## Try it now

Run (PowerShell, from the project root; no API call is made):

```powershell
.venv/Scripts/python scripts/repeat.py --help
```

```powershell
.venv/Scripts/python scripts/repeat.py --runs 1
```

Expected:

- `--help` lists only `--effort {low,medium,high,xhigh,max}`.
- `--runs 1` is rejected by argparse (`unrecognized arguments`) and exits 2, before any call.
- `.venv/Scripts/python -m pytest -q tests/test_repeatability.py tests/test_repeat_script.py` passes with fake calls only.

Without arguments the script makes 10 real paid calls (about $0.40); run it only with approval.
