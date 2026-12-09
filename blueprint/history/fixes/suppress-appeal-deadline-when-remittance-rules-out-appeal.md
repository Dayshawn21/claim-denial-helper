# Fix: Suppress the appeal deadline when the remittance rules out an appeal

**Type:** Fix
**Status:** verified
**Branch:** `fix/suppress-appeal-deadline-when-remittance-rules-out-appeal`

## The problem

- A remittance that lists RARC **MA130** says the claim is unprocessable and has
  **no appeal rights**: correct it and submit it again. The code already knows
  this. `no_appeal_codes` (`backend/decision_context.py:128`) finds it, and
  `appeal_problem` (`backend/decision.py:67`) blocks any appeal draft that cites it.
- The deadline does not check it. `build_review` (`backend/review.py:106`) always
  sets `deadline=case_deadline(case)`, and `case_deadline` (`backend/review.py:67-70`)
  computes a 120-day redetermination date from the notice date alone.
- On screen: the committed replay's **HO-12** run (run 28, action `correct`,
  criterion `CODE.RARC.MA130`, review source `stored`) tells the reviewer the claim
  has no appeal rights. Its "Redetermination deadline" panel then shows
  **2027-03-22** with the full Â§310.2 steps. A billing reviewer reads that as
  "you can appeal until March 22". The same contradiction reaches the export line
  (`_deadline_line`) and the local intake page.
- HO-12 is the only saved run with MA130. Its review is **stored**, so fixing
  `build_review` alone would not change what the replay shows.

## The fix

1. **A fourth deadline shape.** `case_deadline(case)` returns
   `{"no_appeal": ["MA130"]}` when `no_appeal_codes(case_fields(case))` is
   non-empty, before any date math. The other shapes (`deadline`/`steps`,
   `missing`, `reversed`) are unchanged. `redetermination_deadline` in
   `backend/deadline.py` stays a pure date calculation, so its tests don't change.
2. **Export.** `_deadline_line` prints
   `Redetermination deadline: none, the remittance says the claim has no appeal rights (MA130)`.
   It reuses `APPEAL_WITHOUT_RIGHTS` so the wording matches the blocked-appeal reason.
3. **Saved reviews show the current deadline.** The deadline is written by code
   from the case's stored values, not by the model. In `run_review`
   (`backend/api.py`), when the case is available, a **stored** review's
   `deadline` is replaced with `case_deadline(case)`. Everything else in the
   stored review (facts, prose, question, check, outcome) stays exactly as saved.
   The run file and the database row are never rewritten. For every saved run
   without MA130 the recomputed value equals the stored one (same pure function,
   same inputs), so only HO-12 changes.
4. **UI.** `Deadline` in `frontend/lib/api.ts` gains `{ no_appeal: string[] }`.
   `renderableReview` (`frontend/lib/review.ts`) accepts it (a non-empty string
   list). `DeadlineView` (`frontend/app/review-parts.tsx`) shows:
   "No redetermination deadline. The remittance says this claim has no appeal
   rights (MA130): correct it and submit it again." It shows no date and no steps.
   The run page and the intake page share `DeadlineView`, so both get it.
5. **Replay.** After the code lands, re-export `frontend/data/replay.json` with
   `scripts/export_replay.py` so the public replay shows the fix. That reads the
   real database and needs the user's approval. It makes no model calls and writes
   nothing to the database.

Must not break: the deadline for every non-MA130 case, including DEV-A's
`2027-01-25`, stays identical; the eval answer key stays out of responses; nothing
calls the model; the held-out eval artifacts are untouched.

## Build steps

1. **Backend: no-appeal deadline.** Steps 1-3 above, plus tests:
   - `case_deadline` on a case whose `remit.rarc` lists MA130 returns
     `{"no_appeal": ["MA130"]}`, even with a documented notice date.
   - `export` prints the no-appeal line.
   - `run_review` replaces a stored review's deadline for an MA130 case. It leaves
     a stored non-MA130 review's deadline equal to the saved one.
   - An intake case with MA130 still parses.
   - **Done when** `pytest` passes with the new tests, and existing deadline and
     review tests still pass unchanged.
2. **Frontend: render it.** Step 4 above, plus a `review.test.mjs` case that a
   `no_appeal` deadline is renderable and a malformed one is not.
   - **Done when** `npm --prefix frontend test`, lint and the replay build pass.
3. **Replay refresh (with approval).** Run `scripts/export_replay.py` and confirm
   that in `replay.json` only run 28's deadline changed.
   - **Done when** `/runs/28` on the replay build shows the no-appeal message, and
     a DEV-A run still shows its original deadline.

## Verify

- `.venv/Scripts/python -m pytest`, `npm --prefix frontend test`,
  `npm --prefix frontend run lint`, and `CDH_REPLAY=1 npm --prefix frontend run build`.
- Start the replay build and open HO-12's run: the deadline panel names MA130 and
  shows no date. Open DEV-A and DEV-B: their deadlines are unchanged.
- Run `.venv/Scripts/python .claude/skills/narrate/assemble.py --check-stale`
  and refresh any walkthrough it lists.

<!-- blueprint:completion {"schemaVersion":2,"specBytes":4993,"specSha256":"e080b35219eabdb618cae05b2a8b19448d26496282ae50b1fb9927820886c291","branch":"refs/heads/fix/suppress-appeal-deadline-when-remittance-rules-out-appeal","head":"3e5671e37bc8b93b350b642156229b16d69af602","baseRef":"refs/heads/master","baseCommit":"3e5671e37bc8b93b350b642156229b16d69af602","sourceTree":"25523d6f93674bf26697c7cd71f86fae0a76a9f1","landing":"pull-request","absentOptional":[]} -->

## Try it now

1. Set `CDH_REPLAY=1`, then run `npm --prefix frontend run build` and `npm --prefix frontend run start`.
2. Open http://localhost:3000, pick **HO-12**, and look at the "Redetermination deadline" panel. It says there is no deadline because the remittance lists MA130 (no appeal rights), and it shows no date.
3. Open a **DEV-A** run. Its deadline still reads 2027-01-25 with the §310.2 steps.
