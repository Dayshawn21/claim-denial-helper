# Feature: Local intake

**From build-plan:** feature 10b
**Build attempt:** 1
**Branch:** feature/local-intake
**Status:** verified

## Goal

On a developer's own machine, and only when `CDH_LOCAL_INTAKE=1` is set, a person can
paste a synthetic case as JSON (the same shape as `data/cases/`). They get a live
decision on it, shown once on an `/intake` page. The public replay build never offers
it. Intake runs are saved to git-ignored `var/intake/` and are never written to the
database, so the replay export can never pick one up.

## In scope

- **Input:** one text box for a pasted case JSON. Code validates it; there is no extra
  model call.
- **Surface:** an `/intake` page in the Next.js app. It exists only with
  `CDH_LOCAL_INTAKE=1` and is never available when `CDH_REPLAY=1`. It posts through a
  server action to a new local-only `POST /intake` on the FastAPI backend.
- **Model call:** each accepted submission makes exactly one live decision call. That
  is the existing prompt, `claude-opus-5-5` at effort `high`, through
  `backend/llm.py`, so the daily spend cap and per-call log apply.
- **Result:** shown once on the page, saved to `var/intake/`. Nothing is written to
  Postgres.
- **Refusals:**
  - Refuse any case whose id is a dev or held-out case id.
  - Refuse any case whose claim, remit and record content equals a held-out case's.
    Held-out cases are never re-run.

## Out of scope

- Field-by-field forms, plain-language notes, and model-based field extraction.
- Writing intake cases or runs to the database. No write endpoints touch Postgres.
- Editing, approval, or export of an intake result. Re-running a result.
- Any change to the decision prompt, effort choice, or the public replay data.
- Hosting or deploying anything.

## Build loop

`workflow.stepReview` is `feature`: build all steps in order, with a narrow check
per step. Run Verify once at the end and present one review packet.
`workflow.checkpointCommits` is `disabled`, so there are no per-step commits.
`/complete` makes the single feature commit and opens the pull request.

**No paid model calls while building.** Every test uses a fake `call`. The only paid
call is a manual try of the finished page, and it needs the user's approval first.

## Build steps

- [x] 1. **Case parsing and the intake run file (backend only).**
  - Split `decide()` in `backend/decision.py` into `load_case` plus a new
    `decide_case(case, *, effort, call, now)` that holds today's body. `decide()`
    keeps its signature and behavior.
  - Add `backend/intake.py`:
    - `parse_case(text) -> dict`, raising `IntakeError(errors)` with the rules in
      Data / contracts.
    - `save_intake_run(case, result, review, effort, now, out_dir=INTAKE_DIR) -> Path`,
      which writes one new file with mode `"x"`, using the same-second suffixes
      as `scripts/decide.py`.
  - Done when: `tests/test_intake.py` covers every validation rule, both refusals,
    the saved file's keys, and no overwrite. `tests/test_decision.py` and
    `tests/test_decide_script.py` still pass unchanged.

- [x] 2. **`POST /intake` on the API.**
  - Add the endpoint to `backend/api.py`. It reads `CDH_LOCAL_INTAKE` on every
    request; anything but `"1"` answers 404 `{"detail": "Not Found"}`, the same as
    an unknown route.
  - The handler takes no database connection, and calls `load_env()` so the `.env`
    key and cap apply (shell variables still win). It then runs `parse_case`,
    `decide_case(effort="high")` and `build_review` with policy and codes from
    `data/`, plus `responsibility` with the payer rule from `data/`. Finally it
    saves the run and returns the response below.
  - The call function and `INTAKE_DIR` are module attributes, so tests can
    replace them.
  - Done when: TestClient tests show:
    - 404 with the flag unset and with `"0"`.
    - 422 with the error list for bad JSON, a bad shape, a dev id, a held-out id
      and held-out content.
    - 200 with the full response shape, using a fake call.
    - One file in the temp intake dir and none in `var/runs/`.
    - A no-decision outcome (fake `blocked_by_cap`) returned as 200 with its reason.
    - No database URL is needed, because the test unsets both.

