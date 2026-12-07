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
**Resolution:**

### F-08 [P2] fixed - The CI.6 summary omits the 14-day repeat pathway

**File:** data/policy/L39240_R5_JF.json:224
**Found:** 2026-12-05 by external review of features 1-5
**Why it matters:** The reviewer-facing summary of `L39240.CI.6` says a repeat ESI needs 50% improvement for 3 months, but the verbatim text also allows a repeat after 14 days, with a different approach, when the first injection failed and the rationale is documented. Code renders the summary as a fact sentence, so a case relying on the 14-day pathway would show a criterion that seems to contradict the recommendation.
**Suggested fix:** Rewrite the summary to name both pathways; the seed-data tests keep the verbatim text unchanged.
**Resolution:** Fixed 2026-12-07, test-first. Rewrote only the `summary` of `L39240.CI.6` in `data/policy/L39240_R5_JF.json` to name both pathways (50% improvement for 3 months, or a repeat after 14 days with a different approach, level or medication and the rationale documented); the verbatim `text` is unchanged. The summary is display-only (criterion fact, gather question, prose-check allowed values); the model input does not include it, so dev-pair runs are unaffected. Every value the extractor finds in the new summary also appears in the verbatim text. Test: `test_ci6_fact_names_both_repeat_pathways`; full suite 233 passed, 15 skipped. A database loaded earlier still holds the old summary until `scripts/load_db.py` is rerun. Awaiting `/audit` to close.

### F-09 [P2] open - The spend cap preflight ignores input cost

**File:** backend/call_log.py:65
**Found:** 2026-12-05 by external review of features 1-5 (reproduced locally)
**Why it matters:** `check_cap` compares spent plus `max_output_cost(model, max_tokens)` to the cap, but the logged cost includes input tokens (about 5,800 per decision call, about $0.023). A call admitted right at the cap can end above it.
**Suggested fix:** Pass an input estimate (for example the request's character count or a token count) into the preflight and add its cost, or document the setting as an output-only guard. Add a test at the boundary.
**Resolution:**

### F-14 [P3] fixed - AGENTS.md understates the spend cap a full repeat round needs

**File:** AGENTS.md:96
**Found:** 2026-12-05 by /audit (scope: current; lens: all; independent review)
**Why it matters:** The new Commands entry says the cap "needs room for spend so far plus one worst-case call". That is the condition for the next single call, not for the round. The spec (Step 3) states the real requirement: today's spend plus about $0.40 for the 10 calls plus about $0.32 for the worst-case reservation. A reader who sets the cap from AGENTS.md gets a round that the cap stops partway, after paying for some calls, and that exits 1 without a usable result.
**Suggested fix:** Reword to "the cap needs room for spend so far plus the round (about $0.40) plus one worst-case call (about $0.32)", matching the spec. Docs only; no current requirement is lost.
**Resolution:** Fixed on `fix/repeat-cap-wording-and-test-env`: the AGENTS.md entry now says a full round needs a cap of at least spend so far plus the round (about $0.40) plus one worst-case call (about $0.32).

### F-15 [P3] fixed - Repeat-script tests load the real project .env into the test process

**File:** tests/test_repeat_script.py:47
**Found:** 2026-12-05 by /audit (scope: current; lens: tests; independent review)
**Why it matters:** `_run` calls `scripts.repeat.main`, which calls `load_env()` with its default path (the project-root `.env`). In a checkout that has a `.env` (the main checkout holds an API key and the daily cap), every test after these leaks those variables in `os.environ` for the rest of the pytest session. No live call is reachable today, because every `call_model` test injects a fake client or patches `anthropic.Anthropic`, but the suite's "no live API calls" guarantee now depends on that discipline, and env-sensitive tests can pass or fail depending on whether a developer's `.env` exists and on test order. Not seen in this worktree, which has no `.env`.
**Suggested fix:** In `_run`, `monkeypatch.setattr("scripts.repeat.load_env", lambda: None)` (or give `main` an `env_path` seam and point it at a missing file). No current requirement is lost.
**Resolution:** Fixed on `fix/repeat-cap-wording-and-test-env`: an autouse fixture in `tests/test_repeat_script.py` replaces `scripts.repeat.load_env` with a no-op; `test_a_run_leaves_the_environment_unchanged` checks `os.environ` is unchanged after a run. `scripts/repeat.py` still loads `.env` for the CLI.

### F-33 [P2] open - Export crashes on a saved review with a computed deadline

**File:** backend/review.py:139
**Found:** 2026-12-07 by /audit (scope: backend)
**Why it matters:** After serializing a normal DEV-A review the same way as save_run and reading it back, approval succeeded but export raised AttributeError because the deadline is an ISO string.
**Suggested fix:** Normalize the persisted date on read or format both supported representations. Test the save/read/approve/export round trip.
**Resolution:**

### F-34 [P2] open - Reversed dates render a false week count

**File:** backend/facts.py:61
**Found:** 2026-12-07 by /audit (scope: backend)
**Why it matters:** duration_text(-7) returns '-7 days, twenty weeks'. The duration calculation accepts reversed dates and a negative index selects a positive word from NUMBER_WORDS.
**Suggested fix:** Detect reversed intervals when deriving them and return an explicit inconsistent-date result for rendering.
**Resolution:**

### F-35 [P2] open - A legacy appeal can be rebuilt without cited record fields

**File:** backend/api.py:81
**Found:** 2026-12-07 by /audit (scope: backend)
**Why it matters:** An otherwise valid saved DEV-A appeal with field_ids=[] rebuilt to draft. The live decision parser rejects an empty field list. The reviewer can receive an appeal supported only by the policy text.
**Suggested fix:** Require a nonempty list of valid cited field IDs for decided runs before rebuilding. Preserve the no_decision path.
**Resolution:**

### F-36 [P2] open - Overlapping CLI calls can spend the same remaining budget

**File:** backend/llm.py:40
**Found:** 2026-12-07 by /audit (scope: backend)
**Why it matters:** With a synthetic empty log and a $0.33 cap, two preflight checks both admitted a 16,000-token call before either completion was logged. Their combined maximum output cost is $0.64. No paid call was made.
**Suggested fix:** Serialize the cap check through completion logging across CLI processes sharing a log, or atomically reserve each admitted call. Test two overlapping fake calls.
**Resolution:**
