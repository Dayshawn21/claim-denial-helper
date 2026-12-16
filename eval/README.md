# Eval results

`heldout-results.md` is the one held-out eval run (2026-12-09), written by
`backend/heldout_eval.py` and committed unchanged.

## HO-03 was relabeled after the run

The run scored HO-03 as a miss: the label said appeal, the model said gather. On
2026-12-16 a 5-run repeat of HO-03 chose gather 5 of 5 times, and the saved runs
showed why: the case's pain onset date (2026-07-20) comes from an intake note dated
2026-07-01, before that onset. The record contradicts itself, so asking for a
corrected onset source is the right call. The label was changed to gather, citing
`rec.pain.onset_date`. The case data was left messy on purpose, since real records
are messy too.

HO-14 is HO-03 with the intake note dated after the onset, labeled appeal, so the
exactly-28-days edge is still tested. It was written after the run, so it is not
blind the way HO-01..HO-13 were.

`heldout-results.md` stays as it was scored on 2026-12-09, against the old HO-03 label.

After the relabel, 3 more HO-03 runs chose gather twice and appeal once, so the rule
moved into code: when the onset's source note is dated before the onset it reports,
`backend.decision_context.onset_source_conflict` flags it, the pain duration comes back
`unreliable`, and any decision other than gather citing `rec.pain.onset_date` is
refused. That added one sentence to the decision prompt, so the prompt fingerprint
changed too.

## Its prompt fingerprint is a raw-file hash

The report's "Decision prompt sha256" is `a3077da6…1147`. It was taken from the
raw bytes of `backend/prompts/decision.md` in a Windows checkout, where Git wrote
the file with CRLF line endings. The prompt text actually sent to the model, which
is also the committed Git content (LF), hashes to:

`c4acfc059c626ea5db528c02c65e1c94be8dd5f35c959a31c38342b9811c0a8f`

Both name the same prompt. Since the fix that followed the run,
`backend.decision.prompt_sha256()` hashes the text sent, so saved runs,
repeatability summaries and the eval agree on every checkout. Records written
before that fix (the 13 held-out runs, the dev runs and the 2026-12-08
repeatability summary) keep the raw-file hash.
