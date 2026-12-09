# Eval results

`heldout-results.md` is the one held-out eval run (2026-12-09), written by
`backend/heldout_eval.py` and committed unchanged.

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
