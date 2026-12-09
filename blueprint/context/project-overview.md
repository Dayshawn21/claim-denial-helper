# Claim Denial Helper - Project Overview

<!-- blueprint:source-hash a65c041759c3c375e729603e8f291ac72c588d0e2f502b2a3d35b4a662a3b4d6 -->

> Claim Denial Helper helps billing staff decide whether to correct a claim, gather documentation, or appeal. It shows the evidence behind that decision and drafts an appeal for human review when the record supports one.

Full brief and hard rules: `KICKOFF.md` (wins over this file if they disagree).

## Problem

A billing team facing a medical-necessity denial (CO-50) has to choose between
correcting the claim, gathering documentation, or appealing, and the evidence for
that choice is split between payer policy and the medical record. This tool links
each recommendation to the exact policy criterion and record fields, and only
drafts an appeal when the record supports one. v1 is a small, honest portfolio
project: one demo, one held-out eval, one easy way to see it.

## Users

- **Billing staff** - get a recommendation, the cited evidence, the filing deadline, and an appeal draft or a specific documentation question.
- **Portfolio reviewers** - open the public replay, pick a seeded case, click evidence, read the results table. Read-only.

## Usage model

- Public demo is internet-facing and read-only: seeded-case picker, no free text, no database writes. Editing is off or browser-state only.
- Live generation runs only locally, behind a daily spend cap, logged from the first call. Free-text intake is local-only behind a flag.
- Synthetic data only. No real PHI in repo, database, traces or demo.
- The model never computes dates or renders facts; code does both.
- Out of v1: 835/EDI parsing, multiple payers, audit log, eval dashboard, Langfuse, role-based access, public "re-run live".

## Features

