---
name: narrate
description: Make a narrated visual walkthrough of a finished feature or fix - a page that reads itself aloud in the browser while a diagram of the real files lights up line by line, pausing after each piece, ending with 3 interview questions and a hands-on change - and keep existing walkthroughs current. Use right after /complete lands a feature or fix, after any change to code, tests, prompts or data that an existing walkthrough covers (a fix, a finding fix, a reviewed hands-on change), or when the user asks to narrate a feature or for a "video", "voice", "visual and audio" or "walkthrough" of Feature N.
---

# narrate - a narrated walkthrough of one feature

The user learns best by watching and listening. After a feature or fix lands,
turn it into a narrated page: an intro, as many pieces as the feature needs
(usually 3 to 7), and a wrap-up. Each piece
has a diagram of the real code and 6 to 10 spoken lines. While a line is read,
the part of the diagram it names lights up. Playback pauses after each piece so
the user can ask questions.

**This skill is read-only for the project.** Never change project code, tests or
data while narrating. Never make a paid model call (`scripts/decide.py`,
`scripts/repeat.py`, `scripts/smoke_call.py`) to get material.

## 1. Find the feature and what it touched

**One walkthrough per feature.** A fix never gets a page of its own. Fold it into
the walkthrough of the feature it belongs to: the feature whose covered files
(in `var/walkthroughs/manifest.json`) it touches most, or the one the fix's spec
names. Add a `Piece N: Fixes since ...` scene before the wrap-up (or extend the
one already there) that tells the bug story in plain lines: what went wrong with
a concrete example, why, how it was fixed, and the test that pins it. Then make
sure the earlier pieces describe the fixed behavior, consider a "tell me about a
bug you fixed" interview question, and rebuild that feature's page with the
fix's files added to `--covers`. Edit the saved
`var/walkthroughs/feature-NN.scenes.js` in place.

- Argument given (`4`, `Feature 4`, a name): match it to the numbered list in
  `blueprint/context/project-overview.md`. No argument: use the work item
  `/complete` just landed, else the most recent `feat:` or `fix:` commit.
- Find its commit(s): `git log --oneline`, and the archived spec under
  `blueprint/history/features/` when there is one.
- `git show --stat <commit>` lists the files. `git diff --stat <commit> HEAD -- <files>`
  shows whether they changed since; narrate the current code and say so if it changed.
- Split the files into the feature's core and incidental edits (docs, config).

## 2. Read and verify

- Read every core code and test file in full, plus the callers that use it
  (`grep` for the main function names). Read open items for those files in
  `blueprint/context/findings.md`.
- Run the feature's tests with `.venv/Scripts/python -m pytest <files> -q` and use
  the real pass count.
- **Check every number, date, amount and output the narration will state by
  running the real code** with the project venv. Never do date or money
  arithmetic in your head. If something can't be run, leave it out or say it is
  unverified.

## 3. Plan the pieces

Teach in this order, merging or dropping what doesn't apply:

1. The contract or data shape: inputs, outputs, the rule it implements.
2. The mechanism: how it works, with one real worked example.
3. Edge cases and the design choices behind them (why this and not the obvious thing).
4. The tests: what each pins down, and what is not tested yet.

Wrap-up scene: 3 interview questions, each with a one-line answer hint, and one
small change to try by hand. Make the change fill a real gap: an untested branch,
an open finding, or a hardcoded assumption. Give the expected result so the user
can check their work, but don't write the code for them.

## 4. Write the scenes file

Write `scenes.js` in the session scratchpad. It is one statement:

```js
const S=[
{t:"Intro: what Feature 4 is", v:`<div class="col">…</div>`, n:[
  ["Spoken and shown text.", "cueKey"],
  ["Shown text with ids like deadline.py.", "cueKey", "Spoken text, like deadline dot p y."],
  ["A line that lights nothing.", ""]
]},
…pieces…,
{t:"Wrap-up: practice questions", v:`…`, n:[…]}
];
```

- `t` is the scene title. Use `Intro: …`, `Piece N: …`, `Wrap-up: …`.
- `v` is the scene's diagram as HTML, in a template literal: no backticks or `${`
  inside it, and write `<` in code as `&lt;`. Give each part a line lights up
  `data-k="key"`; several elements may share a key.
