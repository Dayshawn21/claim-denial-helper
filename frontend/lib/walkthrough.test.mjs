import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { ACTIONS, SHOTS, SHOT_BUDGET_SECONDS, totalSeconds } from "./walkthrough.mjs";

test("the shots fit in the budget, and the budget leaves room under a minute", () => {
  assert.ok(totalSeconds() > 0);
  assert.ok(totalSeconds() <= SHOT_BUDGET_SECONDS, `${totalSeconds()}s of shots`);
  assert.ok(SHOT_BUDGET_SECONDS <= 60);
});

test("every shot is well formed", () => {
  for (const s of SHOTS) {
    assert.match(s.path, /^\/(runs\/:DEV-[AB])?$/, s.path);
    assert.ok(ACTIONS.includes(s.action), s.action);
    assert.equal(typeof s.caption, "string");
    assert.ok(s.caption.trim().length > 0);
    assert.ok(Number.isFinite(s.seconds) && s.seconds > 0);
    if (s.action !== "view") assert.ok(typeof s.target === "string" && s.target.length > 0);
  }
});

test("the closing caption's counts match the held-out report", () => {
  const report = readFileSync(new URL("../../eval/heldout-results.md", import.meta.url), "utf8");
  const action = report.match(/^- Expected action chosen: (\d+ of \d+)$/m)[1];
  const evidence = report.match(/^- Expected evidence cited: (\d+ of \d+)$/m)[1];
  const last = SHOTS.at(-1).caption;
  assert.ok(last.includes(`${action} cases`), last);
  assert.ok(last.includes(evidence), last);
});
