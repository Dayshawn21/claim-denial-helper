import assert from "node:assert/strict";
import test from "node:test";

import { replayGet } from "./replay.ts";

const data = {
  format: 1,
  cases: [{ case_id: "DEV-A", split: "dev", title: "A" }],
  case: { "DEV-A": { case: { case_id: "DEV-A" } } },
  runs: [{ id: 7, case_id: "DEV-A" }],
  run: { 7: { id: 7, case_id: "DEV-A" } },
  policy: { "2026-03-02": [{ criterion_id: "L39240.CI.1.c" }] },
};

test("lists come back whole", () => {
  assert.deepEqual(replayGet(data, "/cases"), { kind: "ok", data: data.cases });
  assert.deepEqual(replayGet(data, "/runs"), { kind: "ok", data: data.runs });
});

test("a stored case, run and policy date are found", () => {
  assert.deepEqual(replayGet(data, "/cases/DEV-A"), { kind: "ok", data: data.case["DEV-A"] });
  assert.deepEqual(replayGet(data, "/runs/7"), { kind: "ok", data: data.run[7] });
  assert.deepEqual(replayGet(data, "/policy?date_of_service=2026-03-02"), {
    kind: "ok",
    data: data.policy["2026-03-02"],
  });
});

test("unknown ids and dates are not found", () => {
  for (const path of [
    "/runs/8",
    "/cases/DEV-C",
    "/cases/constructor",
    "/cases/%E0%A4%A",
    "/policy?date_of_service=2020-01-01",
    "/policy",
    "/nothing",
  ]) {
    assert.deepEqual(replayGet(data, path), { kind: "not_found" }, path);
  }
});

test("a file of another format answers nothing", () => {
  assert.deepEqual(replayGet({ ...data, format: 2 }, "/cases"), { kind: "not_found" });
});
