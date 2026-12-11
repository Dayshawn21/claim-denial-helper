// The shot list for the silent, captioned walkthrough video of the public replay.
// scripts/record-walkthrough.mjs plays it in order. Each shot names a page, one
// action, the caption shown over it, and how long it holds.
//
// path: "/" is the case picker. "/runs/:DEV-A" and "/runs/:DEV-B" are resolved by
//   the recorder to the newest saved run of that case in data/replay.json.
// action:
//   "view"          - open or stay on the page as it is
//   "scroll"        - scroll the heading named `target` into view
//   "clickEvidence" - click the cited-evidence row whose id is `target`, opening it
// Captions are plain text; the recorder sets them with textContent.

export const ACTIONS = ["view", "scroll", "clickEvidence"];

// The seconds the shots hold. Page loads, scrolling and clicks add about 11
// seconds on top (measured 2026-12-08), so this stays well below 60. The
// recorder checks the saved file's real length against 60 either way.
export const SHOT_BUDGET_SECONDS = 45;

export const SHOTS = [
  {
    path: "/",
    action: "view",
    caption:
      "Should billing staff correct the claim, gather documentation, or appeal? Saved runs on synthetic Medicare denials; nothing runs the model live.",
    seconds: 5,
  },
  {
    path: "/runs/:DEV-A",
    action: "view",
    caption:
      "DEV-A meets the policy criterion, so it gets an appeal draft for human review. Each run is labeled with model, effort and cost.",
    seconds: 5,
  },
  {
    path: "/runs/:DEV-A",
    action: "scroll",
    target: "Redetermination deadline",
    caption:
      "Code computes the deadline: notice date + 5 days + 120 days, rolled past weekends and federal holidays.",
    seconds: 4,
  },
  {
    path: "/runs/:DEV-A",
    action: "clickEvidence",
    target: "L39240.CI.1.c",
    caption: "Click cited evidence: the LCD criterion's exact text, version and effective dates.",
    seconds: 5,
  },
  {
    path: "/runs/:DEV-A",
    action: "clickEvidence",
    target: "rec.conservative_care",
    caption: "Each cited record field opens to show its stored value and source document.",
    seconds: 4,
  },
  {
    path: "/runs/:DEV-A",
    action: "scroll",
    target: "Facts (written by code from stored values)",
    caption:
      "Code writes the facts from stored values. The prose check blocks any number or date that isn't among the cited values.",
    seconds: 4,
  },
  {
    path: "/runs/:DEV-B",
    action: "view",
    caption: "DEV-B is the same case with one fact missing: conservative care isn't documented.",
    seconds: 4,
  },
  {
    path: "/runs/:DEV-B",
    action: "clickEvidence",
    target: "rec.conservative_care",
    caption: "The cited field opens: conservative care is not documented in the record.",
    seconds: 4,
  },
  {
    path: "/runs/:DEV-B",
    action: "scroll",
    target: "Documentation question",
    caption: "So there is no letter. It asks a specific documentation question instead.",
    seconds: 5,
  },
  {
    path: "/",
    action: "view",
    caption:
      "Held-out eval, run once: expected action chosen in 12 of 13 cases, labeled evidence cited in 9 of 13.",
    seconds: 5,
  },
];

export function totalSeconds(shots = SHOTS) {
  return shots.reduce((sum, s) => sum + s.seconds, 0);
}
