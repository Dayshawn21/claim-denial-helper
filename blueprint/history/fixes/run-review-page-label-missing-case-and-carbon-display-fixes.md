# Fix: Run review page label, missing-case and Carbon display fixes

**Type:** Fix
**Status:** verified
**Branch:** fix/run-review-page-label-missing-case-and-carbon-display-fixes
**Fixes:** F-25, F-26, F-27, F-39

## The problem

Three P3 display defects on the run review page (`frontend/app/runs/[runId]/`):

| Finding | Where | What is wrong |
|---|---|---|
| F-25 | `page.tsx:173` | `ACTION_LABEL[review.action] ?? review.action` reads a plain object, so an imported run whose action is `"constructor"` (or another inherited key) gets a function back and the verdict heading renders empty. |
| F-26 | `page.tsx:333-338` (`criterionView`) | When the case lookup returns not found, `dos` is undefined and the cited criterion reads "No date of service to select policy", hiding the real problem: the case record is missing. |
| F-27 | `evidence.tsx:124-129`, `evidence.tsx:200-205`, `page.tsx:284-287`, `app/page.tsx:73` | Record values print in plain sans against DESIGN.md's Carbon Rule: the field source document and date, the policy document id, version, jurisdiction, effective and end dates, and the responsibility group label and responsibility. A missing cost also reads "None" on the runs list but "Not Recorded" on the run page. |

## The fix

- **F-25:** use the existing `isAction` guard the verdict sheet already computes (`chosen`): render `ACTION_LABEL[chosen]` when the action is one of the three, the raw stored string otherwise, and "No decision" when there is none. No change to `action.tsx`.
- **F-26:** add a `case_not_found` kind to `CriterionView` in `evidence.tsx`. `criterionView` returns it when `caseResult.kind === "not_found"`, before the date-of-service check (a run-level `code_rule` still wins, since it needs no case). Closed caption: "Case record not found" (hollow red dot, like other gaps); detail: "The case record for this run was not found, so policy evidence cannot be selected." The `unavailable` and `no_date_of_service` paths are unchanged.
- **F-27:**
  - Print each record value in carbon and keep its placeholder in muted plain sans, since placeholders are UI copy, not record values (DESIGN.md: carbon means "copied from the stored record"; "None / Not Recorded" placeholders are muted). Placeholder wording stays as it is.
  - Field detail **Source**: the joined document and date in a `carbon` span; "No source recorded" stays muted.
  - Policy detail rows **Document**, **Version**, **Jurisdiction**, **Effective**, **Ends**: value in a `carbon` span, placeholder muted. Contractor name, section and summary are prose-like labels and stay sans.
  - Responsibility **Group label** and **Responsibility** `dd`s get `className="carbon"` (both come from the stored code table by code, like the group code already printed in carbon).
  - Missing cost reads **"Not Recorded"** in both places: change the runs list (`app/page.tsx:73`) from "None" to match the run page and the Model column beside it. The criterion column's "None" (no criterion cited) is a different meaning and stays.
- No new dependencies, components beyond a tiny local helper in `evidence.tsx` if it removes repetition, or styling rules: the `carbon` and `muted` classes already exist.

Must not break: the verdict sheet's copy colours, the other `CriterionView` captions, lint, and the production build.

## Build steps

- [x] Apply the three repairs in `frontend/app/runs/[runId]/page.tsx`, `frontend/app/runs/[runId]/evidence.tsx` and `frontend/app/page.tsx`.
   **Done when:** a review with action `"constructor"` renders the text `constructor` in the verdict heading; a run whose case is missing shows "Case record not found" on the cited criterion; the listed values render inside `.carbon` with their placeholders muted; a missing cost reads "Not Recorded" on both pages; Verify passes.
- [x] Repair F-39 (found by `/audit current`): in `evidence.tsx`, move `carbon` off the field value `dd` onto the stored scalars `Value` prints, and print a null or empty-array value as a muted "None" instead of "none" in carbon. No CSS change.
  **Done when:** a documented field whose value is `[]` (held-out HO-09, HO-12) shows a grey sans "None", stored strings, numbers and booleans still print in carbon, and Verify passes.

## Verify

- `.venv/Scripts/python -m pytest`, then `npm --prefix frontend run lint`, then `npm --prefix frontend run build`.
- Read the diff against each row of the problem table (the frontend has no unit-test harness; browser checks need the API and a seeded database, so they are optional: open a saved run, expand a cited field and the cited criterion, and confirm the values are blue-violet monospace and placeholders are grey sans).


<!-- blueprint:completion {"schemaVersion":2,"specBytes":4680,"specSha256":"c2852db9801f32fa9dd88432a485e1b4e2cc1ba8d8a8b2e1a09e5f021e32561b","branch":"refs/heads/fix/run-review-page-label-missing-case-and-carbon-display-fixes","head":"26264491077c8e78066cbefe1335e69c7497b6ab","baseRef":"refs/heads/master","baseCommit":"26264491077c8e78066cbefe1335e69c7497b6ab","sourceTree":"1111902cf81564688eccb9667ca92b1428fbabf7","landing":"pull-request","absentOptional":[]} -->

## Findings

