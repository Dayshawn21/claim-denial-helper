# Feature: Postgres storage

**From build-plan:** feature 7a
**Build attempt:** 1
**Branch:** feature/postgres-storage
**Status:** verified

## Goal

Put the seed data and saved runs into Postgres so feature 7b (API) and later
features read from one store. Cases, policy chunks, the payer rule, the code table
and saved runs get tables. One command loads them idempotently, and a query returns
the policy chunks in effect on a date of service. The database is hosted Postgres
(Neon or any other), reached only through `DATABASE_URL`.

## In scope

- `psycopg[binary]>=3.2` as a dependency; plain SQL, no ORM (resolves the
  coding-standards TODO).
- `backend/schema.sql`: tables `cases`, `policy_chunks`, `payer_rules`,
  `code_tables`, `saved_runs`, written to be re-runnable (`CREATE TABLE IF NOT EXISTS`).
- `backend/db.py`: connect from `DATABASE_URL`, apply the schema, upsert seed
  rows, import saved runs, and read helpers including `policy_in_effect(conn, dos)`.
- `scripts/load_db.py`: applies the schema, loads every seed file under `data/`
  (dev and held-out cases, policy, payer, codes), and imports `var/runs/*.json`.
  Prints counts. Running it twice changes nothing.
- Tests against a throwaway schema, skipped when `CDH_TEST_DATABASE_URL` is unset.
- `AGENTS.md` Commands and `.env.example` updated.

## Out of scope

- FastAPI app, endpoints, and the responsibility view (7b).
- Changing `scripts/decide.py` or `scripts/repeat.py` to write to the database.
  They keep writing JSON to `var/runs/`, and the loader imports those files.
- Approval/export state and stored edits (overview TODO; no feature needs them yet).
- Keyword search or pgvector.
- Creating the Neon account or project. You do that and paste the URL into `.env`.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then stop for one review at
the end. Checkpoint commits are disabled. `/complete` makes the feature commit.

## Build steps

1. [x] **Dependency and connection.** Add `psycopg[binary]>=3.2` to
   `pyproject.toml` and the AGENTS.md setup command. Add `backend/db.py` with a
   `connect(url=None)` that reads `DATABASE_URL` through the existing
   `backend/env.py` loading and raises a clear `RuntimeError` naming the variable
   when it is unset. The message never includes the URL. Add `DATABASE_URL=` and
   `# CDH_TEST_DATABASE_URL=` to `.env.example` with a one-line note that Neon URLs
   need `sslmode=require`.
   **Done when:** unit tests cover the unset-variable error, and the message holds
   no URL text; `pytest` passes.

2. [x] **Schema.** Write `backend/schema.sql` and `db.apply_schema(conn)`. Tables
   (key columns plus the full source document as `jsonb`; a retrieved document
   equals the parsed source JSON, so the locked field ids are kept. Postgres
   normalizes whitespace and key order, which no reader depends on):
   - `cases(case_id text PK, split text NOT NULL CHECK (split IN ('dev','heldout')), payer_id text NOT NULL, doc jsonb NOT NULL)`
   - `policy_chunks(criterion_id text NOT NULL, effective_date date NOT NULL, document_id text NOT NULL, end_date date NULL, doc jsonb NOT NULL, PRIMARY KEY (criterion_id, effective_date))`, so a later revision of a criterion adds a row instead of overwriting the earlier text
   - `payer_rules(payer_id text PK, doc jsonb NOT NULL)`
   - `code_tables(name text PK, doc jsonb NOT NULL)`, with the one row `carc_rarc`
   - `saved_runs(id bigserial PK, source_file text UNIQUE NOT NULL, case_id text NOT NULL, ts timestamptz NOT NULL, decision_outcome text NOT NULL, action text NULL, criterion_id text NULL, review_outcome text NULL, response_model text NULL, effort text NOT NULL, cost_usd numeric NULL, prompt_sha256 text NOT NULL, doc jsonb NOT NULL)`, with an index on `(case_id, ts)`. `decision_outcome` (`decided` | `no_decision`) records whether the model made a decision; `review_outcome` records what review produced, and is null for runs saved before review existed
   **Done when:** a DB test applies the schema twice to an empty throwaway schema
   without error and finds all five tables.