- `n` lists the lines as `[text, cue, say?]`. `cue` is a `data-k` in this scene,
  or `""`. Add `say` only when the shown text reads badly aloud: spell out
  abbreviations and codes (`L C D`, `C O 50`, `F 0 3`), and say `dot p y` for
  file names.
- Narration: plain, warm, conversational sentences, one idea each, about 8 to 30
  words. Explain why, not only what. Never read code aloud symbol by symbol.
- Classes the template styles: `col`, `row`, `box`, `box d` (dashed), `chip`,
  `chip k` (key), `cap` (caption), `mono`, `fld` (label/value grid of span
  pairs), `pair` (two columns), `big`, `chk` (tick list of divs), `pass`
  (terminal output), `tt` (table), `ho5` with `o`/`ok` spans (outcome tiles),
  `strip` with `off`/`on` spans (a sequence), `stp` (numbered list), `mini`
  (small pre), `eq`, `qs` (question cards), `chunks`, `tl`, `ho`, `dur`,
  `track`/`fill`/`mark` (a bar with a threshold line).

## 5. Build, check and publish

```
.venv/Scripts/python .claude/skills/narrate/assemble.py <scratchpad>/scenes.js --title "Feature 4" --out var/walkthroughs/feature-04.html --covers <every file the page explains>
```

`--covers` lists the project files the page makes claims about: the feature's
core code, prompts, data and tests, plus any file an exercise points at. Use
paths from the project root; shell globs are fine (`data/cases/heldout/HO-*.json`).

The script stops, writing nothing, if a cue has no matching `data-k`, the page
script doesn't parse, or a covered file is missing. Fix and rerun. On success it
writes the page, saves the scenes beside it as `feature-04.scenes.js` (the
lasting source for later edits, since the scratchpad is temporary), and records
the covered files with a SHA-256 each in `var/walkthroughs/manifest.json`.
`var/` is git-ignored, so all of it stays out of commits.

Then fold it into the one combined page the user watches, rather than
publishing a separate artifact for each walkthrough:

```
.venv/Scripts/python .claude/skills/narrate/combine.py
```

It writes `var/walkthroughs/all.html`: every feature walkthrough in the manifest
behind one dropdown, in feature order. Republish that file in place to the artifact
titled `Claim Denial Helper Walkthroughs` (find its slug and version with
`list_artifacts`, query `Claim Denial Helper Walkthroughs`, and call
`list_files` on it first) so the link stays the same. A walkthrough opens
directly at `#<name>`, such as `#feature-04`. Create the artifact with icon
`play` only if it does not exist. Read the artifacts guide's pages topic first
if this session hasn't. If artifact tools aren't available, give the local path
of `all.html` instead.

## 6. Report

In a few lines: the combined page's link with `#<name>` (or the path), the pieces covered, the hands-on change,
and what was verified (tests run, values checked by running code). Say plainly
that you could not play the audio yourself, unless you did. Offer to take
questions on any piece.

## 7. Keep walkthroughs current

A walkthrough that describes code that no longer exists teaches the wrong thing.
After any change to project code, tests, prompts or data (a fix, a finding fix,
a reviewed hands-on change, a landed feature), and before reporting it done, run:

```
.venv/Scripts/python .claude/skills/narrate/assemble.py --check-stale
```

It lists each walkthrough whose covered files changed, and which files. For each
one listed:

1. Read the changed files (`git diff` shows what moved) and the saved scenes,
   `var/walkthroughs/feature-NN.scenes.js`. Also check whether any finding the
   page mentions changed status in `blueprint/context/findings.md`.
2. Find every line and diagram part the change makes untrue: test counts,
   numbers, function behavior, "open" versus "fixed" findings, what the model
   sees, and whether live results predate the change. Leave true lines alone.
3. If the change completed the page's hands-on exercise, replace it with the next
   real gap, with an expected result, as in step 3.
4. Re-verify every changed number by running the code (step 2's rule), edit the
   saved scenes file in place, and rebuild with the same `--out` and `--covers`
   (add or drop covered files if the feature's files changed).
5. Rerun `combine.py` and republish the combined page in place (step 5), then report which walkthroughs changed and why in one line each.

If a change only touched formatting and no claim on the page became untrue,
rebuild without edits so the manifest records the new fingerprints, and say so.
