# Independent Review

**Status:** passed
**Target commit:** 092a701e9a5a932c95ca37938cbabf2fa0bb52d1
**Base commit:** f6d150f9fbc07f5ff4a15ec531d2d224fdad0887
**Base ref:** origin/master
**Spec hash:** f9436b0792b5f0e99a59f4f2db89529ad6144d6bf798be43ff1409477d82125d
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-09T00:21:34Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-09T00:24:00Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

## Handoff

Review the active spec and the complete `f6d150f9fbc07f5ff4a15ec531d2d224fdad0887..092a701e9a5a932c95ca37938cbabf2fa0bb52d1` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

## Commands

- `git rev-parse HEAD`, `git merge-base origin/master HEAD`, `sha256sum blueprint/context/current-feature.md`, `git status --porcelain --untracked-files=all`: pass (target, base and spec hash match; only review.md differed)
- `.venv/Scripts/python -m pytest`: pass (407 passed, 21 skipped; the live held-out test is among the skips; no model call, call log unchanged, no `HO-*` run, marker or `eval/` created)
- `npm --prefix frontend test`: pass (5 of 5)

## Evidence

- Reviewed all 15 files in f6d150f..092a701: backend/heldout_eval.py, decision.py, decision_context.py, call_log.py, scripts/decide.py, tests (conftest, test_heldout_eval, test_heldout_live, test_decision*, test_decide_script), AGENTS.md, spec and ledger; followed callers into backend/llm.py, pricing.py, db.py and scripts/repeat.py.
- Cap arithmetic: preflight sums the 13 per-call worst cases with the same `_request_bytes`, `MAX_TOKENS` and linear `max_call_cost` that `llm.py` reserves, so with actual cost <= worst case no later per-call check can block; unpriced and unreadable logs refuse via `check_cap`.
- Held-out isolation: `scripts/decide.py` and `scripts/repeat.py` still use the default `dev` split; held-out model input is tested to carry no label or note; the live test is skipped without `--run-heldout-eval`.
- Run-once guards: marker (exclusive create before the first call), results file (`open("x")`), saved `HO-*` runs, exact HO-01..HO-13 set, repeatability prompt/effort match; each refusal is tested to make no call.
- Saved held-out runs use the existing `save_run` shape; `db.seed` loads held-out cases, so `import_runs` accepts them.

## Findings

- F-42, F-43, F-44, F-45 closed (fixes verified against 092a701).
- F-46 [P3] open: backend/heldout_eval.py imports `save_run` from `scripts.decide` (layer inversion; non-blocking).

## Remaining risk

- `npm --prefix frontend run lint` and `npm --prefix frontend run build` were not run (frontend untouched by this delta); Check was not required and was not run.
- The live run itself is unreviewed: the "After review" step writes `eval/heldout-results.md` and needs its own checkpoint and fresh review, as the spec states.
- `run_eval(case_dir=...)` changes only the case-set check; pricing and the run loop always read data/cases/heldout/. It is a test seam with no production caller.
- A `blocked_by_cap` from the call-log lock being busy (another model call running) would stop the one-time eval partway, and preflight then refuses a rerun by design; avoid running other model calls during the eval.
- The byte-count bound on input tokens and the absence of prompt caching are pre-existing `llm.py` assumptions the cap preflight relies on.
- F-41 [P3] remains `fixed` from earlier work outside this delta; it does not block.