3. [x] **Seed loading.** `db.load_seed(conn, data_dir)` reads the same files that
   `backend/decision_context.py` and `tests/test_seed_data.py` read. It upserts
   (`INSERT ... ON CONFLICT DO UPDATE`; policy chunks conflict on
   `(criterion_id, effective_date)`) in one transaction, so a failure leaves
   nothing half-loaded, and returns per-table counts. Read helpers:
   `get_case(conn, case_id)`, `list_cases(conn, split=None)`, `get_payer_rule`,
   `get_code_table`.
   **Done when:** DB tests show 15 cases (2 dev, 13 held-out), every policy chunk
   from `L39240_R5_JF.json`, one payer rule and one code table. Loading twice gives
   the same counts. `get_case("DEV-A")` equals the parsed JSON file.

4. [x] **Policy in effect by date of service.**
   `db.policy_in_effect(conn, dos: date) -> list[dict]` uses
   `effective_date <= dos AND (end_date IS NULL OR dos <= end_date)`, ordered by
   `criterion_id`. This matches the inclusive rule in
   `decision_context.policy_in_effect`.
   **Done when:** a DB test checks that the SQL helper and the Python helper return
   the same chunks for DEV-A's and DEV-B's dates of service, and an empty list for
   a date before the earliest `effective_date`. A revision test injects two
   revisions of one criterion with different `text` and adjacent ranges (old
   `end_date` = day before new `effective_date`) and asserts the returned `text`,
   not only the criterion id, on the old revision's last day and the new
   revision's first day. Reloading the seed keeps both revisions.

5. [x] **Saved-run import.** `db.import_runs(conn, runs_dir)` reads
   `*.json` from a runs directory and inserts with
   `ON CONFLICT (source_file) DO NOTHING`, since runs are immutable. It accepts both
   saved-run formats: the feature 4 format (no `review` key; four of the six
   current files) and the current `scripts/decide.py:save_run` format (with
   `review`). Columns come from the top level for every run: `case_id`, `ts`,
   `outcome` -> `decision_outcome`, `action`, `criterion_id`, `response_model`,
   `effort`, `cost_usd`, `prompt_sha256`. `review_outcome` is `review.outcome`
   when `review` is present, else null. Required keys: `case_id`, `ts`, `outcome`,
   `effort`, `prompt_sha256`. A file that is not valid JSON or lacks a required
   key is skipped and reported by name. The rest still load. Read helpers:
   `list_runs(conn, case_id=None)` (newest first) and `get_run(conn, id)`.
   **Done when:** DB tests import, from a temp dir, one feature-4-format fixture
   (a decided DEV-B `gather` run with no `review`), one current-format fixture
   built with `save_run`, and one broken file. Two rows load with the right
   `decision_outcome`, `action`, `criterion_id` and `review_outcome` (null for the
   old run), and the broken file is reported. A second import adds nothing, and
   both rows keep their original `id`s and documents (each `doc` equals its parsed
   file). `list_runs("DEV-A")` is ordered newest first.

6. [x] **Loader command and docs.** `scripts/load_db.py` connects, applies the
   schema, loads the seed, imports runs (default `var/runs/`, or `--runs-dir`,
   because a worktree's `var/` is empty and the real runs live in the main
   checkout), and prints the counts and any skipped files. It exits non-zero on a connection or load failure, with a message that
   holds no URL. Add the command to AGENTS.md Commands, noting that it writes to the
   database in `DATABASE_URL` and makes no model calls.
   **Done when:** a test runs `main()` against the throwaway schema and checks the
   printed counts and exit code 0. A test with no URL checks exit non-zero and that
   the output holds no URL. Then run `pytest` with and without
   `CDH_TEST_DATABASE_URL`.

