# Feature: Review screen

**From build-plan:** feature 8
**Build attempt:** 1
**Status:** verified
**Branch:** feature/review-screen

## Goal

A Next.js review screen for one saved run. It shows the recommendation, the
redetermination deadline with its derivation steps, the responsibility reported on
the remittance, and then the cited evidence. Every cited item (the policy criterion
and each cited record field) can be clicked to show its stored value and source, so
a reviewer can open DEV-A and DEV-B and see why the recommendation changes (DEV-B's
`rec.conservative_care` is not documented).

## In scope

- `GET /runs/{run_id}` gains `review` and `review_source`: the review stored in the
  run when present, otherwise rebuilt by code (`build_review`) from the stored
  decision and the case. No model calls. (Decided by the user: the only decided
  saved runs predate feature 5 and have no stored review.)
- Scaffold the Next.js app in `frontend/` (App Router, TypeScript, ESLint, plain CSS,
  no Tailwind) and add its commands to `AGENTS.md`.
- `/` - a plain list of saved runs linking to their review screens (navigation only).
- `/runs/[runId]` - the review screen, in this order: recommendation, deadline,
  responsibility, then evidence (cited criterion and fields, rendered facts, model
  prose, documentation question, prose-check result).
- Loading, empty, not found, no-draft, review-unavailable and API-error states.

## Out of scope

- The public replay (feature 10): case picker, "saved run" labeling rules, hosting,
  free-text intake. This feature shows run metadata as plain text only.
- Editing, approval and export in the UI (the backend `approve`/`export` exist; no
  UI for them here). No database writes from the frontend.
- New live model calls or new saved runs.
- A side-by-side A/B compare view. The pair is compared by opening both runs.
- The held-out eval, README and walkthrough.
- CORS, auth, deployment config. The browser never calls FastAPI directly.
- A frontend test framework or browser test harness (`/tests browser` is opt-in).

## Build loop

`workflow.stepReview` is `feature`: build all steps, then stop once for review of the
whole feature. `workflow.checkpointCommits` is `disabled`: no checkpoint commits.
`/complete` creates the final feature commit. After each step run the checks it
names; keep the pytest suite green throughout.

## Build steps

- [x] **1. Review on the run detail endpoint.** In `backend/api.py` add a pure helper,
  for example `run_review(doc: dict, case: dict | None) -> tuple[dict | None, str | None]`,
  returning `(doc["review"], "stored")` when the doc has a dict `review`; otherwise
  `(build_review(decision, case), "rebuilt")` where `decision` is the doc's
  `case_id, outcome, action, criterion_id, field_ids, prose, reason` (and `call`);
  otherwise `(None, None)` when the case is missing, a required key is missing, or
  `build_review` raises `KeyError`/`ValueError`/`TypeError`. `get_run` loads the case
  with `db.get_case(conn, row["case_id"])` and adds `review` and `review_source` to
  the response. Dates in a rebuilt deadline serialize as ISO strings (check the
  response, FastAPI encodes `date` by default). Never include the case `label`.
  Add a second pure helper, for example `code_rule(criterion_id, codes) -> dict | None`,
  that finds a CARC/RARC code-table entry whose `criterion_id` equals the run's
  criterion id and returns `{criterion_id, code_type: "CARC" | "RARC", code,
  paraphrase}`, else `None`. `get_run` adds it as `code_rule`, using
  `db.get_code_table(conn)`. LCD criterion ids (for example `L39240.CI.1.c`) give
  `null`; the frontend resolves those through `/policy`.
  **Done when:** new tests in `tests/test_api.py` cover the helpers without a database
  (stored review returned unchanged as `stored`; a pre-feature-5 decided doc, such as
  the DEV-B gather shape, rebuilt as `rebuilt` with facts and a question; a
  `no_decision` doc rebuilt to `no_draft` with a deadline; unknown criterion id and
  missing case give `(None, None)`; `code_rule("CODE.RARC.MA130", codes)` returns
  RARC MA130 with its stored paraphrase, `code_rule("L39240.CI.1.c", codes)` and
  `code_rule(None, codes)` return `None`). A synthetic correction run (a decided
  DEV-A-shaped doc with action `correct`, criterion `CODE.RARC.MA130`, field ids
  `["remit.rarc"]`, built in the test, never a held-out case) rebuilds to outcome
  `correction_note`. When `CDH_TEST_DATABASE_URL` is set, the DB-backed tests assert
  `review`, `review_source` and `code_rule` on `GET /runs/{id}`, including that
  synthetic correction run loaded into the test schema (MA130 code rule present) and
  the LCD appeal run (`code_rule` null). `.venv/Scripts/python -m pytest` passes.