- [x] 3. **Gate, page and result view (frontend).**
  - Add `frontend/lib/intake.ts` with `intakeEnabled(env)`, which is true only when
    `CDH_LOCAL_INTAKE === "1"` and `CDH_REPLAY !== "1"`.
  - `app/intake/page.tsx` calls `notFound()` unless the gate is enabled. It shows:
    - A notice: "Local only. Paste synthetic data only - no real patient
      information."
    - A notice: "Each run makes one live model call that costs money and counts
      against the daily spend cap."
    - The form.
  - `app/intake/intake-form.tsx` is a client component:
    - A labeled `<textarea>`, and a submit button disabled while pending
      (`useActionState`), so one click is one call.
    - It renders the result or the error states.
  - `app/intake/actions.ts` (`"use server"`) checks the gate again first. It then
    POSTs to `${CDH_API_URL}/intake` and maps the answer to the result union in
    Data / contracts. The browser never calls the API itself.
  - The "Local intake" nav link in `app/layout.tsx` renders only when the gate is
    enabled.
  - Move `Recommendation`, `DeadlineView` and `CheckView` from
    `app/runs/[runId]/page.tsx` into `app/review-parts.tsx`. The run page and the
    intake result then share them with no visual change.
  - The result shows:
    - The label "Live run - saved locally, not in the database", with model id,
      effort and cost.
    - The recommendation, deadline, responsibility, facts and prose check.
    - The cited evidence through `CitedEvidence`. Field views come from the
      returned case. The criterion view comes from the returned `criterion` or
      `code_rule`.
    - The saved file path.
  - Done when:
    - `frontend/lib/intake.test.mjs` passes for the gate truth table.
    - `no-free-text.test.mjs` exempts exactly `app/intake/`. It also asserts that
      `app/intake/page.tsx` and `app/intake/actions.ts` both call
      `intakeEnabled(`, and that the public pages still have no free-text
      element.
    - `npm --prefix frontend run lint` passes.
    - `npm --prefix frontend run build` passes with and without `CDH_REPLAY=1`.

- [x] 4. **Docs.**
  - Add `CDH_LOCAL_INTAKE` to `.env.example`, commented out with a one-line
    warning.
  - Add an AGENTS.md command: start the API and `npm run dev`, both with
    `CDH_LOCAL_INTAKE=1`, then open `/intake`. State that each submission is one
    paid call and that runs go to `var/intake/`.
  - Done when: both files name the flag, and the full Verify command passes.

- [x] 5. **Repair independent-review findings F-54, F-55, F-56 (all P3).**
  - F-54: deeply nested pasted JSON is a 422 ("is nested too deeply to read"), not a plain-text 500.
  - F-55: an endpoint test drives a case with an undocumented date of service to a `no_decision` outcome with no model call.
  - F-56: the free-text exemption is exactly `app/intake/` (trailing separator), with a test for a sibling folder.
  - Done when: the new tests pass, the findings are marked `fixed`, and Verify passes.

## Files / areas

- `backend/decision.py` (`decide_case` split), new `backend/intake.py`,
  `backend/api.py` (`POST /intake`).
- New `tests/test_intake.py`, and API tests in `tests/test_api.py` or the same new
  file.
- New `frontend/lib/intake.ts` and `frontend/lib/intake.test.mjs`. Edit
  `frontend/lib/no-free-text.test.mjs`.
- New `frontend/app/intake/page.tsx`, `intake-form.tsx` and `actions.ts`. New
  `frontend/app/review-parts.tsx`. Edit `frontend/app/runs/[runId]/page.tsx` (move
  only) and `frontend/app/layout.tsx` (gated link).
- `AGENTS.md`, `.env.example`.
- `var/intake/` is created at runtime. It is git-ignored through `var/`.

## Data / contracts

**Request:** `POST /intake`, JSON body `{"case_json": "<pasted text>"}`, with
`case_json` capped at 200,000 characters (otherwise 422).

**`parse_case(text)` rules.** Each failure adds `{"path": "...", "message": "..."}`,
and all failures are reported together where possible.

- The text parses as JSON and is an object.
- `case_id` is a string matching `[A-Za-z0-9-]{1,40}`.
- `synthetic` is `true`, and `payer_id` is `"original_medicare"`.
- `claim`, `remit` and `record` are objects mapping a field id to a Field:
  - The field id is a non-empty string.
  - `label` is a string and `documented` is a boolean. `value` is any JSON.
  - `source` is optional: null or an object with optional string `document` and
    `date`.
  - Any other key is an error, so only known keys reach the model.
