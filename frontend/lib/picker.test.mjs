import assert from "node:assert/strict";
import test from "node:test";

import { newestRunByCase } from "./picker.ts";

const cases = [
  { case_id: "HO-02", split: "heldout", title: null },
  { case_id: "DEV-B", split: "dev", title: "B" },
  { case_id: "HO-01", split: "heldout", title: null },
  { case_id: "DEV-A", split: "dev", title: "A" },
];

// In /runs order: ts DESC, id DESC. Runs 9 and 4 share a ts; 9 comes first.
const runs = [
  { id: 9, case_id: "DEV-A", ts: "2026-12-08T21:00:00+00:00" },
  { id: 4, case_id: "DEV-A", ts: "2026-12-08T21:00:00+00:00" },
  { id: 6, case_id: "HO-01", ts: "2026-12-07T10:00:00+00:00" },
  { id: 2, case_id: "DEV-A", ts: "2026-12-04T19:58:39+00:00" },
];

test("dev cases come first, then held-out, each by case id", () => {
  const rows = newestRunByCase(cases, runs);
  assert.deepEqual(
    rows.map((r) => r.case.case_id),
    ["DEV-A", "DEV-B", "HO-01", "HO-02"],
  );
});

test("the first run in /runs order wins, so a ts tie goes to the larger id", () => {
  const [devA] = newestRunByCase(cases, runs);
  assert.equal(devA.newest.id, 9);
  assert.equal(devA.count, 3);
});

test("a case with no saved run has no newest run and a count of 0", () => {
  const rows = newestRunByCase(cases, runs);
  const devB = rows.find((r) => r.case.case_id === "DEV-B");
  assert.equal(devB.newest, null);
  assert.equal(devB.count, 0);
  assert.equal(rows.find((r) => r.case.case_id === "HO-01").newest.id, 6);
});

test("the input lists are not changed", () => {
  const before = cases.map((c) => c.case_id);
  newestRunByCase(cases, runs);
  assert.deepEqual(cases.map((c) => c.case_id), before);
});
