# Fix: Same-second runs overwrite each other

**Type:** Fix
**Status:** verified
**Branch:** `fix/same-second-runs-overwrite-each-other`
**Fixes:** F-11

## The problem

`save_run` in `scripts/decide.py:34` names the file
`<case_id>-<YYYYMMDDTHHMMSSZ>.json` and writes it with `write_text`, which replaces
an existing file. Two saves for the same case in the same UTC second leave one file
holding only the second result, so a paid run's evidence is lost. Feature 6 will
run each dev case five times in a row, which makes a collision likely enough to
matter.

## The fix

- Keep the current name for the first save, so existing saved runs and their
  naming stay as they are.
- Create the file exclusively (`open(..., "x")`). If the name is taken, try
  `<case_id>-<timestamp>-2.json`, then `-3`, and so on, until one is created.
- `save_run` still returns the path it wrote, and `scripts/decide.py` prints it
  as today.

Must not break: the run contents (decision, review, prompt hash, effort, model,
cost, timestamp), the `runs_dir` test seam, or any existing test. No new
dependency.

Out of scope: the other open findings, and any change to how runs are read
(nothing reads them yet; storage is feature 7).

## Build steps

- [x] **Step 1 - Exclusive, unique run files** - change `save_run` as above.
  *Done when:* a test in `tests/test_decide_script.py` saves two different
  results for DEV-A with the same `now`. Both files must exist: the first under
  the plain name, the second with `-2`, each holding its own prose. A third save
  gets `-3`. The existing saved-run test still passes, and F-11 is marked `fixed`
  in the findings list.

## Verify

- `.venv/Scripts/python -m pytest` passes.
- No live model calls.

## Implementation notes

- Full suite: 181 passed. A capped run (`CDH_DAILY_SPEND_CAP_USD=0`) of
  `scripts/decide.py DEV-A` still saves and prints its path, at no cost.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":1947,"specSha256":"79bdbd6284e81aaa9163188e44771aad3590e72f321734a349d50512d1424ee8","branch":"refs/heads/fix/same-second-runs-overwrite-each-other","head":"c8fcb3e00e8940e4780de3646def4acc96e5e101","baseRef":"refs/heads/master","baseCommit":"c8fcb3e00e8940e4780de3646def4acc96e5e101","sourceTree":"43a619979ed1270b2f23311512f019d16e81ac4c","landing":"local-merge","absentOptional":[]} -->