- `claim.date_of_service` is present. When it is documented, its value is an ISO
  date. Other dates are checked by existing code paths, and a bad one yields a
  no-decision reason rather than a crash. Step 1 adds a test that an
  undocumented or missing-date case still returns an outcome.
- **Refusals:**
  - The id equals a dev or held-out case id, compared case-insensitively. Message:
    "Case id X is a seeded case; pick another id."
  - Claim, remit and record equal a held-out case's. Message: "This is a held-out
    eval case; held-out cases are never re-run."
- **On success:**
  - The parser returns the case with `split` set to `"local"`.
  - A top-level `label` (an answer key) is dropped. The model never sees case
    labels anyway; it sees fields only.

**Responses:**

- **422:** `{"detail": "Invalid case.", "errors": [{path, message}, ...]}`.
- **Unexpected exception:** 500 `{"detail": "Intake failed."}`, with no exception
  text or secret.
- **200:**

  ```json
  {"run": {"case_id", "outcome", "action", "criterion_id", "field_ids", "prose",
           "reason", "review", "effort", "response_model", "cost_usd", "ts"},
   "case": <the parsed case without label>,
   "responsibility": <responsibility view>,
   "criterion": <policy chunk in effect for the cited id, or null>,
   "code_rule": <code_rule(...) or null>,
   "saved": "var/intake/<file>.json"}
  ```

  A decision that did not happen (spend cap, refusal, parse problem, no LCD in
  effect) is still 200. In that case `outcome` is `"no_decision"`, `reason` is set,
  and the review shows "No draft generated: <reason>".

**Saved file:** `var/intake/<case_id>-<YYYYmmddTHHMMSSZ>[-n].json`, holding the
decision result, `review`, `prompt_sha256`, `effort`, `response_model`, `cost_usd`,
`ts`, `"source": "local_intake"`, and `"case"` (the parsed case). UTF-8, indent 2,
trailing newline, never overwritten.

**Frontend result union** (`actions.ts`):

- `{kind: "idle"}`
- `{kind: "ok", data}`
- `{kind: "invalid", errors}`
- `{kind: "disabled"}`: "Local intake is off."
- `{kind: "unavailable"}`: "The API is not reachable."
- `{kind: "failed"}`: "Intake failed."

**Rendering and accessibility:**

- Pasted text and every value from the case are shown as React text, never as HTML.
- The error list is in a `role="alert"` region associated with the textarea through
  `aria-describedby`. It is cleared on the next submit.
- The textarea keeps its text after an error.

## Testing

- **pytest:** `tests/test_intake.py` (parsing, refusals, saved file, endpoint gate
  and shapes, all with a fake call and a temp intake dir). Existing decision and
  decide-script tests pass unchanged.
- **Node:** `intake.test.mjs` for the gate, plus the updated
  `no-free-text.test.mjs`.
- **Verify:** `.venv/Scripts/python -m pytest`, then `npm --prefix frontend test`,
  then `npm --prefix frontend run lint`, then `npm --prefix frontend run build`.
  Also run one extra build with `CDH_REPLAY=1`.
- **Not claimed:** a live run through the page. That costs money and runs only on
  the user's approval, during `/check` or the try guide.

## Notes for the AI

- Baseline Verify on master before this spec: pytest 416 passed and 24 skipped (no
  test DB); frontend 16/16; lint clean; build passes.
- `scripts/load_db.py` imports every `var/runs/*.json`. That is why intake runs go to
  `var/intake/` and never to `var/runs/`. Do not change `load_db.py` or the export.
- Keep the server-only boundary: `lib/api.ts` stays `server-only`. The server action
  does its own fetch with `CDH_API_URL` (default `http://127.0.0.1:8000`) and
  `cache: "no-store"`.
- Never print `DATABASE_URL`, the API key, or raw exception text in a response.
- Do not run `scripts/decide.py`, `repeat.py`, the held-out eval, or a live intake
  submission.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":12482,"specSha256":"aaed8cb292196d576061e0a6548034333b131be110fa826d1cb7f57bb27ea9df","branch":"refs/heads/feature/local-intake","head":"3575623c946f69979144c111067f84d03dd90c4a","baseRef":"refs/heads/master","baseCommit":"a383057cd21f15147da1d28d29db96868b16008c","sourceTree":"f9ca1bf06def09a341b3ac40d368ef624d25b38e","landing":"pull-request","absentOptional":[]} -->