## Files / areas

- `pyproject.toml`, `AGENTS.md` (Commands), `.env.example`
- `backend/schema.sql`, `backend/db.py` (new)
- `scripts/load_db.py` (new)
- `tests/test_db.py`, `tests/test_load_db_script.py` (new)
- Reads: `data/**`, `var/runs/*.json`, `backend/decision_context.py`, `backend/env.py`, `scripts/decide.py`

## Data / contracts

- `DATABASE_URL`: a libpq URL. It is a secret: never printed, logged, put in an
  error message, or committed. `.env` is already git-ignored.
- `CDH_TEST_DATABASE_URL`: a separate database or Neon branch for tests. Tests
  never use `DATABASE_URL`.
- `jsonb` docs keep the seed and run content: a retrieved doc equals the parsed
  source JSON (Postgres normalizes whitespace and key order). Key columns are
  copies used for filtering. The doc is the source of truth.
- Policy rows are keyed by `(criterion_id, effective_date)`; each revision of a
  criterion is its own row. This project has one jurisdiction, so no contractor
  column joins the key.
- Saved runs come in two formats (with and without `review`). `decision_outcome`
  and `review_outcome` are separate columns so "the model decided" and "the draft
  passed review" stay distinct.
- Dates are ISO `YYYY-MM-DD` and become `date` columns. Run `ts` is ISO 8601 with
  a UTC offset.
- Held-out cases, including their `label`, are stored for feature 9. Nothing in
  this feature sends them to a model. 7b decides what the API exposes.
- Synthetic data only (coding standards). The loader reads only `data/` and
  `var/runs/`.

## Testing

- Default `pytest` (no `CDH_TEST_DATABASE_URL`): the DB tests are skipped with a
  reason. Unit tests for `connect` errors and loader exit codes still run. No
  network, no model calls.
- With `CDH_TEST_DATABASE_URL`: a fixture creates schema `cdh_test_<random hex>`,
  sets `search_path` to it, and drops it `CASCADE` afterward. Real tables are never
  touched.
- Completion evidence: one run against the throwaway schema showing a second load
  keeps the same records and run ids, both run formats are readable, and each
  boundary service date returns the right policy text. Loading the real
  `DATABASE_URL` stays a separate approval.
- No browser tests: no UI.

## Notes for the AI

- Keep `backend/db.py` small: functions that take a `psycopg.Connection`, no
  classes or pools. Use `psycopg.types.json.Jsonb` for doc params and
  parameterized SQL only, never string formatting with values. The test schema
  name is generated hex, quoted with `psycopg.sql.Identifier`.
- Reuse `decision_context` paths/readers rather than duplicating file paths.
  `load_case` refuses held-out cases, so read those files directly in the loader.
- Do not change `decide.py`, `repeat.py`, or any seed file.
- Neon may idle-suspend. A first connection can take a few seconds. Do not add
  retry machinery.
- Ask before running the loader against the user's real `DATABASE_URL`. It writes
  to their database.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":10776,"specSha256":"c8f57242f0bec03cb25b7bb6f38e519ff71f9d65f5891213c52e5defac28eb7a","branch":"refs/heads/feature/postgres-storage","head":"18d6b9bbcbd29ca1a948dac3b449b9fc6529eaa3","baseRef":"refs/heads/master","baseCommit":"d4ca488ae8e9d330449dea81a8001a9bdd7d4605","sourceTree":"ae9c6b577efb99fbdf720fb414f263297263f1b2","landing":"local-merge","absentOptional":[]} -->

## Findings

### 7a/F-16 [P2] closed - A malformed database URL can leak part of the password through `db.connect`

