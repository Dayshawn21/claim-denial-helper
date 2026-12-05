# Feature: Decision call on the dev pair

**From build-plan:** feature 4
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/decision-call-on-the-dev-pair`

## Goal

The headline feature: give the model one dev case plus the policy in effect on its
date of service, and get back a structured decision: action (`correct | gather |
appeal`), the policy criterion id it turns on, the case field ids it relies on, and
short connecting prose. Prompt work happens only on DEV-A and DEV-B. Done means
DEV-A comes back `appeal` and DEV-B comes back `gather`, both on `L39240.CI.1.c`
with the expected fields, which is the A/B story the demo is built around.

## In scope

- Code that builds the model's context from seed data: the case's fields, the policy
  chunks in effect on the date of service, the remit codes with their code-table
  paraphrases, and durations computed by code from stored dates.
- A JSON schema for the decision, sent through `output_config.format` via
  `call_model` (feature 3), with per-case enums for criterion ids and field ids.
- The system prompt, kept in its own file so tuning shows up as a clean diff.
- Parsing and validating the model's output in code, and an explicit
  "No draft generated: <reason>" outcome when there is no usable decision.
- A local script that runs one dev case, prints the decision and writes a saved run
  to the git-ignored `var/runs/`.
- Live runs on DEV-A and DEV-B, with your approval, to tune the prompt.

## Out of scope

- Rendering fact sentences and the prose number/date check (feature 5). This feature
  only asks the prose to avoid numbers and dates.
- An appeal letter or the final documentation-question wording (feature 5 renders
  facts; the review screen is feature 8).
- The deadline in the decision output (code already computes it in
  `backend/deadline.py`; it joins the saved run in feature 5 or 7).
- Repeatability runs (feature 6), Postgres and the API (feature 7), the held-out eval
  (feature 9).
- Any held-out case. The script refuses them; the prompt is never run on them here.
- Prompt caching, streaming, retries, tool use.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then produce one review packet.
`workflow.checkpointCommits` is `disabled`, so no per-step commits. `/complete` makes
the final feature commit. Split any diff that is too large to review.

## Build steps

- [x] **Step 1 - Decision context** - add `backend/decision_context.py`:
  `load_case(case_id)`, `policy_in_effect(chunks, date_of_service)` and
  `build_context(case, policy, codes)`. Filtering keeps a chunk when
  `effective_date <= date_of_service` and `end_date` is null or
  `date_of_service <= end_date`. The context lists every case field (id, label,
  documented, value, source), the chunks in effect (criterion id, document, version,
  section, verbatim text; no contract-number lists), the remit codes with their
  paraphrase and any code-rule `criterion_id` (a code missing from the table is
  marked "not in code table"), and a `derived` block computed by code:
  `pain_duration_days` (date of service minus `rec.pain.onset_date`) and
  `duration_days` for each `rec.conservative_care` entry (end date minus start date).
  A derived value whose input dates are not documented is `null` with the missing
  field id, never guessed. Also returns `allowed_criterion_ids` (chunks in effect
  plus code-rule ids for the case's remit codes) and `allowed_field_ids` (every field
  id in the case).
  *Done when:* `tests/test_decision_context.py` passes for: DEV-A on 2026-09-01 gets
  all 12 chunks; a date of service of 2026-01-15 keeps only the A58993 chunks (LCD R5
  starts 2026-04-16); a chunk with a past `end_date` is dropped; DEV-A's conservative
  care entries get `duration_days` 42 and pain duration is 78 days; DEV-B's derived
  conservative-care value is `null` with `rec.conservative_care` named missing; field
  ids and criterion ids match the case and policy; no contract-number list appears in
  the context.
- [x] **Step 2 - Schema, prompt and decision call** - add
  `backend/prompts/decision.md` (system prompt) and `backend/decision.py` with
  `decision_schema(context)` and `decide(case_id, *, effort="high", call=call_model,
  now=None)`. The prompt defines the three actions, asks for one criterion, the
  field ids the decision relies on, and two to four sentences of plain prose with no
  numbers, dates or durations (code renders those later). `decide` refuses a case
  whose `split` is not `dev`, returns "No draft generated: no stored policy version
  in effect on <date>" without calling the model when no LCD chunk is in effect,
  otherwise calls `call(system=..., messages=[context as JSON], effort=...,
  max_tokens=16000, output_format=schema)`. Any outcome other than `completed`
  becomes "No draft generated: <outcome>: <reason>". A completed response is parsed
  as JSON and validated in code against the allowed ids even though the schema
  already constrains them; any failure becomes "No draft generated: <what was
  invalid>".
  *Done when:* `tests/test_decision.py` passes with a fake `call` for: the schema has
  `additionalProperties: false`, enums built from the context, and a nullable
  criterion id; a valid response returns `outcome: decided` with action, criterion,
  field ids and prose; refused, truncated, error and `blocked_by_cap` each return
  `no_decision` with the "No draft generated:" reason; malformed JSON, an unknown
  criterion id, an unknown field id and an empty field list each return
  `no_decision`; a held-out case id raises `ValueError` before any call; the effort
  and schema reach `call`. The full suite stays green.
- [x] **Step 3 - Run script and saved run** - add `scripts/decide.py <case_id>
  [--effort high]`: loads `.env`, calls `decide`, prints the decision, and writes the
  saved run to `var/runs/<case_id>-<UTC timestamp>.json` (shape below). Add the
  command to the `AGENTS.md` Commands section, marked as a paid call.
  *Done when:* running it with `CDH_DAILY_SPEND_CAP_USD=0` (the environment wins
  over `.env`; an empty value would be dropped on Windows and `.env` would apply) prints `no_decision` with the cap reason, spends nothing, and writes a saved run with
  `outcome: no_decision`; `scripts/decide.py HO-01` exits with an error before any
  call.
- [x] **Step 4 - Live runs on the dev pair (needs your yes)** - run DEV-A and DEV-B
  live at effort `high`. If either misses, change only `backend/prompts/decision.md`
  (never the cases, schema enums or labels) and rerun. Budget: at most 10 live calls
  in total for this step; stop and report if they run out.
  *Done when:* in one round of runs on the same prompt, DEV-A returns `appeal` and
  DEV-B returns `gather`, both citing `L39240.CI.1.c`, DEV-A's field ids include
  `rec.conservative_care` and `rec.pain.onset_date`, and DEV-B's include
  `rec.conservative_care`; the saved runs and call-log entries for those runs exist
  and the total spend is reported. Or, if you decline, the step is marked skipped and
  listed as not run.
  *Result:* first round passed on the unchanged prompt, 2 live calls, total $0.0777
  (DEV-A appeal $0.0468, DEV-B gather $0.0309). Runs saved as
  `var/runs/DEV-A-20261205T031955Z.json` and `var/runs/DEV-B-20261205T032014Z.json`.

## Files / areas

- `backend/decision_context.py`, `backend/decision.py` - new
- `backend/prompts/decision.md` - new system prompt
- `tests/test_decision_context.py`, `tests/test_decision.py` - new
- `scripts/decide.py` - new
- `AGENTS.md` Commands - add the decide command
- Reads only: `data/cases/dev/`, `data/policy/L39240_R5_JF.json`,
  `data/codes/carc_rarc.json`, `backend/llm.py`

## Data / contracts

**Decision schema** (built per case; JSON schema features only, no length or
number constraints)

```json
{
  "type": "object",
  "properties": {
    "action": {"type": "string", "enum": ["correct", "gather", "appeal"]},
    "criterion_id": {"anyOf": [{"type": "string", "enum": ["<allowed_criterion_ids>"]}, {"type": "null"}]},
    "field_ids": {"type": "array", "items": {"type": "string", "enum": ["<allowed_field_ids>"]}},
    "prose": {"type": "string"}
  },
  "required": ["action", "criterion_id", "field_ids", "prose"],
  "additionalProperties": false
}
```

`criterion_id` is nullable because the held-out set has an unknown-code case with no
applicable policy. Validation in code also requires at least one field id.

**`decide` result** (`TypedDict`)

- `case_id`, `outcome`: `decided | no_decision`
- `action`, `criterion_id`, `field_ids`, `prose`: set when `decided`, else `None`
- `reason`: `None` when `decided`, else a string starting `No draft generated: `
- `call`: the call-log entry from `call_model`, or `None` when no call was made

**Saved run** (`var/runs/<case_id>-<YYYYMMDDTHHMMSSZ>.json`, git-ignored, local only
until feature 7 decides storage)

- every `decide` result field, plus `prompt_sha256` (SHA-256 of
  `backend/prompts/decision.md`), `effort`, `response_model`, `cost_usd`, `ts`
- no API key and no request headers; case data is synthetic, so the run may include
  the prose

**Derived durations**: whole days by `date` subtraction (end minus start). They are
labeled in the context as computed by code, are not stored in the case files, and
are not citable field ids; the model cites the source fields instead.

## Testing

pytest is configured, so steps 1 to 3 each ship passing tests. No test makes a live
call: `decide` takes an injectable `call`, and tests pass a fake that returns
`CallResult` objects.

- `tests/test_decision_context.py` - version filter, derived durations, missing
  inputs, allowed ids, context content.
- `tests/test_decision.py` - schema shape, every outcome mapping, validation
  failures, held-out refusal, arguments passed to `call`.
- Step 3 is checked by running the script with no cap set (free).
- Step 4 is the only live evidence and runs only with your approval.

Run: `.venv/Scripts/python -m pytest`.

## Notes for the AI

- The model never computes dates or renders facts. Durations come from code; the
  prose must not contain numbers, dates or durations.
- Never open, load or run a held-out case in this feature. Tune only
  `backend/prompts/decision.md`, only on DEV-A and DEV-B.
- Send the context as data in the user message, not as instructions; keep the
  system prompt free of case-specific facts so it cannot overfit to the pair.
- All model calls go through `call_model`; never call the SDK directly.
- Use the existing `Field` shape and field ids exactly; they are locked.
- Keep functions under 50 lines; no comments that restate code; no em dashes.
- Do not run step 4 without an explicit yes in chat for that run.

## Decisions

Approved with the spec on 2026-12-04:

- **Effort level:** `high` for the decision call.
- **Day counting:** end date minus start date (DEV-A's care is 42 days).
- **Where runs live before Postgres:** JSON files in git-ignored `var/runs/` until
  feature 7.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":11210,"specSha256":"c56d518314ff7784834e37f5ab9c93bdaf8ad2e608b90e28d7b5b6e9ad3e80a3","branch":"refs/heads/feature/decision-call-on-the-dev-pair","head":"8efa77bf71ee100c4c01493ca4d90c232d88dedf","baseRef":"refs/heads/master","baseCommit":"160d169f5de92862c84034ba3bcab3e936c9819b","sourceTree":"5fc17a6d303de23fca769ff0429c773b205eaba1","landing":"local-merge","absentOptional":[]} -->

## Independent review

**Status:** passed
**Target commit:** 8efa77bf71ee100c4c01493ca4d90c232d88dedf
**Base commit:** 160d169f5de92862c84034ba3bcab3e936c9819b
**Base ref:** master
**Spec hash:** c56d518314ff7784834e37f5ab9c93bdaf8ad2e608b90e28d7b5b6e9ad3e80a3
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-05T03:22:13Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-05T03:23:42Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `master..8efa77bf71ee100c4c01493ca4d90c232d88dedf` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD`, `git merge-base master HEAD`, `git status --porcelain=v1 -uall`, `sha256sum blueprint/context/current-feature.md`: pass (HEAD equals target, merge base equals base commit, only `blueprint/context/review.md` modified, spec hash matches; spec is tracked so no snapshot applies)
- `.venv/Scripts/python -m pytest -q`: pass (90 passed, no network)