## Findings

### 10b/F-54 [P3] closed - Deeply nested pasted JSON gets a plain-text 500, not the intake error contract

**File:** backend/api.py:218
**Found:** 2026-12-09 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `parse_case` runs outside the handler's `try`, and `json.loads` raises `RecursionError` (not `ValueError`) on deeply nested input. Posting `"[" * 100000` (under the 200,000-character cap) returns Starlette's `500 text/plain "Internal Server Error"` instead of the spec's `500 {"detail": "Intake failed."}` or a 422. No model call is made and no exception text leaks, and the page still shows "Intake failed.", hence P3.
**Suggested fix:** Catch `RecursionError` in `parse_case` and raise `IntakeError` ("is nested too deeply"), or move the `parse_case` call inside the handler's existing `try`. Add a test with deeply nested text. No current requirement is lost.
**Resolution:** Fixed 2026-12-09: `parse_case` turns `RecursionError` into the intake error "is nested too deeply to read", so the endpoint answers 422 with the usual error list. Tests cover `parse_case` and the endpoint with `"[" * 100000`. Closed 2026-12-09 by independent /audit (fresh subagent, target 3575623): `backend/intake.py` `parse_case` catches `RecursionError` from `json.loads` and raises `IntakeError` with no exception text; `test_text_that_is_not_one_json_object_is_refused` and `test_deeply_nested_text_is_a_422_not_a_crash` pass; no new defect in the repair.

### 10b/F-55 [P3] closed - No test that an undocumented date of service still returns an outcome

**File:** tests/test_intake.py:84
**Found:** 2026-12-09 by /audit (scope: current; lens: tests; independent review)
**Why it matters:** The spec's Data / contracts asks Step 1 to add a test that an undocumented or missing-date case still returns an outcome. `test_an_undocumented_date_of_service_still_parses` stops at `parse_case`; nothing drives `decide_case`, `_file_policy` and `build_review` on such a case. A manual probe through `POST /intake` with a fake call returned 200, `no_decision`, "No draft generated: the date of service is not documented", review `no_draft`, and no model call, so behavior is correct today but unguarded.
**Suggested fix:** Add an endpoint test with an undocumented `claim.date_of_service` asserting 200, `outcome == "no_decision"`, that reason, review outcome `no_draft`, one saved file and zero fake-call invocations.
**Resolution:** Fixed 2026-12-09: `test_an_undocumented_date_of_service_returns_an_outcome_without_a_call` posts such a case and asserts 200, `no_decision` with "No draft generated: the date of service is not documented", review `no_draft`, no criterion, no model call, and one saved file. Closed 2026-12-09 by independent /audit (fresh subagent, target 3575623): the test at tests/test_intake.py drives the endpoint through `decide_case`, `_file_policy` and `build_review` with a fake call and asserts zero calls; it passes.

### 10b/F-56 [P3] closed - The free-text exemption matches any app folder whose name starts with "intake"

**File:** frontend/lib/no-free-text.test.mjs:34
**Found:** 2026-12-09 by /audit (scope: current; lens: tests; independent review)
**Why it matters:** `INTAKE` is `join(APP, "intake")` with no trailing separator, so `f.startsWith(INTAKE)` would also exempt a future `app/intake-old/` or `app/intakes/` page, and the "exactly app/intake/" assertion at line 48 would pass for it too. The spec requires the exemption to be exactly `app/intake/`. No such folder exists today.
**Suggested fix:** Compare against `join(APP, "intake") + sep` (from `node:path`), or test `relative(APP, f).split(sep)[0] === "intake"`. No current requirement is lost.
**Resolution:** Fixed 2026-12-09: `INTAKE` now ends with the path separator, and the test asserts that a sibling `app/intake-old/page.tsx` is not exempt. Closed 2026-12-09 by independent /audit (fresh subagent, target 3575623): `INTAKE = join(APP, "intake") + sep`, every exemption and gate check uses it, and `npm --prefix frontend test` passes 20/20.

## Independent review

