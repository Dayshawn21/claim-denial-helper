# Fix: The documentation question asks for fields already on file

**Type:** Fix
**Status:** verified
**Branch:** `fix/documentation-question-asks-for-fields-already-on-file`

> Stacked on PR #22 (`fix/suppress-appeal-deadline-when-remittance-rules-out-appeal`,
> not merged yet). Both fixes change `backend/review.py`, `backend/api.py` and the
> replay, so this branch starts from that one. Merge #22 first.

## The problem

- `_question` (`backend/review.py`, called by `build_review` for a `gather` action)
  lists the cited fields that are undocumented. When **every** cited field is
  documented, it falls back to listing all of them, so it asks the reviewer to
  "provide documentation of" something already in the record.
- **HO-09** (run 25) is the clearest case. It cites only `remit.carc`, documented as
  `P99`, a code that isn't in the code table. The model's prose correctly says to
  confirm what the code means with the contractor. Then the question says
  "Please provide documentation of Claim adjustment reason code", asking for
  something the reviewer already has. The eval scored HO-09's action and evidence
  as correct, so the eval can't catch this.
- The same fallback produces redundant questions in four more saved runs. In each
  one every cited field is documented:
  - HO-03 (run 19): Pain onset date
  - HO-05 (run 21): Noninvasive conservative care
  - HO-08 (run 24): Prior ESI sessions
  - HO-13 (run 29): Noninvasive conservative care
  In these the record has the field, but its value doesn't establish the criterion.
- All five are **stored** reviews, so fixing `build_review` alone would not change
  what the replay shows.

## The fix

1. **Three question wordings, chosen by code** in `review.py`. They use only
   labels, cited values, codes and the criterion, all of which the prose check
   already allows.
   - **Some cited field is missing.** Unchanged: "Please provide documentation of
     <missing labels>[ for <criterion_id>: <summary>]". DEV-B, HO-06 and HO-07 keep
     their exact text.
   - **A cited remit code isn't in the code table** (`remit.carc`, or entries of
     `remit.rarc`, checked with the same table `remit_codes` reads). The question
     becomes: "<label> <code> is not in the code table. Please confirm with the
     Medicare contractor what it means before deciding to appeal or correct."
     For HO-09: "Claim adjustment reason code P99 is not in the code table. …"
     Any other documented cited fields are then handled by the next rule.
   - **Every cited field is documented.** The question becomes: "Already on file:
     <labels>. Please provide any additional documentation for <criterion_id>:
     <summary>". With no criterion it becomes: "Already on file: <labels>. Please
     clarify what is still needed before deciding to appeal or correct."
   - The question is built in one public function,
     `documentation_question(case, criterion, field_ids, codes)`. `build_review`
     calls it, passing the code table it already receives, or the seed table if
     given none.
2. **Saved reviews show the current question.** The question is written by code,
   not the model, just like the deadline from PR #22.
   - `run_review` in `backend/api.py` recomputes a stored
     `documentation_question` review's `question` with the case, the policy in
     effect and the code table it already has.
   - It then reruns the prose check over the stored facts, the stored prose and
     the new question, and stores that result as `check`. Facts, prose, outcome
     and status are returned as saved, and nothing is written back.
   - If the criterion can't be found or the recheck fails, the stored question
     and check stay. The page never shows a question that didn't pass the check.
   - This generalizes PR #22's `_current_deadline` into one helper that refreshes
     both code-written parts.
3. **Replay.** Re-export `frontend/data/replay.json` with `scripts/export_replay.py`.
   This needs your approval. It reads the real database, makes no model calls and
   writes nothing to the database. Expect only the `question` (and an unchanged
   passing `check`) of runs 19, 21, 24, 25 and 29 to change.

Must not break:
- missing-field questions (DEV-B's exact text stays);
- appeal and correction reviews, which have no question;
- the deadline behavior from PR #22;
- the export, which prints the new question unchanged.

Nothing calls the model, and the held-out eval report stays as it is.

## Build steps

1. **Backend question wording and tests.** Make change 1, with tests in
   `tests/test_review.py` (synthetic DEV-A/DEV-B copies only, never a held-out
   file):
   - DEV-B's missing-field question is unchanged (the existing test).
   - A gather citing a documented field with a criterion gets the "Already on
     file" question and passes the prose check.
   - A gather citing a documented CARC that isn't in the table gets the "not in
     the code table" question, naming the code.
   - A known, documented CARC with no criterion gets the "clarify what is still
     needed" question.
   - A mix of missing and documented fields asks only for the missing ones.
   - **Done when** focused pytest passes.
2. **Recompute on stored reviews.** Make change 2, with tests in
   `tests/test_api.py`:
   - A stored documentation question with a stale question gets the new one
     and a passing check, with prose and facts as saved.
   - A stored appeal draft is unchanged apart from the deadline.
   - An unknown criterion keeps the stored question.
   - **Done when** focused pytest passes, and the full Verify gate passes.
3. **Replay refresh (with approval).** Run `scripts/export_replay.py` and diff the
   old and new files.
   - **Done when** only runs 19, 21, 24, 25 and 29 changed, and only in
     `question`. On the replay build, HO-09's run shows the P99 question and
     DEV-B's question is unchanged.

## Verify

- `.venv/Scripts/python -m pytest`, `npm --prefix frontend test`,
  `npm --prefix frontend run lint`, `CDH_REPLAY=1 npm --prefix frontend run build`.
- On the replay build, check these runs:
  - HO-09: "Claim adjustment reason code P99 is not in the code table…"
  - HO-05: "Already on file: Noninvasive conservative care…"
  - DEV-B: its question is unchanged.
- `.venv/Scripts/python .claude/skills/narrate/assemble.py --check-stale`, then
  refresh what it lists.

<!-- blueprint:completion {"schemaVersion":2,"specBytes":6389,"specSha256":"d1206c4633725404c65d4f91f5836548eb1f8271384548ec2e7a677fd3894492","branch":"refs/heads/fix/documentation-question-asks-for-fields-already-on-file","head":"a149ec8c806f110c11ac2966d6a88ead4e21e7cf","baseRef":"refs/heads/master","baseCommit":"3e5671e37bc8b93b350b642156229b16d69af602","sourceTree":"153a6485d3c1284ccf2f127ca4ee87666a5215cd","landing":"pull-request","absentOptional":[]} -->

## Try it now

1. Set `CDH_REPLAY=1`, then run `npm --prefix frontend run build` and `npm --prefix frontend run start`.
2. Open http://localhost:3000, pick **HO-09**, and read "Documentation question". It says CARC P99 is not in the code table and asks you to confirm its meaning with the contractor, instead of asking for the code again.
3. Pick **HO-05**. Its question starts "Already on file: Noninvasive conservative care."
4. Pick **DEV-B**. It still asks for the missing conservative care documentation.
