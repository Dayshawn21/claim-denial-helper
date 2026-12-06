# Feature: API

**From build-plan:** feature 7b
**Build attempt:** 1
**Branch:** feature/api
**Status:** verified

## Goal

Serve the data stored in 7a over a small read-only FastAPI app, so the review
screen (8) and the public replay (10) read from one place. Endpoints list and
fetch cases, return the policy chunks in effect on a date of service, and list
and fetch saved runs. Each case response carries the responsibility computed in
code from the remittance group code. The eval's answer key (`label`) never leaves
the backend.

## In scope

- `fastapi` and `uvicorn` as dependencies; one app in `backend/api.py`.
- `backend/responsibility.py`: pure function from case, payer rule and code
  table to a responsibility view.
- GET endpoints: `/cases`, `/cases/{case_id}`, `/policy`, `/runs`, `/runs/{run_id}`.
- Error handling that never puts the database URL or driver messages in a response.
- Dev server command in AGENTS.md; resolve the coding-standards database TODO.

## Out of scope

- CORS, the Next.js app and any UI (8). The API is read by tests and `curl` until then.
- Write endpoints, approval/export state, stored edits, live generation, free-text
  intake (KICKOFF: no free text and no live generation in the public demo).
- Authentication or roles (KICKOFF: role-based access is out of v1). Every
  endpoint is read-only over synthetic data.
- Deadline computation in responses. The saved run already carries its deadline
  result; a case-level deadline endpoint waits for a feature that needs it.
- Deployment and hosting (overview TODO).
- F-18 (wrong-typed run file stops the import) and the `.env` loading gap in the
  DB tests; both stay for a `/fix`.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then stop for one review at
the end. Checkpoint commits are disabled. `/complete` makes the feature commit.

## Build steps

1. [x] **App, connection and errors.** Add `fastapi` and `uvicorn` to
   `pyproject.toml` dependencies and install them. Check whether
   `fastapi.testclient.TestClient` imports with the installed packages; if it
   needs `httpx`, add it to the `dev` extra only. Create `backend/api.py` with
   `app = FastAPI(title="Claim Denial Helper API")` and a dependency `get_conn()`
   that opens `db.connect()` per request and closes it afterward (no pool; Neon may
   idle-suspend, and the first request can take a few seconds). Exception handlers:
   `RuntimeError` from `db.connect` -> 503 `{"detail": "Database unavailable."}`;
   any other `psycopg.Error` -> 500 `{"detail": "Database error."}`. Neither
   response includes the exception text.
   **Done when:** unit tests (no database) override `get_conn` to raise each error
   and assert the status, the exact `detail`, and that a URL-shaped secret in the
   exception message does not appear in the body. `pytest` passes.

2. [x] **Responsibility in code.** `responsibility(case, payer_rule, codes) -> dict`
   reads field `remit.group_code` and looks it up in `codes["group_codes"]`.
   Result always has `display_label` and `note` (payer rule
   `responsibility_display_label` and `responsibility_note`), `source_field_id`
   (`"remit.group_code"`), `group_code`, `group_label` and `responsibility`.
   When the field is undocumented or its value is not in the table, `group_label`
   and `responsibility` are null and `missing` names the reason
   (`"remit.group_code is not documented"` or `"group code <X> is not in the code
   table"`). Never guess a party.
   **Done when:** unit tests cover CO, PR, OA, PI, an undocumented group code and an
   unknown code, using the seed payer rule and code table files. `pytest` passes.

3. [x] **Case endpoints.**
   - `GET /cases?split=dev|heldout` -> 200, a list of `{case_id, split, title}`
     ordered by `case_id`. `split` is optional; any other value -> 422.
   - `GET /cases/{case_id}` -> 200 `{"case": <stored doc without its top-level
     "label" key>, "responsibility": <step 2 view>}`. Unknown id -> 404
     `{"detail": "Case not found."}`. Field-level `label` keys (human field names)
     stay.
   **Done when:** DB tests (throwaway schema, seed loaded, `get_conn` overridden)
   show 15 cases, 2 for `split=dev`, 13 for `split=heldout`, 422 for `split=x`;
   DEV-A's `case` equals its JSON file minus `label`; its responsibility is CO /
   "Provider (per remittance)"; no response for any of the 15 cases contains
   `expected_action`; an unknown id gives the 404 body.

