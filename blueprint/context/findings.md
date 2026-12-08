# Findings

> **Generated file.** The findings ledger: review findings raised by `/audit`
> against the work in progress, each with a durable ID, severity (P0-P3), and
> status. `/implement` marks repaired findings `fixed`, a later `/audit` pass
> moves them to `closed`, and `/complete` refuses to land while any P0 or P1
> finding is `open` or `fixed`, then archives resolved findings with the work
> and resets this file.

### F-04 [P3] open - Unattributed fallback iterations are priced at the serving model's rate

**File:** backend/pricing.py:44
**Found:** 2026-12-04 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `cost_usd` prices an iteration with no `model` at `response.model`. In a fallback-served response, `response.model` is the fallback model, while the SDK documents that the declined requested-model hop is a `message` entry (whose `model` is optional). That hop would be charged at the fallback's rate. Not reachable today because only `claude-opus-5-5` is priced, so any fallback model yields `None` and the day fails closed; it becomes a silent mis-costing as soon as a second model is added to `PRICES`.
**Suggested fix:** Pass the requested model (`MODEL`) as the default for iterations that do not name a model, keeping `response.model` only for the iteration-less case, and adjust `test_iterations_summed_per_model`. No current requirement is lost.
**Resolution:** Re-examined 2026-12-08 by /audit: since F-16 the request sends no fallbacks, so no fallback-served response is expected and this path is unreachable while that holds. Left open: the pricing code still has the defect if fallbacks or a second priced model return.

### F-08 [P2] fixed - The CI.6 summary omits the 14-day repeat pathway

**File:** data/policy/L39240_R5_JF.json:224
**Found:** 2026-12-05 by external review of features 1-5
**Why it matters:** The reviewer-facing summary of `L39240.CI.6` says a repeat ESI needs 50% improvement for 3 months, but the verbatim text also allows a repeat after 14 days, with a different approach, when the first injection failed and the rationale is documented. Code renders the summary as a fact sentence, so a case relying on the 14-day pathway would show a criterion that seems to contradict the recommendation.
**Suggested fix:** Rewrite the summary to name both pathways; the seed-data tests keep the verbatim text unchanged.
**Resolution:** Fixed 2026-12-07, test-first. Rewrote only the `summary` of `L39240.CI.6` in `data/policy/L39240_R5_JF.json` to name both pathways (50% improvement for 3 months, or a repeat after 14 days with a different approach, level or medication and the rationale documented); the verbatim `text` is unchanged. The summary is display-only (criterion fact, gather question, prose-check allowed values); the model input does not include it, so dev-pair runs are unaffected. Every value the extractor finds in the new summary also appears in the verbatim text. Test: `test_ci6_fact_names_both_repeat_pathways`; full suite 233 passed, 15 skipped. A database loaded earlier still holds the old summary until `scripts/load_db.py` is rerun. Awaiting `/audit` to close.

### F-15 [P3] fixed - Repeat-script tests load the real project .env into the test process

**File:** tests/test_repeat_script.py:47
**Found:** 2026-12-05 by /audit (scope: current; lens: tests; independent review)
**Why it matters:** `_run` calls `scripts.repeat.main`, which calls `load_env()` with its default path (the project-root `.env`). In a checkout that has a `.env` (the main checkout holds an API key and the daily cap), every test after these leaks those variables in `os.environ` for the rest of the pytest session. No live call is reachable today, because every `call_model` test injects a fake client or patches `anthropic.Anthropic`, but the suite's "no live API calls" guarantee now depends on that discipline, and env-sensitive tests can pass or fail depending on whether a developer's `.env` exists and on test order. Not seen in this worktree, which has no `.env`.
**Suggested fix:** In `_run`, `monkeypatch.setattr("scripts.repeat.load_env", lambda: None)` (or give `main` an `env_path` seam and point it at a missing file). No current requirement is lost.
**Resolution:** Fixed on `fix/repeat-cap-wording-and-test-env`: an autouse fixture in `tests/test_repeat_script.py` replaces `scripts.repeat.load_env` with a no-op; `test_a_run_leaves_the_environment_unchanged` checks `os.environ` is unchanged after a run. `scripts/repeat.py` still loads `.env` for the CLI.

### F-17 [P3] open - An infinite spend cap disables the guard

**File:** backend/call_log.py:115
**Found:** 2026-12-08 while refreshing the Feature 3 walkthrough (reproduced locally)
**Why it matters:** `read_cap` accepts any float above zero. `CDH_DAILY_SPEND_CAP_USD=inf` (or `1e400`, which parses as infinity) gives an infinite cap, so `check_cap` admits every call, while the docs say live calls need a cap. `nan` is already refused. The setting is the operator's own, so this is a footgun rather than an exploit.
**Suggested fix:** Accept only finite caps (`math.isfinite`) and add `inf` and `1e400` to the refused values in `test_refused_when_cap_missing_or_not_positive`.
**Resolution:**