1. [x] **Seed data** - L39240/A58993 policy chunks, payer rule, codes, dev pair (A/B differ in one fact), 13 labeled held-out cases.
2. [x] **Redetermination deadline** - `backend/deadline.py`: notice + 5 days (or documented receipt) + 120 days, rolled past weekends and observed federal holidays (Ch. 29 §310.2); returns `{deadline, steps}` or `{missing}`.
3. **Model call wrapper** - one place for Opus 5.5 calls: thinking on, explicit effort, no server-side fallback (its attempts can't be bounded by the cap), `stop_reason` check, per-call log, daily spend cap.
4. **Decision call on the dev pair** - **headline feature.** Structured output with action, criterion id, field ids and short prose; tuned only on DEV-A/DEV-B.
5. **Code-rendered facts and prose check** - facts rendered from stored values; block prose numbers/dates/durations not among cited values; re-check at approval and export.
6. **Repeatability check** - 5 runs of each dev case agree on the decision.
7. **Storage and API** - FastAPI + Postgres for cases, policy chunks filtered by date of service, saved runs; responsibility from group code.
8. **Review screen** - Next.js: recommendation, deadline, responsibility, clickable cited evidence.
9. **Held-out eval** - one pytest command, run once; markdown table with "X of Y" counts and one line per miss.
10. **Public replay** - split in two:
    - 10a. **Public replay** - case picker over saved runs labeled "saved run" with model id, effort and cost; no free text; the public build reads exported JSON, no API or database.
    - 10b. **Local intake** - local-only free-text intake behind a flag, never in the public build (not specced yet).
11. **README and walkthrough** - results table at the top, 60-second video, résumé bullet with real numbers.

## Data model

Seed data lives as JSON under `data/`; feature 7 loads it into Postgres. Shapes
below are what exists in the seed files plus what the plans require of runs and logs.

### Field (shared shape for every case fact)

- `label` (string) - human label
- `documented` (bool) - false when the record lacks the fact
- `value` (any JSON | null) - stored value; durations are never stored, code computes them from dates
- `source` ({document, date} | absent) - where the fact comes from

> Locked: field ids (`claim.*`, `remit.*`, `rec.*`) are stable across cases. Cited ids, rendering and eval scoring depend on them.

### Case

- `case_id` (string) - `DEV-A`, `DEV-B`, `HO-01`..`HO-13`
- `split` (`dev` | `heldout`)
- `synthetic` (true), `payer_id` (string -> PayerRule)
- `patient` ({synthetic_id, display_name, age, sex}), `provider` ({name, state})
- `claim` (map field_id -> Field) - date of service, place of service, lines `[{cpt, units, modifiers, billed}]`, ICD-10 codes
- `remit` (map field_id -> Field) - notice date, documented receipt date, group code, CARC, RARCs, paid amount
- `record` (map field_id -> Field) - diagnosis, exam, imaging, pain onset, baseline scales, conservative care `[{modality, start_date, end_date, outcome}]`, procedure, rehab, prior ESI
- `label` ({expected_action, expected_criterion_id | null, expected_field_ids[], note})

> Locked: held-out cases are never edited or used for tuning.

### PolicyChunk

- `criterion_id` (string, unique) - e.g. `L39240.CI.1.c`, `A58993.ICD.G1`
- `source_type`, `document_id`, `title`, `contractor`, `jurisdiction`, `contract_numbers[]`
- `version` (string), `effective_date` (date), `end_date` (date | null) - filter on date of service
- `section`, `summary`, `text` (verbatim CMS text), `url`
- optional `covered_cpt[]`, `covered_icd10[]` (article code list)

### PayerRule

- `payer_id`, `payer_name`, `contractor` ({name, jurisdiction, contract_number, state})
- `redetermination` ({filing_window_days: 120, presumed_receipt_days_after_notice: 5, rollover, source})
- `responsibility_display_label` ("Responsibility reported on the remittance")

### CodeTable

- `group_codes` (CO/PR/OA/PI -> {label, responsibility}), `carc`, `rarc` (code -> {paraphrase, criterion_id?})

### SavedRun

- case id, `action` (correct | gather | appeal), cited criterion id, cited field ids, model prose
- rendered fact sentences, prose-check result (pass or the mismatches), deadline result
- outcome: draft, documentation question, or "No draft generated: <reason>"
- model id, effort, generation cost (shown on the public replay)

> TODO: table layout, approval/export state, and how edits are stored are not specified yet.

### ModelCallLog

- `response.model` (model that actually answered), effort, fallback used (bool)
- input tokens, output tokens, cost, timestamp; feeds the daily spend cap

## Tech stack

- **Python + FastAPI** - backend and domain logic (`backend/`); deadline module is stdlib-only.
- **Postgres** - storage; plain keyword search unless retrieval outgrows it (then pgvector).
- **Next.js** - review screen and public replay (not scaffolded).
- **Claude `claude-opus-5-5`** via the `anthropic` Python SDK - decision and prose; thinking on, `output_config.effort` explicit, structured outputs or `strict: true` tools with `tool_choice: auto`; no server-side fallback, so each call is one billed attempt the daily spend cap can bound (changed 2026-12-08, F-16).
- **pytest** - tests and the held-out eval command.

## Monetization

None. Résumé/portfolio project.

## UI/UX

- Review screen - recommendation, deadline with derivation steps, responsibility label, then cited evidence; each item clickable to its stored value and source. The A/B pair shows why the recommendation changes.
- Public replay - seeded-case picker; every analysis labeled "saved run" with model id, effort and cost.

> TODO: visual style and routes are not decided.

## Deployment

- Public replay of saved results only; no live generation exposed.
- The public replay reads exported JSON (`frontend/data/replay.json`, written by `scripts/export_replay.py`), not the FastAPI/Postgres backend (decided 2026-12-08).
- Local env vars: `ANTHROPIC_API_KEY`, `DATABASE_URL`, daily spend cap setting, free-text intake flag.

> TODO: host for the Next.js replay (for example Vercel).

## Open questions

- Feature split: KICKOFF step 3 became features 3-6, and feature 7 (storage) is new; confirm in `build-plan.md`.
- Replay host (project-plan §8); the backend dependency is settled: exported JSON.
- Visual style (project-plan §7).
- Database access layer and SavedRun table shape (coding-standards TODO).
- Feature 7 comes after the decision work, but features 3-6 must persist logs and runs somewhere first; decide whether they write JSON files until Postgres lands.