- [x] **2. Scaffold the frontend and the runs list.** Remove `frontend/.gitkeep` and
  run `create-next-app@latest` into `frontend/` (confirm current flags with `--help`;
  intent: TypeScript, App Router, ESLint, no Tailwind, no `src/`, npm, `@/*` alias,
  no git init). Strip the starter page and assets. Add `frontend/lib/api.ts`
  (server-only: import `server-only` if it ships with the installed Next, otherwise
  keep it imported only from server components) with typed fetch helpers for
  `/runs`, `/runs/{id}`, `/cases/{id}` and `/policy?date_of_service=`, using
  `process.env.CDH_API_URL ?? "http://127.0.0.1:8000"` and `cache: "no-store"`.
  Helpers return a result the page can branch on: data, not found (404, and 422 for
  a malformed id), or unavailable (network error, 5xx) without echoing the API body
  or URL to the page. `/` lists runs newest first: case id, timestamp, action or
  decision outcome, linking to `/runs/{id}`; empty list shows "No saved runs. Load
  them with scripts/load_db.py."; unavailable shows "The API is not reachable." Add
  `loading.tsx` for the route segment. Update `AGENTS.md` Commands: frontend setup
  (`npm --prefix frontend install`), dev server (`npm --prefix frontend run dev`,
  needs the API running; `CDH_API_URL` overrides the API address), and a Verify
  command (`.venv/Scripts/python -m pytest` then `npm --prefix frontend run lint`
  then `npm --prefix frontend run build`); replace the "No build, lint or Verify
  command yet" note. Update the File Organization line in `coding-standards.md`.
  **Done when:** `npm --prefix frontend run lint` and `npm --prefix frontend run build`
  pass, and with the API running against a seeded database `/` lists the saved runs
  (screenshot or page text as evidence; record it as not run if no database is
  available).