4. [x] **Policy in effect.** `GET /policy?date_of_service=YYYY-MM-DD` -> 200, the
   chunk docs from `db.policy_in_effect`, ordered by `criterion_id`; `[]` when none
   apply. Missing or malformed date -> 422.
   **Done when:** DB tests show the endpoint returns the same chunks as
   `db.policy_in_effect` for DEV-A's date of service, `[]` for a date before the
   earliest `effective_date`, and 422 for `2026-13-01` and for no parameter.

5. [x] **Saved runs.**
   - `GET /runs?case_id=<id>` -> 200, newest first (the `db.list_runs` order), each
     `{id, case_id, ts, decision_outcome, action, criterion_id, review_outcome,
     response_model, effort, cost_usd}`. `case_id` is optional; an id with no runs
     gives `[]`.
   - `GET /runs/{run_id}` -> 200, those fields plus `source_file`,
     `prompt_sha256` and `doc` (the stored run JSON). Unknown id -> 404
     `{"detail": "Run not found."}`; a non-integer id -> 422.
   - `ts` is ISO 8601 with a UTC offset; `cost_usd` is a JSON number or null.
   **Done when:** DB tests import the two run formats from a temp dir (reuse the 7a
   fixtures) and check the list order and fields, `case_id` filtering, the detail
   `doc` equals the source file, and the 404 and 422 cases.

