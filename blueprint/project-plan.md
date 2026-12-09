# Project Plan

> Adopted from `KICKOFF.md`, which stays the full brief. This file is the summary
> the Blueprint workflow reads. When the two disagree, `KICKOFF.md` wins.

## 1. Problem - What problem are we solving?

Billing staff facing a claim denial have to decide whether to correct the claim,
gather more documentation, or appeal. Claim Denial Helper helps billing staff decide
whether to correct a claim, gather documentation, or appeal. It shows the evidence
behind that decision and drafts an appeal for human review when the record supports one.

v1 is a small, honest portfolio project: one working demo, one small held-out eval,
and one easy way to see it.

## 2. Users - Who is this for?

- **Billing staff** reviewing medical-necessity denials (the product's intended user).
- **Reviewers of the portfolio** (hiring managers) who open the public replay, click
  cited evidence, and read the results table.

## 3. Features - What does the MVP need?

- Recommend one action per denial: `correct`, `gather` or `appeal`.
- Cite the policy criterion id and case-record field ids behind the recommendation;
  every cited item is clickable and shows its stored value.
- Draft an appeal letter only when the record supports one; otherwise ask a specific
  question about the missing documentation.
- Render every factual sentence in code from stored values; block any draft whose
  prose contains a number, date or duration not among the cited values. Re-check
  edits at approval and export.
- Compute the redetermination deadline in code (Ch. 29 §310.2), or report the missing date.
- Show "Responsibility reported on the remittance" from the CARC group code.
- Held-out eval: one pytest command writes a markdown results table with counts
  ("X of Y") for action and evidence, plus one line per miss.
- Public replay of saved runs: case picker, no free text, labeled "saved run" with
  model id, effort and generation cost. Free-text intake only locally behind a flag.

Out of v1: 835/EDI parsing, multiple payers, audit log, eval dashboard, Langfuse,
role-based access, a public "re-run live" button.

## 4. Data - What are we storing?

- **Policy chunks** - LCD L39240 (R5) and billing article A58993 (R6), Noridian JF,
  one chunk per criterion with contractor, jurisdiction, document id, version,
  effective and end dates. Filtered to the version in effect on the date of service.
- **Payer rule** - Original Medicare, contractor, redetermination parameters.
- **Codes** - the few CARC/RARC/group codes the cases use, as paraphrases.
- **Cases** - synthetic claim, remittance and record fields with stable ids; dev pair
  plus 13 labeled held-out cases.
- **Saved runs** - model output, rendered facts, check results, and per-call logs
  (`response.model`, effort, fallback used, input/output tokens, cost).

Synthetic data only. No real PHI anywhere: repo, database, traces or demo.

## 5. Tech - What stack are we using?

- **Backend:** Python + FastAPI. Built so far: `backend/deadline.py` (stdlib only).
- **Database:** Postgres; pgvector only if retrieval outgrows plain keyword search.
- **Frontend:** Next.js (not scaffolded yet).
- **Model:** `claude-opus-5-5` via the official `anthropic` Python SDK. Thinking always
  on, `output_config.effort` set explicitly, structured outputs (`output_config.format`)
  or `strict: true` tools with `tool_choice: auto` (forced tool choice returns 400).
  No server-side fallback: each attempt is billed and the daily spend cap can only
  bound one (changed 2026-12-08, finding F-16).
  Check `stop_reason` before reading content.
- **Tests:** pytest.

## 6. Monetize - How will this make money?

It won't. This is a résumé/portfolio project.

## 7. UI/UX - How should this look and feel?

A review screen: recommendation, deadline and responsibility up top; cited evidence
as clickable items that show the stored value and source; the A/B pair makes it
obvious why the recommendation changes. Saved-run label with model id, effort and cost.

> TODO (confirm): visual style, any reference designs.

## 8. Deployment - Where and how will this ship?

Public site is a static-feeling replay of saved results; no live generation is exposed.

The public replay reads exported JSON (`frontend/data/replay.json`, written by
`scripts/export_replay.py`), not the FastAPI/Postgres backend (decided 2026-12-08).

> TODO (confirm): host for the Next.js replay (for example Vercel).

Env vars by name (local only): `ANTHROPIC_API_KEY`, `DATABASE_URL`, a daily spend cap
setting, and the local free-text intake flag.

## 9. Usage model and constraints (optional)

- Public demo is internet-facing but read-only: no free text, no writes to the database.
  Any editing is off or kept in browser state.
- Live generation runs only locally, behind a daily spend cap, logged from the first call.
- Synthetic data only; no PHI.
- The model never computes dates or renders facts; code does both.
