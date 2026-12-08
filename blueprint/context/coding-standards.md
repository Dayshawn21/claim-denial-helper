# Coding Standards

> Matches the code as it exists (Python backend, pytest, JSON seed data, Next.js
> frontend).

## Project rules (from KICKOFF.md)

- Synthetic data only. No real PHI in the repo, database, traces or demo.
- The model never computes dates or renders facts. Code does both.
- The model returns a decision, cited ids and short connecting prose. Every factual
  sentence is rendered by code from stored values for those ids.
- Any number, date or duration in model prose must appear among the cited stored
  values, or the draft is blocked. Re-check at approval and export.
- Check `stop_reason` before reading model content. If no usable draft comes back,
  record "No draft generated: <reason>".
- Log on every model call: `response.model`, effort, fallback used, input/output tokens, cost.
- Never guess a missing date or fact: return what is missing.
- Eval cases under `data/cases/heldout/` are never used for prompt tuning or edited
  to fit results.

## Python

- Python 3.12+ syntax: `X | None`, built-in generics, `from __future__ import annotations`.
- Standard library first; add a dependency only for a current need.
- Type hints on public functions; `TypedDict` for dict-shaped results (see `backend/deadline.py`).
- Dates are `datetime.date`, serialized as ISO `YYYY-MM-DD`.
- Return structured results (`{"deadline", "steps"}` or `{"missing": [...]}`) for
  expected gaps; raise only for inconsistent input. Exception: dates in the record
  that run backwards are reported as not computable (`{"reversed": [...]}`, as in
  `redetermination_deadline` and the duration facts) rather than raised, because a
  raise there would discard a paid run.

## File Organization

- `backend/` - Python package (FastAPI app and domain logic as it lands)
- `frontend/` - Next.js 16 app (App Router, TypeScript, plain CSS in `app/globals.css`).
  Pages are server components that read the API through `frontend/lib/api.ts`
  (server-only, `CDH_API_URL`); client components hold UI state only. The frontend
  shows API values and never computes dates or writes fact sentences. Pure helpers in
  `frontend/lib/` are unit tested with Node's built-in test runner
  (`frontend/lib/*.test.mjs`, `npm --prefix frontend test`, no extra dependencies);
  pages are verified by lint, build and page evidence.
- `data/` - seed JSON: `policy/`, `payer/`, `codes/`, `cases/dev/`, `cases/heldout/`
- `tests/` - pytest files, `tests/test_<module>.py`

## Naming

- Modules and functions: `snake_case`; constants: `SCREAMING_SNAKE_CASE`; classes: `PascalCase`.
- Data ids: criterion ids like `L39240.CI.1.c`, field ids like `rec.conservative_care`,
  `claim.icd10`, `remit.carc`. Field ids are stable across cases.

## Data

- Seed data is JSON (stdlib-readable). Each fact is `{label, documented, value, source?}`.
- Policy chunks carry contractor, jurisdiction, document id, version, effective and end dates.
- Durations are computed from start/end dates, never stored.
- Quote CMS policy text verbatim; store CPT codes without AMA descriptors; CARC/RARC
  text as paraphrases until X12 terms are checked.
- Database access is plain parameterized SQL over psycopg 3 in `backend/db.py`:
  functions that take a connection, no ORM, no pool. The API calls those helpers
  and holds no SQL of its own.

## Testing

pytest is configured (`pyproject.toml`, `tests/`), so tests are a gate for
logic-bearing steps. The test command is in the Commands section of `AGENTS.md`.

- **What to test:** pure logic where a wrong answer is possible - date math, fact
  rendering, prose checks, version filtering, eval scoring.
- **What not to test:** UI and live model calls. Verify those with screenshots, saved
  runs and the build.
- A step that adds in-scope logic ships a passing test in the same diff; the suite
  must be green before approval and before any commit.
- An empty suite should fail, not pass.
- No live API calls in the default test run. The held-out eval is its own explicit command.

## Browser Verification

No browser test harness yet. Use the dev server and screenshots for UI evidence;
add a harness only through `/tests browser`.

## Code Quality

- No commented-out code unless specified
- No unused imports or variables
- Keep functions under 50 lines when possible

## Comments

Write code that explains itself; comment only what the code cannot say.

- Comment the **why**, not the **what**. Delete any comment that restates the code.
- No banner/header blocks, section dividers, or step-by-step narration of obvious code.
- A comment earns its place only when it captures something the code can't: a
  non-obvious decision, a gotcha, why a value is what it is, or a source citation
  (for example the Ch. 29 section behind a rule).
- Keep doc comments minimal.
- When in doubt, leave the comment out.

## Writing

- No em dashes (U+2014) in generated content: docs, comments, commit messages,
  READMEs, specs.
- Use a hyphen for `term - description` separators; rephrase prose with commas,
  parentheses, or a colon. Avoid en dashes and the ellipsis character too.
