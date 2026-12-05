# Feature: Code-rendered facts and prose check

**From build-plan:** feature 5
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/code-rendered-facts-and-prose-check`

## Goal

Turn a decision from feature 4 into something a human can review without trusting
the model with facts. Code renders every factual sentence from the stored values of
the cited criterion and fields. A deterministic check blocks the draft when the
model's prose contains a number, date, duration or code that is not among those
cited stored values. The same check runs again when a reviewer approves edited text
and when it is exported, so changing "six weeks" to "six months" in a fact sentence
blocks approval and shows the mismatch.

## In scope

- Fact rendering in code: one sentence per cited field, a sentence for the cited
  criterion, and sentences for code-computed durations that rest on cited fields.
- The prose check: extract numbers, dates, durations and codes from text and compare
  them with what the cited stored values contain.
- A review packet built from a decision: rendered facts, prose-check result,
  redetermination deadline (existing `backend/deadline.py`), and an outcome:
  appeal draft, documentation question, correction note, blocked, or the existing
  "No draft generated: <reason>".
- `approve` and `export` as pure functions that re-run the check over edited fact
  sentences and prose and return either the approved/exported text or the
  mismatches.
- `scripts/decide.py` writes the review packet into the saved run and prints the
  outcome and any mismatches.

## Out of scope

- Storing approval or export state, edit history, or exported files (feature 7 owns
  storage; the SavedRun approval/export layout is still a TODO there).
- Any UI for editing, approving or exporting (feature 8).
- A formal appeal letter template (letterhead, addresses, signature). The appeal
  draft here is the criterion sentence, the fact sentences and the prose.
- Responsibility from the group code (feature 7 per the build plan).
- Repeatability runs (feature 6), the held-out eval (feature 9).
- Prompt changes and live model calls. No step in this feature calls the API.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then produce one review packet.
`workflow.checkpointCommits` is `disabled`, so no per-step commits. `/complete`
makes the final feature commit.

## Build steps

- [x] **Step 1 - Fact rendering** - add `backend/facts.py` with
  `render_facts(case, criterion, field_ids) -> list[Fact]`, where `criterion` is the
  cited policy chunk or `None`. Rules:
  - Criterion first: `"<document_id> <section> (<criterion_id>): <summary>"`.
  - One sentence per cited field, in cited order:
    `"<label>: <value> (<source document>, <source date>)."`, the source part only
    when the field has one. An undocumented field renders
    `"<label>: not documented in the record."`.
  - Values render by shape, never by model output: strings as-is, numbers as
    stored, ISO dates as ISO, lists joined with `"; "`, known dict shapes in plain
    words (pain/function scale `"NRS 8 of 10"`, `"ODI 52 percent"`; imaging
    modality and finding; procedure approach, region, laterality, levels,
    guidance; prior ESI sessions; claim lines `"CPT 64483, 1 unit, modifier LT,
    billed $650.00"`), any other dict as `key: value` pairs.
  - `rec.conservative_care` renders one sentence per entry with modality, start
    and end dates, the code-computed duration and the outcome. A duration in days
    that divides by 7 also shows weeks in words: `"(42 days, six weeks)"`.
  - Code-computed pain duration (from `derived()` in `decision_context.py`)
    renders when `rec.pain.onset_date` or `claim.date_of_service` is cited:
    `"Pain duration on the date of service <dos>: <n> days (onset <onset>)."`,
    or `"...: not computable, <missing labels> not documented."`.
  *Done when:* `tests/test_facts.py` passes for: DEV-A citing `L39240.CI.1.c` with
  `rec.conservative_care` and `rec.pain.onset_date` renders the criterion sentence,
  two conservative-care sentences each containing `42 days, six weeks`, and a pain
  duration of 78 days; DEV-B citing `rec.conservative_care` renders
  "Noninvasive conservative care: not documented in the record."; a `None`
  criterion renders no criterion sentence; every field id in every seeded case
  (dev and held-out, read directly from JSON, no model involved) renders without
  error.
- [x] **Step 2 - Prose check** - add `backend/prose_check.py` with
  `allowed_values(case, criterion, field_ids)`, `extract(text)` and
  `check(texts: dict[str, str], allowed) -> CheckResult`. The allowed set is
  `extract()` run over every string and number in the cited fields' values and
  sources, the cited criterion's id, document id, version, section, summary and
  text, plus the durations
  and input dates of any derived duration included by the step 1 rule. Extraction
  and normalization rules are under Data / contracts.
  *Done when:* `tests/test_prose_check.py` passes for: the stored DEV-A and DEV-B
  prose from the feature 4 runs (copied in as fixtures) passes against their cited
  ids; every DEV-A and DEV-B rendered fact sentence passes; `"six months"`,
  `"5 weeks"`, `"2026-07-07"`, `"July 7, 2026"`, `"$700"`, `"three sessions"` and
  `"L39241"` each fail with the right kind; `"six weeks"`, `"42 days"`,
  `"2026-07-06"`, `"July 6, 2026"`, `"7/6/2026"` and `"four (4) weeks"` pass for
  DEV-A; `"one-sided"`, `"no one"` and `"single-level"` do not count as numbers;
  mismatches name where they were found (`prose` or `fact[i]`).
