# Feature: README and walkthrough

**From build-plan:** feature 11
**Build attempt:** 1
**Branch:** feature/readme-and-walkthrough
**Status:** verified

## Goal

Finish the third "done" item in `KICKOFF.md`: "One easy way to see it." The
README opens with the pitch word for word and puts the held-out results table at
the top. It embeds a 60-second walkthrough video of the public replay and ends
with the résumé bullet, filled in with the real numbers from the one held-out run
(12 of 13 action, 9 of 13 evidence). A test keeps the README's numbers tied to
`eval/heldout-results.md` so they cannot drift.

## In scope

- Rewrite `README.md`. It is stale: it says "Status: early build" and "Held-out
  eval not run yet", and its setup lists pytest only.
- Copy the results table, the two counts and the misses from
  `eval/heldout-results.md` into the README, plus a short note on the prompt hash
  pointing to `eval/README.md`.
- A silent, captioned 60-second video recorded automatically: a Node script drives
  the public replay build (`CDH_REPLAY=1`) in headless Chromium with Playwright and
  writes the video file under `var/` (git-ignored). Decided 2026-12-08: automated
  silent capture, not a voice recording.
- The shot list (route, action, caption, seconds per shot) lives in one small data
  module with a Node test that keeps the total at or under 60 seconds.
- You upload the video to GitHub as an attachment, by dragging the file into an
  issue or the README web editor, and the README embeds that URL. Nothing binary is
  committed. Decided 2026-12-08.
- A "Résumé bullet" section near the end of the README, filled with real numbers
  only. Decided 2026-12-08.
- A pytest test that checks the README against `KICKOFF.md` and
  `eval/heldout-results.md`.

## Out of scope

- Hosting or deploying the replay (Vercel or anything else). Decided 2026-12-08:
  later, as its own item. The README explains how to run the replay locally and
  does not invent a live URL.
- Any change to app pages, the API, the eval, saved runs or `replay.json`. The
  caption overlay is injected by the recording script only, never shipped in the
  app.
- Re-running the held-out eval or any live model call. The numbers come from the
  committed report.
- Narration audio or voiceover.
- Editing `KICKOFF.md`, `eval/heldout-results.md` or `eval/README.md`.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then review once at the end.
`workflow.checkpointCommits` is `disabled`, so no checkpoint commits. `/complete`
creates the single feature commit and opens the pull request.

## Build steps

- [x] **1. README test first.** Add `tests/test_readme.py`. It reads
  `README.md`, `KICKOFF.md` and `eval/heldout-results.md` (UTF-8, normalizing CRLF
  to LF) and asserts:
  - The README's first paragraph after the `# Claim Denial Helper` heading equals
    the KICKOFF pitch inside its quotes, word for word.
  - A `## Results` section comes before any other `##` section.
  - Every table row in `eval/heldout-results.md`, plus the two count lines
    ("Expected action chosen: 12 of 13", "Expected evidence cited: 9 of 13"),
    appears verbatim in the README's Results section.
  - Every miss line (`- HO-..`) from the report's `## Misses` appears in the README.
  - A `## Résumé bullet` section holds the KICKOFF bullet with the brackets filled
    with numbers parsed from the report: `[X of Y]` becomes the action count and
    `[Z of Y]` the evidence count. No `[` placeholders remain in it.
  - The README no longer contains "early build" or "not run yet".
  - A `## Walkthrough` section exists.

  The test parses the counts from the report and never hard-codes 12, 9 or 13.
  **Done when:** the test exists and fails against the current README for the
  expected reasons (`.venv/Scripts/python -m pytest tests/test_readme.py`).

- [x] **2. Rewrite `README.md`.** Write these sections in order, in plain language
  for a portfolio reviewer:
  1. Title, the pitch (word for word) and a one-line synthetic-data notice.
  2. `## Results`: one sentence of context (13 held-out cases, written and
     committed before any prompt tuning, run once on 2026-12-09, model
     `claude-opus-5-5`, effort high, cost $0.4879), the table, the counts, the
     misses, and a pointer to `eval/README.md` for the prompt hash.
  3. `## Walkthrough`: a placeholder line ("Video coming in this feature, step 5")
     until step 5 replaces it with the attachment URL.
  4. `## What it does`: the A/B dev pair, the deadline in code, code-rendered
     facts and the prose check, the "saved run" replay with no free text.
  5. `## Repeatability`: the dev pair agreed 5 of 5 runs each (DEV-A appeal and
     DEV-B gather, both on L39240.CI.1.c), from the 2026-12-08 summary.
  6. `## Run it locally`: setup, tests, the public replay build, and the dev
     servers, copied from the `AGENTS.md` Commands section. Mark which commands
     cost money.
  7. `## Layout`.
  8. `## Résumé bullet`.

  Use counts only, never percentages (KICKOFF). Every number must come from a
  committed or saved record.
  **Done when:** `tests/test_readme.py` passes except for the walkthrough content
  check in step 5, and the full pytest suite passes.

