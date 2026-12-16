# AGENTS.md

Instructions for AI coding agents working in this project. This is the cross-tool
entry point. Codex, Google Antigravity, and OpenCode read `AGENTS.md`. Other
compatible tools do too. Claude Code reads `CLAUDE.md`, which imports this file,
so there is a single source of truth.

Claude Code, Codex, and every other AI tool must not add AI attribution to
commits or pull requests, including AI `Co-Authored-By` trailers or generated-by
signatures. Preserve genuine human attribution. See
[Commit and PR attribution](blueprint/context/ai-interaction.md#commit-and-pr-attribution)
for optional tool settings.

## What this is

Claim Denial Helper helps billing staff decide whether to correct a claim, gather
documentation, or appeal. It shows the evidence behind that decision and drafts an
appeal for human review when the record supports one. Résumé/portfolio project:
Original Medicare, one LCD (L39240, Noridian JF), synthetic data only. The full
brief and hard rules are in `KICKOFF.md`.

This project is built with the **AI Blueprint**, a workflow layer, not an
app skeleton. To start a new project, scaffold the app first in an empty folder
(create-next-app, Vite, etc.), then overlay these files on top. Never run a
framework scaffolder inside a directory that already holds the blueprint files
(`AGENTS.md`, `CLAUDE.md`, `.agents/`, `.claude/`, `blueprint/`); it fails
because the directory isn't empty.

The workflow is defined by the local skills and context files below.

## Proportional engineering

Build for established requirements, not hypothetical scale, threats, or future
flexibility. Reuse existing code, the standard library, native platform features,
and installed dependencies before adding machinery.

- Unknown scale or extensibility defaults to the smaller reversible design. Do
  not infer enterprise, multi-tenant, hostile-user, or compliance requirements.
- Derive trust and data-integrity boundaries from actual reachability: untrusted
  input, auth/session/ownership, shared persisted data, destructive operations,
  payments, secrets, and sensitive data.
- Ask only when an unknown materially changes behavior, architecture, persisted
  data, interoperability, a real security boundary, or cost. Otherwise choose the
  simplest repository-native implementation.
- Add an abstraction, dependency, service, configuration surface, compatibility
  layer, or security mechanism only for a current requirement.
- Simplicity never removes real trust-boundary validation, data-loss prevention,
  accessibility, explicit security requirements, configured tests, or project rules.
- Stack-specific template standards apply only when the project uses that stack.

## Read these when relevant

- `blueprint/config.json` - deterministic project workflow settings
- `blueprint/workflow.md` - workflow reference for configuration, skills, dashboard activity, and checks
- `blueprint/context/project-overview.md` - the project's source of truth
- `blueprint/context/coding-standards.md` - read before changing code
- `blueprint/context/ai-interaction.md` - read when running the Blueprint workflow
- `blueprint/context/current-feature.md` - the one feature or fix being built in this checkout

Reuse relevant context already loaded in the session. Claude Code imports only
this file; its Blueprint skills load the other files on demand.

## Workflow

Build one feature or fix at a time, behind review gates. The feature
loop is `/feature` -> `/implement` -> `/check` -> `/audit current` ->
`/complete`; approve the Feature spec before Implement. Each command is a local
skill at `.agents/skills/<skill>/SKILL.md` or `.claude/skills/<skill>/SKILL.md`
that carries its own instructions. Claude Code and Google Antigravity use slash
commands such as `/feature`, Codex uses `$feature`, and other tools can follow
the matching `SKILL.md` when asked.

Skills: `adopt`, `audit`, `blueprint-doctor`, `blueprint-status`, `brief`,
`check`, `ci`, `complete`, `debug`, `discovery`, `explore`, `feature`, `fix`,
`implement`, `onboard`, `overview`, `prototype`, and `tests`, plus the
explicit-only `autopilot` and `continuous`.

- Keep one active work item per checkout. Parallel work needs its own clone or
  Git worktree and branch; never replace another worker's active spec.
- `blueprint/config.json` can make review or verification stricter and tune
  local workflow settings. It never grants permission to commit, merge, push,
  deploy, publish, send, delete data, waive a failing check, or accept a finding.
- Never create or edit `blueprint/.state/run.json` directly. Tracked skills
  record dashboard activity through the managed helper.

## Commands

Python backend with a local virtualenv in `.venv/` (Windows paths shown; use
`.venv/bin/python` on macOS/Linux).

- Setup: `python -m venv .venv` then `.venv/Scripts/python -m pip install "anthropic>=2.17.0" "psycopg[binary]>=3.2" "fastapi>=0.165" "uvicorn>=0.55" "pytest>=8"`
- Test: `.venv/Scripts/python -m pytest` (no live API calls; database tests skip unless `CDH_TEST_DATABASE_URL` points at a throwaway Postgres database or Neon branch, direct connection, where each test works in its own temporary schema)
- Load the database: `.venv/Scripts/python scripts/load_db.py [--runs-dir PATH]` (writes to the Postgres database in `DATABASE_URL`, such as Neon; applies the schema, upserts the seed data under `data/`, imports saved runs from `var/runs/` or `--runs-dir`; safe to rerun; makes no model calls; run against your real database only with approval)
- Dev server: `.venv/Scripts/python -m uvicorn backend.api:app` (serves the read-only API at http://127.0.0.1:8000 from the database in `DATABASE_URL`; GET `/cases`, `/cases/{case_id}`, `/policy?date_of_service=YYYY-MM-DD`, `/runs`, `/runs/{run_id}`; makes no model calls)
- Secrets and local settings: copy `.env.example` to `.env` (git-ignored); shell variables win
- Live smoke call (costs money, run only with approval): `.venv/Scripts/python scripts/smoke_call.py`
- Decision call on one dev case (costs money, run only with approval): `.venv/Scripts/python scripts/decide.py DEV-A` (prints the decision, saves the run to `var/runs/`; held-out cases are refused)
- Repeatability check (always 10 live calls, costs money, run only with approval): `.venv/Scripts/python scripts/repeat.py` (exactly 5 runs each of DEV-A and DEV-B, no shorter round; exits 0 only when each case's runs agree on action and criterion and match the label; each call reserves its worst-case cost against the daily cap, so a full round needs a cap of at least spend so far plus the round (about $0.40) plus one worst-case call (about $0.39), or it stops partway; saves runs to `var/runs/` and a summary to `var/repeatability/`; stops at the first call the spend cap blocks)
- Repeat held-out cases (one live call per run, about $0.04 each, costs money, run only with approval): `.venv/Scripts/python scripts/repeat_heldout.py HO-03 HO-14 --runs 3` (runs each named held-out case `--runs` times, default 5, and prints whether its decisions agree and match the label; saves runs to `var/repeat-heldout/`, never `var/runs/`, so they stay out of the database and the replay; stops at the first call the spend cap blocks; never touches `eval/heldout-results.md`)
- Held-out eval (14 live calls, run once, costs money, run only with approval): `.venv/Scripts/python -m pytest tests/test_heldout_live.py --run-heldout-eval -s` (skipped in the default test run; refuses to start, before any call, if `var/heldout-eval.started`, `eval/heldout-results.md` or a saved `HO-*` run already exists, if the held-out files are not exactly HO-01..HO-14, if no passed repeatability check matches the current prompt and effort `high`, or if today's spend plus all 14 worst-case calls (about $5.41) exceeds the daily cap; writes `eval/heldout-results.md` and saves the runs to `var/runs/`)

Model calls go through `backend/llm.py`. They are refused unless
`CDH_DAILY_SPEND_CAP_USD` is set, and logged to `var/model_calls.jsonl`
(override with `CDH_CALL_LOG`).

- Frontend setup: `npm --prefix frontend install` (Next.js 16, App Router, TypeScript, plain CSS)
- Frontend dev server: `npm --prefix frontend run dev` (http://localhost:3000; needs the API dev server running; `CDH_API_URL` overrides the API address, default http://127.0.0.1:8000; the browser never calls the API directly)
- Export the public replay: `.venv/Scripts/python scripts/export_replay.py` (reads the database in `DATABASE_URL` through the API's own endpoints and writes `frontend/data/replay.json`, which is committed; writes nothing to the database and makes no model calls; leaves the old file on any error; rerun after loading new runs)
- Public replay build: set `CDH_REPLAY=1`, then `npm --prefix frontend run build` and `npm --prefix frontend run start` (every read comes from `frontend/data/replay.json`; no API or database needed; the pages accept no free text)
- Local intake (each submission is one live model call that costs money; run only with approval): set `CDH_LOCAL_INTAKE=1` for both the API dev server (shell or the root `.env`) and `npm --prefix frontend run dev` (shell), then open http://localhost:3000/intake and paste a synthetic case JSON shaped like `data/cases/` (seeded and held-out cases are refused). The run is saved to `var/intake/`, never to the database or `var/runs/`, so the replay export never includes it. Without the flag, `/intake` and `POST /intake` are 404, and the `/intake` page is always 404 with `CDH_REPLAY=1`
- Frontend tests: `npm --prefix frontend test` (Node's built-in test runner over `frontend/lib/*.test.mjs`; no extra dependencies)
- Record the walkthrough video: `npm --prefix frontend run record-walkthrough` (needs the public replay build running at http://localhost:3000, or `CDH_WALKTHROUGH_URL`, localhost only, and Playwright's Chromium, installed once with `npx --prefix frontend playwright install chromium`; plays the shot list in `frontend/lib/walkthrough.mjs`, writes `var/walkthrough-video/walkthrough.webm`, then re-encodes it in the same Chromium as `walkthrough.mp4` for GitHub, which rejects WebM; no model calls, uploads nothing)
- Verify: `.venv/Scripts/python -m pytest` then `npm --prefix frontend test` then `npm --prefix frontend run lint` then `npm --prefix frontend run build`

Browser testing is also opt-in. Run `/tests browser` or `$tests browser` to add
or normalize a browser harness and document its exact command as `Browser
tests`. Check and Continuous Mode can then reuse it without installing tooling
mid-feature.
