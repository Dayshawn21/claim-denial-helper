import assert from "node:assert/strict";
import test from "node:test";

import { renderableReview } from "./review.ts";

const base = {
  status: "draft",
  outcome: "appeal_draft",
  action: "appeal",
  criterion_id: "L39240.CI.1.c",
  prose: "The record documents failed conservative care.",
  question: null,
  reason: null,
  field_ids: ["rec.conservative_care"],
  facts: [{ ref: "rec.conservative_care", text: "Conservative care: documented" }],
  check: { passed: true, mismatches: [] },
};

test("a review with a computed deadline renders", () => {
  const r = { ...base, deadline: { deadline: "2027-01-25", steps: ["Deadline: 2027-01-25."] } };
  assert.equal(renderableReview(r), r);
});

test("a review with a missing deadline renders", () => {
  const r = { ...base, deadline: { missing: ["notice_date", "documented_receipt_date"] } };
  assert.equal(renderableReview(r), r);
});

test("F-29: a review whose receipt date is before the notice date still renders", () => {
  const r = { ...base, deadline: { reversed: ["notice_date", "documented_receipt_date"] } };
  assert.equal(renderableReview(r), r);
});

test("a malformed reversed deadline is refused", () => {
  assert.equal(renderableReview({ ...base, deadline: { reversed: "notice_date" } }), null);
  assert.equal(renderableReview({ ...base, deadline: { reversed: [1] } }), null);
});

test("a deadline of no known shape is refused", () => {
  assert.equal(renderableReview({ ...base, deadline: {} }), null);
});

test("a review whose remittance rules out an appeal renders with no deadline", () => {
  const r = { ...base, deadline: { no_appeal: ["MA130"] } };
  assert.equal(renderableReview(r), r);
});

test("a malformed no-appeal deadline is refused", () => {
  assert.equal(renderableReview({ ...base, deadline: { no_appeal: [] } }), null);
  assert.equal(renderableReview({ ...base, deadline: { no_appeal: "MA130" } }), null);
  assert.equal(renderableReview({ ...base, deadline: { no_appeal: [130] } }), null);
});
