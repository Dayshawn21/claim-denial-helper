import assert from "node:assert/strict";
import test from "node:test";

import { intakeEnabled, intakeResultFrom } from "./intake.ts";

test("intake is on only with CDH_LOCAL_INTAKE=1 and never in the replay build", () => {
  assert.equal(intakeEnabled({}), false);
  assert.equal(intakeEnabled({ CDH_LOCAL_INTAKE: "0" }), false);
  assert.equal(intakeEnabled({ CDH_LOCAL_INTAKE: "true" }), false);
  assert.equal(intakeEnabled({ CDH_LOCAL_INTAKE: "1" }), true);
  assert.equal(intakeEnabled({ CDH_LOCAL_INTAKE: "1", CDH_REPLAY: "0" }), true);
  assert.equal(intakeEnabled({ CDH_LOCAL_INTAKE: "1", CDH_REPLAY: "1" }), false);
  assert.equal(intakeEnabled({ CDH_REPLAY: "1" }), false);
});

const ok = {
  run: { case_id: "LOCAL-1" },
  case: { case_id: "LOCAL-1" },
  responsibility: {},
  criterion: null,
  code_rule: null,
  saved: "var/intake/LOCAL-1.json",
};

test("the API answer maps to one page state", () => {
  assert.equal(intakeResultFrom(200, ok).kind, "ok");
  assert.deepEqual(intakeResultFrom(404, { detail: "Not Found" }), { kind: "disabled" });
  const errors = [{ path: "case_id", message: "bad" }];
  assert.deepEqual(intakeResultFrom(422, { detail: "Invalid case.", errors }), {
    kind: "invalid",
    errors,
  });
  assert.deepEqual(intakeResultFrom(500, { detail: "Intake failed." }), { kind: "failed" });
});

test("a malformed answer is a failure, never a half-shown result", () => {
  assert.deepEqual(intakeResultFrom(422, { detail: [{ loc: ["body"] }] }), { kind: "failed" });
  assert.deepEqual(intakeResultFrom(422, { errors: [] }), { kind: "failed" });
  assert.deepEqual(intakeResultFrom(200, undefined), { kind: "failed" });
  assert.deepEqual(intakeResultFrom(200, { ...ok, saved: 3 }), { kind: "failed" });
  assert.deepEqual(intakeResultFrom(200, { run: {} }), { kind: "failed" });
});
