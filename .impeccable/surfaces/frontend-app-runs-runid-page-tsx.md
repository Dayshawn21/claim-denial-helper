---
version: 1
slug: "frontend-app-runs-runid-page-tsx"
primary_target: "frontend/app/runs/[runId]/page.tsx"
related_targets: ["frontend/app/page.tsx","frontend/app/layout.tsx"]
---

# Surface: review app (saved runs list + run review)

Mode: Operate. Audience: billing staff first, portfolio reviewers second. Task: read a saved recommendation, check its cited evidence and deadline. Scope: restyle both screens; same data, same behavior, no new features.

## Direction contract

THESIS: A clean category-standard review app (sidebar shell, grid, tables) where every value code copied from the record arrives as a carbon impression. Refuses the grey-card dashboard where model prose and stored facts look identical.

OWN-WORLD: Form-green (#17463f) sidebar and rules; cool white ground; carbon blue-violet mono for ids, codes, dates and amounts; copy stock colours do real jobs: white = correct, canary = gather, pink = appeal. Condensed caps labels like printed form captions. Hairline borders, 4px radius at most.

STORY: Staff see the verdict and deadline first, open each citation to verify it, and see plainly what is missing.

FIRST VIEWPORT: Green sidebar left (name, Saved runs, synthetic-data badge). Content: case title with meta strip (saved, model, effort, cost, review source); verdict as the top sheet of a three-copy set (chosen copy on top, its colour behind) beside a deadline card with the date in carbon type; cited evidence table below.

FORM: Carbon Copy (grounded candidate 6) fused with the category standard at the user's request. seed:b19d4a5c02c2673b. Signature: the three-copy verdict stack and carbon-ink values; cited/uncited on one fixed dot ramp.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
