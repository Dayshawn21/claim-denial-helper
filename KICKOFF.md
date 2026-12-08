Save this whole message as KICKOFF.md in the project folder, then do the "First task" at the bottom and stop for review.

We're building Claim Denial Helper, a résumé/portfolio project. Read this whole brief before writing code.

## Pitch (README opens with this, word for word)
"Claim Denial Helper helps billing staff decide whether to correct a claim, gather documentation, or appeal. It shows the evidence behind that decision and drafts an appeal for human review when the record supports one."

## Scope: v1 is small on purpose
Done means three things:
1. One working demo. Two synthetic denials (CO-50, medical necessity) under the same policy. Case A's record meets the policy criterion → appeal draft. Case B's record is missing exactly one required fact → a specific question about the missing documentation, no letter. The pair differs in that one fact only. A reviewer clicks any cited evidence and sees why the recommendation changes. The public site is a replay of saved results.
2. One small, honest eval. The pair is the development set. A separate held-out set of 10–15 labeled synthetic cases is written and committed BEFORE any prompt tuning. Report counts ("X of Y"), not percentages, for: expected action chosen, and expected evidence cited. Write one line explaining each miss.
3. One easy way to see it. A 60-second walkthrough video and the results table at the top of the README.
Out of v1: 835/EDI parsing, multiple payers, audit log, eval dashboard, Langfuse, role-based access, a public "re-run live" button.

## Hard rules
- Synthetic data only. No real PHI in the repo, database, traces, or demo.
- The public demo accepts no free text. It has a picker of seeded cases and shows precomputed analyses labeled "saved run" with model id, effort and generation cost. Editing in the public demo is either off or kept in browser state only, never written to the database. Free-text intake exists only locally, behind a flag.
- The model never computes dates or renders facts. Code does both.

## Domain setup
- Payer: Original Medicare. Policy: one real, public LCD (Local Coverage Determination). Store contractor, jurisdiction, LCD id, version, and effective and end dates on each policy chunk, and filter to the version in effect on the date of service. Patients and case records are synthetic.
- Responsibility: computed in code from the CARC group code (CO/PR/OA/PI) and labeled "Responsibility reported on the remittance." This is a display of what the remittance said, not a ruling on whether the patient can be billed.
- CARC/RARC text: only the handful of codes we need. Check X12's terms before committing larger lists.

## Deadline (pure Python, no model)
Original Medicare first-level redetermination:
- Presumed receipt = notice date + 5 calendar days, unless there is documented evidence of actual receipt; then the documented date wins.
- Deadline = receipt + 120 days.
- If day 120 falls on a Saturday, Sunday or federal holiday, roll it forward to the next working day. Before relying on this, verify the rule against the CMS Medicare Claims Processing Manual, chapter 29 (https://www.cms.gov/regulations-and-guidance/guidance/manuals/downloads/clm104c29.pdf), and cite the section in a code comment. Use a federal holiday calendar that includes observed dates.
- Return either {deadline, derivation steps} or {missing: [...]}. Never guess.
Required tests:
1. Notice date only: notice dated 2026-03-02 → presumed received 2026-03-07 → day 120 is Sunday 2026-07-05 → deadline Monday 2026-07-06.
2. A documented actual receipt later than the presumed date wins.
3. Day 120 lands on an observed federal holiday → rolls to the next working day.
4. Day 120 lands on a Saturday → rolls to Monday (or later if that Monday is a holiday).
5. No notice date and no documented receipt → returns the missing date, not a deadline.

## AI design
- Stack: Python + FastAPI + Postgres (pgvector, or plain keyword search if retrieval stays tiny), Next.js front end. Keep everything minimal.
- Model: claude-opus-5-5 with the official anthropic Python SDK. Thinking is always on. Set output_config.effort explicitly (the default is medium). Forced tool_choice returns a 400, so use auto with strict: true tools, or skip tools and pass the case record and policy in the prompt with structured outputs (output_config.format). That's fine for v1.
- Facts are rendered by code. The model returns a decision, plus the ids of the policy criterion and the case-record fields it relies on, plus short connecting prose. Application code renders every factual sentence from the stored values for those ids.
- Deterministic check on the prose: any number, date or duration in the model's prose must appear among the cited stored values. Otherwise the draft is blocked.
- Edits are re-checked at approval and export. Regression test: changing "six weeks" to "six months" in a fact sentence blocks approval and shows the mismatch.
- Refusals: check stop_reason before reading content. Do not send server-side fallbacks: each fallback attempt is billed, and `fallbacks: "default"` is a server-defined chain the daily spend cap cannot bound (changed 2026-12-08, finding F-16). If no usable draft comes back, record an explicit outcome ("No draft generated: <reason>") instead of pretending.
- Logging: on every call, from the very first live call, log response.model (the model that actually answered), effort, whether fallback was used, input/output tokens, and cost. Add a simple daily spend cap before any live generation is exposed anywhere.
- Repeatability check: 5 runs of each paired case must agree on the decision.

## Eval
- Each held-out case is labeled with: expected action (correct / gather / appeal), and the expected policy criterion id and record field ids.
- One pytest command runs the eval and writes a results table (markdown) for the README.
- Commit the held-out cases before any prompt work, so the git history shows they were never used for tuning.

## Build order
1. Seed data: the LCD chunk(s), payer rules, the paired cases, and the 10–15 labeled held-out cases. Commit these first.
2. Deadline function and its five tests.
3. Decision call plus code-rendered facts, developed only on the pair.
4. Review screen with clickable evidence.
5. Run the held-out eval once; record the results table and the misses.
6. Public replay, 60-second video, README.

## Résumé bullet to aim for (fill brackets with real numbers only)
"Built a claim-denial review app (Claude API, FastAPI, Postgres) that links each appeal recommendation to payer policy and synthetic case records, flags missing documentation, and chose the expected next action in [X of Y] held-out cases, citing the labeled evidence in [Z of Y]."

## First task: do this now, then stop
1. Initialize git, propose a repo layout (backend/, frontend/, data/, tests/), and write a short README stub containing the pitch.
2. Pick one public LCD that fits a CO-50 medical-necessity denial with a single clear, checkable criterion (for example a documented duration of conservative treatment). Tell me which LCD and version you chose and why before seeding anything.
3. After I approve the LCD, write the seed data as JSON/YAML files under data/: the payer rule, the LCD chunk(s), the paired cases A and B (identical except the one fact), and 10–15 held-out cases spread across correct / gather / appeal, including a couple of traps (an unknown code, a denial that should not be appealed).
4. Implement the deadline function in backend/deadline.py with the five tests in tests/test_deadline.py, and run them.
5. Stop and show me the files, the test output, and anything you had to assume. No API calls yet.
