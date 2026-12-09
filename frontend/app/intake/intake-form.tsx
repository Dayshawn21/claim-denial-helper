"use client";

import { useActionState, useState } from "react";
import type { CaseRecord } from "@/lib/api";
import { INTAKE_MESSAGE, type IntakeData, type IntakeResult } from "@/lib/intake";
import { findField, renderableReview, shownList, shownText } from "@/lib/review";
import { titleCase } from "../format";
import { CheckView, DeadlineView, Recommendation, ResponsibilityPanel } from "../review-parts";
import CitedEvidence, { type CriterionView, type FieldView } from "../runs/[runId]/evidence";
import { Stamp } from "../stamp";
import { submitIntake } from "./actions";

// Local intake form. The text box is controlled so the pasted case survives a
// failed run; errors and results from the last run are hidden while a new one runs.
export default function IntakeForm() {
  const [text, setText] = useState("");
  const [result, action, pending] = useActionState<IntakeResult, FormData>(submitIntake, {
    kind: "idle",
  });
  const errors = !pending && result.kind === "invalid" ? result.errors : null;

  return (
    <>
      <form action={action} className="intake-form">
        <label htmlFor="case_json" className="label">
          Case JSON
        </label>
        <p id="intake-help" className="muted small">
          The same shape as a file in data/cases/. Seeded and held-out cases are refused.
        </p>
        <textarea
          id="case_json"
          name="case_json"
          value={text}
          onChange={(e) => setText(e.target.value)}
          required
          spellCheck={false}
          rows={18}
          aria-describedby={errors ? "intake-help intake-errors" : "intake-help"}
          aria-invalid={errors ? true : undefined}
        />
        <button type="submit" className="run-button" disabled={pending}>
          {pending ? "Running live decision..." : "Run live decision"}
        </button>
      </form>
      <div id="intake-errors" role="alert" className="intake-status">
        {errors && (
          <>
            <p className="notice error">The case was not run. Fix these and try again:</p>
            <ul className="intake-errors">
              {errors.map((e, i) => (
                <li key={i}>
                  <span className="carbon">{e.path}</span>: {e.message}
                </li>
              ))}
            </ul>
          </>
        )}
        {!pending && (result.kind === "disabled" || result.kind === "unavailable" || result.kind === "failed") && (
          <p className="notice error">{INTAKE_MESSAGE[result.kind]}</p>
        )}
      </div>
      {!pending && result.kind === "ok" && <IntakeResultView data={result.data} />}
    </>
  );
}

function IntakeResultView({ data }: { data: IntakeData }) {
  const { run } = data;
  const review = renderableReview(run.review);
  return (
    <section aria-labelledby="intake-result" className="intake-result">
      <div className="page-head run-head">
        <p className="label">Live run &middot; saved locally, not in the database</p>
        <h2 id="intake-result">
          <span className="carbon case-id">{run.case_id}</span>
        </h2>
        <dl className="meta-strip">
          <div>
            <dt>Ran</dt>
            <dd>
              <Stamp ts={run.ts} />
            </dd>
          </div>
          <div>
            <dt>Model</dt>
            <dd>
              {run.response_model ? (
                <span className="carbon">{run.response_model}</span>
              ) : (
                <span className="muted">Not Recorded</span>
              )}
            </dd>
          </div>
          <div>
            <dt>Effort</dt>
            <dd>{titleCase(run.effort)}</dd>
          </div>
          <div>
            <dt>Cost</dt>
            <dd>
              {run.cost_usd === null ? (
                <span className="muted">Not Recorded</span>
              ) : (
                <span className="carbon">${run.cost_usd}</span>
              )}
            </dd>
          </div>
          <div>
            <dt>Saved to</dt>
            <dd className="carbon">{data.saved}</dd>
          </div>
        </dl>
      </div>
      <div className="review-grid">
        <section aria-labelledby="rec" className="area-rec">
          {review ? (
            <Recommendation review={review} />
          ) : (
            <div className="copy-set on-none">
              <div className="sheet">
                <h2 id="rec" className="sr-only">
                  Recommendation
                </h2>
                <p className="notice error">
                  The decision was saved, but a review could not be built from this case.
                </p>
                <dl className="meta">
                  <dt>Decision outcome</dt>
                  <dd>{shownText(run.outcome)}</dd>
                  <dt>Action</dt>
                  <dd>{shownText(run.action)}</dd>
                  <dt>Criterion</dt>
                  <dd className="carbon">{shownText(run.criterion_id)}</dd>
                  <dt>Field ids</dt>
                  <dd className="carbon">{shownList(run.field_ids)}</dd>
                  <dt>Reason</dt>
                  <dd>{shownText(run.reason)}</dd>
                </dl>
              </div>
            </div>
          )}
        </section>
        {review && (
          <section aria-labelledby="deadline" className="side deadline area-deadline">
            <h2 id="deadline" className="section-title">
              Redetermination deadline
            </h2>
            <DeadlineView deadline={review.deadline} />
          </section>
        )}
        {review && review.outcome !== "no_draft" && (
          <section aria-labelledby="evidence" className="evidence area-evidence">
            <h2 id="evidence" className="section-title">
              Evidence
            </h2>
            <h3 className="label">Cited criterion and record fields</h3>
            <CitedEvidence
              criterion={
                review.criterion_id
                  ? { id: review.criterion_id, view: criterionView(data) }
                  : null
              }
              fields={review.field_ids.map((id) => ({ id, view: fieldView(data.case, id) }))}
            />
            <h3 className="label">Facts (written by code from stored values)</h3>
            {review.facts.length ? (
              <ul className="facts">
                {review.facts.map((f, i) => (
                  <li key={`${f.ref}-${i}`} className={isUndocumented(data.case, f.ref) ? "missing" : undefined}>
                    {f.text}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="muted">No facts rendered.</p>
            )}
            <h3 className="label">Model prose</h3>
            <p className="prose">{review.prose ?? "No prose."}</p>
            {review.question && (
              <>
                <h3 className="label">Documentation question</h3>
                <p className="prose">{review.question}</p>
              </>
            )}
            <h3 className="label">Prose check</h3>
            <CheckView check={review.check} />
          </section>
        )}
        <ResponsibilityPanel r={data.responsibility} />
      </div>
    </section>
  );
}

function fieldView(record: CaseRecord, id: string): FieldView {
  const field = findField(record, id);
  return field ? { kind: "found", field } : { kind: "not_in_case" };
}

function isUndocumented(record: CaseRecord, id: string): boolean {
  const view = fieldView(record, id);
  return view.kind === "found" && !view.field.documented;
}

// The API returns the chunk in effect for the cited id, or null when none is.
function criterionView(data: IntakeData): CriterionView {
  if (data.code_rule) return { kind: "code_rule", rule: data.code_rule };
  if (data.criterion) return { kind: "found", chunk: data.criterion };
  const dos = findField(data.case, "claim.date_of_service");
  if (!dos || !dos.documented || typeof dos.value !== "string" || !dos.value) {
    return { kind: "no_date_of_service" };
  }
  return { kind: "not_in_policy", dateOfService: dos.value };
}