**File:** backend/db.py:38
**Found:** 2026-12-05 by /audit (scope: current; lens: security; independent review)
**Why it matters:** `connect` hides only `psycopg.OperationalError`. A URL that libpq cannot parse raises `psycopg.ProgrammingError` instead, and its message quotes the offending part of the connection string. Reproduced locally with a synthetic URL whose password holds an unencoded `%` (common when a password is pasted unencoded): the raised error text contained the password marker. `scripts/load_db.py` catches `psycopg.Error` and prints only the class name, so the loader is safe today. Any other caller of `db.connect` gets the raw message: the test fixtures (a pytest traceback for a bad `CDH_TEST_DATABASE_URL`) and the 7b API next. The spec contract says the URL never appears in an error message.
**Suggested fix:** In `connect`, catch `psycopg.Error` (or add `psycopg.ProgrammingError`) and raise the same URL-free `RuntimeError` with `from None`, for example "DATABASE_URL is not a valid connection string." Add a unit test with a malformed URL whose password holds a marker. No current requirement is lost.
**Resolution:** Fixed on `feature/postgres-storage`: `connect` in `backend/db.py` also catches any other `psycopg.Error` and raises "DATABASE_URL is not a valid connection string." with `from None`. Test `test_malformed_url_hides_the_password` in `tests/test_db.py` uses a real unparseable URL. Closed 2026-12-05 by independent review of 18d6b9b: `backend/db.py:41-43` catches any other `psycopg.Error` after `OperationalError` and raises a URL-free `RuntimeError` with `from None`; the test passes and asserts neither the password marker nor the host appears and the cause is suppressed. No new defect introduced.

### 7a/F-17 [P3] closed - A mistyped `--runs-dir` imports nothing without saying so

**File:** scripts/load_db.py:31
**Found:** 2026-12-05 by /audit (scope: current; lens: quality; independent review)
**Why it matters:** `import_runs` globs `runs_dir`, and a folder that does not exist yields no files, so the loader prints `runs imported this time: 0` and exits 0. The spec expects `--runs-dir` to point at the main checkout's `var/runs/` from a worktree, so a typo in that path looks the same as "everything was already imported".
**Suggested fix:** In `load_db.main`, when `args.runs_dir` is not a directory, print an error naming the folder and return 1 (or print a warning). Add one test. No current requirement is lost.
**Resolution:** Fixed on `feature/postgres-storage`: `load_db.main` fails with "runs folder not found" and exit 1, before connecting, when a `--runs-dir` given on the command line is not a folder. A missing default `var/runs` still loads seed data with 0 runs. Test `test_missing_runs_dir_fails_before_connecting` in `tests/test_load_db_script.py`. Closed 2026-12-05 by independent review of 18d6b9b: `scripts/load_db.py:28-30` returns 1 with the folder named before `db.connect` is called; the default `var/runs` may still be absent. The test passes. No new defect introduced.

## Independent review