**Status:** passed
**Target commit:** 3575623c946f69979144c111067f84d03dd90c4a
**Base commit:** a383057cd21f15147da1d28d29db96868b16008c
**Base ref:** master
**Spec hash:** aaed8cb292196d576061e0a6548034333b131be110fa826d1cb7f57bb27ea9df
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-09T02:26:06Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-09T02:31:00Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

## Handoff

Review the active spec and the complete `a383057cd21f15147da1d28d29db96868b16008c..3575623c946f69979144c111067f84d03dd90c4a` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

## Commands

- `.venv/Scripts/python -m pytest -q`: pass (447 passed, 24 skipped; database tests skip with no `CDH_TEST_DATABASE_URL`)
- `npm --prefix frontend test`: pass (20/20)
- `npm --prefix frontend run lint`: pass (clean)

## Evidence

- Preconditions verified: HEAD = 3575623c946f69979144c111067f84d03dd90c4a; `git merge-base master HEAD` = a383057cd21f15147da1d28d29db96868b16008c; SHA-256 of `blueprint/context/current-feature.md` raw bytes matches Spec hash (tracked spec, no snapshot); only `blueprint/context/review.md` differed from HEAD.
- Full `a383057..3575623` delta reviewed (18 files): `backend/api.py`, `backend/decision.py`, `backend/intake.py`, `tests/test_intake.py`, `frontend/app/intake/*`, `frontend/app/review-parts.tsx`, `frontend/app/runs/[runId]/page.tsx`, `frontend/app/layout.tsx`, `frontend/app/globals.css`, `frontend/lib/intake.ts`, `frontend/lib/intake.test.mjs`, `frontend/lib/no-free-text.test.mjs`, `AGENTS.md`, `.env.example`, spec and ledger.
- Gate: API rechecks `CDH_LOCAL_INTAKE` per request; page and server action both call `intakeEnabled(process.env)`, false whenever `CDH_REPLAY=1`. Intake runs go to `var/intake/` with mode `"x"`; no database connection in the handler; 500 path returns only `{"detail": "Intake failed."}`.
- Refusals (dev/held-out ids, case-insensitive; held-out claim/remit/record content) run before any model call; values the context and deadline read are pre-checked in `parse_case`.
- `review-parts.tsx` is a faithful move of `Recommendation`, `DeadlineView`, `CheckView` and the responsibility body from the run page (diffed against the base version).
- Cross-origin browser POSTs to the API need a JSON preflight that the API does not grant; a text/plain body fails the pydantic body model, so no drive-by paid call.
- F-54, F-55, F-56 repairs re-examined and closed.

## Findings

- F-54 [P3] closed, F-55 [P3] closed, F-56 [P3] closed
- F-57 [P3] open: with the flag off, a malformed JSON body gets FastAPI's 422 before the 404 gate runs, and `/openapi.json` lists `/intake` (backend/api.py:194)
- No P0 or P1 finding is open or fixed.

## Remaining risk

- `npm --prefix frontend run build` (with and without `CDH_REPLAY=1`) was not run by this reviewer; it was outside the permitted command list.
- No live intake submission was run (paid call, not approved); the page was not exercised in a browser.
- Database tests skipped (no `CDH_TEST_DATABASE_URL`); the intake path does not touch the database.
- Earlier `fixed` entries F-49..F-53 belong to files outside this delta and were not re-examined; they still block `/complete` until a review closes them.

## Try it now

Run or do:

In PowerShell, start the API with the flag on:
`$env:CDH_LOCAL_INTAKE="1"; .venv/Scripts/python -m uvicorn backend.api:app`
Then from a second PowerShell window:
`curl.exe -s -X POST http://127.0.0.1:8000/intake -H "content-type: application/json" --data '{\"case_json\": \"{}\"}'`

Expected:

`{"detail":"Invalid case.","errors":[{"path":"case_id","message":"must be 1-40 letters, digits or hyphens"},{"path":"synthetic","message":"must be true; paste synthetic data only"},{"path":"payer_id","message":"must be \"original_medicare\""},{"path":"claim","message":"must be an object of field id -> field"},{"path":"remit","message":"must be an object of field id -> field"},{"path":"record","message":"must be an object of field id -> field"}]}`

Restart the API without `CDH_LOCAL_INTAKE` and the same request returns `{"detail":"Not Found"}`.

This proves:

The intake endpoint exists only behind the flag, and an invalid paste is refused with all of its problems listed, before any model call. Neither request costs money.
