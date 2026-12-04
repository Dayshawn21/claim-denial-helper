# Claim Denial Helper

Claim Denial Helper helps billing staff decide whether to correct a claim, gather documentation, or appeal. It shows the evidence behind that decision and drafts an appeal for human review when the record supports one.

> Status: early build. All patient and case data in this repository is synthetic. No real PHI.

## Results

_Held-out eval not run yet. The table will go here._

## Layout

```
backend/     FastAPI app, deadline calculator, decision call, fact rendering
frontend/    Next.js review screen and public replay
data/        Seed data: LCD chunks, payer rules, paired dev cases, held-out eval cases
tests/       pytest: deadline rules, prose checks, eval runner
KICKOFF.md   Project brief
```

## Run the tests

```
python -m venv .venv
.venv/Scripts/python -m pip install "pytest>=8"   # macOS/Linux: .venv/bin/python
.venv/Scripts/python -m pytest
```