- [x] **Step 3 - Review packet, approval and export** - add `backend/review.py`:
  - `build_review(decision, case) -> Review`: for `no_decision`, outcome
    `no_draft` with the decision's reason. Otherwise render facts, run the check
    over facts and prose, compute the deadline from `remit.notice_date` and
    `remit.documented_receipt_date` (documented values only). A failed check sets
    outcome `blocked` with the mismatches and no draft text. A passing check sets
    `appeal_draft`, `documentation_question` or `correction_note` by action.
    `documentation_question` adds a code-rendered question:
    `"Please provide documentation of <labels> for <criterion_id>: <summary>"`,
    naming the cited fields that are undocumented, or all cited fields when none
    are.
  - `approve(review, case, *, facts, prose) -> Review`: re-checks the edited facts
    and prose against the allowed set rebuilt from the case and the review's cited
    ids. Pass returns status `approved` with the edited text; fail returns status
    `blocked` with the mismatches and leaves the original text untouched.
    Approving a `no_draft` or `blocked` review is refused with a reason.
  - `export(review, case) -> ExportResult`: refuses anything not `approved`,
    re-checks the approved text, and returns plain text (criterion sentence,
    facts, prose, question when present, deadline line) or the mismatches.
  *Done when:* `tests/test_review.py` passes for: a fake DEV-A appeal decision
  gives `appeal_draft` with facts, a passing check and the deadline that
  `redetermination_deadline` returns for its notice date; a fake DEV-B gather
  decision gives `documentation_question` naming "Noninvasive conservative care";
  prose containing an uncited number gives `blocked` with the mismatch; a
  `no_decision` gives `no_draft` with the "No draft generated:" reason; **the
  regression: editing DEV-A's fact sentence from "six weeks" to "six months" makes
  `approve` return `blocked` with a `duration` mismatch on that `fact[i]` showing
  "six months"**; an unchanged approve passes and export returns text containing
  every fact; export of an approved review whose fact was altered afterwards is
  blocked; export of a non-approved review is refused. Full suite stays green.
- [x] **Step 4 - Saved run** - `scripts/decide.py` calls `build_review` and stores
  it under `review` in the saved run (dates as ISO strings), prints the outcome,
  the fact sentences, and any mismatches.
  *Done when:* `CDH_DAILY_SPEND_CAP_USD=0 .venv/Scripts/python scripts/decide.py
  DEV-A` spends nothing and writes a saved run whose `review.outcome` is `no_draft`
  with the cap reason; a unit test drives `save_run` with a fake decided result and
  checks `review` serializes to JSON. No live call is made in this feature.

## Implementation notes

- `find_criterion` in `backend/review.py` also resolves code-rule ids from the code
  table (today only `CODE.RARC.MA130`), shaped like a policy chunk, so a `correct`
  decision on a code rule still gets a criterion sentence and allowed values.
- `approve` refuses by `outcome` (`no_draft`, `blocked`), not by `status`, so a draft
  whose edits were blocked can be fixed and approved again.
- A conservative-care entry without dates renders which date is missing (the
  rendered-fact side of finding F-05; `derived()` itself is unchanged).
- The saved-run test lives in `tests/test_decide_script.py`; `save_run` takes an
  optional `runs_dir` so the test writes to a temp folder.
- Step 4 check: `CDH_DAILY_SPEND_CAP_USD=0` run wrote
  `var/runs/DEV-A-20261205T033705Z.json` with `review.outcome: no_draft`, the cap
  reason and deadline 2027-01-25; no spend.

## Files / areas

- `backend/facts.py`, `backend/prose_check.py`, `backend/review.py` - new
- `tests/test_facts.py`, `tests/test_prose_check.py`, `tests/test_review.py`,
  `tests/test_decide_script.py` - new
- `scripts/decide.py` - add the review packet to the saved run
- Reads: `backend/decision_context.py` (`case_fields`, `derived`, `load_policy`),
  `backend/deadline.py`, `backend/decision.py` (`Decision`), seed data under `data/`

## Data / contracts

**Fact** (`TypedDict`): `{"ref": str, "text": str}` where `ref` is the criterion
id, a field id, `rec.conservative_care[i]`, or `derived.pain_duration_days`.