6. [x] **Docs and final checks.** Add to AGENTS.md Commands: `Dev server:
   .venv/Scripts/python -m uvicorn backend.api:app` (serves
   http://127.0.0.1:8000, reads `DATABASE_URL`, read-only, no model calls), and
   update the "No dev server" sentence. Update the Setup install line with the new
   packages. In `blueprint/context/coding-standards.md`, replace the database TODO
   with the decision already made in 7a: plain SQL over psycopg 3, functions that
   take a connection, no ORM.
   **Done when:** `pytest` passes with and without `CDH_TEST_DATABASE_URL`. Then,
   with `DATABASE_URL` set in the shell to the test database (never the real one),
   the dev server answers `GET /cases/DEV-B` and `GET /policy?date_of_service=`
   DEV-B's date with 200, recorded as completion evidence.

## Files / areas

- `pyproject.toml`, `AGENTS.md` (Commands), `blueprint/context/coding-standards.md`
- `backend/api.py`, `backend/responsibility.py` (new)
- `tests/test_api.py`, `tests/test_responsibility.py` (new)
- Reads: `backend/db.py`, `backend/env.py`, `data/codes/carc_rarc.json`,
  `data/payer/original_medicare.json`, `tests/test_db.py` (fixtures to reuse)

## Data / contracts

- All endpoints are GET, return JSON, and change nothing.
- Errors use FastAPI's `{"detail": ...}` shape: 404 for an unknown case or run,
  422 for invalid parameters (FastAPI's validation body), 503 when the database
  cannot be reached, 500 for any other database error. No response contains the
  database URL, host, user or a driver message.
- Case `label` (the eval answer key) is removed from every case response, dev and
  held-out alike (user decision, 2026-12-05). Feature 9 reads labels directly.
- Responsibility is a display of the remittance, labeled with the payer rule's
  `responsibility_display_label` ("Responsibility reported on the remittance") and
  its note. It is not a ruling on whether the patient can be billed (KICKOFF).
- Stored docs are returned as stored (`jsonb`); dates inside them stay ISO strings.
- The database is the one in `DATABASE_URL`. Tests never use it: they override
  `get_conn` with a connection to a throwaway schema on `CDH_TEST_DATABASE_URL`.

## Testing

- Default `pytest`: the responsibility and error-handler tests run with no
  database; API tests that need data are skipped with the 7a reason. No network,
  no model calls.
- With `CDH_TEST_DATABASE_URL`: API tests reuse the 7a `test_schema` fixture, load
  the seed, and call the app through `TestClient` with `get_conn` overridden.
- Completion evidence: the step 6 dev-server check against the test database.
- No browser tests: no UI.

## Notes for the AI

- Keep `backend/api.py` thin: each endpoint calls an existing `db` read helper and
  shapes the result. Do not add SQL to the API module.
- Use plain dicts or small Pydantic response models only where they keep the
  documented shape; no extra layers.
- Stripping `label` happens in one place in the API, so a later endpoint cannot
  forget it.
- Do not change `backend/db.py` beyond what an endpoint needs; F-18 is out of scope.
- Ask before pointing anything at the real `DATABASE_URL`.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":8993,"specSha256":"5d918ead7c5e4713bf68550de4e28ce48e05367e179871c88d89faf14d44e4ee","branch":"refs/heads/feature/api","head":"f1084ea65313d979d28bd3682219134a0a122084","baseRef":"refs/heads/master","baseCommit":"b47833eb82b54f9db520001a677b0e098c791755","sourceTree":"ececdabfc0678e9b649df2b007f8794384cc80fe","landing":"local-merge","absentOptional":[]} -->

## Findings

_No findings were resolved by this work item. The independent review raised F-19 [P3] and F-20 [P3]; both stay open in the live ledger._

## Independent review

**Status:** passed
**Target commit:** f1084ea65313d979d28bd3682219134a0a122084
**Base commit:** b47833eb82b54f9db520001a677b0e098c791755
**Base ref:** master
**Spec hash:** 5d918ead7c5e4713bf68550de4e28ce48e05367e179871c88d89faf14d44e4ee
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-06T03:03:51Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-06T03:07:22Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `b47833eb82b54f9db520001a677b0e098c791755..f1084ea65313d979d28bd3682219134a0a122084` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD`, `git merge-base master f1084ea`, `sha256sum blueprint/context/current-feature.md`, `git status --porcelain --untracked-files=all`: pass (HEAD, merge base and spec hash match the request)
- `.venv/Scripts/python -m pytest -q`: pass (217 passed, 15 skipped: database tests)
- `.venv/Scripts/python -m pytest -q` with `CDH_TEST_DATABASE_URL` set to the throwaway test database: pass (232 passed)

### Evidence

- Delta reviewed: AGENTS.md, backend/api.py, backend/responsibility.py, blueprint/context/coding-standards.md, blueprint/context/current-feature.md, pyproject.toml, tests/test_api.py, tests/test_responsibility.py, plus callers/contracts in backend/db.py, backend/env.py and backend/schema.sql.
- Answer key: `label` is stripped in one place (`_public_case`); saved run docs under var/runs contain no `expected_action`/`expected_criterion_id`, so `/runs/{id}` does not leak it.
- Errors: `db.connect` wraps driver errors in `RuntimeError` with fixed text, mapped to 503; other `psycopg.Error` maps to 500 with fixed text; tests assert no URL fragments in either body. All SQL stays parameterized in backend/db.py.
- Untracked `.playwright-mcp/` (browser-tool console log, empty page snapshot) and `.vscode/settings.json` (one editor setting) predate the request, are not imported by code, tests or config, and were judged local tool output outside the review scope; not modified.

### Findings

- F-19 [P3] open: `/runs` fetches every stored run doc only to drop it
- F-20 [P3] open: a missing payer rule or code table gives an untyped 500

### Remaining risk

- Untracked `.playwright-mcp/` and `.vscode/` differ from the target; a strict freshness check that counts every untracked path may call this receipt stale until they are removed or git-ignored.
- Step 6 dev-server check (uvicorn against the test database) was not rerun here; no dev server was started per the review rules.
- No lint, typecheck, build or security-scanner command is declared, so none ran.
- No authentication on the API is by spec (KICKOFF: out of v1); held-out cases are served without `label` by user decision.

## Try it now

Run (PowerShell, from the project folder; serves the API from the throwaway test database, never your real one, and makes no model call):

```powershell
$env:DATABASE_URL = (Select-String '^CDH_TEST_DATABASE_URL=' .env).Line.Split('=',2)[1].Trim("'`"")
.venv/Scripts/python -m uvicorn backend.api:app
```

Then open, in a browser:

- http://127.0.0.1:8000/cases - 15 cases, each with `case_id`, `split` and `title`.
- http://127.0.0.1:8000/cases/DEV-B - the case with no top-level `label`, and responsibility `CO` / "Provider (per remittance)".
- http://127.0.0.1:8000/policy?date_of_service=2026-09-01 - 12 policy chunks.
- http://127.0.0.1:8000/runs - the saved runs, newest first, with UTC timestamps ending `+00:00`.
- http://127.0.0.1:8000/cases/NOPE - 404 `{"detail": "Case not found."}`.

Stop the server with Ctrl+C and close the window, so `DATABASE_URL` does not stay set.

Expected: no response contains `label` at the top of a case, `expected_action`, or any part of the database URL. The test database must already hold the seed (`scripts/load_db.py` run against it); otherwise every endpoint returns 500 `{"detail": "Database error."}`.

This proves:

The read-only API serves cases without the answer key, the responsibility reported on the remittance, the policy in effect on a date, and saved runs, and its errors never expose the database URL.
