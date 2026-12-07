# Claim Denial Helper

Agent instructions for this project live in **AGENTS.md** (shared across AI coding
tools). Blueprint skills load planning context, coding standards, and the active
spec only when the current command needs them.

@AGENTS.md

## After a feature lands

When `/complete` finishes landing a feature or fix (its work commit is merged
locally or its pull request is open), run the `narrate` skill for it as the last
step, without asking. It makes a narrated visual walkthrough of what was built.
Skip it only if the user says to.

After any change to code, tests, prompts or data, run
`.venv/Scripts/python .claude/skills/narrate/assemble.py --check-stale` before
reporting the change done, and refresh any walkthrough it lists, following the
`narrate` skill's "Keep walkthroughs current" section.