**Extraction and normalization** (`extract(text) -> set[Token]`, a token is
`(kind, normalized)`), applied in this order, each match removed before the next:

1. `date` - ISO `YYYY-MM-DD`, `M/D/YYYY`, and `Month D, YYYY` (full or
   three-letter month) normalize to ISO.
2. `duration` - a quantity plus `day|week|month|year` (singular, plural or
   hyphenated, e.g. `six-week`). The quantity is digits or a number word
   (`zero` to `twenty`, `thirty` to `ninety` by tens), with an optional
   parenthetical repeat as in the policy's `four (4) weeks`. Days and weeks
   normalize to a day count; months and years stay `(n, unit)` and only match the
   same stated unit.
3. `code` - a token mixing letters and digits (`M51.16`, `N115`, `L4`,
   `L39240.CI.1.c`), split on hyphens, compared uppercase.
4. `number` - remaining digit runs, with optional `$`, thousands commas, decimals
   and `%`; `8/10` yields 8 and 10; compared as `Decimal` so `650` equals `650.0`.
   Remaining number words `two` to `twenty` and the tens count as numbers too.
   `one` counts only inside a duration, because `no one`, `one-sided` and `the one
   criterion` are ordinary English; `single`, `twice` and `half` are not checked.

A text passes when every token it yields is in the allowed set.

**CheckResult**: `{"passed": bool, "mismatches": [{"where": "prose" | "fact[i]" |
"question", "kind": "date|duration|code|number", "text": "<as written>"}]}`.

**Review** (`TypedDict`, JSON-serializable after ISO date conversion):
`case_id`, `action`, `criterion_id`, `field_ids`, `status` (`draft | approved |
blocked | no_draft`), `outcome` (`appeal_draft | documentation_question |
correction_note | blocked | no_draft`), `facts: list[Fact]`, `prose`, `question`
(str | None), `check: CheckResult | None`, `deadline` (the
`redetermination_deadline` result), `reason` (str | None).

**ExportResult**: `{"status": "exported", "text": str}` or `{"status": "blocked",
"check": CheckResult}` or `{"status": "refused", "reason": str}`.

## Testing

`.venv/Scripts/python -m pytest` (no live API calls). New tests per step as listed.
The six-weeks-to-six-months regression lives in `tests/test_review.py` under a name
that says so. Fixture prose is copied from the existing saved runs; no API call.

## Notes for the AI

- The model never computes dates or renders facts. Every sentence in `facts` and
  `question` is built from stored values or `derived()`; never from model prose.
- Build the allowed set by running the same `extract()` over stored values, so
  formatting differences (ISO vs. `July 6, 2026`, `650.0` vs. `$650`) cannot cause
  false mismatches and a fact sentence always passes when unedited.
- Held-out cases are read only in the step 1 shape-coverage test. Never load them
  through `load_case` and never edit them.
- Keep the extractor in plain `re`; no new dependency.
- Rendered user text (model prose, edits) is kept as plain strings; no HTML is
  produced here. Feature 8 must render it as text.
- Choices made here that you can redirect at review: `one` is ignored outside
  durations; the appeal draft is facts plus prose, not a letter; the gather
  question wording above; a duration in prose must equal a computed one exactly
  (no "about 11 weeks" for 78 days).


<!-- blueprint:completion {"schemaVersion":2,"specBytes":13418,"specSha256":"84c222b48fdd4c8471ecbddff22022061bfadb4265be0a09f9edf2ff541e4eee","branch":"refs/heads/feature/code-rendered-facts-and-prose-check","head":"09d58e08452fef9a07d9490f04029b81d103bb7e","baseRef":"refs/heads/master","baseCommit":"09d58e08452fef9a07d9490f04029b81d103bb7e","sourceTree":"727caafa7e5c79593ecacd3398ff7ba2d91dafeb","landing":"local-merge","absentOptional":[]} -->

## Try it now

Show the "six weeks" to "six months" regression without a model call:

```powershell
.venv/Scripts/python -c "from backend.decision import Decision; from backend.decision_context import load_case; from backend.review import build_review, approve; c=load_case('DEV-A'); r=build_review(Decision(case_id='DEV-A',outcome='decided',action='appeal',criterion_id='L39240.CI.1.c',field_ids=['rec.conservative_care','rec.pain.onset_date'],prose='Care failed.',reason=None,call=None),c); f=[x['text'].replace('six weeks','six months') for x in r['facts']]; print(approve(r,c,facts=f,prose=r['prose'])['check']['mismatches'])"
```

Expected: two `duration` mismatches with text "six months", on `fact[1]` and `fact[2]`.