- [x] **3. Review screen.** `frontend/app/runs/[runId]/page.tsx` (server component;
  `params` is a Promise in current Next, check the installed version). Fetch the run
  and its case; show `notFound()` for a missing or malformed id and an error message
  for an unavailable API. Sections, in order:
  1. Header: case id and case title, run timestamp, model id, effort, cost (or
     "not recorded" when null), and the review source ("Saved review" or "Rebuilt by
     code from the saved decision").
  2. Recommendation: action (correct / gather / appeal), review outcome and status,
     and `reason` when present. `no_decision` / `no_draft` shows the stored
     "No draft generated: <reason>" text and no evidence section. A `blocked` review
     always shows its `reason`. It lists prose-check mismatches only when `check`
     has them, and shows "Prose check was not run" when `check` is null (an appeal
     blocked by `appeal_problem` before the check).
  3. Deadline: the date and each derivation step, or "Deadline not computable" with
     the `missing` items. Rendered from the API values only; the frontend does no
     date math.
  4. Responsibility: `display_label` as the heading, group code, group label and
     responsibility, the `note`, or the `missing` text when the group code is absent
     or unknown. Never shows a party the API did not return.
  5. Evidence: rendered facts (`review.facts` text), model prose, the documentation
     question when present, and the prose-check result (passed, each mismatch, or
     "Prose check was not run" when `check` is null).
  `review` null shows "Review unavailable for this run" with the stored decision
  fields. All text renders as React text nodes; no `dangerouslySetInnerHTML`.
  **Done when:** lint and build pass, and with the API running the DEV-A decided run
  shows an appeal recommendation with deadline steps and responsibility, and the
  DEV-B decided run shows gather with the documentation question (evidence as in
  step 2, or recorded as not run).

- [x] **4. Clickable cited evidence.** In the evidence section list the cited
  criterion id and each cited field id as buttons (a small client component holding
  only open/closed state; data comes in as props from the server page). Each button
  has `aria-expanded` and `aria-controls` and toggles an inline region directly
  below it, so keyboard and screen reader use work without focus moves. A field
  region shows: label, field id, "Documented" or "Not documented in the record",
  the stored value (strings, numbers, booleans, `null` as "none", arrays as lists,
  objects as label/value rows, recursively), and the source document and date, or
  "No source recorded". A cited field id absent from the case shows "Field not in
  this case record". The criterion region resolves in this order, each with its own
  message:
  1. Code-rule citation (run `code_rule` is not null, for example
     `CODE.RARC.MA130`): shows the code type and code ("RARC MA130"), the stored
     paraphrase, and the note "Project paraphrase, not official X12 text". No
     policy lookup.
  2. Date of service missing (`claim.date_of_service` absent, undocumented or null):
     "Date of service is missing, so policy evidence cannot be selected." No policy
     lookup.
  3. Policy lookup unavailable (network error or 5xx from
     `/policy?date_of_service=`): "Policy text could not be loaded: the API is not
     reachable." Never reported as missing evidence.
  4. Lookup succeeded, no chunk with that `criterion_id`: "Criterion text not found
     in the policy in effect on <date of service>."
  5. Found: title, document id, version, contractor, jurisdiction, effective and
     end dates, section, summary, the verbatim text, and the URL as a link only when
     it starts with `https://` or `http://`.
  **Done when:** lint and build pass, and these manual checks against a seeded
  database, with page text (or screenshots) recorded as evidence, all pass:
  - DEV-A decided appeal run: clicking `rec.conservative_care` shows "Documented",
    the two care entries (physical therapy and naproxen, 2026-07-06 to 2026-08-17)
    and the source "Physical therapy discharge summary, 2026-08-17".
  - DEV-B decided gather run: the same click shows "Not documented in the record"
    and no value.
  - DEV-A run: clicking `L39240.CI.1.c` shows its verbatim policy text and version.
  These three checks are required for sign-off. They cannot be recorded as "not
  run": if no seeded database is available, the step stays unchecked and the
  feature stays pending until they are done. The code-rule path is covered by the
  step 1 tests (the synthetic correction run); there is no saved correction run to
  click, and this feature adds none.

## Files / areas

- `backend/api.py` - `run_review` and `code_rule` helpers; `get_run` adds `review`,
  `review_source`, `code_rule`.
- `tests/test_api.py` - helper tests (no DB) and DB-backed assertions.
- `frontend/` - new Next.js app: `app/layout.tsx`, `app/page.tsx`, `app/loading.tsx`,
  `app/runs/[runId]/page.tsx`, `app/runs/[runId]/loading.tsx`, an evidence client
  component (for example `app/runs/[runId]/evidence.tsx`), `lib/api.ts`, plain CSS in
  `app/globals.css`.
- `AGENTS.md` (Commands), `blueprint/context/coding-standards.md` (File Organization,
  a short Next.js note).
- Unchanged and reused: `backend/review.py` (`build_review`), `backend/db.py`
  (`get_case`, `get_run`, `policy_in_effect`), `backend/responsibility.py`.

## Data / contracts

`GET /runs/{run_id}` response (existing keys unchanged):

- `review` - object or `null`. Shape is `backend.review.Review`: `case_id`, `action`,
  `criterion_id`, `field_ids[]`, `status` (draft | approved | blocked | no_draft),
  `outcome` (appeal_draft | documentation_question | correction_note | blocked |
  no_draft), `facts[]` (`{ref, text}`), `prose`, `question`, `check`
  (`{passed, mismatches[]}` or null), `deadline` (`{deadline: "YYYY-MM-DD", steps[]}`
  or `{missing[]}`), `reason`.
- `review_source` - `"stored"` | `"rebuilt"` | `null` (null exactly when `review` is null).
- `code_rule` - `{criterion_id, code_type: "CARC" | "RARC", code, paraphrase}` when
  the run's criterion id matches a code-table entry's `criterion_id` (today only
  `CODE.RARC.MA130`), else `null`. Read from the code table in the database.

The rebuild uses the current code (`build_review` resolves the criterion from the
seed policy files); it is a view, never written back. Other endpoints are used as
they are: `GET /runs` (summary list), `GET /cases/{id}` (`{case, responsibility}`,
no answer key), `GET /policy?date_of_service=YYYY-MM-DD`.

Frontend config: `CDH_API_URL` (server-side only, default `http://127.0.0.1:8000`).
No browser-exposed API URL, no `NEXT_PUBLIC_` variables.

## Testing

- pytest: step 1 helper tests run without a database; DB-backed endpoint assertions
  run only when `CDH_TEST_DATABASE_URL` is set (memory note: export it per command;
  the test Neon branch is seeded).
- Frontend: `npm --prefix frontend run lint` and `npm --prefix frontend run build`.
  No frontend unit tests (coding standards: UI is verified by build and screenshots).
- UI evidence: dev server plus page text or screenshots against a seeded database.
  The list and review-screen checks in steps 2 and 3 may be recorded as not run if
  no database is available. The three step 4 evidence clicks are required for
  sign-off and cannot be. No live model calls anywhere in this feature.

## Notes for the AI

- Hard rules: the frontend never computes dates or writes fact sentences; it shows
  API values. Synthetic data only. No writes.
- Keep the responsibility wording: the label is "Responsibility reported on the
  remittance", a display of what the remittance said, not a ruling.
- The latest DEV-A runs are `no_decision` (spend cap). The decided runs to check are
  DEV-A 2026-12-05T03:19:55Z (appeal) and DEV-B 2026-12-05T03:20:14Z (gather); their
  database ids come from `GET /runs`.
- Visual style is undecided in the overview; use a plain, readable layout with
  system fonts and enough contrast. Do not invent a design system.
- Run the frontend scaffolder only inside `frontend/` (empty after removing
  `.gitkeep`), never at the repo root.
- No em dashes in docs, comments or UI copy.

## Verification record

Recorded 2026-12-07 by `/implement`.

- Verify: `.venv/Scripts/python -m pytest` with `CDH_TEST_DATABASE_URL` set: 265 passed
  (243 passed, 20 skipped without it before the F-21 fix; 245 passed, 20 skipped after).
  `npm --prefix frontend run lint`: clean. `npm --prefix frontend run build`: compiled,
  TypeScript passed, routes `/` and `/runs/[runId]` dynamic.
- Live evidence, API (`uvicorn backend.api:app`) on the Neon test branch and
  `npm --prefix frontend run dev`, page text read through Playwright:
  - `/` lists six runs newest first; DEV-B run 6 `gather`, DEV-A run 2 `appeal`, the
    others `no_decision`; each links to `/runs/{id}`.
  - `/runs/2` (DEV-A decided, review rebuilt): "Appeal", `appeal_draft` / `draft`,
    deadline 2027-01-25 with six steps, CO / Contractual Obligation / Provider (per
    remittance), six facts, prose check passed.
  - `/runs/6` (DEV-B decided, rebuilt): "Gather documentation", `documentation_question`,
    the documentation question for L39240.CI.1.c.
  - `/runs/5` (no_decision, saved review): "No decision", `no_draft`, the stored
    "No draft generated: blocked_by_cap: ..." reason, deadline, no evidence section.
  - `/runs/abc`: 404 page.
  - Step 4 required clicks, all passed: on run 2 `rec.conservative_care` shows
    "Documented", the physical therapy and naproxen entries (2026-07-06 to 2026-08-17)
    and source "Physical therapy discharge summary, 2026-08-17"; on run 6 the same
    button shows "Not documented in the record", no value, "No source recorded"; on
    run 2 `L39240.CI.1.c` shows version R5, effective 2026-04-16 and the verbatim text.
  - Browser console: no errors on the review pages (one favicon 404 on `/`).
- Findings raised by review before sign-off (F-21 P1, F-22 P1, F-23 P2) are fixed and
  await `/audit`. F-21 changed `backend/review.py` (optional `policy` for
  `find_criterion`/`build_review`), which the spec listed as unchanged; F-22 added
  `frontend/lib/review.ts`.
- Not part of this feature: the whitespace-only line in `data/codes/carc_rarc.json`
  (left from a Feature 1 exercise) is uncommitted and should stay out of the feature
  commit. `frontend/AGENTS.md` is written by `next dev` (Next.js agent rules) and
  recreates itself if removed.
- Second review pass (F-24, F-25, F-26, all P2) fixed: the rebuild reads the database
  code table (`codes` passed through `run_review`/`build_review`), and
  `frontend/lib/review.ts` aligns deadline validation with rendering and renders saved-run
  values defensively. After these fixes: pytest with the test database 266 passed; lint
  and build clean; API restarted on the new code and the three required step 4 clicks
  repeated on runs 2 and 6 with the same results and no console errors.
- Audit pass (current, all lenses) closed F-20, F-24, F-25, F-26 and raised F-27 to F-29
  (P3), now fixed: `findField` uses own keys only (moved to `frontend/lib/review.ts`),
  `_policy_for` has direct tests, and the scaffold `frontend/README.md` is deleted.
  After these fixes: pytest with the test database 274 passed; lint and build clean; run 2
  evidence clicks repeated in the browser.



<!-- blueprint:completion {"schemaVersion":2,"specBytes":18354,"specSha256":"7a69676dbc33a66d4fef79f9172c52fbfc93c00de1b8e22671e38867eadea2a5","branch":"refs/heads/feature/review-screen","head":"19d1ae60bcf0ce886604bc4adbc8069e0a52f772","baseRef":"refs/heads/master","baseCommit":"19d1ae60bcf0ce886604bc4adbc8069e0a52f772","sourceTree":"75b74517ea5e5463c3e671b257d212f01ce2493f","landing":"local-merge","absentOptional":[]} -->

## Findings

### 8/F-20 [P3] closed - A case whose payer rule or code table is missing gives an untyped 500

**File:** backend/api.py:76
**Found:** 2026-12-06 by /audit (scope: current; lenses: quality, security, performance, tests; independent review)
**Why it matters:** `get_case` passes `db.get_payer_rule(...)` and `db.get_code_table(conn)` straight to `responsibility`, and both return `None` when the row is absent. `responsibility` then indexes `payer_rule["responsibility_display_label"]` (backend/responsibility.py:16) and `codes["group_codes"]`, raising `TypeError`. The response is Starlette's plain-text "Internal Server Error", outside the spec's `{"detail": ...}` error contract. No secret leaks, and `load_seed` writes cases, payer rules and the code table in one transaction, so this needs a partly loaded or hand-edited database.
**Suggested fix:** In `get_case`, when either lookup returns `None`, raise `HTTPException(500, "Database error.")` (or return the responsibility view with `missing` naming the absent rule/table), and add a unit test with `get_conn` overridden. No current requirement is lost.
**Resolution:** Fixed 2026-12-07, test-first. `get_case` in `backend/api.py` now reads the payer rule and code table first and raises `HTTPException(500, "Database error.")` when either is missing, the same fixed JSON message as other database errors, before calling `responsibility`. Test: `test_case_with_missing_lookup_is_a_json_500` (parametrized over a missing payer rule and a missing code table; `get_conn` overridden, no database needed) failed first with a plain-text 500 and now passes. Full suite 235 passed, 15 skipped; with `CDH_TEST_DATABASE_URL` the Feature 7 test files give 35 passed. Awaiting `/audit` to close. Closed 2026-12-07 by /audit (scope: current; all lenses): `get_case` in `backend/api.py` still raises `HTTPException(500, "Database error.")` when the payer rule or code table is missing, before `responsibility` runs; `test_case_with_missing_lookup_is_a_json_500` passes. No new defect in the repair.

### 8/F-21 [P1] closed - Rebuilt facts can cite an inapplicable policy version

**File:** backend/api.py:72
**Found:** 2026-12-07 by /audit (scope: current, lens: quality)
**Why it matters:** With a synthetic DEV-B service date of 2000-01-01, the rebuild produced a draft citing L39240.CI.1.c effective 2026-04-16. The review builder reads the local criterion by ID while the evidence route reads date-filtered database policy.
**Suggested fix:** Resolve the criterion once from the applicable database policy or code table and use it for fact rendering and the prose check. Return review unavailable if the citation cannot be resolved. Cover an out-of-range service date.
**Resolution:** Fixed 2026-12-07 (feature 8, before sign-off). `find_criterion` and `build_review` in `backend/review.py` take an optional `policy` (the chunks to search); `_recheck` now takes the resolved criterion, so fact rendering and the prose check use the same chunk. `api.run_review(doc, case, policy)` rebuilds with the chunks `db.policy_in_effect` returns for the case's documented date of service (none when it is missing or invalid), the same date-filtered policy the evidence panel reads. A policy criterion not in effect raises in `find_criterion` and the run shows "Review unavailable"; code rules still resolve from the code table. Default callers (`scripts/decide.py`, approve, export) keep the full seed search. Tests: `test_rebuild_refuses_a_criterion_not_in_effect_on_the_date_of_service` (DEV-B copy with service date 2000-01-01 gives `(None, None)`), `test_a_code_rule_needs_no_policy_in_effect`. Re-reviewed and closed 2026-12-07.

### 8/F-22 [P1] closed - A partial stored review crashes the detail page

**File:** frontend/app/runs/[runId]/page.tsx:72
**Found:** 2026-12-07 by /audit (scope: current, lens: quality)
**Why it matters:** The importer accepts a review object with only outcome and status, and the API returns it unchanged. The page calls map on the absent field_ids and fails before rendering its fallback.
**Suggested fix:** Check that the stored shape is renderable before selecting the review UI. Use the existing unavailable view when it is incomplete and cover the partial object already used in the helper test.
**Resolution:** Fixed 2026-12-07 (feature 8, before sign-off). New `renderableReview` in `frontend/lib/review.ts` checks every field the page reads (strings, arrays of strings, facts, deadline, check and its mismatches) and returns null otherwise; the run page uses it and falls back to the "Review unavailable" view, with the header saying "Saved review is incomplete". Checked by running the module with Node: the `{outcome, status}` object from the helper test returns null, a complete review and the `{missing}` deadline and null check shapes are accepted. No frontend test runner exists (out of scope for feature 8). Re-reviewed and closed 2026-12-07.

### 8/F-23 [P2] closed - A passing prose check overstates what was verified

**File:** frontend/app/runs/[runId]/page.tsx:230
**Found:** 2026-12-07 by /audit (scope: current, lens: quality)
**Why it matters:** The checker compares extracted numbers, dates, durations and codes. The DEV-B prose "The patient completed conservative care." passes even though the record lacks that documentation. Saying every value is cited gives reviewers broader assurance than the result supports.
**Suggested fix:** Describe the actual check, for example "Passed. No uncited numbers, dates, durations or codes detected."
**Resolution:** Fixed 2026-12-07 (feature 8, before sign-off). The pass message now reads "Passed. No uncited numbers, dates, durations, or codes detected." and the fail message names the same four kinds. Seen on the DEV-A and DEV-B review pages. Re-reviewed and closed 2026-12-07.

### 8/F-24 [P2] closed - Rebuilt correction notes and their evidence read different code tables

**File:** backend/review.py:51
**Found:** 2026-12-07 by /audit (scope: current)
**Why it matters:** Rebuilding a correction uses the seed MA130 paraphrase for facts and checking. The evidence panel uses the database paraphrase. Verified different text by supplying an updated database-table fixture.
**Suggested fix:** Pass the database rule into the rebuild and reuse it for the evidence response.
**Resolution:** Fixed 2026-12-07 (feature 8), test-first. `find_criterion` and `build_review` in `backend/review.py` take an optional `codes` table; `api.run_review(doc, case, policy, codes)` passes the code table `get_run` reads from the database, the same one `code_rule` uses for the clickable citation (an absent table resolves no code rule rather than falling back to the seed file). Default callers keep the seed file. Test: `test_rebuilt_correction_uses_the_code_table_it_is_given` (an edited MA130 paraphrase appears in both the rebuilt fact and `code_rule`) failed first and passes. Awaiting `/audit` to close. Closed 2026-12-07 by /audit (scope: current; all lenses): `get_run` reads the code table once and passes it to both `run_review` (through `build_review`/`find_criterion`) and `code_rule`; an absent table gives `{}`, so no seed fallback. `test_rebuilt_correction_uses_the_code_table_it_is_given` passes. No new defect.

### 8/F-25 [P2] closed - A mixed deadline shape passes validation and crashes the renderer

**File:** frontend/lib/review.ts:15
**Found:** 2026-12-07 by /audit (scope: current)
**Why it matters:** A stored deadline with a date, valid steps, and missing set to null passes the validator in Node. DeadlineView chooses the missing branch on property presence and calls map on null.
**Suggested fix:** Validate the missing branch whenever that key exists, matching the renderer.
**Resolution:** Fixed 2026-12-07 (feature 8). `renderableReview` in `frontend/lib/review.ts` now applies the renderer's own rule: when a `missing` key is present the deadline must be the missing shape (an array of strings), otherwise a date and string steps. `{deadline, steps, missing: null}` is rejected and the page falls back to "Review unavailable". Checked by running the module with Node (no frontend test runner). Awaiting `/audit` to close. Closed 2026-12-07 by /audit (scope: current; all lenses): `renderableReview` (frontend/lib/review.ts:13) and `DeadlineView` (page.tsx:184) now branch on the same `"missing" in deadline` test, and the missing branch requires a string array. No new defect.

### 8/F-26 [P2] closed - The unavailable view assumes an imported field list is an array

**File:** frontend/app/runs/[runId]/page.tsx:175
**Found:** 2026-12-07 by /audit (scope: current)
**Why it matters:** A run file with field_ids stored as a nonempty string can be imported in its JSON document. If its review is unavailable the page calls join on the string and fails to show the stored decision.
**Suggested fix:** Check the raw decision values consumed by the fallback and show a missing or invalid value when the field list has the wrong shape.
**Resolution:** Fixed 2026-12-07 (feature 8). New `shownText` and `shownList` in `frontend/lib/review.ts` render saved-run values for the unavailable view: strings, numbers and booleans as text, string arrays joined, null as "none", anything else as "not readable". `field_ids` as a string and an object `reason` now show "not readable" instead of crashing. Checked with Node. Awaiting `/audit` to close. Closed 2026-12-07 by /audit (scope: current; all lenses): the unavailable view renders every saved-run value through `shownText`/`shownList` (page.tsx:169-177), which never call methods on or render non-primitive values. No new defect.

## Try it now

Run (PowerShell, from the project folder; two windows; serves the throwaway test database, never your real one, and makes no model call):

Window 1, the API:

```powershell
$env:DATABASE_URL = (Select-String '^CDH_TEST_DATABASE_URL=' .env).Line.Split('=',2)[1].Trim("'`"")
.venv/Scripts/python -m uvicorn backend.api:app
```

Window 2, the review screen:

```powershell
npm --prefix frontend run dev
```

Then open http://localhost:3000 in a browser:

- The home page lists the saved runs, newest first. Open run 2 (DEV-A, appeal).
- The page reads top to bottom: recommendation, redetermination deadline with its steps, responsibility reported on the remittance, then evidence.
- Click `rec.conservative_care`: it opens "Documented", the physical therapy and naproxen entries from 2026-07-06 to 2026-08-17, and the source "Physical therapy discharge summary, 2026-08-17".
- Click `L39240.CI.1.c`: it opens the verbatim criterion text, revision R5, effective 2026-04-16.
- Go back and open run 6 (DEV-B, gather documentation). The same conservative-care field shows "Not documented in the record".
- Open http://localhost:3000/runs/abc: the 404 page, "This page could not be found."

Stop both servers with Ctrl+C and close the windows, so `DATABASE_URL` does not stay set.

Expected: the test database must already hold the seed and the saved runs (`scripts/load_db.py` run against it). With the API stopped, the screen shows "The API is not reachable" instead of a crash.

This proves:

A reviewer can see what the system recommends and why, and can open every cited case field and policy criterion to check it against the record.