- [x] **3. Shot list module.** Add `frontend/lib/walkthrough.mjs`. It exports an
  ordered array of shots `{ path, action, caption, seconds }`, where `action` is
  one of a small fixed set the recorder understands (for example `view`, `scroll`
  and `clickEvidence`), and a `totalSeconds()` helper. Plan about 6 to 8 shots:
  - the picker, with a caption saying it is a replay of saved runs, no free text
  - DEV-A: recommendation appeal, deadline steps, then click one cited evidence item
  - DEV-B: the one missing fact turns it into a documentation question, no letter
  - the "saved run" label with model id, effort and cost
  - close on "12 of 13 action, 9 of 13 evidence on held-out cases"

  Captions are plain text and the recorder sets them with `textContent`, never
  `innerHTML`. Add `frontend/lib/walkthrough.test.mjs`: total seconds is greater
  than 0 and at most 60, every shot has a non-empty caption and a known action,
  and every path starts with `/`.
  **Done when:** `npm --prefix frontend test` passes with the new test.

- [x] **4. Recorder script.** Add `playwright` (the library, not `@playwright/test`)
  to `frontend` devDependencies and a `frontend/scripts/record-walkthrough.mjs`
  script, run with `npm --prefix frontend run record-walkthrough`. The script:
  - takes the base URL from `CDH_WALKTHROUGH_URL` (default
    `http://localhost:3000`) and refuses any host other than `localhost` or
    `127.0.0.1`
  - checks the server answers before recording and exits non-zero with a clear
    message if it does not ("start the replay build first")
  - resolves the newest DEV-A and DEV-B run ids from `frontend/data/replay.json`,
    and does not hard-code run ids
  - records 1280x720 with Playwright `recordVideo` into `var/walkthrough-video/`
    at the repo root, injecting a fixed caption bar into the page per shot
  - fails if a shot's selector is missing, and never records a partial video as
    success
  - prints the output path and the recorded length

  Before writing selectors, read `frontend/app/page.tsx`,
  `frontend/app/runs/[runId]/page.tsx` and `frontend/app/runs/[runId]/evidence.tsx`.
  Prefer roles and visible text over CSS classes. Installing the Chromium browser
  (`npx --prefix frontend playwright install chromium`) is a download: ask before
  running it. Add the record command and its preconditions to the README's
  "Run it locally" section and the `AGENTS.md` Commands list.
  **Done when:** with `CDH_REPLAY=1` build and start running, the script writes a
  video of 60 seconds or less whose captions and pages match the shot list. You
  watch it to confirm, and the verify gate passes (lint covers the script).

- [x] **5. Embed the video.** GitHub attachments accept mp4 and mov, so check
  whether the recorded `.webm` uploads. If it does not, convert it to mp4 with
  ffmpeg if it is installed, or ask you how to convert it. Do not add a dependency
  just for this. You drag the file into a GitHub issue or the README web editor and
  paste the resulting `https://github.com/user-attachments/...` URL here. Put that
  URL alone on its own line in `## Walkthrough`, where GitHub plays it inline, with
  one line saying the video is silent and captioned and shows the public replay.
  Add a README test check that the Walkthrough section has a
  `https://github.com/user-attachments/` URL.
  **Done when:** the README holds your URL, the full verify gate passes, and you
  confirm the video plays on the README in GitHub. That last check happens after
  the push, so record it at `/complete`.

## Files / areas

- `README.md`: rewrite.
- `tests/test_readme.py`: new.
- `frontend/lib/walkthrough.mjs` and `frontend/lib/walkthrough.test.mjs`: new.
  The existing `test` glob `lib/*.test.mjs` picks up the test.
- `frontend/scripts/record-walkthrough.mjs`: new.
- `frontend/package.json` and `frontend/package-lock.json`: add `playwright` as a
  dev dependency and a `record-walkthrough` script.
