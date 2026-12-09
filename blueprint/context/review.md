# Independent Review

**Status:** passed
**Target commit:** 39d77a30a56642c8f132ec611089ef19b833f2ce
**Base commit:** f6d150f9fbc07f5ff4a15ec531d2d224fdad0887
**Base ref:** origin/master
**Spec hash:** 5073f5dcc28c767bc05d93989c3961873be117dad5b2307447d8fb1a76cdc5a9
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-08T22:11:45Z
**Workflow:** regular
**Check required:** no

**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-08T22:15:46Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

## Handoff

Review the active spec and the complete `f6d150f9fbc07f5ff4a15ec531d2d224fdad0887..39d77a30a56642c8f132ec611089ef19b833f2ce` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

## Commands

- `.venv/Scripts/python -m pytest`: pass (399 passed, 21 skipped; the live held-out test is skipped; `var/model_calls.jsonl` sha256 unchanged before and after; no `HO-*` run in `var/runs/`, no `eval/` written)
- `npm --prefix frontend test`: pass (5 of 5)
- `npm --prefix frontend run lint`: pass
- `npm --prefix frontend run build`: pass
- `.venv/Scripts/python -m pytest tests/test_decide_script.py` started from a folder outside the project: fail (1 failed, 3 passed; evidence for F-42, no call possible)

## Evidence

- Freshness: HEAD = target 39d77a3; `git merge-base 39d77a3 origin/master` = f6d150f; spec sha256 matches; only `blueprint/context/review.md` differed from the target before this review.
- Reviewed the full f6d150f..39d77a3 delta: `backend/heldout_eval.py`, `backend/decision.py`, `backend/decision_context.py`, `backend/call_log.py`, `scripts/decide.py`, `tests/conftest.py`, `tests/test_heldout_eval.py`, `tests/test_heldout_live.py`, `tests/test_decide_script.py`, `tests/test_decision.py`, `tests/test_decision_context.py`, `AGENTS.md`, the spec; plus callers and contracts `backend/llm.py`, `backend/pricing.py`, `backend/repeatability.py`, `backend/review.py`, `backend/db.py`, `scripts/repeat.py`.
- Paid-call safety: the live test skips without `--run-heldout-eval`; every offline `run_eval` test passes a fake `call` and temp runs, results, repeatability and log paths; `scripts/decide.py HO-01` still refuses (`load_case` default split `dev`) before any call.
- Run-once: preflight refuses on an existing results file or any saved `HO-*.json` run before any call; each run is saved (exclusive create) right after its call; the results file is written with `open("x")`.
- Spend cap: `max_call_cost` is linear in bytes and tokens, so `check_cap` over summed request bytes and `MAX_TOKENS * n` equals the sum of the per-call reservations `llm.py` makes; with that sum under the cap no later per-call check can block (each call costs at most its reservation). The unset-cap, unreadable-log and unpriced-call refusals reuse `check_cap`.
- Label isolation: the model input comes only from `build_context` (case id, fields, remit codes, derived values, policy); an offline check over all 13 held-out cases found no label, note or title text in it.
- Scoring and markdown match spec step 2 (independent counts, null criterion equality, subset field check, no-decision misses both); table cells collapse whitespace and escape `|`; action and criterion values are schema-constrained and validated before scoring.
- `build_review` (run by `save_run` after each paid call) was exercised offline on 1,936 valid decisions across the 13 held-out cases with no exception, so a crash between a paid call and its saved run is not expected.
- The real repeatability summary in `var/repeatability/` has `passed: true`, effort `high` and the current prompt sha256, so preflight check 3 can pass.

## Findings

- F-42 [P3] open: the held-out refusal subprocess test depends on the working directory (tests/test_decide_script.py:59).

## Remaining risk

- Check was not required and was not run.
- The live run itself was not performed or reviewed; its results file needs its own checkpoint and fresh review, as the spec says.
- If one eval call came back with a response model that has no price, `check_cap` would block every later call (unknown cost today) and the eval would stop partway; preflight check 2 would then refuse a rerun. The 2026-12-08 repeatability calls were priced, so this is not expected.
- Two eval processes started at the same moment could both pass preflight; the second would fail only at the exclusive results write, after paying. Single-user, one-command use makes this unlikely.
- An exception or interrupt between a paid call and its `save_run` would leave no saved run for that case, so preflight would allow a rerun of the cases not saved.
- The per-call worst case assumes input tokens never exceed request bytes (existing `llm.py` design, not changed here).
- Database-backed tests were skipped (`CDH_TEST_DATABASE_URL` not set); the delta does not change database code.