**Status:** passed
**Target commit:** 18d6b9bbcbd29ca1a948dac3b449b9fc6529eaa3
**Base commit:** d4ca488ae8e9d330449dea81a8001a9bdd7d4605
**Base ref:** master
**Spec hash:** c8f57242f0bec03cb25b7bb6f38e519ff71f9d65f5891213c52e5defac28eb7a
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-05T20:11:33Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-05T20:14:04Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `d4ca488ae8e9d330449dea81a8001a9bdd7d4605..18d6b9bbcbd29ca1a948dac3b449b9fc6529eaa3` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD`, `git merge-base master HEAD`, `git status --porcelain --ignored`, `sha256sum blueprint/context/current-feature.md`: pass (HEAD, merge base and spec hash match the request; the spec is tracked; only `blueprint/context/review.md` differed from the target)
- `.venv/Scripts/python -m pytest` without `CDH_TEST_DATABASE_URL`: pass (205 passed, 8 database tests skipped with reason)
- `.venv/Scripts/python -m pytest` with `CDH_TEST_DATABASE_URL` exported from `.env` for that command only (`DATABASE_URL` never used): pass (213 passed)
- `.venv/Scripts/python -m pytest --collect-only -q tests/test_db.py tests/test_load_db_script.py`: pass (14 tests; the imported `test_schema` fixture is not collected as a test)
- Wrong-typed run probe of `db.import_runs` in a throwaway `cdh_test_<hex>` schema, dropped afterward: reproduced F-18

### Evidence

- Reviewed the full delta: `backend/db.py`, `backend/schema.sql`, `scripts/load_db.py`, `tests/test_db.py`, `tests/test_load_db_script.py`, `pyproject.toml`, `.env.example`, `AGENTS.md`, `blueprint/build-plan.md`, `blueprint/context/findings.md` and the spec; read `backend/env.py`, `backend/decision_context.py` and `scripts/decide.py:save_run` for reuse, the inclusive date rule and the current run format.
- Schema matches the spec column for column, including the `(criterion_id, effective_date)` key, the `split` check and the `(case_id, ts)` index.
- All SQL with values is parameterized; the only f-string SQL uses constant table and column names; the test schema name is generated hex quoted with `sql.Identifier`.
- `connect` hides the URL for both connection failures and unparseable URLs (`from None`); the loader prints only the error class for driver errors. No test can reach `DATABASE_URL`: unset-URL tests patch `load_env`, DB tests pass explicit test-schema URLs, and the runs-dir test patches `connect`.
- `policy_in_effect` SQL matches the Python inclusive rule; DB tests cover DEV-A/DEV-B dates, the pre-effective empty case, and revision boundary text after a reseed.
- Run import covers both formats, broken JSON, missing keys and a bad timestamp string; a reimport keeps ids and docs; `list_runs` orders newest first with an id tiebreak.
- F-16 and F-17 repairs re-examined in `backend/db.py` and `scripts/load_db.py`: original defects gone, no new defect.
- Performance: row-by-row upserts over 15 cases, the policy chunks, one payer rule, one code table and a handful of runs; acceptable at this scale.

### Findings

- F-18 [P3] open: a run file with a wrong-typed `ts` or `effort` stops the run import and the loader does not name the file
- F-16 [P2] closed, F-17 [P3] closed (repairs verified)

### Remaining risk

- No lint, typecheck, build or Verify command is declared; none ran.
- The loader was not run against the real `DATABASE_URL` (separate approval per the spec).
- Neon pooled URLs ignore `options=-c search_path`; the DB tests rely on the documented direct URL and were run only against the configured test URL.
- The `blueprint/context/coding-standards.md` TODO for the database access layer is still present; the spec's file list does not include it, so it is left for `/complete` or a later update.
- Dashboard activity was not published: this reviewer was limited to writing `findings.md` and `review.md`.

## Try it now

Run (PowerShell, from this worktree; points the loader at the throwaway test database, never your real one, and makes no model call):

```powershell
$env:DATABASE_URL = (Select-String '^CDH_TEST_DATABASE_URL=' .env).Line.Split('=',2)[1]
.venv/Scripts/python scripts/load_db.py --runs-dir ../../../var/runs
.venv/Scripts/python scripts/load_db.py --runs-dir ../../../var/runs
.venv/Scripts/python scripts/load_db.py --runs-dir ../../../var/runz
Remove-Item Env:DATABASE_URL
```

Expected:

- First load prints `cases: 15`, `policy_chunks: 12`, `payer_rules: 1`, `code_tables: 1`, `saved_runs: 6` and `runs imported this time: 6` (on a test database that has not been loaded before), and exits 0.
- Second load prints the same table counts and `runs imported this time: 0`.
- The mistyped `runz` folder prints `Load failed: runs folder not found: ../../../var/runz` and exits 1 without connecting.
- No output line contains any part of the database URL.

This proves:

The loader creates the tables, loads the seed data and the main checkout's saved runs, reloads without duplicating anything, and rejects a mistyped runs folder.
