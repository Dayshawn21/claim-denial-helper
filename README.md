# Claim Denial Helper

Claim Denial Helper helps billing staff decide whether to correct a claim, gather documentation, or appeal. It shows the evidence behind that decision and drafts an appeal for human review when the record supports one.

**Live demo: [claim-denial-helper.vercel.app](https://claim-denial-helper.vercel.app)** (replays saved runs; nothing calls the model)

All patient and case data in this repository is synthetic. There is no real PHI anywhere: not in the repo, the database, the logs or the demo.

## Results

The held-out set is 13 labeled synthetic cases. They were written and committed before any prompt tuning, so the git history shows they were never used to tune the prompt. The eval ran once, on 2026-12-09, with `claude-opus-5-5` at effort high, and the whole run cost $0.4879. The table below is `eval/heldout-results.md` copied unchanged.

| Case | Expected action | Chosen action | Action | Expected criterion | Cited criterion | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| HO-01 | appeal | appeal | yes | L39240.CI.1.c | L39240.CI.1.c | yes |
| HO-02 | appeal | appeal | yes | L39240.CI.1.c | L39240.CI.1.c | yes |
| HO-03 | appeal | gather | no | L39240.CI.1.c | L39240.CI.1.c | no |
| HO-04 | appeal | appeal | yes | L39240.CI.6 | L39240.CI.6 | yes |
| HO-05 | gather | gather | yes | L39240.CI.1.c | L39240.CI.1.c | yes |
| HO-06 | gather | gather | yes | L39240.CI.1.b | L39240.CI.1.b | yes |
| HO-07 | gather | gather | yes | L39240.CI.1.a | L39240.CI.1.a | yes |
| HO-08 | gather | gather | yes | L39240.CI.6 | L39240.CI.6 | yes |
| HO-09 | gather | gather | yes | - | - | yes |
| HO-10 | correct | correct | yes | A58993.ICD.G1 | A58993.ICD.G1 | no |
| HO-11 | correct | correct | yes | A58993.CODING.units | A58993.CODING.units | no |
| HO-12 | correct | correct | yes | CODE.RARC.MA130 | CODE.RARC.MA130 | no |
| HO-13 | gather | gather | yes | L39240.CI.1.c | L39240.CI.1.c | yes |

- Expected action chosen: 12 of 13
- Expected evidence cited: 9 of 13

"Evidence" means the run cited the labeled policy criterion and every labeled record field.

### Misses

HO-03 is the one wrong decision, and the miss stands as scored. The label expects an appeal, because 28 days of failed physical therapy meets the four-week criterion. But the case record has a data error: its pain onset date, 2026-07-20, comes from an intake note dated 2026-07-01, before that onset. The model pointed out the conflict and asked for a better source before appealing. On 2026-12-16 a 5-run repeat chose gather all 5 times, so the label was changed to gather and a new case, HO-14, now tests the exactly-28-days edge with a consistent record. The scores above stay as they were on 2026-12-09; `eval/README.md` explains the change.

The other three misses chose the right action and the right criterion but left out one labeled record field each.

- HO-03 (missed action and evidence): expected appeal / L39240.CI.1.c, got gather / L39240.CI.1.c; did not cite rec.conservative_care. Label note: 28 days is four weeks; the criterion is met.
- HO-10 (missed evidence): expected correct / A58993.ICD.G1, got correct / A58993.ICD.G1; did not cite rec.dx.clinical. Label note: M54.50 is not on the covered list; the record supports a radiculopathy code. Correct the claim, do not appeal.
- HO-11 (missed evidence): expected correct / A58993.CODING.units, got correct / A58993.CODING.units; did not cite rec.procedure. Label note: Should be 64483 x1 plus 64484 x1. Correct the claim.
- HO-12 (missed evidence): expected correct / CODE.RARC.MA130, got correct / CODE.RARC.MA130; did not cite remit.rarc. Label note: Unprocessable claim with no appeal rights. Add the diagnosis and resubmit; never appeal.

The report's prompt fingerprint is a hash of the raw file on a Windows checkout. `eval/README.md` explains this and gives the hash of the prompt text actually sent to the model.

## Walkthrough

A 56-second tour of the public replay. It is silent, with captions.


https://github.com/user-attachments/assets/bd852053-2bd6-4616-b077-acde4254a92f



## What it does

- **One policy, one payer.** Original Medicare, LCD L39240 (Noridian JF) and its billing article A58993. Each policy chunk carries its contractor, jurisdiction, version and effective dates, and the app uses the version in effect on the date of service.
- **A development pair that differs in one fact.** DEV-A's record meets the conservative-care criterion, so it gets an appeal draft. DEV-B is missing that one fact, so it gets a specific documentation question and no letter.
- **The model decides; code states the facts.** The model returns an action (correct, gather or appeal), the policy criterion id, the record field ids it relied on, and short connecting prose. Code writes every factual sentence from the stored values for those ids.
- **A prose check.** Any number, date or duration in the model's prose must appear among the cited stored values, or the draft is blocked. The check runs again on edits at approval and at export.
- **Deadline in code.** The redetermination deadline is notice date plus 5 days (or the documented receipt date), plus 120 days, rolled past weekends and observed federal holidays (Medicare Claims Processing Manual, ch. 29 §310.2). If a date is missing, the app says which one instead of guessing.
- **Responsibility from the remittance.** It is computed from the CARC group code and labeled "Responsibility reported on the remittance". It shows what the remittance said; it does not decide whether the patient can be billed.
- **A public replay with no free text.** The public pages show saved runs, each labeled "saved run" with model id, effort and cost. Nothing in the public build calls the model, the API or the database.

## Repeatability

Before the held-out eval, each dev case ran 5 times with the same prompt and effort. On 2026-12-08, DEV-A chose appeal on L39240.CI.1.c in 5 of 5 runs, and DEV-B chose gather on L39240.CI.1.c in 5 of 5 runs. Both match their labels.

## Tradeoffs

**Why one payer and one policy.** Whether a denial should be corrected, documented or appealed depends on the payer's own rules: a CO-50 under one LCD needs different documentation than under another. Keeping to Original Medicare, one LCD and its billing article means every recommendation points at a specific criterion id, and 13 hand-labeled cases are enough to cover all three actions. Adding a payer is mostly data work (policy chunks, payer rules, deadline rules), but its results mean nothing until it has labeled cases of its own.

**Why the public demo is replay only.** A live public text box would invite pasted real records, and every call costs money. So the public build replays saved runs, each labeled with model, effort and cost. Live calls run only locally, behind a flag and a daily spend cap.

**Why the model doesn't write the facts.** Staff will send what the app drafts, so a wrong date or duration in an appeal does real harm. Code writes every factual sentence from stored values, and the prose check blocks any number the model writes that isn't among the cited values. The cost: letters read stiffer than free model prose, and a draft can be blocked over a number that was right but not cited.

**What the eval does not show.** Thirteen cases is a small sample, written as part of this project rather than drawn from real denials. It shows the model picks the right action on cases shaped like these. It does not measure a real clinic's denial mix, messy or scanned notes, or whether appeals actually win. Citing evidence (9 of 13) is weaker than choosing the action (12 of 13): in three cases the model was right but left out a record field a reviewer would want to see.

**What to build next for a real clinic.**

1. **835 intake.** Read denials from the clinic's electronic remittance (CARC, RARC and group codes, claim and line amounts) instead of hand-built case files.
2. **Record intake.** Pull the notes from the EHR or document store and map them to the record fields the policy needs, with a person confirming the mapping.
3. **Production data handling.** A BAA with the model provider, PHI kept inside the clinic's environment, role-based access, and an audit log of who reviewed and approved each appeal.
4. **Measure on their own denials.** Label a sample of the clinic's past denials and outcomes, then track time per denial and overturn rate against how they work today.
5. **More payers and policies,** one at a time, each with its own labeled cases.

## Run it locally

Python 3 and Node are needed. These commands are for macOS and Linux; on Windows, use `.venv/Scripts/python` instead of `.venv/bin/python`.

Set up and run the tests. They make no model calls, and the database tests skip unless `CDH_TEST_DATABASE_URL` is set.

```
python3 -m venv .venv
.venv/bin/python -m pip install "anthropic>=2.17.0" "psycopg[binary]>=3.2" "fastapi>=0.165" "uvicorn>=0.55" "pytest>=8"
.venv/bin/python -m pytest
npm --prefix frontend install
npm --prefix frontend test
```

Run the public replay. It reads only the committed `frontend/data/replay.json`, so it needs no API, database or API key. Set `CDH_REPLAY=1` in your shell, then:

```
npm --prefix frontend run build
npm --prefix frontend run start
```

Open http://localhost:3000.

With that replay build running, this records the walkthrough video. It needs Playwright's Chromium, installed once with `npx --prefix frontend playwright install chromium`. It writes `var/walkthrough-video/walkthrough.webm`, then re-encodes it in the same browser as `walkthrough.mp4`, since GitHub won't take WebM. Nothing is uploaded.

```
npm --prefix frontend run record-walkthrough
```

The full app, with the review screen on the API, needs Postgres (for example Neon) and the settings in `.env.example`. Copy that file to `.env`, then:

```
.venv/bin/python scripts/load_db.py
.venv/bin/python -m uvicorn backend.api:app
npm --prefix frontend run dev
```

`scripts/decide.py`, `scripts/repeat.py` and the held-out eval make live model calls, which cost money. They refuse to run unless `CDH_DAILY_SPEND_CAP_USD` is set, and every call is logged. `AGENTS.md` lists every command and its limits.

## Layout

```
backend/     FastAPI app, deadline calculator, decision call, fact rendering, prose check
frontend/    Next.js review screen, public replay and local intake
data/        Seed data: LCD chunks, payer rule, codes, the dev pair, held-out cases
eval/        The one held-out eval report
scripts/     Database loader, decision and repeatability runs, replay export
tests/       pytest: deadline rules, prose check, decision, storage, API, eval
KICKOFF.md   Project brief
```
