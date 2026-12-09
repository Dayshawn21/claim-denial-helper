import assert from "node:assert/strict";
import test from "node:test";

import { intakeEnabled } from "./intake.ts";
import { isMissingRoute } from "./missing-route.ts";

const runIds = new Set(["1", "28"]);
// The state proxy.ts builds from an environment.
const state = (env) => ({ intakeOn: intakeEnabled(env), replay: env.CDH_REPLAY === "1", runIds });
const REPLAY = state({ CDH_REPLAY: "1" });
const LOCAL = state({});

test("intake is missing unless the local flag is on, and always with the replay", () => {
  assert.equal(isMissingRoute("/intake", LOCAL), true);
  assert.equal(isMissingRoute("/intake", state({ CDH_LOCAL_INTAKE: "1" })), false);
  assert.equal(isMissingRoute("/intake/", state({ CDH_LOCAL_INTAKE: "1" })), false);
  assert.equal(isMissingRoute("/intake", state({ CDH_LOCAL_INTAKE: "1", CDH_REPLAY: "1" })), true);
  assert.equal(isMissingRoute("/intake", state({ CDH_LOCAL_INTAKE: "true" })), true);
});

test("a run id that is not a positive integer is missing in any build", () => {
  for (const id of ["abc", "0", "01", "-1", "1.5", "%31"]) {
    assert.equal(isMissingRoute(`/runs/${id}`, LOCAL), true, id);
    assert.equal(isMissingRoute(`/runs/${id}`, REPLAY), true, id);
  }
});

test("in the replay build a run must be in the replay file", () => {
  assert.equal(isMissingRoute("/runs/28", REPLAY), false);
  assert.equal(isMissingRoute("/runs/28/", REPLAY), false);
  assert.equal(isMissingRoute("/runs/999999", REPLAY), true);
});

test("with the live API an unknown well-formed id is left to the page", () => {
  assert.equal(isMissingRoute("/runs/999999", LOCAL), false);
});

test("other paths are never missing here", () => {
  for (const path of ["/", "/runs", "/runs/", "/runs/28/extra", "/intakes"]) {
    assert.equal(isMissingRoute(path, REPLAY), false, path);
  }
});