### run-review-page-label-missing-case-and-carbon-display-fixes/F-25 [P3] closed - The verdict label lookup is not guarded against inherited keys

**File:** frontend/app/runs/[runId]/page.tsx:173
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** `ACTION_LABEL[review.action] ?? review.action` reads a plain object (frontend/app/action.tsx:6), so a stored action such as "constructor" returns a function and the verdict renders empty. Reachable only through an imported run file, since `renderableReview` checks only that `action` is a string.
**Suggested fix:** Use the existing `isAction` guard that `ActionChip` uses: `isAction(review.action) ? ACTION_LABEL[review.action] : review.action`.
**Resolution:** Fixed 2026-12-08 by /implement (fix/run-review-page-label-missing-case-and-carbon-display-fixes): the verdict heading uses the `isAction`-narrowed `chosen` action for the label lookup and shows the raw stored string otherwise. Closed 2026-12-08 by /audit (scope: current; all lenses; same-session review, not independent): re-read page.tsx:167-173; the label lookup now indexes `ACTION_LABEL` only with the `isAction`-narrowed `chosen`, an unknown string renders as itself and an empty or null action as "No decision"; no new defect.

### run-review-page-label-missing-case-and-carbon-display-fixes/F-26 [P3] closed - A missing case is reported as a missing date of service

**File:** frontend/app/runs/[runId]/page.tsx:334
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** When the case lookup returns not found, `dos` is undefined and the cited criterion shows "No date of service to select policy", hiding the real problem (the case record is missing).
**Suggested fix:** Return a not-found view before the date-of-service check when `caseResult.kind === "not_found"`.
**Resolution:** Fixed 2026-12-08 by /implement: `criterionView` returns a new `case_not_found` view before the date-of-service check, captioned "Case record not found". Closed 2026-12-08 by /audit (scope: current; all lenses; same-session review, not independent): re-read page.tsx:328-343 and evidence.tsx; `not_found` returns `case_not_found` after the code-rule and unavailable checks, and both its caption and detail switch cases are covered (the build type-checks the exhaustive switches); no new defect.

### run-review-page-label-missing-case-and-carbon-display-fixes/F-27 [P3] closed - Some record values render in plain sans, against DESIGN.md's Carbon rule

**File:** frontend/app/runs/[runId]/evidence.tsx:126
**Found:** 2026-12-08 by /audit (scope: full; all lenses)
**Why it matters:** DESIGN.md says never to print a record value in plain sans. Field source document and date (evidence.tsx:126-128), the policy version and effective/end dates (evidence.tsx:200-207) and the responsibility group label (page.tsx:285-287) do. A missing cost also reads "None" on the runs list (app/page.tsx:76) but "Not Recorded" on the run page (page.tsx:141).
**Suggested fix:** Add `className="carbon"` to those `dd` elements and use one placeholder for a missing cost.
**Resolution:** Fixed 2026-12-08 by /implement: the field source, policy document id, version, jurisdiction, effective and end dates, and responsibility group label and responsibility print in carbon with muted placeholders; a missing cost reads "Not Recorded" on both pages. Closed 2026-12-08 by /audit (scope: current; all lenses; same-session review, not independent): re-read every listed `dd`; values print in `.carbon` with placeholders in `.muted`, and both missing-cost placeholders read "Not Recorded". The nested `Value` placeholder found in the same file is recorded separately as F-39.

### run-review-page-label-missing-case-and-carbon-display-fixes/F-39 [P3] closed - Empty record values print the placeholder "none" in carbon

**File:** frontend/app/runs/[runId]/evidence.tsx:139
**Found:** 2026-12-08 by /audit (scope: current; all lenses)
**Why it matters:** `Value` returns the text "none" for a null value or an empty array, and it renders inside `<dd className="value carbon">`, so a placeholder (UI copy) prints as a carbon record value, the reverse of DESIGN.md's Carbon Rule. Reachable: held-out cases HO-09 and HO-12 store documented fields whose value is `[]`.
**Suggested fix:** Return `<span className="muted">None</span>` (title case, like the other placeholders) for the null and empty-array cases in `Value`.
**Resolution:** Fixed 2026-12-08 by /implement: `carbon` moved off the field value `dd` onto the stored scalars `Value` prints; a null or empty-array value prints as a muted "None". Closed 2026-12-08 by /audit (scope: current; all lenses; same-session review, not independent): re-read `FieldDetail` and `Value`; null and empty arrays render a muted "None" in body sans, every stored scalar (string, number, boolean, other) renders inside `.carbon`, and nested object keys keep the existing `.value dl.meta dt` body-font rule; no new defect.

## Try it now

Needs the API and frontend dev servers (`AGENTS.md` Commands) on a seeded database.

1. Open http://localhost:3000 and look at the Cost column: a run with no recorded cost reads "Not Recorded" in grey, as on its run page.
2. Open a saved run, expand a cited record field and the cited criterion.
3. Expected: the field's value and source, and the policy's document, version, jurisdiction, effective and end dates, print in blue-violet monospace; placeholders such as "No source recorded" or "None" print in grey sans. In the Responsibility panel, the group label and responsibility print in blue-violet monospace.