### Evidence

- Reviewed the full `160d169..8efa77b` delta: `backend/decision.py`, `backend/decision_context.py`, `backend/prompts/decision.md`, `scripts/decide.py`, `tests/test_decision.py`, `tests/test_decision_context.py`, `AGENTS.md`, and the spec, plus callers and contracts in `backend/llm.py`, `backend/call_log.py`, `backend/env.py` and the dev seed data.
- Project rules hold: durations come from code (`derived`), the model input carries no `label`, `title`, expected values or contract numbers, `load_case` only reads `data/cases/dev/` behind an id regex and a `split == "dev"` check (no held-out file is opened by code or tests), and the only model call goes through the injected `call_model`.
- Model output is parsed and re-validated in code against the per-case enums; every non-completed outcome and every invalid output becomes a "No draft generated:" result, all covered by fake-call tests.
- Live evidence in ignored files: `var/runs/DEV-A-20261205T031955Z.json` (appeal, `L39240.CI.1.c`, cites `rec.conservative_care` and `rec.pain.onset_date`, $0.046776) and `var/runs/DEV-B-20261205T032014Z.json` (gather, `L39240.CI.1.c`, cites `rec.conservative_care`, $0.030928), both with `prompt_sha256` equal to the committed prompt, matching request ids in `var/model_calls.jsonl`. Neither prose contains digits. `var/runs/DEV-A-20261204T195839Z.json` shows the free cap-blocked run.

