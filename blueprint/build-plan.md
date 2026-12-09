# Build Plan

Follows the build order in `KICKOFF.md`. Run `/feature` to spec the next unchecked
item. Do not renumber completed features.

## Your features

- [x] 1. **Seed data** - L39240/A58993 policy chunks, payer rule, codes, dev pair (A/B differ in one fact), 13 labeled held-out cases, validation tests
- [x] 2. **Redetermination deadline** - pure Python per Ch. 29 §310.2 with observed federal holidays, the five required tests
- [x] 3. **Model call wrapper** - Opus 5.5 with thinking and explicit effort, no server-side fallback, stop_reason/refusal handling, per-call logging, daily spend cap
- [x] 4. **Decision call on the dev pair** - structured output: action, criterion id, field ids, short connecting prose; developed only on DEV-A/DEV-B
- [x] 5. **Code-rendered facts and prose check** - facts rendered from stored values; block prose numbers/dates/durations not among cited values; re-check at approval and export ("six weeks" to "six months" regression)
- [x] 6. **Repeatability check** - 5 runs of each dev case agree on the decision
- [x] 7. **Storage and API** - FastAPI + Postgres for cases, policy chunks filtered by date of service, saved runs; responsibility from group code
  - [x] 7a. **Postgres storage** - schema, idempotent seed and saved-run loader, policy chunks filtered by date of service (plain SQL + psycopg; hosted Postgres such as Neon via `DATABASE_URL`)
  - [x] 7b. **API** - FastAPI read endpoints for cases, policy in effect, saved runs; responsibility from group code
- [x] 8. **Review screen** - Next.js view with recommendation, deadline, responsibility and clickable cited evidence
- [x] 9. **Held-out eval** - one pytest command, run once, markdown results table with counts and one line per miss
- [x] 10. **Public replay** - case picker over saved runs labeled with model id, effort and cost; no free text; local free-text intake behind a flag
  - [x] 10a. **Public replay** - case picker over saved runs labeled "saved run" with model id, effort and cost; no free text; the public build reads exported JSON, no API or database
  - [x] 10b. **Local intake** - local-only free-text intake behind a flag, never in the public build (to be specced)
- [x] 11. **README and walkthrough** - results table at the top, 60-second video, résumé bullet filled with real numbers

> TODO (confirm): items 3-6 split KICKOFF's single "decision call plus code-rendered
> facts" step into four slices, and item 7 is new (KICKOFF names the stack but no step for it).