- `AGENTS.md`: Commands, adding the record-walkthrough line.
- Read only: `KICKOFF.md`, `eval/heldout-results.md`, `eval/README.md`,
  `var/repeatability/DEV-A_DEV-B-20261208T210023Z.json`, `frontend/data/replay.json`
  and the replay pages.
- Output, git-ignored: `var/walkthrough-video/`.

## Data / contracts

- Source of truth for numbers: `eval/heldout-results.md` (committed, unchanged).
  The README copies the table rows verbatim, and the test enforces it.
- Résumé bullet template, from KICKOFF: "Built a claim-denial review app (Claude
  API, FastAPI, Postgres) that links each appeal recommendation to payer policy and
  synthetic case records, flags missing documentation, and chose the expected next
  action in [X of Y] held-out cases, citing the labeled evidence in [Z of Y]."
  With the current report it fills to "12 of 13" and "9 of 13".
- Shot entry: `{ path: string starting with "/", action: "view" | "scroll" |
  "clickEvidence" (final set fixed in step 3), caption: non-empty plain text,
  seconds: positive number }`. Total ≤ 60.
- Recorder: the base URL comes from `CDH_WALKTHROUGH_URL` and must be localhost.
  The output is a video file under `var/walkthrough-video/`. The exit code is
  non-zero on an unreachable server, a missing selector or a missing DEV run.

## Testing

- `.venv/Scripts/python -m pytest` covers `tests/test_readme.py` plus the existing
  suite. Baseline observed 2026-12-08: 447 passed, 24 skipped.
- `npm --prefix frontend test` covers `walkthrough.test.mjs`. Baseline: 20 passed.
- `npm --prefix frontend run lint` and `npm --prefix frontend run build`. Baseline:
  both clean.
- The recording itself is a manual check: run the script against the replay build
  and watch the file. No automated test claims the video is correct.
- No live model calls and no database are needed anywhere in this feature.

## Notes for the AI

- KICKOFF wins over the overview. The pitch is word for word, results are counts
  only, and numbers are real only.
- HO-03 is the one action miss: it chose gather where the label says appeal,
  because 28 days is four weeks. State it plainly in the README; do not soften it.
- The repeatability summary lives in `var/` (git-ignored). Cite its date and
  numbers in prose. Do not commit the file.
- Keep captions accurate to what is on screen, and keep app pages unchanged.
- Do not run the Chromium install, upload anything, or push without asking.
- After code changes, run `.venv/Scripts/python .claude/skills/narrate/assemble.py
  --check-stale` per `CLAUDE.md`.

## Implementation notes

- GitHub rejected the WebM (2026-12-08), and ffmpeg is not installed. Decided:
  the recorder re-encodes its own WebM to H.264 MP4 in the same Playwright
  Chromium (MediaRecorder), with no new tool. The page and file are served on
  a made-up origin through request routing, because Chromium will not capture a
  `file://` video.
- The first take ran 61.3 s. The recorder now measures the saved file's real
  length, and the shots hold 45 s (the budget test enforces this). The final
  video is 56.2 s.
- The README's HO-03 explanation was corrected to the record's actual data error
  (onset date after its source note), matching the saved run and the Feature 9
  walkthrough.
- The video is uploaded as an attachment in issue 20. Confirming it plays inline
  on the README happens after the push, at `/complete`.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":12823,"specSha256":"effb3a8a94290f8467ca29f5ce48f6d3a88c68a82036e19ed092dae82692c75c","branch":"refs/heads/feature/readme-and-walkthrough","head":"90fdca308dbd2493a470573d244b50232944dc6d","baseRef":"refs/heads/master","baseCommit":"90fdca308dbd2493a470573d244b50232944dc6d","sourceTree":"3f3d6c895dc6846af5842ae82c5035e1ae402bc3","landing":"pull-request","absentOptional":[]} -->

## Try it now

Run or do:

In PowerShell, start the public replay build:
`$env:CDH_REPLAY = "1"; npm --prefix frontend run build`, then `$env:CDH_REPLAY = "1"; npm --prefix frontend run start`.
In a second window: `npm --prefix frontend run record-walkthrough`

Expected:

After about two minutes it prints `Wrote ...\var\walkthrough-video\walkthrough.webm (about 56 s).` and then `Wrote ...\var\walkthrough-video\walkthrough.mp4. Upload this one to GitHub.` The MP4 plays a captioned tour: the picker, DEV-A's appeal and cited evidence, DEV-B's documentation question, and the closing "12 of 13" / "9 of 13" caption.

This proves:

The recorder plays the shot list against the replay build and writes a GitHub-ready MP4 under a minute long.