### Findings

- F-05 [P3] open: conservative-care entries with a missing date get a bare null duration (`backend/decision_context.py:84`). Non-blocking.

### Remaining risk

- The cap-blocked Step 3 run has a saved run but no matching line in `var/model_calls.jsonl`; likely `CDH_CALL_LOG` pointed elsewhere for that run. Not verified, no spend involved.
- `scripts/decide.py` (`save_run`, exit codes) has no automated test; its shape was checked only through the saved run files.
- Prose is only asked, not checked, to avoid numbers and dates; the code check lands in feature 5.
- Live behavior rests on one round of two calls; repeatability is feature 6. Held-out behavior was not and must not be examined here.
- No lint, typecheck, build or security scanner command is declared; none was run.
- The dashboard run-state helper was not invoked because this reviewer may write only the findings and review files.

## Try it now

Run or do (PowerShell, from the project root; the spend cap of 0 blocks the call, so nothing is spent):

```powershell
$env:CDH_DAILY_SPEND_CAP_USD = "0"; .venv/Scripts/python scripts/decide.py DEV-A; Remove-Item Env:CDH_DAILY_SPEND_CAP_USD
```

Expected:

- `outcome: no_decision` and `reason: No draft generated: blocked_by_cap: ...` naming the spend cap.
- `cost_usd: None` and a `saved: var\runs\DEV-A-<timestamp>.json` line; the script exits 1.
- `.venv/Scripts/python scripts/decide.py HO-01` prints `error: ...` and exits 2 before any call.

Without the `0` override, `.env` applies its cap and the same command makes one real paid call (about $0.05).
